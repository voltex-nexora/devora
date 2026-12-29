# COMP-001 Model: Workflow

**Status:** Accepted  
**Review Status:** Approved  
**Code:** `src/voltex_devora/core/models/workflow.py`  
**Parent:** [COMP-001 Technical Design](../COMP-001-core-engine-tdd.md)

The record of one workflow run.

All models reject unknown fields, do not coerce types, and are immutable. Use `evolve` to make a validated copy. `Field source` names the document that defines the field. `Default source` names the document that defines the default value. **This document** means no ADR defines it, so this model document does. `-` means the field is required and has no default.

## Fields

### Workflow

| Field | Type | Required | Default | Field source | Default source |
|---|---|---|---|---|---|
| workflow_id | str | Yes | none | ADR-003 sections 18 and 21 | - |
| created_at | UTC datetime | Yes | none | **This document** | - |
| status | WorkflowState | No | CREATED | ADR-003 section 5 | **This document** |
| resume_state | WorkflowState or None | No | None | ADR-003 sections 8.1 and 16 | ADR-003 section 16 |
| version | int | No | 1 | ADR-003 sections 10 and 19 | **This document** |

## Validation Rules

- Required strings and string list items must not be empty, unless a rule below says otherwise.
- `created_at` is timezone-aware UTC.
- `version` is at least 1.
- `resume_state` is required when `status` is `PAUSED` and forbidden otherwise.
- `resume_state` is `PLANNING`, `READY`, `RUNNING`, `WAITING`, or `FINALIZING`, the states from which ADR-003 section 8.1 allows `PAUSED`.

## Accepted Decisions

- Field `created_at`.
- Defaults: `status` CREATED, `version` 1.

## Pending Decisions

- Request, owner, and result fields are not yet defined.
- Whether a given pause or resume transition is applied is decided by COMP-005.
