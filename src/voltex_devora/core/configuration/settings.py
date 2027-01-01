"""Application settings, read from `DEVORA_*` environment variables."""

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    ValidationError,
    field_validator,
    model_validator,
)

from voltex_devora.core.exceptions import ConfigurationError

_PREFIX = "DEVORA_"


class Settings(BaseModel):
    """All values are optional except `model_api_key` in production."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    environment: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    database_path: Path = Path("devora.db")
    max_concurrent_tasks: int = Field(default=4, ge=1, le=64)
    max_retries: int = Field(default=3, ge=0, le=10)
    ack_timeout_seconds: int = Field(default=30, ge=1)
    sequence_gap_timeout_seconds: int = Field(default=30, ge=1)
    execution_timeout_seconds: int = Field(default=900, ge=1)
    validation_timeout_seconds: int = Field(default=300, ge=1)
    approval_timeout_seconds: int = Field(default=3600, ge=1)
    escalation_timeout_seconds: int = Field(default=86400, ge=1)
    max_payload_bytes: int = Field(default=1_000_000, ge=1024)
    model_api_key: SecretStr | None = None

    # Path("") is ".", so a blank value must be rejected before conversion.
    @field_validator("database_path", mode="before")
    @classmethod
    def _path_not_blank(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            raise ValueError("must not be blank")
        return value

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
    """Load settings from the process environment or an explicit environment mapping.

    Misspelled `DEVORA_*` names are rejected. Errors identify fields and problems,
    never values. Supplying `environ` makes loading deterministic and isolated from
    the process environment.
    """
    source = os.environ if environ is None else environ
    known = {f"{_PREFIX}{field}".upper() for field in Settings.model_fields}
    names = [name for name in source if name.upper().startswith(_PREFIX)]
    unknown = sorted(name for name in names if name.upper() not in known)
    if unknown:
        raise ConfigurationError(
            "unknown settings", details={name: "unknown setting" for name in unknown}
        )

    try:
        values: dict[str, str] = {}
        for name in names:
            key = name[len(_PREFIX) :].lower()
            if key in values:
                raise ConfigurationError(
                    "duplicate settings", details={name: "duplicate setting name"}
                )
            values[key] = source[name]
        return Settings.model_validate(values)
    except ValidationError as error:
        details = {
            ".".join(str(part) for part in item["loc"]) or "settings": item["msg"]
            for item in error.errors(include_input=False, include_url=False)
        }
        # "from None": the original error would carry the input values.
        raise ConfigurationError("invalid settings", details=details) from None
