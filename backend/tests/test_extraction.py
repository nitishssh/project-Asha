import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.routers.extraction import get_extractor
import backend.routers.extraction as extraction_router


@pytest.fixture
def client():
    # These cases cover the offline regex rules, even when a Claude key is set.
    app.dependency_overrides[get_extractor] = lambda: None
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.pop(get_extractor, None)


@pytest.fixture
def rural_headers(client):
    response = client.post("/api/v1/auth/login", json={
        "email": "asha.rural@example.demo", "password": "demo-rural-123",
    })
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


BP_EMPTY = {"BP_systolic": None, "BP_diastolic": None}


@pytest.mark.parametrize("programme, reference, note, expected", [
    ("newborn", "SYN-NB-001", "കുഞ്ഞിന്റെ ഭാരം 3.2 kg ആണ്", {"weight": "3.2"}),
    ("ncd", "SYN-NCD-002", "ഇന്നത്തെ BP 120/80 mmHg ആണ്", {"BP_systolic": "120", "BP_diastolic": "80"}),
    ("ncd", "SYN-NCD-002", "BP 120/80 mmHg അല്ല, 140/90 mmHg ആണ്", BP_EMPTY),
    ("ncd", "SYN-NCD-002", "ഇന്നത്തെ BP 120/80 ആണ്", BP_EMPTY),
    ("newborn", "SYN-NB-001", "കുഞ്ഞിന്റെ ഭാരം 3.2 ആണ്", {"weight": None}),
])
def test_measurement_drafts(client, rural_headers, programme, reference, note, expected):
    response = client.post("/api/v1/extract", headers=rural_headers, json={
        "programme": programme, "patient_reference": reference, "utterance": note,
    })
    assert response.status_code == 200
    body = response.json()
    assert body["fields"] == expected
    assert body["needs_confirmation"] == list(expected)
    assert body["missing_required_fields"] == [k for k, v in expected.items() if v is None]
    assert body["simulation_only"]
    assert body["schema_version"] == "1.0"
    assert body["extractor"] == "rules"


@pytest.mark.parametrize("reference, programme, status", [
    ("A001", "newborn", 200),   # demo rural caseload from households.json
    ("A002", "ncd", 200),
    ("A002", "newborn", 422),   # wrong programme for the patient
    ("U001", "newborn", 404),   # urban patient, rural worker
])
def test_demo_caseload_is_assigned(client, rural_headers, reference, programme, status):
    response = client.post("/api/v1/extract", headers=rural_headers, json={
        "programme": programme, "patient_reference": reference, "utterance": "3.2 kg",
    })
    assert response.status_code == status


def test_extraction_checks_worker_assignment_and_programme(client, rural_headers):
    body = {"programme": "newborn", "patient_reference": "SYN-NB-001", "utterance": "3.2 kg"}
    assert client.post("/api/v1/extract", json=body).status_code == 401
    for changes, status in [
        ({"patient_reference": "SYN-NB-003"}, 404),
        ({"programme": "ncd"}, 422),
        ({"utterance": " "}, 422),
    ]:
        assert client.post("/api/v1/extract", headers=rural_headers,
                           json={**body, **changes}).status_code == status


def test_extraction_rate_limit_returns_retryable_429(client, rural_headers, monkeypatch):
    monkeypatch.setattr(extraction_router, "_RATE_LIMIT", 2)
    extraction_router._extract_calls.clear()
    body = {"programme": "newborn", "patient_reference": "SYN-NB-001", "utterance": "3.2 kg"}

    assert client.post("/api/v1/extract", headers=rural_headers, json=body).status_code == 200
    assert client.post("/api/v1/extract", headers=rural_headers, json=body).status_code == 200
    limited = client.post("/api/v1/extract", headers=rural_headers, json=body)

    assert limited.status_code == 429
    assert limited.headers["retry-after"]
    assert limited.json()["detail"]["error"] == "extract_rate_limited"
