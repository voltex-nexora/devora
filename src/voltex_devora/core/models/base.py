"""Common base model and field types."""

from datetime import datetime, timedelta
from typing import Annotated, Any, ClassVar, Self

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)


def _require_utc(value: datetime) -> datetime:
    if value.utcoffset() != timedelta(0):
        raise ValueError("timestamp must be UTC")
    return value


NonEmptyStr = Annotated[str, Field(min_length=1)]
AgentId = Annotated[str, Field(pattern=r"^AG-0[1-8]$")]
TaskType = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*$", max_length=64)]
UtcDatetime = Annotated[AwareDatetime, AfterValidator(_require_utc)]


class DevoraModel(BaseModel):
    """Strict, immutable base. Use `evolve` to create a validated changed copy."""

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    def evolve(self, **changes: Any) -> Self:
        """Return a changed copy that passes full validation (unlike `model_copy`)."""
        return type(self).model_validate({**dict(self), **changes})


class WireModel(DevoraModel):
    """Model with optional wire fields that are omitted, never sent as null."""

    omit_when_none: ClassVar[frozenset[str]] = frozenset()

    # An "after" validator keeps strict JSON parsing; a "before" validator would not.
    @model_validator(mode="after")
    def _reject_explicit_null(self) -> Self:
        for name in self.omit_when_none & self.model_fields_set:
            if getattr(self, name) is None:
                raise ValueError(f"{name} must be omitted, not null")
        return self

    @model_serializer(mode="wrap")
    def _omit_nulls(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data: dict[str, Any] = handler(self)
        return {
            key: value
            for key, value in data.items()
            if value is not None or key not in self.omit_when_none
        }

    def evolve(self, **changes: Any) -> Self:
        current = {
            key: value
            for key, value in dict(self).items()
            if value is not None or key not in self.omit_when_none
        }
        return type(self).model_validate({**current, **changes})
