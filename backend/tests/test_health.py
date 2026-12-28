from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_check() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_api_v1_status() -> None:
    response = client.get("/api/v1/status")
    assert response.status_code == 200
    assert response.json()["api_version"] == "v1"
