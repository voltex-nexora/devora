"""In-memory fakes exercise the component Protocol contracts."""

import asyncio
import contextlib
from collections.abc import AsyncIterator
from typing import Literal

import pytest

from voltex_devora.core.exceptions import (
    ConcurrencyConflictError,
    DuplicateRecordError,
    NotFoundError,
)
from voltex_devora.core.interfaces import (
    AgentChannel,
    AgentHandler,
    Orchestrator,
    Storage,
    UnitOfWork,
)
from voltex_devora.core.models import (
    Agent,
    ApprovalDecision,
    ApprovalRecord,
    AuditEvent,
    ExpectedOutput,
    Message,
    Task,
    Workflow,
)
from voltex_devora.core.models.message import (
    ApprovalRequestMessage,
    ApprovalResponseMessage,
    TaskAck,
    TaskAssignment,
    TaskCancel,
    TaskError,
    TaskProgress,
    TaskResult,
)


class FakeAgentChannel:
    async def report_progress(self, message: TaskProgress) -> None: ...

    async def request_approval(self, message: ApprovalRequestMessage) -> ApprovalResponseMessage:
        raise NotImplementedError


class FakeAgentHandler:
    @property
    def metadata(self) -> Agent:
        raise NotImplementedError

    async def acknowledge(self, assignment: TaskAssignment) -> TaskAck:
        raise NotImplementedError

    async def execute(
        self, assignment: TaskAssignment, channel: AgentChannel
    ) -> TaskResult | TaskError:
        raise NotImplementedError

    async def cancel(self, message: TaskCancel) -> None: ...


class FakeOrchestrator:
    async def submit(self, request: str, *, actor: str) -> Workflow:
        raise NotImplementedError

    async def get_workflow(self, workflow_id: str) -> Workflow:
        raise NotImplementedError

    async def list_tasks(self, workflow_id: str) -> tuple[Task, ...]:
        raise NotImplementedError

    async def pause(self, workflow_id: str, *, actor: str) -> Workflow:
        raise NotImplementedError

    async def resume(self, workflow_id: str, *, actor: str) -> Workflow:
        raise NotImplementedError

    async def cancel(self, workflow_id: str, *, actor: str) -> Workflow:
        raise NotImplementedError

    async def decide_approval(self, decision: ApprovalDecision) -> ApprovalRecord:
        raise NotImplementedError

    async def resolve_escalation(
        self, workflow_id: str, task_id: str, *, action: Literal["replace", "fail"], actor: str
    ) -> Workflow:
        raise NotImplementedError


class FakeUnit:
    def __init__(self, tasks: dict[str, Task]) -> None:
        self.tasks = tasks
        self.processed: set[str] = set()

    async def get_workflow(self, workflow_id: str) -> Workflow:
        raise NotFoundError(workflow_id)

    async def add_workflow(self, workflow: Workflow) -> None: ...

    async def list_unfinished_workflows(self) -> tuple[Workflow, ...]:
        return ()

    async def update_workflow(self, workflow: Workflow, *, expected_version: int) -> None: ...

    async def get_task(self, task_id: str) -> Task:
        if task_id not in self.tasks:
            raise NotFoundError(task_id)
        return self.tasks[task_id]

    async def list_tasks(self, workflow_id: str) -> tuple[Task, ...]:
        return tuple(t for t in self.tasks.values() if t.workflow_id == workflow_id)

    async def task_history(self, task_id: str) -> tuple[Task, ...]:
        return ()

    async def add_task(self, task: Task) -> None:
        if task.task_id in self.tasks:
            raise DuplicateRecordError(task.task_id)
        self.tasks[task.task_id] = task

    async def update_task(self, task: Task, *, expected_version: int) -> None:
        current = await self.get_task(task.task_id)
        if current.version != expected_version or task.version != expected_version + 1:
            raise ConcurrencyConflictError(task.task_id)
        self.tasks[task.task_id] = task

    async def save_approval(self, record: ApprovalRecord) -> None: ...

    async def get_approval(self, approval_id: str) -> ApprovalRecord:
        raise NotFoundError(approval_id)

    async def list_approvals(self, workflow_id: str) -> tuple[ApprovalRecord, ...]:
        return ()

    async def append_audit_event(self, event: AuditEvent) -> None: ...

    async def add_outbox_message(self, message: Message) -> None: ...

    async def pending_outbox_messages(self) -> tuple[Message, ...]:
        return ()

    async def mark_dispatched(self, message_id: str) -> None: ...

    async def is_processed(self, message_id: str) -> bool:
        return message_id in self.processed

    async def mark_processed(self, message_id: str) -> bool:
        new = message_id not in self.processed
        self.processed.add(message_id)
        return new

    async def load_message_ordering(
        self, task_id: str, attempt_id: str
    ) -> tuple[int, tuple[Message, ...]] | None:
        return None

    async def save_message_ordering(
        self,
        task_id: str,
        attempt_id: str,
        expected_sequence: int,
        held_messages: tuple[Message, ...],
    ) -> None: ...

    async def list_message_ordering(
        self,
    ) -> tuple[tuple[str, str, int, tuple[Message, ...]], ...]:
        return ()


class FakeStorage:
    def __init__(self) -> None:
        self.tasks: dict[str, Task] = {}

    @contextlib.asynccontextmanager
    async def transaction(self) -> AsyncIterator[UnitOfWork]:
        working = dict(self.tasks)
        yield FakeUnit(working)
        self.tasks = working


def make_task() -> Task:
    return Task(
        task_id="T",
        workflow_id="W",
        description="d",
        context={},
        constraints=(),
        task_type="code",
        expected_output=ExpectedOutput(format="code", acceptance_criteria=()),
    )


def test_all_component_fakes_satisfy_the_protocols() -> None:
    storage: Storage = FakeStorage()
    channel: AgentChannel = FakeAgentChannel()
    handler: AgentHandler = FakeAgentHandler()
    orchestrator: Orchestrator = FakeOrchestrator()

    assert isinstance(storage, Storage)
    assert isinstance(FakeUnit({}), UnitOfWork)
    assert isinstance(channel, AgentChannel)
    assert isinstance(handler, AgentHandler)
    assert isinstance(orchestrator, Orchestrator)


def test_version_conflict_rolls_the_transaction_back() -> None:
    async def scenario() -> None:
        storage = FakeStorage()
        async with storage.transaction() as unit:
            await unit.add_task(make_task())
        with pytest.raises(ConcurrencyConflictError):
            async with storage.transaction() as unit:
                await unit.update_task(make_task().evolve(version=2), expected_version=1)
                await unit.update_task(make_task().evolve(version=2), expected_version=1)
        assert storage.tasks["T"].version == 1

    asyncio.run(scenario())


def test_any_exception_rolls_the_transaction_back() -> None:
    async def scenario() -> None:
        storage = FakeStorage()
        with pytest.raises(RuntimeError, match="abort"):
            async with storage.transaction() as unit:
                await unit.add_task(make_task())
                raise RuntimeError("abort")
        assert storage.tasks == {}

    asyncio.run(scenario())


def test_message_processing_is_idempotent_within_a_unit_of_work() -> None:
    async def scenario() -> None:
        unit = FakeUnit({})
        assert await unit.mark_processed("MSG-1") is True
        assert await unit.mark_processed("MSG-1") is False

    asyncio.run(scenario())


def test_duplicate_task_insert_is_rejected_without_overwriting() -> None:
    async def scenario() -> None:
        unit = FakeUnit({"T": make_task()})
        replacement = make_task().evolve(description="replacement")
        with pytest.raises(DuplicateRecordError):
            await unit.add_task(replacement)
        assert (await unit.get_task("T")).description == "d"

    asyncio.run(scenario())
