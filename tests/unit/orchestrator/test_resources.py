"""Resource admission reservation behavior for COMP-002."""

import asyncio

import pytest

from voltex_devora.orchestrator.resources import ResourceLockManager


def test_reservation_is_exclusive_until_released() -> None:
    async def scenario() -> None:
        manager = ResourceLockManager()

        assert await manager.reserve("T1", "attempt-1", ("file:src/main.py",))
        assert not await manager.reserve("T2", "attempt-2", ("file:src/main.py",))
        assert await manager.release("attempt-1")
        assert await manager.reserve("T2", "attempt-2", ("file:src/main.py",))

    asyncio.run(scenario())


def test_promotion_is_idempotent_and_release_is_idempotent() -> None:
    async def scenario() -> None:
        manager = ResourceLockManager()

        assert await manager.reserve(
            "T1", "attempt-1", ("branch:feature", "file:README.md")
        )
        await manager.promote("attempt-1")
        await manager.promote("attempt-1")

        reservations = await manager.snapshot()
        assert len(reservations) == 1
        assert reservations[0].promoted
        assert reservations[0].task_id == "T1"
        assert reservations[0].resources == ("branch:feature", "file:README.md")
        assert await manager.release("attempt-1")
        assert not await manager.release("attempt-1")

    asyncio.run(scenario())


def test_reserving_same_attempt_is_idempotent_but_cannot_change_resources() -> None:
    async def scenario() -> None:
        manager = ResourceLockManager()

        assert await manager.reserve("T1", "attempt-1", ("file:src/main.py",))
        assert await manager.reserve("T1", "attempt-1", ("file:src/main.py",))
        with pytest.raises(ValueError, match="cannot change"):
            await manager.reserve("T1", "attempt-1", ("file:src/other.py",))

    asyncio.run(scenario())


def test_promotion_requires_existing_reservation() -> None:
    async def scenario() -> None:
        manager = ResourceLockManager()

        with pytest.raises(KeyError, match="no reservation"):
            await manager.promote("missing")

    asyncio.run(scenario())


def test_conflicting_multi_resource_reservation_is_atomic() -> None:
    async def scenario() -> None:
        manager = ResourceLockManager()

        assert await manager.reserve("T1", "attempt-1", ("file:shared.py",))
        assert not await manager.reserve(
            "T2", "attempt-2", ("branch:must-not-leak", "file:shared.py")
        )
        assert await manager.reserve("T3", "attempt-3", ("branch:must-not-leak",))

    asyncio.run(scenario())


def test_invalid_reservation_inputs_are_rejected() -> None:
    async def scenario() -> None:
        manager = ResourceLockManager()

        with pytest.raises(ValueError, match="task_id and attempt_id"):
            await manager.reserve("", "attempt-1", ())
        with pytest.raises(ValueError, match="must not be empty"):
            await manager.reserve("T1", "attempt-1", ("",))
        with pytest.raises(ValueError, match="duplicates"):
            await manager.reserve("T1", "attempt-1", ("file:a", "file:a"))

    asyncio.run(scenario())


def test_rebuild_restores_active_attempts_as_promoted_reservations() -> None:
    async def scenario() -> None:
        manager = ResourceLockManager()

        conflicts = await manager.rebuild(
            (
                ("T1", "attempt-1", ("file:a.py",)),
                ("T2", "attempt-2", ("file:b.py",)),
            )
        )

        assert not conflicts
        reservations = await manager.snapshot()
        assert [item.attempt_id for item in reservations] == ["attempt-1", "attempt-2"]
        assert all(item.promoted for item in reservations)

    asyncio.run(scenario())


def test_rebuild_conflict_blocks_admission_until_reconciled() -> None:
    async def scenario() -> None:
        manager = ResourceLockManager()

        conflicts = await manager.rebuild(
            (
                ("T1", "attempt-1", ("file:shared.py",)),
                ("T2", "attempt-2", ("file:shared.py",)),
            )
        )

        assert len(conflicts) == 1
        assert conflicts[0].resource == "file:shared.py"
        assert conflicts[0].owners == (("T1", "attempt-1"), ("T2", "attempt-2"))
        assert not await manager.snapshot()
        assert not await manager.reserve("T3", "attempt-3", ("file:free.py",))
        assert await manager.recovery_conflicts() == conflicts

        assert not await manager.rebuild((("T1", "attempt-1", ("file:shared.py",)),))
        assert await manager.reserve("T3", "attempt-3", ("file:free.py",))

    asyncio.run(scenario())


def test_rebuild_rejects_duplicate_attempt_ids() -> None:
    async def scenario() -> None:
        manager = ResourceLockManager()

        with pytest.raises(ValueError, match="duplicate active attempt"):
            await manager.rebuild(
                (
                    ("T1", "attempt-1", ("file:a.py",)),
                    ("T2", "attempt-1", ("file:b.py",)),
                )
            )

    asyncio.run(scenario())
