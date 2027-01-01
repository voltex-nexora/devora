"""In-process exclusive resource reservations for COMP-002 scheduling."""

import asyncio
from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ResourceReservation:
    """One task attempt's resources and durable-assignment promotion state."""

    task_id: str
    attempt_id: str
    resources: tuple[str, ...]
    promoted: bool


@dataclass(frozen=True, slots=True)
class ResourceConflict:
    """A resource claimed by multiple active attempts during recovery."""

    resource: str
    owners: tuple[tuple[str, str], ...]


class ResourceLockManager:
    """Serialize provisional and active resource reservations.

    This is an in-process admission index, not durable authority. Startup must
    rebuild it from persisted active attempts before any dispatch is enabled.
    """

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._reservations: dict[str, ResourceReservation] = {}
        self._resource_owners: dict[str, str] = {}
        self._recovery_conflicts: tuple[ResourceConflict, ...] = ()

    async def reserve(self, task_id: str, attempt_id: str, resources: Iterable[str]) -> bool:
        """Reserve all resources provisionally; return False on contention or recovery block."""
        if not task_id or not attempt_id:
            raise ValueError("task_id and attempt_id must not be empty")
        requested = self._normalize_resources(resources)

        async with self._lock:
            if self._recovery_conflicts:
                return False
            existing = self._reservations.get(attempt_id)
            if existing is not None:
                if existing.task_id != task_id or existing.resources != requested:
                    raise ValueError("an attempt cannot change its task or reserved resources")
                return True
            if any(
                owner != attempt_id
                for resource in requested
                if (owner := self._resource_owners.get(resource)) is not None
            ):
                return False

            self._reservations[attempt_id] = ResourceReservation(
                task_id, attempt_id, requested, promoted=False
            )
            for resource in requested:
                self._resource_owners[resource] = attempt_id
            return True

    async def promote(self, attempt_id: str) -> None:
        """Mark a reservation active after its ASSIGNED transition commits."""
        async with self._lock:
            reservation = self._reservations.get(attempt_id)
            if reservation is None:
                raise KeyError(f"no reservation exists for attempt {attempt_id}")
            self._reservations[attempt_id] = ResourceReservation(
                reservation.task_id,
                attempt_id,
                reservation.resources,
                promoted=True,
            )

    async def release(self, attempt_id: str) -> bool:
        """Release an attempt's resources; repeated releases are harmless."""
        async with self._lock:
            reservation = self._reservations.pop(attempt_id, None)
            if reservation is None:
                return False
            for resource in reservation.resources:
                if self._resource_owners.get(resource) == attempt_id:
                    del self._resource_owners[resource]
            return True

    async def rebuild(
        self, active_attempts: Iterable[tuple[str, str, Iterable[str]]]
    ) -> tuple[ResourceConflict, ...]:
        """Atomically restore active reservations or fail closed on any conflict.

        Each input item is (task_id, attempt_id, resources). A conflicted
        rebuild installs no partial reservations and blocks new admission.
        Rebuild again only after durable state has been reconciled by an operator.
        """
        records: dict[str, ResourceReservation] = {}
        resource_owners: dict[str, list[tuple[str, str]]] = {}
        for task_id, attempt_id, resources in active_attempts:
            if not task_id or not attempt_id:
                raise ValueError("task_id and attempt_id must not be empty")
            if attempt_id in records:
                raise ValueError(f"duplicate active attempt {attempt_id}")
            requested = self._normalize_resources(resources)
            records[attempt_id] = ResourceReservation(
                task_id, attempt_id, requested, promoted=True
            )
            for resource in requested:
                resource_owners.setdefault(resource, []).append((task_id, attempt_id))

        conflicts = tuple(
            ResourceConflict(resource, tuple(sorted(owners)))
            for resource, owners in sorted(resource_owners.items())
            if len(owners) > 1
        )
        async with self._lock:
            self._recovery_conflicts = conflicts
            if conflicts:
                self._reservations.clear()
                self._resource_owners.clear()
                return conflicts
            self._reservations = records
            self._resource_owners = {
                resource: owners[0][1] for resource, owners in resource_owners.items()
            }
            return ()

    async def recovery_conflicts(self) -> tuple[ResourceConflict, ...]:
        """Return safe task/resource diagnostics for a blocked recovery."""
        async with self._lock:
            return self._recovery_conflicts

    async def snapshot(self) -> tuple[ResourceReservation, ...]:
        """Return a deterministic read-only view for diagnostics and tests."""
        async with self._lock:
            return tuple(self._reservations[key] for key in sorted(self._reservations))

    @staticmethod
    def _normalize_resources(resources: Iterable[str]) -> tuple[str, ...]:
        requested = tuple(sorted(resources))
        if any(not resource for resource in requested):
            raise ValueError("resource names must not be empty")
        if len(set(requested)) != len(requested):
            raise ValueError("resources must not contain duplicates")
        return requested
