"""Agent metadata contract (ADR-001 section 6.2, ADR-002 section 8.1)."""

from typing import Annotated, Self

from pydantic import Field, model_validator

from voltex_devora.core.models.base import AgentId, DevoraModel, NonEmptyStr, TaskType

ProtocolVersion = Annotated[str, Field(pattern=r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")]

# AG-DEC-005: MAJOR.MINOR.PATCH, without pre-release or build suffixes.
AgentVersion = Annotated[str, Field(pattern=r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")]


class Agent(DevoraModel):
    """An immutable agent registry record. New agents are neither enabled nor available."""

    agent_id: AgentId
    name: NonEmptyStr
    version: AgentVersion
    capabilities: Annotated[tuple[NonEmptyStr, ...], Field(min_length=1)]
    supported_task_types: Annotated[tuple[TaskType, ...], Field(min_length=1)]
    protocol_versions: Annotated[tuple[ProtocolVersion, ...], Field(min_length=1)]
    enabled: bool = False
    available: bool = False

    @model_validator(mode="after")
    def _check_duplicates(self) -> Self:
        for field in ("capabilities", "supported_task_types", "protocol_versions"):
            values: tuple[str, ...] = getattr(self, field)
            if len(set(values)) != len(values):
                raise ValueError(f"{field} must not contain duplicates")
        return self
