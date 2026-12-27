# VOLTEX DEVORA — ADR-002: Agent Communication Protocol

**ADR ID:** VD-ADR-002  
**Title:** Agent Communication Protocol  
**Project:** VOLTEX DEVORA  
**Organization:** VOLTEX NEXORA  
**Document Version:** 0.1.0-dev  
**Status:** Proposed  
**Decision Type:** Core Architecture  
**Related Documents:** [System Architecture](../system-architecture.md), [ADR-001](ADR-001-orchestrator-design.md)

---

## 1. Context

DEVORA coordinates eight specialized agents through a central Orchestrator. ADR-001 requires structured, schema-validated messages and leaves the message schema, envelope, and transport to this ADR.

## 2. Decision

- All communication passes through the Orchestrator. Agents do not send messages directly to each other.
- Messages use a versioned JSON envelope with a type-specific payload.
- The initial transport is in-process. The Communication Layer hides the transport so it can be replaced later.
- Every message is validated before it is processed.

## 3. Message Envelope

```json
{
  "schema_version": "1.0",
  "message_id": "MSG-001",
  "correlation_id": null,
  "workflow_id": "WF-001",
  "task_id": "TASK-001",
  "attempt_id": "ATT-001",
  "sender": "ORCHESTRATOR",
  "receiver": "AG-03",
  "message_type": "task_assignment",
  "timestamp": "2027-01-01T10:00:00Z",
  "payload": {}
}
```

| Field | Required | Description |
|---|---|---|
| schema_version | Yes | Envelope version |
| message_id | Yes | Unique message identifier |
| correlation_id | Yes | `message_id` being answered, or `null` |
| workflow_id | Yes | Parent workflow |
| task_id | Yes | Related task |
| attempt_id | Yes | Task attempt |
| sender | Yes | `ORCHESTRATOR` or an agent ID |
| receiver | Yes | `ORCHESTRATOR` or an agent ID |
| message_type | Yes | One of the types in section 4 |
| timestamp | Yes | ISO 8601, UTC |
| payload | Yes | Type-specific content |

Delivery status is tracked by the Communication Layer, not stored in the message, so messages stay immutable.

## 4. Message Types

| Type | Direction | Payload |
|---|---|---|
| task_assignment | Orchestrator to agent | description, context, constraints, expected_output |
| task_ack | Agent to Orchestrator | accepted, reason |
| task_progress | Agent to Orchestrator | progress note |
| task_result | Agent to Orchestrator | status, artifacts, validation_info |
| task_error | Agent to Orchestrator | category, details, recoverable |
| task_cancel | Orchestrator to agent | reason |

Approval requests are handled by the Human Control Interface and will be defined in ADR-006.

## 5. Communication Flow

1. The Orchestrator sends `task_assignment`.
2. The agent replies with `task_ack`.
3. The agent may send `task_progress`.
4. The agent finishes with `task_result` or `task_error`.
5. The Orchestrator validates and records the outcome.

## 6. Reliability Rules

- Receivers must ignore a `message_id` that was already processed.
- Messages from an old or cancelled attempt must be ignored and logged.
- Acknowledgement and execution timeouts must be configurable.
- A timeout is handled as a recoverable failure under the retry limits of ADR-001.
- A retry creates a new `attempt_id` and a new `message_id`.

## 7. Security Requirements

- Invalid or unknown message types and versions must be rejected.
- The Communication Layer must verify that the sender matches the agent assigned to the attempt.
- Secrets and credentials must never appear in messages or logs.
- Message payloads are data. Their content must not change permissions or bypass approval.

## 8. Alternatives Considered

| Alternative | Reason for not selecting |
|---|---|
| Direct agent-to-agent messaging | Weakens tracking and approval enforcement |
| External message broker from the start | Adds operational overhead before it is needed |
| Free-form text messages | Cannot be reliably validated |

## 9. Consequences

**Positive:** traceable communication, testable contracts, replaceable transport.

**Trade-offs:** the Orchestrator may become a bottleneck, schemas need version management, and an in-process transport does not support distributed execution.

## 10. Acceptance Criteria

- The envelope and message types are defined.
- Reliability and security rules are documented.
- The design aligns with ADR-001 and the System Architecture.

## 11. Document Status

**Status:** Proposed  
**Review Status:** Pending  
**Implementation Status:** Not Started
