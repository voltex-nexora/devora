# COMP-001 Model: Agent

**Status:** Accepted  
**Review Status:** Approved  
**Code:** `src/voltex_devora/core/models/agent.py`  
**Parent:** [COMP-001 Technical Design](../COMP-001-core-engine-tdd.md)

Registry metadata for one agent.

All models reject unknown fields, do not coerce types, and are immutable. Use `evolve` to make a validated copy. `Field source` names the document that defines the field. `Default source` names the document that defines the default value. **This document** means no ADR defines it, so this model document does. `-` means the field is required and has no default.

## Fields

### Agent

| Field | Type | Required | Default | Field source | Default source |
|---|---|---|---|---|---|
| agent_id | str | Yes | none | ADR-001 section 6.2 | - |
| name | str | Yes | none | ADR-001 section 6.2 | - |
| version | str | Yes | none | ADR-001 section 6.2 | - |
| capabilities | tuple of str | Yes | none | ADR-001 section 6.2 | - |
| supported_task_types | tuple of str | Yes | none | ADR-001 section 6.2 | - |
| protocol_versions | tuple of str | Yes | none | ADR-002 section 8.1 | - |
| enabled | bool | No | False | ADR-002 section 8.1 | **This document** (AG-DEC-001) |
| available | bool | No | False | ADR-001 section 6.2 | **This document** (AG-DEC-002) |

## Validation Rules

- Required strings and string list items must not be empty, unless a rule below says otherwise.
- `version` is `MAJOR.MINOR.PATCH` with no leading zeros and no suffix (AG-DEC-005).
- `agent_id` is `AG-01` to `AG-08`.
- `capabilities`, `supported_task_types`, and `protocol_versions` have at least one item and no duplicates.
- Each `supported_task_types` item uses the `task_type` format (TSK-DEC-001 in the [Task model](task.md)).
- `protocol_versions` use the `major.minor` form.

## Accepted Decisions

- AG-DEC-001: `enabled` is false by default.
- AG-DEC-002: `available` is false by default.
- AG-DEC-003: at least one capability.
- AG-DEC-004: at least one supported task type.
- AG-DEC-005: `version` uses `MAJOR.MINOR.PATCH`, for example `1.0.0`.

## Pending Decisions

- Capability and task type vocabulary.
- Whether pre-release or build suffixes are needed.
