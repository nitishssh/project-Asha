from fastapi.testclient import TestClient

from backend.main import app


def test_public_health_reports_simulation_mode():
    with TestClient(app) as client:
        response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "product": "asha_voice_copilot",
        "simulation_only": True,
    }
