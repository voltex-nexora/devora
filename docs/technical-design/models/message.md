# COMP-001 Model: Message

**Status:** Accepted  
**Review Status:** Approved  
**Code:** `src/voltex_devora/core/models/message.py`  
**Parent:** [COMP-001 Technical Design](../COMP-001-core-engine-tdd.md)

The envelope and payloads exchanged through the Communication Layer. The [JSON Schema](../../specifications/agent-message.schema.json) and ADR-002 are authoritative.

All models reject unknown fields, do not coerce types, and do not allow field reassignment. Use `evolve` to make a validated copy. Immutability is shallow: the contents of the `context` and `validation_info` dictionaries can still be changed in place, so callers must not do that. The `Source` column names where a field comes from; **This document** means no ADR defines it, so this model document does. A default of `None` means the field is optional in the schema and is omitted when unused.

## Fields

### TaskAssignment

| Field | Type | Required | Default | Source |
|---|---|---|---|---|
| schema_version | one of: 0.1 | Yes | none | Message schema |
| message_id | str | Yes | none | Message schema |
| correlation_id | str or None | Yes | none | Message schema |
| sender | str | Yes | none | Message schema |
| receiver | str | Yes | none | Message schema |
| timestamp | UTC datetime | Yes | none | Message schema |
| workflow_id | str | Yes | none | Message schema |
| task_id | str | Yes | none | Message schema |
| attempt_id | str | Yes | none | Message schema |
| sequence_number | int or None | No | None | Message schema |
| message_type | one of: task_assignment | Yes | none | Message schema |
| payload | TaskAssignmentPayload | Yes | none | Message schema |

### TaskAck

| Field | Type | Required | Default | Source |
|---|---|---|---|---|
| schema_version | one of: 0.1 | Yes | none | Message schema |
| message_id | str | Yes | none | Message schema |
| correlation_id | str or None | Yes | none | Message schema |
| sender | str | Yes | none | Message schema |
| receiver | str | Yes | none | Message schema |
| timestamp | UTC datetime | Yes | none | Message schema |
| workflow_id | str | Yes | none | Message schema |
| task_id | str | Yes | none | Message schema |
| attempt_id | str | Yes | none | Message schema |
| sequence_number | int or None | No | None | Message schema |
| message_type | one of: task_ack | Yes | none | Message schema |
| payload | TaskAckPayload | Yes | none | Message schema |

### TaskProgress

| Field | Type | Required | Default | Source |
|---|---|---|---|---|
| schema_version | one of: 0.1 | Yes | none | Message schema |
| message_id | str | Yes | none | Message schema |
| correlation_id | str or None | Yes | none | Message schema |
| sender | str | Yes | none | Message schema |
| receiver | str | Yes | none | Message schema |
| timestamp | UTC datetime | Yes | none | Message schema |
| workflow_id | str | Yes | none | Message schema |
| task_id | str | Yes | none | Message schema |
| attempt_id | str | Yes | none | Message schema |
| sequence_number | int | Yes | none | Message schema |
| message_type | one of: task_progress | Yes | none | Message schema |
| payload | TaskProgressPayload | Yes | none | Message schema |

### TaskResult

| Field | Type | Required | Default | Source |
|---|---|---|---|---|
| schema_version | one of: 0.1 | Yes | none | Message schema |
| message_id | str | Yes | none | Message schema |
| correlation_id | str or None | Yes | none | Message schema |
| sender | str | Yes | none | Message schema |
| receiver | str | Yes | none | Message schema |
| timestamp | UTC datetime | Yes | none | Message schema |
| workflow_id | str | Yes | none | Message schema |
| task_id | str | Yes | none | Message schema |
| attempt_id | str | Yes | none | Message schema |
| sequence_number | int | Yes | none | Message schema |
| message_type | one of: task_result | Yes | none | Message schema |
| payload | TaskResultPayload | Yes | none | Message schema |

### TaskError

| Field | Type | Required | Default | Source |
|---|---|---|---|---|
| schema_version | one of: 0.1 | Yes | none | Message schema |
| message_id | str | Yes | none | Message schema |
| correlation_id | str or None | Yes | none | Message schema |
| sender | str | Yes | none | Message schema |
| receiver | str | Yes | none | Message schema |
| timestamp | UTC datetime | Yes | none | Message schema |
| workflow_id | str | Yes | none | Message schema |
| task_id | str | Yes | none | Message schema |
| attempt_id | str | Yes | none | Message schema |
| sequence_number | int | Yes | none | Message schema |
| message_type | one of: task_error | Yes | none | Message schema |
| payload | TaskErrorPayload | Yes | none | Message schema |

### TaskCancel

| Field | Type | Required | Default | Source |
|---|---|---|---|---|
| schema_version | one of: 0.1 | Yes | none | Message schema |
| message_id | str | Yes | none | Message schema |
| correlation_id | str or None | Yes | none | Message schema |
| sender | str | Yes | none | Message schema |
| receiver | str | Yes | none | Message schema |
| timestamp | UTC datetime | Yes | none | Message schema |
| workflow_id | str | Yes | none | Message schema |
| task_id | str | Yes | none | Message schema |
| attempt_id | str | Yes | none | Message schema |
| sequence_number | int or None | No | None | Message schema |
| message_type | one of: task_cancel | Yes | none | Message schema |
| payload | TaskCancelPayload | Yes | none | Message schema |

### ApprovalRequestMessage

| Field | Type | Required | Default | Source |
|---|---|---|---|---|
| schema_version | one of: 0.1 | Yes | none | Message schema |
| message_id | str | Yes | none | Message schema |
| correlation_id | str or None | Yes | none | Message schema |
| sender | str | Yes | none | Message schema |
| receiver | str | Yes | none | Message schema |
| timestamp | UTC datetime | Yes | none | Message schema |
| workflow_id | str | Yes | none | Message schema |
| task_id | str | Yes | none | Message schema |
| attempt_id | str | Yes | none | Message schema |
| sequence_number | int or None | No | None | Message schema |
| message_type | one of: approval_request | Yes | none | Message schema |
| payload | ApprovalRequest | Yes | none | Message schema |

### ApprovalResponseMessage

| Field | Type | Required | Default | Source |
|---|---|---|---|---|
| schema_version | one of: 0.1 | Yes | none | Message schema |
| message_id | str | Yes | none | Message schema |
| correlation_id | str or None | Yes | none | Message schema |
| sender | str | Yes | none | Message schema |
| receiver | str | Yes | none | Message schema |
| timestamp | UTC datetime | Yes | none | Message schema |
| workflow_id | str | Yes | none | Message schema |
| task_id | str | Yes | none | Message schema |
| attempt_id | str | Yes | none | Message schema |
| sequence_number | int or None | No | None | Message schema |
| message_type | one of: approval_response | Yes | none | Message schema |
| payload | ApprovalDecision | Yes | none | Message schema |

### ProtocolError

| Field | Type | Required | Default | Source |
|---|---|---|---|---|
| schema_version | one of: 0.1 | Yes | none | Message schema |
| message_id | str | Yes | none | Message schema |
| correlation_id | str or None | Yes | none | Message schema |
| sender | str | Yes | none | Message schema |
| receiver | str | Yes | none | Message schema |
| timestamp | UTC datetime | Yes | none | Message schema |
| message_type | one of: protocol_error | Yes | none | Message schema |
| workflow_id | str or None | Yes | none | Message schema |
| task_id | str or None | Yes | none | Message schema |
| attempt_id | str or None | Yes | none | Message schema |
| sequence_number | int or None | No | None | Message schema |
| payload | ProtocolErrorPayload | Yes | none | Message schema |

### TaskAssignmentPayload

| Field | Type | Required | Default | Source |
|---|---|---|---|---|
| description | str | Yes | none | Message schema |
| context | dict of str to JsonValue | Yes | none | Message schema |
| constraints | tuple of str | Yes | none | Message schema |
| expected_output | ExpectedOutput | Yes | none | Message schema |
| priority | Priority | Yes | none | Message schema |

### TaskAckPayload

| Field | Type | Required | Default | Source |
|---|---|---|---|---|
| accepted | bool | Yes | none | Message schema |
| reason | str or None | Yes | none | Message schema |
| agent_status | str or None | No | None | Message schema |

### TaskProgressPayload

| Field | Type | Required | Default | Source |
|---|---|---|---|---|
| progress_status | one of: in_progress, blocked | Yes | none | Message schema |
| progress_summary | str | Yes | none | Message schema |
| completed_steps | tuple of str or None | No | None | Message schema |
| remaining_steps | tuple of str or None | No | None | Message schema |

### TaskResultPayload

| Field | Type | Required | Default | Source |
|---|---|---|---|---|
| status | one of: completed, partial | Yes | none | Message schema |
| summary | str | Yes | none | Message schema |
| artifacts | tuple of Artifact | Yes | none | Message schema |
| validation_info | dict of str to JsonValue | Yes | none | Message schema |

### Artifact

| Field | Type | Required | Default | Source |
|---|---|---|---|---|
| artifact_id | str | Yes | none | Message schema |
| artifact_type | str | Yes | none | Message schema |
| reference | str | Yes | none | Message schema |

### TaskErrorPayload

| Field | Type | Required | Default | Source |
|---|---|---|---|---|
| category | one of: execution_error, dependency_error, timeout, invalid_input | Yes | none | Message schema |
| error_code | str | Yes | none | Message schema |
| details | str | Yes | none | Message schema |
| recoverable | bool | Yes | none | Message schema |
| recommended_action | str or None | No | None | Message schema |

### TaskCancelPayload

| Field | Type | Required | Default | Source |
|---|---|---|---|---|
| reason | str | Yes | none | Message schema |
| requested_by | str | Yes | none | Message schema |
| cancellation_policy | one of: stop_safely | Yes | none | Message schema |

### ProtocolErrorPayload

| Field | Type | Required | Default | Source |
|---|---|---|---|---|
| error_code | one of: INVALID_MESSAGE, UNSUPPORTED_VERSION, UNAUTHORIZED_SENDER, PAYLOAD_TOO_LARGE, SEQUENCE_GAP | Yes | none | Message schema |
| details | str | Yes | none | Message schema |
| rejected_message_id | str or None | Yes | none | Message schema |
| supported_versions | tuple of str or None | No | None | Message schema |

## Validation Rules

- The approval payloads are `ApprovalRequest` and `ApprovalDecision` in [approval.md](approval.md).
- `message_id` and ID fields of task messages must not be empty; `correlation_id` is required but may be null. `correlation_id`, the `task_ack` `reason`, and `rejected_message_id` follow the schema and may be empty strings, except that a rejected `task_ack` needs a non-empty `reason`.
- `sender` and `receiver` are `ORCHESTRATOR` or `AG-01` to `AG-08`.
- Direction follows ADR-002 section 7. `task_ack`, `task_progress`, `task_result`, `task_error`, and `approval_request` go from an agent to `ORCHESTRATOR`. All other types go from `ORCHESTRATOR` to an agent. (Stricter than the schema.)
- `sequence_number` is at least 1; required for progress, result, and error messages.
- Only `protocol_error` may carry null `workflow_id`, `task_id`, or `attempt_id`.
- Optional fields are omitted when unused, never sent as null.
- Timestamps are timezone-aware UTC (stricter than the schema).
- A rejected `task_ack` requires a `reason` (ADR-002; stricter than the schema).
- `decision_by` must be a human approver ID (stricter than the schema).
- In `approval_request`, `requested_by` is `ORCHESTRATOR` or an agent ID and need not equal `sender` (APR-DEC-003, stricter than the schema).

## Accepted Decisions

- The rules marked stricter than the schema are enforced by the models only.

## Pending Decisions

- Whether to add those rules to the JSON Schema.
- Payload size limit and protocol version negotiation (Communication Layer).
