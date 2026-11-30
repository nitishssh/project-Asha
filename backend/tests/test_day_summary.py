from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from backend import db
from backend.main import app
from backend.routers import day_plan, drafts, patients, referrals, sync


def login(client, email, password):
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def rural(client):
    return login(client, "asha.rural@example.demo", "demo-rural-123")


def urban(client):
    return login(client, "asha.urban@example.demo", "demo-urban-123")


def anm(client):
    return login(client, "anm.demo@example.demo", "demo-anm-123")


@pytest.fixture(autouse=True)
def reset_runtime_services(tmp_path, monkeypatch):
    # Drafts and referrals live in SQLite, so each test also gets its own database.
    monkeypatch.setenv("ASHA_DB_PATH", str(tmp_path / "asha.db"))
    db.get_database.cache_clear()
    for getter in (
        day_plan.get_day_plan_service,
        patients.get_patient_identity_service,
        drafts.get_draft_review_service,
        referrals.get_referral_service,
        sync.get_sync_service,
    ):
        getter.cache_clear()
    yield
    for getter in (
        day_plan.get_day_plan_service,
        patients.get_patient_identity_service,
        drafts.get_draft_review_service,
        referrals.get_referral_service,
        sync.get_sync_service,
    ):
        getter.cache_clear()
    db.get_database.cache_clear()


def test_day_summary_initial_state_and_persona_validation_cap6():
    with TestClient(app) as client:
        asha = rural(client)
        res = client.get("/api/v1/day-summary", headers=asha)
        assert res.status_code == 200
        body = res.json()
        assert body["simulation_only"] is True
        assert body["schema_version"] == "1.0"
        assert body["last_synced_utc"] is None
        assert body["totals"]["assigned_total"] == 6
        assert body["totals"]["completed"] == 0
        assert body["totals"]["deferred"] == 0
        assert body["totals"]["draft"] == 0
        assert body["totals"]["follow_up"] == 0
        assert body["totals"]["referral"] == 0
        assert body["totals"]["failed_sync"] == 0
        assert body["totals"]["queued_offline"] == 0

        # Login required; another worker's summary can't be requested by id; ANMs have no summary.
        assert client.get("/api/v1/day-summary").status_code == 401
        other = client.get("/api/v1/day-summary?persona_id=demo_urban_1", headers=asha)
        assert other.status_code == 200 and other.json()["persona_id"] == "demo_rural_1"
        assert client.get("/api/v1/day-summary", headers=anm(client)).status_code == 403


def test_day_summary_reconciles_all_totals_with_strict_persona_isolation():
    with TestClient(app) as client:
        asha = rural(client)
        # 1. Defer A001 via identity correction path
        defer_res = client.post(
            "/api/v1/patients/resolve-identity",
            json={
                "persona_id": "demo_rural_1",
                "patient_ref": "A001",
                "action": "defer_visit",
                "defer_note": "Family away at PHC",
            },
        )
        assert defer_res.status_code == 200

        # 2. Create an incomplete draft for A002
        draft_res = client.post(
            "/api/v1/drafts/review",
            headers=asha,
            json={
                "patient_reference": "A002",
                "programme": "ncd",
                "utterance_excerpt": "BP 142 by 92",
                "observations": [
                    {
                        "field": "BP_systolic",
                        "value": "142",
                        "unit": "mmHg",
                        "source": "spoken",
                        "needs_confirmation": True,
                    }
                ],
                "risk_flags": ["BP_systolic"],
            },
        )
        assert draft_res.status_code == 200

        # 3. Create 2 referrals (1 pending_ack, 1 needs_clarification)
        ref1 = client.post(
            "/api/v1/referrals",
            headers=asha,
            json={
                "visit_id": "V-R03",
                "patient_ref": "A003",
                "programme": "ncd",
                "review_status": "ready_to_submit",
                "explicit_asha_approval": True,
                "reviewed_observations": [{"field": "BP_systolic", "value": "150", "unit": "mmHg"}],
                "referral_reason": "Elevated BP check",
                "urgency": "priority",
            },
        )
        assert ref1.status_code == 200

        ref2 = client.post(
            "/api/v1/referrals",
            headers=asha,
            json={
                "visit_id": "V-R04",
                "patient_ref": "A004",
                "programme": "ssbsk",
                "review_status": "ready_to_submit",
                "explicit_asha_approval": True,
                "reviewed_observations": [{"field": "weight", "value": "2.2", "unit": "kg"}],
                "referral_reason": "Low newborn weight follow-up",
                "urgency": "urgent",
            },
        )
        assert ref2.status_code == 200
        ref2_id = ref2.json()["referral_id"]
        reviewer = anm(client)
        assert (
            client.patch(
                f"/api/v1/referrals/{ref2_id}/status",
                headers=reviewer,
                json={"new_status": "acknowledged"},
            ).status_code
            == 200
        )
        assert (
            client.patch(
                f"/api/v1/referrals/{ref2_id}/status",
                headers=reviewer,
                json={
                    "new_status": "needs_clarification",
                    "note": "Repeat weight on calibrated scale",
                },
            ).status_code
            == 200
        )

        # 4. Failed sync job with a proposed follow_up action
        fail_res = client.post(
            "/api/v1/sync/jobs",
            headers=asha,
            json={
                "visit_id": "V-R05",
                "patient_ref": "A005",
                "programme": "ncd",
                "idempotency_key": "A005:2026-11-30:ncd:550e8400-e29b-41d4-a716-446655440001",
                "offline": False,
                "simulated_outcome": "simulation_failed",
                "failure_reason": "SHAILI simulator returned HTTP 503",
                "payload": {
                    "actions_proposed": [
                        {"action_type": "follow_up", "target": "recheck_bp_48h", "params": {}}
                    ]
                },
            },
        )
        assert fail_res.status_code == 200
        assert fail_res.json()["status"] == "simulation_failed"

        # 5. Offline queued sync job (must NEVER count as completed or delivered)
        offline_res = client.post(
            "/api/v1/sync/jobs",
            headers=asha,
            json={
                "visit_id": "V-R06",
                "patient_ref": "A006",
                "programme": "ssbsk",
                "idempotency_key": "A006:2026-11-30:ssbsk:550e8400-e29b-41d4-a716-446655440002",
                "offline": True,
            },
        )
        assert offline_res.status_code == 200
        assert offline_res.json()["status"] == "queued_offline"

        # 6. Delivered sync job
        delivered_res = client.post(
            "/api/v1/sync/jobs",
            headers=asha,
            json={
                "visit_id": "V-R03",
                "patient_ref": "A003",
                "programme": "ncd",
                "idempotency_key": "A003:2026-11-30:ncd:550e8400-e29b-41d4-a716-446655440003",
                "offline": False,
                "simulated_outcome": "simulation_delivered",
            },
        )
        assert delivered_res.status_code == 200

        summary_res = client.get("/api/v1/day-summary", headers=asha)
        assert summary_res.status_code == 200
        summary = summary_res.json()
        totals = summary["totals"]
        assert totals["assigned_total"] == 6
        assert totals["completed"] == 1
        assert totals["deferred"] == 1
        assert totals["draft"] == 1
        assert totals["drafts_needs_review"] == 1
        assert totals["follow_up"] == 1
        assert totals["referral"] == 2
        assert totals["referrals_unresolved"] == 2
        assert totals["referral_by_status"]["pending_ack"] == 1
        assert totals["referral_by_status"]["needs_clarification"] == 1
        assert totals["failed_sync"] == 1
        assert totals["queued_offline"] == 1
        assert totals["simulation_delivered"] == 1
        assert summary["last_synced_utc"] is not None

        items = summary["reconciliation_items"]
        assert len(items["failed_sync_jobs"]) == 1
        assert items["failed_sync_jobs"][0]["error_detail"] == "SHAILI simulator returned HTTP 503"
        assert len(items["queued_offline_jobs"]) == 1

        # Cross-persona isolation check
        urban_res = client.get("/api/v1/day-summary", headers=urban(client))
        assert urban_res.status_code == 200
        urban_totals = urban_res.json()["totals"]
        assert urban_totals["completed"] == 0
        assert urban_totals["deferred"] == 0
        assert urban_totals["draft"] == 0
        assert urban_totals["referral"] == 0
        assert urban_totals["failed_sync"] == 0
        assert urban_totals["queued_offline"] == 0


def test_sync_retry_preserves_idempotency_key_and_validates_cap6():
    key = "A005:2026-11-30:ncd:550e8400-e29b-41d4-a716-446655440099"
    with TestClient(app) as client:
        asha = rural(client)
        # Invalid key date (not UTC ISO calendar date) -> 422 CAP6
        bad_key = client.post(
            "/api/v1/sync/jobs",
            headers=asha,
            json={
                "visit_id": "V-R05",
                "patient_ref": "A005",
                "programme": "ncd",
                "idempotency_key": "A005:30/11/2026:ncd:550e8400-e29b-41d4-a716-446655440099",
                "offline": False,
            },
        )
        assert bad_key.status_code == 422
        assert bad_key.json()["detail"]["error"] == "invalid_idempotency_key"

        # Create failed job
        failed = client.post(
            "/api/v1/sync/jobs",
            headers=asha,
            json={
                "visit_id": "V-R05",
                "patient_ref": "A005",
                "programme": "ncd",
                "idempotency_key": key,
                "offline": False,
                "simulated_outcome": "simulation_failed",
            },
        )
        assert failed.status_code == 200
        job_id = failed.json()["job_id"]

        # Duplicate submit returns deduplicated existing job
        dup = client.post(
            "/api/v1/sync/jobs",
            headers=asha,
            json={
                "visit_id": "V-R05",
                "patient_ref": "A005",
                "programme": "ncd",
                "idempotency_key": key,
                "offline": False,
            },
        )
        assert dup.status_code == 200
        assert dup.json()["deduplicated"] is True
        assert dup.json()["job_id"] == job_id

        other_persona_retry = client.post(
            f"/api/v1/sync/jobs/{job_id}/retry",
            headers=urban(client),
            json={},
        )
        assert other_persona_retry.status_code == 404

        # Offline retry blocked with CAP6 error
        offline_retry = client.post(
            f"/api/v1/sync/jobs/{job_id}/retry",
            headers=asha,
            json={"offline": True},
        )
        assert offline_retry.status_code == 422
        assert offline_retry.json()["detail"]["error"] == "offline_retry_blocked"

        # Online retry succeeds while preserving exact idempotency_key
        ok_retry = client.post(
            f"/api/v1/sync/jobs/{job_id}/retry",
            headers=asha,
            json={"simulated_outcome": "simulation_delivered"},
        )
        assert ok_retry.status_code == 200
        retried = ok_retry.json()
        assert retried["idempotency_key"] == key
        assert retried["retry_count"] == 1
        assert retried["status"] == "simulation_delivered"
        assert retried["error_detail"] is None

        # Day summary updates accordingly
        summary = client.get("/api/v1/day-summary", headers=asha).json()
        assert summary["totals"]["failed_sync"] == 0
        assert summary["totals"]["completed"] == 1


def test_day_summary_export_json_and_text_with_provenance():
    with TestClient(app) as client:
        asha = rural(client)
        client.post(
            "/api/v1/sync/jobs",
            headers=asha,
            json={
                "visit_id": "V-R01",
                "patient_ref": "A001",
                "programme": "ssbsk",
                "idempotency_key": "A001:2026-11-30:ssbsk:550e8400-e29b-41d4-a716-446655440010",
                "offline": True,
            },
        )

        json_res = client.get("/api/v1/day-summary/export?format=json", headers=asha)
        assert json_res.status_code == 200
        payload = json_res.json()
        assert payload["simulation_only"] is True
        assert payload["schema_version"] == "1.0"
        assert "SIMULATION ONLY" in payload["disclaimer"]
        assert payload["last_synced_utc"] is None
        assert payload["totals"]["queued_offline"] == 1
        assert "Queued offline (NOT synced): 1" in payload["export_text"]

        txt_res = client.get("/api/v1/day-summary/export?format=text", headers=asha)
        assert txt_res.status_code == 200
        assert txt_res.headers["content-type"].startswith("text/plain")
        assert "SIMULATION ONLY" in txt_res.text
        assert "Failed syncs: 0" in txt_res.text


def test_android_day_summary_contract():
    root = (
        Path(__file__).resolve().parents[2]
        / "android"
        / "app"
        / "src"
        / "main"
        / "java"
        / "com"
        / "asha"
        / "voicecopilot"
    )
    day_summary_dir = root / "daysummary"
    kt_files = list(day_summary_dir.glob("*.kt"))
    assert len(kt_files) >= 2

    combined = "\n".join(f.read_text(encoding="utf-8") for f in kt_files)
    for token in (
        "DaySummaryTotals",
        "DaySummaryReconciler",
        "completed",
        "deferred",
        "draft",
        "followUp",
        "referralTotal",
        "failedSync",
        "queuedOffline",
        "simulationOnly",
        "SIMULATION ONLY",
    ):
        assert token in combined

    persona_models = (root / "persona" / "DemoPersonaModels.kt").read_text(encoding="utf-8")
    assert "DAY_SUMMARY" in persona_models

    offline_dao = (root / "storage" / "OfflineDao.kt").read_text(encoding="utf-8")
    assert "getFailedSyncJobs" in offline_dao
    assert "getVisitsForWorker" in offline_dao


def test_sync_requires_login_and_own_caseload():
    job = {
        "visit_id": "V-U01", "patient_ref": "U001", "programme": "ssbsk",
        "idempotency_key": "U001:2026-11-30:ssbsk:550e8400-e29b-41d4-a716-446655440077",
    }
    with TestClient(app) as client:
        assert client.post("/api/v1/sync/jobs", json=job).status_code == 401
        assert client.get("/api/v1/sync/jobs").status_code == 401
        # U001 belongs to the urban ASHA.
        res = client.post("/api/v1/sync/jobs", headers=rural(client), json=job)
        assert res.status_code == 403
        assert res.json()["detail"]["error"] == "cross_persona_access_denied"
        # A body persona_id is ignored: the job belongs to whoever is logged in.
        own = client.post("/api/v1/sync/jobs", headers=urban(client), json={**job, "persona_id": "demo_rural_1"})
        assert own.status_code == 200 and own.json()["persona_id"] == "demo_urban_1"
