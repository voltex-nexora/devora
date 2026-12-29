"""Conditions checked before a change. Pure functions over stored records."""

from collections.abc import Mapping
from datetime import datetime

from voltex_devora.core.models import ApprovalRecord, Task, TaskState, Workflow, WorkflowState
from voltex_devora.state.errors import GuardFailedError
from voltex_devora.state.transitions import TERMINAL_TASK_STATES


def require(condition: bool, message: str) -> None:
    if not condition:
        raise GuardFailedError(message)


def check_dependency_graph(tasks: Mapping[str, Task]) -> None:
    """Reject unknown dependencies and cycles (ADR-003 section 12)."""
    done: set[str] = set()
    for start in tasks:
        path: set[str] = set()
        stack = [(start, False)]
        while stack:
            task_id, leaving = stack.pop()
            if leaving:
                path.discard(task_id)
                done.add(task_id)
                continue
            if task_id in done:
                continue
            require(task_id not in path, "dependency cycle")
            path.add(task_id)
            stack.append((task_id, True))
            for dependency in tasks[task_id].dependencies:
                require(dependency in tasks, f"unknown dependency {dependency}")
                stack.append((dependency, False))


def check_dependencies_completed(task: Task, tasks: Mapping[str, Task]) -> None:
    for dependency in task.dependencies:
        found = tasks.get(dependency)
        require(
            found is not None and found.status is TaskState.COMPLETED,
            f"dependency {dependency} is not completed",
        )


def check_new_attempt(attempt_id: str | None, history: tuple[Task, ...]) -> None:
    require(attempt_id is not None, "an attempt_id is required")
    require(
        all(entry.attempt_id != attempt_id for entry in history),
        "attempt_id was already used for this task",
    )


def check_approval(
    approval_id: str | None,
    task: Task,
    records: tuple[ApprovalRecord, ...],
    now: datetime,
) -> None:
    """The newest approval of the active attempt must be approved and unexpired."""
    attempt = [r for r in records if r.task_id == task.task_id and r.attempt_id == task.attempt_id]
    require(bool(attempt), "no approval exists for this attempt")
    require(all(r.decision is not None for r in attempt), "an approval is still pending")
    newest = max(attempt, key=lambda r: r.created_at)
    require(newest.request.approval_id == approval_id, "approval is not the current one")
    assert newest.decision is not None
    require(newest.decision.decision == "approved", "the operation was rejected")
    require(now < newest.decision.expires_at, "approval has expired")


def check_rejected_not_repeated(
    record: ApprovalRecord,
    tasks: Mapping[str, Task],
    records: tuple[ApprovalRecord, ...],
) -> None:
    """A task, and its replacements, must not ask for a rejected operation again."""
    chain = {record.task_id}
    while True:
        older = {t.task_id for t in tasks.values() if t.replaced_by in chain} - chain
        if not older:
            break
        chain |= older
    for other in records:
        require(
            not (
                other.task_id in chain
                and other.decision is not None
                and other.decision.decision == "rejected"
                and other.request.operation == record.request.operation
                and other.request.target == record.request.target
            ),
            "this operation was already rejected",
        )


def check_resume(workflow: Workflow, target: WorkflowState) -> None:
    require(
        target in {workflow.resume_state, WorkflowState.WAITING, WorkflowState.CANCELLED},
        f"a paused workflow resumes to {workflow.resume_state}",
    )


def check_completion(tasks: Mapping[str, Task]) -> None:
    """ADR-003 section 20: required work is done and optional tasks are finished."""
    for task in tasks.values():
        if task.optional:
            require(task.status in TERMINAL_TASK_STATES, f"{task.task_id} is not finished")
            continue
        last = task
        while last.replaced_by is not None:
            require(last.replaced_by in tasks, "replacement task is missing")
            last = tasks[last.replaced_by]
        require(last.status is TaskState.COMPLETED, f"{task.task_id} is not completed")
