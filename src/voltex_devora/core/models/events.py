"""Audit event contract (ADR-003 section 21).

Events record accepted and rejected transition requests. Whether a transition
is allowed is decided by COMP-005. Text fields must never contain secrets; the
producer is responsible for that.
"""

from typing import Annotated, Literal

from pydantic import Field, TypeAdapter

from voltex_devora.core.models.base import DevoraModel, NonEmptyStr, UtcDatetime
from voltex_devora.core.models.states import TaskState, WorkflowState


class _AuditEvent(DevoraModel):
    workflow_id: NonEmptyStr
    trigger: NonEmptyStr
    actor: NonEmptyStr
    timestamp: UtcDatetime
    reason: NonEmptyStr
    accepted: bool


class WorkflowAuditEvent(_AuditEvent):
    entity: Literal["workflow"]
    previous_state: WorkflowState
    requested_state: WorkflowState


class TaskAuditEvent(_AuditEvent):
    entity: Literal["task"]
    task_id: NonEmptyStr
    attempt_id: NonEmptyStr | None = None
    previous_state: TaskState
    requested_state: TaskState


# Separate classes because both state enums share names such as READY and RUNNING.
AuditEvent = Annotated[WorkflowAuditEvent | TaskAuditEvent, Field(discriminator="entity")]

_ADAPTER: TypeAdapter[AuditEvent] = TypeAdapter(AuditEvent)


def parse_audit_event(data: str | bytes) -> AuditEvent:
    """Validate stored JSON. Raises `pydantic.ValidationError` if it is invalid."""
    return _ADAPTER.validate_json(data)
