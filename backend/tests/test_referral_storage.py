import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import HTTPException

from backend.db import MIGRATIONS, Database
from backend.schemas.draft_review import CreateDraftReviewRequest
from backend.schemas.referrals import CreateReferralRequest, TransitionReferralStatusRequest
from backend.services.draft_review_service import DraftReviewService
from backend.services.referral_service import ReferralService


def referral_request(**overrides):
    return CreateReferralRequest(**{
        "visit_id": "V-R06",
        "patient_ref": "A006",
        "programme": "ssbsk",
        "review_status": "ready_to_submit",
        "explicit_asha_approval": True,
        "reviewed_observations": [{"field": "weight", "value": "2.1", "unit": "kg"}],
        "referral_reason": "കുറഞ്ഞ ഭാരം: newborn weight 2.1 kg",
        **overrides,
    })


def move(service, referral_id, new_status, **extra):
    return service.transition_status(
        referral_id, TransitionReferralStatusRequest(new_status=new_status, **extra), "demo_anm_1"
    )


def test_referral_and_its_history_survive_a_restart(tmp_path):
    path = tmp_path / "asha.db"
    service = ReferralService(Database(path))
    created = service.create_referral(referral_request(), "demo_rural_1")
    move(service, created.referral_id, "acknowledged", note="Seen")
    move(service, created.referral_id, "needs_clarification", note="Recheck weight")
    expected = move(service, created.referral_id, "closed", outcome_note="Reweighed at PHC: 2.2 kg")

    restarted = ReferralService(Database(path))

    assert restarted.get_referral(created.referral_id) == expected
    assert [e.to_status for e in expected.status_history] == [
        "pending_ack", "acknowledged", "needs_clarification", "closed",
    ]
    assert expected.referral_reason.startswith("കുറഞ്ഞ ഭാരം")
    inbox = restarted.get_anm_inbox("demo_anm_1")
    assert inbox.total_count == 1 and inbox.unresolved_count == 0
    assert inbox.counts_by_status["closed"] == 1


def test_inbox_is_per_recipient_newest_first_and_filterable(tmp_path):
    service = ReferralService(Database(tmp_path / "asha.db"))
    first = service.create_referral(referral_request(), "demo_rural_1")
    second = service.create_referral(referral_request(visit_id="V-R02", patient_ref="A002", programme="ncd"), "demo_rural_1")
    service.create_referral(referral_request(recipient_anm_id="demo_anm_2"), "demo_rural_1")
    move(service, first.referral_id, "acknowledged")

    inbox = service.get_anm_inbox("demo_anm_1")
    pending = service.get_anm_inbox("demo_anm_1", status_filter="pending_ack")

    assert [r.referral_id for r in inbox.referrals] == [second.referral_id, first.referral_id]
    assert inbox.unresolved_count == 2
    assert [r.referral_id for r in pending.referrals] == [second.referral_id]


@pytest.mark.parametrize("path, new_status", [
    (["acknowledged"], "closed"),                            # skips accepted / needs_clarification
    (["acknowledged", "accepted", "closed"], "acknowledged"),  # reopens a closed referral
])
def test_the_database_enforces_the_referral_workflow(tmp_path, path, new_status):
    db = Database(tmp_path / "asha.db")
    service = ReferralService(db)
    created = service.create_referral(referral_request(), "demo_rural_1")
    for step in path:
        move(service, created.referral_id, step, outcome_note="done" if step == "closed" else None)

    with pytest.raises(sqlite3.IntegrityError, match="invalid referral transition"):
        with db.transaction() as conn:
            conn.execute("UPDATE referral SET status = ? WHERE id = ?", (new_status, created.referral_id))


def test_concurrent_transitions_apply_once(tmp_path):
    service = ReferralService(Database(tmp_path / "asha.db"))
    created = service.create_referral(referral_request(), "demo_rural_1")

    def acknowledge(_):
        try:
            move(service, created.referral_id, "acknowledged")
            return 200
        except HTTPException as exc:
            return exc.status_code

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = sorted(pool.map(acknowledge, range(6)))

    assert results == [200] + [422] * 5
    history = service.get_referral(created.referral_id).status_history
    assert [e.to_status for e in history] == ["pending_ack", "acknowledged"]


def test_upgrading_a_drafts_only_database_keeps_existing_drafts(tmp_path, monkeypatch):
    path = tmp_path / "asha.db"
    # A database as PR #62 left it: migration 1 only, with a draft already stored.
    monkeypatch.setattr("backend.db.MIGRATIONS", MIGRATIONS[:1])
    v1 = Database(path)
    draft = DraftReviewService(v1).create_draft(CreateDraftReviewRequest(
        patient_reference="A001", programme="ssbsk", utterance_excerpt="x",
        observations=[{"field": "weight", "value": "2.8"}],
    ), "demo_rural_1")
    assert v1.schema_version == 1
    v1.close()
    monkeypatch.undo()

    upgraded = Database(path)  # runs migration 2
    referral = ReferralService(upgraded).create_referral(referral_request(), "demo_rural_1")

    assert upgraded.schema_version == len(MIGRATIONS) == 2
    assert DraftReviewService(upgraded).get_draft(draft.draft_id) == draft
    assert ReferralService(upgraded).get_referral(referral.referral_id).status == "pending_ack"
