# COMP-001 Model: Agent

**Status:** Proposed  
**Review Status:** Pending  
**Code:** `src/voltex_devora/core/models/agent.py`  
**Parent:** [COMP-001 Technical Design](../COMP-001-core-engine-tdd.md)

Registry metadata for one agent.

All models reject unknown fields, do not coerce types, and are immutable. Use `evolve` to make a validated copy. The `Source` column names where a field comes from; **Proposed** means no ADR defines it yet.

## Fields

### Agent

| Field | Type | Required | Default | Source |
|---|---|---|---|---|
| agent_id | str | Yes | none | ADR-001 section 6.2 |
| name | str | Yes | none | ADR-001 section 6.2 |
| version | str | Yes | none | ADR-001 section 6.2 |
| capabilities | tuple of str | Yes | none | ADR-001 section 6.2 |
| supported_task_types | tuple of str | Yes | none | ADR-001 section 6.2 |
| protocol_versions | tuple of str | Yes | none | ADR-002 section 8.1 |
| enabled | bool | No | False | ADR-002 section 8.1 |
| available | bool | No | False | ADR-001 section 6.2 |

## Validation Rules

- Required strings and string list items must not be empty, unless a rule below says otherwise.
- `agent_id` is `AG-01` to `AG-08`.
- `capabilities`, `supported_task_types`, and `protocol_versions` have at least one item and no duplicates.
- `protocol_versions` use the `major.minor` form.

## Proposed Decisions

- AG-DEC-001: `enabled` is false by default.
- AG-DEC-002: `available` is false by default.
- AG-DEC-003: at least one capability.
- AG-DEC-004: at least one supported task type.

## Pending Decisions

- Capability and task type vocabulary.
- Format of the agent `version`.
