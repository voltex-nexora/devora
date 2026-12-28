# VOLTEX DEVORA — COMP-001: Core Engine Technical Design Document

**Document ID:** VD-TDD-COMP-001  
**Component:** Core Engine  
**Organization:** VOLTEX NEXORA  
**Project:** VOLTEX DEVORA  
**Version:** 0.1.0-dev  
**Status:** Proposed  
**Review Status:** Pending  
**Architecture Reference:** System Architecture  
**Related ADRs:** [ADR-001](../architecture/decisions/ADR-001-orchestrator-design.md), [ADR-002](../architecture/decisions/ADR-002-agent-communication-protocol.md), [ADR-003](../architecture/decisions/ADR-003-workflow-state-lifecycle.md)  
**Message Schema:** [agent-message.schema.json](../specifications/agent-message.schema.json)

---

## 1. Purpose

The Core Engine provides the shared technical foundation for VOLTEX DEVORA.

It defines common data models, interfaces, configuration contracts, serialization utilities, and shared exceptions used by other system components.

The Core Engine must remain independent of component-specific business logic.

## 2. Design Principles

1. Single source of truth for shared models and interfaces.
2. Strict static type checking.
3. Explicit data validation.
4. Minimal and controlled dependencies.
5. Clear separation of contracts and implementation.
6. Backward-compatible interface evolution wherever practical.
7. Consistency with approved architecture decisions and specifications.

## 3. Technology Selection

| Requirement | Technology |
|---|---|
| Programming Language | Python |
| Data Models | Pydantic |
| Interfaces | typing.Protocol |
| State Definitions | Python Enum |
| Configuration | pydantic-settings |
| Static Type Checking | mypy |
| Testing | pytest |
| Serialization | Python JSON + custom codec |

All technology choices remain subject to implementation validation.

## 4. Package Architecture

DEVORA will initially use a single installable Python distribution with one root-level `pyproject.toml`.

```text
devora/
├── pyproject.toml
├── README.md
├── src/
│   └── voltex_devora/
│       ├── __init__.py
│       ├── py.typed
│       └── core/
│           ├── __init__.py
│           ├── exceptions.py
│           ├── models/
│           │   ├── __init__.py
│           │   ├── states.py
│           │   ├── workflow.py
│           │   ├── task.py
│           │   ├── agent.py
│           │   ├── message.py
│           │   ├── approval.py
│           │   └── events.py
│           ├── interfaces/
│           │   ├── __init__.py
│           │   ├── agent.py
│           │   ├── orchestrator.py
│           │   └── storage.py
│           ├── configuration/
│           │   ├── __init__.py
│           │   └── settings.py
│           └── serialization/
│               ├── __init__.py
│               └── json_codec.py
└── tests/
    └── unit/
        └── core/
            ├── test_state_contract.py
            ├── test_message_schema.py
            ├── test_models.py
            ├── test_serialization.py
            └── test_interfaces.py
```

## 5. Component Responsibilities

### 5.1 Models

The models package defines shared data contracts.

- `states.py`: Workflow and Task state names.
- `workflow.py`: Workflow data model.
- `task.py`: Task data model.
- `agent.py`: Agent metadata and definition models.
- `message.py`: Inter-agent message model.
- `approval.py`: Approval-related data models.
- `events.py`: Structured event and audit-record models.

All models must use explicit types and appropriate validation.

### 5.2 Interfaces

The interfaces package defines contracts using `typing.Protocol`.

- `agent.py`: Common agent capability contracts.
- `orchestrator.py`: Orchestrator-facing contracts.
- `storage.py`: Storage provider contracts.

Interfaces must not contain component-specific execution logic.

### 5.3 Configuration

The configuration package provides centralized, validated settings through `pydantic-settings`.

Configuration must support environment-based values.

Secrets must not be hardcoded or committed to GitHub.

### 5.4 Serialization

`json_codec.py` provides controlled serialization and deserialization for supported Core Engine models.

Serialization must define consistent handling for:

- Enum values.
- Datetime values and timezone information.
- Nullable fields.
- Validation errors.
- Schema compatibility.

## 6. Architectural Boundaries

The Core Engine owns shared contracts, not orchestration or workflow execution.

The following responsibilities belong outside COMP-001:

| Responsibility | Owning Component |
|---|---|
| Workflow orchestration | COMP-002 Orchestrator |
| Agent registration | COMP-003 Agent Registry |
| Task creation and assignment | COMP-004 Task Manager |
| Workflow and Task state transitions and persistence | COMP-005 State Manager |
| Message transport and delivery | COMP-006 Communication Layer |
| Tool and task execution | COMP-007 Execution Manager |
| Output validation | COMP-008 Verification Layer |
| Approval lifecycle | COMP-009 Human Control Interface |
| Logging and audit storage | COMP-010 Observability Layer |

The Core Engine may define interfaces and data models required by these components.

## 7. State Contract

The state names in `models/states.py` must match ADR-003 exactly.

The Core Engine must not independently define state-transition rules.

State transition validation, lifecycle management, concurrency control, and persistence belong to COMP-005.

## 8. Message Contract

The `models/message.py` implementation must remain consistent with:

`docs/specifications/agent-message.schema.json`

The implementation must apply these rules:

| Rule | Requirement |
|---|---|
| Unknown fields | Rejected (`extra="forbid"`), in the envelope and in payloads |
| Type coercion | Disabled (`strict=True`); parse wire data with `model_validate_json` |
| Required fields | All envelope fields except `sequence_number` must be present |
| Nullable fields | `correlation_id` may be `null`; `workflow_id`, `task_id`, `attempt_id` may be `null` only in `protocol_error` |
| `sequence_number` | Integer of at least 1; required for `task_progress`, `task_result`, `task_error`; omitted, never `null`, when unused |
| `schema_version` | Exactly `"0.1"` |
| `sender`, `receiver` | `ORCHESTRATOR` or `AG-01` to `AG-08` |
| Payload | One model per `message_type`, matched on the envelope's `message_type` |
| `timestamp` | Timezone-aware UTC (`AwareDatetime` plus a zero-offset check) |

**Known schema limit:** by default JSON Schema does not enforce `format: date-time`, so the schema alone accepts invalid and non-UTC timestamps. The Pydantic models must enforce ADR-002's UTC rule, and tests must cover it.

ADR-002 and the JSON Schema remain authoritative for the message contract.

### 8.1 Proposed Model Fields

Fields marked *proposed* are not defined in an ADR and need review.

**Task** (ADR-001 section 7, ADR-003)

| Field | Type | Notes |
|---|---|---|
| task_id, workflow_id | str | Required |
| description | str | Required, non-empty task objective |
| context | dict of str to JsonValue | Required by `task_assignment`; may be empty |
| constraints | list of str | Required by `task_assignment`; may be empty |
| task_type | str | *Proposed*; matched against agent `supported_task_types` |
| resources | list of str | *Proposed*; files, branches, environments, or configuration the task writes to (ADR-003 section 13) |
| assigned_agent | str or None | Agent ID |
| dependencies | list of str | Task IDs |
| priority | Priority | low, normal, high; default normal (*proposed*) |
| status | TaskState | ADR-003 |
| expected_output | ExpectedOutput | Same shape as in the schema |
| retry_count | int | Zero or more |
| attempt_id | str or None | Current attempt |
| optional | bool | Default false |
| failure_policy | FailurePolicy | fail_workflow (default), replan, continue; `continue` only if optional |
| replaced_by | str or None | Replacement task ID |
| version | int | Record version |

`replaced_by`, `optional`, and `failure_policy` are defined in ADR-001 section 7; replacement behavior is in ADR-003 section 12.

Task validation rules:

- `failure_policy` may be `continue` only when `optional` is true.
- `dependencies` must not contain duplicates or the task's own ID.
- `assigned_agent` must be `AG-01` to `AG-08`.
- `assigned_agent` and `attempt_id` are required in `ASSIGNED`, `ACCEPTED`, and `RUNNING`.
- `replaced_by` is allowed only on a `FAILED` or `CANCELLED` task, and must differ from `task_id`.
- `retry_count` is at least 0; `version` is at least 1.

Dependency cycles span several tasks, so the Dependency Manager checks them, not the Task model.

**Workflow** (ADR-003)

| Field | Type | Notes |
|---|---|---|
| workflow_id | str | Required |
| status | WorkflowState | ADR-003 |
| resume_state | WorkflowState or None | Set only while PAUSED |
| version | int | Record version |
| created_at | AwareDatetime | *Proposed* |

**Agent** (ADR-001 section 6.2, ADR-002 section 8.1)

| Field | Type |
|---|---|
| agent_id, name, version | str |
| capabilities, supported_task_types, protocol_versions | list of str |
| available, enabled | bool |

**Approval** (ADR-002 sections 7.7 and 7.8)

| Model | Fields |
|---|---|
| ApprovalRequest | approval_id, operation, target, description, requested_by |
| ApprovalDecision | approval_id, decision, operation, target, decision_by, decision_timestamp, expires_at, reason (optional) |
| ApprovalRecord (*proposed*) | request, decision or None, attempt_id, risk_level |

`risk_level` is assigned by the Orchestrator, never by an agent. Its allowed values are to be defined in ADR-006.

**Audit event** (ADR-003 section 21)

`workflow_id`, `task_id` (optional), `attempt_id` (optional), `previous_state`, `requested_state`, `trigger`, `actor`, `timestamp`, `reason`, `accepted` (*proposed*, marks rejected transitions).

## 9. Exception Handling

`exceptions.py` provides shared base exceptions and common Core Engine errors.

Component-specific exceptions must remain owned by their respective components.

State-transition exceptions must be implemented by COMP-005 rather than introducing State Manager business logic into COMP-001.

Errors must provide predictable, structured information suitable for logging and testing.

## 10. Type Safety

The Core Engine must use strict mypy checking from the beginning.

Requirements:

- Explicit function parameter types.
- Explicit return types.
- No unrestricted `Any`; use `pydantic.JsonValue` for free-form objects such as `context` and `validation_info`.
- Avoid unnecessary type ignores.
- Typed public interfaces.
- Appropriate generic types where needed.
- PEP 561 `py.typed` marker included in the installed package.

## 11. Testing Strategy

The following tests are mandatory.

### 11.1 State Contract Tests

Verify that the state definitions match ADR-003 exactly.

### 11.2 Message Schema Tests

Verify that Pydantic message models conform to `agent-message.schema.json`.

### 11.3 Model Validation Tests

Test valid data, invalid data, missing fields, nullable fields, and boundary conditions.

### 11.4 Serialization Tests

Verify consistent JSON serialization and deserialization, including enums and timezone-aware datetime values.

### 11.5 Interface Tests

Verify that implementations satisfy the declared Protocol contracts.

### 11.6 Type Checking

Run mypy in strict mode as part of the automated quality checks.

## 12. Dependency Policy

Core Engine must remain lightweight.

Dependencies should be added only when they provide a clearly defined capability.

Initial runtime dependencies:

- pydantic
- pydantic-settings

Development dependencies:

- pytest
- mypy
- jsonschema (schema conformance tests)

Exact versions and additional development tools will be defined in the root `pyproject.toml` after compatibility evaluation.

## 13. Security Requirements

- Never store API keys or credentials in source code.
- Validate data received from external components.
- Avoid unsafe deserialization mechanisms.
- Keep sensitive configuration out of logs.
- Apply explicit validation at component boundaries.

## 14. Acceptance Criteria

COMP-001 can be considered implementation-ready when:

1. The package structure is established.
2. Shared model contracts are documented.
3. State definitions match ADR-003.
4. Message models match the JSON Schema.
5. Interfaces are defined using Protocol.
6. Configuration validation is implemented.
7. Serialization behavior is tested.
8. Strict mypy checks pass.
9. Automated tests pass.
10. The installed package includes the `py.typed` marker.

## 15. Open Design Decisions

The following items require detailed evaluation before implementation:

- Review of the proposed model fields in section 8.1.
- Risk level values (ADR-006).
- Storage of attempt history and retry limits.
- Interface method signatures.
- Serialization compatibility and versioning policy.
- Dependency version constraints.
- Public API and package export policy.

## 16. Status

**Current Status:** Proposed  
**Review Status:** Pending  
**Implementation Status:** Not Started

This document defines the proposed technical design for COMP-001. Implementation must begin only after the shared contracts and their dependencies have been reviewed and approved.
