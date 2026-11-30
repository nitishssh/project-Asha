"""Reads and writes structured drafts and simulated submissions in SQLite."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any

from ..db import Database
from ..schemas.draft_review import DraftFieldItem, DraftReviewResponse, SubmissionResponse

FIELD_COLUMNS = (
    "field", "label", "value", "display_value", "unit", "required", "critical", "status",
    "source", "needs_confirmation", "original_value", "confirmed_at", "confirmed_by",
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _field_row(draft_id: str, position: int, item: DraftFieldItem) -> dict[str, Any]:
    row = item.model_dump(include=set(FIELD_COLUMNS))
    for flag in ("required", "critical", "needs_confirmation"):
        row[flag] = int(row[flag])
    return {"draft_id": draft_id, "position": position, **row}


def _edit_row(draft_id: str, entry: dict[str, Any]) -> dict[str, Any]:
    return {
        "draft_id": draft_id,
        "field": entry["field"],
        "previous_value": entry.get("previous_value"),
        "new_value": entry.get("new_value"),
        "unit_changed": int("new_unit" in entry or "previous_unit" in entry),
        "previous_unit": entry.get("previous_unit"),
        "new_unit": entry.get("new_unit"),
        "edited_by": entry["edited_by"],
        "edited_at_utc": entry["edited_at_utc"],
    }


def _edit_entry(row: sqlite3.Row) -> dict[str, Any]:
    entry = {
        "field": row["field"],
        "previous_value": row["previous_value"],
        "new_value": row["new_value"],
        "edited_by": row["edited_by"],
        "edited_at_utc": row["edited_at_utc"],
    }
    if row["unit_changed"]:
        entry["previous_unit"] = row["previous_unit"]
        entry["new_unit"] = row["new_unit"]
    return entry


class DraftStore:
    def __init__(self, db: Database) -> None:
        self.db = db

    def insert_draft(self, draft: DraftReviewResponse) -> None:
        now = _now()
        with self.db.transaction() as conn:
            conn.execute(
                """INSERT INTO draft (id, worker_id, patient_reference, programme, schema_version,
                       utterance_excerpt, risk_flags, created_at, updated_at, submitted_at, submitted_by)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (draft.draft_id, draft.worker_id, draft.patient_reference, draft.programme,
                 draft.schema_version, draft.utterance_excerpt, json.dumps(draft.risk_flags),
                 now, now, draft.submitted_at, draft.submitted_by),
            )
            self._insert_fields(conn, draft.draft_id, draft.fields)
            self.append_edits(draft.draft_id, draft.edit_history)

    def _insert_fields(self, conn: sqlite3.Connection, draft_id: str, fields: list[DraftFieldItem]) -> None:
        rows = [_field_row(draft_id, i, item) for i, item in enumerate(fields)]
        columns = ("draft_id", "position", *FIELD_COLUMNS)
        conn.executemany(
            f"INSERT INTO draft_field ({', '.join(columns)}) VALUES ({', '.join(':' + c for c in columns)})",
            rows,
        )

    def update_field(self, draft_id: str, item: DraftFieldItem) -> None:
        row = _field_row(draft_id, 0, item)
        assignments = ", ".join(f"{c} = :{c}" for c in FIELD_COLUMNS if c != "field")
        with self.db.transaction() as conn:
            updated = conn.execute(
                f"UPDATE draft_field SET {assignments} WHERE draft_id = :draft_id AND field = :field", row
            ).rowcount
            if updated != 1:
                raise LookupError(f"Field {item.field!r} not found on draft {draft_id!r}")
            conn.execute("UPDATE draft SET updated_at = ? WHERE id = ?", (_now(), draft_id))

    def append_edits(self, draft_id: str, entries: list[dict[str, Any]]) -> None:
        if not entries:
            return
        columns = ("draft_id", "field", "previous_value", "new_value", "unit_changed",
                   "previous_unit", "new_unit", "edited_by", "edited_at_utc")
        with self.db.transaction() as conn:
            conn.executemany(
                f"INSERT INTO draft_edit ({', '.join(columns)}) VALUES ({', '.join(':' + c for c in columns)})",
                [_edit_row(draft_id, entry) for entry in entries],
            )

    def list_draft_ids(self, worker_id: str) -> list[tuple[str, str]]:
        """(draft id, updated_at) for a worker's drafts, most recently updated first."""
        with self.db.reading() as conn:
            rows = conn.execute(
                "SELECT id, updated_at FROM draft WHERE worker_id = ? ORDER BY updated_at DESC, rowid DESC",
                (worker_id,),
            ).fetchall()
        return [(row["id"], row["updated_at"]) for row in rows]

    def load_draft(self, draft_id: str) -> dict[str, Any] | None:
        """Return the stored draft as plain data (derived review fields are computed by the caller)."""
        with self.db.reading() as conn:
            draft = conn.execute("SELECT * FROM draft WHERE id = ?", (draft_id,)).fetchone()
            if draft is None:
                return None
            fields = conn.execute(
                "SELECT * FROM draft_field WHERE draft_id = ? ORDER BY position", (draft_id,)
            ).fetchall()
            edits = conn.execute(
                "SELECT * FROM draft_edit WHERE draft_id = ? ORDER BY id", (draft_id,)
            ).fetchall()
        return {
            "draft_id": draft["id"],
            "worker_id": draft["worker_id"],
            "patient_reference": draft["patient_reference"],
            "programme": draft["programme"],
            "schema_version": draft["schema_version"],
            "utterance_excerpt": draft["utterance_excerpt"],
            "risk_flags": json.loads(draft["risk_flags"]),
            "submitted_at": draft["submitted_at"],
            "submitted_by": draft["submitted_by"],
            "updated_at": draft["updated_at"],
            "fields": [
                DraftFieldItem(**{
                    **{c: row[c] for c in FIELD_COLUMNS},
                    "required": bool(row["required"]),
                    "critical": bool(row["critical"]),
                    "needs_confirmation": bool(row["needs_confirmation"]),
                })
                for row in fields
            ],
            "edit_history": [_edit_entry(row) for row in edits],
        }

    def insert_submission(self, submission: SubmissionResponse, checked: DraftReviewResponse) -> None:
        receipt = submission.receipt
        with self.db.transaction() as conn:
            conn.execute(
                """INSERT INTO submission (draft_id, request_id, connector, status, submitted_at,
                       submitted_by, receipt, checked_draft, simulation_only)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)""",
                (submission.draft_id, receipt.request_id, receipt.connector.value, receipt.status.value,
                 submission.submitted_at, submission.submitted_by, submission.model_dump_json(),
                 checked.model_dump_json()),
            )
            conn.execute(
                "UPDATE draft SET submitted_at = ?, submitted_by = ?, updated_at = ? WHERE id = ?",
                (submission.submitted_at, submission.submitted_by, _now(), submission.draft_id),
            )

    def load_submission(self, draft_id: str) -> SubmissionResponse | None:
        with self.db.reading() as conn:
            row = conn.execute("SELECT receipt FROM submission WHERE draft_id = ?", (draft_id,)).fetchone()
        return SubmissionResponse.model_validate_json(row["receipt"]) if row else None
