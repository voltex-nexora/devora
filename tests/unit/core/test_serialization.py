import json
from datetime import UTC, datetime

import pytest

from voltex_devora.core.exceptions import (
    PayloadTooLargeError,
    SerializationError,
    UnsupportedVersionError,
)
from voltex_devora.core.models import ExpectedOutput, Task, Workflow
from voltex_devora.core.serialization import decode_audit_event, decode_message, from_json, to_json

CANCEL = {
    "schema_version": "0.1",
    "message_id": "M",
    "correlation_id": None,
    "workflow_id": "W",
    "task_id": "T",
    "attempt_id": "A",
    "sender": "ORCHESTRATOR",
    "receiver": "AG-03",
    "message_type": "task_cancel",
    "timestamp": "2026-12-28T10:00:00Z",
    "payload": {"reason": "r", "requested_by": "u", "cancellation_policy": "stop_safely"},
}


def task(**context: float) -> Task:
    return Task(
        task_id="T",
        workflow_id="W",
        description="d",
        context=dict(context),
        constraints=(),
        task_type="code",
        expected_output=ExpectedOutput(format="code", acceptance_criteria=()),
    )


def test_enum_datetime_and_null_encoding() -> None:
    workflow = Workflow(workflow_id="W", created_at=datetime(2026, 12, 28, 10, tzinfo=UTC))
    data = json.loads(to_json(workflow))
    assert data["status"] == "CREATED"
    assert data["created_at"] == "2026-12-28T10:00:00Z"
    assert data["resume_state"] is None
    assert from_json(Workflow, to_json(workflow)) == workflow


def test_message_round_trip() -> None:
    message = decode_message(json.dumps(CANCEL))
    assert json.loads(to_json(message)) == CANCEL


def test_unsupported_version_has_its_own_error() -> None:
    with pytest.raises(UnsupportedVersionError):
        decode_message(json.dumps({**CANCEL, "schema_version": "0.2"}))


@pytest.mark.parametrize(
    "data",
    [
        "not json",
        "[]",
        '{"a": 1, "a": 2}',
        '{"a": NaN}',
        '{"a": 1e999}',
        "[" * 100_000,
    ],
)
def test_bad_input_is_rejected(data: str) -> None:
    with pytest.raises(SerializationError):
        decode_message(data)


def test_errors_do_not_contain_input_values() -> None:
    data = json.dumps({**CANCEL, "sender": "sk-do-not-print"})
    with pytest.raises(SerializationError) as caught:
        decode_message(data)
    assert caught.value.details
    assert "do-not-print" not in f"{caught.value} {caught.value.details}"


def test_size_limit() -> None:
    with pytest.raises(PayloadTooLargeError):
        decode_message(json.dumps(CANCEL), max_bytes=10)
    with pytest.raises(PayloadTooLargeError):
        to_json(task(), max_bytes=10)


@pytest.mark.parametrize("number", [float("nan"), float("inf")])
def test_non_finite_numbers_are_not_silently_written(number: float) -> None:
    with pytest.raises(SerializationError):
        to_json(task(value=number))


def test_extremely_large_json_integer_is_reported_as_serialization_error() -> None:
    with pytest.raises(SerializationError, match="invalid JSON"):
        decode_message('{"value": ' + "9" * 5000 + "}")


def test_invalid_unicode_is_rejected_without_a_size_limit() -> None:
    data = '{"value": "' + chr(0xD800) + '"}'
    with pytest.raises(SerializationError, match="UTF-8"):
        decode_message(data)


def test_invalid_unicode_is_rejected_by_generic_decoder() -> None:
    data = (
        '{"workflow_id": "W", "created_at": "2026-12-28T10:00:00Z", "unknown": "'
        + chr(0xD800)
        + '"}'
    )
    with pytest.raises(SerializationError, match="UTF-8"):
        from_json(Workflow, data)


def test_audit_event_decoder_uses_the_public_error_contract() -> None:
    with pytest.raises(SerializationError, match="invalid audit event"):
        decode_audit_event('{"entity": "task"}')
