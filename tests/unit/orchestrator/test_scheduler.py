"""Deterministic scheduler candidate selection tests for COMP-002."""

import pytest

from voltex_devora.core.models import ExpectedOutput, Task, TaskState, WorkflowState
from voltex_devora.core.models.task import Priority
from voltex_devora.orchestrator.scheduler import select_candidates


def make_task(
    task_id: str,
    *,
    status: TaskState = TaskState.READY,
    dependencies: tuple[str, ...] = (),
    priority: Priority = Priority.NORMAL,
) -> Task:
    active = status in {
        TaskState.ASSIGNED,
        TaskState.ACCEPTED,
        TaskState.RUNNING,
        TaskState.VALIDATING,
        TaskState.COMPLETED,
        TaskState.FAILED,
        TaskState.CANCELLED,
    }
    return Task(
        task_id=task_id,
        workflow_id="W1",
        description=f"Task {task_id}",
        context={},
        constraints=(),
        task_type="code",
        expected_output=ExpectedOutput(format="code", acceptance_criteria=()),
        status=status,
        dependencies=dependencies,
        priority=priority,
        attempt_id=f"attempt-{task_id}" if active else None,
        assigned_agent="AG-01" if active else None,
    )


def test_candidates_respect_priority_dependency_and_capacity() -> None:
    tasks = (
        make_task("blocked", dependencies=("waiting",), priority=Priority.HIGH),
        make_task("low", priority=Priority.LOW),
        make_task("normal", priority=Priority.NORMAL),
        make_task("high-b", priority=Priority.HIGH),
        make_task("high-a", priority=Priority.HIGH),
        make_task("active", status=TaskState.RUNNING),
        make_task("waiting", status=TaskState.ACCEPTED),
    )

    selected = select_candidates(
        tasks,
        workflow_status=WorkflowState.RUNNING,
        max_concurrent_tasks=4,
    )

    assert [task.task_id for task in selected] == ["high-a", "high-b"]


@pytest.mark.parametrize(
    "status",
    [
        WorkflowState.CREATED,
        WorkflowState.PLANNING,
        WorkflowState.READY,
        WorkflowState.PAUSED,
        WorkflowState.WAITING,
        WorkflowState.FINALIZING,
        WorkflowState.COMPLETED,
        WorkflowState.FAILED,
        WorkflowState.CANCELLED,
    ],
)
def test_non_running_workflow_never_schedules(status: WorkflowState) -> None:
    assert not select_candidates(
        (make_task("ready"),),
        workflow_status=status,
        max_concurrent_tasks=4,
    )


def test_active_attempts_consume_capacity() -> None:
    tasks = (
        make_task("active-1", status=TaskState.ASSIGNED),
        make_task("active-2", status=TaskState.VALIDATING),
        make_task("ready-a"),
        make_task("ready-b"),
    )

    selected = select_candidates(
        tasks,
        workflow_status=WorkflowState.RUNNING,
        max_concurrent_tasks=3,
    )

    assert [task.task_id for task in selected] == ["ready-a"]


@pytest.mark.parametrize("limit", [0, 65])
def test_invalid_concurrency_limit_is_rejected(limit: int) -> None:
    with pytest.raises(ValueError, match="between 1 and 64"):
        select_candidates(
            (make_task("ready"),),
            workflow_status=WorkflowState.RUNNING,
            max_concurrent_tasks=limit,
        )
