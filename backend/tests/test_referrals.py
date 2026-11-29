from pathlib import Path
from fastapi.testclient import TestClient

from backend.main import app


def _valid_referral_payload(**overrides):
    base = {
        "visit_id": "V-R01",
        "asha_persona_id": "demo_rural_1",
        "patient_ref": "A001",
        "programme": "ssbsk",
        "recipient_anm_id": "demo_anm_1",
        "review_status": "ready_to_submit",
        "explicit_asha_approval": True,
        "reviewed_observations": [{"field": "weight", "value": "2.1", "unit": "kg"}],
        "referral_reason": "Low newborn weight observed (<2.5 kg)",
        "urgency": "priority",
    }
    base.update(overrides)
    return base


def test_unapproved_or_unreviewed_referral_returns_422():
    with TestClient(app) as client:
        no_approval = client.post(
            "/api/v1/referrals",
            json=_valid_referral_payload(explicit_asha_approval=False),
        )
        assert no_approval.status_code == 422
        assert no_approval.json()["detail"]["error"] == "explicit_approval_required"

        unreviewed = client.post(
            "/api/v1/referrals",
            json=_valid_referral_payload(review_status="needs_review"),
        )
        assert unreviewed.status_code == 422
        assert unreviewed.json()["detail"]["error"] == "unreviewed_draft_blocked"


def test_referral_lifecycle_anm_inbox_and_audit_trail():
    with TestClient(app) as client:
        # 1. Create explicitly approved referral -> starts in pending_ack (no auto-ack)
        create_res = client.post("/api/v1/referrals", json=_valid_referral_payload())
        assert create_res.status_code == 200
        created = create_res.json()
        assert created["simulation_only"] is True
        assert created["status"] == "pending_ack"
        assert created["simulation_receipt"]["message"].startswith("SIMULATION ONLY:")
        assert created["simulation_receipt"]["request_id"].startswith("sim-")
        ref_id = created["referral_id"]

        # 2. Visible in ANM inbox
        inbox_res = client.get("/api/v1/referrals/anm-inbox?anm_persona_id=demo_anm_1")
        assert inbox_res.status_code == 200
        inbox = inbox_res.json()
        assert inbox["unresolved_count"] >= 1
        assert any(r["referral_id"] == ref_id for r in inbox["referrals"])

        # 3. Cannot skip directly from pending_ack to closed
        skip_res = client.patch(
            f"/api/v1/referrals/{ref_id}/status",
            json={
                "anm_persona_id": "demo_anm_1",
                "new_status": "closed",
                "outcome_note": "Skipped",
            },
        )
        assert skip_res.status_code == 422

        # 4. Valid lifecycle: pending_ack -> acknowledged -> accepted -> closed
        ack = client.patch(
            f"/api/v1/referrals/{ref_id}/status",
            json={"anm_persona_id": "demo_anm_1", "new_status": "acknowledged"},
        )
        assert ack.status_code == 200
        assert ack.json()["status"] == "acknowledged"

        acc = client.patch(
            f"/api/v1/referrals/{ref_id}/status",
            json={"anm_persona_id": "demo_anm_1", "new_status": "accepted"},
        )
        assert acc.status_code == 200
        assert acc.json()["status"] == "accepted"

        # Closing without outcome_note -> 422
        no_outcome = client.patch(
            f"/api/v1/referrals/{ref_id}/status",
            json={"anm_persona_id": "demo_anm_1", "new_status": "closed"},
        )
        assert no_outcome.status_code == 422

        closed = client.patch(
            f"/api/v1/referrals/{ref_id}/status",
            json={
                "anm_persona_id": "demo_anm_1",
                "new_status": "closed",
                "outcome_note": "PHC pediatrician evaluated infant",
            },
        )
        assert closed.status_code == 200
        closed_body = closed.json()
        assert closed_body["status"] == "closed"
        assert len(closed_body["status_history"]) == 4


def test_needs_clarification_branch_keeps_referral_unresolved_until_closed():
    with TestClient(app) as client:
        create_res = client.post("/api/v1/referrals", json=_valid_referral_payload())
        ref_id = create_res.json()["referral_id"]

        client.patch(
            f"/api/v1/referrals/{ref_id}/status",
            json={"anm_persona_id": "demo_anm_1", "new_status": "acknowledged"},
        )
        clar = client.patch(
            f"/api/v1/referrals/{ref_id}/status",
            json={
                "anm_persona_id": "demo_anm_1",
                "new_status": "needs_clarification",
                "note": "Re-verify weight reading",
            },
        )
        assert clar.status_code == 200
        assert clar.json()["status"] == "needs_clarification"

        inbox = client.get("/api/v1/referrals/anm-inbox?anm_persona_id=demo_anm_1").json()
        assert inbox["unresolved_count"] >= 1


def test_android_referral_contract():
    referral_dir = (
        Path(__file__).resolve().parents[2]
        / "android"
        / "app"
        / "src"
        / "main"
        / "java"
        / "com"
        / "asha"
        / "voicecopilot"
        / "referral"
    )
    kt_files = list(referral_dir.glob("*.kt"))
    assert len(kt_files) >= 2

    combined = "\n".join(f.read_text(encoding="utf-8") for f in kt_files)
    for token in (
        "PENDING_ACK",
        "ACKNOWLEDGED",
        "ACCEPTED",
        "NEEDS_CLARIFICATION",
        "CLOSED",
        "explicitAshaApproval",
        "statusHistory",
    ):
        assert token in combined
