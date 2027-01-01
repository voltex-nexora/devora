"""Resource admission reservation behavior for COMP-002."""

import asyncio

import pytest

from voltex_devora.orchestrator.resources import ResourceLockManager


def test_reservation_is_exclusive_until_released() -> None:
    async def scenario() -> None:
        manager = ResourceLockManager()

        assert await manager.reserve("attempt-1", ("file:src/main.py",))
        assert not await manager.reserve("attempt-2", ("file:src/main.py",))
        assert await manager.release("attempt-1")
        assert await manager.reserve("attempt-2", ("file:src/main.py",))

    asyncio.run(scenario())


def test_promotion_is_idempotent_and_release_is_idempotent() -> None:
    async def scenario() -> None:
        manager = ResourceLockManager()

        assert await manager.reserve("attempt-1", ("branch:feature", "file:README.md"))
        await manager.promote("attempt-1")
        await manager.promote("attempt-1")

        reservations = await manager.snapshot()
        assert len(reservations) == 1
        assert reservations[0].promoted
        assert reservations[0].resources == ("branch:feature", "file:README.md")
        assert await manager.release("attempt-1")
        assert not await manager.release("attempt-1")

    asyncio.run(scenario())


def test_reserving_same_attempt_is_idempotent_but_cannot_change_resources() -> None:
    async def scenario() -> None:
        manager = ResourceLockManager()

        assert await manager.reserve("attempt-1", ("file:src/main.py",))
        assert await manager.reserve("attempt-1", ("file:src/main.py",))
        with pytest.raises(ValueError, match="cannot change"):
            await manager.reserve("attempt-1", ("file:src/other.py",))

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

        assert await manager.reserve("attempt-1", ("file:shared.py",))
        assert not await manager.reserve(
            "attempt-2", ("branch:must-not-leak", "file:shared.py")
        )
        assert await manager.reserve("attempt-3", ("branch:must-not-leak",))

    asyncio.run(scenario())


def test_invalid_reservation_inputs_are_rejected() -> None:
    async def scenario() -> None:
        manager = ResourceLockManager()

        with pytest.raises(ValueError, match="attempt_id"):
            await manager.reserve("", ())
        with pytest.raises(ValueError, match="must not be empty"):
            await manager.reserve("attempt-1", ("",))
        with pytest.raises(ValueError, match="duplicates"):
            await manager.reserve("attempt-1", ("file:a", "file:a"))

    asyncio.run(scenario())
