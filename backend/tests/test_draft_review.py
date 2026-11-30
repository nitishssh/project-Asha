from pathlib import Path
from fastapi.testclient import TestClient

from backend.main import app


def _login(client, persona="rural"):
    res = client.post("/api/v1/auth/login", json={
        "email": f"asha.{persona}@example.demo", "password": f"demo-{persona}-123",
    })
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_create_draft_review_populates_not_captured_and_preserves_utterance():
    with TestClient(app) as client:
        headers = _login(client)
        res = client.post(
            "/api/v1/drafts/review",
            headers=headers,
            json={
                "patient_reference": "A001",
                "programme": "ssbsk",
                "utterance_excerpt": "കുഞ്ഞിന്റെ ഭാരം രണ്ട് കിലോ എണ്ണൂറ് ഗ്രാം",
                "observations": [
                    {
                        "field": "weight",
                        "value": "2.8",
                        "unit": "kg",
                        "source": "spoken",
                        "needs_confirmation": True,
                    }
                ],
                "risk_flags": [],
            },
        )

    assert res.status_code == 200
    body = res.json()
    assert body["simulation_only"] is True
    assert body["schema_version"] == "1.0"
    assert body["utterance_excerpt"] == "കുഞ്ഞിന്റെ ഭാരം രണ്ട് കിലോ എണ്ണൂറ് ഗ്രാം"
    assert body["review_status"] == "needs_review"
    assert "weight" in body["unconfirmed_critical_fields"]
    assert "feeding_difficulty" in body["missing_required_fields"]

    by_field = {f["field"]: f for f in body["fields"]}
    assert by_field["weight"]["value"] == "2.8"
    assert by_field["feeding_difficulty"]["status"] == "not_captured"
    assert by_field["feeding_difficulty"]["display_value"] == "Not captured"


def test_edit_and_confirm_draft_fields_transitions_to_ready_to_submit():
    with TestClient(app) as client:
        headers = _login(client)
        create_res = client.post(
            "/api/v1/drafts/review",
            headers=headers,
            json={
                "patient_reference": "A001",
                "programme": "ssbsk",
                "utterance_excerpt": "Weight 2.8 kg",
                "observations": [
                    {
                        "field": "weight",
                        "value": "2.8",
                        "unit": "kg",
                        "source": "spoken",
                        "needs_confirmation": True,
                    }
                ],
            },
        )
        draft_id = create_res.json()["draft_id"]

        # Edit weight -> status="edited", original_value="2.8", edit_history appended
        edit_res = client.patch(
            f"/api/v1/drafts/{draft_id}/fields",
            headers=headers,
            json={
                "field": "weight",
                "value": "2.9",
                "confirm": False,
            },
        )
        assert edit_res.status_code == 200
        edit_body = edit_res.json()
        weight_field = next(f for f in edit_body["fields"] if f["field"] == "weight")
        assert weight_field["value"] == "2.9"
        assert weight_field["status"] == "edited"
        assert weight_field["original_value"] == "2.8"
        assert weight_field["needs_confirmation"] is True
        assert len(edit_body["edit_history"]) == 1

        # Fill remaining required fields & confirm critical fields
        for fname, val in [
            ("weight", "2.9"),
            ("temperature", "36.8"),
            ("feeding_difficulty", "absent"),
            ("umbilical_cord_status", "normal"),
            ("skin_color_jaundice", "absent"),
            ("lethargy_or_convulsions", "absent"),
            ("date_of_visit", "2026-11-30"),
        ]:
            patch_res = client.patch(
                f"/api/v1/drafts/{draft_id}/fields",
                headers=headers,
                json={
                    "field": fname,
                    "value": val,
                    "confirm": True,
                },
            )
            assert patch_res.status_code == 200

        final_res = client.get(f"/api/v1/drafts/{draft_id}", headers=headers)
        assert final_res.status_code == 200
        final_body = final_res.json()
        assert final_body["review_status"] == "ready_to_submit"
        assert final_body["missing_required_fields"] == []
        assert final_body["unconfirmed_critical_fields"] == []

        confirmed_weight = next(f for f in final_body["fields"] if f["field"] == "weight")
        assert confirmed_weight["confirmed_at"] is not None
        assert confirmed_weight["confirmed_by"] == "demo_rural_1"


def test_missing_draft_id_returns_404_cap6():
    with TestClient(app) as client:
        headers = _login(client)
        res = client.get("/api/v1/drafts/drf-nonexistent", headers=headers)
    assert res.status_code == 404
    detail = res.json()["detail"]
    assert detail["error"] == "draft_not_found"
    assert {"error", "detail", "fix", "recovery"}.issubset(detail.keys())


def test_android_draft_review_contract():
    review_dir = (
        Path(__file__).resolve().parents[2]
        / "android"
        / "app"
        / "src"
        / "main"
        / "java"
        / "com"
        / "asha"
        / "voicecopilot"
        / "review"
    )
    kt_files = list(review_dir.glob("*.kt"))
    assert len(kt_files) >= 2

    combined = "\n".join(f.read_text(encoding="utf-8") for f in kt_files)
    assert "utteranceExcerpt" in combined
    assert "Not captured" in combined
    assert "confirmedAtUtc" in combined
    assert "confirmedBy" in combined
    assert "editHistory" in combined
