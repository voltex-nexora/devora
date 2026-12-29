from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from pydantic import ValidationError

from voltex_devora.core.models import ApprovalDecision, ApprovalRecord, ApprovalRequest, RiskLevel

NOW = datetime(2026, 12, 28, 10, 0, tzinfo=UTC)


def request() -> ApprovalRequest:
    return ApprovalRequest(
        approval_id="APR-1",
        operation="delete_files",
        target="core/legacy/",
        description="Remove legacy module",
        requested_by="AG-03",
    )


def decision(**changes: Any) -> ApprovalDecision:
    data: dict[str, Any] = {
        "approval_id": "APR-1",
        "decision": "approved",
        "operation": "delete_files",
        "target": "core/legacy/",
        "decision_by": "USER-1",
        "decision_timestamp": NOW,
        "expires_at": NOW + timedelta(hours=1),
    }
    return ApprovalDecision(**{**data, **changes})


def record(**changes: Any) -> ApprovalRecord:
    data: dict[str, Any] = {
        "request": request(),
        "workflow_id": "WF-1",
        "task_id": "TASK-1",
        "attempt_id": "ATT-1",
        "created_at": NOW,
        "risk_level": RiskLevel.HIGH,
    }
    return ApprovalRecord(**{**data, **changes})


@pytest.mark.parametrize(
    "changes",
    [
        {"decision": "maybe"},
        {"decision_by": ""},
        {"decision_by": "ORCHESTRATOR"},
        {"decision_by": "AG-03"},
        {"decision_by": "SYSTEM"},
        {"decision_by": "bot"},
        {"decision_by": "USER-"},
        {"expires_at": NOW},
        {"expires_at": NOW - timedelta(seconds=1)},
        {"decision_timestamp": datetime(2026, 12, 28, 10, 0)},
        {"reason": None},
    ],
)
def test_invalid_decision_is_rejected(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        decision(**changes)


def test_pending_and_decided_records() -> None:
    pending = record()
    assert pending.decision is None
    assert pending.evolve(decision=decision()).decision is not None


@pytest.mark.parametrize(
    "changes",
    [{"approval_id": "APR-2"}, {"operation": "deploy"}, {"target": "other/"}],
)
def test_decision_must_match_request(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        record(decision=decision(**changes))


@pytest.mark.parametrize(
    "field", ["workflow_id", "task_id", "attempt_id", "created_at", "risk_level"]
)
def test_record_requires_orchestrator_fields(field: str) -> None:
    with pytest.raises(ValidationError):
        record(**{field: ""})


def test_agent_request_cannot_carry_risk_level() -> None:
    with pytest.raises(ValidationError):
        ApprovalRequest.model_validate({**dict(request()), "risk_level": "low"})


def test_json_round_trip() -> None:
    for item in (record(), record(decision=decision())):
        assert ApprovalRecord.model_validate_json(item.model_dump_json()) == item


@pytest.mark.parametrize("requester", ["ORCHESTRATOR", "AG-01", "AG-08"])
def test_agents_and_orchestrator_can_request(requester: str) -> None:
    data = {**dict(request()), "requested_by": requester}
    assert ApprovalRequest.model_validate(data).requested_by == requester


@pytest.mark.parametrize("requester", ["USER-1", "AG-09", "coder"])
def test_other_requesters_are_rejected(requester: str) -> None:
    with pytest.raises(ValidationError):
        ApprovalRequest.model_validate({**dict(request()), "requested_by": requester})


@pytest.mark.parametrize("risk_level", ["low", "urgent", "", "LOW"])
def test_risk_level_must_be_the_enum(risk_level: str) -> None:
    # Strict mode: Python callers pass the enum; only JSON input may use the string.
    with pytest.raises(ValidationError):
        record(risk_level=risk_level)


def test_evolve_preserves_the_original_requester() -> None:
    original = request()
    assert original.evolve(description="updated").requested_by == original.requested_by
    with pytest.raises(ValueError, match="requested_by cannot be changed"):
        original.evolve(requested_by="AG-05")
    with pytest.raises(ValueError, match="requested_by cannot be changed"):
        record().evolve(request=ApprovalRequest(**{**dict(original), "requested_by": "AG-05"}))


def test_decision_cannot_predate_the_request() -> None:
    assert record(decision=decision(decision_timestamp=NOW)).decision is not None
    with pytest.raises(ValidationError, match="before the request was created"):
        record(created_at=NOW + timedelta(seconds=1), decision=decision())
