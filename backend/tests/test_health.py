from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app import main


def test_liveness_is_independent_of_database(monkeypatch):
    def unexpected_probe():
        raise AssertionError("Liveness called the database")

    monkeypatch.setattr(main, "check_database", unexpected_probe)
    with TestClient(main.app) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_database_available(monkeypatch):
    monkeypatch.setattr(main, "check_database", lambda: None)
    with TestClient(main.app) as client:
        response = client.get("/api/health/database")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_database_unavailable(monkeypatch):
    def fail():
        raise OperationalError(None, None, RuntimeError("private connection details"))

    monkeypatch.setattr(main, "check_database", fail)
    with TestClient(main.app) as client:
        response = client.get("/api/health/database")
    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}


def test_cors():
    with TestClient(main.app) as client:
        origin = main.CORS_ORIGINS[0]
        response = client.get("/api/health", headers={"Origin": origin})
        assert response.headers["access-control-allow-origin"] == origin
        response = client.get("/api/health", headers={"Origin": "https://unrelated.invalid"})
        assert "access-control-allow-origin" not in response.headers
