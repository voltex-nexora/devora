# VOLTEX DEVORA — ADR-003: Workflow State & Lifecycle Management

**ADR ID:** VD-ADR-003  
**Title:** Workflow State & Lifecycle Management  
**Project:** VOLTEX DEVORA  
**Organization:** VOLTEX NEXORA  
**Document Version:** 0.3.2-dev  
**Status:** Accepted  
**Review Status:** Approved  
**Decision Type:** Core Architecture  
**Related Documents:** 
- [docs/architecture/system-architecture.md](../system-architecture.md)
- [docs/architecture/decisions/ADR-001-orchestrator-design.md](ADR-001-orchestrator-design.md)
- [docs/architecture/decisions/ADR-002-agent-communication-protocol.md](ADR-002-agent-communication-protocol.md)

---

# A. Introduction & Architecture

## 1. Context

A DEVORA workflow contains many tasks executed by eight agents, some in parallel, some needing human approval. Without strict state rules, tasks can run early, run twice, or bypass approval.

## 2. Decision

- Workflows and tasks have separate state machines.
- Only the Orchestrator changes state, through the State Manager.
- Only transitions listed in section 8 are allowed.
- State changes are atomic, persisted, and audited.

## 3. Scope

**Included:** states, transitions, scheduling rules, dependencies, retry, timeout, pause, cancellation, approval states, persistence, and concurrency.

**Excluded:** message formats (ADR-002), execution isolation (ADR-005), approval roles and permissions (ADR-006), and storage technology.

## 4. Lifecycle Architecture

```mermaid
flowchart LR
    E[Event: message, decision, timer, user command] --> O[Orchestrator]
    O --> V[Transition validation]
    V -->|invalid| R[Reject and log]
    V -->|valid| S[State Manager]
    S --> P[(Persistence Layer)]
    S --> A[(Audit Log)]
    S --> T[Task Scheduler]
    P --> M[Recovery Manager]
    M -->|after restart| O
```

These are logical components and do not require separate processes. The Recovery Manager reloads persisted state and reconciles unfinished work after a restart.

# B. Workflow & Task States

## 5. Workflow States

`CREATED`, `PLANNING`, `READY`, `RUNNING`, `PAUSED`, `WAITING`, `FINALIZING`, `COMPLETED`, `FAILED`, `CANCELLED`

## 6. Task States

`CREATED`, `BLOCKED`, `READY`, `WAITING_APPROVAL`, `ASSIGNED`, `ACCEPTED`, `RUNNING`, `VALIDATING`, `RETRY_PENDING`, `COMPLETED`, `FAILED`, `CANCELLED`

Workflow state and task state are independent. A `RUNNING` workflow can contain both `COMPLETED` and `BLOCKED` tasks.

## 7. State Definitions

### Workflow

| State | Meaning |
|---|---|
| CREATED | Workflow has been created |
| PLANNING | Requirements analysis and task decomposition |
| READY | Plan validated, ready to execute |
| RUNNING | At least one task can progress |
| PAUSED | Stopped by a user; no new assignments |
| WAITING | No task can progress until an approval or external condition is resolved |
| FINALIZING | Final checks, approval, and result aggregation |
| COMPLETED | All required tasks and final checks passed |
| FAILED | The workflow cannot succeed |
| CANCELLED | Stopped permanently by request or rejection |

### Task

| State | Meaning |
|---|---|
| CREATED | Task has been defined |
| BLOCKED | Dependencies are not complete |
| READY | Eligible for scheduling |
| WAITING_APPROVAL | Human decision required |
| ASSIGNED | Sent to an agent, not yet acknowledged |
| ACCEPTED | Agent acknowledged the assignment |
| RUNNING | Agent is executing |
| VALIDATING | Result under validation, review, or testing |
| RETRY_PENDING | Waiting to be retried |
| COMPLETED | Result accepted |
| FAILED | Non-recoverable failure or retry limit reached |
| CANCELLED | Task cancelled |

## 8. State Transitions

### 8.1 Workflow

| From | Allowed next states |
|---|---|
| CREATED | PLANNING, CANCELLED |
| PLANNING | READY, WAITING, PAUSED, FAILED, CANCELLED |
| READY | RUNNING, PAUSED, CANCELLED |
| RUNNING | PLANNING, WAITING, PAUSED, FINALIZING, FAILED, CANCELLED |
| PAUSED | PLANNING, READY, RUNNING, WAITING, FINALIZING, CANCELLED |
| WAITING | PLANNING, RUNNING, PAUSED, FINALIZING, FAILED, CANCELLED |
| FINALIZING | RUNNING, WAITING, PAUSED, COMPLETED, FAILED, CANCELLED |
| COMPLETED | None (terminal) |
| FAILED | None (terminal) |
| CANCELLED | None (terminal) |

On entering `PAUSED`, the previous state is stored in a persisted `resume_state` field (see section 16).

### 8.2 Task

| From | Allowed next states |
|---|---|
| CREATED | BLOCKED, READY, CANCELLED |
| BLOCKED | READY, FAILED, CANCELLED |
| READY | WAITING_APPROVAL, ASSIGNED, CANCELLED |
| WAITING_APPROVAL | ASSIGNED, RUNNING, CANCELLED |
| ASSIGNED | ACCEPTED, RETRY_PENDING, FAILED, CANCELLED |
| ACCEPTED | RUNNING, RETRY_PENDING, FAILED, CANCELLED |
| RUNNING | WAITING_APPROVAL, VALIDATING, RETRY_PENDING, FAILED, CANCELLED |
| VALIDATING | COMPLETED, RETRY_PENDING, FAILED, CANCELLED |
| RETRY_PENDING | READY, FAILED, CANCELLED |
| COMPLETED | None (terminal) |
| FAILED | None (terminal) |
| CANCELLED | None (terminal) |

`WAITING_APPROVAL` leads to `ASSIGNED` when approval was requested before assignment, and back to `RUNNING` when requested during execution.

## 9. Terminal States

`COMPLETED`, `FAILED`, and `CANCELLED` are terminal for both workflows and tasks. No outgoing transition is accepted from a terminal state. Re-running work requires a new workflow or task.

## 10. State Validation

A transition is applied only if:

1. It is listed in section 8.
2. The record version matches the expected version.
3. The event belongs to the active `attempt_id`, where applicable.
4. Its guard conditions hold (dependencies, approval, retry limit).

Rejected transitions change nothing and are logged.

# C. Execution Management

## 11. Task Scheduling

A task is assigned only when it is `READY`, the workflow is `RUNNING`, a capable agent is available, the concurrency limit allows it, and no resource conflict exists. Higher priority goes first; equal priority goes in creation order.

## 12. Dependency Management

- A task stays `BLOCKED` until all required dependencies are `COMPLETED`.
- Dependency cycles are rejected during `PLANNING`.
- If a required dependency ends as `FAILED` or `CANCELLED` and is not replaced, dependent tasks are cancelled. While an escalation is pending (section 20), they stay `BLOCKED`.
- **Replacement:** when replanning, a new task may replace a `FAILED` or `CANCELLED` task. The old task keeps its terminal state and records `replaced_by`. Dependents of the old task are moved to the new one, and stay `BLOCKED` until it is `COMPLETED`, before any cancellation cascade is applied.

## 13. Parallel Execution

Independent tasks may run concurrently. Tasks writing to the same file, branch, environment, or configuration must not run at the same time. The concurrency limit is configurable.

## 14. Retry & Recovery

- Only recoverable failures are retried, within a configurable limit.
- Each retry creates a new `attempt_id`.
- Results from old attempts never change the current state.
- Before retrying work with side effects, the Orchestrator checks what the previous attempt changed.

**Partial results.** A `task_result` with status `partial` moves the task to `VALIDATING` and never directly to `COMPLETED`. The Orchestrator records what was delivered, then retries the remaining work with a new `attempt_id`, or marks the task `FAILED` if the retry limit is reached.

**Blocked progress.** A `task_progress` with status `blocked` does not change the task state; it stays `RUNNING` and the reason is recorded. If approval is needed, the task moves to `WAITING_APPROVAL`. If the block is not resolved before the execution timeout, the timeout rule in section 15 applies.

## 15. Timeout Management

| Timeout | Applies to | On expiry |
|---|---|---|
| Acknowledgement | ASSIGNED | Retry or fail |
| Execution | RUNNING | Verify agent state, then retry or fail |
| Validation | VALIDATING | Retry validation or escalate |
| Approval | WAITING_APPROVAL | Treat as not approved and cancel the task |

All values are configurable.

## 16. Cancellation & Pause

- **Pause:** no new assignments. Running tasks may finish and be recorded.
- **Resume:** the workflow returns to the persisted `resume_state`, for example `RUNNING`, after dependencies and approvals are checked again. If an approval or external condition became pending during the pause, the workflow goes to `WAITING` and resolves it first. `resume_state` is cleared after leaving `PAUSED`.
- **Cancel:** no new assignments, `task_cancel` is sent to active agents, and unfinished tasks become `CANCELLED`. Late results are logged and ignored.

# D. Control & Reliability

## 17. Human Approval

- A protected operation never executes without valid approval.
- When approval is needed before assignment, the Orchestrator creates the `attempt_id` before requesting approval and uses the same ID for the assignment.
- Approval is bound to the operation, target, and attempt_id. Expiry duration and approver roles are defined by the approval policy in ADR-006.
- While a response is pending, the attempt is held: the protected operation and any step depending on it must not run.
- Rejection cancels the task. The workflow returns to `PLANNING`, where the Planner Agent proposes a replacement task (section 12). If there is no acceptable alternative, the workflow moves to `CANCELLED`.
- A replacement for a rejected task must not request the same rejected operation again.
- Any protected operation in a replacement task requires a new approval. Earlier approvals do not carry over.
- The workflow is `WAITING` only when no other task can progress.

## 18. State Persistence

Workflow records, task records, attempt IDs, approvals, record versions, and processed message IDs are persisted before the resulting action is taken. After a restart, the Orchestrator reloads them and verifies in-progress attempts before retrying.

**Mechanism: Transactional Outbox.** Without it, a crash just after a task becomes `ASSIGNED` leaves it unknown whether the assignment was sent.

1. The task state change and the outgoing message are written in one transaction, the message into an outbox.
2. A dispatcher sends pending outbox messages and marks them as dispatched.
3. After a restart, unmarked messages are sent again with the same `message_id`.
4. The receiver ignores duplicates (ADR-002, section 12.2).

A dispatched mark does not prove the agent processed the message. That is confirmed by `task_ack` or the acknowledgement timeout. The pattern gives at-least-once delivery, not exactly-once.

## 19. Concurrency & Consistency

State updates are atomic and use record versions. On a version conflict, the record is re-read and the transition validated again. Related task and workflow changes are committed together or are recoverable.

## 20. Failure Handling

The failure policy is set per task:

| Policy | Effect of a FAILED task |
|---|---|
| fail_workflow (default) | Escalate to a human; unless a replacement is chosen, cancel unfinished tasks and the workflow becomes FAILED |
| replan | Workflow returns to PLANNING to create a replacement task |
| continue | Only for optional tasks; the workflow proceeds and reports the failure |

**Escalation.** A human is notified of every task that becomes `FAILED` after persistent failures or a non-recoverable error. The failed task stays terminal.

Under the default policy:

1. Tasks that depend on the failed task stay `BLOCKED` while a decision is pending; other independent tasks may continue.
2. The workflow moves to `WAITING` when no other task can progress.
3. The human chooses to **replace** the task (workflow returns to `PLANNING`; see section 12) or to **fail** the workflow.
4. If no decision arrives within a configurable time, the workflow becomes `FAILED`.

If the decision time runs out while the workflow is `PAUSED`, it takes effect after resume: the workflow goes to `WAITING` and then to `FAILED`.

A workflow cannot become `COMPLETED` while an escalation on a required task is unresolved.

A workflow can become `COMPLETED` only when:

- All required tasks are `COMPLETED`, or replaced by a task chain that ends in a `COMPLETED` task, and final checks pass.
- Every optional task is in a terminal state.

An optional task failure is recorded, does not by itself make the workflow `FAILED`, and is listed in the final result. A required task cannot use the `continue` policy.

## 21. Logging & Audit

Every transition and rejected transition records workflow ID, previous state, requested state, trigger, actor, timestamp, and reason. Task-transition events additionally record task ID and the active attempt ID when an execution attempt exists; before the first attempt is created, task-event `attempt_id` is null. Workflow-level events do not carry task or attempt identifiers. The concrete discriminated event shapes and this scoping rule are documented in [ADR-003 Audit Event Clarification](ADR-003-audit-event-clarification.md). Secrets are never logged.

# E. Implementation & Governance

## 22. Implementation Plan

1. State enums and transition tables.
2. State Manager with validation and record versions.
3. Persistence, outbox, audit log, and recovery.
4. Scheduler and dependency handling.
5. Retry, timeout, pause, and cancellation.
6. Approval integration (after ADR-006).

## 23. Testing & Acceptance Criteria

| Test | Expected result |
|---|---|
| Every unlisted transition | Rejected |
| Task with incomplete dependency | Not executed |
| Retry | New attempt_id |
| Result from old attempt | State unchanged |
| Protected operation without approval | Not executed |
| Cancelled workflow | No new assignments |
| Concurrent updates to one record | No lost update |
| Restart during execution | State recovered |
| Crash after ASSIGNED, before dispatch | Message sent after restart, processed once |
| Pause from RUNNING, then resume | Returns to RUNNING |
| Optional task fails, required tasks pass | COMPLETED, failure reported |
| Required task unfinished | Workflow cannot become COMPLETED |
| Rejected task replaced, replacement completes | Workflow can become COMPLETED |
| Replacement requests the rejected operation again | Rejected |
| Replacement contains a protected operation | New approval required |
| Retry limit reached, default policy | Human notified; dependents stay BLOCKED |
| No escalation decision in time | Workflow FAILED |
| Partial result | Task not COMPLETED |
| Blocked progress | Task stays RUNNING until resolved or timed out |

The ADR is ready for acceptance when the states and transitions are reviewed, it is consistent with ADR-001 and ADR-002, and the failure and approval policies are agreed.

## 24. Decision Status & References

**Status:** Accepted  
**Review Status:** Approved  
**Implementation Status:** Partially started (state names and record models in COMP-001; transitions and persistence are not built)

References: System Architecture, ADR-001, ADR-002, ADR-005 (planned), [ADR-006](ADR-006-human-control-and-approval-model.md) (Proposed).

Approved by the project owner on 2026-12-29. The review was assisted by Claude, which also wrote much of the content, so it was not an independent review.
