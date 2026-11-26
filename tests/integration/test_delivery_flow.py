import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import delete

from app.core.config import Settings
from app.infrastructure.database.models import ShortUrl, UrlShorteningThat
from app.infrastructure.database.runtime import build_engine
from app.main import create_app


@pytest.mark.asyncio
async def test_composed_link_flow() -> None:
    dsn = os.getenv("URL_SHORTNER_TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("A migrated disposable PostgreSQL database is required")
    owner, other = uuid4(), uuid4()
    token, other_token = uuid4().hex, uuid4().hex
    settings = Settings(
        _env_file=None,
        environment="testing",
        database_url=SecretStr(dsn),
        bearer_tokens={owner: SecretStr(token), other: SecretStr(other_token)},
    )
    headers = {"Authorization": f"Bearer {token}"}
    foreign = {"Authorization": f"Bearer {other_token}"}
    links = "/api/v1/short-urls"
    try:
        with TestClient(create_app(settings)) as client:
            assert client.get("/health/ready").status_code == 200
            assert client.get(links).status_code == 401
            assert (
                client.get(
                    links, headers={"Authorization": f"Bearer {owner}"}
                ).status_code
                == 401
            )
            group = client.post(
                "/api/v1/url-shortening-thats",
                json={"name": "Delivery"},
                headers=headers,
            )
            assert group.status_code == 201
            destination = "https://example.org/delivery"
            created = client.post(
                links,
                headers=headers,
                json={
                    "name": "Delivery",
                    "original_url": destination,
                    "group_id": group.json()["id"],
                },
            )
            assert created.status_code == 201
            link = created.json()
            assert client.get(links, headers=headers).json() == [link]
            assert client.get(links, headers=foreign).json() == []
            redirect_path = f"/api/v1/r/{link['code']}"
            redirect = client.get(redirect_path, follow_redirects=False)
            assert redirect.status_code == 302
            assert redirect.headers["Location"] == destination
            expiry_path = f"{links}/{link['id']}/expiry"
            assert client.put(expiry_path, headers=foreign).status_code == 404
            assert client.put(expiry_path, headers=headers).status_code == 204
            assert client.get(redirect_path).status_code == 404
            counts = client.get("/api/v1/click-counts", headers=headers).json()
            assert [(item["short_url_id"], item["count"]) for item in counts] == [
                (link["id"], 1)
            ]
    finally:
        engine = build_engine(settings)
        try:
            async with engine.begin() as connection:
                await connection.execute(
                    delete(ShortUrl).where(ShortUrl.owner_id == owner)
                )
                await connection.execute(
                    delete(UrlShorteningThat).where(UrlShorteningThat.owner_id == owner)
                )
        finally:
            await engine.dispose()
