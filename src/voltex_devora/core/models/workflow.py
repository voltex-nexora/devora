"""Workflow data contract (ADR-003). Transition rules belong to COMP-005."""

from typing import Annotated, Self

from pydantic import Field, model_validator

from voltex_devora.core.models.base import DevoraModel, NonEmptyStr, UtcDatetime
from voltex_devora.core.models.states import WorkflowState

_NOT_RESUMABLE = frozenset(
    {
        WorkflowState.PAUSED,
        WorkflowState.COMPLETED,
        WorkflowState.FAILED,
        WorkflowState.CANCELLED,
    }
)


class Workflow(DevoraModel):
    """An immutable workflow record."""

    workflow_id: NonEmptyStr
    created_at: UtcDatetime
    status: WorkflowState = WorkflowState.CREATED
    resume_state: WorkflowState | None = None
    version: Annotated[int, Field(ge=1)] = 1

    @model_validator(mode="after")
    def _check_resume_state(self) -> Self:
        paused = self.status is WorkflowState.PAUSED
        if paused != (self.resume_state is not None):
            raise ValueError("resume_state is required when PAUSED and forbidden otherwise")
        if self.resume_state in _NOT_RESUMABLE:
            raise ValueError(f"cannot resume to {self.resume_state}")
        return self
