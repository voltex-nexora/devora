"""Allowed state transitions, exactly as listed in ADR-003 section 8."""

from voltex_devora.core.models import TaskState as T
from voltex_devora.core.models import WorkflowState as W

WORKFLOW_TRANSITIONS: dict[W, frozenset[W]] = {
    W.CREATED: frozenset({W.PLANNING, W.CANCELLED}),
    W.PLANNING: frozenset({W.READY, W.WAITING, W.PAUSED, W.FAILED, W.CANCELLED}),
    W.READY: frozenset({W.RUNNING, W.PAUSED, W.CANCELLED}),
    W.RUNNING: frozenset({W.PLANNING, W.WAITING, W.PAUSED, W.FINALIZING, W.FAILED, W.CANCELLED}),
    W.PAUSED: frozenset({W.PLANNING, W.READY, W.RUNNING, W.WAITING, W.FINALIZING, W.CANCELLED}),
    W.WAITING: frozenset({W.PLANNING, W.RUNNING, W.PAUSED, W.FINALIZING, W.FAILED, W.CANCELLED}),
    W.FINALIZING: frozenset({W.RUNNING, W.WAITING, W.PAUSED, W.COMPLETED, W.FAILED, W.CANCELLED}),
    W.COMPLETED: frozenset(),
    W.FAILED: frozenset(),
    W.CANCELLED: frozenset(),
}

TASK_TRANSITIONS: dict[T, frozenset[T]] = {
    T.CREATED: frozenset({T.BLOCKED, T.READY, T.CANCELLED}),
    T.BLOCKED: frozenset({T.READY, T.FAILED, T.CANCELLED}),
    T.READY: frozenset({T.WAITING_APPROVAL, T.ASSIGNED, T.CANCELLED}),
    T.WAITING_APPROVAL: frozenset({T.ASSIGNED, T.RUNNING, T.CANCELLED}),
    T.ASSIGNED: frozenset({T.ACCEPTED, T.RETRY_PENDING, T.FAILED, T.CANCELLED}),
    T.ACCEPTED: frozenset({T.RUNNING, T.RETRY_PENDING, T.FAILED, T.CANCELLED}),
    T.RUNNING: frozenset(
        {T.WAITING_APPROVAL, T.VALIDATING, T.RETRY_PENDING, T.FAILED, T.CANCELLED}
    ),
    T.VALIDATING: frozenset({T.COMPLETED, T.RETRY_PENDING, T.FAILED, T.CANCELLED}),
    T.RETRY_PENDING: frozenset({T.READY, T.FAILED, T.CANCELLED}),
    T.COMPLETED: frozenset(),
    T.FAILED: frozenset(),
    T.CANCELLED: frozenset(),
}

TERMINAL_WORKFLOW_STATES = frozenset(s for s, n in WORKFLOW_TRANSITIONS.items() if not n)
TERMINAL_TASK_STATES = frozenset(s for s, n in TASK_TRANSITIONS.items() if not n)
