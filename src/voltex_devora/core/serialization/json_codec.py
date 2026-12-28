"""Controlled JSON encoding and decoding of Core Engine models.

Enums are written as their values, datetimes as ISO 8601 (UTC as `Z`), and
nullable fields as `null`, except optional wire fields, which are omitted.
Errors never include input values.
"""

import json
import math
from typing import Any

from pydantic import BaseModel, ValidationError

from voltex_devora.core.exceptions import (
    PayloadTooLargeError,
    SerializationError,
    UnsupportedVersionError,
)
from voltex_devora.core.models.events import AuditEvent, parse_audit_event
from voltex_devora.core.models.message import Message, parse_message

SUPPORTED_SCHEMA_VERSIONS = frozenset({"0.1"})


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise SerializationError("duplicate key in JSON object")
    return result


def _finite(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise SerializationError("non-finite numbers are not allowed")
    return value


def _inspect(data: str) -> Any:
    """Parse once to reject input that would be silently altered."""
    try:
        return json.loads(
            data, object_pairs_hook=_unique_keys, parse_constant=_finite, parse_float=_finite
        )
    except (json.JSONDecodeError, RecursionError, ValueError):
        raise SerializationError("invalid JSON") from None


def _details(error: ValidationError) -> dict[str, str]:
    return {
        ".".join(str(part) for part in item["loc"]) or "value": item["msg"]
        for item in error.errors(include_input=False, include_url=False, include_context=False)
    }


def _check_size(data: str, max_bytes: int | None) -> None:
    """Require UTF-8 encodability even when the caller has no size limit."""
    try:
        size = len(data.encode("utf-8"))
    except UnicodeEncodeError:
        raise SerializationError("data is not valid UTF-8 text") from None
    if max_bytes is not None and size > max_bytes:
        raise PayloadTooLargeError("data exceeds the size limit")


def to_json(model: BaseModel, *, max_bytes: int | None = None) -> str:
    """Encode a model. The result is checked so it can always be decoded."""
    for value in _walk(model.model_dump()):
        if isinstance(value, float) and not math.isfinite(value):
            raise SerializationError("non-finite numbers are not allowed")
    try:
        data = model.model_dump_json()
    except (TypeError, ValueError, UnicodeEncodeError):
        raise SerializationError("model cannot be serialized as JSON") from None
    _check_size(data, max_bytes)
    return data


def _walk(value: Any) -> Any:
    if isinstance(value, dict):
        for item in value.values():
            yield from _walk(item)
    elif isinstance(value, list | tuple):
        for item in value:
            yield from _walk(item)
    else:
        yield value


def from_json[ModelT: BaseModel](
    model: type[ModelT], data: str, *, max_bytes: int | None = None
) -> ModelT:
    """Decode a single model class."""
    _check_size(data, max_bytes)
    _inspect(data)
    try:
        return model.model_validate_json(data)
    except ValidationError as error:
        raise SerializationError("validation failed", details=_details(error)) from None
    except (ValueError, RecursionError):
        raise SerializationError("invalid JSON") from None


def decode_message(data: str, *, max_bytes: int | None = None) -> Message:
    _check_size(data, max_bytes)
    raw = _inspect(data)
    if isinstance(raw, dict):
        version = raw.get("schema_version")
        if isinstance(version, str) and version not in SUPPORTED_SCHEMA_VERSIONS:
            raise UnsupportedVersionError("unsupported schema version")
    try:
        return parse_message(data)
    except ValidationError as error:
        raise SerializationError("invalid message", details=_details(error)) from None
    except (ValueError, RecursionError):
        raise SerializationError("invalid message") from None


def decode_audit_event(data: str, *, max_bytes: int | None = None) -> AuditEvent:
    _check_size(data, max_bytes)
    _inspect(data)
    try:
        return parse_audit_event(data)
    except ValidationError as error:
        raise SerializationError("invalid audit event", details=_details(error)) from None
    except (ValueError, RecursionError):
        raise SerializationError("invalid audit event") from None
