# COMP-001 Model: Audit Event

**Status:** Accepted  
**Review Status:** Approved  
**Code:** `src/voltex_devora/core/models/events.py`  
**Parent:** [COMP-001 Technical Design](../COMP-001-core-engine-tdd.md)

A record of an accepted or rejected state transition request.

All models reject unknown fields, do not coerce types, and are immutable. Use `evolve` to make a validated copy. `Field source` names the document that defines the field. `Default source` names the document that defines the default value. **This document** means no ADR defines it, so this model document does. `-` means the field is required and has no default.

## Fields

### WorkflowAuditEvent

| Field | Type | Required | Default | Field source | Default source |
|---|---|---|---|---|---|
| workflow_id | str | Yes | none | ADR-003 section 21 | - |
| trigger | str | Yes | none | ADR-003 section 21 | - |
| actor | str | Yes | none | ADR-003 section 21 | - |
| timestamp | UTC datetime | Yes | none | ADR-003 section 21 | - |
| reason | str | Yes | none | ADR-003 section 21 | - |
| accepted | bool | Yes | none | **This document** | - |
| entity | one of: workflow | Yes | none | **This document** | - |
| previous_state | WorkflowState | Yes | none | ADR-003 section 21 | - |
| requested_state | WorkflowState | Yes | none | ADR-003 section 21 | - |

### TaskAuditEvent

| Field | Type | Required | Default | Field source | Default source |
|---|---|---|---|---|---|
| workflow_id | str | Yes | none | ADR-003 section 21 | - |
| trigger | str | Yes | none | ADR-003 section 21 | - |
| actor | str | Yes | none | ADR-003 section 21 | - |
| timestamp | UTC datetime | Yes | none | ADR-003 section 21 | - |
| reason | str | Yes | none | ADR-003 section 21 | - |
| accepted | bool | Yes | none | **This document** | - |
| entity | one of: task | Yes | none | **This document** | - |
| task_id | str | Yes | none | ADR-003 section 21 | - |
| attempt_id | str or None | No | None | ADR-003 section 21 | **This document** |
| previous_state | TaskState | Yes | none | ADR-003 section 21 | - |
| requested_state | TaskState | Yes | none | ADR-003 section 21 | - |

## Validation Rules

- Required strings and string list items must not be empty, unless a rule below says otherwise.
- `timestamp` is timezone-aware UTC.
- `entity` selects the model, so workflow and task states cannot be mixed.
- Workflow events carry workflow-level state context only. Task events carry `task_id`; `attempt_id` is null only before an execution attempt exists and must identify the active attempt once one exists.
- Transition validity is not checked here (COMP-005).
- Producers must not put secrets in text fields; the model cannot detect them.

## Accepted Decisions

- Fields `entity` and `accepted`.
- `attempt_id` is null only for task transitions that happen before an execution attempt exists; after an attempt is created, the active attempt ID is required.

## Pending Decisions

- Event identifier, storage, and retention (COMP-010).
