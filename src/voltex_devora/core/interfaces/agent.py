"""Agent contracts. Agents implement `AgentHandler`; COMP-006 implements `AgentChannel`."""

from typing import Protocol, runtime_checkable

from voltex_devora.core.models.agent import Agent
from voltex_devora.core.models.message import (
    ApprovalRequestMessage,
    ApprovalResponseMessage,
    TaskAck,
    TaskAssignment,
    TaskCancel,
    TaskError,
    TaskProgress,
    TaskResult,
)


@runtime_checkable
class AgentChannel(Protocol):
    """An agent's only route to the Orchestrator while it works."""

    async def report_progress(self, message: TaskProgress) -> None: ...

    async def request_approval(self, message: ApprovalRequestMessage) -> ApprovalResponseMessage:
        """Wait for a decision. The operation must not run without approval."""
        ...


@runtime_checkable
class AgentHandler(Protocol):
    """Execution failures are returned as `TaskError`, not raised."""

    @property
    def metadata(self) -> Agent: ...

    async def acknowledge(self, assignment: TaskAssignment) -> TaskAck: ...

    async def execute(
        self, assignment: TaskAssignment, channel: AgentChannel
    ) -> TaskResult | TaskError: ...

    async def cancel(self, message: TaskCancel) -> None:
        """Stop safely. Cancelling an unknown or finished attempt does nothing."""
        ...
