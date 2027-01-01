"""SQLite implementation of the COMP-001 `Storage` contract."""

import asyncio
import contextlib
import json
import sqlite3
from collections.abc import AsyncIterator, Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from voltex_devora.core.exceptions import (
    ConcurrencyConflictError,
    DuplicateRecordError,
    NotFoundError,
)
from voltex_devora.core.interfaces import UnitOfWork
from voltex_devora.core.models import ApprovalRecord, AuditEvent, Message, Task, Workflow
from voltex_devora.core.serialization.json_codec import (
    decode_audit_event,
    decode_message,
    from_json,
    to_json,
)
from voltex_devora.state.errors import IntegrityViolationError
from voltex_devora.state.transitions import TERMINAL_TASK_STATES, TERMINAL_WORKFLOW_STATES

_SCHEMA_VERSION = 2
_SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS workflows (
    workflow_id TEXT PRIMARY KEY, version INTEGER NOT NULL,
    status TEXT NOT NULL, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tasks (
    task_id TEXT PRIMARY KEY, workflow_id TEXT NOT NULL REFERENCES workflows,
    version INTEGER NOT NULL, status TEXT NOT NULL, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS record_history (
    kind TEXT NOT NULL, record_id TEXT NOT NULL, version INTEGER NOT NULL,
    data TEXT NOT NULL, PRIMARY KEY (kind, record_id, version));
CREATE TABLE IF NOT EXISTS approvals (
    approval_id TEXT PRIMARY KEY, workflow_id TEXT NOT NULL,
    task_id TEXT NOT NULL REFERENCES tasks, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit_events (
    sequence INTEGER PRIMARY KEY AUTOINCREMENT, workflow_id TEXT NOT NULL, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS outbox (
    message_id TEXT PRIMARY KEY, data TEXT NOT NULL, dispatched_at TEXT);
CREATE TABLE IF NOT EXISTS processed_messages (
    message_id TEXT PRIMARY KEY, processed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS communication_ordering (
    task_id TEXT NOT NULL, attempt_id TEXT NOT NULL, expected_sequence INTEGER NOT NULL,
    held_messages TEXT NOT NULL, PRIMARY KEY (task_id, attempt_id));
"""

Row = tuple[str, ...]
Run = Callable[[str, tuple[object, ...]], "asyncio.Future[tuple[list[Row], int]]"]


class SqliteUnitOfWork:
    """Valid only inside the `transaction` block that created it."""

    def __init__(self, run: Run) -> None:
        self._run = run
        self.closed = False

    async def _execute(self, sql: str, *values: object) -> tuple[list[Row], int]:
        if self.closed:
            raise RuntimeError("the transaction has ended")
        return await self._run(sql, values)

    async def _one(self, sql: str, key: str) -> str:
        rows, _ = await self._execute(sql, key)
        if not rows:
            raise NotFoundError("record not found", details={"id": key})
        return rows[0][0]

    async def _insert(self, sql: str, *values: object) -> None:
        try:
            await self._execute(sql, *values)
        except sqlite3.IntegrityError as error:
            if "UNIQUE" not in str(error):
                raise IntegrityViolationError("record refers to something missing") from None
            raise DuplicateRecordError("record already exists") from None

    async def _history(self, kind: str, record_id: str, version: int, data: str) -> None:
        await self._insert(
            "INSERT INTO record_history VALUES (?, ?, ?, ?)", kind, record_id, version, data
        )

    async def get_workflow(self, workflow_id: str) -> Workflow:
        data = await self._one("SELECT data FROM workflows WHERE workflow_id = ?", workflow_id)
        return from_json(Workflow, data)

    async def add_workflow(self, workflow: Workflow) -> None:
        data = to_json(workflow)
        await self._insert(
            "INSERT INTO workflows VALUES (?, ?, ?, ?)",
            workflow.workflow_id,
            workflow.version,
            workflow.status.value,
            data,
        )
        await self._history("workflow", workflow.workflow_id, workflow.version, data)

    async def list_unfinished_workflows(self) -> tuple[Workflow, ...]:
        rows, _ = await self._execute("SELECT data FROM workflows ORDER BY rowid")
        found = (from_json(Workflow, row[0]) for row in rows)
        return tuple(w for w in found if w.status not in TERMINAL_WORKFLOW_STATES)

    async def update_workflow(self, workflow: Workflow, *, expected_version: int) -> None:
        current = await self.get_workflow(workflow.workflow_id)
        _check_versions(current.version, workflow.version, expected_version)
        if workflow.created_at != current.created_at:
            raise IntegrityViolationError("created_at cannot change")
        if current.status in TERMINAL_WORKFLOW_STATES:
            raise IntegrityViolationError("a finished workflow cannot change")
        data = to_json(workflow)
        _, changed = await self._execute(
            "UPDATE workflows SET version = ?, status = ?, data = ? "
            "WHERE workflow_id = ? AND version = ?",
            workflow.version,
            workflow.status.value,
            data,
            workflow.workflow_id,
            expected_version,
        )
        if changed != 1:
            raise ConcurrencyConflictError("record changed since it was read")
        await self._history("workflow", workflow.workflow_id, workflow.version, data)

    async def get_task(self, task_id: str) -> Task:
        data = await self._one("SELECT data FROM tasks WHERE task_id = ?", task_id)
        return from_json(Task, data)

    async def list_tasks(self, workflow_id: str) -> tuple[Task, ...]:
        rows, _ = await self._execute(
            "SELECT data FROM tasks WHERE workflow_id = ? ORDER BY rowid", workflow_id
        )
        return tuple(from_json(Task, row[0]) for row in rows)

    async def task_history(self, task_id: str) -> tuple[Task, ...]:
        rows, _ = await self._execute(
            "SELECT data FROM record_history WHERE kind = 'task' AND record_id = ? "
            "ORDER BY version",
            task_id,
        )
        return tuple(from_json(Task, row[0]) for row in rows)

    async def add_task(self, task: Task) -> None:
        data = to_json(task)
        await self._insert(
            "INSERT INTO tasks VALUES (?, ?, ?, ?, ?)",
            task.task_id,
            task.workflow_id,
            task.version,
            task.status.value,
            data,
        )
        await self._history("task", task.task_id, task.version, data)

    async def update_task(self, task: Task, *, expected_version: int) -> None:
        current = await self.get_task(task.task_id)
        _check_versions(current.version, task.version, expected_version)
        if task.workflow_id != current.workflow_id:
            raise IntegrityViolationError("workflow_id cannot change")
        if current.status in TERMINAL_TASK_STATES:
            allowed = current.evolve(replaced_by=task.replaced_by, version=task.version)
            if current.replaced_by is not None or task != allowed:
                raise IntegrityViolationError("a finished task cannot change")
        data = to_json(task)
        _, changed = await self._execute(
            "UPDATE tasks SET version = ?, status = ?, data = ? WHERE task_id = ? AND version = ?",
            task.version,
            task.status.value,
            data,
            task.task_id,
            expected_version,
        )
        if changed != 1:
            raise ConcurrencyConflictError("record changed since it was read")
        await self._history("task", task.task_id, task.version, data)

    async def save_approval(self, record: ApprovalRecord) -> None:
        approval_id = record.request.approval_id
        rows, _ = await self._execute(
            "SELECT data FROM approvals WHERE approval_id = ?", approval_id
        )
        if not rows:
            await self._insert(
                "INSERT INTO approvals VALUES (?, ?, ?, ?)",
                approval_id,
                record.workflow_id,
                record.task_id,
                to_json(record),
            )
            return
        current = from_json(ApprovalRecord, rows[0][0])
        # Only a first decision may be added; the request and binding never change.
        if current.decision is not None or record.evolve(decision=None) != current:
            raise IntegrityViolationError("approval record cannot be changed")
        await self._execute(
            "UPDATE approvals SET data = ? WHERE approval_id = ?", to_json(record), approval_id
        )

    async def get_approval(self, approval_id: str) -> ApprovalRecord:
        data = await self._one("SELECT data FROM approvals WHERE approval_id = ?", approval_id)
        return from_json(ApprovalRecord, data)

    async def list_approvals(self, workflow_id: str) -> tuple[ApprovalRecord, ...]:
        rows, _ = await self._execute(
            "SELECT data FROM approvals WHERE workflow_id = ? ORDER BY rowid", workflow_id
        )
        return tuple(from_json(ApprovalRecord, row[0]) for row in rows)

    async def append_audit_event(self, event: AuditEvent) -> None:
        await self._execute(
            "INSERT INTO audit_events (workflow_id, data) VALUES (?, ?)",
            event.workflow_id,
            to_json(event),
        )

    async def add_outbox_message(self, message: Message) -> None:
        await self._insert(
            "INSERT INTO outbox (message_id, data) VALUES (?, ?)",
            message.message_id,
            to_json(message),
        )

    async def pending_outbox_messages(self) -> tuple[Message, ...]:
        rows, _ = await self._execute(
            "SELECT data FROM outbox WHERE dispatched_at IS NULL ORDER BY rowid"
        )
        return tuple(decode_message(row[0]) for row in rows)

    async def mark_dispatched(self, message_id: str) -> None:
        _, changed = await self._execute(
            "UPDATE outbox SET dispatched_at = CURRENT_TIMESTAMP WHERE message_id = ?", message_id
        )
        if changed != 1:
            raise NotFoundError("message not found", details={"id": message_id})

    async def is_processed(self, message_id: str) -> bool:
        rows, _ = await self._execute(
            "SELECT 1 FROM processed_messages WHERE message_id = ?", message_id
        )
        return bool(rows)

    async def mark_processed(self, message_id: str) -> bool:
        _, changed = await self._execute(
            "INSERT OR IGNORE INTO processed_messages (message_id) VALUES (?)", message_id
        )
        return changed == 1

    async def load_message_ordering(
        self, task_id: str, attempt_id: str
    ) -> tuple[int, tuple[Message, ...]] | None:
        rows, _ = await self._execute(
            "SELECT expected_sequence, held_messages FROM communication_ordering "
            "WHERE task_id = ? AND attempt_id = ?",
            task_id,
            attempt_id,
        )
        if not rows:
            return None
        return int(rows[0][0]), tuple(
            decode_message(item) for item in json.loads(rows[0][1])
        )

    async def save_message_ordering(
        self,
        task_id: str,
        attempt_id: str,
        expected_sequence: int,
        held_messages: tuple[Message, ...],
    ) -> None:
        encoded = json.dumps([to_json(message) for message in held_messages])
        await self._execute(
            "INSERT INTO communication_ordering "
            "(task_id, attempt_id, expected_sequence, held_messages) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(task_id, attempt_id) DO UPDATE SET "
            "expected_sequence = excluded.expected_sequence, "
            "held_messages = excluded.held_messages",
            task_id,
            attempt_id,
            expected_sequence,
            encoded,
        )

    async def list_message_ordering(
        self,
    ) -> tuple[tuple[str, str, int, tuple[Message, ...]], ...]:
        rows, _ = await self._execute(
            "SELECT task_id, attempt_id, expected_sequence, held_messages "
            "FROM communication_ordering ORDER BY task_id, attempt_id"
        )
        return tuple(
            (
                row[0],
                row[1],
                int(row[2]),
                tuple(decode_message(item) for item in json.loads(row[3])),
            )
            for row in rows
        )


def _check_versions(current: int, new: int, expected: int) -> None:
    if current != expected or new != expected + 1:
        raise ConcurrencyConflictError("record changed since it was read")


class SqliteStorage:
    """One connection, used from one worker thread, one transaction at a time.

    Do not open a transaction inside another one on the same instance.
    """

    def __init__(self, path: Path | str) -> None:
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="sqlite")
        self._lock = asyncio.Lock()
        self._connection = self._executor.submit(self._open, str(path)).result()

    @staticmethod
    def _open(path: str) -> sqlite3.Connection:
        connection = sqlite3.connect(path, isolation_level=None, timeout=5.0)
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(_SCHEMA)
        row = connection.execute("SELECT version FROM schema_version").fetchone()
        if row is None:
            connection.execute("INSERT INTO schema_version VALUES (?)", (_SCHEMA_VERSION,))
        elif row[0] == 1:
            connection.execute("UPDATE schema_version SET version = ?", (_SCHEMA_VERSION,))
        elif row[0] != _SCHEMA_VERSION:
            connection.close()
            raise IntegrityViolationError("unsupported database schema version")
        return connection

    def _run(
        self, sql: str, values: tuple[object, ...] = ()
    ) -> "asyncio.Future[tuple[list[Row], int]]":
        def work() -> tuple[list[Row], int]:
            cursor = self._connection.execute(sql, values)
            return cursor.fetchall(), cursor.rowcount

        return asyncio.get_running_loop().run_in_executor(self._executor, work)

    @contextlib.asynccontextmanager
    async def transaction(self) -> AsyncIterator[UnitOfWork]:
        async with self._lock:
            unit = SqliteUnitOfWork(self._run)
            try:
                await self._run("BEGIN IMMEDIATE")
                yield unit
                await self._run("COMMIT")
            except BaseException:
                # Queued on the same thread, so it runs after any statement in flight.
                self._executor.submit(self._connection.rollback).result()
                raise
            finally:
                unit.closed = True

    async def audit_events(self, workflow_id: str) -> tuple[AuditEvent, ...]:
        async with self._lock:
            rows, _ = await self._run(
                "SELECT data FROM audit_events WHERE workflow_id = ? ORDER BY sequence",
                (workflow_id,),
            )
        return tuple(decode_audit_event(row[0]) for row in rows)

    def close(self) -> None:
        self._executor.submit(self._connection.close).result()
        self._executor.shutdown()
