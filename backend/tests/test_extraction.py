import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.routers.extraction import get_extractor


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


@pytest.mark.parametrize("programme, reference, note, field, expected", [
    ("newborn", "SYN-NB-001", "കുഞ്ഞിന്റെ ഭാരം 3.2 kg ആണ്", "weight", "3.2 kg"),
    ("ncd", "SYN-NCD-002", "ഇന്നത്തെ BP 120/80 mmHg ആണ്", "bp", "120/80 mmHg"),
    ("ncd", "SYN-NCD-002", "BP 120/80 mmHg അല്ല, 140/90 mmHg ആണ്", "bp", None),
    ("ncd", "SYN-NCD-002", "ഇന്നത്തെ BP 120/80 ആണ്", "bp", None),
    ("newborn", "SYN-NB-001", "കുഞ്ഞിന്റെ ഭാരം 3.2 ആണ്", "weight", None),
])
def test_measurement_drafts(client, rural_headers, programme, reference, note, field, expected):
    response = client.post("/api/v1/extract", headers=rural_headers, json={
        "programme": programme, "patient_reference": reference, "utterance": note,
    })
    assert response.status_code == 200
    body = response.json()
    assert body["fields"] == {field: expected}
    assert body["needs_confirmation"] == [field]
    assert body["missing_required_fields"] == ([field] if expected is None else [])
    assert body["simulation_only"]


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
