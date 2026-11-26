import logging
from collections.abc import Awaitable, Callable
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from opentelemetry.trace import SpanKind, StatusCode, Tracer, get_current_span
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.observability import Metrics
from app.domain.errors import (
    AppError,
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    ResourceNotFoundError,
    ValidationError,
)


class RequestTelemetry:
    def __init__(self, app: ASGIApp, *, metrics: Metrics, tracer: Tracer) -> None:
        self.app = app
        self.metrics = metrics
        self.tracer = tracer

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = uuid4().hex
        state = scope.setdefault("state", {})
        state["request_id"] = request_id
        status = 500
        started = perf_counter()

        async def send_response(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)["X-Request-ID"] = request_id
            await send(message)

        with self.tracer.start_as_current_span(
            "HTTP request",
            kind=SpanKind.SERVER,
            record_exception=False,
            set_status_on_exception=False,
        ) as span:
            context = span.get_span_context()
            state["trace_id"] = (
                format(context.trace_id, "032x") if context.is_valid else None
            )
            try:
                await self.app(scope, receive, send_response)
            finally:
                span.set_attribute("http.response.status_code", status)
                if status >= 500:
                    span.set_status(StatusCode.ERROR)
                self.metrics.http_duration.labels(str(status)).observe(
                    perf_counter() - started
                )


def error_response(
    request: Request, status: int, code: str, message: str
) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None) or uuid4().hex
    headers = {"X-Request-ID": request_id, "Cache-Control": "no-store"}
    if status == 401:
        headers["WWW-Authenticate"] = "Bearer"
    return JSONResponse(
        {
            "error": {"code": code, "message": message, "details": {}},
            "request_id": request_id,
        },
        status_code=status,
        headers=headers,
    )


def install_platform_http(
    app: FastAPI,
    *,
    readiness: Callable[[], Awaitable[bool]],
    metrics: Metrics,
    tracer: Tracer,
    logger: logging.Logger,
    report_error: Callable[[Exception, str], None] | None = None,
) -> None:
    """Install HTTP adapters; the caller owns database and tracer lifecycles."""
    app.add_middleware(RequestTelemetry, metrics=metrics, tracer=tracer)

    async def unexpected(request: Request, exc: Exception) -> JSONResponse:
        response = error_response(
            request, 500, "INTERNAL_ERROR", "Internal server error"
        )
        request_id = response.headers["X-Request-ID"]
        logger.error(
            "request_failed",
            exc_info=exc,
            extra={
                "request_id": request_id,
                "trace_id": getattr(request.state, "trace_id", None),
                "error_code": getattr(exc, "code", "INTERNAL_ERROR"),
            },
        )
        if report_error is not None:
            report_error(exc, request_id)
        return response

    @app.exception_handler(AppError)
    async def application_error(request: Request, exc: AppError) -> JSONResponse:
        for kind, status in (
            (ResourceNotFoundError, 404),
            (ValidationError, 422),
            (AuthenticationError, 401),
            (AuthorizationError, 403),
            (ConflictError, 409),
        ):
            if isinstance(exc, kind):
                return error_response(request, status, exc.code, exc.message)
        get_current_span().set_status(StatusCode.ERROR)
        return await unexpected(request, exc)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return error_response(request, 422, "INVALID_REQUEST", "Invalid request")

    @app.exception_handler(HTTPException)
    async def framework_error(request: Request, exc: HTTPException) -> JSONResponse:
        response = error_response(
            request, exc.status_code, f"HTTP_{exc.status_code}", "Request failed"
        )
        if exc.headers:
            for key, value in exc.headers.items():
                if key.lower() not in {
                    "x-request-id",
                    "content-type",
                    "content-length",
                }:
                    response.headers[key] = value
        return response

    app.add_exception_handler(Exception, unexpected)

    @app.get("/health/ready", tags=["operations"])
    async def ready() -> JSONResponse:
        available = await readiness()
        return JSONResponse(
            {"status": "ok" if available else "unavailable"},
            status_code=200 if available else 503,
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/metrics", include_in_schema=False)
    async def scrape() -> Response:
        return Response(
            generate_latest(metrics.registry), media_type=CONTENT_TYPE_LATEST
        )
