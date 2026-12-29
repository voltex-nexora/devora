"""Errors owned by the State Manager (COMP-005)."""

from voltex_devora.core.exceptions import DevoraError


class InvalidTransitionError(DevoraError):
    """The transition is not listed in ADR-003 section 8."""

    code = "INVALID_TRANSITION"


class GuardFailedError(DevoraError):
    """A condition for the change is not met."""

    code = "GUARD_FAILED"


class IntegrityViolationError(DevoraError):
    """The change would alter something that must never change."""

    code = "INTEGRITY_VIOLATION"
