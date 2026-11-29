import json
import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.routers.supervisor import get_supervisor_store
from backend.services.supervisor_store import SupervisorStore

RURAL_HEADERS = {
    "X-Actor-Id": "sup_rural_01",
    "X-Actor-Role": "supervisor",
    "X-Cluster-Scope": "cluster_rural_north",
}

ALL_PATIENT_REFS = ("A001", "A002", "A003", "A004", "U001", "U002")
RAW_UTTERANCES = (
    "Kunjinte bharam",
    "Feeding difficulty illaa",
    "BP 150 by 96",
    "Metformin 500mg daily",
    "Weight 3.4 kg",
    "BP 140 by 90",
)


@pytest.fixture()
def client():
    store = SupervisorStore(db_path=":memory:")
    app.dependency_overrides[get_supervisor_store] = lambda: store
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _assert_no_pii(payload: dict) -> None:
    serialized = json.dumps(payload)
    for ref in ALL_PATIENT_REFS:
        assert ref not in serialized, f"Leaked patient_ref {ref} in aggregate response"
    for utterance in RAW_UTTERANCES:
        assert utterance not in serialized, f"Leaked raw utterance '{utterance}' in response"


def _assert_cap6_error(response_json: dict) -> None:
    detail = response_json["detail"]
    assert {"error", "detail", "fix", "recovery"}.issubset(detail.keys())


def test_task_status_aggregate_and_filters(client: TestClient):
    res = client.get("/api/v1/supervisor/task-status", headers=RURAL_HEADERS)
    assert res.status_code == 200
    body = res.json()

    assert body["simulation_only"] is True
    assert body["clusters_scoped"] == ["cluster_rural_north"]
    assert body["total_visits"] == 4
    assert body["visits_by_status"] == {
        "completed": 1,
        "draft": 1,
        "deferred": 1,
        "needs_review": 1,
    }
    assert body["visits_by_programme"] == {"ssbsk": 2, "ncd": 2}
    assert body["visits_by_worker"] == {"demo_rural_1": 2, "demo_rural_2": 2}
    assert body["follow_up_tasks"] == {"pending": 2, "overdue": 1, "completed": 1}
    assert body["referrals"] == {
        "pending_ack": 1,
        "acknowledged": 1,
        "needs_clarification": 1,
        "closed": 0,
    }
    assert body["sync_jobs"] == {"synced": 1, "pending": 1, "failed": 1}
    assert body["reporting_completeness_pct"] == 25.0
    _assert_no_pii(body)

    # Filter by programme=ncd
    ncd_res = client.get(
        "/api/v1/supervisor/task-status?programme=ncd",
        headers=RURAL_HEADERS,
    )
    assert ncd_res.status_code == 200
    ncd_body = ncd_res.json()
    assert ncd_body["total_visits"] == 2
    assert ncd_body["visits_by_programme"] == {"ssbsk": 0, "ncd": 2}
    _assert_no_pii(ncd_body)

    # Filter by worker_id=demo_rural_1
    worker_res = client.get(
        "/api/v1/supervisor/task-status?worker_id=demo_rural_1",
        headers=RURAL_HEADERS,
    )
    assert worker_res.status_code == 200
    assert worker_res.json()["total_visits"] == 2
    assert worker_res.json()["visits_by_worker"] == {"demo_rural_1": 2}


def test_task_status_cluster_scoping_blocks_unauthorized_cluster(client: TestClient):
    res = client.get(
        "/api/v1/supervisor/task-status?cluster_id=cluster_urban_kochi",
        headers=RURAL_HEADERS,
    )
    assert res.status_code == 403
    _assert_cap6_error(res.json())


def test_documentation_gaps_and_filters(client: TestClient):
    res = client.get("/api/v1/supervisor/documentation-gaps", headers=RURAL_HEADERS)
    assert res.status_code == 200
    body = res.json()

    assert body["simulation_only"] is True
    assert body["clusters_scoped"] == ["cluster_rural_north"]
    assert body["total_gaps"] == 11
    assert body["summary_by_severity"] == {"high": 6, "medium": 2, "low": 3}

    gap_types = {g["gap_type"] for g in body["gaps"]}
    assert gap_types == {
        "unconfirmed_critical_field",
        "missing_required_field",
        "incomplete_draft",
        "unacknowledged_referral",
        "failed_sync",
    }
    _assert_no_pii(body)

    # Filter by severity=high and programme=ncd
    filtered = client.get(
        "/api/v1/supervisor/documentation-gaps?severity=high&programme=ncd",
        headers=RURAL_HEADERS,
    )
    assert filtered.status_code == 200
    f_body = filtered.json()
    assert f_body["total_gaps"] == 4
    assert all(g["severity"] == "high" and g["programme"] == "ncd" for g in f_body["gaps"])
    _assert_no_pii(f_body)


def test_case_detail_missing_auth_returns_401(client: TestClient):
    res = client.get("/api/v1/supervisor/cases/V002")
    assert res.status_code == 401
    _assert_cap6_error(res.json())


def test_case_detail_non_supervisor_role_returns_403(client: TestClient):
    res = client.get(
        "/api/v1/supervisor/cases/V002",
        headers={
            "X-Actor-Id": "demo_rural_1",
            "X-Actor-Role": "asha",
            "X-Cluster-Scope": "cluster_rural_north",
        },
    )
    assert res.status_code == 403
    _assert_cap6_error(res.json())


def test_case_detail_without_permission_logs_denied_audit(client: TestClient):
    res = client.get(
        "/api/v1/supervisor/cases/V002",
        headers={
            **RURAL_HEADERS,
            "X-Access-Reason": "Spot check",
        },
    )
    assert res.status_code == 403
    _assert_cap6_error(res.json())

    audit_res = client.get("/api/v1/supervisor/audit-events", headers=RURAL_HEADERS)
    assert audit_res.status_code == 200
    events = audit_res.json()["events"]
    assert len(events) == 1
    assert events[0]["outcome"] == "denied"
    assert events[0]["visit_id"] == "V002"
    assert events[0]["actor_id"] == "sup_rural_01"


def test_case_detail_missing_reason_returns_422_and_logs_denied(client: TestClient):
    res = client.get(
        "/api/v1/supervisor/cases/V002",
        headers={
            **RURAL_HEADERS,
            "X-Permissions": "case_detail:read",
        },
    )
    assert res.status_code == 422
    _assert_cap6_error(res.json())

    audit_res = client.get("/api/v1/supervisor/audit-events", headers=RURAL_HEADERS)
    events = audit_res.json()["events"]
    assert len(events) == 1
    assert events[0]["outcome"] == "denied"
    assert events[0]["reason"] == "missing_access_reason"


def test_case_detail_cross_cluster_returns_403_and_logs_denied(client: TestClient):
    # V005 belongs to cluster_urban_kochi
    res = client.get(
        "/api/v1/supervisor/cases/V005",
        headers={
            **RURAL_HEADERS,
            "X-Permissions": "case_detail:read",
            "X-Access-Reason": "Cross-cluster audit",
        },
    )
    assert res.status_code == 403
    _assert_cap6_error(res.json())

    # Visible to urban cluster audit log
    urban_audit = client.get(
        "/api/v1/supervisor/audit-events",
        headers={
            "X-Actor-Id": "sup_urban_01",
            "X-Actor-Role": "supervisor",
            "X-Cluster-Scope": "cluster_urban_kochi",
        },
    )
    assert urban_audit.status_code == 200
    events = urban_audit.json()["events"]
    assert len(events) == 1
    assert events[0]["outcome"] == "denied"
    assert events[0]["visit_id"] == "V005"
    assert events[0]["actor_id"] == "sup_rural_01"


def test_case_detail_authorized_returns_redacted_utterance_and_logs_granted(client: TestClient):
    res = client.get(
        "/api/v1/supervisor/cases/V002",
        headers={
            **RURAL_HEADERS,
            "X-Permissions": "case_detail:read",
            "X-Access-Reason": "Verify unconfirmed newborn weight gap",
        },
    )
    assert res.status_code == 200
    body = res.json()

    assert body["simulation_only"] is True
    assert body["visit_id"] == "V002"
    assert body["patient_ref"] == "A002"
    assert body["cluster_id"] == "cluster_rural_north"
    assert body["audit_id"].startswith("aud-")
    assert len(body["observations"]) == 2
    assert all(obs["utterance_excerpt"] == "[REDACTED]" for obs in body["observations"])
    assert "unconfirmed_critical_field:weight" in body["documentation_gap_flags"]
    assert "missing_required_field:feeding_difficulty" in body["documentation_gap_flags"]

    audit_res = client.get("/api/v1/supervisor/audit-events", headers=RURAL_HEADERS)
    assert audit_res.status_code == 200
    audit_body = audit_res.json()
    assert audit_body["simulation_only"] is True
    assert audit_body["total_events"] == 1
    assert audit_body["events"][0]["outcome"] == "granted"
    assert audit_body["events"][0]["id"] == body["audit_id"]
    assert audit_body["events"][0]["reason"] == "Verify unconfirmed newborn weight gap"


def test_case_detail_non_existent_visit_returns_404(client: TestClient):
    res = client.get(
        "/api/v1/supervisor/cases/V999",
        headers={
            **RURAL_HEADERS,
            "X-Permissions": "case_detail:read",
            "X-Access-Reason": "Checking missing record",
        },
    )
    assert res.status_code == 404
    _assert_cap6_error(res.json())
