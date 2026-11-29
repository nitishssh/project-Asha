import json
from pathlib import Path
from fastapi.testclient import TestClient

from backend.main import app

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"


def test_programme_field_fixtures_match_dx_contract():
    for filename in ("cbac_fields.json", "ssbsk_fields.json"):
        data = json.loads((FIXTURES_DIR / filename).read_text(encoding="utf-8"))
        assert data["schema_version"] == "1.0"
        assert data["simulation_only"] is True
        assert len(data["fields"]) >= 8
        for field in data["fields"]:
            assert {"name", "type", "unit", "required"}.issubset(field.keys())


def test_get_programme_form_templates_and_404():
    with TestClient(app) as client:
        ncd_res = client.get("/api/v1/forms/ncd")
        assert ncd_res.status_code == 200
        ncd_body = ncd_res.json()
        assert ncd_body["simulation_only"] is True
        assert ncd_body["schema_version"] == "1.0"
        assert ncd_body["required_count"] == 10
        assert ncd_body["optional_count"] == 5

        ssbsk_res = client.get("/api/v1/forms/ssbsk")
        assert ssbsk_res.status_code == 200
        ssbsk_body = ssbsk_res.json()
        assert ssbsk_body["simulation_only"] is True
        assert ssbsk_body["required_count"] == 7
        assert ssbsk_body["optional_count"] == 3

        unknown_res = client.get("/api/v1/forms/unknown")
        assert unknown_res.status_code == 404
        assert unknown_res.json()["detail"]["error"] == "unknown_programme"


def test_validate_ssbsk_complete_payload_passes():
    payload = {
        "entries": [
            {"field": "weight", "value": 3.1, "unit": "kg", "confirmed": True},
            {"field": "temperature", "value": 36.8, "unit": "C", "confirmed": True},
            {"field": "feeding_difficulty", "value": "absent", "confirmed": True},
            {"field": "umbilical_cord_status", "value": "normal", "confirmed": True},
            {"field": "skin_color_jaundice", "value": "absent", "confirmed": True},
            {"field": "lethargy_or_convulsions", "value": "absent", "confirmed": True},
            {"field": "date_of_visit", "value": "2026-11-30", "confirmed": True},
        ]
    }
    with TestClient(app) as client:
        res = client.post("/api/v1/forms/ssbsk/validate", json=payload)

    assert res.status_code == 200
    body = res.json()
    assert body["simulation_only"] is True
    assert body["valid_for_submission"] is True
    assert body["missing_required_fields"] == []
    assert body["unconfirmed_critical_fields"] == []


def test_validate_ncd_rules_not_assessed_critical_and_unknown_fields():
    payload = {
        "entries": [
            {"field": "age_bracket", "value": "50-59", "confirmed": True},
            {"field": "tobacco_use", "value": "never", "confirmed": True},
            {"field": "alcohol_use", "value": "no", "confirmed": True},
            {"field": "waist_circumference", "value": "not_assessed", "confirmed": True},
            {"field": "physical_activity", "value": "adequate", "confirmed": True},
            {"field": "family_history_ncd", "value": "unknown", "confirmed": True},
            {"field": "BP_systolic", "value": 140, "confirmed": False},
            {"field": "BP_diastolic", "value": 90, "confirmed": True},
            {"field": "facility_visit_occurred", "value": "yes", "confirmed": True},
            # date_of_visit missing; unknown_field added
            {"field": "unknown_field", "value": "123", "confirmed": True},
        ]
    }
    with TestClient(app) as client:
        res = client.post("/api/v1/forms/ncd/validate", json=payload)

    assert res.status_code == 200
    body = res.json()
    assert body["valid_for_submission"] is False
    assert "date_of_visit" in body["missing_required_fields"]
    assert "BP_systolic" in body["unconfirmed_critical_fields"]
    assert "waist_circumference" in body["not_assessed_fields"]
    assert "unknown_field" in body["unknown_fields"]


def test_validate_ssbsk_rejects_not_assessed_on_weight():
    payload = {
        "entries": [
            {"field": "weight", "value": "not_assessed", "confirmed": True},
        ]
    }
    with TestClient(app) as client:
        res = client.post("/api/v1/forms/ssbsk/validate", json=payload)

    assert res.status_code == 200
    body = res.json()
    assert body["valid_for_submission"] is False
    assert any(item["field"] == "weight" for item in body["invalid_fields"])


def test_android_programme_forms_contract():
    forms_dir = (
        Path(__file__).resolve().parents[2]
        / "android"
        / "app"
        / "src"
        / "main"
        / "java"
        / "com"
        / "asha"
        / "voicecopilot"
        / "forms"
    )
    kt_files = list(forms_dir.glob("*.kt"))
    assert len(kt_files) >= 3

    combined = "\n".join(f.read_text(encoding="utf-8") for f in kt_files)
    assert "schemaVersion" in combined
    assert "allowNotAssessed" in combined
    assert "critical" in combined
    assert "ssbsk" in combined
    assert "ncd" in combined
