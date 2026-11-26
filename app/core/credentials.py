from hashlib import sha256
from hmac import compare_digest
from uuid import UUID

from app.core.config import Settings


class BearerVerifier:
    def __init__(self, settings: Settings) -> None:
        self._credentials = tuple(
            (owner, sha256(secret.get_secret_value().encode("ascii")).digest())
            for owner, secret in settings.bearer_tokens.items()
        )

    async def __call__(self, token: str) -> UUID | None:
        if not 32 <= len(token) <= 256 or not token.isascii():
            return None
        candidate = sha256(token.encode("ascii")).digest()
        principal = None
        for owner, digest in self._credentials:
            if compare_digest(candidate, digest):
                principal = owner
        return principal
