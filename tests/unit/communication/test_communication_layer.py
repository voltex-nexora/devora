"""Communication Layer behavior on a real State Manager and SQLite database."""

import asyncio
import json
import sqlite3
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from voltex_devora.communication import CommunicationLayer, MessageRejectedError
from voltex_devora.core.exceptions import DuplicateRecordError, NotFoundError
from voltex_devora.core.models import ExpectedOutput, Task, TaskState, WorkflowState
from voltex_devora.core.models.agent import Agent
from voltex_devora.core.models.message import Message, parse_message
from voltex_devora.state import SqliteStorage, StateManager

NOW = datetime(2026, 12, 31, 10, 0, tzinfo=UTC)
FROM_AGENT = {"task_ack", "task_progress", "task_result", "task_error", "approval_request"}


def message(kind: str, payload: dict[str, Any], **changes: Any) -> Message:
    sender, receiver = "ORCHESTRATOR", "AG-03"
    if kind in FROM_AGENT:
        sender, receiver = receiver, sender
    data: dict[str, Any] = {
        "schema_version": "0.1",
        "message_id": f"M-{kind}",
        "correlation_id": None,
        "workflow_id": "W",
        "task_id": "T1",
        "attempt_id": "A1",
        "sender": sender,
        "receiver": receiver,
        "message_type": kind,
        "timestamp": NOW.isoformat(),
        "payload": payload,
        **changes,
    }
    return parse_message(json.dumps(data))


ACK = {"accepted": True, "reason": None}
RESULT = {"status": "completed", "summary": "ok", "artifacts": [], "validation_info": {}}
APPROVAL = {
    "approval_id": "P1",
    "operation": "delete",
    "target": "x",
    "description": "d",
    "requested_by": "AG-03",
}
ASSIGNMENT = {
    "description": "d",
    "context": {},
    "constraints": [],
    "expected_output": {"format": "code", "acceptance_criteria": []},
    "priority": "normal",
}


def progress(number: int, **changes: Any) -> Message:
    return message(
        "task_progress",
        {"progress_status": "in_progress", "progress_summary": "s"},
        sequence_number=number,
        message_id=f"M-{number}",
        **changes,
    )


def result(number: int = 1) -> Message:
    return message("task_result", RESULT, sequence_number=number)


class Directory:
    def __init__(self, **changes: Any) -> None:
        self.agent = Agent(
            agent_id="AG-03",
            name="Coder",
            version="1.0.0",
            capabilities=("code",),
            supported_task_types=("code",),
            protocol_versions=("0.1",),
            enabled=True,
            **changes,
        )

    async def get(self, agent_id: str) -> Agent:
        if agent_id != self.agent.agent_id:
            raise NotFoundError("unknown agent")
        return self.agent


class Inbox:
    def __init__(self) -> None:
        self.received: list[str] = []
        self.events: list[str] = []
        self.fail = False

    async def receive(self, message: Message) -> None:
        if self.fail:
            raise RuntimeError("state update failed")
        self.received.append(message.message_id)

    async def on_timeout(self, assignment: Any, kind: str) -> None:
        self.events.append(f"{kind} timeout")

    async def on_agent_failure(self, assignment: Any) -> None:
        self.events.append("failure")

    async def on_sequence_gap(self, w: str, t: str, a: str, missing: int) -> None:
        self.events.append(f"gap {missing}")


class Coder:
    def __init__(self, metadata: Agent) -> None:
        self.metadata = metadata
        self.ack_delay = 0.0
        self.execute_delay = 0.0
        self.executions = 0
        self.approval: str | None = None
        self.ask = False
        self.broken = False

    async def acknowledge(self, assignment: Any) -> Any:
        await asyncio.sleep(self.ack_delay)
        return message("task_ack", ACK)

    async def execute(self, assignment: Any, channel: Any) -> Any:
        self.executions += 1
        if self.broken:
            raise RuntimeError("broken agent")
        await asyncio.sleep(self.execute_delay)
        if self.ask:
            answer = await channel.request_approval(message("approval_request", APPROVAL))
            self.approval = answer.payload.decision
        return result()

    async def cancel(self, message: Any) -> None:
        return None


class World:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.storage = SqliteStorage(path)
        self.manager = StateManager(self.storage, max_retries=1)
        self.inbox = Inbox()
        self.directory = Directory()
        self.coder = Coder(self.directory.agent)
        self.layer = self.new_layer()
        self.channel = self.layer.register(self.coder)

    async def restart(self) -> None:
        await self.layer.close()
        self.storage.close()
        self.storage = SqliteStorage(self.path)
        self.manager = StateManager(self.storage, max_retries=1)
        self.layer = self.new_layer()
        self.channel = self.layer.register(self.coder)
        await self.layer.recover_pending()

    def new_layer(self) -> CommunicationLayer:
        return CommunicationLayer(
            self.storage,
            self.directory,
            self.inbox,
            ack_timeout=0.05,
            execution_timeout=0.05,
            gap_timeout=0.05,
            max_payload_bytes=10_000,
        )

    async def move(self, target: TaskState, **kwargs: Any) -> None:
        async with self.storage.transaction() as unit:
            version = (await unit.get_task("T1")).version
        await self.manager.transition_task(
            "T1",
            target,
            expected_version=version,
            trigger="t",
            actor="ORCHESTRATOR",
            reason="r",
            **kwargs,
        )

    async def assign(self, outbox: tuple[Message, ...] = ()) -> None:
        await self.manager.create_workflow("W")
        await self.manager.create_tasks(
            "W",
            (
                Task(
                    task_id="T1",
                    workflow_id="W",
                    description="d",
                    context={},
                    constraints=(),
                    task_type="code",
                    expected_output=ExpectedOutput(format="code", acceptance_criteria=()),
                ),
            ),
        )
        states = (WorkflowState.PLANNING, WorkflowState.READY, WorkflowState.RUNNING)
        for version, state in enumerate(states, start=1):
            await self.manager.transition_workflow(
                "W", state, expected_version=version, trigger="t", actor="x", reason="r"
            )
        await self.move(TaskState.READY)
        await self.move(TaskState.ASSIGNED, attempt_id="A1", agent_id="AG-03", outbox=outbox)

    async def pending(self) -> int:
        async with self.storage.transaction() as unit:
            return len(await unit.pending_outbox_messages())


def run(tmp_path: Path, scenario: Callable[[World], Awaitable[None]]) -> None:
    world = World(tmp_path / "c.db")

    async def main() -> None:
        try:
            await scenario(world)
        finally:
            await world.layer.close()

    try:
        asyncio.run(main())
    finally:
        world.storage.close()


async def refused(world: World, sent: Message) -> str:
    with pytest.raises(MessageRejectedError) as error:
        await world.channel.send(sent)
    assert world.inbox.received == []
    return error.value.reply.payload.error_code


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"sender": "AG-05"}, "UNAUTHORIZED_SENDER"),
        ({"task_id": "other"}, "UNAUTHORIZED_SENDER"),
        ({"workflow_id": "other"}, "UNAUTHORIZED_SENDER"),
        ({"attempt_id": "A0"}, "UNAUTHORIZED_SENDER"),
    ],
)
def test_wrong_sender_or_assignment(tmp_path: Path, changes: dict[str, Any], code: str) -> None:
    async def scenario(world: World) -> None:
        await world.assign()
        assert await refused(world, message("task_ack", ACK, **changes)) == code

    run(tmp_path, scenario)


def test_agent_cannot_name_another_requester(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.assign()
        sent = message("approval_request", {**APPROVAL, "requested_by": "AG-05"})
        assert await refused(world, sent) == "UNAUTHORIZED_SENDER"

    run(tmp_path, scenario)


def test_disabled_agent_size_version_and_bad_input(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.assign()
        good = message("task_ack", ACK).model_dump_json()
        cases = {
            "x" * 20_000: "PAYLOAD_TOO_LARGE",
            "not json": "INVALID_MESSAGE",
            "[]": "INVALID_MESSAGE",
            good.replace('"0.1"', '"9.9"'): "UNSUPPORTED_VERSION",
            good.replace('"accepted":true', '"accepted":"yes"'): "INVALID_MESSAGE",
        }
        for data, code in cases.items():
            reply = await world.layer.receive("AG-03", data)
            assert reply is not None and reply.payload.error_code == code, data[:30]
        world.directory.agent = world.directory.agent.evolve(enabled=False)
        assert await refused(world, message("task_ack", ACK)) == "UNAUTHORIZED_SENDER"

    run(tmp_path, scenario)


def test_orchestrator_message_types_are_refused(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.assign()
        sent = message(
            "task_cancel",
            {"reason": "r", "requested_by": "u", "cancellation_policy": "stop_safely"},
        )
        forged = sent.model_dump_json().replace('"sender":"ORCHESTRATOR"', '"sender":"AG-03"')
        reply = await world.layer.receive("AG-03", forged)
        assert reply is not None and reply.payload.error_code == "INVALID_MESSAGE"

    run(tmp_path, scenario)


def test_duplicates_are_dropped_also_after_restart(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.assign()
        await world.channel.send(message("task_ack", ACK))
        await world.channel.send(message("task_ack", ACK))
        await world.restart()
        await world.channel.send(message("task_ack", ACK))
        assert world.inbox.received == ["M-task_ack"]

    run(tmp_path, scenario)


def test_sqlite_v1_schema_migrates_for_ordering_state(tmp_path: Path) -> None:
    path = tmp_path / "legacy.db"
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE schema_version (version INTEGER NOT NULL)")
    connection.execute("INSERT INTO schema_version VALUES (1)")
    connection.commit()
    connection.close()

    storage = SqliteStorage(path)

    async def scenario() -> None:
        async with storage.transaction() as unit:
            await unit.save_message_ordering("T1", "A1", 1, ())
            assert await unit.load_message_ordering("T1", "A1") == (1, ())

    try:
        asyncio.run(scenario())
    finally:
        storage.close()


def test_failed_processing_is_not_marked(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.assign()
        world.inbox.fail = True
        with pytest.raises(RuntimeError):
            await world.channel.send(progress(1))
        world.inbox.fail = False
        await world.channel.send(progress(1))
        assert world.inbox.received == ["M-1"]

    run(tmp_path, scenario)


def test_messages_are_released_in_order(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.assign()
        await world.channel.send(progress(3))
        await world.channel.send(progress(2))
        assert world.inbox.received == []
        await world.restart()
        await world.channel.send(progress(1))
        await world.layer.wait_idle()
        assert world.inbox.received == ["M-1", "M-2", "M-3"]
        assert world.inbox.events == []
        with pytest.raises(MessageRejectedError):
            await world.channel.send(message("task_result", RESULT, sequence_number=2))

    run(tmp_path, scenario)


def test_an_unfilled_gap_is_reported(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.assign()
        await world.channel.send(progress(2))
        await world.restart()
        await world.layer.wait_idle()
        assert world.inbox.events == ["gap 1"] and world.inbox.received == []

    run(tmp_path, scenario)


def test_results_of_cancelled_tasks_are_ignored(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.assign()
        await world.move(TaskState.CANCELLED)
        await world.channel.send(result())
        assert world.inbox.received == []

    run(tmp_path, scenario)



def test_recovery_discards_held_messages_for_cancelled_attempt(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.assign()
        await world.channel.send(progress(2))
        await world.move(TaskState.CANCELLED)
        await world.restart()
        assert world.inbox.received == []
        async with world.storage.transaction() as unit:
            saved = await unit.load_message_ordering("T1", "A1")
        assert saved == (1, ())

    run(tmp_path, scenario)

def test_assignment_runs_once_and_is_marked(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.assign(outbox=(message("task_assignment", ASSIGNMENT),))
        world.coder.ack_delay = 0.01
        await world.layer.dispatch_pending()
        await world.layer.dispatch_pending()
        await world.layer.wait_idle()
        assert world.coder.executions == 1 and await world.pending() == 0
        assert world.inbox.received == ["M-task_ack", "M-task_result"]

    run(tmp_path, scenario)


def test_timeouts_are_reported_without_state_change(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.assign(outbox=(message("task_assignment", ASSIGNMENT),))
        world.coder.execute_delay = 0.1
        await world.layer.dispatch_pending()
        await world.layer.wait_idle()
        assert world.inbox.events == ["execution timeout"]
        assert world.inbox.received[-1] == "M-task_result"
        async with world.storage.transaction() as unit:
            assert (await unit.get_task("T1")).status is TaskState.ASSIGNED

    run(tmp_path, scenario)


def test_acknowledgement_timeout(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.assign(outbox=(message("task_assignment", ASSIGNMENT),))
        world.coder.ack_delay = 1
        await world.layer.dispatch_pending()
        await world.layer.wait_idle()
        assert world.inbox.events == ["acknowledgement timeout"]
        assert world.coder.executions == 0 and await world.pending() == 0

    run(tmp_path, scenario)


def test_approval_response_reaches_the_waiting_agent(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.assign(outbox=(message("task_assignment", ASSIGNMENT),))
        world.coder.ask = True
        world.layer._execution_timeout = 5
        await world.layer.dispatch_pending()
        for _ in range(100):
            if "M-approval_request" in world.inbox.received:
                break
            await asyncio.sleep(0.01)
        response = message(
            "approval_response",
            {
                "approval_id": "P1",
                "decision": "approved",
                "operation": "delete",
                "target": "x",
                "decision_by": "USER-1",
                "decision_timestamp": NOW.isoformat(),
                "expires_at": (NOW + timedelta(hours=1)).isoformat(),
            },
            correlation_id="M-approval_request",
        )
        async with world.storage.transaction() as unit:
            await unit.add_outbox_message(response)
        await world.layer.dispatch_pending()
        await world.layer.wait_idle()
        assert world.coder.approval == "approved"

    run(tmp_path, scenario)


def test_one_channel_per_agent(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        with pytest.raises(DuplicateRecordError):
            world.layer.register(world.coder)

    run(tmp_path, scenario)


def test_handler_exception_is_an_agent_failure(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.assign(outbox=(message("task_assignment", ASSIGNMENT),))
        world.coder.broken = True
        await world.layer.dispatch_pending()
        await world.layer.wait_idle()
        assert world.inbox.events == ["failure"] and await world.pending() == 0

    run(tmp_path, scenario)


def test_cancel_releases_an_agent_waiting_for_approval(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.assign()
        waiting = asyncio.create_task(
            world.channel.request_approval(message("approval_request", APPROVAL))  # type: ignore[arg-type]
        )
        while not world.inbox.received:
            await asyncio.sleep(0.01)
        cancel = message(
            "task_cancel",
            {"reason": "r", "requested_by": "u", "cancellation_policy": "stop_safely"},
        )
        async with world.storage.transaction() as unit:
            await unit.add_outbox_message(cancel)
        await world.layer.dispatch_pending()
        with pytest.raises(asyncio.CancelledError):
            await waiting

    run(tmp_path, scenario)


def test_duplicate_of_a_held_message_is_dropped_and_logged(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    async def scenario(world: World) -> None:
        await world.assign()
        with caplog.at_level("INFO", logger="voltex_devora.communication"):
            await world.channel.send(progress(2))
            await world.channel.send(progress(2))
        assert [r.getMessage() for r in caplog.records] == ["duplicate"]
        await world.channel.send(progress(1))
        assert world.inbox.received == ["M-1", "M-2"]

    run(tmp_path, scenario)


def test_cancelled_task_is_not_started(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.assign(outbox=(message("task_assignment", ASSIGNMENT),))
        await world.move(TaskState.CANCELLED)
        await world.layer.dispatch_pending()
        await world.layer.wait_idle()
        assert world.coder.executions == 0 and await world.pending() == 0

    run(tmp_path, scenario)


def test_cancel_during_acknowledgement_stops_execution(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.assign(outbox=(message("task_assignment", ASSIGNMENT),))
        world.coder.ack_delay = 0.02
        await world.layer.dispatch_pending()
        await world.move(TaskState.CANCELLED)
        await world.layer.wait_idle()
        assert world.coder.executions == 0

    run(tmp_path, scenario)
