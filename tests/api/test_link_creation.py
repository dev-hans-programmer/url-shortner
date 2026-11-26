import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from unittest.mock import AsyncMock, create_autospec
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from opentelemetry.trace import NoOpTracer

from app.api.routes.link_creation import link_creation_router
from app.application.link_creation import Catalog, LinkCreation
from app.core.observability import Metrics
from app.domain.link_creation import LinkCounter, NewLink, ShortLink
from app.middleware.platform import install_platform_http

OWNER = UUID(int=1)


@pytest.fixture
def api() -> tuple[TestClient, AsyncMock]:
    catalog = create_autospec(Catalog, instance=True, spec_set=True)

    @asynccontextmanager
    async def transaction() -> AsyncIterator[Catalog]:
        yield catalog

    async def verify(token: str) -> UUID | None:
        return OWNER if token == "test-token" else None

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
    service = LinkCreation(transaction, generate_code=lambda: "fixed-code")
    app.include_router(link_creation_router(service, verify))
    return TestClient(app), catalog


@pytest.mark.parametrize("method", ["GET", "POST"])
@pytest.mark.parametrize(
    "resource", ["url-shortening-thats", "short-urls", "click-counts"]
)
def test_all_operations_require_verified_principal(
    api: tuple[TestClient, AsyncMock], method: str, resource: str
) -> None:
    client, catalog = api
    response = client.request(
        method,
        f"/api/v1/{resource}",
        headers={"Authorization": f"Bearer {OWNER}"},
        json={"name": "Example", "original_url": "https://example.com/"},
    )
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert response.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"
    assert response.json()["request_id"] == response.headers["X-Request-ID"]
    assert not catalog.mock_calls


def test_create_link_initializes_counter(
    api: tuple[TestClient, AsyncMock],
) -> None:
    client, catalog = api
    now = datetime(2026, 1, 1, tzinfo=UTC)

    async def insert(
        owner: UUID, draft: NewLink, link_id: UUID, code: str
    ) -> ShortLink:
        assert owner == OWNER
        return ShortLink(
            link_id, draft.name, now, now, code, draft.original_url, None, None
        )

    async def counter(link: ShortLink) -> LinkCounter:
        return LinkCounter(UUID(int=2), link.name, now, now, link.id, 0)

    catalog.insert_link.side_effect = insert
    catalog.add_counter.side_effect = counter
    response = client.post(
        "/api/v1/short-urls",
        headers={"Authorization": "Bearer test-token"},
        json={"name": "Example", "original_url": "https://example.com/"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["code"] == "fixed-code"
    assert body["original_url"] == "https://example.com/"
    assert "owner_id" not in body
    catalog.add_counter.assert_awaited_once()
    assert str(catalog.add_counter.call_args.args[0].id) == body["id"]


def test_listing_uses_authenticated_owner_and_keyset_cursor(
    api: tuple[TestClient, AsyncMock],
) -> None:
    client, catalog = api
    now = datetime(2026, 1, 1, tzinfo=UTC)
    first = ShortLink(
        UUID(int=10), "First", now, now, "first", "https://example.com/", None, None
    )
    second = ShortLink(
        UUID(int=20), "Second", now, now, "second", "https://example.org/", None, None
    )
    catalog.links.side_effect = [(first, second), (second,)]
    headers = {"Authorization": "Bearer test-token"}
    path = "/api/v1/short-urls"
    response = client.get(path, params={"limit": 1}, headers=headers)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert [row["id"] for row in response.json()] == [str(first.id)]
    cursor = response.headers["X-Next-Cursor"]
    assert cursor == str(first.id)
    catalog.links.assert_awaited_once_with(OWNER, None, 2)

    response = client.get(path, params={"limit": 1, "after": cursor}, headers=headers)
    assert response.status_code == 200
    assert [row["id"] for row in response.json()] == [str(second.id)]
    assert "X-Next-Cursor" not in response.headers
    catalog.links.assert_awaited_with(OWNER, first.id, 2)
