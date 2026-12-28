"""Inter-agent message contract (ADR-002, agent-message.schema.json)."""

from typing import Annotated, ClassVar, Literal, Self

from pydantic import Field, JsonValue, TypeAdapter, model_validator

from voltex_devora.core.models.approval import ApprovalDecision, ApprovalRequest
from voltex_devora.core.models.base import DevoraModel, NonEmptyStr, UtcDatetime, WireModel
from voltex_devora.core.models.task import ExpectedOutput, Priority

Party = Annotated[str, Field(pattern=r"^(ORCHESTRATOR|AG-0[1-8])$")]
SequenceNumber = Annotated[int, Field(ge=1)]
Strings = tuple[NonEmptyStr, ...]


class TaskAssignmentPayload(DevoraModel):
    description: NonEmptyStr
    context: dict[str, JsonValue]
    constraints: Strings
    expected_output: ExpectedOutput
    priority: Priority


class TaskAckPayload(WireModel):
    omit_when_none = frozenset({"agent_status"})

    accepted: bool
    reason: str | None
    agent_status: NonEmptyStr | None = None

    @model_validator(mode="after")
    def _rejection_needs_reason(self) -> Self:
        if not self.accepted and not self.reason:
            raise ValueError("a rejected assignment requires a reason")
        return self


class TaskProgressPayload(WireModel):
    omit_when_none = frozenset({"completed_steps", "remaining_steps"})

    progress_status: Literal["in_progress", "blocked"]
    progress_summary: NonEmptyStr
    completed_steps: Strings | None = None
    remaining_steps: Strings | None = None


class Artifact(DevoraModel):
    artifact_id: NonEmptyStr
    artifact_type: NonEmptyStr
    reference: NonEmptyStr


class TaskResultPayload(DevoraModel):
    status: Literal["completed", "partial"]
    summary: NonEmptyStr
    artifacts: tuple[Artifact, ...]
    validation_info: dict[str, JsonValue]


class TaskErrorPayload(WireModel):
    omit_when_none = frozenset({"recommended_action"})

    category: Literal["execution_error", "dependency_error", "timeout", "invalid_input"]
    error_code: NonEmptyStr
    details: NonEmptyStr
    recoverable: bool
    recommended_action: NonEmptyStr | None = None


class TaskCancelPayload(DevoraModel):
    reason: NonEmptyStr
    requested_by: NonEmptyStr
    cancellation_policy: Literal["stop_safely"]


class ProtocolErrorPayload(WireModel):
    omit_when_none = frozenset({"supported_versions"})

    error_code: Literal[
        "INVALID_MESSAGE",
        "UNSUPPORTED_VERSION",
        "UNAUTHORIZED_SENDER",
        "PAYLOAD_TOO_LARGE",
        "SEQUENCE_GAP",
    ]
    details: NonEmptyStr
    rejected_message_id: str | None
    supported_versions: Strings | None = None


class _Envelope(WireModel):
    schema_version: Literal["0.1"]
    message_id: NonEmptyStr
    correlation_id: str | None
    sender: Party
    receiver: Party
    timestamp: UtcDatetime

    # ADR-002 section 7: every message goes between the Orchestrator and one agent.
    from_agent: ClassVar[bool] = False

    @model_validator(mode="after")
    def _check_direction(self) -> Self:
        agent, other = self.sender, self.receiver
        if not self.from_agent:
            agent, other = other, agent
        if agent == "ORCHESTRATOR" or other != "ORCHESTRATOR":
            direction = "agent to ORCHESTRATOR" if self.from_agent else "ORCHESTRATOR to agent"
            raise ValueError(f"this message type goes from {direction}")
        return self


class _TaskMessage(_Envelope):
    workflow_id: NonEmptyStr
    task_id: NonEmptyStr
    attempt_id: NonEmptyStr


class _Unsequenced(_TaskMessage):
    omit_when_none = frozenset({"sequence_number"})

    sequence_number: SequenceNumber | None = None


class _Sequenced(_TaskMessage):
    sequence_number: SequenceNumber


class TaskAssignment(_Unsequenced):
    message_type: Literal["task_assignment"]
    payload: TaskAssignmentPayload


class TaskAck(_Unsequenced):
    from_agent = True

    message_type: Literal["task_ack"]
    payload: TaskAckPayload


class TaskProgress(_Sequenced):
    from_agent = True

    message_type: Literal["task_progress"]
    payload: TaskProgressPayload


class TaskResult(_Sequenced):
    from_agent = True

    message_type: Literal["task_result"]
    payload: TaskResultPayload


class TaskError(_Sequenced):
    from_agent = True

    message_type: Literal["task_error"]
    payload: TaskErrorPayload


class TaskCancel(_Unsequenced):
    message_type: Literal["task_cancel"]
    payload: TaskCancelPayload


class ApprovalRequestMessage(_Unsequenced):
    from_agent = True

    message_type: Literal["approval_request"]
    payload: ApprovalRequest


class ApprovalResponseMessage(_Unsequenced):
    message_type: Literal["approval_response"]
    payload: ApprovalDecision


class ProtocolError(_Envelope):
    omit_when_none = frozenset({"sequence_number"})

    message_type: Literal["protocol_error"]
    workflow_id: str | None
    task_id: str | None
    attempt_id: str | None
    sequence_number: SequenceNumber | None = None
    payload: ProtocolErrorPayload


Message = Annotated[
    TaskAssignment
    | TaskAck
    | TaskProgress
    | TaskResult
    | TaskError
    | TaskCancel
    | ApprovalRequestMessage
    | ApprovalResponseMessage
    | ProtocolError,
    Field(discriminator="message_type"),
]

_ADAPTER: TypeAdapter[Message] = TypeAdapter(Message)


def parse_message(data: str | bytes) -> Message:
    """Validate wire JSON. Raises `pydantic.ValidationError` if it is invalid."""
    return _ADAPTER.validate_json(data)
