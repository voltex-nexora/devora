# COMP-006 Technical Design: Communication Layer

**Document ID:** VD-TDD-COMP-006  
**Status:** Proposed  
**Review Status:** Pending  
**Implementation Status:** Implemented, awaiting review  
**Depends on:** [ADR-002](../architecture/decisions/ADR-002-agent-communication-protocol.md), [COMP-001](COMP-001-core-engine-tdd.md), [COMP-005](COMP-005-state-manager-tdd.md)

## 1. Purpose

The Communication Layer is the only route between the Orchestrator and agents. It checks who sent a message, whether the message is valid, and whether the sender may send it, then delivers it.

## 2. Scope

| In scope | Out of scope |
|---|---|
| In-process transport and one bound channel per agent | Network transport |
| Validation and sender checks | Deciding what to do with a message (COMP-002) |
| Duplicate detection and ordering | Changing workflow or task state (COMP-005) |
| Sending outbox messages | Asking a human for approval (COMP-009) |
| Acknowledgement and execution timeouts | Retry decisions (COMP-002) |

## 3. Package Layout

```text
src/voltex_devora/communication/
├── layer.py         # CommunicationLayer: registration, dispatch, receive
├── channel.py       # Bound AgentChannel implementation
├── validation.py    # The ordered checks
├── ordering.py      # Per-attempt sequence handling
└── contracts.py     # OrchestratorInbox and AgentDirectory protocols
```

`AgentDirectory` returns the registered `Agent` for an ID. COMP-003 will implement it; tests use a dictionary. `OrchestratorInbox` receives accepted messages and timeouts; COMP-002 will implement it.

## 4. Incoming Messages (Agent to Orchestrator)

The channel encodes the message to JSON and decodes it again, so an object built without validation cannot pass. Checks run in the order of ADR-002 section 8.1, and the first failure stops processing.

| Step | Check | Error code |
|---|---|---|
| 1 | Size is within `max_payload_bytes` | `PAYLOAD_TOO_LARGE` |
| 2 | `sender` matches the bound channel | `UNAUTHORIZED_SENDER` |
| 3 | Agent is registered and enabled | `UNAUTHORIZED_SENDER` |
| 4 | Schema version is supported | `UNSUPPORTED_VERSION` |
| 5 | Message is valid | `INVALID_MESSAGE` |
| 6 | Agent is assigned to the task and the active attempt | `UNAUTHORIZED_SENDER` |
| 7 | For `approval_request`: `requested_by` equals `sender` | `UNAUTHORIZED_SENDER` |

A rejected message never reaches the inbox. A `protocol_error` without any payload content is returned where that is safe. A `task_result` for a cancelled task is ignored and logged.

## 5. Outgoing Messages (Orchestrator to Agent)

1. The Orchestrator saves the message in the outbox, in the same transaction as the state change.
2. The dispatcher reads `pending_outbox_messages`, delivers each one, then calls `mark_dispatched`.
3. For `task_assignment`, it calls `acknowledge`, then runs `execute` as a separate asyncio task.
4. `approval_response` completes the waiting `request_approval` call with the same correlation ID.
5. `task_cancel` calls `cancel`. The layer does not kill a running task by force.

Delivery is at least once: a crash between delivery and `mark_dispatched` sends the message again. The layer keeps the IDs of attempts it has started and does not start one twice.

## 6. Duplicates and Ordering

- A message whose `message_id` is already processed is dropped.
- For a state-changing message, COMP-002 passes the ID to the State Manager, which records it in the same transaction. If that fails, the message is not marked.
- For other messages, such as progress, the layer records the ID after the inbox accepts the message.
- Messages of one attempt are handled one at a time. Different attempts run in parallel.
- A sequenced message that arrives early is persisted with its attempt cursor. Startup must call `CommunicationLayer.recover_pending()` before normal dispatch; it restores held messages, revalidates the sender and active task attempt, discards messages for cancelled or stale attempts, and resumes the gap timer. If the gap is not filled in time, `SEQUENCE_GAP` is recorded and the inbox is told.

The State Manager storage contract also persists per-attempt ordering state so held messages can be restored after restart.

## 7. Timeouts

`ack_timeout_seconds` and `execution_timeout_seconds` come from COMP-001 settings. A timeout is reported to the inbox. It does not change any state and does not by itself mean the agent failed.

## 8. Logging

Each message is logged with the fields of ADR-002 section 15 using Python `logging`. Payloads are never logged. COMP-010 will decide how logs are stored.

## 9. Security Limits

With the in-process transport, agents share memory with the Orchestrator. A bound channel stops mistakes and messages that claim another identity, but it cannot stop hostile code in the same process. That needs execution isolation (ADR-005).

## 10. Testing

- Each check in section 4, passing and failing, in order.
- An agent cannot send as another agent or name one in `requested_by`.
- A duplicate causes no second state change after reopening the SQLite database.
- Out-of-order messages survive a SQLite database reopen, are released in order when the gap is filled, and resume the gap timeout when it is not.
- A schema-version-1 SQLite database migrates to version 2 and can store ordering state.
- An outbox message is delivered again after a simulated crash, without starting the attempt twice.
- Acknowledgement and execution timeouts reach the inbox and change no state.

## 11. Open Decisions

The following are implementation choices recorded during initial development. They do not amend the accepted requirements in ADR-002; the unresolved conformance decisions require formal review and acceptance.

| ID | Question | Recommendation |
|---|---|---|
| CL-DEC-001 | Are held messages and expected sequence numbers persisted? | Yes. SQLite stores the attempt cursor and held messages; the Orchestrator calls `recover_pending()` during startup to resume processing and gap timers |
| CL-DEC-002 | How long to wait for a missing sequence number? | A new setting, default 30 seconds |
| CL-DEC-003 | ADR-002 section 12.3 also names result submission and processing timeouts. | Cover result submission with the execution timeout; add no processing timeout while transport is in-process |
| CL-DEC-004 | ADR-002 section 12.2 asks to preserve the previous outcome of a duplicate. | Do not store outcomes yet: drop duplicates and log them |

## Implementation notes

- Every message for a cancelled task is ignored, not only `task_result`.
- Cancelling a task releases an agent that is waiting for an approval decision.
- An assignment is marked dispatched after the acknowledgement is settled, including a timeout or a handler failure.
- A `task_cancel` whose handler raises stays pending and is retried on the next dispatch.
- Per-attempt ordering cursor and held messages are persisted in SQLite. The in-memory lock and timer are recreated after restart by `recover_pending()`.
