from collections.abc import Awaitable, Callable
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.application.link_creation import MAX_PAGE_SIZE, LinkCreation, Page
from app.domain.errors import AuthenticationError
from app.domain.link_creation import NamedResource
from app.schemas.link_creation import (
    ClickCount,
    ClickCountCreate,
    ErrorEnvelope,
    ShortUrl,
    ShortUrlCreate,
    UrlShorteningThat,
    UrlShorteningThatCreate,
)

type VerifyBearer = Callable[[str], Awaitable[UUID | None]]
Limit = Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)]
After = Annotated[UUID | None, Query(description="Cursor from X-Next-Cursor")]


def private_response(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


def paginated[T: NamedResource](
    response: Response, result: Page[T], limit: int
) -> None:
    response.headers["X-Page-Limit"] = str(limit)
    if result.next_after is not None:
        response.headers["X-Next-Cursor"] = str(result.next_after)


def link_creation_router(service: LinkCreation, verify: VerifyBearer) -> APIRouter:
    """Mount with the centralized platform handlers and a trusted token verifier."""
    bearer = HTTPBearer(auto_error=False)

    async def owner(
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> UUID:
        if credentials is None:
            raise AuthenticationError()
        principal = await verify(credentials.credentials)
        if principal is None:
            raise AuthenticationError()
        return principal

    Principal = Annotated[UUID, Depends(owner)]
    router = APIRouter(
        prefix="/api/v1",
        dependencies=[Depends(private_response)],
        responses={
            400: {"model": ErrorEnvelope},
            401: {"model": ErrorEnvelope},
            404: {"model": ErrorEnvelope},
            422: {"model": ErrorEnvelope},
            500: {"model": ErrorEnvelope},
        },
    )
    pagination: dict[int | str, dict[str, object]] = {
        200: {
            "headers": {
                "X-Page-Limit": {"schema": {"type": "integer"}},
                "X-Next-Cursor": {
                    "description": "Present only when another page was found",
                    "schema": {"type": "string", "format": "uuid"},
                },
            }
        }
    }

    @router.post("/url-shortening-thats", status_code=201)
    async def create_group(
        request: UrlShorteningThatCreate, principal: Principal
    ) -> UrlShorteningThat:
        return UrlShorteningThat.model_validate(
            await service.create_group(principal, request.name)
        )

    @router.get("/url-shortening-thats", responses=pagination)
    async def list_groups(
        response: Response,
        principal: Principal,
        limit: Limit = 50,
        after: After = None,
    ) -> list[UrlShorteningThat]:
        result = await service.list_groups(principal, after, limit)
        paginated(response, result, limit)
        return [UrlShorteningThat.model_validate(item) for item in result.items]

    @router.post("/short-urls", status_code=201)
    async def create_link(request: ShortUrlCreate, principal: Principal) -> ShortUrl:
        link, _ = await service.create_link(principal, request.draft())
        return ShortUrl.model_validate(link)

    @router.get("/short-urls", responses=pagination)
    async def list_links(
        response: Response,
        principal: Principal,
        limit: Limit = 50,
        after: After = None,
    ) -> list[ShortUrl]:
        result = await service.list_links(principal, after, limit)
        paginated(response, result, limit)
        return [ShortUrl.model_validate(item) for item in result.items]

    @router.post("/click-counts", status_code=201)
    async def create_counter(
        request: ClickCountCreate, principal: Principal
    ) -> ClickCount:
        """Create a short URL and return its zero-valued counter, not a click."""
        _, counter = await service.create_link(principal, request.draft())
        return ClickCount.model_validate(counter)

    @router.get("/click-counts", responses=pagination)
    async def list_counters(
        response: Response,
        principal: Principal,
        limit: Limit = 50,
        after: After = None,
    ) -> list[ClickCount]:
        result = await service.list_counters(principal, after, limit)
        paginated(response, result, limit)
        return [ClickCount.model_validate(item) for item in result.items]

    return router
