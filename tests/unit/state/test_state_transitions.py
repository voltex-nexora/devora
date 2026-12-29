"""The transition tables must match ADR-003 section 8 exactly."""

import re
from pathlib import Path

from voltex_devora.core.models import TaskState, WorkflowState
from voltex_devora.state.transitions import TASK_TRANSITIONS, WORKFLOW_TRANSITIONS

ADR = Path(__file__).parents[3] / "docs/architecture/decisions/ADR-003-workflow-state-lifecycle.md"


def documented(heading: str) -> dict[str, set[str]]:
    section = ADR.read_text(encoding="utf-8").split(heading)[1].split("\n### ")[0].split("\n## ")[0]
    rows: dict[str, set[str]] = {}
    for line in section.splitlines():
        if row := re.match(r"\| ([A-Z_]+) \| (.+) \|$", line):
            targets = row[2]
            rows[row[1]] = set() if targets.startswith("None") else set(targets.split(", "))
    return rows


def test_workflow_transitions_match_adr() -> None:
    assert documented("### 8.1 Workflow") == {
        s.value: {t.value for t in WORKFLOW_TRANSITIONS[s]} for s in WorkflowState
    }


def test_task_transitions_match_adr() -> None:
    assert documented("### 8.2 Task") == {
        s.value: {t.value for t in TASK_TRANSITIONS[s]} for s in TaskState
    }
