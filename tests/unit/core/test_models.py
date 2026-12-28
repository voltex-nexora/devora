import json
from pathlib import Path
from typing import Any

import jsonschema
import pytest
from pydantic import ValidationError

from voltex_devora.core.models import (
    ExpectedOutput,
    FailurePolicy,
    Priority,
    Task,
    TaskState,
)

SCHEMA = Path(__file__).parents[3] / "docs/specifications/agent-message.schema.json"


def make(**changes: Any) -> Task:
    data: dict[str, Any] = {
        "task_id": "TASK-1",
        "workflow_id": "WF-1",
        "description": "Implement validation",
        "context": {"area": "core"},
        "constraints": ("Follow ADRs",),
        "task_type": "code",
        "expected_output": ExpectedOutput(format="code", acceptance_criteria=("Tests pass",)),
    }
    return Task(**{**data, **changes})


def test_defaults() -> None:
    task = make()
    assert task.status is TaskState.CREATED
    assert task.priority is Priority.NORMAL
    assert task.failure_policy is FailurePolicy.FAIL_WORKFLOW
    assert (task.retry_count, task.version, task.optional) == (0, 1, False)


@pytest.mark.parametrize(
    "changes",
    [
        {"task_id": ""},
        {"description": ""},
        {"constraints": ("",)},
        {"retry_count": -1},
        {"retry_count": "1"},
        {"version": 0},
        {"priority": "high"},
        {"status": "READY"},
        {"assigned_agent": "AG-09"},
        {"assigned_agent": "ORCHESTRATOR"},
        {"unknown": 1},
        {"dependencies": ("A", "A")},
        {"dependencies": ("TASK-1",)},
        {"failure_policy": FailurePolicy.CONTINUE},
        {"status": TaskState.ASSIGNED},
        {"status": TaskState.RUNNING, "assigned_agent": "AG-03"},
        {"status": TaskState.ACCEPTED, "attempt_id": "ATT-1"},
        {"replaced_by": "TASK-2"},
        {"status": TaskState.FAILED, "replaced_by": "TASK-1"},
    ],
)
def test_invalid_data_is_rejected(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        make(**changes)


@pytest.mark.parametrize(
    "changes",
    [
        {"optional": True, "failure_policy": FailurePolicy.CONTINUE},
        {"status": TaskState.ASSIGNED, "assigned_agent": "AG-08", "attempt_id": "ATT-1"},
        {"status": TaskState.CANCELLED, "replaced_by": "TASK-2"},
        {"context": {}, "constraints": (), "dependencies": ("TASK-0",)},
    ],
)
def test_valid_combinations(changes: dict[str, Any]) -> None:
    make(**changes)


@pytest.mark.parametrize(
    "field", ["task_id", "workflow_id", "description", "context", "constraints", "expected_output"]
)
def test_required_fields(field: str) -> None:
    data = dict(make())
    del data[field]
    with pytest.raises(ValidationError):
        Task.model_validate(data)


def test_record_is_frozen_and_evolve_revalidates() -> None:
    task = make()
    with pytest.raises(ValidationError):
        task.retry_count = 1  # type: ignore[misc]
    assert task.evolve(status=TaskState.READY).status is TaskState.READY
    assert task.status is TaskState.CREATED
    with pytest.raises(ValidationError):
        task.evolve(status=TaskState.RUNNING)


def test_json_round_trip() -> None:
    task = make(dependencies=("TASK-0",), resources=("file:src/a.py",))
    assert Task.model_validate_json(task.model_dump_json()) == task


def test_task_can_build_a_schema_valid_assignment() -> None:
    task = make()
    payload = task.model_dump(
        mode="json",
        include={"description", "context", "constraints", "expected_output", "priority"},
    )
    message = {
        "schema_version": "0.1",
        "message_id": "MSG-1",
        "correlation_id": None,
        "workflow_id": task.workflow_id,
        "task_id": task.task_id,
        "attempt_id": "ATT-1",
        "sender": "ORCHESTRATOR",
        "receiver": "AG-03",
        "message_type": "task_assignment",
        "timestamp": "2026-12-28T10:00:00Z",
        "payload": payload,
    }
    jsonschema.validate(message, json.loads(SCHEMA.read_text(encoding="utf-8")))


@pytest.mark.parametrize(
    "resource",
    ["file:src/a.py", "file:docs/my notes.md", "branch:feature/x", "env:staging", "config:db"],
)
def test_resource_formats_accepted(resource: str) -> None:
    assert make(resources=(resource,)).resources == (resource,)


@pytest.mark.parametrize(
    "resources",
    [
        ("src/a.py",),
        ("disk:a",),
        ("file:",),
        ("env: staging",),
        ("file:/etc/passwd",),
        ("file:./a.py",),
        ("file:src/../a.py",),
        ("file:src//a.py",),
        ("file:src/",),
        ("file:src\\a.py",),
        ("config:a\nb",),
        ("env:staging", "env:staging"),
    ],
)
def test_resource_formats_rejected(resources: tuple[str, ...]) -> None:
    with pytest.raises(ValidationError):
        make(resources=resources)


@pytest.mark.parametrize("task_type", ["Code", "code review", "code-review", "1code", "a" * 65])
def test_task_type_format_rejected(task_type: str) -> None:
    with pytest.raises(ValidationError):
        make(task_type=task_type)


@pytest.mark.parametrize("status", ["ASSIGNED", "ACCEPTED", "RUNNING", "VALIDATING", "COMPLETED"])
@pytest.mark.parametrize("missing", ["assigned_agent", "attempt_id"])
def test_active_and_completed_states_need_assignment(status: str, missing: str) -> None:
    fields: dict[str, Any] = {"assigned_agent": "AG-03", "attempt_id": "ATT-1"}
    assert make(status=TaskState(status), **fields).status == status
    del fields[missing]
    with pytest.raises(ValidationError):
        make(status=TaskState(status), **fields)
