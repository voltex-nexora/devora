"""The model documents must list the same fields as the code."""

import re
from enum import Enum
from pathlib import Path
from types import ModuleType, UnionType
from typing import Annotated, Literal, Union, get_args, get_origin

import pytest
from pydantic import AwareDatetime, BaseModel, JsonValue

from voltex_devora.core.models import agent, approval, events, message, task, workflow

DOCS = Path(__file__).parents[3] / "docs/technical-design/models"
MODULES = [agent, approval, events, message, task, workflow]


def documented_type(annotation: object) -> str:
    """Render supported Pydantic annotations in the model-document table vocabulary."""
    origin = get_origin(annotation)
    args = get_args(annotation)

    if origin is Annotated:
        return documented_type(args[0])
    if annotation is JsonValue:
        return "JsonValue"
    if annotation is AwareDatetime:
        return "UTC datetime"
    if origin is Literal:
        return f"one of: {', '.join(str(value) for value in args)}"
    if origin in (Union, UnionType):
        non_none = [item for item in args if item is not type(None)]
        if len(non_none) == 1 and len(non_none) != len(args):
            return f"{documented_type(non_none[0])} or None"
        return " or ".join(documented_type(item) for item in non_none)
    if origin is tuple:
        return f"tuple of {documented_type(args[0])}"
    if origin is dict:
        return f"dict of {documented_type(args[0])} to {documented_type(args[1])}"
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return annotation.__name__
    if isinstance(annotation, type) and issubclass(annotation, Enum):
        return annotation.__name__
    if annotation in (str, int, float, bool):
        return annotation.__name__
    raise AssertionError(f"unsupported documented model annotation: {annotation!r}")


def documented(text: str) -> dict[str, dict[str, tuple[str, str, str]]]:
    models: dict[str, dict[str, tuple[str, str, str]]] = {}
    name = ""
    for line in text.splitlines():
        if line.startswith("### "):
            name = line[4:]
            models[name] = {}
        elif row := re.match(r"\| (\w+) \| ([^|]+) \| (Yes|No) \| ([^|]+) \|", line):
            models[name][row[1]] = (row[2].strip(), row[3], row[4].strip())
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
    documented_requiredness = {
        model: {field: item[1] for field, item in fields.items()}
        for model, fields in actual.items()
    }
    assert documented_requiredness == expected

    # Every field must document a type and whether it has a default.
    for model_name, fields in actual.items():
        model = next(
            cls
            for cls in vars(module).values()
            if isinstance(cls, type) and issubclass(cls, BaseModel) and cls.__name__ == model_name
        )
        for field_name, (type_name, required, default) in fields.items():
            assert type_name, f"{model_name}.{field_name} is missing its type"
            assert type_name == documented_type(info.annotation), (
                f"{model_name}.{field_name}: documented type {type_name!r} "
                f"does not match code type {documented_type(info.annotation)!r}"
            )
            assert default, f"{model_name}.{field_name} is missing its default"
            info = model.model_fields[field_name]
            if info.is_required():
                assert required == "Yes"
                assert default.lower() in {"none", "-"}
                continue

            assert required == "No"
            assert default.lower() != "-"
            expected_default = info.default
            if isinstance(expected_default, Enum):
                expected_default = expected_default.value
            elif isinstance(expected_default, tuple):
                expected_default = repr(expected_default)
            elif isinstance(expected_default, bool):
                expected_default = str(expected_default)
            elif expected_default is None:
                expected_default = "None"
            else:
                expected_default = str(expected_default)
            assert default.casefold() == expected_default.casefold(), (
                f"{model_name}.{field_name}: documented default {default!r} "
                f"does not match code default {expected_default!r}"
            )
