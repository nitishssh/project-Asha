import pytest
from fastapi.testclient import TestClient

from backend.main import app


@pytest.mark.parametrize("persona, own, other", [
    ("rural", "SYN-NB-001", "SYN-NB-003"),
    ("urban", "SYN-NB-003", "SYN-NB-001"),
])
def test_workers_can_only_read_their_assignments(persona, own, other):
    with TestClient(app) as client:
        assert client.get(f"/api/v1/patients/{own}").status_code == 401
        response = client.post("/api/v1/auth/login", json={
            "email": f"asha.{persona}@example.demo", "password": f"demo-{persona}-123",
        })
        assert response.status_code == 200
        headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
        assert client.get("/api/v1/auth/me", headers=headers).json()["role"] == "asha_worker"
        assert client.get(f"/api/v1/patients/{own}", headers=headers).status_code == 200
        assert client.get(f"/api/v1/patients/{other}", headers=headers).status_code == 404


def test_invalid_credentials_and_token():
    with TestClient(app) as client:
        assert client.post("/api/v1/auth/login", json={
            "email": "asha.rural@example.demo", "password": "incorrect",
        }).status_code == 401
        assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer invalid"}).status_code == 401
