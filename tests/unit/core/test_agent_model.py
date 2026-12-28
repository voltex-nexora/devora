from typing import Any

import pytest
from pydantic import ValidationError

from voltex_devora.core.models import Agent


def make(**changes: Any) -> Agent:
    data: dict[str, Any] = {
        "agent_id": "AG-03",
        "name": "Coder Agent",
        "version": "0.1.0",
        "capabilities": ("python",),
        "supported_task_types": ("code",),
        "protocol_versions": ("0.1",),
    }
    return Agent(**{**data, **changes})


def test_new_agent_is_not_usable_by_default() -> None:
    agent = make()
    assert not agent.enabled
    assert not agent.available


@pytest.mark.parametrize(
    "changes",
    [
        {"agent_id": "AG-00"},
        {"agent_id": "AG-09"},
        {"agent_id": "ORCHESTRATOR"},
        {"name": ""},
        {"version": ""},
        {"version": "v1"},
        {"version": "version1"},
        {"version": "1.0"},
        {"version": "01.0.0"},
        {"version": "1.0.0-beta"},
        {"capabilities": ()},
        {"capabilities": ("a", "a")},
        {"supported_task_types": ()},
        {"supported_task_types": ("",)},
        {"supported_task_types": ("Code Review",)},
        {"protocol_versions": ()},
        {"protocol_versions": ("v1",)},
        {"protocol_versions": ("0.1", "0.1")},
        {"enabled": 1},
        {"unknown": True},
    ],
)
def test_invalid_data_is_rejected(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        make(**changes)


def test_all_eight_agent_ids_are_accepted() -> None:
    for number in range(1, 9):
        make(agent_id=f"AG-0{number}")


def test_json_round_trip() -> None:
    agent = make(enabled=True, available=True)
    assert Agent.model_validate_json(agent.model_dump_json()) == agent
