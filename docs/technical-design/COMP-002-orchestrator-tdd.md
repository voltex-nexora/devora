# COMP-002 Technical Design: Orchestrator

**Document ID:** VD-TDD-COMP-002  
**Status:** Draft  
**Review Status:** Pending independent design review  
**Implementation Status:** Not Started  
**Depends on:** ADR-001, ADR-002, ADR-003, COMP-001, COMP-005, COMP-006

## 1. Purpose and baseline

COMP-002 is the central workflow control plane. It accepts workflow requests, coordinates planning and task creation, schedules eligible tasks, processes agent events, applies retry and failure policy, coordinates approvals, and recovers unfinished workflows.

This design is based on the repository main branch at commit 46845cb9d8b8ffee25ef7f75018ab9edc60dfc10 (including the merged COMP-005 approval replay API). The repository currently contains COMP-001 contracts, COMP-005 State Manager, and COMP-006 Communication Layer; COMP-002 source and TDD do not yet exist.

Verified existing contracts:
- Public Orchestrator Protocol: submit, get_workflow, list_tasks, pause, resume, cancel, decide_approval, resolve_escalation.
- Storage and UnitOfWork Protocols are owned by COMP-001 and implemented by COMP-005.
- COMP-005 is the only writer of workflow/task state; transitions accept expected_version, optional outbox messages, and processed_message_id. StateManager.get_approval reads persisted approval records; record_approval_decision returns an exact replay and rejects conflicting decisions.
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
1. Enforce the v0.1 deployment precondition that exactly one orchestrator process owns a database. The current COMP-001/COMP-005 contracts and SQLite schema expose no runtime-lease primitive; COMP-002 MUST NOT claim an implemented lease. Deployment startup must be serialized by the process supervisor/operator, and a second process against the same database is unsupported. A future durable lease with owner token, heartbeat, expiry, fencing generation and stale-owner takeover is a production blocker before multi-process operation.
2. Load unfinished workflows, tasks and approvals through COMP-005.
3. Call CommunicationLayer.recover_pending() while the global outbox-dispatch gate and scheduler/admission gate remain closed. This restores held messages, revalidates active attempts and resumes gap timers. Inbox callbacks MAY run and commit their own state transitions/outbox additions, but no callback or background worker may dispatch any outbox entry during this phase.
4. Re-read durable state after recovery callbacks.
5. Reconcile ASSIGNED, ACCEPTED, RUNNING and VALIDATING attempts with the agent/execution inspector. Keep confirmed active attempts; process confirmed results through normal inbox idempotency; do not blindly retry unknown side-effect outcomes.
6. Rebuild resource admission and active-attempt accounting from durable records before dispatch. Conflicting reconstructed leases block all conflicting assignments and enter an operator-visible RECOVERY_BLOCKED condition; expose diagnostics identifying task/resource IDs (not payloads), and provide a controlled operator procedure to inspect/reconcile or cancel stale attempts. Never auto-clear a conflict or dispatch around it.
7. Reconcile every active attempt's resource reservation before opening the global dispatch gate. If any required reservation cannot be established, keep dispatch gated for the affected admission domain and leave its assignments pending/blocked. Only after all reservations needed for safe dispatch are reconstructed and the admission gate is opened may COMP-006 dispatch pending outbox messages and the scheduler/event loops start. Recovery callbacks may append outbox entries; those entries remain undispatched until this point.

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

Starting an attempt (admission-before-dispatch):
1. Confirm task READY, workflow RUNNING, dependencies completed, capacity available, resources conflict-free and agent eligible.
2. Acquire an in-process provisional resource/capacity reservation under the scheduler lock; no other task can pass admission for the same resource.
3. Generate fresh attempt_id and unique message_id; construct TaskAssignment.
4. Call COMP-005 transition_task to ASSIGNED with expected_version, attempt_id, agent_id and outbox=(assignment,).
5. If the transaction fails, release the provisional reservation. If it commits, promote the reservation to active before allowing dispatch_pending to run.
6. Only after promotion, allow COMP-006 to dispatch committed outbox entries.

The scheduler and dispatcher share a startup/admission gate. No independent background dispatcher may run between the durable ASSIGNED commit and reservation promotion. A process crash in that interval prevents dispatch; restart reconstructs the reservation before replaying the outbox.

Keep ASSIGNED and ACCEPTED distinct. A positive task_ack moves ASSIGNED to ACCEPTED; execution start moves ACCEPTED to RUNNING. Rejection is a failure event.

Retry is allowed only when error is recoverable, retry_count is below max_retries, workflow permits execution, old attempt is no longer active, side effects are inspected or known idempotent, and required approval can be obtained again.

Retry algorithm:
1. Validate current task and attempt; stale results are ignored.
2. Inspect prior side effects if execution may have started.
3. Transition to RETRY_PENDING; COMP-005 increments retry_count.
4. On a later scheduler tick transition RETRY_PENDING to READY.
5. Generate a new attempt_id only during the subsequent READY to ASSIGNED transition.
6. If retry is exhausted or unsafe, transition to FAILED and apply failure_policy/escalation.

Do not recursively retry in the same callback. v0.1 uses a bounded scheduler pass: each task is evaluated at most once per pass, each pass has a configured internal work budget, and the loop yields between passes. RETRY_PENDING is durable and is re-evaluated after every startup recovery and on each scheduler pass; it is not dependent on an in-memory sleep. The scheduler MUST NOT spin continuously when no work is eligible; it waits for a state-change signal or a bounded idle poll whose interval is supplied by runtime configuration. This is a fixed minimum delay, not exponential backoff. Durable exponential backoff remains deferred until retry timestamps and delayed-work persistence exist; production rate-limiting across restart is therefore an explicit limitation.

Timeout ownership is deliberately split. COMP-006 owns and restores only acknowledgement and execution timers, and reports them through the existing OrchestratorInbox.on_timeout(assignment, kind) contract. COMP-006 does not currently expose validation, approval-expiry or escalation timer callbacks. COMP-002 owns policy for those deadlines, but the current COMP-005 persistence contract has no durable deadline/timer record. Therefore v0.1 MUST NOT promise restart-safe automatic firing for validation or escalation deadlines. They are checked on startup and scheduler passes using persisted timestamps only where the owning record actually contains one; otherwise the task is held for operator review. An approved decision's persisted expires_at is checked synchronously by COMP-005's approval guard; an expired approval cannot release the task. A still-pending request times out at approval.created_at + Settings.approval_timeout_seconds (the request's created_at is persisted). On startup and scheduler passes, an overdue pending request MUST transition WAITING_APPROVAL → CANCELLED with an auditable timeout reason, then apply ADR-003 section 17 rejection policy (PLANNING for replanning; CANCELLED if no acceptable alternative). This approval timeout is distinct from the validation/escalation deadlines, which lack persisted deadline records. A timeout/restart test is required. Re-read state and attempt before acting on any timeout. Late timeout for terminal/stale attempt is a no-op.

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

ResourceLockManager is an in-process derived admission index, not durable authority. Acquire a provisional reservation before the ASSIGNED transition and promote it immediately after commit while holding the scheduler/dispatcher admission gate. Dispatch cannot run until promotion succeeds. If the transition fails, release the provisional reservation. On recovery, rebuild reservations from durable active task records before dispatch; conflicting reconstructed leases block affected tasks and enter RECOVERY_BLOCKED with safe operator diagnostics and an explicit reconcile/cancel procedure. Never auto-clear a conflict. Release idempotently only after attempt state is durably reconciled. Approval-waiting work releases execution capacity; revalidate and reacquire before resuming protected execution.

SQLite task state and in-memory locks cannot be committed atomically. Therefore v0.1 supports one orchestrator process per database only, enforced as a deployment precondition; the current repository has no runtime lease API and no lease is claimed. Multi-process use requires durable leases and fencing tokens in a future ADR.

Count ASSIGNED, ACCEPTED, RUNNING and VALIDATING as active attempts. A timeout alone does not release capacity.

## 11. Approval coordination

ADR-006 is Proposed. Until accepted and COMP-009 implements authenticated approval, fail closed for protected operations. Protected categories include at least file deletion, push to main, deployment, secret access, dependency installation, destructive repository changes, sensitive configuration changes and consequential external operations.

Approval must bind workflow_id, task_id, attempt_id, operation, target, requester and expiry. Agent claims are not proof of approval. Recheck active attempt, binding, expiry and revocation immediately before execution. Retry/replacement requires fresh approval. If policy or approval service is unavailable or ambiguous, deny.

When approval is requested before assignment, COMP-005 transition_task(READY → WAITING_APPROVAL) creates the attempt and saves the pending ApprovalRecord atomically. While approval is pending, the protected operation and dependent step must not execute. COMP-002 never leaves WAITING_APPROVAL without COMP-005's matching approved decision guard.

Decision protocol and crash recovery:
1. COMP-009 authenticates the human and returns a decision bound to approval_id; COMP-002 rejects untrusted agent-supplied decisions.
2. Read the persisted record with StateManager.get_approval(approval_id). Verify its workflow/task/attempt binding. If no decision is stored, call StateManager.record_approval_decision(decision). If the exact same decision is already stored, treat it as an idempotent replay and continue; if a different decision is stored, reject the conflict. The StateManager returns the persisted ApprovalRecord for an exact replay.
3. Reload task, workflow and approval. Verify task is still WAITING_APPROVAL, attempt_id and request binding match, and the decision has not expired.
4. For approval, call transition_task to the state determined by the pre-approval history (ASSIGNED if approval preceded assignment, RUNNING if requested during execution), with expected_version and approval_id. For rejection, call transition_task(WAITING_APPROVAL → CANCELLED) with expected_version and the rejection reason; do not attempt ASSIGNED/RUNNING. Then apply ADR-003 section 17 exactly: return the workflow to PLANNING so the Planner can propose a replacement; if no acceptable alternative exists, transition the workflow to CANCELLED. Do not substitute FAILED for rejection unless a separately accepted ADR changes this policy.
5. If the process crashes after step 2 and before step 4, startup recovery scans pending WAITING_APPROVAL tasks and decided ApprovalRecords, then resumes step 3–4. Replaying step 2 with the same decision is treated as already recorded; no second human decision is accepted. If task version/attempt changed, leave the decision audited and do not apply it to a different attempt; escalate for reconciliation.

The decision write and task transition are separate StateManager transactions; the API does not claim they are atomic. If the process crashes after the decision is persisted but before the task transition, recovery calls get_approval(approval_id), verifies the persisted binding and decision, then resumes the guarded task transition without requiring a second human decision or rewriting the decision. If the decision is absent, recovery waits for the decision; if it conflicts with the incoming replay or the task/attempt binding has changed, recovery leaves protected execution blocked and surfaces APPROVAL_RECOVERY_BLOCKED for reconciliation. COMP-002 MUST NOT open a UnitOfWork or access storage directly.

The exact protected-operation taxonomy, risk levels, authentication and revocation contract remain owned by ADR-006/COMP-009 and are not invented here.

## 12. Inbox and sequence-gap handling

All messages reaching inbox have passed COMP-006 validation, but COMP-002 still checks current task/workflow/attempt correlation.

- TaskAck: accepted -> ACCEPTED; rejected -> failure policy.
- TaskProgress: do not mutate workflow/task state. Emit a sanitized progress telemetry event carrying message_id and correlation fields; never log raw payloads. COMP-002 MUST NOT claim durable progress storage through COMP-005 because no such public operation exists. Until COMP-010 defines a message_id-idempotent sink, progress telemetry is best-effort and duplicate events are possible if the process crashes after inbox return but before COMP-006 marks the message processed. A blocked progress event triggers the approval/escalation policy but does not itself change task state.
- TaskResult: only the active attempt is accepted. Both `completed` and `partial` results enter VALIDATING; neither may transition directly to COMPLETED. Invoke COMP-008 when available. Until then, only explicitly documented structural checks may pass a result.
- TaskError: classify recoverability and route through retry policy.
- ApprovalRequestMessage: verify request/task/attempt binding and route to the approval gate; never trust the request as an approval decision.
- The only message types that COMP-006 can deliver from an agent to this inbox are TaskAck, TaskProgress, TaskResult, TaskError and ApprovalRequestMessage. The message schema marks TaskCancel, ApprovalResponseMessage and ProtocolError as Orchestrator-to-agent messages; they are outbound and MUST NOT be treated as inbound inbox cases. COMP-006 rejects directionally invalid messages before inbox delivery.
- Any future/unknown message discriminator: COMP-006 schema validation must reject it before inbox delivery; if it nevertheless reaches the inbox, fail closed, log only safe metadata and do not mutate state.

Message handling is serialized per attempt by COMP-006. State-changing message IDs are passed to the same COMP-005 transition call. For non-state-changing messages, the exact COMP-006 order is: (1) await inbox.receive(message); (2) only after it returns successfully, call unit.mark_processed(message.message_id). COMP-002 MUST NOT write the processed-message table directly. The return from receive therefore does NOT mean COMP-006 has marked the ID. If the process crashes between steps 1 and 2, the message may be delivered again; COMP-002's non-state-changing handling (including progress recording/telemetry) MUST be idempotent under that redelivery. If receive raises, COMP-006 does not mark the ID and redelivery is expected.

For state-changing messages, pass processed_message_id to the same COMP-005 transition so state and deduplication commit atomically. For non-state-changing messages, COMP-006 owns the post-return processed-ID mark; no claim is made that this mark is durable before receive returns.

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
- cancel: before calling transition_workflow(CANCELLED), build one TaskCancel message for each active ASSIGNED/ACCEPTED/RUNNING/VALIDATING attempt and pass the complete set through that call's outbox argument. COMP-005 atomically changes workflow state, cancels unfinished task records and persists all supplied outbox messages in one UnitOfWork. This is mandatory, not “where possible”. If message construction fails, do not commit cancellation; if the outbox transaction fails, neither cancellation nor messages commit. Ignore late results after durable cancellation.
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
| T-022 | Completed/partial result | Both enter VALIDATING; neither transitions directly to COMPLETED |
| T-023 | Late timeout | Stale/terminal attempt unchanged |
| T-024 | Ack and execution timeout | Current attempt policy only; inspect effects |
| T-025 | Filled sequence gap | Ordered processing resumes |
| T-026 | Unresolved sequence gap | No sequence skip; retry/escalate safely |
| T-027 | Approval before assignment | No assignment before matching approval |
| T-028 | Approval during execution | Protected step held |
| T-029 | Expired/rejected approval | Protected operation never executes; rejected/expired task is cancelled and ADR-003 workflow policy is applied |
| T-030 | Wrong binding/replay | Decision rejected |
| T-031 | Approval service unavailable | Fail closed |
| T-032 | Pause/resume | No new work while paused; resume guards checked |
| T-033 | Cancel | Active cancellation requested; late results ignored |
| T-034 | Failed required dependency | Dependents BLOCKED during escalation |
| T-035 | Replacement | Dependents rewired; unblock after replacement complete |
| T-036 | Optional continue | Workflow may complete and reports failure |
| T-037 | Required continue | Rejected |
| T-038 | Concurrent version conflict | Decision recomputed; no duplicate outbox |
| T-039 | Resource reservation reconstruction conflict | Recovery fails closed for conflicting admission domains |
| T-040 | Untrusted/malformed result | Cannot advance task state |
| T-041 | Log redaction | No payload/credential leakage |
| T-042 | Persistence failure injection | No state/message split-brain |
| T-043 | SQLite reopen | Outbox, processed IDs, tasks and approvals preserved |
| T-044 | Deployment singleton policy | Deployment configuration starts only one orchestrator process per database; application-level lease enforcement is not claimed |
| T-045 | Second orchestrator process targets the same database | Unsupported in v0.1; deployment singleton precondition prevents startup |
| T-046 | Cancel with active attempts | Every active attempt has TaskCancel in same transition_workflow outbox transaction |
| T-047 | Cancel outbox transaction failure | Workflow/task cancellation and cancel messages all roll back |
| T-048 | Validation/escalation timer restart | No false claim of durable timer; task is held/reconciled if deadline cannot be reconstructed |
| T-049 | Approval decision crash window | Recovery reads the persisted ApprovalRecord; exact decision replay resumes the guarded task transition, absent decision waits, conflicting decision/binding blocks protected execution |
| T-050 | Approval rejection | WAITING_APPROVAL task becomes CANCELLED; workflow follows explicit ADR-003 policy |
| T-051 | Approval stale attempt/version | Decision is not applied to a replacement or changed attempt |
| T-052 | Resource reservation before dispatch | No assignment dispatch occurs before reservation promotion |
| T-053 | Resource conflict recovery | Conflicting active attempts block dispatch and expose operator reconciliation path |
| T-054 | Retry scheduler fairness | Each task evaluated once per pass; bounded pass yields; no busy spin |
| T-055 | RETRY_PENDING restart | Durable retry-pending task is re-evaluated after recovery |
| T-056 | Crash after inbox return before processed mark | No workflow/task state corruption; redelivery may duplicate best-effort progress telemetry until COMP-010 sink deduplication exists; COMP-006 marks only after receive returns |
| T-057 | Unknown message kind | Rejected before state mutation |
| T-058 | Pending approval timeout across restart | Deadline reconstructed from ApprovalRecord.created_at + approval_timeout_seconds; overdue task is cancelled once and workflow follows ADR-003 rejection policy |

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
| ORCH-DEC-008 | No runtime lease is claimed in v0.1 | Single-process-per-database is a deployment precondition; durable lease is future work |
| ORCH-DEC-009 | Cancellation notifications are transactionally mandatory | TaskCancel messages are included in transition_workflow outbox |
| ORCH-DEC-010 | COMP-006 owns non-state-changing processed IDs | COMP-002 does not access storage directly |

## 18. Open decisions and blockers

| ID | Question | Owner / resolution |
|---|---|---|
| ORCH-OPEN-001 | Agent selection/availability API | COMP-003 TDD |
| ORCH-OPEN-002 | Planning/task creation API and COMP-004 overlap | COMP-004 TDD |
| ORCH-OPEN-003 | Side-effect inspection and idempotency after timeout | COMP-007 TDD; required before automatic retry |
| ORCH-OPEN-004 | Semantic verification and evidence contract | COMP-008 TDD; structural-only until available |
| ORCH-OPEN-005 | Approval authentication, revocation and policy | ADR-006 acceptance and COMP-009 TDD |
| ORCH-OPEN-006 | Runtime lease/stale-owner recovery | Specify and test before multi-process or multi-instance production operation; not a v0.1 single-process prerequisite |
| ORCH-OPEN-007 | Durable retry backoff | Future persisted delayed-work contract |
| ORCH-OPEN-008 | Multi-process resource locks | Future ADR with leases/fencing |
| ORCH-OPEN-009 | Non-state-changing processed-ID ordering | COMP-006 marks after inbox return; a crash in between can redeliver, so duplicate progress telemetry is explicitly allowed until ORCH-OPEN-013 is resolved |
| ORCH-OPEN-010 | Durable validation/escalation deadlines | Add persisted deadline contract before restart-safe automatic timers |
| ORCH-OPEN-011 | Durable single-process runtime lease | Required before multi-process support; v0.1 uses deployment-enforced singleton |
| ORCH-OPEN-012 | Approval decision read/idempotency contract | Resolved by COMP-005 StateManager.get_approval and exact-decision idempotent replay; conflicting decisions are rejected |
| ORCH-OPEN-013 | Durable progress telemetry/deduplication | COMP-010 must define a sanitized message_id-idempotent sink; until then progress is best-effort and duplicate telemetry is possible |

## 19. Implementation sequence

1. Resolve COMP-003/004/007/009 adapter contracts and failure semantics; enforce the single-process-per-database deployment precondition. Runtime lease/fencing is deferred until multi-process support. COMP-005 approval decision read/idempotency is implemented.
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
