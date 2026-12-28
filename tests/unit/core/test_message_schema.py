"""The Pydantic message models must never be looser than the JSON Schema."""

import copy
import json
from pathlib import Path
from typing import Any

import jsonschema
import pytest
from pydantic import ValidationError

from voltex_devora.core.models import parse_message

SCHEMA = json.loads(
    (Path(__file__).parents[3] / "docs/specifications/agent-message.schema.json").read_text(
        encoding="utf-8"
    )
)
VALIDATOR = jsonschema.Draft202012Validator(SCHEMA)

PAYLOADS: dict[str, dict[str, Any]] = {
    "task_assignment": {
        "description": "d",
        "context": {"k": "v"},
        "constraints": ["c"],
        "expected_output": {"format": "code", "acceptance_criteria": ["a"]},
        "priority": "normal",
    },
    "task_ack": {"accepted": True, "reason": None, "agent_status": "available"},
    "task_progress": {
        "progress_status": "blocked",
        "progress_summary": "s",
        "completed_steps": ["a"],
        "remaining_steps": ["b"],
    },
    "task_result": {
        "status": "partial",
        "summary": "s",
        "artifacts": [{"artifact_id": "A", "artifact_type": "file", "reference": "r"}],
        "validation_info": {"ok": True},
    },
    "task_error": {
        "category": "timeout",
        "error_code": "E",
        "details": "d",
        "recoverable": True,
        "recommended_action": "retry",
    },
    "task_cancel": {"reason": "r", "requested_by": "u", "cancellation_policy": "stop_safely"},
    "approval_request": {
        "approval_id": "P",
        "operation": "o",
        "target": "t",
        "description": "d",
        "requested_by": "AG-03",
    },
    "approval_response": {
        "approval_id": "P",
        "decision": "approved",
        "operation": "o",
        "target": "t",
        "decision_by": "USER-1",
        "decision_timestamp": "2026-12-28T10:00:00Z",
        "expires_at": "2026-12-28T11:00:00Z",
        "reason": "ok",
    },
    "protocol_error": {
        "error_code": "SEQUENCE_GAP",
        "details": "d",
        "rejected_message_id": None,
        "supported_versions": ["0.1"],
    },
}


FROM_AGENT = {"task_ack", "task_progress", "task_result", "task_error", "approval_request"}


def sample(message_type: str) -> dict[str, Any]:
    sender, receiver = "ORCHESTRATOR", "AG-03"
    if message_type in FROM_AGENT:
        sender, receiver = receiver, sender
    return {
        "schema_version": "0.1",
        "message_id": "M",
        "correlation_id": None,
        "workflow_id": "W",
        "task_id": "T",
        "attempt_id": "A",
        "sender": sender,
        "receiver": receiver,
        "message_type": message_type,
        "timestamp": "2026-12-28T10:00:00Z",
        "sequence_number": 1,
        "payload": copy.deepcopy(PAYLOADS[message_type]),
    }


def accepted(message: dict[str, Any]) -> bool:
    try:
        parse_message(json.dumps(message))
    except ValidationError:
        return False
    return True


def mutations(message: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    cases = []
    for scope in ("envelope", "payload"):
        source = message if scope == "envelope" else message["payload"]
        for key in [*source, "unknown"]:
            for label in ("drop", "null", "empty", "number", "text"):
                changed = copy.deepcopy(message)
                target = changed if scope == "envelope" else changed["payload"]
                if label == "drop":
                    target.pop(key, None)
                else:
                    target[key] = {"null": None, "empty": "", "number": 0, "text": "x"}[label]
                cases.append((f"{scope}.{key}.{label}", changed))
    return cases


# Cases where the models are deliberately stricter than the schema.
def is_known_stricter(case: str) -> bool:
    field, label = case.rsplit(".", 1)
    name = field.split(".")[-1]
    if name in {"timestamp", "decision_timestamp", "expires_at"}:
        return label in {"empty", "text"}  # schema does not enforce date-time
    if name == "decision_by":
        return label == "text"  # only human approver IDs are allowed
    if field == "payload.requested_by":
        return label == "text"  # approval requests name an agent or the Orchestrator
    return name == "accepted" and label == "drop"


@pytest.mark.parametrize("message_type", list(PAYLOADS))
def test_valid_message_passes_both_and_round_trips(message_type: str) -> None:
    message = sample(message_type)
    VALIDATOR.validate(message)
    parsed = parse_message(json.dumps(message))
    dumped = json.loads(parsed.model_dump_json())
    VALIDATOR.validate(dumped)
    assert dumped == message


@pytest.mark.parametrize("message_type", list(PAYLOADS))
def test_models_match_schema_under_mutation(message_type: str) -> None:
    looser, stricter = [], []
    for case, message in mutations(sample(message_type)):
        schema_ok, model_ok = VALIDATOR.is_valid(message), accepted(message)
        if model_ok and not schema_ok:
            looser.append(case)
        if schema_ok and not model_ok and not is_known_stricter(case):
            stricter.append(case)
    assert (looser, stricter) == ([], [])


@pytest.mark.parametrize("stamp", ["abc", "2026-12-28T10:00:00", "2026-12-28T10:00:00+05:30"])
def test_timestamp_must_be_utc(stamp: str) -> None:
    assert not accepted({**sample("task_cancel"), "timestamp": stamp})


def test_rejected_assignment_needs_reason() -> None:
    message = sample("task_ack")
    message["payload"] = {"accepted": False, "reason": None}
    assert not accepted(message)
    message["payload"]["reason"] = "busy"
    assert accepted(message)


def test_optional_fields_are_omitted_not_null() -> None:
    message = sample("task_cancel")
    del message["sequence_number"]
    dumped = json.loads(parse_message(json.dumps(message)).model_dump_json())
    assert "sequence_number" not in dumped


def test_only_protocol_error_allows_null_ids() -> None:
    nulls = {"workflow_id": None, "task_id": None, "attempt_id": None}
    assert accepted({**sample("protocol_error"), **nulls})
    assert not accepted({**sample("task_cancel"), **nulls})


@pytest.mark.parametrize("message_type", list(PAYLOADS))
def test_wrong_direction_is_rejected(message_type: str) -> None:
    message = sample(message_type)
    sender, receiver = message["sender"], message["receiver"]
    for pair in ((receiver, sender), ("AG-01", "AG-03"), ("ORCHESTRATOR", "ORCHESTRATOR")):
        assert not accepted({**message, "sender": pair[0], "receiver": pair[1]})


def test_requester_may_differ_from_sender() -> None:
    message = sample("approval_request")
    message["payload"]["requested_by"] = "ORCHESTRATOR"
    assert accepted(message)
