from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

origin = "http://localhost:5173"
api = create_app(Settings(cors_origins=[origin]))
client = TestClient(api)


def test_health() -> None:
    response = client.get("/api/v1/health", headers={"Origin": origin})
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["access-control-allow-origin"] == origin


def test_unknown_origin() -> None:
    response = client.get("/api/v1/health", headers={"Origin": "https://other.example"})
    assert "access-control-allow-origin" not in response.headers


def test_missing_route() -> None:
    response = client.get("/unknown")
    assert response.status_code == 404
    assert response.json() == {"error": {"code": "http_error"}}


def test_safe_failure() -> None:
    @api.get("/failure")
    async def failure() -> None:
        raise ValueError("private text")

    response = client.get("/failure")
    assert response.status_code == 500
    assert response.json() == {"error": {"code": "internal_error"}}

