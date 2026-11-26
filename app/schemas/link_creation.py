from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    HttpUrl,
    StringConstraints,
    field_validator,
)

from app.domain.link_creation import NewLink


class UrlShorteningThatCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)
    ]

    @field_validator("name")
    @classmethod
    def no_nul(cls, value: str) -> str:
        if "\x00" in value:
            raise ValueError("Name cannot contain a null character")
        return value


class ShortUrlCreate(UrlShorteningThatCreate):
    original_url: HttpUrl
    group_id: UUID | None = None
    expires_at: AwareDatetime | None = None

    @field_validator("original_url")
    @classmethod
    def no_credentials(cls, value: HttpUrl) -> HttpUrl:
        if value.username is not None or value.password is not None:
            raise ValueError("Destination URLs cannot contain user information")
        return value

    def draft(self) -> NewLink:
        return NewLink(
            self.name, str(self.original_url), self.group_id, self.expires_at
        )


class ClickCountCreate(ShortUrlCreate):
    """Create a new short link and return its initial counter."""


class UrlShorteningThat(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    created_at: datetime
    updated_at: datetime


class ShortUrl(UrlShorteningThat):
    code: str
    original_url: str
    group_id: UUID | None
    expires_at: datetime | None


class ClickCount(UrlShorteningThat):
    short_url_id: UUID
    count: int


class ErrorBody(BaseModel):
    code: str
    message: str
    details: dict[str, object]


class ErrorEnvelope(BaseModel):
    error: ErrorBody
    request_id: str
