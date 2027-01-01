"""The State Manager: the only component that changes workflow and task state."""

from collections.abc import Callable, Iterable
from datetime import UTC, datetime

from voltex_devora.core.exceptions import ConcurrencyConflictError, DevoraError
from voltex_devora.core.interfaces import Storage, UnitOfWork
from voltex_devora.core.models import (
    ApprovalDecision,
    ApprovalRecord,
    Message,
    Task,
    TaskState,
    Workflow,
    WorkflowState,
)
from voltex_devora.core.models.events import TaskAuditEvent, WorkflowAuditEvent
from voltex_devora.state import guards
from voltex_devora.state.errors import GuardFailedError, InvalidTransitionError
from voltex_devora.state.transitions import (
    TASK_TRANSITIONS,
    TERMINAL_TASK_STATES,
    TERMINAL_WORKFLOW_STATES,
    WORKFLOW_TRANSITIONS,
)


def _now() -> datetime:
    return datetime.now(UTC)


class StateManager:
    def __init__(
        self, storage: Storage, *, max_retries: int, clock: Callable[[], datetime] = _now
    ) -> None:
        self._storage = storage
        self._max_retries = max_retries
        self._clock = clock

    async def create_workflow(self, workflow_id: str) -> Workflow:
        workflow = Workflow(workflow_id=workflow_id, created_at=self._clock())
        async with self._storage.transaction() as unit:
            await unit.add_workflow(workflow)
        return workflow

    async def create_tasks(self, workflow_id: str, tasks: Iterable[Task]) -> None:
        new = tuple(tasks)
        async with self._storage.transaction() as unit:
            workflow = await unit.get_workflow(workflow_id)
            guards.require(workflow.status not in TERMINAL_WORKFLOW_STATES, "workflow is finished")
            graph = await self._tasks(unit, workflow_id)
            for task in new:
                self._check_new_task(task, workflow_id)
                graph[task.task_id] = task
            guards.check_dependency_graph(graph)
            for task in new:
                await unit.add_task(task)

    async def replace_task(self, task_id: str, replacement: Task, *, expected_version: int) -> Task:
        """Record `replaced_by` and move unfinished dependents to the replacement."""
        async with self._storage.transaction() as unit:
            old = await unit.get_task(task_id)
            self._check_new_task(replacement, old.workflow_id)
            workflow = await unit.get_workflow(old.workflow_id)
            guards.require(workflow.status not in TERMINAL_WORKFLOW_STATES, "workflow is finished")
            guards.require(
                old.status in {TaskState.FAILED, TaskState.CANCELLED},
                "only a failed or cancelled task can be replaced",
            )
            guards.require(old.replaced_by is None, "task is already replaced")
            guards.require(
                replacement.optional == old.optional,
                "a replacement keeps the optional setting",
            )
            graph = await self._tasks(unit, old.workflow_id)
            moved = [
                task.evolve(
                    dependencies=tuple(
                        dict.fromkeys(
                            replacement.task_id if d == task_id else d for d in task.dependencies
                        )
                    ),
                    version=task.version + 1,
                )
                for task in graph.values()
                if task_id in task.dependencies and task.status not in TERMINAL_TASK_STATES
            ]
            graph[replacement.task_id] = replacement
            graph.update({task.task_id: task for task in moved})
            guards.check_dependency_graph(graph)
            await unit.add_task(replacement)
            await unit.update_task(
                old.evolve(replaced_by=replacement.task_id, version=old.version + 1),
                expected_version=expected_version,
            )
            for task in moved:
                await unit.update_task(task, expected_version=task.version - 1)
        return replacement

    async def transition_workflow(
        self,
        workflow_id: str,
        target: WorkflowState,
        *,
        expected_version: int,
        trigger: str,
        actor: str,
        reason: str,
        outbox: Iterable[Message] = (),
        processed_message_id: str | None = None,
    ) -> Workflow:
        previous: WorkflowState | None = None

        def event(state: WorkflowState, accepted: bool, why: str) -> WorkflowAuditEvent:
            return WorkflowAuditEvent(
                entity="workflow",
                workflow_id=workflow_id,
                previous_state=state,
                requested_state=target,
                trigger=trigger,
                actor=actor,
                timestamp=self._clock(),
                reason=why,
                accepted=accepted,
            )

        try:
            async with self._storage.transaction() as unit:
                current = await unit.get_workflow(workflow_id)
                previous = current.status
                if processed_message_id and not await unit.mark_processed(processed_message_id):
                    return current
                self._check_version(current.version, expected_version)
                if target not in WORKFLOW_TRANSITIONS[current.status]:
                    raise InvalidTransitionError(f"{current.status} to {target} is not allowed")
                tasks = await self._tasks(unit, workflow_id)
                if current.status is WorkflowState.PAUSED:
                    guards.check_resume(current, target)
                if target is WorkflowState.COMPLETED:
                    guards.check_completion(tasks)
                updated = current.evolve(
                    status=target,
                    resume_state=current.status if target is WorkflowState.PAUSED else None,
                    version=current.version + 1,
                )
                await unit.update_workflow(updated, expected_version=expected_version)
                await unit.append_audit_event(event(current.status, True, reason))
                if target in {WorkflowState.FAILED, WorkflowState.CANCELLED}:
                    await self._cancel_unfinished(unit, tasks, target, trigger, actor, reason)
                for message in outbox:
                    await unit.add_outbox_message(message)
                return updated
        except DevoraError as error:
            if previous is not None:
                await self._record_rejection(event(previous, False, error.message))
            raise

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
        approval: ApprovalRecord | None = None,
        approval_id: str | None = None,
        outbox: Iterable[Message] = (),
        processed_message_id: str | None = None,
    ) -> Task:
        """Apply one task transition.

        `attempt_id` is the new attempt when leaving READY, and otherwise must
        match the active one. `approval` is the pending request saved when
        entering WAITING_APPROVAL; `approval_id` names the decision used to leave.
        """
        current: Task | None = None

        def event(task: Task, accepted: bool, why: str) -> TaskAuditEvent:
            return self._task_event(task, target, trigger, actor, why, accepted)

        try:
            async with self._storage.transaction() as unit:
                current = await unit.get_task(task_id)
                if processed_message_id and not await unit.mark_processed(processed_message_id):
                    return current
                self._check_version(current.version, expected_version)
                if target not in TASK_TRANSITIONS[current.status]:
                    raise InvalidTransitionError(f"{current.status} to {target} is not allowed")
                changes = await self._guard_task(
                    unit, current, target, actor, attempt_id, agent_id, approval, approval_id
                )
                updated = current.evolve(status=target, version=current.version + 1, **changes)
                await unit.update_task(updated, expected_version=expected_version)
                if approval is not None:
                    await unit.save_approval(approval)
                recorded = current.evolve(attempt_id=updated.attempt_id)
                await unit.append_audit_event(event(recorded, True, reason))
                for message in outbox:
                    await unit.add_outbox_message(message)
                return updated
        except DevoraError as error:
            if current is not None:
                await self._record_rejection(event(current, False, error.message))
            raise

    async def get_approval(self, approval_id: str) -> ApprovalRecord:
        """Return the persisted approval record without exposing the storage layer."""
        async with self._storage.transaction() as unit:
            return await unit.get_approval(approval_id)

    async def record_approval_decision(self, decision: ApprovalDecision) -> ApprovalRecord:
        """Persist a decision; an exact replay returns the stored record.

        Conflicting decisions for an already-decided approval are rejected.
        The approver is authenticated by COMP-009.
        """
        async with self._storage.transaction() as unit:
            record = await unit.get_approval(decision.approval_id)
            if record.decision is not None:
                guards.require(
                    record.decision == decision,
                    "approval is already decided with a different decision",
                )
                return record
            task = await unit.get_task(record.task_id)
            guards.require(
                task.status is TaskState.WAITING_APPROVAL and task.attempt_id == record.attempt_id,
                "the attempt is no longer waiting for this approval",
            )
            decided = record.evolve(decision=decision)
            await unit.save_approval(decided)
        return decided

    async def _guard_task(
        self,
        unit: UnitOfWork,
        task: Task,
        target: TaskState,
        actor: str,
        attempt_id: str | None,
        agent_id: str | None,
        approval: ApprovalRecord | None,
        approval_id: str | None,
    ) -> dict[str, object]:
        """Check the guards and return the fields that change with the state."""
        workflow = await unit.get_workflow(task.workflow_id)
        changes: dict[str, object] = {}
        leaving_ready = task.status is TaskState.READY
        if actor.startswith("AG-"):
            guards.require(
                actor == task.assigned_agent and attempt_id == task.attempt_id,
                "event is not from the active attempt",
            )
        elif attempt_id is not None and not leaving_ready:
            guards.require(attempt_id == task.attempt_id, "attempt_id is not the active one")

        if target is not TaskState.CANCELLED and target is not TaskState.FAILED:
            guards.require(workflow.status not in TERMINAL_WORKFLOW_STATES, "workflow is finished")
        if target is TaskState.READY:
            guards.check_dependencies_completed(task, await self._tasks(unit, task.workflow_id))

        if leaving_ready and target in {TaskState.ASSIGNED, TaskState.WAITING_APPROVAL}:
            guards.check_new_attempt(attempt_id, await unit.task_history(task.task_id))
            changes["attempt_id"] = attempt_id

        if target is TaskState.WAITING_APPROVAL:
            guards.require(approval is not None, "a pending approval request is required")
            assert approval is not None
            guards.require(
                approval.decision is None
                and approval.task_id == task.task_id
                and approval.workflow_id == task.workflow_id
                and approval.attempt_id == changes.get("attempt_id", task.attempt_id),
                "approval request does not match the task and attempt",
            )
            guards.check_rejected_not_repeated(
                approval,
                await self._tasks(unit, task.workflow_id),
                await unit.list_approvals(task.workflow_id),
            )
        else:
            guards.require(approval is None, "approval requests belong to WAITING_APPROVAL")

        if task.status is TaskState.WAITING_APPROVAL and target is not TaskState.CANCELLED:
            history = await unit.task_history(task.task_id)
            before = next(
                e.status for e in reversed(history) if e.status is not TaskState.WAITING_APPROVAL
            )
            expected = TaskState.ASSIGNED if before is TaskState.READY else TaskState.RUNNING
            guards.require(target is expected, f"this approval leads to {expected}")
            guards.check_approval(
                approval_id, task, await unit.list_approvals(task.workflow_id), self._clock()
            )

        if target is TaskState.ASSIGNED:
            guards.require(workflow.status is WorkflowState.RUNNING, "workflow is not RUNNING")
            guards.require(agent_id is not None, "an agent is required")
            changes["assigned_agent"] = agent_id

        if target is TaskState.RETRY_PENDING:
            guards.require(task.retry_count < self._max_retries, "retry limit reached")
            changes["retry_count"] = task.retry_count + 1
        return changes

    async def _cancel_unfinished(
        self,
        unit: UnitOfWork,
        tasks: dict[str, Task],
        workflow_target: WorkflowState,
        trigger: str,
        actor: str,
        reason: str,
    ) -> None:
        for task in tasks.values():
            if task.status in TERMINAL_TASK_STATES:
                continue
            await unit.update_task(
                task.evolve(status=TaskState.CANCELLED, version=task.version + 1),
                expected_version=task.version,
            )
            await unit.append_audit_event(
                self._task_event(
                    task,
                    TaskState.CANCELLED,
                    trigger,
                    actor,
                    f"workflow {workflow_target}: {reason}",
                    True,
                )
            )

    def _task_event(
        self,
        task: Task,
        target: TaskState,
        trigger: str,
        actor: str,
        reason: str,
        accepted: bool,
    ) -> TaskAuditEvent:
        return TaskAuditEvent(
            entity="task",
            workflow_id=task.workflow_id,
            task_id=task.task_id,
            attempt_id=task.attempt_id,
            previous_state=task.status,
            requested_state=target,
            trigger=trigger,
            actor=actor,
            timestamp=self._clock(),
            reason=reason,
            accepted=accepted,
        )

    async def _record_rejection(self, event: TaskAuditEvent | WorkflowAuditEvent) -> None:
        # A separate transaction: the rejected change has already been rolled back.
        async with self._storage.transaction() as unit:
            await unit.append_audit_event(event)

    @staticmethod
    def _check_version(actual: int, expected: int) -> None:
        if actual != expected:
            raise ConcurrencyConflictError("record changed since it was read")

    @staticmethod
    def _check_new_task(task: Task, workflow_id: str) -> None:
        if (
            task.workflow_id != workflow_id
            or task.status is not TaskState.CREATED
            or task.version != 1
            or task.retry_count != 0
            or task.attempt_id is not None
            or task.replaced_by is not None
        ):
            raise GuardFailedError("a new task must be a fresh CREATED task of this workflow")

    @staticmethod
    async def _tasks(unit: UnitOfWork, workflow_id: str) -> dict[str, Task]:
        return {task.task_id: task for task in await unit.list_tasks(workflow_id)}
