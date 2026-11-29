from pathlib import Path
from fastapi.testclient import TestClient

from backend.main import app


def test_day_plan_returns_persona_scoped_sorted_visits():
    with TestClient(app) as client:
        res = client.get("/api/v1/day-plan?persona_id=demo_rural_1")

    assert res.status_code == 200
    body = res.json()
    assert body["simulation_only"] is True
    assert body["persona_id"] == "demo_rural_1"
    assert body["cache_source"] == "synthetic_fixture"
    assert "last_synced_utc" in body

    visits = body["visits"]
    assert len(visits) == 6
    assert all(v["patient_ref"].startswith("A") for v in visits)
    assert body["counts"]["total"] == 6
    assert body["counts"]["overdue"] == 2
    assert body["counts"]["by_programme"] == {"ssbsk": 3, "ncd": 3}

    # Overdue items appear before non-overdue; high priority before medium/low
    assert visits[0]["is_overdue"] is True
    assert visits[1]["is_overdue"] is True
    assert visits[2]["is_overdue"] is False
    assert visits[2]["priority"] == "high"
    assert visits[-1]["priority"] == "low"


def test_day_plan_filters_by_programme_overdue_and_facility():
    with TestClient(app) as client:
        ssbsk_res = client.get("/api/v1/day-plan?persona_id=demo_rural_1&programme=ssbsk")
        assert ssbsk_res.status_code == 200
        assert all(v["programme"] == "ssbsk" for v in ssbsk_res.json()["visits"])

        overdue_res = client.get("/api/v1/day-plan?persona_id=demo_rural_1&overdue_only=true")
        assert overdue_res.status_code == 200
        assert len(overdue_res.json()["visits"]) == 2
        assert all(v["is_overdue"] is True for v in overdue_res.json()["visits"])

        facility_res = client.get(
            "/api/v1/day-plan?persona_id=demo_urban_1&ward_or_facility=PHC%20Kochi%20North"
        )
        assert facility_res.status_code == 200
        assert len(facility_res.json()["visits"]) == 3
        assert all(
            "PHC Kochi North" in v["ward_or_facility"]
            for v in facility_res.json()["visits"]
        )


def test_day_plan_unknown_persona_returns_404_cap6():
    with TestClient(app) as client:
        res = client.get("/api/v1/day-plan?persona_id=unknown_worker")

    assert res.status_code == 404
    detail = res.json()["detail"]
    assert detail["error"] == "unknown_persona"
    assert {"error", "detail", "fix", "recovery"}.issubset(detail.keys())


def test_android_day_plan_contract():
    day_plan_dir = (
        Path(__file__).resolve().parents[2]
        / "android"
        / "app"
        / "src"
        / "main"
        / "java"
        / "com"
        / "asha"
        / "voicecopilot"
        / "dayplan"
    )
    kt_files = list(day_plan_dir.glob("*.kt"))
    assert len(kt_files) >= 3

    combined = "\n".join(f.read_text(encoding="utf-8") for f in kt_files)
    assert "priorityRationale" in combined
    assert "lastSyncedUtc" in combined
    assert "isOverdue" in combined
    assert "wardOrFacility" in combined
    assert "programme" in combined
