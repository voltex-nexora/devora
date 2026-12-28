# COMP-001 Model: Approval

**Status:** Proposed  
**Review Status:** Pending  
**Code:** `src/voltex_devora/core/models/approval.py`  
**Parent:** [COMP-001 Technical Design](../COMP-001-core-engine-tdd.md)

An approval request, the human decision, and the Orchestrator record.

All models reject unknown fields, do not coerce types, and are immutable. Use `evolve` to make a validated copy. The `Source` column names where a field comes from; **Proposed** means no ADR defines it yet.

## Fields

### ApprovalRequest

| Field | Type | Required | Default | Source |
|---|---|---|---|---|
| approval_id | str | Yes | none | ADR-002 section 7.7 |
| operation | str | Yes | none | ADR-002 section 7.7 |
| target | str | Yes | none | ADR-002 section 7.7 |
| description | str | Yes | none | ADR-002 section 7.7 |
| requested_by | str | Yes | none | ADR-002 section 7.7 |

### ApprovalDecision

| Field | Type | Required | Default | Source |
|---|---|---|---|---|
| approval_id | str | Yes | none | ADR-002 section 7.8 |
| decision | one of: approved, rejected | Yes | none | ADR-002 section 7.8 |
| operation | str | Yes | none | ADR-002 section 7.8 |
| target | str | Yes | none | ADR-002 section 7.8 |
| decision_by | str | Yes | none | ADR-002 section 7.8 |
| decision_timestamp | UTC datetime | Yes | none | ADR-002 section 7.8 |
| expires_at | UTC datetime | Yes | none | ADR-002 section 7.8 |
| reason | str or None | No | None | ADR-002 section 7.8 |

### ApprovalRecord

| Field | Type | Required | Default | Source |
|---|---|---|---|---|
| request | ApprovalRequest | Yes | none | **Proposed** |
| attempt_id | str | Yes | none | ADR-002 section 7.8 |
| risk_level | str | Yes | none | ADR-002 section 7.7 |
| decision | ApprovalDecision or None | No | None | **Proposed** |

## Validation Rules

- Required strings and string list items must not be empty, unless a rule below says otherwise.
- `decision_by` matches `USER-` followed by letters, digits, `_`, or `-`.
- Timestamps are timezone-aware UTC and `expires_at` is after `decision_timestamp`.
- `reason` is omitted when unused, never null.
- In a record, the decision's `approval_id`, `operation`, and `target` match the request.

## Proposed Decisions

- APR-DEC-001: only human approver IDs (`USER-...`).
- APR-DEC-002: `expires_at` after `decision_timestamp`.
- The `ApprovalRecord` model itself.

## Pending Decisions

- Allowed `risk_level` values, approver roles, and expiry duration (ADR-006).
- Authenticating the approver and checking expiry at execution time (COMP-009).
