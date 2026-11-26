from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel
from starlette.responses import Response


class Liveness(BaseModel):
    status: Literal["ok"] = "ok"


def health_router() -> APIRouter:
    router = APIRouter(tags=["operations"])

    @router.get("/health/live", response_model=Liveness)
    async def liveness(response: Response) -> Liveness:
        response.headers["Cache-Control"] = "no-store"
        return Liveness()

    return router
