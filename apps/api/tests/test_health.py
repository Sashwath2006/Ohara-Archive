"""Gate 1 health check test."""

from fastapi.testclient import TestClient

from ohara.main import app

client = TestClient(app)


def test_health_returns_200():
    response = client.get("/health")
    assert response.status_code == 200


def test_health_body():
    response = client.get("/health")
    body = response.json()
    assert body["status"] == "ok"
    assert "version" in body
    assert "mode" in body


def test_health_mode_valid():
    response = client.get("/health")
    body = response.json()
    assert body["mode"] in {"cloud", "local"}
