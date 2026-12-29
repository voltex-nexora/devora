# COMP-001 Model: Approval

**Status:** Proposed  
**Review Status:** Pending  
**Code:** `src/voltex_devora/core/models/approval.py`  
**Parent:** [COMP-001 Technical Design](../COMP-001-core-engine-tdd.md)

An approval request, the human decision, and the Orchestrator record.

All models reject unknown fields, do not coerce types, and are immutable. Use `evolve` to make a validated copy. `Field source` names the document that defines the field. `Default source` names the document that defines the default value. **Proposed** means no ADR defines it yet. `-` means the field is required and has no default.

## Fields

### ApprovalRequest

| Field | Type | Required | Default | Field source | Default source |
|---|---|---|---|---|---|
| approval_id | str | Yes | none | ADR-002 section 7.7 | - |
| operation | str | Yes | none | ADR-002 section 7.7 | - |
| target | str | Yes | none | ADR-002 section 7.7 | - |
| description | str | Yes | none | ADR-002 section 7.7 | - |
| requested_by | str | Yes | none | ADR-002 section 7.7 | - |

### ApprovalDecision

| Field | Type | Required | Default | Field source | Default source |
|---|---|---|---|---|---|
| approval_id | str | Yes | none | ADR-002 section 7.8 | - |
| decision | one of: approved, rejected | Yes | none | ADR-002 section 7.8 | - |
| operation | str | Yes | none | ADR-002 section 7.8 | - |
| target | str | Yes | none | ADR-002 section 7.8 | - |
| decision_by | str | Yes | none | ADR-002 section 7.8 | - |
| decision_timestamp | UTC datetime | Yes | none | ADR-002 section 7.8 | - |
| expires_at | UTC datetime | Yes | none | ADR-002 section 7.8 | - |
| reason | str or None | No | None | ADR-002 section 7.8 | Message schema (optional, omitted when unused) |

### ApprovalRecord

| Field | Type | Required | Default | Field source | Default source |
|---|---|---|---|---|---|
| request | ApprovalRequest | Yes | none | **Proposed** | - |
| workflow_id | str | Yes | none | ADR-006 section 5 | - |
| task_id | str | Yes | none | ADR-006 section 5 | - |
| attempt_id | str | Yes | none | ADR-002 section 7.8 | - |
| created_at | UTC datetime | Yes | none | ADR-006 section 5 | - |
| risk_level | RiskLevel | Yes | none | ADR-002 section 7.7 | - |
| decision | ApprovalDecision or None | No | None | **Proposed** | **Proposed** (no decision yet) |

## Validation Rules

- Required strings and string list items must not be empty, unless a rule below says otherwise.
- `requested_by` is `ORCHESTRATOR` or `AG-01` to `AG-08` (APR-DEC-003). Stricter than the JSON Schema.
- `risk_level` is `LOW`, `MEDIUM`, `HIGH`, or `CRITICAL` (RISK-DEC-001).
- `decision_by` matches `USER-` followed by letters, digits, `_`, or `-`.
- Timestamps are timezone-aware UTC and `expires_at` is after `decision_timestamp`.
- `reason` is omitted when unused, never null.
- In a record, the decision's `approval_id`, `operation`, and `target` match the request.
- In a record, `decision_timestamp` is not before `created_at`.
- The expiry time is `decision.expires_at`. A pending request has none; its timeout comes from `approval_timeout_seconds`.

## Proposed Decisions

- APR-DEC-001: only human approver IDs (`USER-...`).
- APR-DEC-002: `expires_at` after `decision_timestamp`.
- APR-DEC-003: requester and sender identity, described below.
- RISK-DEC-001: the four risk levels below.
- The `ApprovalRecord` model itself.

**APR-DEC-003: requester and sender identity**

`requested_by` is the original requester. The message `sender` is who sent the current message.

- When an agent sends an approval request, `requested_by` is that agent's ID. When the Orchestrator initiates one, it is `ORCHESTRATOR`.
- The two IDs are the same when the original requester sends the message. In a forwarded or relayed message, `sender` may differ and `requested_by` stays unchanged.
- `requested_by` is immutable once the request is created. `evolve` on `ApprovalRequest` and `ApprovalRecord` refuses to change it.

**Enforcement**

| Component | Responsibility |
|---|---|
| COMP-001 | Defines the immutable field contract |
| COMP-005 | Keeps stored records immutable and keeps version history |
| COMP-006 | Rejects a request sent by an agent whose `requested_by` is not its own ID |

- The message model does not compare `requested_by` with `sender`.
- Protocol 0.1 only allows `approval_request` from an agent to `ORCHESTRATOR` (ADR-002 section 7), so it cannot carry a forwarded request. Forwarding needs an ADR-002 change, which must also say how COMP-006 recognizes a relayed request.
- `model_copy` and building a new object are not covered by the `evolve` check.

**RISK-DEC-001: risk levels**

| Value | Meaning |
|---|---|
| LOW | Low impact |
| MEDIUM | Moderate impact |
| HIGH | High impact |
| CRITICAL | Very high impact |

The Orchestrator assigns the level. An agent must not set or lower it (ADR-002 section 7.7).

## Pending Decisions

- Final approval of APR-DEC-003 and RISK-DEC-001 after checking them against ADR-006, which is not written yet.
- Approver roles and expiry duration (ADR-006).
- Authenticating the approver and checking expiry at execution time (COMP-009).
