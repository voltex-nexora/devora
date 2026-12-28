"""Task data contract (COMP-001 TDD section 8.1)."""

from enum import StrEnum
from typing import Annotated, Self

from pydantic import Field, JsonValue, model_validator

from voltex_devora.core.models.base import AgentId, DevoraModel, NonEmptyStr
from voltex_devora.core.models.states import TaskState

_NEEDS_ASSIGNMENT = frozenset({TaskState.ASSIGNED, TaskState.ACCEPTED, TaskState.RUNNING})
_REPLACEABLE = frozenset({TaskState.FAILED, TaskState.CANCELLED})


class Priority(StrEnum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"


class FailurePolicy(StrEnum):
    FAIL_WORKFLOW = "fail_workflow"
    REPLAN = "replan"
    CONTINUE = "continue"


class ExpectedOutput(DevoraModel):
    format: NonEmptyStr
    acceptance_criteria: tuple[NonEmptyStr, ...]


class Task(DevoraModel):
    """An immutable task record."""

    task_id: NonEmptyStr
    workflow_id: NonEmptyStr
    description: NonEmptyStr
    context: dict[str, JsonValue]
    constraints: tuple[NonEmptyStr, ...]
    task_type: NonEmptyStr
    expected_output: ExpectedOutput
    status: TaskState = TaskState.CREATED
    assigned_agent: AgentId | None = None
    dependencies: tuple[NonEmptyStr, ...] = ()
    resources: tuple[NonEmptyStr, ...] = ()
    priority: Priority = Priority.NORMAL
    attempt_id: NonEmptyStr | None = None
    retry_count: Annotated[int, Field(ge=0)] = 0
    optional: bool = False
    failure_policy: FailurePolicy = FailurePolicy.FAIL_WORKFLOW
    replaced_by: NonEmptyStr | None = None
    version: Annotated[int, Field(ge=1)] = 1

    @model_validator(mode="after")
    def _check_consistency(self) -> Self:
        if self.failure_policy is FailurePolicy.CONTINUE and not self.optional:
            raise ValueError("failure_policy 'continue' requires an optional task")
        if len(set(self.dependencies)) != len(self.dependencies):
            raise ValueError("dependencies must not contain duplicates")
        if self.task_id in self.dependencies:
            raise ValueError("a task cannot depend on itself")
        if self.status in _NEEDS_ASSIGNMENT and (
            self.assigned_agent is None or self.attempt_id is None
        ):
            raise ValueError(f"{self.status} requires assigned_agent and attempt_id")
        if self.replaced_by is not None:
            if self.status not in _REPLACEABLE:
                raise ValueError("replaced_by is allowed only on FAILED or CANCELLED tasks")
            if self.replaced_by == self.task_id:
                raise ValueError("a task cannot replace itself")
        return self
