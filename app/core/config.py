from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, PostgresDsn, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings; process environment overrides the local dotenv file."""

    model_config = SettingsConfigDict(
        env_prefix="URL_SHORTNER_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
        hide_input_in_errors=True,
    )

    environment: Literal["development", "testing", "staging", "production"] = (
        "development"
    )
    database_url: SecretStr | None = None
    database_pool_size: Annotated[int, Field(ge=1, le=100)] = 5
    database_timeout_seconds: Annotated[float, Field(gt=0, le=60)] = 5.0
    readiness_timeout_seconds: Annotated[float, Field(gt=0, le=30)] = 2.0
    bearer_tokens: dict[UUID, SecretStr] = Field(default_factory=dict)

    @field_validator("bearer_tokens")
    @classmethod
    def validate_tokens(cls, value: dict[UUID, SecretStr]) -> dict[UUID, SecretStr]:
        tokens = [secret.get_secret_value() for secret in value.values()]
        if any(
            not 32 <= len(token) <= 256
            or not token.isascii()
            or not token.isprintable()
            or any(char.isspace() for char in token)
            for token in tokens
        ) or len(set(tokens)) != len(tokens):
            raise ValueError(
                "Bearer credentials must be distinct printable ASCII tokens"
            )
        return value

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None:
            try:
                dsn = PostgresDsn(value.get_secret_value())
            except ValueError:
                raise ValueError("Invalid PostgreSQL database URL") from None
            if dsn.scheme != "postgresql+asyncpg" or len(dsn.hosts()) != 1:
                raise ValueError("Use a single-host postgresql+asyncpg database URL")
        return value
