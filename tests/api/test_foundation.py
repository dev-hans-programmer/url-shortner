import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_liveness_is_available_without_external_services() -> None:
    with TestClient(create_app(Settings(environment="testing"))) as client:
        response = client.get("/health/live")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
        assert response.headers["cache-control"] == "no-store"
        assert client.get("/openapi.json").status_code == 200


@pytest.mark.parametrize("path", ["/docs", "/openapi.json"])
def test_production_does_not_publish_api_docs(path: str) -> None:
    with TestClient(create_app(Settings(environment="production"))) as client:
        assert client.get(path).status_code == 404
