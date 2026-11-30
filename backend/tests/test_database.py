from backend.database import DatabaseSettings
from backend.models import Base


def test_database_settings_default_to_sqlite(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    settings = DatabaseSettings.from_environment()
    assert settings.url == "sqlite:///./asha-demo.sqlite3"
    assert settings.is_postgres is False


def test_database_settings_detect_postgres(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://asha:test@localhost/asha")
    assert DatabaseSettings.from_environment().is_postgres is True


def test_pilot_metadata_contains_existing_supervisor_tables():
    assert {"visit", "observation", "follow_up_task", "referral", "sync_job", "audit_event"} <= set(Base.metadata.tables)
import sqlite3

import pytest
from fastapi import HTTPException

from backend.db import MIGRATIONS, Database
from backend.mock_connectors import MockConnector, SimulationReceipt, SimulationStatus
from backend.schemas.draft_review import (
    CreateDraftReviewRequest,
    EditDraftFieldRequest,
    SubmissionResponse,
)
from backend.services.draft_review_service import DraftReviewService

WORKER = "demo_rural_1"


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / "asha.db"


def new_draft(service, weight="2.8", date="2026-11-30"):
    return service.create_draft(CreateDraftReviewRequest(
        patient_reference="A001", programme="ssbsk", utterance_excerpt="കുഞ്ഞിന്റെ ഭാരം 2.8 kg",
        observations=[
            {"field": "weight", "value": weight, "source": "spoken", "needs_confirmation": True},
            {"field": "date_of_visit", "value": date, "source": "manual", "needs_confirmation": True},
        ],
        risk_flags=["weight"],
    ), WORKER)


def edit(service, draft_id, field, value=None, confirm=False, unit=None):
    return service.edit_or_confirm_field(
        draft_id, EditDraftFieldRequest(field=field, value=value, confirm=confirm, unit=unit), WORKER
    )


def submission_for(draft):
    return SubmissionResponse(
        draft_id=draft.draft_id, patient_reference=draft.patient_reference, programme=draft.programme,
        submitted_at="2026-11-30T10:00:00+00:00", submitted_by="worker-rural-001",
        receipt=SimulationReceipt(
            connector=MockConnector.ssbsk_anm, status=SimulationStatus.delivered,
            request_id=f"sim-{draft.draft_id}", message="SIMULATION ONLY: test",
        ),
    )


def test_drafts_edits_and_submissions_survive_a_restart(db_path):
    service = DraftReviewService(Database(db_path))
    draft = new_draft(service)
    edit(service, draft.draft_id, "weight", "2.9")
    edit(service, draft.draft_id, "weight", unit="lb")
    edit(service, draft.draft_id, "weight", confirm=True)
    edit(service, draft.draft_id, "date_of_visit", confirm=True)
    checked = service.get_draft(draft.draft_id)
    with service.locked(draft.draft_id):
        service.record_submission(submission_for(checked), checked)

    restarted = DraftReviewService(Database(db_path))
    reloaded = restarted.get_draft(draft.draft_id)

    assert reloaded == checked.model_copy(update={
        "submitted_at": "2026-11-30T10:00:00+00:00", "submitted_by": "worker-rural-001",
    })
    weight = next(f for f in reloaded.fields if f.field == "weight")
    assert (weight.value, weight.unit, weight.confirmed_by) == ("2.9", "lb", WORKER)
    assert reloaded.edit_history == checked.edit_history
    assert reloaded.edit_history[1]["previous_unit"] == "kg"
    assert reloaded.risk_flags == ["weight"]
    assert restarted.get_submission(draft.draft_id) == submission_for(checked)


def test_migrations_run_once_and_record_the_schema_version(db_path):
    Database(db_path).close()
    db = Database(db_path)  # second start must not re-run migration 1

    assert db.schema_version == len(MIGRATIONS)
    with db.reading() as conn:
        tables = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"draft", "draft_field", "draft_edit", "submission"} <= tables


def test_a_failed_transaction_leaves_nothing_behind(db_path):
    service = DraftReviewService(Database(db_path))
    draft = new_draft(service)

    with pytest.raises(RuntimeError):
        with service.locked(draft.draft_id):
            edit(service, draft.draft_id, "weight", "3.1")
            raise RuntimeError("crash mid-request")

    weight = next(f for f in service.get_draft(draft.draft_id).fields if f.field == "weight")
    assert weight.value == "2.8"
    assert service.get_draft(draft.draft_id).edit_history == []


def test_the_database_refuses_unconfirmed_critical_submissions(db_path):
    # Backstop for the submit gates: even a caller that skips them cannot record this.
    service = DraftReviewService(Database(db_path))
    draft = new_draft(service)

    with pytest.raises(sqlite3.IntegrityError, match="critical field not confirmed"):
        service._store.insert_submission(submission_for(draft), draft)

    assert service.get_submission(draft.draft_id) is None


def test_the_database_refuses_changes_after_submission(db_path):
    service = DraftReviewService(Database(db_path))
    draft = new_draft(service)
    edit(service, draft.draft_id, "weight", confirm=True)
    edit(service, draft.draft_id, "date_of_visit", confirm=True)
    checked = service.get_draft(draft.draft_id)
    with service.locked(draft.draft_id):
        service.record_submission(submission_for(checked), checked)

    weight = next(f for f in checked.fields if f.field == "weight")
    with pytest.raises(sqlite3.IntegrityError, match="draft already submitted"):
        service._store.update_field(draft.draft_id, weight.model_copy(update={"value": "9.9"}))
    with pytest.raises(sqlite3.IntegrityError, match="draft already submitted"):
        service._store.append_edits(draft.draft_id, [{
            "field": "weight", "previous_value": "2.8", "new_value": "9.9",
            "edited_by": WORKER, "edited_at_utc": "2026-11-30T11:00:00+00:00",
        }])
    # And through the service, the existing 409 still applies.
    with pytest.raises(HTTPException) as locked:
        edit(service, draft.draft_id, "weight", "9.9")
    assert locked.value.status_code == 409


def test_submission_keeps_a_snapshot_of_the_checked_draft(db_path):
    db = Database(db_path)
    service = DraftReviewService(db)
    draft = new_draft(service)
    edit(service, draft.draft_id, "weight", confirm=True)
    edit(service, draft.draft_id, "date_of_visit", confirm=True)
    checked = service.get_draft(draft.draft_id)
    with service.locked(draft.draft_id):
        service.record_submission(submission_for(checked), checked)

    with db.reading() as conn:
        snapshot = conn.execute(
            "SELECT checked_draft FROM submission WHERE draft_id = ?", (draft.draft_id,)
        ).fetchone()["checked_draft"]
    assert type(checked).model_validate_json(snapshot) == checked


def test_foreign_keys_are_enforced(db_path):
    db = Database(db_path)

    with pytest.raises(sqlite3.IntegrityError):
        with db.transaction() as conn:
            conn.execute(
                "INSERT INTO draft_edit (draft_id, field, edited_by, edited_at_utc) VALUES ('missing', 'weight', 'x', 'y')"
            )
