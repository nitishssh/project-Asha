from pathlib import Path
from fastapi.testclient import TestClient

from backend.main import app


def test_list_demo_personas_includes_rural_and_urban_with_two_tap_budget():
    with TestClient(app) as client:
        res = client.get("/api/v1/personas")

    assert res.status_code == 200
    body = res.json()
    assert body["simulation_only"] is True
    assert body["max_taps_to_voice_capture"] == 2

    by_id = {p["persona_id"]: p for p in body["personas"]}
    assert "demo_rural_1" in by_id
    assert "demo_urban_1" in by_id
    assert by_id["demo_rural_1"]["is_demo"] is True
    assert by_id["demo_urban_1"]["is_demo"] is True
    assert by_id["demo_rural_1"]["assigned_household_count"] == 6
    assert by_id["demo_urban_1"]["assigned_household_count"] == 6


def test_select_rural_and_urban_personas_meet_two_tap_constraint():
    with TestClient(app) as client:
        for pid in ("demo_rural_1", "demo_urban_1"):
            res = client.post(f"/api/v1/personas/{pid}/select")
            assert res.status_code == 200
            body = res.json()
            assert body["simulation_only"] is True
            assert body["primary_patient_ref"] is not None
            assert body["taps_to_voice_capture"] <= 2


def test_select_unknown_persona_returns_404_cap6():
    with TestClient(app) as client:
        res = client.post("/api/v1/personas/unknown_id/select")

    assert res.status_code == 404
    detail = res.json()["detail"]
    assert detail["error"] == "persona_not_found"
    assert {"error", "detail", "fix", "recovery"}.issubset(detail.keys())


def test_android_demo_persona_contract():
    persona_dir = (
        Path(__file__).resolve().parents[2]
        / "android"
        / "app"
        / "src"
        / "main"
        / "java"
        / "com"
        / "asha"
        / "voicecopilot"
        / "persona"
    )
    kt_files = list(persona_dir.glob("*.kt"))
    assert len(kt_files) >= 2

    combined = "\n".join(f.read_text(encoding="utf-8") for f in kt_files)
    assert "MAX_TAPS_TO_VOICE_CAPTURE = 2" in combined
    assert "isDemo: Boolean = true" in combined or "isDemo = true" in combined
    assert "demo_rural_1" in combined
    assert "demo_urban_1" in combined
