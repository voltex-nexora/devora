"""Pure retry eligibility policy for COMP-002."""

from voltex_devora.core.models.states import TaskState, WorkflowState
from voltex_devora.core.models.task import Task

_RETRYABLE_TASK_STATES = frozenset(
    {
        TaskState.ASSIGNED,
        TaskState.ACCEPTED,
        TaskState.RUNNING,
        TaskState.VALIDATING,
    }
)


def can_retry(
    task: Task,
    *,
    recoverable: bool,
    workflow_status: WorkflowState,
    prior_attempt_inactive: bool,
    side_effects_safe: bool,
    max_retries: int,
) -> bool:
    """Return whether a failed attempt may safely enter RETRY_PENDING.

    The caller must establish side-effect safety through inspection or a known
    idempotency guarantee. A timeout alone must never set that condition.
    """
    if max_retries < 0:
        raise ValueError("max_retries must not be negative")
    return (
        task.status in _RETRYABLE_TASK_STATES
        and recoverable
        and workflow_status is WorkflowState.RUNNING
        and task.retry_count < max_retries
        and prior_attempt_inactive
        and side_effects_safe
    )
