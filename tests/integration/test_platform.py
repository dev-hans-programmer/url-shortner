import logging
from collections.abc import Awaitable, Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.domain.errors import ResourceNotFoundError


def test_error_carries_internal_context_without_transport_dependency() -> None:
    error = ResourceNotFoundError(metadata={"internal_id": 42})
    assert error.code == "RESOURCE_NOT_FOUND"
    assert str(error) == "The resource was not found"
    assert error.metadata == {"internal_id": 42}


@pytest.mark.parametrize("available", [True, False])
def test_platform_http(available: bool) -> None:
    pytest.importorskip("prometheus_client")
    pytest.importorskip("opentelemetry.trace")
    from opentelemetry.trace import NoOpTracer

    from app.core.observability import Metrics
    from app.middleware.platform import install_platform_http

    app = FastAPI()

    async def probe() -> bool:
        return available

    readiness: Callable[[], Awaitable[bool]] = probe
    install_platform_http(
        app,
        readiness=readiness,
        metrics=Metrics(),
        tracer=NoOpTracer(),
        logger=logging.getLogger(__name__),
    )

    @app.get("/missing")
    async def missing() -> None:
        raise ResourceNotFoundError(metadata={"private": "must not leak"})

    @app.get("/failure")
    async def failure() -> None:
        raise RuntimeError("must not leak")

    with TestClient(app, raise_server_exceptions=False) as client:
        assert client.get("/health/ready").status_code == (200 if available else 503)
        for path, status, code in (
            ("/missing", 404, "RESOURCE_NOT_FOUND"),
            ("/failure", 500, "INTERNAL_ERROR"),
        ):
            response = client.get(path)
            assert response.status_code == status
            assert response.json()["error"]["code"] == code
            assert response.json()["request_id"] == response.headers["x-request-id"]
            assert "must not leak" not in response.text
        assert (
            "url_shortner_http_request_duration_seconds_count"
            in client.get("/metrics").text
        )
