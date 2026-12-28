# COMP-001 Model: Workflow

**Status:** Proposed  
**Review Status:** Pending  
**Code:** `src/voltex_devora/core/models/workflow.py`  
**Parent:** [COMP-001 Technical Design](../COMP-001-core-engine-tdd.md)

The record of one workflow run.

All models reject unknown fields, do not coerce types, and are immutable. Use `evolve` to make a validated copy. The `Source` column names where a field comes from; **Proposed** means no ADR defines it yet.

## Fields

### Workflow

| Field | Type | Required | Default | Source |
|---|---|---|---|---|
| workflow_id | str | Yes | none | ADR-003 |
| created_at | UTC datetime | Yes | none | **Proposed** |
| status | WorkflowState | No | CREATED | ADR-003 |
| resume_state | WorkflowState or None | No | None | ADR-003 |
| version | int | No | 1 | ADR-003 |

## Validation Rules

- Required strings and string list items must not be empty, unless a rule below says otherwise.
- `created_at` is timezone-aware UTC.
- `version` is at least 1.
- `resume_state` is required when `status` is `PAUSED` and forbidden otherwise.
- `resume_state` is not `PAUSED`, `COMPLETED`, `FAILED`, or `CANCELLED`.

## Proposed Decisions

- Field `created_at`.
- Defaults: `status` CREATED, `version` 1.

## Pending Decisions

- Request, owner, and result fields are not yet defined.
- Which states may be paused is enforced by COMP-005, not by this model.
