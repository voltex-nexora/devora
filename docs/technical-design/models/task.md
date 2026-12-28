# COMP-001 Model: Task

**Status:** Proposed  
**Review Status:** Pending  
**Code:** `src/voltex_devora/core/models/task.py`  
**Parent:** [COMP-001 Technical Design](../COMP-001-core-engine-tdd.md)

A unit of work assigned to one agent.

All models reject unknown fields, do not coerce types, and are immutable. Use `evolve` to make a validated copy. The `Source` column names where a field comes from; **Proposed** means no ADR defines it yet.

## Fields

### Task

| Field | Type | Required | Default | Source |
|---|---|---|---|---|
| task_id | str | Yes | none | ADR-001 section 7 |
| workflow_id | str | Yes | none | ADR-001 section 7 |
| description | str | Yes | none | ADR-001 section 7 |
| context | dict of str to JsonValue | Yes | none | ADR-002 section 7.1 |
| constraints | tuple of str | Yes | none | ADR-002 section 7.1 |
| task_type | str | Yes | none | **Proposed** |
| expected_output | ExpectedOutput | Yes | none | ADR-001 section 7 |
| status | TaskState | No | CREATED | ADR-001 section 7 |
| assigned_agent | str or None | No | None | ADR-001 section 7 |
| dependencies | tuple of str | No | () | ADR-001 section 7 |
| resources | tuple of str | No | () | **Proposed** (supports ADR-003 section 13) |
| priority | Priority | No | normal | ADR-001 section 7 |
| attempt_id | str or None | No | None | ADR-001 section 7 |
| retry_count | int | No | 0 | ADR-001 section 7 |
| optional | bool | No | False | ADR-001 section 7 |
| failure_policy | FailurePolicy | No | fail_workflow | ADR-001 section 7 |
| replaced_by | str or None | No | None | ADR-001 section 7 |
| version | int | No | 1 | ADR-003 |

### ExpectedOutput

| Field | Type | Required | Default | Source |
|---|---|---|---|---|
| format | str | Yes | none | ADR-002 section 7.1 |
| acceptance_criteria | tuple of str | Yes | none | ADR-002 section 7.1 |

## Validation Rules

- Required strings and string list items must not be empty, unless a rule below says otherwise.
- `assigned_agent` is `AG-01` to `AG-08`.
- `retry_count` is at least 0 and `version` at least 1.
- `failure_policy` `continue` requires `optional` to be true.
- `dependencies` has no duplicates and not the task's own ID.
- `ASSIGNED`, `ACCEPTED`, and `RUNNING` require `assigned_agent` and `attempt_id`.
- `replaced_by` is allowed only on `FAILED` or `CANCELLED` tasks and differs from `task_id`.

## Proposed Decisions

- Fields `task_type` and `resources`.
- Defaults: `status` CREATED, `priority` normal, `version` 1, `retry_count` 0, `optional` false, empty `dependencies` and `resources`.

## Pending Decisions

- Format of `resources` entries and `task_type` values.
- Where retry limits and attempt history are stored.
- Dependency cycle checks span tasks and belong to the Dependency Manager.
