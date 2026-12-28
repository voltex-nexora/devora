"""The model documents must list the same fields as the code."""

import re
from pathlib import Path
from types import ModuleType

import pytest
from pydantic import BaseModel

from voltex_devora.core.models import agent, approval, events, message, task, workflow

DOCS = Path(__file__).parents[3] / "docs/technical-design/models"
MODULES = [agent, approval, events, message, task, workflow]


def documented(text: str) -> dict[str, dict[str, str]]:
    models: dict[str, dict[str, str]] = {}
    name = ""
    for line in text.splitlines():
        if line.startswith("### "):
            name = line[4:]
            models[name] = {}
        elif row := re.match(r"\| (\w+) \| [^|]+ \| (Yes|No) \|", line):
            models[name][row[1]] = row[2]
    return models


@pytest.mark.parametrize("module", MODULES, ids=lambda module: module.__name__.split(".")[-1])
def test_documented_fields_match_code(module: ModuleType) -> None:
    name = module.__name__
    expected = {
        cls.__name__: {
            field: "Yes" if info.is_required() else "No" for field, info in cls.model_fields.items()
        }
        for cls in vars(module).values()
        if isinstance(cls, type)
        and issubclass(cls, BaseModel)
        and cls.__module__ == name
        and not cls.__name__.startswith("_")
        and cls.__name__ != "WireModel"
    }
    text = (DOCS / f"{name.split('.')[-1]}.md").read_text(encoding="utf-8")
    actual = documented(text)
    assert {model: {field: item[1] for field, item in fields.items()} for model, fields in actual.items()} == expected

    # Every documented field must state its type and a default disposition.
    for fields in actual.values():
        for type_name, required, default in fields.values():
            assert type_name
            assert default
            if required == "Yes":
                assert default.lower() in {"none", "-"}
            else:
                assert default.lower() not in {"none", "-"}
