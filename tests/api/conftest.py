from secrets import token_hex
from uuid import uuid4

import pytest


@pytest.fixture(autouse=True)
def configure_production_docs_test(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    if (
        request.module.__name__.rsplit(".", 1)[-1] != "test_foundation"
        or request.node.originalname != "test_production_does_not_publish_api_docs"
    ):
        return

    # This test exercises route registration, not database connectivity.
    monkeypatch.setenv(
        "URL_SHORTNER_DATABASE_URL",
        "postgresql+asyncpg://postgres@127.0.0.1:1/shortner_test",
    )
    monkeypatch.setenv(
        "URL_SHORTNER_BEARER_TOKENS", f'{{"{uuid4()}": "{token_hex(32)}"}}'
    )
