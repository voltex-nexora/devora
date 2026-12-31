"""The `AgentChannel` bound to one registered agent."""

from typing import TYPE_CHECKING

from voltex_devora.core.exceptions import DevoraError
from voltex_devora.core.models.message import (
    ApprovalRequestMessage,
    ApprovalResponseMessage,
    Message,
    ProtocolError,
    TaskProgress,
)

if TYPE_CHECKING:
    from voltex_devora.communication.layer import CommunicationLayer


class MessageRejectedError(DevoraError):
    code = "MESSAGE_REJECTED"

    def __init__(self, reply: ProtocolError) -> None:
        super().__init__(reply.payload.details, details={"code": reply.payload.error_code})
        self.reply = reply


class BoundChannel:
    def __init__(self, layer: "CommunicationLayer", agent_id: str) -> None:
        self._layer = layer
        self._agent_id = agent_id

    async def send(self, message: Message) -> None:
        """Send to the Orchestrator. Raises `MessageRejectedError` if refused."""
        try:
            data = message.model_dump_json()
        except (TypeError, ValueError):
            data = ""  # rejected below as an invalid message
        reply = await self._layer.receive(self._agent_id, data)
        if reply is not None:
            raise MessageRejectedError(reply)

    async def report_progress(self, message: TaskProgress) -> None:
        await self.send(message)

    async def request_approval(self, message: ApprovalRequestMessage) -> ApprovalResponseMessage:
        waiting = self._layer.expect_approval(self._agent_id, message.message_id, message.task_id)
        try:
            await self.send(message)
            return await waiting
        finally:
            self._layer.forget_approval(self._agent_id, message.message_id)
