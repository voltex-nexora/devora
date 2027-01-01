"""The ordered checks for a message from an agent (design section 4)."""

import json
from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from voltex_devora.communication.contracts import AgentDirectory
from voltex_devora.core.exceptions import (
    NotFoundError,
    SerializationError,
    UnsupportedVersionError,
)
from voltex_devora.core.interfaces import Storage
from voltex_devora.core.models import TaskState
from voltex_devora.core.models.message import (
    ApprovalRequestMessage,
    Message,
    ProtocolError,
    ProtocolErrorPayload,
)
from voltex_devora.core.serialization.json_codec import (
    SUPPORTED_SCHEMA_VERSIONS,
    decode_message,
)

ErrorCode = Literal[
    "INVALID_MESSAGE",
    "UNSUPPORTED_VERSION",
    "UNAUTHORIZED_SENDER",
    "PAYLOAD_TOO_LARGE",
    "SEQUENCE_GAP",
]


class Rejected(Exception):
    """A check failed. `reason` is fixed text and never contains payload content."""

    def __init__(self, code: ErrorCode, reason: str) -> None:
        super().__init__(reason)
        self.code: ErrorCode = code
        self.reason = reason


async def check_incoming(
    data: str,
    agent_id: str,
    *,
    directory: AgentDirectory,
    storage: Storage,
    max_bytes: int,
) -> tuple[Message, bool]:
    """Return the accepted message, and whether it is ignored because the task is cancelled."""
    try:
        size = len(data.encode("utf-8"))
        if size > max_bytes:
            raise Rejected("PAYLOAD_TOO_LARGE", "message exceeds the size limit")
        raw = json.loads(data)
    except (ValueError, RecursionError):
        raise Rejected("INVALID_MESSAGE", "message is not valid JSON") from None
    if not isinstance(raw, dict):
        raise Rejected("INVALID_MESSAGE", "message is not a JSON object")

    if raw.get("sender") != agent_id:
        raise Rejected("UNAUTHORIZED_SENDER", "sender does not match the channel")
    try:
        agent = await directory.get(agent_id)
    except NotFoundError:
        raise Rejected("UNAUTHORIZED_SENDER", "agent is not registered") from None
    if not agent.enabled:
        raise Rejected("UNAUTHORIZED_SENDER", "agent is not enabled")

    version = raw.get("schema_version")
    if isinstance(version, str) and (
        version not in SUPPORTED_SCHEMA_VERSIONS or version not in agent.protocol_versions
    ):
        raise Rejected("UNSUPPORTED_VERSION", "schema version is not supported")
    try:
        message = decode_message(data)
    except UnsupportedVersionError:
        raise Rejected("UNSUPPORTED_VERSION", "schema version is not supported") from None
    except SerializationError:
        raise Rejected("INVALID_MESSAGE", "message is not valid") from None
    if not message.from_agent or message.workflow_id is None or message.task_id is None:
        raise Rejected("INVALID_MESSAGE", "agents cannot send this message type")

    async with storage.transaction() as unit:
        try:
            task = await unit.get_task(message.task_id)
        except NotFoundError:
            raise Rejected("UNAUTHORIZED_SENDER", "agent is not assigned to the task") from None
    if (
        task.workflow_id != message.workflow_id
        or task.assigned_agent != agent_id
        or task.attempt_id != message.attempt_id
    ):
        raise Rejected("UNAUTHORIZED_SENDER", "agent is not assigned to this attempt")

    if (
        isinstance(message, ApprovalRequestMessage)
        and message.payload.requested_by != message.sender
    ):
        raise Rejected("UNAUTHORIZED_SENDER", "requested_by is not the sender")
    return message, task.status is TaskState.CANCELLED


def protocol_error(rejection: Rejected, data: str, agent_id: str) -> ProtocolError:
    """Build the reply. Only identifiers are copied from the rejected message."""
    try:
        raw = json.loads(data)
    except (ValueError, RecursionError):
        raw = {}
    if not isinstance(raw, dict):
        raw = {}

    def identifier(name: str) -> str | None:
        value = raw.get(name)
        return value if isinstance(value, str) and 0 < len(value) <= 200 else None

    return ProtocolError(
        schema_version="0.1",
        message_id=f"MSG-{uuid4().hex}",
        correlation_id=identifier("message_id"),
        sender="ORCHESTRATOR",
        receiver=agent_id,
        timestamp=datetime.now(UTC),
        message_type="protocol_error",
        workflow_id=identifier("workflow_id"),
        task_id=identifier("task_id"),
        attempt_id=identifier("attempt_id"),
        payload=ProtocolErrorPayload(
            error_code=rejection.code,
            details=rejection.reason,
            rejected_message_id=identifier("message_id"),
        ),
    )
