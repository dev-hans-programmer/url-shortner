from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_environment_overrides_dotenv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("URL_SHORTNER_ENVIRONMENT", raising=False)
    assert Settings().environment == "development"

    (tmp_path / ".env").write_text(
        "URL_SHORTNER_ENVIRONMENT=staging\n", encoding="utf-8"
    )
    assert Settings().environment == "staging"

    monkeypatch.setenv("URL_SHORTNER_ENVIRONMENT", "testing")
    assert Settings().environment == "testing"


def test_unknown_environment_fails_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("URL_SHORTNER_ENVIRONMENT", "unknown")
    with pytest.raises(ValidationError, match="environment"):
        Settings()
