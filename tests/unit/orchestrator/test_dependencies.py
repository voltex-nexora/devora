"""Pure dependency and candidate-ordering behavior for COMP-002."""

from voltex_devora.core.models import ExpectedOutput, Task, TaskState
from voltex_devora.core.models.task import Priority
from voltex_devora.orchestrator.dependencies import (
    dependencies_completed,
    ready_tasks,
    unfinished_dependents,
)


def make_task(
    task_id: str,
    *,
    status: TaskState = TaskState.READY,
    dependencies: tuple[str, ...] = (),
    priority: Priority = Priority.NORMAL,
) -> Task:
    has_attempt = status in {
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
        attempt_id=f"attempt-{task_id}" if has_attempt else None,
        assigned_agent="AG-01" if has_attempt else None,
    )


def test_ready_tasks_require_completed_dependencies_and_sort_by_priority() -> None:
    tasks = (
        make_task("blocked", dependencies=("pending",)),
        make_task("low", priority=Priority.LOW),
        make_task("normal", priority=Priority.NORMAL),
        make_task("high-z", priority=Priority.HIGH),
        make_task("high-a", priority=Priority.HIGH),
        make_task("pending", status=TaskState.RUNNING),
        make_task("done", status=TaskState.COMPLETED),
        make_task("dependent-done", status=TaskState.COMPLETED, dependencies=("done",)),
    )

    assert [task.task_id for task in ready_tasks(tasks)] == [
        "high-a",
        "high-z",
        "normal",
        "low",
    ]


def test_dependencies_completed_requires_existing_completed_records() -> None:
    task = make_task("child", dependencies=("parent",))

    assert not dependencies_completed(task, (task,))
    assert not dependencies_completed(
        task,
        (task, make_task("parent", status=TaskState.RUNNING)),
    )
    assert dependencies_completed(
        task,
        (task, make_task("parent", status=TaskState.COMPLETED)),
    )


def test_unfinished_dependents_excludes_terminal_tasks_and_sorts_ids() -> None:
    tasks = (
        make_task("z-child", dependencies=("parent",)),
        make_task("a-child", dependencies=("parent",)),
        make_task("done-child", status=TaskState.COMPLETED, dependencies=("parent",)),
        make_task("unrelated"),
    )

    assert [task.task_id for task in unfinished_dependents("parent", tasks)] == [
        "a-child",
        "z-child",
    ]
