"""Dependency readiness and deterministic candidate ordering for COMP-002."""

from collections.abc import Iterable

from voltex_devora.core.models.task import Priority, Task
from voltex_devora.core.models.states import TaskState

_PRIORITY_ORDER = {
    Priority.HIGH: 0,
    Priority.NORMAL: 1,
    Priority.LOW: 2,
}


def ready_tasks(tasks: Iterable[Task]) -> tuple[Task, ...]:
    """Return dependency-complete READY tasks in deterministic scheduling order.

    Persisted task records remain the source of truth. This function is a pure
    projection and deliberately does not mutate or cache the task graph.
    """
    records = tuple(tasks)
    by_id = {task.task_id: task for task in records}
    completed = {
        task.task_id for task in records if task.status is TaskState.COMPLETED
    }
    candidates = (
        task
        for task in records
        if task.status is TaskState.READY
        and all(dependency in completed for dependency in task.dependencies)
    )
    return tuple(
        sorted(
            candidates,
            key=lambda task: (_PRIORITY_ORDER[task.priority], task.task_id),
        )
    )


def dependencies_completed(task: Task, tasks: Iterable[Task]) -> bool:
    """Return whether every declared dependency exists and is COMPLETED."""
    by_id = {record.task_id: record for record in tasks}
    return all(
        dependency in by_id and by_id[dependency].status is TaskState.COMPLETED
        for dependency in task.dependencies
    )


def unfinished_dependents(task_id: str, tasks: Iterable[Task]) -> tuple[Task, ...]:
    """Return non-terminal tasks that directly depend on task_id."""
    terminal = {TaskState.COMPLETED, TaskState.FAILED, TaskState.CANCELLED}
    return tuple(
        sorted(
            (
                task
                for task in tasks
                if task_id in task.dependencies and task.status not in terminal
            ),
            key=lambda task: task.task_id,
        )
    )
