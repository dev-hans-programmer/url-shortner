import asyncio
import logging
import os
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from opentelemetry.trace import NoOpTracer
from pydantic import SecretStr

from app.api.routes.link_creation import link_creation_router
from app.application.link_creation import LinkCreation
from app.core.config import Settings
from app.core.observability import Metrics
from app.infrastructure.database.runtime import Database, build_engine
from app.infrastructure.repositories.catalog import CatalogTransactions
from app.middleware.platform import install_platform_http


@pytest.mark.integration
@pytest.mark.asyncio
async def test_owner_catalog_on_migrated_postgres() -> None:
    dsn = os.environ.get("URL_SHORTNER_TEST_DATABASE_URL")
    if dsn is None:
        pytest.skip("Set URL_SHORTNER_TEST_DATABASE_URL to a migrated test database")
    engine = build_engine(Settings(database_url=SecretStr(dsn)))
    database = Database(engine, readiness_timeout=2)
    first, second = uuid4(), uuid4()
    tokens = {uuid4().hex: first, uuid4().hex: second}
    token_a, token_b = tokens
    owner_a = {"Authorization": f"Bearer {token_a}"}
    owner_b = {"Authorization": f"Bearer {token_b}"}

    async def verify(token: str) -> UUID | None:
        return tokens.get(token)

    app = FastAPI()
    install_platform_http(
        app,
        readiness=database.ready,
        metrics=Metrics(),
        tracer=NoOpTracer(),
        logger=logging.getLogger(__name__),
    )
    collision = uuid4().hex
    codes = iter([collision, collision, uuid4().hex, uuid4().hex])
    app.include_router(
        link_creation_router(
            LinkCreation(
                CatalogTransactions(database), generate_code=lambda: next(codes)
            ),
            verify,
        )
    )
    groups = "/api/v1/url-shortening-thats"
    links = "/api/v1/short-urls"
    counters = "/api/v1/click-counts"
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            for headers in ({}, {"Authorization": "Bearer rejected"}):
                denied = await client.get(links, headers=headers)
                assert denied.status_code == 401
                assert denied.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"
                assert denied.headers["www-authenticate"] == "Bearer"
            group = await client.post(groups, headers=owner_a, json={"name": "team"})
            assert group.status_code == 201
            group_id = group.json()["id"]
            body = {
                "name": "docs",
                "original_url": "https://example.com/docs",
                "group_id": group_id,
            }
            foreign = await client.post(links, headers=owner_b, json=body)
            assert foreign.status_code == 404
            assert foreign.json()["request_id"] == foreign.headers["x-request-id"]
            forged = await client.post(
                links, headers=owner_b, json={**body, "owner_id": str(first)}
            )
            assert forged.status_code == 422
            created, counted = await asyncio.gather(
                client.post(links, headers=owner_a, json=body),
                client.post(counters, headers=owner_a, json=body),
            )
            assert created.status_code == counted.status_code == 201
            link_id = created.json()["id"]
            other_id = counted.json()["short_url_id"]
            assert link_id != other_id
            assert counted.json()["count"] == 0
            assert created.json()["group_id"] == group_id
            assert created.json()["original_url"] == body["original_url"]
            first_page = await client.get(links, headers=owner_a, params={"limit": 1})
            cursor = first_page.headers["x-next-cursor"]
            assert cursor == first_page.json()[0]["id"]
            second_page = await client.get(
                links, headers=owner_a, params={"limit": 1, "after": cursor}
            )
            assert "x-next-cursor" not in second_page.headers
            rows = first_page.json() + second_page.json()
            assert {row["id"] for row in rows} == {link_id, other_id}
            assert len({row["code"] for row in rows}) == 2
            counts = await client.get(counters, headers=owner_a)
            assert {(row["short_url_id"], row["count"]) for row in counts.json()} == {
                (link_id, 0),
                (other_id, 0),
            }
            own_groups = await client.get(groups, headers=owner_a)
            assert [row["id"] for row in own_groups.json()] == [group_id]
            for path in (groups, links, counters):
                isolated = await client.get(path, headers=owner_b)
                assert isolated.status_code == 200
                assert isolated.json() == []
    finally:
        await engine.dispose()
