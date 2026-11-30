from fastapi.testclient import TestClient

from kinsenas.main import app


def test_healthz_returns_ok():
    response = TestClient(app).get("/api/v1/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
