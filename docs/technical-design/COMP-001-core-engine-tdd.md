# VOLTEX DEVORA — COMP-001: Core Engine Technical Design Document

**Document ID:** VD-TDD-COMP-001  
**Component:** Core Engine  
**Organization:** VOLTEX NEXORA  
**Project:** VOLTEX DEVORA  
**Version:** 0.1.0-dev  
**Status:** Implementation Accepted  
**Review Status:** Implementation Review Approved  
**Architecture Approval:** Pending; tracked separately through the applicable ADRs. 
**Architecture Reference:** System Architecture  
**Related ADRs:** [ADR-001](../architecture/decisions/ADR-001-orchestrator-design.md), [ADR-002](../architecture/decisions/ADR-002-agent-communication-protocol.md), [ADR-003](../architecture/decisions/ADR-003-workflow-state-lifecycle.md), [ADR-006](../architecture/decisions/ADR-006-human-control-and-approval-model.md)  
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
| Configuration | Pydantic BaseModel + explicit environment mapping |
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
│           │   ├── base.py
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
            ├── test_workflow_model.py
            ├── test_agent_model.py
            ├── test_approval_models.py
            ├── test_audit_events.py
            ├── test_serialization.py
            ├── test_settings.py
            ├── test_model_docs.py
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

The configuration package provides centralized, validated settings using Pydantic models and an explicit `DEVORA_*` environment mapping. Passing an explicit mapping is isolated from the process environment; `.env` files are intentionally not loaded.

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

### 6.1 Ownership Boundaries and Integration Requirements

COMP-001 defines shared data contracts. The components below own the runtime behavior that consumes those contracts. Implementation status is recorded per component; defining an integration requirement here does not mean that the requirement has received final architectural or security-policy approval.

| Component | Current implementation status | Integration requirement |
|---|---|---|
| COMP-005 State Manager | Implemented in the repository, including state-transition guards, SQLite persistence, version checks, record integrity, history, and outbox support. | Preserve stored records, including the original `requested_by`; reject unauthorized changes; maintain version history; enforce the approved state-transition rules. |
| COMP-006 Communication Layer | Pending implementation. | Verify sender identity; reject an agent approval request when `requested_by` does not match the authenticated agent identity. |
| COMP-009 Human Control Interface | Pending implementation; approval-policy integration remains gated by ADR-006. | Authenticate the human approver; check expiry and verify that an approval matches the operation, target, and attempt before execution. |

COMP-001 validates the format and structure of identity fields only. A valid `requested_by` or `decision_by` value is not proof of identity. COMP-005 implementation does not, by itself, approve the open identity and authorization policy in ADR-006.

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

### 8.1 Model Specifications

Fields, types, defaults, validation rules, and open decisions are defined in one document per model:

- [Task](models/task.md)
- [Workflow](models/workflow.md)
- [Agent](models/agent.md)
- [Message](models/message.md)
- [Approval](models/approval.md)
- [Audit Event](models/events.md)

Decisions TSK-DEC-001 and 002, AG-DEC-001 to 005, APR-DEC-001 to 003, and RISK-DEC-001 are accepted and listed in the Task, Agent, and Approval documents. ADR-006 records the approval policy and remains Proposed until its integration tests exist.

### 8.4 Configuration

Settings are read from `DEVORA_*` environment variables; `.env` files are not loaded. Only `model_api_key` is conditionally required (in production). Unknown `DEVORA_*` names, blank secrets, and out-of-range values are rejected. Errors never include values. The listed defaults and bounds are the initial implementation baseline, not deployment capacity guarantees; deployments must review and override them to match their operational requirements.

| Setting | Default | Rule |
|---|---|---|
| environment | development | development, test, production |
| log_level | INFO | DEBUG, INFO, WARNING, ERROR |
| database_path | devora.db | Path |
| max_concurrent_tasks | 4 | 1 to 64 |
| max_retries | 3 | 0 to 10 |
| ack_timeout_seconds | 30 | At least 1 |
| sequence_gap_timeout_seconds | 30 | At least 1 |
| execution_timeout_seconds | 900 | At least 1 |
| validation_timeout_seconds | 300 | At least 1 |
| approval_timeout_seconds | 3600 | At least 1 |
| escalation_timeout_seconds | 86400 | At least 1 |
| max_payload_bytes | 1000000 | At least 1024 |
| model_api_key | none | Secret, not blank, required in production |

### 8.5 Serialization

- Enums are written as values, UTC datetimes with `Z`, nullable fields as `null`; optional wire fields are omitted.
- Input with invalid JSON, duplicate keys, or non-finite numbers is rejected, and non-finite numbers are not written.
- Only protocol version `0.1` is accepted; other versions raise `UnsupportedVersionError`.
- UTF-8 text is required whether or not a size limit is configured; when supplied, `max_bytes` is enforced against UTF-8 encoded size.
- Validation errors name the location and problem, never the input value.

### 8.6 Interfaces

| Contract | Implemented by | Used by |
|---|---|---|
| AgentHandler | Agents | COMP-006 Communication Layer |
| AgentChannel | COMP-006 Communication Layer | Agents |
| Orchestrator | COMP-002 Orchestrator | User-facing callers |
| Storage, UnitOfWork | Persistence used by COMP-005 | COMP-002, COMP-005 |

Method signatures are in `src/voltex_devora/core/interfaces/`. Shared errors: `NotFoundError`, `DuplicateRecordError`, `ConcurrencyConflictError`. State transition errors belong to COMP-005.

For restart recovery (ADR-003 section 18), `UnitOfWork` lists unfinished workflows, and the tasks and approvals of a workflow. It also returns the stored versions of a task.

### 8.7 Continuous Integration

`.github/workflows/ci.yml` runs on pushes to `main` and on pull requests: Ruff lint and format checks, strict mypy, JSON Schema validation, and pytest on Python 3.12 and 3.13, then a package build and installed-wheel check.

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

Development dependencies:

- pytest
- mypy
- jsonschema and types-jsonschema (schema conformance tests)
- ruff
- check-jsonschema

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

The following items do not block COMP-001 and are settled with the components that need them:

- Storage of attempt history and retry limits (COMP-005).
- Serialization compatibility and versioning policy beyond protocol 0.1.
- Locking exact dependency versions.
- Public API and package export policy.
- The open items in ADR-006 (COMP-009).

## 16. Status

**Implementation Status:** Implemented  
**Implementation Acceptance:** Accepted by the project owner against the COMP-001 implementation acceptance criteria.  
**Implementation Review Status:** Approved for the implementation scope described in this document.  
**Architecture Approval:** Tracked separately through the applicable ADRs. This TDD status does not imply that every cross-component architecture or security-policy decision is approved.

Implementation acceptance confirms that the COMP-001 package, contracts, validation, serialization, typing, and automated quality checks meet the stated implementation criteria. Architecture approval confirms that the relevant system-level decisions and cross-component policies have received the required architectural sign-off. These are separate decisions and must not be treated as interchangeable.

ADR-006 remains **Proposed**. Its human-approval, identity, authorization, expiry, and revocation policy must not be treated as finally approved until the required integration tests and architectural sign-off across COMP-002, COMP-006, and COMP-009 are complete. Protected operations governed by that policy remain gated.

The implementation review was assisted by Claude, which also wrote much of the content, so it was not an independent review.

Interface signatures and configuration defaults may change through review as the components that use them are built.
