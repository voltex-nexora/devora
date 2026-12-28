"""Application settings, read from `DEVORA_*` environment variables."""

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from voltex_devora.core.exceptions import ConfigurationError

_PREFIX = "DEVORA_"


class Settings(BaseSettings):
    """All values are optional except `model_api_key` in production."""

    model_config = SettingsConfigDict(env_prefix=_PREFIX, extra="forbid", frozen=True)

    environment: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    database_path: Path = Path("devora.db")
    max_concurrent_tasks: int = Field(default=4, ge=1, le=64)
    max_retries: int = Field(default=3, ge=0, le=10)
    ack_timeout_seconds: int = Field(default=30, ge=1)
    execution_timeout_seconds: int = Field(default=900, ge=1)
    validation_timeout_seconds: int = Field(default=300, ge=1)
    approval_timeout_seconds: int = Field(default=3600, ge=1)
    escalation_timeout_seconds: int = Field(default=86400, ge=1)
    max_payload_bytes: int = Field(default=1_000_000, ge=1024)
    model_api_key: SecretStr | None = None

    @field_validator("model_api_key")
    @classmethod
    def _key_not_blank(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None and not value.get_secret_value().strip():
            raise ValueError("must not be blank")
        return value

    @model_validator(mode="after")
    def _production_requires_key(self) -> Self:
        if self.environment == "production" and self.model_api_key is None:
            raise ValueError("model_api_key is required in production")
        return self


def load_settings(environ: Mapping[str, str] | None = None) -> Settings:
    """Load settings from the supplied mapping or the process environment.

    Environment names are matched case-insensitively. Supplying `environ`
    makes loading deterministic and independent of the process environment.
    Errors name the setting and the problem, never the value.
    """
    names = os.environ if environ is None else environ
    normalized = {name.upper(): value for name, value in names.items()}
    known = {f"{_PREFIX}{field}".upper(): field for field in Settings.model_fields}
    unknown = sorted(
        name for name in normalized if name.startswith(_PREFIX) and name not in known
    )
    if unknown:
        raise ConfigurationError(
            "unknown settings", details={name: "unknown setting" for name in unknown}
        )
    values = {
        field_name: normalized.get(f"{_PREFIX}{field_name}".upper(), field.default)
        for field_name, field in Settings.model_fields.items()
    }
    try:
        return Settings(**values)
    except ValidationError as error:
        details = {
            ".".join(str(part) for part in item["loc"]) or "settings": item["msg"]
            for item in error.errors(include_input=False, include_url=False)
        }
        # "from None": the original error would carry the input values.
        raise ConfigurationError("invalid settings", details=details) from None
