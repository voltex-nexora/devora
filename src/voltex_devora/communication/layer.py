"""COMP-006: the only route between the Orchestrator and agents."""

import asyncio
import logging
from collections.abc import Coroutine
from typing import Any, Literal, TypeVar

from voltex_devora.communication.channel import BoundChannel
from voltex_devora.communication.contracts import AgentDirectory, OrchestratorInbox
from voltex_devora.communication.ordering import Attempt, SequencedMessage
from voltex_devora.communication.validation import Rejected, check_incoming, protocol_error
from voltex_devora.core.exceptions import DuplicateRecordError, NotFoundError
from voltex_devora.core.interfaces import AgentHandler, Storage
from voltex_devora.core.models import TaskState
from voltex_devora.core.models.message import (
    ApprovalResponseMessage,
    Message,
    ProtocolError,
    TaskAssignment,
    TaskCancel,
    TaskError,
    TaskProgress,
    TaskResult,
)

_LOG = logging.getLogger("voltex_devora.communication")

AttemptKey = tuple[str, str]
Reply = TypeVar("Reply")


class CommunicationLayer:
    def __init__(
        self,
        storage: Storage,
        directory: AgentDirectory,
        inbox: OrchestratorInbox,
        *,
        ack_timeout: float,
        execution_timeout: float,
        gap_timeout: float,
        max_payload_bytes: int,
    ) -> None:
        self._storage = storage
        self._directory = directory
        self._inbox = inbox
        self._ack_timeout = ack_timeout
        self._execution_timeout = execution_timeout
        self._gap_timeout = gap_timeout
        self._max_bytes = max_payload_bytes
        self._handlers: dict[str, AgentHandler] = {}
        self._channels: dict[str, BoundChannel] = {}
        self._attempts: dict[AttemptKey, Attempt] = {}
        # Process-local guard against starting the same attempt twice in one
        # lifetime. After restart, a still-pending assignment may run again
        # (at-least-once delivery); agents must treat attempt_id as idempotent.
        self._started: set[AttemptKey] = set()
        self._approvals: dict[tuple[str, str], asyncio.Future[ApprovalResponseMessage]] = {}
        self._approval_tasks: dict[tuple[str, str], str] = {}
        self._background: set[asyncio.Task[None]] = set()
        self._dispatch_lock = asyncio.Lock()
        self._attempt_load_lock = asyncio.Lock()

    def register(self, handler: AgentHandler) -> BoundChannel:
        """Give an agent its channel. An ID can be registered only once."""
        agent_id = handler.metadata.agent_id
        if agent_id in self._handlers:
            raise DuplicateRecordError("agent already has a channel")
        self._handlers[agent_id] = handler
        self._channels[agent_id] = BoundChannel(self, agent_id)
        return self._channels[agent_id]

    # Incoming

    async def receive(self, agent_id: str, data: str) -> ProtocolError | None:
        """Process a message that arrived on `agent_id`'s channel."""
        try:
            message, cancelled = await check_incoming(
                data,
                agent_id,
                directory=self._directory,
                storage=self._storage,
                max_bytes=self._max_bytes,
            )
            if cancelled:
                self._log(message, "ignored: task cancelled")
                self._abandon_approvals(message.task_id)
            else:
                await self._process(message)
        except Rejected as rejection:
            reply = protocol_error(rejection, data, agent_id)
            _LOG.warning(
                "message rejected",
                extra={"sender": agent_id, "error_code": rejection.code},
            )
            return reply
        return None

    async def _process(self, message: Message) -> None:
        assert message.task_id is not None and message.attempt_id is not None
        attempt = await self._get_attempt(message.task_id, message.attempt_id)
        async with attempt.lock:
            if await self._is_processed(message.message_id):
                self._log(message, "duplicate")
                return
            if not isinstance(message, TaskProgress | TaskResult | TaskError):
                await self._deliver(message)
                return
            number = message.sequence_number
            held = attempt.held.get(number)
            if number < attempt.expected or (held and held.message_id != message.message_id):
                raise Rejected("INVALID_MESSAGE", "sequence number was already used")
            if held:
                self._log(message, "duplicate")
                await self._flush(attempt, message)
                self._watch_gap(attempt, message)
                return
            attempt.held[number] = message
            await self._save_attempt(message.task_id, message.attempt_id, attempt)
            await self._flush(attempt, message)
            self._watch_gap(attempt, message)

    async def _flush(self, attempt: Attempt, current: SequencedMessage | None) -> None:
        while message := attempt.held.get(attempt.expected):
            try:
                if not await self._is_processed(message.message_id):
                    await self._deliver(message)
            except Exception:
                if message is current:
                    del attempt.held[attempt.expected]  # the sender sees the error and retries
                    await self._save_attempt(message.task_id, message.attempt_id, attempt)
                    raise
                # A previously held message failed. Stop flushing so the sequence
                # does not skip; the Orchestrator must recover (e.g. via SEQUENCE_GAP
                # or manual intervention). The failing message remains held.
                _LOG.exception(
                    "held message not delivered; sequence paused",
                    extra={
                        "task_id": message.task_id,
                        "attempt_id": message.attempt_id,
                        "sequence_number": message.sequence_number,
                    },
                )
                return
            del attempt.held[attempt.expected]
            attempt.expected += 1
            await self._save_attempt(message.task_id, message.attempt_id, attempt)

    def _watch_gap(self, attempt: Attempt, message: SequencedMessage) -> None:
        if attempt.gap_timer is not None:
            attempt.gap_timer.cancel()
            attempt.gap_timer = None
        if attempt.held and attempt.expected not in attempt.held:
            attempt.gap_timer = self._spawn(self._report_gap(attempt, message, attempt.expected))

    async def _report_gap(self, attempt: Attempt, message: SequencedMessage, missing: int) -> None:
        await asyncio.sleep(self._gap_timeout)
        async with attempt.lock:
            if attempt.expected != missing or missing in attempt.held:
                return
            attempt.held.clear()
            attempt.gap_timer = None
            await self._save_attempt(message.task_id, message.attempt_id, attempt)
        _LOG.warning(
            "SEQUENCE_GAP", extra={"task_id": message.task_id, "error_code": "SEQUENCE_GAP"}
        )
        await self._inbox.on_sequence_gap(
            message.workflow_id, message.task_id, message.attempt_id, missing
        )

    async def _get_attempt(self, task_id: str, attempt_id: str) -> Attempt:
        key = (task_id, attempt_id)
        attempt = self._attempts.get(key)
        if attempt is not None:
            return attempt
        async with self._attempt_load_lock:
            attempt = self._attempts.get(key)
            if attempt is not None:
                return attempt
            async with self._storage.transaction() as unit:
                saved = await unit.load_message_ordering(task_id, attempt_id)
            attempt = Attempt()
            if saved is not None:
                attempt.expected = saved[0]
                attempt.held = {
                    item.sequence_number: item
                    for item in saved[1]
                    if isinstance(item, TaskProgress | TaskResult | TaskError)
                }
            self._attempts[key] = attempt
            return attempt

    async def _save_attempt(self, task_id: str, attempt_id: str, attempt: Attempt) -> None:
        async with self._storage.transaction() as unit:
            await unit.save_message_ordering(
                task_id,
                attempt_id,
                attempt.expected,
                tuple(attempt.held[number] for number in sorted(attempt.held)),
            )

    async def recover_pending(self) -> None:
        """Restore held sequence messages and resume gap timers after process startup."""
        async with self._storage.transaction() as unit:
            states = await unit.list_message_ordering()
        for task_id, attempt_id, expected, held in states:
            if not held:
                continue
            attempt = await self._get_attempt(task_id, attempt_id)
            attempt.expected = expected
            if not attempt.held:
                continue
            sample = min(attempt.held.values(), key=lambda item: item.sequence_number)
            try:
                _, cancelled = await check_incoming(
                    sample.model_dump_json(),
                    sample.sender,
                    directory=self._directory,
                    storage=self._storage,
                    max_bytes=self._max_bytes,
                )
            except Rejected as rejection:
                self._log(sample, f"recovery rejected: {rejection.code}")
                cancelled = True
            if cancelled:
                self._log(sample, "ignored: task cancelled or assignment no longer valid")
                self._abandon_approvals(sample.task_id)
                async with attempt.lock:
                    attempt.held.clear()
                    if attempt.gap_timer is not None:
                        attempt.gap_timer.cancel()
                        attempt.gap_timer = None
                    await self._save_attempt(task_id, attempt_id, attempt)
                continue
            async with attempt.lock:
                if expected in attempt.held:
                    await self._flush(attempt, None)
                self._watch_gap(attempt, sample)

    async def _deliver(self, message: Message) -> None:
        await self._inbox.receive(message)
        # A no-op if the inbox already recorded it with its state change.
        async with self._storage.transaction() as unit:
            await unit.mark_processed(message.message_id)
        self._log(message, "accepted")

    async def _is_processed(self, message_id: str) -> bool:
        async with self._storage.transaction() as unit:
            return await unit.is_processed(message_id)

    # Outgoing

    async def dispatch_pending(self) -> None:
        """Deliver outbox messages. Delivery is at least once."""
        async with self._dispatch_lock:
            async with self._storage.transaction() as unit:
                pending = await unit.pending_outbox_messages()
            for message in pending:
                await self._dispatch(message)

    async def _dispatch(self, message: Message) -> None:
        handler = self._handlers.get(message.receiver)
        if handler is None:
            self._log(message, "no channel")  # stays pending
            return
        if isinstance(message, TaskAssignment):
            key = (message.task_id, message.attempt_id)
            if not await self._is_current(message):
                # Attempt is no longer assigned (cancelled, replaced, or superseded).
                # Drop it from the outbox so it is not retried forever.
                self._log(message, "ignored: attempt is no longer assigned")
                await self._mark_dispatched(message)
                return
            if key in self._started:
                # Already started in this process; leave it pending only if a
                # previous run crashed before mark_dispatched. At-least-once.
                return
            self._started.add(key)
            self._spawn(self._run_attempt(handler, message))
            return  # marked dispatched once the acknowledgement is settled
        if isinstance(message, TaskCancel):
            self._abandon_approvals(message.task_id)
            try:
                await handler.cancel(message)
            except Exception:
                _LOG.exception("cancel failed", extra={"task_id": message.task_id})
                return  # stays pending
        elif isinstance(message, ApprovalResponseMessage):
            waiting = self._approvals.get((message.receiver, message.correlation_id or ""))
            if waiting is None or waiting.done():
                self._log(message, "nobody waiting")
            else:
                waiting.set_result(message)
        await self._mark_dispatched(message)

    async def _is_current(self, assignment: TaskAssignment) -> bool:
        async with self._storage.transaction() as unit:
            try:
                task = await unit.get_task(assignment.task_id)
            except NotFoundError:
                return False
        return task.status is TaskState.ASSIGNED and task.attempt_id == assignment.attempt_id

    async def _is_cancelled(self, task_id: str) -> bool:
        async with self._storage.transaction() as unit:
            return (await unit.get_task(task_id)).status is TaskState.CANCELLED

    async def _run_attempt(self, handler: AgentHandler, assignment: TaskAssignment) -> None:
        channel = self._channels[assignment.receiver]
        ack = await self._call(assignment, handler.acknowledge(assignment), self._ack_timeout, None)
        await self._mark_dispatched(assignment)
        if ack is None:
            return
        await channel.send(ack)
        if not ack.payload.accepted or await self._is_cancelled(assignment.task_id):
            return
        outcome = await self._call(
            assignment, handler.execute(assignment, channel), self._execution_timeout, "execution"
        )
        if outcome is not None:
            await channel.send(outcome)

    async def _call(
        self,
        assignment: TaskAssignment,
        work: Coroutine[Any, Any, Reply],
        timeout: float,
        report_and_wait: Literal["execution"] | None,
    ) -> Reply | None:
        """Run a handler method. Returns None if it failed or was never acknowledged.

        A slow execution is reported, not killed: the Orchestrator decides what happens next.
        """
        running = asyncio.create_task(work)
        try:
            done, _ = await asyncio.wait({running}, timeout=timeout)
            if not done:
                await self._timed_out(assignment, report_and_wait or "acknowledgement")
                if report_and_wait is None:
                    return None
                await asyncio.wait({running})
            if error := running.exception():
                _LOG.error("handler failed", exc_info=error, extra={"task_id": assignment.task_id})
                await self._inbox.on_agent_failure(assignment)
                return None
            return running.result()
        finally:
            running.cancel()  # no effect once it has finished

    async def _timed_out(
        self, assignment: TaskAssignment, kind: Literal["acknowledgement", "execution"]
    ) -> None:
        self._log(assignment, f"{kind} timeout")
        await self._inbox.on_timeout(assignment, kind)

    async def _mark_dispatched(self, message: Message) -> None:
        async with self._storage.transaction() as unit:
            await unit.mark_dispatched(message.message_id)
        self._log(message, "dispatched")

    # Approvals

    def expect_approval(
        self, agent_id: str, request_id: str, task_id: str
    ) -> "asyncio.Future[ApprovalResponseMessage]":
        future: asyncio.Future[ApprovalResponseMessage] = asyncio.get_running_loop().create_future()
        self._approvals[(agent_id, request_id)] = future
        self._approval_tasks[(agent_id, request_id)] = task_id
        return future

    def forget_approval(self, agent_id: str, request_id: str) -> None:
        self._approvals.pop((agent_id, request_id), None)
        self._approval_tasks.pop((agent_id, request_id), None)

    def _abandon_approvals(self, task_id: str | None) -> None:
        """A cancelled task gets no decision, so release whoever is waiting for one."""
        for key, waiting_task in list(self._approval_tasks.items()):
            if waiting_task == task_id:
                self._approvals[key].cancel()

    # Lifecycle

    def _spawn(self, work: Coroutine[Any, Any, None]) -> "asyncio.Task[None]":
        task = asyncio.create_task(work)
        self._background.add(task)
        task.add_done_callback(self._background.discard)
        return task

    async def wait_idle(self) -> None:
        while self._background:
            await asyncio.gather(*self._background, return_exceptions=True)

    async def close(self) -> None:
        for task in self._background:
            task.cancel()
        await self.wait_idle()

    @staticmethod
    def _log(message: Message, status: str) -> None:
        fields = (
            "message_id",
            "correlation_id",
            "workflow_id",
            "task_id",
            "attempt_id",
            "sender",
            "receiver",
            "message_type",
        )
        extra = {name: getattr(message, name) for name in fields}
        extra["timestamp"] = message.timestamp.isoformat()
        extra["processing_status"] = status
        _LOG.info(status, extra=extra)
