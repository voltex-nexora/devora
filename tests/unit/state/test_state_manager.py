"""State Manager behavior on a real SQLite database."""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from voltex_devora.core.exceptions import ConcurrencyConflictError, DuplicateRecordError
from voltex_devora.core.models import (
    ApprovalDecision,
    ApprovalRecord,
    ApprovalRequest,
    ExpectedOutput,
    RiskLevel,
    Task,
    TaskState,
    WorkflowState,
)
from voltex_devora.core.models.message import TaskCancel
from voltex_devora.state import (
    GuardFailedError,
    IntegrityViolationError,
    InvalidTransitionError,
    SqliteStorage,
    StateManager,
)

NOW = datetime(2026, 12, 29, 10, 0, tzinfo=UTC)
TS = TaskState
WS = WorkflowState


def task(task_id: str = "T1", **changes: Any) -> Task:
    data: dict[str, Any] = {
        "task_id": task_id,
        "workflow_id": "W",
        "description": "d",
        "context": {},
        "constraints": (),
        "task_type": "code",
        "expected_output": ExpectedOutput(format="code", acceptance_criteria=()),
    }
    return Task(**{**data, **changes})


class World:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.storage = SqliteStorage(path)
        self.manager = StateManager(self.storage, max_retries=1, clock=lambda: NOW)

    async def get_task(self, task_id: str = "T1") -> Task:
        async with self.storage.transaction() as unit:
            return await unit.get_task(task_id)

    async def workflow(self, *targets: WorkflowState) -> None:
        for target in targets:
            async with self.storage.transaction() as unit:
                version = (await unit.get_workflow("W")).version
            await self.manager.transition_workflow(
                "W", target, expected_version=version, trigger="t", actor="ORCHESTRATOR", reason="r"
            )

    async def move(
        self, target: TaskState, task_id: str = "T1", actor: str = "ORCHESTRATOR", **kwargs: Any
    ) -> Task:
        version = (await self.get_task(task_id)).version
        return await self.manager.transition_task(
            task_id,
            target,
            expected_version=version,
            trigger="t",
            actor=actor,
            reason="r",
            **kwargs,
        )

    async def running(self, *tasks: Task) -> None:
        await self.manager.create_workflow("W")
        await self.manager.create_tasks("W", tasks or (task(),))
        await self.workflow(WS.PLANNING, WS.READY, WS.RUNNING)

    async def execute(self, task_id: str = "T1", attempt: str = "A1") -> None:
        await self.move(TS.READY, task_id)
        await self.move(TS.ASSIGNED, task_id, attempt_id=attempt, agent_id="AG-03")
        await self.move(TS.ACCEPTED, task_id)
        await self.move(TS.RUNNING, task_id)

    async def finish(self, task_id: str = "T1", attempt: str = "A1") -> None:
        await self.execute(task_id, attempt)
        await self.move(TS.VALIDATING, task_id)
        await self.move(TS.COMPLETED, task_id)


def run(tmp_path: Path, scenario: Callable[[World], Awaitable[None]]) -> None:
    world = World(tmp_path / "state.db")
    try:
        asyncio.run(scenario(world))  # type: ignore[arg-type]
    finally:
        world.storage.close()


def approval(attempt: str, number: str = "P1", **changes: Any) -> ApprovalRecord:
    data: dict[str, Any] = {
        "request": ApprovalRequest(
            approval_id=number,
            operation="delete",
            target="x",
            description="d",
            requested_by="ORCHESTRATOR",
        ),
        "workflow_id": "W",
        "task_id": "T1",
        "attempt_id": attempt,
        "created_at": NOW,
        "risk_level": RiskLevel.HIGH,
    }
    return ApprovalRecord(**{**data, **changes})


def decision(value: str = "approved", number: str = "P1") -> ApprovalDecision:
    return ApprovalDecision.model_validate(
        {
            "approval_id": number,
            "decision": value,
            "operation": "delete",
            "target": "x",
            "decision_by": "USER-1",
            "decision_timestamp": NOW,
            "expires_at": NOW + timedelta(hours=1),
        }
    )


def test_full_workflow_completes_and_is_audited(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.running()
        await world.finish()
        await world.workflow(WS.FINALIZING, WS.COMPLETED)
        events = await world.storage.audit_events("W")
        assert len(events) == 11 and all(e.accepted for e in events)

    run(tmp_path, scenario)


def test_unlisted_transition_is_rejected_and_audited(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.running()
        with pytest.raises(InvalidTransitionError):
            await world.move(TS.COMPLETED)
        assert (await world.get_task()).status is TS.CREATED
        assert (await world.storage.audit_events("W"))[-1].accepted is False

    run(tmp_path, scenario)


def test_dependencies_block_and_cycles_are_rejected(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.running(task(), task("T2", dependencies=("T1",)))
        with pytest.raises(GuardFailedError, match="not completed"):
            await world.move(TS.READY, "T2")
        with pytest.raises(GuardFailedError, match="cycle"):
            await world.manager.create_tasks(
                "W", (task("A", dependencies=("B",)), task("B", dependencies=("A",)))
            )
        with pytest.raises(GuardFailedError, match="unknown dependency"):
            await world.manager.create_tasks("W", (task("C", dependencies=("nope",)),))
        with pytest.raises(DuplicateRecordError):
            await world.manager.create_tasks("W", (task(),))
        await world.finish()
        await world.move(TS.READY, "T2")

    run(tmp_path, scenario)


def test_retry_limit_new_attempt_and_stale_events(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.running()
        await world.execute()
        await world.move(TS.RETRY_PENDING)
        await world.move(TS.READY)
        with pytest.raises(GuardFailedError, match="already used"):
            await world.move(TS.ASSIGNED, attempt_id="A1", agent_id="AG-03")
        await world.move(TS.ASSIGNED, attempt_id="A2", agent_id="AG-03")
        with pytest.raises(GuardFailedError, match="active attempt"):
            await world.move(TS.ACCEPTED, actor="AG-03", attempt_id="A1")
        await world.move(TS.ACCEPTED, actor="AG-03", attempt_id="A2")
        with pytest.raises(GuardFailedError, match="retry limit"):
            await world.move(TS.RETRY_PENDING)
        assert (await world.get_task()).retry_count == 1

    run(tmp_path, scenario)


def test_approval_before_assignment(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.running()
        await world.move(TS.READY)
        await world.move(TS.WAITING_APPROVAL, attempt_id="A1", approval=approval("A1"))
        with pytest.raises(GuardFailedError, match="pending"):
            await world.move(TS.ASSIGNED, approval_id="P1", agent_id="AG-03")
        await world.manager.record_approval_decision(decision())
        with pytest.raises(GuardFailedError, match="leads to ASSIGNED"):
            await world.move(TS.RUNNING, approval_id="P1")
        moved = await world.move(TS.ASSIGNED, approval_id="P1", agent_id="AG-03")
        assert moved.attempt_id == "A1"

    run(tmp_path, scenario)


def test_expired_approval_is_rejected(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.running()
        await world.execute()
        await world.move(TS.WAITING_APPROVAL, approval=approval("A1"))

        expired = decision().model_copy(update={"expires_at": NOW})
        await world.manager.record_approval_decision(expired)

        with pytest.raises(GuardFailedError, match="expired"):
            await world.move(TS.RUNNING, approval_id="P1")

    run(tmp_path, scenario)


def test_wrong_approval_id_is_rejected(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.running()
        await world.execute()
        await world.move(TS.WAITING_APPROVAL, approval=approval("A1"))
        await world.manager.record_approval_decision(decision())

        with pytest.raises(GuardFailedError, match="not the current one"):
            await world.move(TS.RUNNING, approval_id="P2")

    run(tmp_path, scenario)


def test_approval_for_another_task_is_rejected(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.running()
        await world.move(TS.READY)

        wrong_approval = approval("A1", task_id="T2")

        with pytest.raises(GuardFailedError, match="does not match"):
            await world.move(
                TS.WAITING_APPROVAL,
                attempt_id="A1",
                approval=wrong_approval,
            )

    run(tmp_path, scenario)


def test_an_old_approval_cannot_be_reused(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.running()
        await world.execute()
        await world.move(TS.WAITING_APPROVAL, approval=approval("A1"))
        await world.manager.record_approval_decision(decision())
        await world.move(TS.RUNNING, approval_id="P1")
        later = approval("A1", "P2", created_at=NOW + timedelta(seconds=1))
        with pytest.raises(GuardFailedError, match="required"):
            await world.move(TS.WAITING_APPROVAL)
        await world.move(TS.WAITING_APPROVAL, approval=later)
        with pytest.raises(GuardFailedError, match="pending"):
            await world.move(TS.RUNNING, approval_id="P1")

    run(tmp_path, scenario)


def test_rejected_operation_cannot_be_requested_again(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.running()
        await world.move(TS.READY)
        await world.move(TS.WAITING_APPROVAL, attempt_id="A1", approval=approval("A1"))
        await world.manager.record_approval_decision(decision("rejected"))
        with pytest.raises(GuardFailedError, match="rejected"):
            await world.move(TS.ASSIGNED, approval_id="P1", agent_id="AG-03")
        old = await world.move(TS.CANCELLED)
        await world.manager.replace_task("T1", task("T2"), expected_version=old.version)
        await world.move(TS.READY, "T2")
        again = approval("B1", "P2", task_id="T2")
        with pytest.raises(GuardFailedError, match="already rejected"):
            await world.move(TS.WAITING_APPROVAL, "T2", attempt_id="B1", approval=again)

    run(tmp_path, scenario)


def test_replacement_moves_dependents_and_allows_completion(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.running(task(), task("T2", dependencies=("T1",)))
        await world.move(TS.BLOCKED, "T2")
        old = await world.move(TS.CANCELLED)
        await world.manager.replace_task("T1", task("T3"), expected_version=old.version)
        assert (await world.get_task("T2")).dependencies == ("T3",)
        await world.finish("T3")
        await world.finish("T2", "B1")
        await world.workflow(WS.FINALIZING, WS.COMPLETED)

    run(tmp_path, scenario)


def test_completion_needs_required_tasks(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.running()
        await world.workflow(WS.FINALIZING)
        with pytest.raises(GuardFailedError, match="not completed"):
            await world.workflow(WS.COMPLETED)

    run(tmp_path, scenario)


def test_pause_resume_and_cancel(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.running()
        await world.workflow(WS.PAUSED)
        await world.move(TS.READY)
        with pytest.raises(GuardFailedError, match="not RUNNING"):
            await world.move(TS.ASSIGNED, attempt_id="A1", agent_id="AG-03")
        with pytest.raises(GuardFailedError, match="resumes to RUNNING"):
            await world.workflow(WS.PLANNING)
        await world.workflow(WS.RUNNING, WS.CANCELLED)
        assert (await world.get_task()).status is TS.CANCELLED
        with pytest.raises(InvalidTransitionError):
            await world.workflow(WS.RUNNING)

    run(tmp_path, scenario)


def test_version_conflict_and_two_writers(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.running()
        second = SqliteStorage(world.path)
        other = StateManager(second, max_retries=1)
        try:
            results = await asyncio.gather(
                *(
                    manager.transition_task(
                        "T1", TS.READY, expected_version=1, trigger="t", actor="x", reason="r"
                    )
                    for manager in (world.manager, other)
                ),
                return_exceptions=True,
            )
        finally:
            second.close()
        assert sorted(type(r).__name__ for r in results) == ["ConcurrencyConflictError", "Task"]
        with pytest.raises(ConcurrencyConflictError):
            await world.manager.transition_task(
                "T1", TS.ASSIGNED, expected_version=1, trigger="t", actor="x", reason="r"
            )

    run(tmp_path, scenario)


def cancel_message() -> TaskCancel:
    return TaskCancel.model_validate(
        {
            "schema_version": "0.1",
            "message_id": "M1",
            "correlation_id": None,
            "workflow_id": "W",
            "task_id": "T1",
            "attempt_id": "A1",
            "sender": "ORCHESTRATOR",
            "receiver": "AG-03",
            "message_type": "task_cancel",
            "timestamp": NOW,
            "payload": {"reason": "r", "requested_by": "u", "cancellation_policy": "stop_safely"},
        }
    )


def test_outbox_and_processed_ids_survive_restart(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.running()
        await world.move(TS.READY, outbox=[cancel_message()], processed_message_id="IN-1")
        restarted = SqliteStorage(world.path)
        try:
            async with restarted.transaction() as unit:
                assert await unit.pending_outbox_messages() == (cancel_message(),)
                assert await unit.mark_processed("IN-1") is False
                assert [w.workflow_id for w in await unit.list_unfinished_workflows()] == ["W"]
                await unit.mark_dispatched("M1")
                assert await unit.pending_outbox_messages() == ()
        finally:
            restarted.close()
        repeated = await world.move(TS.CANCELLED, processed_message_id="IN-1")
        assert repeated.status is TS.READY

    run(tmp_path, scenario)


def test_failure_before_commit_leaves_nothing(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.running()
        await world.move(TS.READY, outbox=[cancel_message()])
        with pytest.raises(DuplicateRecordError):
            await world.move(TS.CANCELLED, outbox=[cancel_message()])
        assert (await world.get_task()).status is TS.READY

    run(tmp_path, scenario)


def test_storage_protects_record_integrity(tmp_path: Path) -> None:
    async def scenario(world: World) -> None:
        await world.running()
        await world.move(TS.READY)
        await world.move(TS.WAITING_APPROVAL, attempt_id="A1", approval=approval("A1"))
        with pytest.raises(IntegrityViolationError):
            async with world.storage.transaction() as unit:
                await unit.save_approval(approval("A1", risk_level=RiskLevel.LOW))
        done = await world.move(TS.CANCELLED)
        with pytest.raises(IntegrityViolationError):
            async with world.storage.transaction() as unit:
                await unit.update_task(
                    done.evolve(description="changed", version=done.version + 1),
                    expected_version=done.version,
                )

    run(tmp_path, scenario)
