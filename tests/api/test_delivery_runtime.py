from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_operations_without_database() -> None:
    app = create_app(Settings(_env_file=None, environment="testing", database_url=None))
    with TestClient(app) as client:
        live = client.get("/health/live")
        assert live.json() == {"status": "ok"}
        assert live.headers["Cache-Control"] == "no-store"
        ready = client.get("/health/ready")
        assert ready.status_code == 503
        assert ready.json()["request_id"] == ready.headers["X-Request-ID"]
        assert ready.headers["X-Request-ID"] != live.headers["X-Request-ID"]
        scrape = client.get("/metrics")
        assert "url_shortner_http_request_duration_seconds" in scrape.text


def test_unhandled_failure_is_redacted() -> None:
    app: FastAPI = create_app(
        Settings(_env_file=None, environment="testing", database_url=None)
    )

    @app.get("/failure")
    async def trigger_failure() -> None:
        raise RuntimeError("sensitive-token-123")

    with TestClient(app) as client:
        response = client.get("/failure")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"
    assert response.json()["request_id"] == response.headers["X-Request-ID"]
    assert "sensitive-token-123" not in response.text
