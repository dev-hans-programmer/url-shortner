import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider

from app.api.health import health_router
from app.api.routes.link_creation import link_creation_router
from app.api.routes.link_lifecycle import link_lifecycle_router
from app.api.runtime import install_http
from app.application.link_creation import LinkCreation
from app.application.link_lifecycle import LinkLifecycle
from app.core.config import Settings
from app.core.credentials import BearerVerifier
from app.core.observability import JsonFormatter, Metrics
from app.infrastructure.database.runtime import Database, build_engine
from app.infrastructure.database.telemetry import instrument_database
from app.infrastructure.repositories.catalog import CatalogTransactions
from app.infrastructure.repositories.links import LifecycleTransactions


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings if settings is not None else Settings()
    public_docs = settings.environment in {"development", "testing"}
    if not public_docs and (
        settings.database_url is None or not settings.bearer_tokens
    ):
        raise ValueError("Deployment requires a database URL and bearer credentials")

    metrics = Metrics()
    logger = logging.Logger("url-shortner", level=logging.INFO)
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter(settings.environment))
    logger.addHandler(handler)
    provider = TracerProvider(
        resource=Resource.create({"service.name": "url-shortner"})
    )
    engine = build_engine(settings) if settings.database_url is not None else None
    database = None
    if engine is not None:
        instrument_database(engine, metrics)
        database = Database(engine, settings.readiness_timeout_seconds)

    async def ready() -> bool:
        return database is not None and await database.ready()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            try:
                if engine is not None:
                    await engine.dispose()
            finally:
                provider.shutdown()
                handler.close()

    app = FastAPI(
        title="URL Shortener",
        docs_url="/docs" if public_docs else None,
        redoc_url="/redoc" if public_docs else None,
        openapi_url="/openapi.json" if public_docs else None,
        lifespan=lifespan,
    )
    install_http(app, ready, metrics, provider.get_tracer("url-shortner"), logger)
    app.include_router(health_router())
    if database is not None:
        verify = BearerVerifier(settings)
        app.include_router(
            link_creation_router(LinkCreation(CatalogTransactions(database)), verify)
        )
        app.include_router(
            link_lifecycle_router(
                LinkLifecycle(LifecycleTransactions(database)), verify
            )
        )
    return app
