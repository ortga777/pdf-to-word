from fastapi.testclient import TestClient
from app.main import app


def test_health():
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "pdf-to-word"
    assert data["version"] == "2.4.0"
    assert data["document_intelligence"] is True
    assert data["workspace"] is True
    assert data["api"] is True
    assert data["enterprise_foundation"] is True
