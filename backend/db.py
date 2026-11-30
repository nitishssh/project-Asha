"""SQLite storage for visit records.

One database file (``ASHA_DB_PATH``, default ``backend/data/asha.db``) holds every
record that must survive a restart. Schema changes are numbered migrations tracked
with ``PRAGMA user_version``; add new ones to MIGRATIONS, never edit an applied one.
"""

from __future__ import annotations

import os
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "data" / "asha.db"

MIGRATIONS: list[str] = [
    # 1: structured drafts, their fields and edit history, and simulated submissions.
    """
    CREATE TABLE draft (
        id TEXT PRIMARY KEY,
        worker_id TEXT NOT NULL,
        patient_reference TEXT NOT NULL,
        programme TEXT NOT NULL CHECK (programme IN ('ssbsk', 'ncd')),
        schema_version TEXT NOT NULL,
        utterance_excerpt TEXT NOT NULL,
        risk_flags TEXT NOT NULL DEFAULT '[]',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        submitted_at TEXT,
        submitted_by TEXT
    );
    CREATE INDEX idx_draft_worker ON draft(worker_id);
    CREATE INDEX idx_draft_patient ON draft(patient_reference);

    CREATE TABLE draft_field (
        draft_id TEXT NOT NULL REFERENCES draft(id) ON DELETE CASCADE,
        position INTEGER NOT NULL,
        field TEXT NOT NULL,
        label TEXT NOT NULL,
        value TEXT,
        display_value TEXT NOT NULL,
        unit TEXT,
        required INTEGER NOT NULL CHECK (required IN (0, 1)),
        critical INTEGER NOT NULL CHECK (critical IN (0, 1)),
        status TEXT NOT NULL CHECK (status IN ('captured', 'edited', 'not_captured', 'not_assessed')),
        source TEXT NOT NULL CHECK (source IN ('spoken', 'manual', 'typed', 'edited', 'none')),
        needs_confirmation INTEGER NOT NULL CHECK (needs_confirmation IN (0, 1)),
        original_value TEXT,
        confirmed_at TEXT,
        confirmed_by TEXT,
        PRIMARY KEY (draft_id, field),
        CHECK ((confirmed_at IS NULL) = (confirmed_by IS NULL))
    );

    CREATE TABLE draft_edit (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        draft_id TEXT NOT NULL REFERENCES draft(id) ON DELETE CASCADE,
        field TEXT NOT NULL,
        previous_value TEXT,
        new_value TEXT,
        unit_changed INTEGER NOT NULL DEFAULT 0 CHECK (unit_changed IN (0, 1)),
        previous_unit TEXT,
        new_unit TEXT,
        edited_by TEXT NOT NULL,
        edited_at_utc TEXT NOT NULL,
        FOREIGN KEY (draft_id, field) REFERENCES draft_field(draft_id, field)
    );
    CREATE INDEX idx_draft_edit_draft ON draft_edit(draft_id);

    CREATE TABLE submission (
        draft_id TEXT PRIMARY KEY REFERENCES draft(id),
        request_id TEXT NOT NULL UNIQUE,
        connector TEXT NOT NULL,
        status TEXT NOT NULL,
        submitted_at TEXT NOT NULL,
        submitted_by TEXT NOT NULL,
        receipt TEXT NOT NULL,
        -- Exact draft the safety gates passed, kept for audit.
        checked_draft TEXT NOT NULL,
        simulation_only INTEGER NOT NULL CHECK (simulation_only = 1)
    );

    -- Backstops for the safety gates in services/submission_gates.py: the database
    -- itself refuses to record a submission with an unconfirmed critical value, and
    -- refuses changes to a draft once it has been submitted.
    CREATE TRIGGER submission_requires_confirmed_critical_fields
    BEFORE INSERT ON submission
    WHEN EXISTS (
        SELECT 1 FROM draft_field
        WHERE draft_id = NEW.draft_id AND critical = 1
          AND status IN ('captured', 'edited') AND confirmed_at IS NULL
    )
    BEGIN
        SELECT RAISE(ABORT, 'critical field not confirmed');
    END;

    CREATE TRIGGER draft_field_locked_after_submission
    BEFORE UPDATE ON draft_field
    WHEN (SELECT submitted_at FROM draft WHERE id = OLD.draft_id) IS NOT NULL
    BEGIN
        SELECT RAISE(ABORT, 'draft already submitted');
    END;

    CREATE TRIGGER draft_edit_locked_after_submission
    BEFORE INSERT ON draft_edit
    WHEN (SELECT submitted_at FROM draft WHERE id = NEW.draft_id) IS NOT NULL
    BEGIN
        SELECT RAISE(ABORT, 'draft already submitted');
    END;
    """,
    # 2: referrals to the ANM/CHO inbox and their status history.
    """
    CREATE TABLE referral (
        id TEXT PRIMARY KEY,
        visit_id TEXT NOT NULL,
        asha_persona_id TEXT NOT NULL,
        recipient_anm_id TEXT NOT NULL,
        patient_ref TEXT NOT NULL,
        programme TEXT NOT NULL CHECK (programme IN ('ssbsk', 'ncd')),
        urgency TEXT NOT NULL CHECK (urgency IN ('routine', 'priority', 'urgent')),
        referral_reason TEXT NOT NULL CHECK (length(trim(referral_reason)) > 0),
        reviewed_observations TEXT NOT NULL,
        status TEXT NOT NULL CHECK (status IN ('pending_ack', 'acknowledged', 'accepted', 'needs_clarification', 'closed')),
        simulation_receipt TEXT NOT NULL,
        created_at_utc TEXT NOT NULL,
        updated_at_utc TEXT NOT NULL
    );
    CREATE INDEX idx_referral_inbox ON referral(recipient_anm_id, status);
    CREATE INDEX idx_referral_visit ON referral(visit_id);

    CREATE TABLE referral_event (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        referral_id TEXT NOT NULL REFERENCES referral(id) ON DELETE CASCADE,
        from_status TEXT,
        to_status TEXT NOT NULL,
        actor_id TEXT NOT NULL,
        actor_role TEXT NOT NULL CHECK (actor_role IN ('asha', 'anm')),
        note TEXT,
        timestamp_utc TEXT NOT NULL
    );
    CREATE INDEX idx_referral_event_referral ON referral_event(referral_id);

    -- The same transition graph as services/referral_service.py, enforced by the
    -- database: a referral cannot skip a step or reopen once closed.
    CREATE TRIGGER referral_status_follows_workflow
    BEFORE UPDATE OF status ON referral
    WHEN NEW.status IS NOT OLD.status AND (OLD.status, NEW.status) NOT IN (
        VALUES ('pending_ack', 'acknowledged'),
               ('acknowledged', 'accepted'),
               ('acknowledged', 'needs_clarification'),
               ('accepted', 'closed'),
               ('needs_clarification', 'closed')
    )
    BEGIN
        SELECT RAISE(ABORT, 'invalid referral transition');
    END;
    """,
]


class Database:
    """A single SQLite connection shared by the app's threads.

    FastAPI runs sync routes in a thread pool, so access goes through one re-entrant
    lock, and writes run in explicit transactions (``BEGIN IMMEDIATE``), which also
    serialise writers across processes sharing the same file.
    """

    def __init__(self, path: str | Path = DEFAULT_DB_PATH) -> None:
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        self._depth = 0
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.execute("PRAGMA busy_timeout = 5000")
        if self.path != ":memory:":
            self._conn.execute("PRAGMA journal_mode = WAL")
        self._migrate()

    @property
    def schema_version(self) -> int:
        return self._conn.execute("PRAGMA user_version").fetchone()[0]

    def _migrate(self) -> None:
        with self._lock:
            for version, script in enumerate(MIGRATIONS, start=1):
                if self.schema_version >= version:
                    continue
                # executescript commits first, so run the migration in its own transaction.
                self._conn.executescript(f"BEGIN IMMEDIATE;\n{script}\nPRAGMA user_version = {version};\nCOMMIT;")

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Run the block in one transaction; nested calls join the outer one."""
        with self._lock:
            outermost = self._depth == 0
            if outermost:
                self._conn.execute("BEGIN IMMEDIATE")
            self._depth += 1
            try:
                yield self._conn
            except BaseException:
                self._depth -= 1
                if outermost:
                    self._conn.execute("ROLLBACK")
                raise
            self._depth -= 1
            if outermost:
                self._conn.execute("COMMIT")

    @contextmanager
    def reading(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            yield self._conn

    def close(self) -> None:
        with self._lock:
            self._conn.close()


@lru_cache(maxsize=1)
def get_database() -> Database:
    return Database(os.getenv("ASHA_DB_PATH") or DEFAULT_DB_PATH)
