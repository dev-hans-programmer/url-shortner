from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Response
from starlette.responses import RedirectResponse

from app.api.dependencies.link_owner import VerifyBearer, link_owner
from app.application.link_lifecycle import LinkLifecycle
from app.schemas.link_creation import ErrorEnvelope

Code = Annotated[str, Path(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]


def link_lifecycle_router(service: LinkLifecycle, verify: VerifyBearer) -> APIRouter:
    owner = link_owner(verify)
    Principal = Annotated[UUID, Depends(owner)]
    router = APIRouter(
        prefix="/api/v1",
        tags=["short URLs"],
        responses={
            404: {"model": ErrorEnvelope},
            422: {"model": ErrorEnvelope},
            500: {"model": ErrorEnvelope},
        },
    )

    @router.get(
        "/r/{code}",
        status_code=302,
        response_class=RedirectResponse,
        responses={
            302: {
                "description": "Active link; the click has been recorded",
                "headers": {"Location": {"schema": {"type": "string"}}},
            }
        },
    )
    async def redirect(code: Code) -> RedirectResponse:
        """Redirect a visitor without caching the redirect."""
        destination = await service.redirect(code)
        return RedirectResponse(
            destination, status_code=302, headers={"Cache-Control": "no-store"}
        )

    @router.put(
        "/short-urls/{link_id}/expiry",
        status_code=204,
        response_class=Response,
        responses={401: {"model": ErrorEnvelope}},
    )
    async def expire(link_id: UUID, principal: Principal) -> Response:
        """Make an owned link unavailable immediately; retain its click history."""
        await service.expire(principal, link_id)
        return Response(status_code=204, headers={"Cache-Control": "no-store"})

    return router
