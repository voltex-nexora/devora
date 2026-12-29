# COMP-001 Model: Task

**Status:** Accepted  
**Review Status:** Approved  
**Code:** `src/voltex_devora/core/models/task.py`  
**Parent:** [COMP-001 Technical Design](../COMP-001-core-engine-tdd.md)

A unit of work assigned to one agent.

All models reject unknown fields, do not coerce types, and do not allow field reassignment. Use `evolve` to make a validated copy. Immutability is shallow: the contents of the `context` dictionary can still be changed in place, so callers must not do that.

`Field source` names the document that defines the field. `Default source` names the document that defines the default value. **This document** means no ADR defines it, so this model document does. `-` means the field is required and has no default.

## Fields

### Task

| Field | Type | Required | Default | Field source | Default source |
|---|---|---|---|---|---|
| task_id | str | Yes | none | ADR-001 section 7 | - |
| workflow_id | str | Yes | none | ADR-001 section 7 | - |
| description | str | Yes | none | ADR-001 section 7 | - |
| context | dict of str to JsonValue | Yes | none | ADR-002 section 7.1 | - |
| constraints | tuple of str | Yes | none | ADR-002 section 7.1 | - |
| task_type | str | Yes | none | **This document** (ADR-001 section 6.2 names supported task types) | - |
| expected_output | ExpectedOutput | Yes | none | ADR-001 section 7 | - |
| status | TaskState | No | CREATED | ADR-001 section 7; values in ADR-003 section 6 | **This document** |
| assigned_agent | str or None | No | None | ADR-001 section 7 | **This document** |
| dependencies | tuple of str | No | () | ADR-001 section 7 | **This document** |
| resources | tuple of str | No | () | **This document** (supports ADR-003 section 13) | **This document** |
| priority | Priority | No | normal | ADR-001 section 7; values in ADR-002 section 7.10 | **This document** |
| attempt_id | str or None | No | None | ADR-001 section 7 | **This document** |
| retry_count | int | No | 0 | ADR-001 section 7 | **This document** |
| optional | bool | No | False | ADR-001 section 7 | **This document** |
| failure_policy | FailurePolicy | No | fail_workflow | ADR-001 section 7 | ADR-001 section 7, ADR-003 section 20 |
| replaced_by | str or None | No | None | ADR-001 section 7, ADR-003 section 12 | **This document** |
| version | int | No | 1 | ADR-003 sections 10 and 19 | **This document** |

### ExpectedOutput

| Field | Type | Required | Default | Field source |
|---|---|---|---|---|
| format | str | Yes | none | ADR-002 section 7.1 |
| acceptance_criteria | tuple of str | Yes | none | ADR-002 section 7.1 |

## Validation Rules

- Required strings and string list items must not be empty. `constraints` and `acceptance_criteria` may be empty lists.
- `priority` is `low`, `normal`, or `high`. `failure_policy` is `fail_workflow`, `replan`, or `continue`.
- `task_type` matches `^[a-z][a-z0-9_]*$` and has at most 64 characters (TSK-DEC-001).
- Each `resources` entry follows TSK-DEC-002, and there are no duplicates.
- `assigned_agent` is `AG-01` to `AG-08`.
- `retry_count` is at least 0 and `version` at least 1.
- `failure_policy` `continue` requires `optional` to be true.
- `dependencies` has no duplicates and not the task's own ID.
- `ASSIGNED`, `ACCEPTED`, `RUNNING`, `VALIDATING`, and `COMPLETED` require `assigned_agent` and `attempt_id`.
- `replaced_by` is allowed only on `FAILED` or `CANCELLED` tasks and differs from `task_id`.

## Accepted Decisions

- Fields `task_type` and `resources`.
- Every default marked **This document** in the table above.

**TSK-DEC-001: `task_type` format**

A lowercase identifier such as `code` or `code_review`. It is not a fixed list: agents declare what they support in `supported_task_types`, which uses the same format. Matching is exact.

**TSK-DEC-002: `resources` format**

Each entry is `<kind>:<name>`. The kinds follow ADR-003 section 13.

| Kind | Example |
|---|---|
| file | `file:src/app/main.py` |
| branch | `branch:feature/login` |
| env | `env:staging` |
| config | `config:database` |

- The name is printable text without leading or trailing spaces.
- A `file` name is a relative path using `/`, with no empty, `.`, or `..` segments.
- Two tasks conflict when they list the same entry. Matching is exact and case-sensitive.
- Directories and wildcards are not expanded: `file:src` does not conflict with `file:src/a.py`.

## Pending Decisions

- Review of TSK-DEC-001 and TSK-DEC-002.
- Whether directory or wildcard resources are needed, and how case-insensitive file systems are handled.
- Where retry limits and attempt history are stored.
- Dependency cycle checks span tasks and belong to the Dependency Manager.
