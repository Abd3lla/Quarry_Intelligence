from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

def test_health_check():
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert "queue_depth" in data

def test_job_submission():
    payload = {"latitude": 0.0, "longitude": 0.0, "radius_km": 0.1}
    response = client.post("/api/jobs", json=payload)
    assert response.status_code == 200
    assert "job_id" in response.json()