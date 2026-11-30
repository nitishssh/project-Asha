from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import HTTPException, status

from ..db import Database, get_database
from .draft_store import DraftStore
from ..schemas.draft_review import (
    CreateDraftReviewRequest,
    DraftFieldItem,
    DraftReviewResponse,
    EditDraftFieldRequest,
    SubmissionResponse,
)

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"
_TEMPLATE_PATHS = {
    "ssbsk": FIXTURES_DIR / "ssbsk_fields.json",
    "ncd": FIXTURES_DIR / "cbac_fields.json",
}

_FALLBACK_FIELDS: dict[str, list[dict[str, Any]]] = {
    "ssbsk": [
        {"name": "weight", "label": "Newborn Weight", "unit": "kg", "required": True, "critical": True, "allow_not_assessed": False},
        {"name": "temperature", "label": "Body Temperature", "unit": "C", "required": True, "critical": False, "allow_not_assessed": True},
        {"name": "feeding_difficulty", "label": "Feeding Difficulty", "unit": "", "required": True, "critical": False, "allow_not_assessed": True},
        {"name": "date_of_visit", "label": "Date of Visit", "unit": "ISO-8601", "required": True, "critical": True, "allow_not_assessed": False},
    ],
    "ncd": [
        {"name": "BP_systolic", "label": "BP Systolic", "unit": "mmHg", "required": True, "critical": True, "allow_not_assessed": True},
        {"name": "BP_diastolic", "label": "BP Diastolic", "unit": "mmHg", "required": True, "critical": True, "allow_not_assessed": True},
        {"name": "facility_visit_occurred", "label": "Facility / PHC Visit Occurred", "unit": "", "required": True, "critical": False, "allow_not_assessed": True},
        {"name": "date_of_visit", "label": "Date of Visit", "unit": "ISO-8601", "required": True, "critical": True, "allow_not_assessed": False},
    ],
}


def _cap6_error(
    status_code: int,
    error: str,
    detail: str,
    fix: str,
    recovery: str,
) -> HTTPException:
    return HTTPException(
        status_code=status_code,
        detail={
            "error": error,
            "detail": detail,
            "fix": fix,
            "recovery": recovery,
        },
    )


class DraftReviewService:
    """Manages structured draft creation, inline edits with provenance, 'Not captured' fields, and confirmation audits."""

    def __init__(self, db: Database | None = None) -> None:
        self._store = DraftStore(db or get_database())

    @contextmanager
    def locked(self, draft_id: str) -> Iterator[None]:
        """Run edits or a submission of a draft as one database transaction.

        Everything inside commits together or not at all, and writers are serialised,
        so a submit cannot pass the gates while an edit lands, and two submits cannot
        both pass the already-submitted check.
        """
        with self._store.db.transaction():
            yield

    def get_submission(self, draft_id: str) -> SubmissionResponse | None:
        return self._store.load_submission(draft_id)

    def record_submission(self, submission: SubmissionResponse, checked: DraftReviewResponse) -> None:
        """Store the submission and lock the draft. Call while holding locked(draft_id).

        `checked` is the draft the gates passed. If the stored draft no longer matches it,
        the submission is refused rather than recording values nobody checked or
        discarding a later edit. The route holds one transaction from the gates to here,
        so this only trips when a caller skips that.
        """
        current = self.get_draft(submission.draft_id)
        if current.fields != checked.fields or current.submitted_at is not None:
            raise _cap6_error(
                status_code=status.HTTP_409_CONFLICT,
                error="draft_changed_since_check",
                detail=f"Draft '{submission.draft_id}' changed after the safety gates ran.",
                fix="Review the draft again and resubmit.",
                recovery="reload_and_resubmit",
            )
        self._store.insert_submission(submission, checked)

    def _load_expected_fields(self, programme: str) -> list[dict[str, Any]]:
        path = _TEMPLATE_PATHS.get(programme)
        if path and path.exists():
            raw = json.loads(path.read_text(encoding="utf-8"))
            return raw.get("fields", [])
        return _FALLBACK_FIELDS.get(programme, [])

    def _recompute_status(
        self, fields: list[DraftFieldItem]
    ) -> tuple[list[str], list[str], str]:
        missing_required = [
            f.field
            for f in fields
            if f.required and f.status == "not_captured"
        ]
        unconfirmed_critical = [
            f.field
            for f in fields
            if f.critical and f.status != "not_captured" and f.needs_confirmation
        ]
        review_status = (
            "ready_to_submit"
            if len(missing_required) == 0 and len(unconfirmed_critical) == 0
            else "needs_review"
        )
        return missing_required, unconfirmed_critical, review_status

    def create_draft(self, req: CreateDraftReviewRequest, worker_id: str) -> DraftReviewResponse:
        expected_specs = self._load_expected_fields(req.programme)
        obs_by_field = {
            str(obs.get("field")): obs
            for obs in req.observations
            if obs.get("field")
        }

        fields: list[DraftFieldItem] = []
        for spec in expected_specs:
            fname = spec["name"]
            obs = obs_by_field.get(fname)
            if obs is None or obs.get("value") is None or str(obs.get("value")).strip() == "":
                fields.append(
                    DraftFieldItem(
                        field=fname,
                        label=spec.get("label", fname),
                        value=None,
                        display_value="Not captured",
                        unit=spec.get("unit") or None,
                        required=bool(spec.get("required", False)),
                        critical=bool(spec.get("critical", False)),
                        status="not_captured",
                        source="none",
                        needs_confirmation=False,
                    )
                )
            else:
                val_str = str(obs["value"]).strip()
                is_not_assessed = val_str.lower() == "not_assessed"
                source = obs.get("source", "spoken")
                if source not in ("spoken", "manual", "typed", "edited"):
                    source = "spoken"
                needs_conf = bool(
                    obs.get("needs_confirmation", spec.get("critical", False))
                ) and not is_not_assessed
                fields.append(
                    DraftFieldItem(
                        field=fname,
                        label=spec.get("label", fname),
                        value=val_str,
                        display_value=val_str,
                        unit=obs.get("unit") or spec.get("unit") or None,
                        required=bool(spec.get("required", False)),
                        critical=bool(spec.get("critical", False)),
                        status="not_assessed" if is_not_assessed else "captured",
                        source=source,
                        needs_confirmation=needs_conf,
                    )
                )

        missing_req, unconf_crit, review_status = self._recompute_status(fields)
        draft = DraftReviewResponse(
            draft_id=f"drf-{uuid4().hex[:8]}",
            worker_id=worker_id,
            patient_reference=req.patient_reference,
            programme=req.programme,
            utterance_excerpt=req.utterance_excerpt,
            fields=fields,
            missing_required_fields=missing_req,
            unconfirmed_critical_fields=unconf_crit,
            review_status=review_status,  # type: ignore[arg-type]
            risk_flags=list(req.risk_flags),
            edit_history=[],
        )
        self._store.insert_draft(draft)
        return draft

    def list_drafts(self, worker_id: str) -> list[DraftReviewResponse]:
        """Return all drafts created by the given worker, most recently updated first."""
        return [self.get_draft(draft_id) for draft_id, _ in self._store.list_draft_ids(worker_id)]

    def get_draft_updated_at(self, draft_id: str) -> str | None:
        """Return the last-updated UTC timestamp for a draft."""
        stored = self._store.load_draft(draft_id)
        return stored["updated_at"] if stored else None

    def get_draft(self, draft_id: str) -> DraftReviewResponse:
        stored = self._store.load_draft(draft_id)
        if stored is None:
            raise _cap6_error(
                status_code=status.HTTP_404_NOT_FOUND,
                error="draft_not_found",
                detail=f"Draft '{draft_id}' was not found.",
                fix="Create a structured draft via POST /api/v1/drafts/review first.",
                recovery="create_or_reload_draft",
            )
        stored.pop("updated_at")
        missing_req, unconf_crit, review_status = self._recompute_status(stored["fields"])
        return DraftReviewResponse(
            **stored,
            missing_required_fields=missing_req,
            unconfirmed_critical_fields=unconf_crit,
            review_status=review_status,  # type: ignore[arg-type]
        )

    def edit_or_confirm_field(
        self, draft_id: str, req: EditDraftFieldRequest, worker_id: str
    ) -> DraftReviewResponse:
        with self.locked(draft_id):
            return self._edit_or_confirm_field(draft_id, req, worker_id)

    def _edit_or_confirm_field(
        self, draft_id: str, req: EditDraftFieldRequest, worker_id: str
    ) -> DraftReviewResponse:
        draft = self.get_draft(draft_id)
        if draft.submitted_at is not None:
            raise _cap6_error(
                status_code=status.HTTP_409_CONFLICT,
                error="draft_already_submitted",
                detail=f"Draft '{draft_id}' was submitted at {draft.submitted_at} and can no longer change.",
                fix="Start a new visit draft to record a correction.",
                recovery="create_new_draft",
            )
        target_idx = next(
            (i for i, f in enumerate(draft.fields) if f.field == req.field),
            None,
        )
        if target_idx is None:
            raise _cap6_error(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error="unknown_draft_field",
                detail=f"Field '{req.field}' is not part of programme '{draft.programme}'.",
                fix="Select a valid field name from the draft's fields list.",
                recovery="select_valid_field",
            )

        now_utc = datetime.now(timezone.utc).isoformat()
        current = draft.fields[target_idx]
        updated_fields = list(draft.fields)
        edit_history = list(draft.edit_history)

        new_val = current.value if req.value is None else req.value.strip()
        value_changed = req.value is not None and new_val != (current.value or "")
        new_unit = current.unit if req.unit is None else (req.unit.strip() or None)
        # A unit change alters the recorded measurement (2.8 kg -> 2.8 lb) just like a value change.
        unit_changed = new_unit != current.unit

        if req.value is not None and new_val == "":
            # Clearing a field explicitly marks it Not captured
            updated_item = current.model_copy(
                update={
                    "value": None,
                    "display_value": "Not captured",
                    "status": "not_captured",
                    "source": "edited",
                    "original_value": current.original_value or current.value,
                    "needs_confirmation": False,
                    "confirmed_at": None,
                    "confirmed_by": None,
                }
            )
            edit_history.append(
                {
                    "field": req.field,
                    "previous_value": current.value,
                    "new_value": None,
                    "edited_by": worker_id,
                    "edited_at_utc": now_utc,
                }
            )
        else:
            measurement_changed = value_changed or unit_changed
            is_not_assessed = (new_val or "").lower() == "not_assessed"
            new_status = (
                "not_assessed"
                if is_not_assessed
                else ("edited" if measurement_changed or current.status == "edited" else current.status)
            )
            if new_status == "not_captured" and new_val:
                new_status = "edited"

            if measurement_changed:
                entry = {
                    "field": req.field,
                    "previous_value": current.value,
                    "new_value": new_val,
                    "edited_by": worker_id,
                    "edited_at_utc": now_utc,
                }
                if unit_changed:
                    entry["previous_unit"] = current.unit
                    entry["new_unit"] = new_unit
                edit_history.append(entry)

            if req.confirm:
                needs_conf = False
                confirmed_at = now_utc
                confirmed_by = worker_id
            elif measurement_changed and current.critical:
                needs_conf = True
                confirmed_at = None
                confirmed_by = None
            else:
                needs_conf = current.needs_confirmation
                confirmed_at = current.confirmed_at
                confirmed_by = current.confirmed_by

            updated_item = current.model_copy(
                update={
                    "value": new_val,
                    "display_value": new_val if new_val else "Not captured",
                    "unit": new_unit,
                    "status": new_status,
                    "source": "edited" if measurement_changed else current.source,
                    "original_value": (
                        current.original_value or current.value
                        if value_changed
                        else current.original_value
                    ),
                    "needs_confirmation": needs_conf,
                    "confirmed_at": confirmed_at,
                    "confirmed_by": confirmed_by,
                }
            )

        updated_fields[target_idx] = updated_item
        missing_req, unconf_crit, review_status = self._recompute_status(updated_fields)

        updated_draft = draft.model_copy(
            update={
                "fields": updated_fields,
                "missing_required_fields": missing_req,
                "unconfirmed_critical_fields": unconf_crit,
                "review_status": review_status,
                "edit_history": edit_history,
            }
        )
        self._store.update_field(draft_id, updated_item)
        self._store.append_edits(draft_id, edit_history[len(draft.edit_history):])
        return updated_draft
