import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from opentelemetry.trace import NoOpTracer

from app.api.routes.link_lifecycle import link_lifecycle_router
from app.application.link_lifecycle import LinkLifecycle, LinkLifecycleStore
from app.core.observability import Metrics
from app.domain.errors import DatabaseError
from app.middleware.platform import install_platform_http

OWNER = UUID(int=1)
OTHER = UUID(int=2)
LINK = UUID(int=3)
DESTINATION = "https://example.org/path?one=two"


class Store:
    def __init__(self) -> None:
        self.expired = False

    async def record_redirect(self, code: str) -> str | None:
        return DESTINATION if code == "known" and not self.expired else None

    async def expire(self, owner_id: UUID, link_id: UUID) -> bool:
        if (owner_id, link_id) != (OWNER, LINK):
            return False
        self.expired = True
        return True


def build_app(*, fail_commit: bool = False) -> FastAPI:
    store = Store()

    @asynccontextmanager
    async def transaction() -> AsyncIterator[LinkLifecycleStore]:
        yield store
        if fail_commit:
            raise DatabaseError(metadata={"secret": "internal database credentials"})

    async def verify(token: str) -> UUID | None:
        return {"owner-token": OWNER, "other-token": OTHER}.get(token)

    async def ready() -> bool:
        return True

    app = FastAPI()
    install_platform_http(
        app,
        readiness=ready,
        metrics=Metrics(),
        tracer=NoOpTracer(),
        logger=logging.getLogger(__name__),
    )
    app.include_router(link_lifecycle_router(LinkLifecycle(transaction), verify))
    return app


@pytest.mark.asyncio
async def test_public_redirect_and_owner_only_expiry() -> None:
    async with AsyncClient(
        transport=ASGITransport(app=build_app()), base_url="http://test"
    ) as client:
        redirect = await client.get("/api/v1/r/known")
        assert redirect.status_code == 302
        assert redirect.headers["location"] == DESTINATION
        assert redirect.headers["cache-control"] == "no-store"

        expiry = f"/api/v1/short-urls/{LINK}/expiry"
        for headers in ({}, {"Authorization": f"Bearer {OWNER}"}):
            unauthorized = await client.put(expiry, headers=headers)
            assert unauthorized.status_code == 401
            assert unauthorized.headers["www-authenticate"] == "Bearer"
        denied = await client.put(
            expiry, headers={"Authorization": "Bearer other-token"}
        )
        assert denied.status_code == 404
        assert denied.json()["error"]["code"] == "RESOURCE_NOT_FOUND"
        assert (await client.get("/api/v1/r/known")).status_code == 302

        for _ in range(2):
            expired = await client.put(
                expiry, headers={"Authorization": "Bearer owner-token"}
            )
            assert expired.status_code == 204
            assert expired.content == b""

        unavailable = await client.get("/api/v1/r/known")
        missing = await client.get("/api/v1/r/unknown")
        assert unavailable.status_code == missing.status_code == 404
        assert unavailable.json()["error"] == missing.json()["error"]
        assert unavailable.json()["request_id"] == unavailable.headers["x-request-id"]
        assert "location" not in unavailable.headers


@pytest.mark.asyncio
async def test_commit_failure_never_returns_location() -> None:
    async with AsyncClient(
        transport=ASGITransport(app=build_app(fail_commit=True)), base_url="http://test"
    ) as client:
        response = await client.get("/api/v1/r/known")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"
    assert response.json()["request_id"] == response.headers["x-request-id"]
    assert "internal database credentials" not in response.text
    assert "location" not in response.headers
