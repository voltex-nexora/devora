"""What the Communication Layer needs from its neighbours."""

from typing import Literal, Protocol

from voltex_devora.core.models.agent import Agent
from voltex_devora.core.models.message import Message, TaskAssignment


class AgentDirectory(Protocol):
    """Implemented by COMP-003. `get` raises `NotFoundError` for an unknown agent."""

    async def get(self, agent_id: str) -> Agent: ...


class OrchestratorInbox(Protocol):
    """Implemented by COMP-002.

    A message counts as processed only if `receive` returns. For a state-changing
    message, pass its `message_id` to the State Manager in the same transaction.
    """

    async def receive(self, message: Message) -> None: ...

    async def on_timeout(
        self, assignment: TaskAssignment, kind: Literal["acknowledgement", "execution"]
    ) -> None: ...

    async def on_agent_failure(self, assignment: TaskAssignment) -> None:
        """The handler raised instead of returning a `TaskError`."""
        ...

    async def on_sequence_gap(
        self, workflow_id: str, task_id: str, attempt_id: str, missing: int
    ) -> None: ...
