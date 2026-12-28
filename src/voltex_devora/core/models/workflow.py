"""Workflow data contract (ADR-003). Transition rules belong to COMP-005."""

from typing import Annotated, Self

from pydantic import Field, model_validator

from voltex_devora.core.models.base import DevoraModel, NonEmptyStr, UtcDatetime
from voltex_devora.core.models.states import WorkflowState

# The states from which ADR-003 section 8.1 allows PAUSED.
_RESUMABLE = frozenset(
    {
        WorkflowState.PLANNING,
        WorkflowState.READY,
        WorkflowState.RUNNING,
        WorkflowState.WAITING,
        WorkflowState.FINALIZING,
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
        if self.resume_state is not None and self.resume_state not in _RESUMABLE:
            raise ValueError(f"cannot resume to {self.resume_state}")
        return self
