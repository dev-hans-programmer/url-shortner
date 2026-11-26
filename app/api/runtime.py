import logging
from collections.abc import Awaitable, Callable
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from opentelemetry.trace import StatusCode, Tracer
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse, Response

from app.core.observability import Metrics
from app.domain.errors import (
    AppError,
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    ResourceNotFoundError,
    ValidationError,
)


def error_response(
    request: Request, status: int, code: str, message: str, **headers: str
) -> JSONResponse:
    return JSONResponse(
        {
            "error": {"code": code, "message": message, "details": []},
            "request_id": request.state.request_id,
        },
        status_code=status,
        headers={"Cache-Control": "no-store", **headers},
    )


def install_http(
    app: FastAPI,
    ready: Callable[[], Awaitable[bool]],
    metrics: Metrics,
    tracer: Tracer,
    logger: logging.Logger,
) -> None:
    @app.exception_handler(AppError)
    async def application_error(request: Request, exc: AppError) -> JSONResponse:
        if isinstance(exc, AuthenticationError):
            return error_response(
                request, 401, exc.code, exc.message, **{"WWW-Authenticate": "Bearer"}
            )
        for kind, status in (
            (AuthorizationError, 403),
            (ResourceNotFoundError, 404),
            (ConflictError, 409),
            (ValidationError, 400),
        ):
            if isinstance(exc, kind):
                return error_response(request, status, exc.code, exc.message)
        raise exc

    @app.exception_handler(RequestValidationError)
    async def invalid_request(
        request: Request, exc: RequestValidationError
    ) -> Response:
        return error_response(request, 422, "VALIDATION_ERROR", "Invalid request")

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> Response:
        allow = (exc.headers or {}).get("Allow")
        headers = {"Allow": allow} if allow else {}
        return error_response(
            request,
            exc.status_code,
            f"HTTP_{exc.status_code}",
            "Request failed",
            **headers,
        )

    @app.middleware("http")
    async def observe(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = uuid4().hex
        request.state.request_id = request_id
        started = perf_counter()
        with tracer.start_as_current_span(
            "http.request", record_exception=False, set_status_on_exception=False
        ) as span:
            trace_id = f"{span.get_span_context().trace_id:032x}"
            context = {"request_id": request_id, "trace_id": trace_id}
            try:
                response = await call_next(request)
            except Exception as exc:
                # Final HTTP boundary: report the failure without serializing its value.
                logger.exception(
                    "request_failed",
                    extra={
                        **context,
                        "error_code": exc.code
                        if isinstance(exc, AppError)
                        else "INTERNAL_ERROR",
                    },
                )
                response = error_response(
                    request, 500, "INTERNAL_ERROR", "An internal error occurred"
                )
            response.headers["X-Request-ID"] = request_id
            span.set_attribute("http.response.status_code", response.status_code)
            if response.status_code >= 500:
                span.set_status(StatusCode.ERROR)
            metrics.http_duration.labels(str(response.status_code)).observe(
                perf_counter() - started
            )
            return response

    @app.get("/health/ready", tags=["operations"])
    async def readiness(request: Request) -> Response:
        if not await ready():
            return error_response(request, 503, "NOT_READY", "Service is not ready")
        return JSONResponse({"status": "ok"}, headers={"Cache-Control": "no-store"})

    @app.get("/metrics", include_in_schema=False)
    async def scrape() -> Response:
        return Response(
            generate_latest(metrics.registry),
            headers={"Content-Type": CONTENT_TYPE_LATEST, "Cache-Control": "no-store"},
        )
