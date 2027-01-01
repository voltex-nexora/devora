"""Pure retry and task-failure policy decisions for COMP-002."""

from enum import StrEnum

from voltex_devora.core.models.states import TaskState, WorkflowState
from voltex_devora.core.models.task import FailurePolicy, Task

_RETRYABLE_TASK_STATES = frozenset(
    {
        TaskState.ASSIGNED,
        TaskState.ACCEPTED,
        TaskState.RUNNING,
        TaskState.VALIDATING,
    }
)


class FailureDisposition(StrEnum):
    """Orchestrator action required after a task exhausts safe retry options."""

    ESCALATE = "escalate"
    REPLAN = "replan"
    CONTINUE = "continue"


def failure_disposition(task: Task) -> FailureDisposition:
    """Map the persisted task policy to an orchestration decision.

    ESCALATE keeps unfinished dependents blocked while a human resolves the
    failed required task. REPLAN returns control to the planner. CONTINUE is
    valid only for optional tasks (also enforced by the Task model).
    """
    if task.failure_policy is FailurePolicy.FAIL_WORKFLOW:
        return FailureDisposition.ESCALATE
    if task.failure_policy is FailurePolicy.REPLAN:
        return FailureDisposition.REPLAN
    if task.failure_policy is FailurePolicy.CONTINUE and task.optional:
        return FailureDisposition.CONTINUE
    raise ValueError("continue failure policy requires an optional task")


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
