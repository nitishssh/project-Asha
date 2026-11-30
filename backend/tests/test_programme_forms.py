import json
from pathlib import Path
import re
from fastapi.testclient import TestClient

from backend.main import app

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"
REPO_ROOT = Path(__file__).resolve().parents[2]


def _ncd_base_entries(sex: str = "female", waist: str | float = 78) -> list[dict]:
    return [
        {"field": "sex", "value": sex, "confirmed": True},
        {"field": "age_bracket", "value": "30-39", "confirmed": True},
        {"field": "tobacco_use", "value": "never", "confirmed": True},
        {"field": "alcohol_use", "value": "no", "confirmed": True},
        {"field": "waist_circumference", "value": waist, "confirmed": True},
        {"field": "physical_activity", "value": "adequate", "confirmed": True},
        {"field": "family_history_ncd", "value": "no", "confirmed": True},
        {"field": "BP_systolic", "value": 122, "confirmed": True},
        {"field": "BP_diastolic", "value": 80, "confirmed": True},
        {"field": "facility_visit_occurred", "value": "yes", "confirmed": True},
        {"field": "date_of_visit", "value": "2026-11-30", "confirmed": True},
    ]


def test_programme_field_fixtures_match_dx_contract_and_nhm_cbac_sections():
    for filename in ("cbac_fields.json", "ssbsk_fields.json"):
        data = json.loads((FIXTURES_DIR / filename).read_text(encoding="utf-8"))
        assert data["schema_version"] == "1.0"
        assert data["simulation_only"] is True
        assert len(data["fields"]) >= 8
        for field in data["fields"]:
            assert {"name", "type", "unit", "required"}.issubset(field.keys())

    cbac = json.loads((FIXTURES_DIR / "cbac_fields.json").read_text(encoding="utf-8"))
    assert "nhm_source" in cbac
    assert "§5" in cbac["nhm_source"]["section"]
    assert cbac["part_a_scoring"]["max_score"] == 10
    assert cbac["part_a_scoring"]["high_risk_threshold"] == 4

    sections = {f["cbac_section"] for f in cbac["fields"]}
    assert sections == {
        "demographics",
        "part_a_risk_assessment",
        "part_b1_early_detection",
        "part_b2_women_only",
        "part_c_copd_exposure",
        "ncd_follow_up",
    }

    part_b_fields = [
        f for f in cbac["fields"] if f["cbac_section"] in ("part_b1_early_detection", "part_b2_women_only")
    ]
    assert len(part_b_fields) == 10
    assert all(f["referral_trigger"] == ["yes"] for f in part_b_fields)
    women_only = [f for f in cbac["fields"] if f.get("applicability") == "women_only"]
    assert len(women_only) == 3
    assert all("not_applicable" in f["allowed_values"] for f in women_only)


def test_get_programme_form_templates_and_404():
    with TestClient(app) as client:
        ncd_res = client.get("/api/v1/forms/ncd")
        assert ncd_res.status_code == 200
        ncd_body = ncd_res.json()
        assert ncd_body["simulation_only"] is True
        assert ncd_body["schema_version"] == "1.0"
        assert ncd_body["required_count"] == 10
        assert ncd_body["optional_count"] == 18
        assert ncd_body["part_a_scoring"]["high_risk_threshold"] == 4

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
    assert body["cbac_assessment"] is None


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
    assert body["cbac_assessment"]["score_complete"] is False
    assert "waist_circumference" in body["cbac_assessment"]["missing_for_scoring"]
    assert "family_history_ncd" in body["cbac_assessment"]["missing_for_scoring"]


def test_cbac_part_a_scoring_sex_specific_waist_and_part_b_triggers():
    with TestClient(app) as client:
        # Low-risk female (score 0) with Part C COPD exposure and B2 answered 'no'
        low_res = client.post(
            "/api/v1/forms/ncd/validate",
            json={
                "entries": _ncd_base_entries(sex="female", waist=80)
                + [
                    {"field": "symptom_breast_lump_or_discharge", "value": "no", "confirmed": True},
                    {"field": "cooking_fuel_type", "value": "biomass_firewood_dung_coal", "confirmed": True},
                ]
            },
        )
        assert low_res.status_code == 200
        low_cbac = low_res.json()["cbac_assessment"]
        assert low_cbac["part_a_score"] == 0
        assert low_cbac["high_risk_flagged"] is False
        assert low_cbac["score_complete"] is True
        assert low_cbac["part_b_referral_triggers"] == []
        assert low_cbac["referral_recommended"] is False

        # Male with 88 cm waist (0 pts for male <=90 cm) vs Female 88 cm waist (1 pt for 81-90 cm)
        male_res = client.post(
            "/api/v1/forms/ncd/validate",
            json={
                "entries": _ncd_base_entries(sex="male", waist=88)
                + [{"field": "symptom_breast_lump_or_discharge", "value": "not_applicable", "confirmed": True}]
            },
        )
        assert male_res.status_code == 200
        assert male_res.json()["valid_for_submission"] is True
        assert male_res.json()["cbac_assessment"]["part_a_score"] == 0

        # High-risk female: age 60+ (2) + daily tobacco (2) + waist 95 (2) + family history yes (2) = 8 > 4
        # plus Part B1 TB trigger
        high_res = client.post(
            "/api/v1/forms/ncd/validate",
            json={
                "entries": [
                    {"field": "sex", "value": "female", "confirmed": True},
                    {"field": "age_bracket", "value": "60+", "confirmed": True},
                    {"field": "tobacco_use", "value": "daily", "confirmed": True},
                    {"field": "alcohol_use", "value": "no", "confirmed": True},
                    {"field": "waist_circumference", "value": 95, "confirmed": True},
                    {"field": "physical_activity", "value": "adequate", "confirmed": True},
                    {"field": "family_history_ncd", "value": "yes", "confirmed": True},
                    {"field": "symptom_cough_over_2_weeks", "value": "yes", "confirmed": True},
                    {"field": "BP_systolic", "value": 144, "confirmed": True},
                    {"field": "BP_diastolic", "value": 92, "confirmed": True},
                    {"field": "facility_visit_occurred", "value": "no", "confirmed": True},
                    {"field": "date_of_visit", "value": "2026-11-30", "confirmed": True},
                ]
            },
        )
        assert high_res.status_code == 200
        high_cbac = high_res.json()["cbac_assessment"]
        assert high_cbac["part_a_score"] == 8
        assert high_cbac["high_risk_flagged"] is True
        assert high_cbac["score_complete"] is True
        assert high_cbac["part_b_referral_triggers"] == ["symptom_cough_over_2_weeks"]
        assert high_cbac["referral_recommended"] is True


def test_cbac_rejects_women_only_positive_trigger_when_sex_is_male():
    with TestClient(app) as client:
        res = client.post(
            "/api/v1/forms/ncd/validate",
            json={
                "entries": _ncd_base_entries(sex="male", waist=88)
                + [{"field": "symptom_breast_lump_or_discharge", "value": "yes", "confirmed": True}]
            },
        )
    assert res.status_code == 200
    body = res.json()
    assert body["valid_for_submission"] is False
    assert any(item["field"] == "symptom_breast_lump_or_discharge" for item in body["invalid_fields"])


def test_cbac_missing_sex_prevents_waist_score_fabrication():
    entries = [e for e in _ncd_base_entries(sex="female", waist=88) if e["field"] != "sex"]
    with TestClient(app) as client:
        res = client.post("/api/v1/forms/ncd/validate", json={"entries": entries})
    assert res.status_code == 200
    cbac = res.json()["cbac_assessment"]
    assert cbac["score_complete"] is False
    assert cbac["missing_for_scoring"] == ["sex"]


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


def test_ncd_draft_review_works_with_expanded_cbac_fixture():
    with TestClient(app) as client:
        login = client.post("/api/v1/auth/login", json={
            "email": "asha.rural@example.demo", "password": "demo-rural-123",
        })
        res = client.post(
            "/api/v1/drafts/review",
            headers={"Authorization": f"Bearer {login.json()['access_token']}"},
            json={
                "patient_reference": "A002",
                "programme": "ncd",
                "utterance_excerpt": "BP 140 by 90, cough more than 2 weeks",
                "observations": [
                    {"field": "BP_systolic", "value": "140", "unit": "mmHg", "source": "spoken", "needs_confirmation": True},
                    {"field": "symptom_cough_over_2_weeks", "value": "yes", "unit": "", "source": "spoken", "needs_confirmation": False},
                ],
            },
        )
    assert res.status_code == 200
    body = res.json()
    assert len(body["fields"]) == 28
    assert "BP_systolic" in body["unconfirmed_critical_fields"]
    by_field = {f["field"]: f for f in body["fields"]}
    assert by_field["symptom_cough_over_2_weeks"]["value"] == "yes"
    assert by_field["age_bracket"]["display_value"] == "Not captured"


def test_android_and_pwa_cbac_fields_parity():
    cbac = json.loads((FIXTURES_DIR / "cbac_fields.json").read_text(encoding="utf-8"))
    expected_names = [f["name"] for f in cbac["fields"]]

    forms_dir = (
        REPO_ROOT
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

    combined_kt = "\n".join(f.read_text(encoding="utf-8") for f in kt_files)
    assert "schemaVersion" in combined_kt
    assert "allowNotAssessed" in combined_kt
    assert "critical" in combined_kt
    assert "ssbsk" in combined_kt
    assert "ncd" in combined_kt
    assert "computeCbacAssessment" in combined_kt

    templates_kt = (forms_dir / "ProgrammeTemplates.kt").read_text(encoding="utf-8")
    ncd_section_kt = templates_kt.split("val ncdTemplate", 1)[1]
    for name in expected_names:
        assert f'"{name}"' in ncd_section_kt, f"Missing CBAC field in Android ProgrammeTemplates.kt: {name}"

    pwa_forms = (REPO_ROOT / "pwa" / "src" / "data" / "programmeForms.ts").read_text(encoding="utf-8")
    ncd_section_ts = pwa_forms.split("export const NCD_CBAC_TEMPLATE", 1)[1].split("export function", 1)[0]
    ts_names = re.findall(r'name:\s*"([^"]+)"', ncd_section_ts)
    assert ts_names == expected_names
