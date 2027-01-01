"""In-process exclusive resource reservations for COMP-002 scheduling."""

import asyncio
from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ResourceReservation:
    """One attempt's resources and whether its durable assignment has committed."""

    attempt_id: str
    resources: tuple[str, ...]
    promoted: bool


class ResourceLockManager:
    """Serialize provisional and active resource reservations.

    The manager is an in-process admission index, not durable authority. Callers
    must reconstruct reservations from persisted active attempts before dispatch.
    """

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._reservations: dict[str, ResourceReservation] = {}
        self._resource_owners: dict[str, str] = {}

    async def reserve(self, attempt_id: str, resources: Iterable[str]) -> bool:
        """Reserve all resources provisionally; return False on another owner."""
        if not attempt_id:
            raise ValueError("attempt_id must not be empty")
        requested = tuple(sorted(resources))
        if any(not resource for resource in requested):
            raise ValueError("resource names must not be empty")
        if len(set(requested)) != len(requested):
            raise ValueError("resources must not contain duplicates")

        async with self._lock:
            existing = self._reservations.get(attempt_id)
            if existing is not None:
                if existing.resources != requested:
                    raise ValueError("an attempt cannot change its reserved resources")
                return True
            if any(
                owner != attempt_id
                for resource in requested
                if (owner := self._resource_owners.get(resource)) is not None
            ):
                return False

            reservation = ResourceReservation(attempt_id, requested, promoted=False)
            self._reservations[attempt_id] = reservation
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
                attempt_id, reservation.resources, promoted=True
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

    async def snapshot(self) -> tuple[ResourceReservation, ...]:
        """Return a deterministic read-only view for diagnostics and tests."""
        async with self._lock:
            return tuple(self._reservations[key] for key in sorted(self._reservations))
