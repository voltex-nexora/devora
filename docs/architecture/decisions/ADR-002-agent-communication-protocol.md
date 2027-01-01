# VOLTEX DEVORA — ADR-002: Agent Communication Protocol

**ADR ID:** VD-ADR-002  
**Title:** Agent Communication Protocol  
**Project:** VOLTEX DEVORA  
**Organization:** VOLTEX NEXORA  
**Document Version:** 0.3.5-dev  
**Protocol Version:** 0.1  
**Status:** Accepted  
**Review Status:** Approved  
**Decision Type:** Core Architecture  
**Related Documents:**
- `docs/architecture/system-architecture.md`
- `docs/architecture/decisions/ADR-001-orchestrator-design.md`
- `docs/architecture/decisions/ADR-003-workflow-state-lifecycle.md`

---

## 1. Context

VOLTEX DEVORA is a modular multi-agent software engineering platform coordinated by a central Orchestrator.

The system contains eight specialized agents:

1. Planner / Spec Agent
2. Architect Agent
3. Coder Agent
4. Dependency / Infra Agent
5. Reviewer Agent
6. Security Agent
7. QA / Test Agent
8. Release / Docs Agent

These agents require a standardized communication mechanism to exchange task assignments, acknowledgements, progress updates, results, errors, and control messages.

ADR-001 establishes the centralized Orchestrator architecture and defines the Communication Layer as a logical component.

This ADR defines the communication protocol, message envelope, payload contracts, routing rules, reliability requirements, security boundaries, and transport abstraction.

## 2. Decision

DEVORA will use a centralized, structured, versioned communication protocol.

The following architectural decisions apply:

1. All agent communication must pass through the Orchestrator's Communication Layer.
2. Direct agent-to-agent messaging is not permitted.
3. Messages must use a versioned JSON envelope.
4. Each message must contain a type-specific payload.
5. Every incoming message must be validated before processing.
6. Agent identity and task assignment must be verified.
7. Messages must be associated with their relevant workflow, task, and execution attempt.
8. Message processing must support duplicate detection and idempotent handling.
9. Communication must support both sequential and concurrent task execution.
10. The initial implementation will use an in-process transport.
11. Transport implementation must remain replaceable without changing agent-level communication contracts.

The protocol is designed to support concurrent exchanges. Actual concurrency limits and scheduling decisions remain controlled by the Orchestrator under ADR-001.

## 3. Communication Architecture

The Communication Layer acts as the controlled communication boundary between the Orchestrator and specialized agents.

### 3.1 Logical Architecture

```text
ORCHESTRATOR
     |
     v
COMMUNICATION LAYER
(validator, registry lookup, router)
     |
     +--> AG-01  Planner / Spec
     +--> AG-02  Architect
     +--> AG-03  Coder
     +--> AG-04  Dependency / Infra
     +--> AG-05  Reviewer
     +--> AG-06  Security
     +--> AG-07  QA / Test
     +--> AG-08  Release / Docs

All agent messages return through the Communication Layer.
Agents never communicate directly with one another.
```

The same topology, showing all eight agents:

```mermaid
flowchart LR
    O[Orchestrator] <--> C[Communication Layer]
    C <--> A1[AG-01 Planner]
    C <--> A2[AG-02 Architect]
    C <--> A3[AG-03 Coder]
    C <--> A4[AG-04 Dependency / Infra]
    C <--> A5[AG-05 Reviewer]
    C <--> A6[AG-06 Security]
    C <--> A7[AG-07 QA / Test]
    C <--> A8[AG-08 Release / Docs]
```

### 3.2 Communication Components

| Component | Responsibility |
|---|---|
| Communication Layer | Controls message processing |
| Message Validator | Validates envelope and payload |
| Agent Registry | Maintains agent identity and capabilities |
| Message Router | Routes messages to authorized recipients |
| Deduplication Manager | Detects previously processed messages |
| Acknowledgement Manager | Tracks message acknowledgements |
| Protocol Version Manager | Handles protocol compatibility |
| Communication Logger | Sends communication events to the Observability Layer |

These are logical components and do not require separate processes in the initial implementation.

## 4. Communication Principles

The protocol follows these principles:

- Centralized routing.
- Structured communication.
- Explicit message identification.
- Schema-based validation.
- Task and workflow traceability.
- Controlled message delivery.
- Idempotent processing.
- Version compatibility.
- Secure message handling.
- Replaceable transport implementation.
- Human-supervised execution.

## 5. Standard Message Envelope

Every communication message must follow a common envelope structure.

### 5.1 Standard JSON Structure

```json
{
  "schema_version": "0.1",
  "message_id": "MSG-UUID",
  "correlation_id": null,
  "workflow_id": "WF-001",
  "task_id": "TASK-001",
  "attempt_id": "ATT-001",
  "sender": "ORCHESTRATOR",
  "receiver": "AG-03",
  "message_type": "task_assignment",
  "timestamp": "2026-12-28T10:00:00Z",
  "sequence_number": 1,
  "payload": {}
}
```

### 5.2 Envelope Field Definitions

| Field | Required | Description |
|---|---|---|
| schema_version | Yes | Protocol version of the envelope and payloads (currently `0.1`) |
| message_id | Yes | Unique message identifier |
| correlation_id | Conditional | Related message identifier |
| workflow_id | Yes | Parent workflow identifier |
| task_id | Yes | Related task identifier |
| attempt_id | Yes | Current execution attempt |
| sender | Yes | Sender identity |
| receiver | Yes | Intended recipient |
| message_type | Yes | Message category |
| timestamp | Yes | UTC timestamp |
| sequence_number | Conditional | Order of agent messages within one attempt; required for `task_progress`, `task_result`, and `task_error` |
| payload | Yes | Type-specific message data |

### 5.3 Field Rules

- `message_id` must be unique.
- `correlation_id` must reference the message being answered when applicable.
- `workflow_id`, `task_id`, and `attempt_id` must reference valid records.
- `sender` and `receiver` must identify registered communication participants.
- `timestamp` must use ISO 8601 UTC format.
- `sequence_number` must be present on `task_progress`, `task_result`, and `task_error`, and be a positive integer.
- `payload` must satisfy the schema associated with its message type.
- `correlation_id` may be null for messages that do not respond to an earlier message.
- In a `protocol_error`, `workflow_id`, `task_id`, and `attempt_id` may be null if they could not be read from the rejected message.
- Messages generated by the Communication Layer use `ORCHESTRATOR` as `sender`.

Message envelopes must remain immutable after submission.

Delivery and processing status must be tracked separately by the Communication Layer.

### 5.4 Formal JSON Schema

The machine-readable contract for the envelope and every payload is [agent-message.schema.json](../../specifications/agent-message.schema.json) (JSON Schema draft 2020-12). If an example in this ADR differs from the schema, the schema applies.

## 6. Message Identification and Correlation

The protocol uses three identification levels.

### 6.1 Message ID

Every message receives a unique `message_id`.

The implementation should use a collision-resistant identifier generation strategy.

### 6.2 Correlation ID

The `correlation_id` connects a response to the message that initiated the exchange.

Example:

- Orchestrator sends `task_assignment`.
- Agent responds with `task_ack`.
- The acknowledgement references the assignment's message ID.

### 6.3 Workflow and Task IDs

- `workflow_id` identifies the complete workflow.
- `task_id` identifies an individual task.
- `attempt_id` identifies a specific execution attempt.

A retry must retain the original `task_id` while receiving a new `attempt_id`.

## 7. Message Types

The protocol defines the following message types.

| Message Type | Direction | Purpose |
|---|---|---|
| task_assignment | Orchestrator → Agent | Assign a task |
| task_ack | Agent → Orchestrator | Confirm assignment receipt |
| task_progress | Agent → Orchestrator | Report progress |
| task_result | Agent → Orchestrator | Submit task result |
| task_error | Agent → Orchestrator | Report execution failure |
| task_cancel | Orchestrator → Agent | Request task cancellation |
| approval_request | Agent → Orchestrator | Request human authorization |
| approval_response | Orchestrator → Agent | Communicate approval decision |
| protocol_error | Orchestrator → Agent | Report protocol-level failure |

### 7.1 Task Assignment Payload

```json
{
  "description": "Implement input validation",
  "context": {
    "project_area": "core"
  },
  "constraints": [
    "Follow approved architecture",
    "Do not modify unrelated modules"
  ],
  "expected_output": {
    "format": "code",
    "acceptance_criteria": [
      "Input validation works",
      "Tests pass"
    ]
  },
  "priority": "normal"
}
```

### 7.2 Task Acknowledgement Payload

```json
{
  "accepted": true,
  "reason": null,
  "agent_status": "available"
}
```

If an assignment cannot be accepted, the agent must provide a reason.

### 7.3 Task Progress Payload

```json
{
  "progress_status": "in_progress",
  "progress_summary": "Validation module created",
  "completed_steps": [
    "Input schema defined"
  ],
  "remaining_steps": [
    "Add unit tests"
  ]
}
```

Progress percentages, if provided, are informational and must not independently determine task completion.

### 7.4 Task Result Payload

```json
{
  "status": "completed",
  "summary": "Input validation implemented",
  "artifacts": [
    {
      "artifact_id": "ART-001",
      "artifact_type": "source_file",
      "reference": "artifact://ART-001"
    }
  ],
  "validation_info": {
    "checks_passed": true,
    "test_status": "passed"
  }
}
```

Artifacts should be referenced through controlled artifact storage rather than embedding large files in messages.

### 7.5 Task Error Payload

```json
{
  "category": "execution_error",
  "error_code": "AGENT_EXECUTION_FAILED",
  "details": "Task execution did not complete",
  "recoverable": true,
  "recommended_action": "retry_or_escalate"
}
```

Error details must not expose secrets, credentials, or sensitive internal information.

### 7.6 Task Cancellation Payload

```json
{
  "reason": "Workflow cancellation requested",
  "requested_by": "ORCHESTRATOR",
  "cancellation_policy": "stop_safely"
}
```

Cancellation is a controlled request. The Orchestrator must record the final task state.

### 7.7 Approval Request Payload

```json
{
  "approval_id": "APR-001",
  "operation": "delete_files",
  "target": "core/legacy/",
  "description": "Remove unused legacy module",
  "requested_by": "AG-03"
}
```

The Orchestrator assigns the risk level from policy. An agent must not set or lower it.

### 7.8 Approval Response Payload

```json
{
  "approval_id": "APR-001",
  "decision": "approved",
  "operation": "delete_files",
  "target": "core/legacy/",
  "decision_by": "USER-001",
  "decision_timestamp": "2026-12-28T10:15:00Z",
  "expires_at": "2026-12-28T11:15:00Z",
  "reason": "Approved by authorized reviewer"
}
```

An approval is valid only for the stated operation, target, and `attempt_id`, and only until `expires_at`. `decision_by` identifies the authenticated human.

Approval permissions, authorization rules, and detailed human control policies remain defined by ADR-006.

Agents must never treat an approval request as permission to execute the operation.

### 7.9 Protocol Error Payload

```json
{
  "error_code": "UNSUPPORTED_VERSION",
  "details": "Schema version is not supported",
  "rejected_message_id": "MSG-UUID",
  "supported_versions": ["0.1"]
}
```

`rejected_message_id` may be null if it could not be read.

### 7.10 Allowed Values

| Field | Values |
|---|---|
| priority | low, normal, high |
| task_result status | completed, partial |
| progress_status | in_progress, blocked |
| task_error category | execution_error, dependency_error, timeout, invalid_input |
| approval decision | approved, rejected |
| protocol error_code | INVALID_MESSAGE, UNSUPPORTED_VERSION, UNAUTHORIZED_SENDER, PAYLOAD_TOO_LARGE, SEQUENCE_GAP |

## 8. Agent Communication Rules

### 8.1 Agent Identity Validation

Every agent must have a registered identity.

The Agent Registry should maintain:

- Agent ID.
- Agent name.
- Agent version.
- Supported capabilities.
- Supported task types.
- Availability status.
- Supported protocol versions.

The Communication Layer must verify that the sender is the agent assigned to the relevant task attempt.

The sender field alone must not be treated as proof of identity. With the in-process transport, the Communication Layer gives each agent a dedicated channel bound to its registered ID and rejects messages whose `sender` does not match that channel. A future network transport must use authenticated connections.

**Registry validation order.** A message from an agent is accepted only if every check passes:

| Step | Check | On failure |
|---|---|---|
| 1 | Sender matches the bound channel | UNAUTHORIZED_SENDER |
| 2 | Agent ID is registered and enabled | UNAUTHORIZED_SENDER |
| 3 | Schema version is supported by the agent and the Orchestrator | UNSUPPORTED_VERSION |
| 4 | Message matches the JSON Schema | INVALID_MESSAGE |
| 5 | Agent is assigned to the task and active attempt | UNAUTHORIZED_SENDER |

Before assignment, the Orchestrator must also confirm that the agent is available and supports the task type.

### 8.2 Communication Restrictions

- Agents cannot directly route messages to other agents.
- Agents cannot assign tasks to themselves or other agents.
- Agents cannot modify another agent's execution state.
- Agents cannot override Orchestrator decisions.
- Agents cannot bypass human approval requirements.
- Agents must return results through the Communication Layer.

### 8.3 Orchestrator Responsibilities

The Orchestrator must:

1. Validate incoming messages.
2. Verify agent identity and assignment.
3. Check workflow and task references.
4. Enforce communication permissions.
5. Route valid messages.
6. Record communication events.
7. Handle failures and retries.
8. Maintain workflow consistency.

## 9. Payload Requirements and Validation

Every message payload must follow a type-specific schema.

Validation must include:

- Required fields.
- Data types.
- Field constraints.
- Allowed message values.
- Valid identifiers.
- Payload size.
- Protocol compatibility.
- Sender and receiver authorization.

### 9.1 Payload Size

The maximum inline payload size must be configurable.

Large artifacts must be stored in controlled artifact storage and referenced by identifier.

The Communication Layer must reject messages that exceed configured limits.

### 9.2 Invalid Payload Handling

Invalid messages must be rejected before execution.

The sender should receive a `protocol_error` where a safe response is possible.

Validation errors must be recorded without exposing sensitive payload content.

## 10. Communication Lifecycle

The standard communication lifecycle is:

```text
TASK ASSIGNMENT --> validate and route
     |
     v
ACKNOWLEDGEMENT -- rejected or timeout --> RECOVERY
     |
  accepted
     |
     v
AGENT EXECUTION <--> PROGRESS UPDATES
     |
     +-- cancel --------------> CANCELLED
     +-- error or timeout ----> RECOVERY
     |
     v
TASK RESULT
     |
     v
RESULT VALIDATION -- failed --> RECOVERY
     |
   passed
     |
     v
RECORD RESULT AND UPDATE TASK STATE

RECOVERY: retry with a new attempt_id (within ADR-001 limits) or escalate.
```

This is a logical communication lifecycle. Exact task-state transitions are governed by [ADR-003](ADR-003-workflow-state-lifecycle.md).

## 11. Acknowledgement Model

The protocol uses explicit acknowledgements for task assignments.

### 11.1 Assignment Acknowledgement

After receiving an assignment, the agent must return `task_ack`.

The acknowledgement indicates whether the agent accepted the assignment.

### 11.2 Acknowledgement Timeout

Acknowledgement timeouts must be configurable.

If an acknowledgement is not received within the configured period:

1. The Communication Layer records the timeout.
2. The Orchestrator checks the task and attempt state.
3. The Orchestrator determines whether recovery is appropriate.
4. A retry or escalation is performed according to ADR-001.

### 11.3 Execution Completion

A task acknowledgement does not mean the task is completed.

Completion requires a valid `task_result` and Orchestrator acceptance.

## 12. Reliability and Error Handling

The protocol must provide controlled message processing and failure recovery.

### 12.1 Retry Policy

- Retry limits must follow the configurable retry policy in ADR-001.
- Only recoverable failures may be considered for retry.
- Retry decisions belong to the Orchestrator.
- A retry must create a new `attempt_id`.
- A retry must use a new `message_id`.
- The original `task_id` and `workflow_id` must remain unchanged.
- Old attempt messages must not modify the active attempt's state.
- Repeated failures must be recorded and may require human escalation.

No independent retry limit is introduced by this ADR.

### 12.2 Duplicate Message Detection

The Communication Layer must detect duplicate messages using `message_id`.

The deduplication mechanism must:

- Record processed message identifiers.
- Prevent duplicate state-changing operations.
- Return or preserve the previous processing outcome when appropriate.
- Maintain records for the active workflow lifetime.
- Apply a configurable retention period after workflow completion.
- Persist records so duplicates are still detected after a restart.

Deduplication storage must be bounded and managed.

### 12.3 Timeout Handling

Timeouts must be configurable for:

- Message acknowledgement.
- Agent execution.
- Result submission.
- Communication processing.

A timeout must not automatically imply that the agent failed. The Orchestrator must verify the execution state before retrying.

### 12.4 Version Mismatch

Messages using unsupported schema versions must be rejected.

The Communication Layer should return a protocol error containing the supported version information when safe.

### 12.5 Failure Isolation

A failure in one agent's communication must not corrupt unrelated workflow or task records.

## 13. Ordering, Concurrency and Consistency

DEVORA supports sequential and parallel task execution under ADR-001.

### 13.1 Message Ordering

`task_progress`, `task_result`, and `task_error` must carry a `sequence_number`, starting at 1 for each attempt. It is optional for other messages. If a number is missing, later messages are held until a configurable timeout, after which a `SEQUENCE_GAP` error is recorded and the Orchestrator checks the attempt state.

The Communication Layer must maintain ordering within the relevant task execution attempt.

Within an attempt, sequence numbers start at 1 and increase by exactly 1 for each sequenced message. A retried delivery of the same message keeps its `message_id` and `sequence_number`.

Messages from separate tasks may be processed concurrently when permitted by the Orchestrator.

### 13.2 Concurrency Rules

- Concurrency limits are controlled by the Task Scheduler.
- Tasks with unresolved dependencies must not execute.
- Resource conflicts must be handled according to ADR-001.
- Communication processing must not bypass task dependencies.
- Concurrent state updates must preserve consistency.
- Conflicting writes must be serialized or rejected safely.

**Processing model.** Messages of one attempt are processed one at a time. Different attempts may be processed in parallel. Each task record carries a version number: a state update succeeds only if the version is unchanged since it was read, otherwise the record is re-read and the transition re-validated. A `task_result` arriving after cancellation is ignored and logged.

### 13.3 Consistency

The Communication Layer and State Manager must coordinate state-changing operations.

A message must not be considered successfully processed if its required state update fails.

The implementation must provide a recoverable mechanism for incomplete processing.

### 13.4 Delivery Semantics

The protocol does not promise exactly-once network delivery.

The implementation must instead provide:

- Unique message identification.
- Duplicate detection.
- Idempotent processing.
- Explicit acknowledgements.
- Traceable processing outcomes.

## 14. Security Requirements

Communication must follow least-privilege and controlled-access principles.

### 14.1 Identity and Authorization

- Only registered agents may participate.
- Agent assignments must be verified.
- Receivers must be authorized for the requested operation.
- Agents must not elevate their own permissions.
- Human approval must be enforced by the Orchestrator.

### 14.2 Message Integrity

The Communication Layer must validate message structure and trusted sender context.

Untrusted payload fields must never override system permissions or control rules.

### 14.3 Secret Protection

Messages and logs must not contain:

- API keys.
- Passwords.
- Access tokens.
- Private credentials.
- Unnecessary sensitive data.

Secret references must be handled through a separate controlled secret-management mechanism.

### 14.4 Input Safety

Message payloads must be treated as untrusted data.

Instructions embedded in a payload must not override system policies, agent permissions, or human approval requirements.

### 14.5 Auditability

Security-relevant communication events must be recorded for review.

## 15. Logging and Observability

The Communication Layer must record important communication events.

Expected log fields include:

| Field | Description |
|---|---|
| message_id | Unique message identifier |
| correlation_id | Related message |
| workflow_id | Workflow reference |
| task_id | Task reference |
| attempt_id | Attempt reference |
| sender | Sender identity |
| receiver | Recipient identity |
| message_type | Message category |
| timestamp | Event timestamp |
| processing_status | Processing outcome |
| error_code | Error identifier, if applicable |

Logs must support workflow tracing, debugging, audit review, and failure analysis.

Sensitive payload values must be redacted or excluded.

## 16. Protocol Versioning and Compatibility

The protocol must support controlled schema evolution.

### 16.1 Version Declaration

Every message must declare its `schema_version`.

The Agent Registry must maintain the protocol versions supported by each agent.

### 16.2 Compatibility Rules

- Compatible changes should preserve existing message behavior.
- Breaking changes require an explicit version change.
- Unsupported versions must be rejected.
- Version compatibility must be checked before task execution.
- Agents must not silently interpret unknown required fields.

| Sender version | Receiver supports | Result |
|---|---|---|
| 0.1 | 0.1 | Accepted |
| 0.2 | 0.1 only | Rejected with UNSUPPORTED_VERSION |
| 0.1 | 0.1 and 0.2 | Processed as 0.1 |

Before version 1.0, versions must match exactly. Unknown fields are rejected. The Orchestrator selects a version supported by both sides before assigning a task.

### 16.3 Migration

Protocol migrations must be documented and tested.

The implementation must avoid introducing incompatible changes without a migration strategy.

## 17. Technology Considerations

The communication architecture must remain independent of the final programming language and transport selection.

The initial implementation will use an in-process transport behind a replaceable interface.

Technology selection must consider:

- JSON schema validation.
- Serialization and deserialization.
- Concurrency support.
- Idempotent message processing.
- Message ordering.
- Error handling.
- Observability.
- Testability.
- Future transport replacement.

An external message broker is not required for the initial implementation.

The choice of programming languages and supporting libraries will be evaluated separately based on the complete system requirements.

## 18. Alternatives Considered

| Alternative | Reason for Not Selecting |
|---|---|
| Direct agent-to-agent messaging | Reduces centralized control and traceability |
| Free-form text messages | Difficult to validate reliably |
| Shared mutable agent state | Creates consistency and concurrency risks |
| External message broker from the start | Adds unnecessary initial operational complexity |
| Unversioned message structures | Makes protocol evolution difficult |

The selected approach provides a controlled and testable communication boundary.

## 19. Consequences

### 19.1 Positive Consequences

- Standardized communication.
- Centralized routing and authorization.
- Better workflow traceability.
- Consistent message validation.
- Controlled retry and recovery.
- Duplicate message protection.
- Support for concurrent tasks.
- Replaceable transport architecture.
- Improved testing and debugging.

### 19.2 Trade-offs

- The Communication Layer adds implementation complexity.
- The Orchestrator may become a performance bottleneck.
- Message schemas require maintenance.
- Deduplication requires storage and retention management.
- In-process transport does not independently provide distributed execution.
- Concurrency requires careful state and resource management.

## 20. Implementation Plan

Implementation will follow an incremental approach.

### Phase 1 — Core Message Model

- Define the message envelope.
- Define message identifiers.
- Define supported message types and allowed values.
- Create basic payload schemas.
- Implement serialization and validation.

### Phase 2 — Communication Layer

- Implement in-process transport.
- Implement message routing.
- Connect the Agent Registry.
- Implement sender and receiver validation.

### Phase 3 — Reliability

- Implement acknowledgements.
- Implement duplicate detection.
- Implement timeout handling.
- Implement controlled retry integration.
- Implement protocol error handling.

### Phase 4 — Concurrency and Ordering

- Implement sequence number handling.
- Add concurrent message-processing tests.
- Validate idempotent state updates.
- Verify ordering within task attempts.
- Test conflicting state updates.

Concurrency support must be validated before it is enabled in production workflows.

### Phase 5 — Security and Observability

- Add authorization checks.
- Add sensitive-data filtering.
- Implement communication logging.
- Add protocol compatibility checks.

### 20.1 Testing Requirements

The implementation must include:

**Unit Tests**
- Envelope validation.
- Payload validation.
- Identifier generation.
- Message serialization.
- Version validation.

**Integration Tests**
- Assignment and acknowledgement.
- Progress updates.
- Result submission.
- Error handling.
- Cancellation.
- Approval message routing.

**Reliability Tests**
- Duplicate message detection.
- Timeout handling.
- Retry with new attempt identifiers.
- Stale attempt rejection.
- Deduplication retention.

**Concurrency Tests**
- Parallel task communication.
- Sequence number ordering.
- Concurrent state updates.
- Conflicting write handling.
- Idempotent processing.

**Security Tests**
- Unknown agent rejection.
- Unauthorized routing rejection.
- Invalid message rejection.
- Secret leakage checks.
- Approval bypass prevention.

### 20.2 Key Test Cases

| ID | Scenario | Expected result |
|---|---|---|
| T-01 | Valid assignment and acknowledgement | Task starts |
| T-02 | Missing required field | INVALID_MESSAGE, no state change |
| T-03 | Unsupported version | UNSUPPORTED_VERSION |
| T-04 | Agent sends under another agent's ID | UNAUTHORIZED_SENDER, event logged |
| T-05 | Same message_id delivered twice | One state change |
| T-06 | Result from an old attempt | Ignored and logged |
| T-07 | Sequence 1 then 3, 2 never arrives | SEQUENCE_GAP after timeout |
| T-08 | Operation with expired or mismatched approval | Not executed |
| T-09 | Two writes to one task record | One succeeds, the other re-validates |
| T-10 | No acknowledgement | Retry or escalation per ADR-001 |
| T-11 | Restart, then duplicate delivery | Duplicate still detected |

## 21. Acceptance Criteria

This ADR may be considered implementation-ready when:

1. A standard message envelope is defined.
2. All supported message types have documented payload contracts.
3. Message identifiers and correlation rules are defined.
4. Agent identity validation is specified.
5. Communication routing is centralized.
6. Acknowledgement and timeout behavior is documented.
7. Retry behavior aligns with ADR-001.
8. Duplicate message handling is specified.
9. Ordering and concurrency rules are documented.
10. Protocol version compatibility is defined.
11. Security requirements are documented.
12. Logging requirements are established.
13. Testing requirements cover normal and failure scenarios.
14. Human approval cannot be bypassed through messages.

Implementation acceptance additionally requires passing the corresponding automated tests.

### 21.1 Implementation Readiness

| Area | Readiness | Note |
|---|---|---|
| Envelope and payload schemas | Ready | Formal JSON Schema available |
| Routing and identity checks (in-process) | Ready | Sections 8.1 and 14 |
| Duplicate detection and ordering | Partially ready | Timeout and retention values to be set in configuration; storage technology not chosen |
| Task state transitions | Defined | ADR-003 is Accepted |
| Approval authorization policy | Decided, not yet accepted | ADR-006 needs integration tests |
| Programming language | Decided | Python, see the COMP-001 technical design |
| Code and automated tests | Implemented, acceptance pending | COMP-006 Communication Layer and unit tests exist; see the COMP-006 implementation audit for unresolved ADR conformance gaps |

The message model part of Phase 1 is implemented in COMP-001. COMP-006 has implemented the initial in-process Communication Layer and unit tests. Implementation does not imply conformance or acceptance: duplicate-outcome replay, restart recovery for held ordering messages, timeout-scope reconciliation, and real component integration remain open. State-changing behavior follows ADR-003. Protected operations stay denied until the ADR-006 approval flow is built and tested.

## 22. Dependencies and Related Decisions

This ADR depends on:

- ADR-001 — Orchestrator Design.
- System Architecture — Communication Layer and Agent Registry definitions.
- [ADR-003 — Workflow State and Lifecycle Management](ADR-003-workflow-state-lifecycle.md) (Accepted).

Related future decisions:

- [ADR-006 — Human Control and Approval Model](ADR-006-human-control-and-approval-model.md).

Changes to the message protocol must be reviewed against these related architectural decisions.

## 23. Decision Status and Review

**Decision Status:** Accepted  
**Review Status:** Approved  
**Implementation Status:** Initial COMP-006 implementation exists; conformance and acceptance pending

Approved by the project owner on 2026-12-29. The review was assisted by Claude, which also wrote much of the content, so it was not an independent review.

Any significant changes to the protocol must be documented through an updated ADR revision.

## 24. Document Control

| Property | Value |
|---|---|
| ADR ID | VD-ADR-002 |
| Document Version | 0.3.5-dev |
| Protocol Version | 0.1 |
| Status | Accepted |
| Review Status | Approved |
| Owner | VOLTEX NEXORA |
| Project | VOLTEX DEVORA |
| Last Updated | 2026-12-29 |
| Implementation | Initial COMP-006 implementation exists; conformance and acceptance pending |
