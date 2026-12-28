import re
from enum import StrEnum
from pathlib import Path

import pytest

from voltex_devora.core.models import TaskState, WorkflowState

ADR = Path(__file__).parents[3] / "docs/architecture/decisions/ADR-003-workflow-state-lifecycle.md"


@pytest.mark.parametrize(
    ("heading", "enum"),
    [("## 5. Workflow States", WorkflowState), ("## 6. Task States", TaskState)],
)
def test_states_match_adr_003(heading: str, enum: type[StrEnum]) -> None:
    text = ADR.read_text(encoding="utf-8")
    line = text.split(heading, 1)[1].strip().splitlines()[0]
    assert [state.value for state in enum] == re.findall(r"`([A-Z_]+)`", line)
