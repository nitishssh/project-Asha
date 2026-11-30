from pathlib import Path
from fastapi.testclient import TestClient

from backend.main import app


def _login(client, email, password):
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _asha(client):
    return _login(client, "asha.rural@example.demo", "demo-rural-123")


def _anm(client):
    return _login(client, "anm.demo@example.demo", "demo-anm-123")


def _valid_referral_payload(**overrides):
    base = {
        "visit_id": "V-R01",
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
        asha, anm = _asha(client), _anm(client)
        no_approval = client.post(
            "/api/v1/referrals",
            headers=asha,
            json=_valid_referral_payload(explicit_asha_approval=False),
        )
        assert no_approval.status_code == 422
        assert no_approval.json()["detail"]["error"] == "explicit_approval_required"

        unreviewed = client.post(
            "/api/v1/referrals",
            headers=asha,
            json=_valid_referral_payload(review_status="needs_review"),
        )
        assert unreviewed.status_code == 422
        assert unreviewed.json()["detail"]["error"] == "unreviewed_draft_blocked"


def test_referral_lifecycle_anm_inbox_and_audit_trail():
    with TestClient(app) as client:
        asha, anm = _asha(client), _anm(client)
        # 1. Create explicitly approved referral -> starts in pending_ack (no auto-ack)
        create_res = client.post(
            "/api/v1/referrals",
            headers=asha, json=_valid_referral_payload())
        assert create_res.status_code == 200
        created = create_res.json()
        assert created["simulation_only"] is True
        assert created["status"] == "pending_ack"
        assert created["simulation_receipt"]["message"].startswith("SIMULATION ONLY:")
        assert created["simulation_receipt"]["request_id"].startswith("sim-")
        ref_id = created["referral_id"]

        # 2. Visible in ANM inbox
        inbox_res = client.get("/api/v1/referrals/anm-inbox", headers=anm)
        assert inbox_res.status_code == 200
        inbox = inbox_res.json()
        assert inbox["unresolved_count"] >= 1
        assert any(r["referral_id"] == ref_id for r in inbox["referrals"])

        # 3. Cannot skip directly from pending_ack to closed
        skip_res = client.patch(
            f"/api/v1/referrals/{ref_id}/status",
            headers=anm,
            json={
                "new_status": "closed",
                "outcome_note": "Skipped",
            },
        )
        assert skip_res.status_code == 422

        # 4. Valid lifecycle: pending_ack -> acknowledged -> accepted -> closed
        ack = client.patch(
            f"/api/v1/referrals/{ref_id}/status",
            headers=anm,
            json={ "new_status": "acknowledged"},
        )
        assert ack.status_code == 200
        assert ack.json()["status"] == "acknowledged"

        acc = client.patch(
            f"/api/v1/referrals/{ref_id}/status",
            headers=anm,
            json={ "new_status": "accepted"},
        )
        assert acc.status_code == 200
        assert acc.json()["status"] == "accepted"

        # Closing without outcome_note -> 422
        no_outcome = client.patch(
            f"/api/v1/referrals/{ref_id}/status",
            headers=anm,
            json={ "new_status": "closed"},
        )
        assert no_outcome.status_code == 422

        closed = client.patch(
            f"/api/v1/referrals/{ref_id}/status",
            headers=anm,
            json={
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
        asha, anm = _asha(client), _anm(client)
        create_res = client.post(
            "/api/v1/referrals",
            headers=asha, json=_valid_referral_payload())
        ref_id = create_res.json()["referral_id"]

        client.patch(
            f"/api/v1/referrals/{ref_id}/status",
            headers=anm,
            json={ "new_status": "acknowledged"},
        )
        clar = client.patch(
            f"/api/v1/referrals/{ref_id}/status",
            headers=anm,
            json={
                "new_status": "needs_clarification",
                "note": "Re-verify weight reading",
            },
        )
        assert clar.status_code == 200
        assert clar.json()["status"] == "needs_clarification"

        inbox = client.get("/api/v1/referrals/anm-inbox", headers=anm).json()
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


def test_referral_endpoints_require_login():
    with TestClient(app) as client:
        assert client.post("/api/v1/referrals", json=_valid_referral_payload()).status_code == 401
        assert client.get("/api/v1/referrals/anm-inbox").status_code == 401
        assert client.get("/api/v1/referrals/ref-x").status_code == 401
        assert client.patch("/api/v1/referrals/ref-x/status",
                            json={"new_status": "acknowledged"}).status_code == 401


def test_identities_come_from_the_token_not_the_body():
    with TestClient(app) as client:
        asha, anm = _asha(client), _anm(client)
        created = client.post("/api/v1/referrals", headers=asha, json={
            **_valid_referral_payload(), "asha_persona_id": "demo_urban_1",
        }).json()
        acked = client.patch(f"/api/v1/referrals/{created['referral_id']}/status", headers=anm,
                             json={"new_status": "acknowledged", "anm_persona_id": "someone_else"}).json()

    assert created["asha_persona_id"] == "demo_rural_1"
    assert created["status_history"][0]["actor_id"] == "demo_rural_1"
    assert acked["status_history"][-1]["actor_id"] == "demo_anm_1"


def test_roles_are_separated():
    with TestClient(app) as client:
        asha, anm = _asha(client), _anm(client)
        ref_id = client.post("/api/v1/referrals", headers=asha, json=_valid_referral_payload()).json()["referral_id"]

        # ASHAs can't read the inbox or move a referral along; ANMs can't create referrals.
        assert client.get("/api/v1/referrals/anm-inbox", headers=asha).status_code == 403
        assert client.patch(f"/api/v1/referrals/{ref_id}/status", headers=asha,
                            json={"new_status": "acknowledged"}).status_code == 403
        assert client.post("/api/v1/referrals", headers=anm, json=_valid_referral_payload()).status_code == 403


def test_referral_is_visible_only_to_its_asha_and_recipient():
    with TestClient(app) as client:
        asha, anm = _asha(client), _anm(client)
        urban = _login(client, "asha.urban@example.demo", "demo-urban-123")
        ref_id = client.post("/api/v1/referrals", headers=asha, json=_valid_referral_payload()).json()["referral_id"]

        assert client.get(f"/api/v1/referrals/{ref_id}", headers=asha).status_code == 200
        assert client.get(f"/api/v1/referrals/{ref_id}", headers=anm).status_code == 200
        other = client.get(f"/api/v1/referrals/{ref_id}", headers=urban)
        assert other.status_code == 403
        assert other.json()["detail"]["error"] == "referral_not_visible"


def test_asha_can_only_refer_own_patients_in_their_programme_to_a_real_anm():
    with TestClient(app) as client:
        asha = _asha(client)
        cases = [
            ({"patient_ref": "U001"}, 403, "cross_persona_access_denied"),  # urban ASHA's patient
            ({"patient_ref": "A002"}, 422, "programme_mismatch"),           # A002 is an NCD patient
            ({"recipient_anm_id": "demo_anm_9"}, 422, "unknown_recipient"),
        ]
        for overrides, status, error in cases:
            res = client.post("/api/v1/referrals", headers=asha, json=_valid_referral_payload(**overrides))
            assert (res.status_code, res.json()["detail"]["error"]) == (status, error), overrides


def test_only_the_recipient_anm_can_change_status():
    from backend.routers.referrals import get_referral_service
    from backend.schemas.referrals import CreateReferralRequest

    service = get_referral_service()
    # Created directly: the API only allows recipients that exist, so this stands in for a second ANM.
    other = service.create_referral(CreateReferralRequest(**{
        **_valid_referral_payload(), "recipient_anm_id": "demo_anm_2",
    }), "demo_rural_1")
    with TestClient(app) as client:
        res = client.patch(f"/api/v1/referrals/{other.referral_id}/status", headers=_anm(client),
                           json={"new_status": "acknowledged"})

    assert res.status_code == 403
    assert res.json()["detail"]["error"] == "referral_not_addressed_to_you"
    assert service.get_referral(other.referral_id).status == "pending_ack"
