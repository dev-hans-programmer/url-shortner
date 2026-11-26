from datetime import UTC, datetime
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.application.link_creation import page, page_size
from app.domain.errors import ValidationError as ApplicationValidationError
from app.domain.link_creation import NamedResource
from app.schemas.link_creation import ShortUrlCreate


@pytest.mark.parametrize(
    "destination", ["javascript:alert(1)", "//example.com", "https://u:p@example.com"]
)
def test_destination_validation(destination: str) -> None:
    with pytest.raises(ValidationError):
        ShortUrlCreate.model_validate({"name": "test", "original_url": destination})


def test_page_uses_last_returned_item_not_lookahead() -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    first = NamedResource(UUID(int=1), "first", now, now)
    second = NamedResource(UUID(int=2), "second", now, now)
    result = page((first, second), 1)
    assert result.items == (first,)
    assert result.next_after == first.id
    assert page((second,), 1).next_after is None
    assert page_size(100) == 101
    with pytest.raises(ApplicationValidationError):
        page_size(101)
