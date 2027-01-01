# COMP-005 Technical Design: State Manager

**Document ID:** VD-TDD-COMP-005  
**Status:** Proposed  
**Review Status:** Pending  
**Implementation Status:** Implemented, pending review  
**Depends on:** [ADR-003](../architecture/decisions/ADR-003-workflow-state-lifecycle.md), [COMP-001](COMP-001-core-engine-tdd.md)

## 1. Purpose

The State Manager is the only component that changes stored workflow and task state. It validates every change against ADR-003, saves it atomically, and records an audit event.

## 2. Scope

| In scope | Out of scope |
|---|---|
| Transition validation and guards | Choosing what to do next (COMP-002) |
| SQLite storage implementing `Storage` and `UnitOfWork` | Sending messages (COMP-006) |
| Record integrity and version checks | Asking a human and authenticating them (COMP-009) |
| Audit events and the outbox table | Log export and dashboards (COMP-010) |
| Queries used for restart recovery | Running agents or tools (COMP-007) |

## 3. Package Layout

```text
src/voltex_devora/state/
├── transitions.py    # allowed transitions from ADR-003 section 8
├── guards.py         # conditions checked before a transition
├── manager.py        # StateManager
├── errors.py         # InvalidTransitionError, GuardFailedError, IntegrityViolationError
└── sqlite.py         # SqliteStorage, SqliteUnitOfWork
```

COMP-005 depends on COMP-001 only. No new runtime dependency is needed: SQLite comes from the standard library.

## 4. Public Operations

| Operation | Result |
|---|---|
| `create_workflow`, `create_tasks` | New records in `CREATED`; dependency cycles are rejected |
| `transition_workflow` | New workflow record, or an error |
| `transition_task` | New task record, or an error |
| `replace_task` | Records `replaced_by` and moves dependents to the new task |
| `get_approval` | Read the persisted approval record by `approval_id` without exposing storage internals |
| `record_approval_decision` | Persist a decision; an exact replay returns the stored record, while a conflicting replay is rejected |

An approval request is saved by the transition into `WAITING_APPROVAL`, in the same transaction.

Every transition request carries `expected_version`, `trigger`, `actor`, and `reason`. Outgoing messages can be passed in so they are saved in the same transaction.

## 5. Transition Processing

All steps run in one transaction.

1. Read the current record.
2. Check `expected_version`.
3. Check that the transition is listed in ADR-003 section 8.
4. Check the guards.
5. Build the new record with `evolve` and `version + 1`.
6. Save the record, the audit event, and any outbox messages.

A rejected request changes no record, but its audit event (`accepted = false`) must still be saved. It is written in its own transaction after the rollback, then the error is raised.

## 6. Guards

| Transition | Guard |
|---|---|
| Task to `READY` from `CREATED` or `BLOCKED` | Every dependency is `COMPLETED` |
| Task to `ASSIGNED` | Workflow is `RUNNING`, agent and a new or approved `attempt_id` are set |
| Task to `WAITING_APPROVAL` | A pending request for this task and attempt; the operation was not already rejected for this task or the ones it replaces |
| Task leaving `WAITING_APPROVAL` for `ASSIGNED` or `RUNNING` | No request of the attempt is pending; the newest one is named, approved, and unexpired |
| Target after `WAITING_APPROVAL` | `ASSIGNED` if it came from `READY`, `RUNNING` if it came from `RUNNING` |
| Task to `RETRY_PENDING` | `retry_count` is below `max_retries`; it is then increased by 1 |
| Task events from an agent | The `attempt_id` is the active one |
| Workflow to `PAUSED` | `resume_state` is set to the current state |
| Workflow to `COMPLETED` | Completion rules of ADR-003 section 20 |

The concurrency limit, agent selection, and resource conflicts are scheduling decisions and stay in COMP-002.

## 7. Record Integrity

- `workflow_id`, `task_id`, and `created_at` never change.
- A terminal record accepts no further state change. The only exception is setting `replaced_by` once.
- An approval record can gain one decision. Repeating the exact same decision is idempotent and returns the persisted record; a different decision is rejected. Its request, including `requested_by`, and its binding fields never change.
- Audit events are append-only.
- Version history: each accepted change also stores the full new record in a history table.

## 8. Storage Design

| Table | Key | Content |
|---|---|---|
| workflows | workflow_id | version, status, record JSON |
| tasks | task_id | workflow_id, version, status, record JSON |
| record_history | record type, ID, version | record JSON |
| approvals | approval_id | workflow_id, task_id, record JSON |
| audit_events | sequence number | workflow_id, event JSON |
| outbox | message_id | message JSON, dispatched time |
| processed_messages | message_id | processed time |

- WAL mode; writes use `BEGIN IMMEDIATE`, so there is one writer at a time.
- Updates use `WHERE id = ? AND version = ?`; zero rows changed raises `ConcurrencyConflictError`.
- Blocking `sqlite3` calls run in a worker thread.
- A `schema_version` table guards future migrations.
- Records are read back through the COMP-001 codec, so invalid stored data is rejected.

## 9. Recovery

After a restart, COMP-002 uses `list_unfinished_workflows`, `list_tasks`, `list_approvals`, and `pending_outbox_messages`. COMP-005 returns stored state only; it does not decide whether to retry.

## 10. Testing

- Every pair of states: listed transitions pass, all others are rejected.
- Each guard, both passing and failing.
- Approval decision recovery: exact replay returns the original record; conflicting replay is rejected without changing the stored decision.
- Two writers on one record: exactly one succeeds.
- A crash before commit leaves no partial change.
- Rejected transitions are audited.
- Restart from a database file returns the same records and unsent messages.
- A processed `message_id` stays known after restart.

## 11. Decisions

Agreed by the project owner on 2026-12-29.

| ID | Decision |
|---|---|
| SM-DEC-001 | Attempt history is kept in `record_history`; there is no separate table |
| SM-DEC-002 | `retry_count` increases on entering `RETRY_PENDING` |
| SM-DEC-003 | History and processed IDs are kept for the life of the workflow plus 90 days |
| SM-DEC-004 | Audit reads join `UnitOfWork` when COMP-010 needs them. `task_history` was added now, because the attempt and approval guards need it |

## 12. Not Yet Covered

- Deleting data older than the SM-DEC-003 period.
- Cancelling or failing dependents of a failed task: COMP-002 decides when, using `transition_task`.
- Deciding whether an operation needs approval (COMP-002 and COMP-009).
