"""Deterministic, bounded candidate selection for COMP-002."""

from collections.abc import Iterable

from voltex_devora.core.models.states import TaskState, WorkflowState
from voltex_devora.core.models.task import Task
from voltex_devora.orchestrator.dependencies import ready_tasks

_ACTIVE_STATES = frozenset(
    {
        TaskState.ASSIGNED,
        TaskState.ACCEPTED,
        TaskState.RUNNING,
        TaskState.VALIDATING,
    }
)


def select_candidates(
    tasks: Iterable[Task],
    *,
    workflow_status: WorkflowState,
    max_concurrent_tasks: int,
) -> tuple[Task, ...]:
    """Return at most the currently available assignment slots.

    Only RUNNING workflows schedule. Existing active attempts consume capacity.
    READY tasks with incomplete/missing dependencies are excluded. Ordering is
    HIGH, NORMAL, LOW, then task_id as the deterministic FIFO fallback because
    the current Task contract has no creation timestamp.
    """
    if not 1 <= max_concurrent_tasks <= 64:
        raise ValueError("max_concurrent_tasks must be between 1 and 64")
    if workflow_status is not WorkflowState.RUNNING:
        return ()

    records = tuple(tasks)
    active_count = sum(task.status in _ACTIVE_STATES for task in records)
    available = max_concurrent_tasks - active_count
    if available <= 0:
        return ()
    return ready_tasks(records)[:available]
