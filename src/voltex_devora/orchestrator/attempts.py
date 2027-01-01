"""Attempt creation and atomic assignment/outbox coordination for COMP-002."""

import asyncio
from collections.abc import Callable, Iterable
from datetime import UTC, datetime

from typing import Protocol

from voltex_devora.core.models.message import TaskAssignment, TaskAssignmentPayload
from voltex_devora.core.models.states import TaskState, WorkflowState
from voltex_devora.core.models.task import Task
from voltex_devora.core.models.workflow import Workflow
from voltex_devora.orchestrator.dependencies import dependencies_completed
from voltex_devora.orchestrator.resources import ResourceLockManager


class TaskStateWriter(Protocol):
    """The COMP-005 API used to atomically persist assignment and outbox."""

    async def transition_task(
        self,
        task_id: str,
        target: TaskState,
        *,
        expected_version: int,
        trigger: str,
        actor: str,
        reason: str,
        attempt_id: str | None = None,
        agent_id: str | None = None,
        outbox: Iterable[TaskAssignment] = (),
    ) -> Task: ...


class AttemptAdmissionError(RuntimeError):
    """A task did not satisfy the current attempt-admission conditions."""


class AttemptCoordinator:
    """Create attempts under a gate shared with scheduling and dispatch.

    The caller must pass the same admission lock used by the scheduler and
    outbox dispatcher. Agent eligibility is resolved by the owning agent
    directory before this method is called.
    """

    def __init__(
        self,
        state_writer: TaskStateWriter,
        resources: ResourceLockManager,
        *,
        id_factory: Callable[[], str],
        admission_lock: asyncio.Lock,
        max_concurrent_tasks: int,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if not 1 <= max_concurrent_tasks <= 64:
            raise ValueError("max_concurrent_tasks must be between 1 and 64")
        self._state_writer = state_writer
        self._resources = resources
        self._id_factory = id_factory
        self._admission_lock = admission_lock
        self._max_concurrent_tasks = max_concurrent_tasks
        self._clock = clock

    async def assign(
        self,
        task: Task,
        workflow: Workflow,
        tasks: Iterable[Task],
        *,
        agent_id: str,
    ) -> Task:
        """Persist READY→ASSIGNED and its TaskAssignment in one COMP-005 call."""
        async with self._admission_lock:
            records = tuple(tasks)
            if workflow.status is not WorkflowState.RUNNING:
                raise AttemptAdmissionError("workflow is not RUNNING")
            if task.workflow_id != workflow.workflow_id or task.status is not TaskState.READY:
                raise AttemptAdmissionError("task is not READY in the supplied workflow")
            if not dependencies_completed(task, records):
                raise AttemptAdmissionError("task dependencies are not all COMPLETED")
            active = sum(
                item.status
                in {
                    TaskState.ASSIGNED,
                    TaskState.ACCEPTED,
                    TaskState.RUNNING,
                    TaskState.VALIDATING,
                }
                for item in records
            )
            if active >= self._max_concurrent_tasks:
                raise AttemptAdmissionError("concurrency limit reached")

            attempt_id = self._id_factory()
            message_id = self._id_factory()
            existing_attempts = {item.attempt_id for item in records if item.attempt_id}
            if (
                not attempt_id
                or not message_id
                or attempt_id == message_id
                or attempt_id in existing_attempts
            ):
                raise AttemptAdmissionError("IdFactory must return fresh, distinct non-empty IDs")

            reserved = await self._resources.reserve(task.task_id, attempt_id, task.resources)
            if not reserved:
                raise AttemptAdmissionError("resource admission is blocked or conflicted")

            assignment = TaskAssignment(
                schema_version="0.1",
                message_id=message_id,
                correlation_id=None,
                sender="ORCHESTRATOR",
                receiver=agent_id,
                timestamp=self._clock(),
                workflow_id=task.workflow_id,
                task_id=task.task_id,
                attempt_id=attempt_id,
                message_type="task_assignment",
                payload=TaskAssignmentPayload(
                    description=task.description,
                    context=task.context,
                    constraints=task.constraints,
                    expected_output=task.expected_output,
                    priority=task.priority,
                ),
            )
            try:
                assigned = await self._state_writer.transition_task(
                    task.task_id,
                    TaskState.ASSIGNED,
                    expected_version=task.version,
                    trigger="scheduler.assignment",
                    actor="ORCHESTRATOR",
                    reason="task admitted and assigned",
                    attempt_id=attempt_id,
                    agent_id=agent_id,
                    outbox=(assignment,),
                )
            except Exception:
                await self._resources.release(attempt_id)
                raise

            # Keep the reservation if promotion unexpectedly fails: the durable
            # ASSIGNED record exists, so releasing it would permit unsafe overlap.
            await self._resources.promote(attempt_id)
            return assigned
