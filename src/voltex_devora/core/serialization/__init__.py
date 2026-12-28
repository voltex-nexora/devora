"""JSON serialization."""

from voltex_devora.core.serialization.json_codec import (
    decode_audit_event,
    decode_message,
    from_json,
    to_json,
)

__all__ = ["decode_audit_event", "decode_message", "from_json", "to_json"]
