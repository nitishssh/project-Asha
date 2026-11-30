from pathlib import Path
from fastapi.testclient import TestClient

from backend.main import app


def test_verify_identity_passes_with_two_matching_identifiers():
    with TestClient(app) as client:
        res = client.post(
            "/api/v1/patients/verify-identity",
            json={
                "persona_id": "demo_rural_1",
                "patient_ref": "A002",
                "provided_identifiers": {
                    "patient_name": "Lakshmi Nair",
                    "household_id": "H002",
                },
            },
        )
    assert res.status_code == 200
    body = res.json()
    assert body["simulation_only"] is True
    assert body["verified"] is True
    assert body["blocked"] is False
    assert set(body["matched_identifiers"]) == {"patient_name", "household_id"}


def test_verify_identity_blocks_with_only_one_identifier():
    with TestClient(app) as client:
        res = client.post(
            "/api/v1/patients/verify-identity",
            json={
                "persona_id": "demo_rural_1",
                "patient_ref": "A001",
                "provided_identifiers": {"household_id": "H001"},
            },
        )
    assert res.status_code == 200
    body = res.json()
    assert body["simulation_only"] is True
    assert body["verified"] is False
    assert body["blocked"] is True
    assert body["correction_options"] == [
        "confirm_and_proceed",
        "search_assigned_list",
        "defer_visit",
    ]


def test_verify_identity_blocks_on_mismatched_identifier():
    with TestClient(app) as client:
        res = client.post(
            "/api/v1/patients/verify-identity",
            json={
                "persona_id": "demo_rural_1",
                "patient_ref": "A002",
                "provided_identifiers": {
                    "patient_name": "Lakshmi Nair",
                    "age": 99,
                },
            },
        )
    assert res.status_code == 200
    body = res.json()
    assert body["blocked"] is True
    assert body["mismatched_identifiers"] == ["age"]


def test_verify_identity_flags_identical_name_ambiguity():
    with TestClient(app) as client:
        res = client.post(
            "/api/v1/patients/verify-identity",
            json={
                "persona_id": "demo_rural_1",
                "patient_ref": "A002",
                "provided_identifiers": {"patient_name": "Lakshmi Nair"},
            },
        )
    assert res.status_code == 200
    body = res.json()
    assert body["blocked"] is True
    assert body["ambiguous_name_match"] is True
    assert len(body["correction_options"]) == 3


def test_cross_persona_patient_access_returns_403():
    with TestClient(app) as client:
        # U001 is assigned to demo_urban_1, not demo_rural_1
        res = client.post(
            "/api/v1/patients/verify-identity",
            json={
                "persona_id": "demo_rural_1",
                "patient_ref": "U001",
                "provided_identifiers": {"household_id": "H007"},
            },
        )
    assert res.status_code == 403
    detail = res.json()["detail"]
    assert detail["error"] == "cross_persona_access_denied"
    assert {"error", "detail", "fix", "recovery"}.issubset(detail.keys())


def test_three_identity_resolution_actions():
    with TestClient(app) as client:
        # 1. confirm_and_proceed requires explicit_affirmation=true
        bad_confirm = client.post(
            "/api/v1/patients/resolve-identity",
            json={
                "persona_id": "demo_rural_1",
                "patient_ref": "A002",
                "action": "confirm_and_proceed",
                "explicit_affirmation": False,
            },
        )
        assert bad_confirm.status_code == 422

        ok_confirm = client.post(
            "/api/v1/patients/resolve-identity",
            json={
                "persona_id": "demo_rural_1",
                "patient_ref": "A002",
                "action": "confirm_and_proceed",
                "explicit_affirmation": True,
            },
        )
        assert ok_confirm.status_code == 200
        assert ok_confirm.json()["can_proceed"] is True

        # 2. search_assigned_list stays scoped to demo_rural_1
        search_res = client.post(
            "/api/v1/patients/resolve-identity",
            json={
                "persona_id": "demo_rural_1",
                "patient_ref": "A002",
                "action": "search_assigned_list",
                "search_query": "Lakshmi",
            },
        )
        assert search_res.status_code == 200
        results = search_res.json()["search_results"]
        assert len(results) == 2
        assert all(p["assigned_to"] == "demo_rural_1" for p in results)

        # 3. defer_visit returns status="deferred"
        defer_res = client.post(
            "/api/v1/patients/resolve-identity",
            json={
                "persona_id": "demo_rural_1",
                "patient_ref": "A002",
                "action": "defer_visit",
                "defer_note": "Patient not home",
            },
        )
        assert defer_res.status_code == 200
        assert defer_res.json()["status"] == "deferred"
        assert defer_res.json()["can_proceed"] is False


def test_android_identity_gate_contract():
    identity_dir = (
        Path(__file__).resolve().parents[2]
        / "android"
        / "app"
        / "src"
        / "main"
        / "java"
        / "com"
        / "asha"
        / "voicecopilot"
        / "identity"
    )
    kt_files = list(identity_dir.glob("*.kt"))
    assert len(kt_files) >= 2

    combined = "\n".join(f.read_text(encoding="utf-8") for f in kt_files)
    assert "ConfirmAndProceed" in combined
    assert "SearchAssignedList" in combined
    assert "DeferVisit" in combined
    assert "MIN_REQUIRED_IDENTIFIERS = 2" in combined
