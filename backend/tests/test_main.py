from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root_returns_200() -> None:
    response = client.get("/")

    assert response.status_code == 200


def test_root_returns_application_info() -> None:
    response = client.get("/")

    assert response.json() == {
        "application": "Montra",
        "status": "running",
        "version": "0.1.0",
    }


def test_health_returns_200() -> None:
    response = client.get("/health")

    assert response.status_code == 200


def test_health_returns_ok_status() -> None:
    response = client.get("/health")

    assert response.json() == {"status": "ok"}
