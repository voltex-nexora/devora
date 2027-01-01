# COMP-002 Technical Design: Orchestrator

**Document ID:** VD-TDD-COMP-002  
**Status:** Draft  
**Review Status:** Pending independent design review  
**Implementation Status:** Not Started  
**Depends on:** ADR-001, ADR-002, ADR-003, COMP-001, COMP-005, COMP-006

## 1. Purpose and baseline

COMP-002 is the central workflow control plane. It accepts workflow requests, coordinates planning and task creation, schedules eligible tasks, processes agent events, applies retry and failure policy, coordinates approvals, and recovers unfinished workflows.

This design is based on the repository main branch at commit 2cda724d96a59647063960ce0df3ef1b4d34be53. The repository currently contains COMP-001 contracts, COMP-005 State Manager, and COMP-006 Communication Layer; COMP-002 source and TDD do not yet exist.

Verified existing contracts:
- Public Orchestrator Protocol: submit, get_workflow, list_tasks, pause, resume, cancel, decide_approval, resolve_escalation.
- Storage and UnitOfWork Protocols are owned by COMP-001 and implemented by COMP-005.
- COMP-005 is the only writer of workflow/task state; transitions accept expected_version, optional outbox messages, and processed_message_id.
- COMP-006 implements OrchestratorInbox callbacks: receive, on_timeout, on_agent_failure, on_sequence_gap.
- Settings already provides max_concurrent_tasks (default 4), max_retries (default 3), acknowledgement/execution/validation/approval/escalation/sequence-gap timeouts.
- Task resources are normalized file, branch, env, or config ResourceRef values.
- ADR-006 is Proposed, not accepted.

## 2. Scope and ownership

### In scope
- Workflow lifecycle coordination.
- Task graph validation, dependency readiness, replacement and failure-policy decisions.
- Priority-aware scheduling and agent selection through COMP-003.
- Concurrency and resource-conflict admission.
- Attempt lifecycle, retry decisions, timeout handling.
- OrchestratorInbox implementation and event routing.
- Startup recovery barrier.
- Approval coordination with COMP-009.
- Completion, escalation, pause, resume, cancellation and reporting.

### Out of scope
- State persistence, transition guards, audit and outbox storage: COMP-005.
- Message schema, sender validation, ordering, transport and delivery: COMP-006.
- Agent registry/capabilities: COMP-003.
- Planning/decomposition itself: Planner Agent and COMP-004.
- Tool execution and isolation: COMP-007 / ADR-005.
- Semantic artifact verification: COMP-008.
- Human authentication and approval presentation: COMP-009.
- Telemetry storage/export: COMP-010.

| Concern | Owner | COMP-002 responsibility |
|---|---|---|
| Durable state and legal transitions | COMP-005 | Request transitions with expected versions |
| Agent transport and validation | COMP-006 | Dispatch committed outbox; implement inbox |
| Agent capability/availability | COMP-003 | Query eligible candidates |
| Planning and task creation | COMP-004 / Planner | Coordinate and validate task graph |
| Tool authorization/execution | COMP-007 | Supply task-scoped intent; no ambient authority |
| Result verification | COMP-008 | Invoke verifier; structural checks only until available |
| Approval identity/policy | COMP-009 / ADR-006 | Enforce deny-by-default gate |
| Logs and metrics | COMP-010 | Emit sanitized structured events |

## 3. Package layout

    src/voltex_devora/orchestrator/
    ├── __init__.py
    ├── service.py
    ├── inbox.py
    ├── controller.py
    ├── scheduler.py
    ├── dependencies.py
    ├── attempts.py
    ├── recovery.py
    ├── resources.py
    ├── approvals.py
    ├── policies.py
    └── errors.py

These are logical modules in one process, not separate services. Keep dependencies one-way and inject collaborators; avoid global mutable state.

## 4. Public interfaces

The service MUST satisfy the existing runtime-checkable COMP-001 Orchestrator Protocol without modifying it:

    async def submit(request: str, *, actor: str) -> Workflow
    async def get_workflow(workflow_id: str) -> Workflow
    async def list_tasks(workflow_id: str) -> tuple[Task, ...]
    async def pause(workflow_id: str, *, actor: str) -> Workflow
    async def resume(workflow_id: str, *, actor: str) -> Workflow
    async def cancel(workflow_id: str, *, actor: str) -> Workflow
    async def decide_approval(decision: ApprovalDecision) -> ApprovalRecord
    async def resolve_escalation(workflow_id: str, task_id: str,
        *, action: Literal["replace", "fail"], actor: str) -> Workflow

Unknown IDs propagate NotFoundError; optimistic races propagate ConcurrencyConflictError; invalid user actions raise typed component errors. Callers authenticate actor before invoking the facade.

COMP-002 implements the exact COMP-006 inbox contract:

    async def receive(message: Message) -> None
    async def on_timeout(assignment: TaskAssignment,
        kind: Literal["acknowledgement", "execution"]) -> None
    async def on_agent_failure(assignment: TaskAssignment) -> None
    async def on_sequence_gap(workflow_id: str, task_id: str,
        attempt_id: str, missing: int) -> None

Returning from receive means the message is durably handled or an idempotent duplicate. Do not swallow an exception when a required state transition has not committed.

Internal injected adapters are required for Planner, AgentSelector, Verifier, ApprovalPolicy, ExecutionInspector, Clock and IdFactory. Their concrete Protocols must be finalized against COMP-003/004/007/008/009 TDDs before implementation; do not silently expand existing public interfaces.

## 5. Invariants

| ID | Invariant |
|---|---|
| ORCH-INV-001 | COMP-002 changes durable state only through COMP-005 |
| ORCH-INV-002 | A state change requiring an outgoing message passes it to the same COMP-005 transition call |
| ORCH-INV-003 | COMP-002 never opens its own UnitOfWork or transaction |
| ORCH-INV-004 | Only the active attempt_id can affect current task state |
| ORCH-INV-005 | Dispatch requires RUNNING workflow, READY task, completed dependencies, eligible agent, capacity and no resource conflict |
| ORCH-INV-006 | Protected work cannot execute without matching, unexpired approval |
| ORCH-INV-007 | Workflow cannot complete with unresolved required work or escalation |
| ORCH-INV-008 | Pause prevents new assignment; cancel prevents new work and requests safe cancellation |
| ORCH-INV-009 | Recovery completes before ordinary dispatch or scheduling |
| ORCH-INV-010 | Timeout is not proof that side effects did or did not occur |
| ORCH-INV-011 | Retry uses a fresh attempt ID and requires safe side-effect reconciliation |
| ORCH-INV-012 | Capacity/resource leases are released idempotently after durable reconciliation |

## 6. Transactional state and outbox

COMP-005 is the sole state writer and atomically persists transition, audit event, processed message ID (when supplied), and outgoing outbox messages.

For every state change requiring a message, COMP-002 constructs the message and passes it via outbox= to the same transition call. Examples: READY to ASSIGNED with task_assignment; cancellation with task_cancel; approval response where protocol requires it.

COMP-002 MUST NOT send directly through AgentChannel. COMP-006 dispatches committed outbox entries. Delivery is at least once, so message IDs and attempt IDs must remain stable across redelivery.

On ConcurrencyConflictError, reload current records and recompute the decision. Never replay stale state or a stale outbox payload. Bound optimistic retries; after exhaustion, defer to the next scheduler tick.

For state-changing incoming messages, pass processed_message_id into the COMP-005 transition. Deduplication and state change must commit together.

## 7. Recovery and crash semantics

Startup is a barrier: no normal outbox dispatch or scheduler loop starts until recovery succeeds.

Required order:
1. Acquire a single-process runtime lease for the database; fail startup if another live orchestrator owns it.
2. Load unfinished workflows, tasks and approvals through COMP-005.
3. Call CommunicationLayer.recover_pending() before ordinary dispatch. This restores held messages, revalidates active attempts and resumes gap timers. Inbox callbacks may run, but scheduling remains gated.
4. Re-read durable state after recovery callbacks.
5. Reconcile ASSIGNED, ACCEPTED, RUNNING and VALIDATING attempts with the agent/execution inspector. Keep confirmed active attempts; process confirmed results through normal inbox idempotency; do not blindly retry unknown side-effect outcomes.
6. Rebuild resource leases and active-attempt accounting from durable records. Conflicting reconstructed leases fail recovery closed.
7. Dispatch pending outbox messages and start scheduler/event loops.

Crash matrix:
- Before transaction commit: neither state transition nor outbox message exists.
- After commit, before send: pending outbox is dispatched after restart.
- After send, before mark_dispatched: same message_id may be sent again; receiver must deduplicate.
- After side effect, before result persistence: inspect side effects; never assume retry is safe.
- During inbox transition: rollback leaves message unprocessed for redelivery.
- After transition and processed ID commit: redelivery is a no-op.

Recovery is idempotent. If side-effect outcome is unknown, hold/escalate rather than automatically rerun.

## 8. Attempt lifecycle and retries

COMP-002 is the sole attempt_id generator. IDs are opaque, unique, non-empty values from an injected IdFactory.

Starting an attempt:
1. Confirm task READY, workflow RUNNING, dependencies completed, capacity available, resources conflict-free and agent eligible.
2. Generate fresh attempt_id and unique message_id.
3. Construct TaskAssignment.
4. Call COMP-005 transition_task to ASSIGNED with expected_version, attempt_id, agent_id and outbox=(assignment,).
5. Reserve in-process capacity after successful transition; recovery reconstructs it if a crash occurs before reservation.
6. Ask COMP-006 to dispatch committed outbox entries.

Keep ASSIGNED and ACCEPTED distinct. A positive task_ack moves ASSIGNED to ACCEPTED; execution start moves ACCEPTED to RUNNING. Rejection is a failure event.

Retry is allowed only when error is recoverable, retry_count is below max_retries, workflow permits execution, old attempt is no longer active, side effects are inspected or known idempotent, and required approval can be obtained again.

Retry algorithm:
1. Validate current task and attempt; stale results are ignored.
2. Inspect prior side effects if execution may have started.
3. Transition to RETRY_PENDING; COMP-005 increments retry_count.
4. On a later scheduler tick transition RETRY_PENDING to READY.
5. Generate a new attempt_id only during the subsequent READY to ASSIGNED transition.
6. If retry is exhausted or unsafe, transition to FAILED and apply failure_policy/escalation.

Do not recursively retry in the same callback. v0.1 uses a later scheduler tick, not a tight loop. Durable exponential backoff is deferred until retry timestamps and delayed-work persistence exist; in-memory sleeps are not restart-safe.

Timeouts: acknowledgement applies to ASSIGNED; execution to RUNNING; validation to VALIDATING; approval expiry is deny/cancel under ADR-003; sequence-gap callback is handled below. Re-read state and attempt before acting on any timeout. Late timeout for terminal/stale attempt is a no-op.

## 9. Dependencies and failure policy

COMP-005's persisted task graph is source of truth. Validate unknown dependencies and cycles before task creation; COMP-005 independently checks cycles. A task is eligible only when all dependencies are COMPLETED.

Failure policies:
- fail_workflow: dependents stay BLOCKED during escalation; independent tasks may continue. Human fail fails workflow; replace uses COMP-005 replace_task and rewires dependents.
- replan: return to PLANNING and obtain a replacement plan.
- continue: allowed only for optional tasks; report failure but allow workflow progress.
A required task cannot use continue. Do not maintain a second durable dependency graph; caches are disposable and rebuilt from tasks.

## 10. Scheduling, concurrency and resources

Candidate order: READY and dependency-complete tasks; HIGH before NORMAL before LOW; FIFO for equal priority, with task_id as deterministic tie-break if creation time is unavailable.

Do not schedule when workflow is PAUSED, WAITING, FINALIZING or terminal. A RUNNING workflow may continue independent tasks while another task is blocked/escalated.

Use existing Settings.max_concurrent_tasks (default 4, range 1–64); do not introduce a duplicate concurrency_limit setting.

Task ResourceRef kinds are file, branch, env and config. Exact matching resource strings conflict exclusively in v0.1 because current models do not express read/write modes.

ResourceLockManager is an in-process derived admission index, not durable authority. Rebuild leases from active durable task records on recovery. Release idempotently only after attempt state is reconciled. Approval-waiting work releases execution capacity; revalidate and reacquire before resuming protected execution.

SQLite task state and in-memory locks cannot be committed atomically. Therefore v0.1 supports one orchestrator process per database only. A runtime lease prevents concurrent owners. Multi-process use requires durable leases and fencing tokens in a future ADR.

Count ASSIGNED, ACCEPTED, RUNNING and VALIDATING as active attempts. A timeout alone does not release capacity.

## 11. Approval coordination

ADR-006 is Proposed. Until accepted and COMP-009 implements authenticated approval, fail closed for protected operations. Protected categories include at least file deletion, push to main, deployment, secret access, dependency installation, destructive repository changes, sensitive configuration changes and consequential external operations.

Approval must bind workflow_id, task_id, attempt_id, operation, target, requester and expiry. Agent claims are not proof of approval. Recheck active attempt, binding, expiry and revocation immediately before execution. Retry/replacement requires fresh approval. If policy or approval service is unavailable or ambiguous, deny.

When approval is requested before assignment, create the attempt ID first and bind the later assignment to it. While approval is pending, the protected operation and dependent step must not execute. COMP-002 never leaves WAITING_APPROVAL without COMP-005's matching approved decision guard.

The exact protected-operation taxonomy, risk levels, authentication and revocation contract remain owned by ADR-006/COMP-009 and are not invented here.

## 12. Inbox and sequence-gap handling

All messages reaching inbox have passed COMP-006 validation, but COMP-002 still checks current task/workflow/attempt correlation.

- TaskAck: accepted -> ACCEPTED; rejected -> failure policy.
- TaskProgress: record sanitized progress; blocked progress does not change state by itself.
- TaskResult: only active attempt accepted; partial -> VALIDATING, never directly COMPLETED; invoke COMP-008 when available. Until then, label checks as structural only.
- TaskError: classify recoverability and route through retry policy.
- ApprovalRequestMessage: verify binding and route to approval gate; never trust payload as approval.
- ProtocolError: record and handle by error class; authorization/schema failures are not blindly retried.

For state-changing messages, pass processed_message_id to COMP-005. Non-state-changing progress deduplication must follow the existing COMP-006/COMP-005 processed-message contract and be durable before receive returns.

on_sequence_gap:
1. Reload task/workflow and compare active attempt.
2. Ignore terminal or stale attempt gaps.
3. Record missing sequence and trace context.
4. Never synthesize missing result or skip the sequence.
5. Allow COMP-006 recovery to deliver a filled gap.
6. If unresolved, inspect side effects and apply safe retry or failure/escalation policy using expected_version.
A gap is not by itself proof of agent failure.

## 13. Workflow lifecycle

- submit: create workflow, enter PLANNING, obtain and validate plan, create tasks, then move to READY/RUNNING per ADR-003.
- pause: transition to PAUSED; stop new assignments; accept and record results from already running tasks.
- resume: restore persisted resume_state, then recheck dependencies, approvals, escalations and recovery.
- cancel: transition to CANCELLED and include task_cancel messages in the same transaction where possible; COMP-005 cancels unfinished tasks; ignore late results.
- finalize: enter FINALIZING only when task rules permit; run final checks and aggregate; complete only after required checks pass.
- resolve_escalation: replace via COMP-005 replace_task or fail workflow; never revive terminal failed task.

## 14. Security, errors and observability

Treat all agent output, artifacts, progress and recommended actions as untrusted. COMP-006 validates bound sender and assignment; COMP-002 independently checks active task/attempt. Agent-supplied requested_by, approval claims, paths and authorization assertions confer no authority.

Pass task-scoped context and least-privilege capabilities to COMP-007. Never expose credentials or ambient process authority. In-process agents share memory; this design does not protect against hostile code in the same process. ADR-005 isolation is required before treating agents as a security boundary.

Use typed component errors such as PlanningError, SchedulingError, UnsafeRetryError, RecoveryError and ApprovalRequiredError. Shared errors remain in COMP-001; state transition errors remain in COMP-005. Persistence failure is fail-closed; dispatch failure leaves outbox pending.

Emit structured events for workflow/task transitions, assignment, acknowledgement, result, retry, timeout, approval, contention, recovery, escalation and finalization. Include workflow/task/attempt/agent IDs, event, actor, timestamp, state/version, correlation/message ID and reason code. Never log payload bodies, secrets or raw sensitive exception data. COMP-010 owns storage/export.

## 15. Performance and deployment limits

v0.1 is a single-process asyncio orchestrator backed by COMP-005 SQLite. Bound active work by max_concurrent_tasks. Inbox callbacks must be short and must not block the event loop. Recompute eligibility after state changes rather than busy-polling. In-memory caches are disposable.

No distributed scheduler, network transport, horizontal scaling or multi-process coordination is claimed. Future scaling requires durable leases, fencing tokens and a separate architecture decision.

## 16. Test matrix

Use deterministic clock/ID factories, temporary SQLite databases, fake agents and failure injection. Every invariant must have a direct test.

| ID | Scenario | Expected result |
|---|---|---|
| T-001 | Orchestrator Protocol conformance | Runtime Protocol check passes |
| T-002 | Inbox Protocol conformance | All four callbacks implemented |
| T-003 | Successful submit | Valid workflow and tasks persisted |
| T-004 | Planner failure | No fabricated tasks or false READY state |
| T-005 | Dependency cycle/unknown dependency | Rejected; never scheduled |
| T-006 | Dependency incomplete | Task remains BLOCKED |
| T-007 | Priority/FIFO | HIGH first; stable equal-priority order |
| T-008 | Concurrency cap | Active attempts never exceed setting |
| T-009 | Same resource | Conflicting tasks never overlap |
| T-010 | Different resources | Parallel within concurrency cap |
| T-011 | Atomic state/outbox | Crash before commit leaves neither |
| T-012 | Crash after commit before send | Pending outbox dispatched after restart |
| T-013 | Crash after send before mark | Duplicate does not start attempt twice |
| T-014 | Recovery barrier | No dispatch/scheduler before recover_pending |
| T-015 | Recovery twice | Same state and leases; no duplicate attempts |
| T-016 | Active attempt recovery | Confirmed active attempt retained |
| T-017 | Unknown side-effect outcome | No blind retry; hold/escalate |
| T-018 | Stale attempt result | No state mutation |
| T-019 | Duplicate state-changing message | One transition only |
| T-020 | Retry limit | Exhaustion fails/escalates |
| T-021 | Fresh attempt ID | Retry ID differs from all prior IDs |
| T-022 | Partial result | Never directly COMPLETED |
| T-023 | Late timeout | Stale/terminal attempt unchanged |
| T-024 | Ack and execution timeout | Current attempt policy only; inspect effects |
| T-025 | Filled sequence gap | Ordered processing resumes |
| T-026 | Unresolved sequence gap | No sequence skip; retry/escalate safely |
| T-027 | Approval before assignment | No assignment before matching approval |
| T-028 | Approval during execution | Protected step held |
| T-029 | Expired/rejected approval | Protected operation never executes |
| T-030 | Wrong binding/replay | Decision rejected |
| T-031 | Approval service unavailable | Fail closed |
| T-032 | Pause/resume | No new work while paused; resume guards checked |
| T-033 | Cancel | Active cancellation requested; late results ignored |
| T-034 | Failed required dependency | Dependents BLOCKED during escalation |
| T-035 | Replacement | Dependents rewired; unblock after replacement complete |
| T-036 | Optional continue | Workflow may complete and reports failure |
| T-037 | Required continue | Rejected |
| T-038 | Concurrent version conflict | Decision recomputed; no duplicate outbox |
| T-039 | Lease reconstruction conflict | Recovery fails closed |
| T-040 | Untrusted/malformed result | Cannot advance task state |
| T-041 | Log redaction | No payload/credential leakage |
| T-042 | Persistence failure injection | No state/message split-brain |
| T-043 | SQLite reopen | Outbox, processed IDs, tasks and approvals preserved |

Quality gates: Ruff lint/format, strict mypy, pytest on Python 3.12 and 3.13, package build and installed-wheel check. All ORCH-INV invariants require direct coverage.

## 17. Design decisions

| ID | Decision | Rationale / limit |
|---|---|---|
| ORCH-DEC-001 | COMP-002 never opens UnitOfWork | COMP-005 remains sole state writer |
| ORCH-DEC-002 | COMP-002 alone generates attempt IDs | Single ownership |
| ORCH-DEC-003 | Resource leases are derived in-process state | Rebuilt from durable task records; single runtime only |
| ORCH-DEC-004 | Retry occurs on a later scheduler tick | Avoid recursive tight loops; durable backoff deferred |
| ORCH-DEC-005 | Approval is fail-closed until ADR-006/COMP-009 accepted | Proposed policy is not final authorization |
| ORCH-DEC-006 | ASSIGNED and ACCEPTED remain distinct | Matches ADR-003 and ack semantics |
| ORCH-DEC-007 | Existing max_concurrent_tasks is the cap | Default 4; avoids duplicate setting |

## 18. Open decisions and blockers

| ID | Question | Owner / resolution |
|---|---|---|
| ORCH-OPEN-001 | Agent selection/availability API | COMP-003 TDD |
| ORCH-OPEN-002 | Planning/task creation API and COMP-004 overlap | COMP-004 TDD |
| ORCH-OPEN-003 | Side-effect inspection and idempotency after timeout | COMP-007 TDD; required before automatic retry |
| ORCH-OPEN-004 | Semantic verification and evidence contract | COMP-008 TDD; structural-only until available |
| ORCH-OPEN-005 | Approval authentication, revocation and policy | ADR-006 acceptance and COMP-009 TDD |
| ORCH-OPEN-006 | Runtime lease/stale-owner recovery | Specify and test before production startup |
| ORCH-OPEN-007 | Durable retry backoff | Future persisted delayed-work contract |
| ORCH-OPEN-008 | Multi-process resource locks | Future ADR with leases/fencing |
| ORCH-OPEN-009 | Durable progress deduplication path | Confirm COMP-006/COMP-005 contract |

## 19. Implementation sequence

1. Resolve COMP-003/004/007/009 interface blockers and runtime lease design.
2. Implement pure dependency, eligibility, retry, approval and failure-policy functions.
3. Implement resource admission and deterministic scheduler tests.
4. Implement attempt lifecycle and atomic state/outbox transitions.
5. Implement inbox message and timeout handling.
6. Implement recovery barrier and crash-injection tests.
7. Implement public Orchestrator facade and lifecycle commands.
8. Integrate observability and finalization.
9. Run full CI and independent review before Issue #8 can be completed.

Do not begin implementation until blockers affecting safe execution have owners and concrete contracts.

## 20. Status and references

**Design:** Draft for review. **Implementation:** Not started. **Acceptance:** Not approved.

References: README.md; docs/architecture/system-architecture.md; ADR-001, ADR-002, ADR-003 and ADR-003 Audit Event Clarification; ADR-006 (Proposed); COMP-001, COMP-005 and COMP-006 TDDs; core Orchestrator/Storage/UnitOfWork Protocols; communication/contracts.py; state/manager.py; core/configuration/settings.py.

This TDD does not authorize protected operations, multi-process deployment, or Issue #8 closure.
