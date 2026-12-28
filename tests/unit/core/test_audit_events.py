import json
from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import ValidationError

from voltex_devora.core.models import (
    TaskAuditEvent,
    TaskState,
    WorkflowAuditEvent,
    WorkflowState,
    parse_audit_event,
)

COMMON: dict[str, Any] = {
    "workflow_id": "WF-1",
    "trigger": "task_result",
    "actor": "ORCHESTRATOR",
    "timestamp": datetime(2026, 12, 28, 10, 0, tzinfo=UTC),
    "reason": "result received",
    "accepted": True,
}


def task_event(**changes: Any) -> TaskAuditEvent:
    data = {
        **COMMON,
        "entity": "task",
        "task_id": "TASK-1",
        "previous_state": TaskState.RUNNING,
        "requested_state": TaskState.VALIDATING,
    }
    return TaskAuditEvent(**{**data, **changes})


def workflow_event(**changes: Any) -> WorkflowAuditEvent:
    data = {
        **COMMON,
        "entity": "workflow",
        "previous_state": WorkflowState.READY,
        "requested_state": WorkflowState.RUNNING,
    }
    return WorkflowAuditEvent(**{**data, **changes})


def test_round_trip_keeps_the_right_state_type() -> None:
    for event in (task_event(attempt_id="ATT-1"), workflow_event()):
        parsed = parse_audit_event(event.model_dump_json())
        assert parsed == event
        assert type(parsed.previous_state) is type(event.previous_state)


def test_rejected_transition_can_be_recorded() -> None:
    event = task_event(
        previous_state=TaskState.COMPLETED,
        requested_state=TaskState.RUNNING,
        accepted=False,
    )
    assert not event.accepted


@pytest.mark.parametrize(
    "changes",
    [
        {"task_id": ""},
        {"attempt_id": ""},
        {"reason": ""},
        {"actor": ""},
        {"accepted": "yes"},
        {"previous_state": WorkflowState.PLANNING},
        {"timestamp": datetime(2026, 12, 28, 10, 0)},
        {"unknown": 1},
    ],
)
def test_invalid_task_event_is_rejected(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        task_event(**changes)


def test_workflow_event_has_no_task_fields() -> None:
    with pytest.raises(ValidationError):
        workflow_event(task_id="TASK-1")


def test_task_only_state_is_rejected_for_workflow_json() -> None:
    data = json.loads(workflow_event().model_dump_json())
    data["requested_state"] = "ASSIGNED"
    with pytest.raises(ValidationError):
        parse_audit_event(json.dumps(data))
