"""Storage contract (ADR-003 sections 18 and 19), implemented for COMP-005."""

from contextlib import AbstractAsyncContextManager
from typing import Protocol, runtime_checkable

from voltex_devora.core.models.approval import ApprovalRecord
from voltex_devora.core.models.events import AuditEvent
from voltex_devora.core.models.message import Message
from voltex_devora.core.models.task import Task
from voltex_devora.core.models.workflow import Workflow


@runtime_checkable
class UnitOfWork(Protocol):
    """Changes made here commit together or not at all.

    `get_*` raises `NotFoundError`. `add_*` raises `DuplicateRecordError`.
    `update_*` raises `ConcurrencyConflictError` unless the stored version equals
    `expected_version`, and the new record's version must be one higher.
    """

    async def get_workflow(self, workflow_id: str) -> Workflow: ...

    async def add_workflow(self, workflow: Workflow) -> None: ...

    async def list_unfinished_workflows(self) -> tuple[Workflow, ...]:
        """Workflows not COMPLETED, FAILED, or CANCELLED, for restart recovery."""
        ...

    async def update_workflow(self, workflow: Workflow, *, expected_version: int) -> None: ...

    async def get_task(self, task_id: str) -> Task: ...

    async def list_tasks(self, workflow_id: str) -> tuple[Task, ...]: ...

    async def task_history(self, task_id: str) -> tuple[Task, ...]:
        """Every stored version of a task, oldest first."""
        ...

    async def add_task(self, task: Task) -> None: ...

    async def update_task(self, task: Task, *, expected_version: int) -> None: ...

    async def save_approval(self, record: ApprovalRecord) -> None: ...

    async def get_approval(self, approval_id: str) -> ApprovalRecord: ...

    async def list_approvals(self, workflow_id: str) -> tuple[ApprovalRecord, ...]: ...

    async def append_audit_event(self, event: AuditEvent) -> None: ...

    async def add_outbox_message(self, message: Message) -> None: ...

    async def pending_outbox_messages(self) -> tuple[Message, ...]: ...

    async def mark_dispatched(self, message_id: str) -> None: ...

    async def is_processed(self, message_id: str) -> bool: ...

    async def load_message_ordering(
        self, task_id: str, attempt_id: str
    ) -> tuple[int, tuple[Message, ...]] | None:
        """Load the durable next sequence and messages held behind a gap."""
        ...

    async def save_message_ordering(
        self,
        task_id: str,
        attempt_id: str,
        expected_sequence: int,
        held_messages: tuple[Message, ...],
    ) -> None:
        """Atomically persist the ordering cursor and held messages."""
        ...

    async def list_message_ordering(
        self,
    ) -> tuple[tuple[str, str, int, tuple[Message, ...]], ...]:
        """List persisted attempts with held messages for startup recovery."""
        ...

    async def mark_processed(self, message_id: str) -> bool:
        """Record an incoming message. Returns False if it was already recorded."""
        ...


@runtime_checkable
class Storage(Protocol):
    def transaction(self) -> AbstractAsyncContextManager[UnitOfWork]:
        """Commit on normal exit, roll back if the block raises."""
        ...
