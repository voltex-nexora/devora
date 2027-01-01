"""Attempt admission and atomic assignment/outbox tests for COMP-002."""

import asyncio
from datetime import UTC, datetime

import pytest

from voltex_devora.core.models import ExpectedOutput, Task, TaskState, Workflow, WorkflowState
from voltex_devora.core.models.task import Priority
from voltex_devora.orchestrator.attempts import AttemptAdmissionError, AttemptCoordinator
from voltex_devora.orchestrator.resources import ResourceLockManager


def make_task(
    task_id: str = "T1",
    *,
    status: TaskState = TaskState.READY,
    dependencies: tuple[str, ...] = (),
    resources: tuple[str, ...] = (),
) -> Task:
    active = status in {
        TaskState.ASSIGNED,
        TaskState.ACCEPTED,
        TaskState.RUNNING,
        TaskState.VALIDATING,
        TaskState.COMPLETED,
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
        resources=resources,
        priority=Priority.NORMAL,
        attempt_id=f"old-{task_id}" if active else None,
        assigned_agent="AG-01" if active else None,
    )


def make_workflow(status: WorkflowState = WorkflowState.RUNNING) -> Workflow:
    return Workflow(
        workflow_id="W1",
        created_at=datetime(2027, 1, 1, tzinfo=UTC),
        status=status,
    )


class StateWriter:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.calls: list[dict[str, object]] = []

    async def transition_task(self, task_id: str, target: TaskState, **kwargs: object) -> Task:
        self.calls.append({"task_id": task_id, "target": target, **kwargs})
        if self.fail:
            raise RuntimeError("storage unavailable")
        task = make_task(task_id)
        return task.evolve(
            status=target,
            attempt_id=str(kwargs["attempt_id"]),
            assigned_agent=str(kwargs["agent_id"]),
            version=task.version + 1,
        )


def coordinator(
    writer: StateWriter,
    resources: ResourceLockManager,
    ids: list[str],
    limit: int = 4,
):
    return AttemptCoordinator(
        writer,
        resources,
        id_factory=lambda: ids.pop(0),
        admission_lock=asyncio.Lock(),
        max_concurrent_tasks=limit,
        clock=lambda: datetime(2027, 1, 1, tzinfo=UTC),
    )


def test_assignment_and_outbox_are_one_state_manager_transition() -> None:
    async def scenario() -> None:
        writer = StateWriter()
        resources = ResourceLockManager()
        service = coordinator(writer, resources, ["attempt-new", "message-new"])

        assigned = await service.assign(
            make_task(resources=("file:src/main.py",)),
            make_workflow(),
            (make_task(resources=("file:src/main.py",)),),
            agent_id="AG-01",
        )

        assert assigned.status is TaskState.ASSIGNED
        assert len(writer.calls) == 1
        call = writer.calls[0]
        assert call["target"] is TaskState.ASSIGNED
        assert call["attempt_id"] == "attempt-new"
        outbox = call["outbox"]
        assert len(outbox) == 1
        assert outbox[0].message_id == "message-new"
        assert outbox[0].attempt_id == "attempt-new"
        reservation = await resources.snapshot()
        assert len(reservation) == 1 and reservation[0].promoted

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("workflow_status", "task_status"),
    [
        (WorkflowState.PAUSED, TaskState.READY),
        (WorkflowState.RUNNING, TaskState.CREATED),
    ],
)
def test_assignment_rejects_ineligible_workflow_or_task(
    workflow_status: WorkflowState, task_status: TaskState
) -> None:
    async def scenario() -> None:
        writer = StateWriter()
        service = coordinator(writer, ResourceLockManager(), ["attempt", "message"])
        task = make_task(status=task_status)
        with pytest.raises(AttemptAdmissionError):
            await service.assign(task, make_workflow(workflow_status), (task,), agent_id="AG-01")
        assert not writer.calls

    asyncio.run(scenario())


def test_assignment_rejects_incomplete_dependencies_and_capacity() -> None:
    async def scenario() -> None:
        writer = StateWriter()
        service = coordinator(writer, ResourceLockManager(), ["attempt", "message"], limit=1)
        child = make_task(dependencies=("parent",))
        with pytest.raises(AttemptAdmissionError, match="dependencies"):
            await service.assign(child, make_workflow(), (child,), agent_id="AG-01")

        active = make_task("active", status=TaskState.RUNNING)
        ready = make_task()
        with pytest.raises(AttemptAdmissionError, match="concurrency"):
            await service.assign(ready, make_workflow(), (active, ready), agent_id="AG-01")
        assert not writer.calls

    asyncio.run(scenario())


def test_failed_state_transition_releases_provisional_reservation() -> None:
    async def scenario() -> None:
        writer = StateWriter(fail=True)
        resources = ResourceLockManager()
        service = coordinator(writer, resources, ["attempt", "message"])
        task = make_task(resources=("file:src/main.py",))
        with pytest.raises(RuntimeError, match="storage unavailable"):
            await service.assign(task, make_workflow(), (task,), agent_id="AG-01")
        assert not await resources.snapshot()
        assert await resources.reserve("T2", "next-attempt", ("file:src/main.py",))

    asyncio.run(scenario())


def test_assignment_rejects_duplicate_or_empty_generated_ids() -> None:
    async def scenario() -> None:
        writer = StateWriter()
        service = coordinator(writer, ResourceLockManager(), ["same", "same"])
        task = make_task()
        with pytest.raises(AttemptAdmissionError, match="fresh, distinct"):
            await service.assign(task, make_workflow(), (task,), agent_id="AG-01")
        assert not writer.calls

    asyncio.run(scenario())
