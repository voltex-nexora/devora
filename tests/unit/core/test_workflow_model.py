from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest
from pydantic import ValidationError

from voltex_devora.core.models import Workflow, WorkflowState

NOW = datetime(2026, 12, 28, 10, 0, tzinfo=UTC)


def make(**changes: Any) -> Workflow:
    return Workflow(**{"workflow_id": "WF-1", "created_at": NOW, **changes})


def test_defaults() -> None:
    workflow = make()
    assert workflow.status is WorkflowState.CREATED
    assert workflow.resume_state is None
    assert workflow.version == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"workflow_id": ""},
        {"version": 0},
        {"version": "1"},
        {"status": "RUNNING"},
        {"unknown": 1},
        {"created_at": datetime(2026, 12, 28, 10, 0)},
        {"created_at": NOW.astimezone(timezone(timedelta(hours=5, minutes=30)))},
        {"status": WorkflowState.PAUSED},
        {"status": WorkflowState.RUNNING, "resume_state": WorkflowState.READY},
        {"status": WorkflowState.PAUSED, "resume_state": WorkflowState.PAUSED},
        {"status": WorkflowState.PAUSED, "resume_state": WorkflowState.FAILED},
        {"status": WorkflowState.PAUSED, "resume_state": WorkflowState.CREATED},
    ],
)
def test_invalid_data_is_rejected(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        make(**changes)


def test_pause_and_resume_data() -> None:
    paused = make(status=WorkflowState.RUNNING).evolve(
        status=WorkflowState.PAUSED, resume_state=WorkflowState.RUNNING
    )
    assert paused.resume_state is WorkflowState.RUNNING
    with pytest.raises(ValidationError):
        paused.evolve(status=WorkflowState.RUNNING)
    resumed = paused.evolve(status=WorkflowState.RUNNING, resume_state=None)
    assert resumed.resume_state is None


def test_json_round_trip() -> None:
    workflow = make(status=WorkflowState.PAUSED, resume_state=WorkflowState.WAITING)
    assert Workflow.model_validate_json(workflow.model_dump_json()) == workflow
