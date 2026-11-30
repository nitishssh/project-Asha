import pytest
from fastapi.testclient import TestClient

from backend.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.main.DB_PATH", tmp_path / "test.sqlite3")
    with TestClient(app) as test_client:
        yield test_client


def login(client, email="asha.rural@example.demo", password="demo-rural-123"):
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_health_is_public_but_worker_api_is_protected(client):
    assert client.get("/api/v1/health").status_code == 200
    assert client.get("/api/v1/day-plan").status_code == 401


def test_login_returns_worker_jwt_with_scopes(client):
    response = client.post("/api/v1/auth/login", json={"email": "asha.rural@example.demo", "password": "demo-rural-123"})
    assert response.status_code == 200
    assert response.json()["user"]["role"] == "asha_worker"
    assert "visit:confirm" in response.json()["user"]["scopes"]


def test_invalid_login_is_unauthorized(client):
    response = client.post("/api/v1/auth/login", json={"email": "asha.rural@example.demo", "password": "incorrect"})
    assert response.status_code == 401


def test_worker_can_read_own_plan_but_not_other_persona_patient(client):
    rural = login(client)
    assert client.get("/api/v1/day-plan", headers=rural).status_code == 200
    assert client.get("/api/v1/patients/SYN-NB-003", headers=rural).status_code == 404


def test_malformed_token_is_unauthorized(client):
    response = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert response.status_code == 401
