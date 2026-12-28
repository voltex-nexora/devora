# VOLTEX DEVORA — ADR-006: Human Control & Approval Model

**ADR ID:** VD-ADR-006  
**Title:** Human Control & Approval Model  
**Project:** VOLTEX DEVORA  
**Document Version:** 0.1.0-dev  
**Status:** Proposed  
**Review Status:** Pending  
**Decision Type:** Security & Governance  
**Related Documents:** ADR-001, ADR-002, ADR-003, COMP-001 Approval Model

---

## 1. Context

ADR-001, ADR-002, ADR-003, and the COMP-001 approval contracts require a consistent policy for protected operations. The system must not infer authorization from an agent message, and approval must remain bound to the exact operation being authorized.

This ADR records the policy boundary and the decisions that must be completed before approval behavior is implemented. It is intentionally **Proposed**; it does not grant permissions or approve a production policy.

## 2. Scope

This ADR defines the approval-policy responsibilities and the minimum contract expected by components. It does not implement approval workflow, identity management, credential storage, or user-interface behavior.

## 3. Security Principles

1. Deny by default: a protected operation is not executed unless an applicable approval is valid.
2. Separate identity from authority: an authenticated actor is not automatically authorized to approve every operation.
3. Approval is explicit, attributable, time-bounded, and auditable.
4. Approval is bound to an immutable operation description, target, workflow, task, and attempt.
5. An approval cannot be reused for a different operation, target, task, or attempt.
6. An agent cannot approve its own protected operation.
7. A message field such as `decision_by` is data, not proof of identity. The receiving component must bind it to an authenticated principal.
8. Missing, expired, revoked, ambiguous, or mismatched approval means deny.

## 4. Component Responsibilities

| Component | Responsibility |
|---|---|
| COMP-001 Core Engine | Shared approval request, response, and record data contracts |
| COMP-002 Orchestrator | Coordinate the approval gate and prevent execution before authorization |
| COMP-006 Communication Layer | Authenticate/bind message sender context and reject spoofed identities |
| COMP-009 Human Control Interface | Present requests and capture authenticated human decisions |
| COMP-010 Observability | Persist security-relevant audit records without secrets |

No component may bypass the approval gate by directly invoking a protected operation.

## 5. Approval Binding

An approval record must be associated with:
- approval identifier;
- workflow identifier;
- task identifier;
- active attempt identifier;
- operation/action identifier;
- target/resource identifier or canonical target description;
- requester identity;
- decision and authenticated decision-maker identity;
- creation and expiry timestamps;
- decision timestamp and reason, where supplied.

The approval contract must reject a decision whose binding does not match the pending request.

## 6. Lifecycle

The intended lifecycle is:

1. The component identifies a protected operation before execution.
2. The Orchestrator creates a request bound to the current attempt and operation.
3. COMP-009 presents the request to an authenticated human approver.
4. The decision is authenticated, validated against the request binding, and persisted.
5. The Orchestrator rechecks expiry, binding, and active attempt immediately before execution.
6. Rejection, expiry, cancellation, attempt replacement, or binding mismatch prevents execution.
7. A retry or replacement attempt requires a new approval.

## 7. Policy Decisions Requiring Formal Review

The following values must be decided by the project owner/security review; this ADR deliberately does not invent them:

- approver roles and role-to-operation permissions;
- separation-of-duties requirements and whether dual approval is required;
- protected-operation taxonomy and risk levels;
- approval expiry durations and maximum request lifetime;
- emergency/break-glass process, if any;
- revocation rules after approval but before execution;
- identity provider and authentication assurance requirements;
- retention and privacy requirements for decision records;
- behavior when the approval service is unavailable.

Until these decisions are approved, the safe behavior is to deny protected operations.

## 8. Acceptance Criteria

This ADR is ready for acceptance only when:
1. The role and permission matrix is reviewed.
2. Protected-operation categories and risk levels are agreed.
3. Expiry, revocation, and emergency behavior are defined.
4. Authenticated principal binding is specified.
5. Retention and privacy requirements are agreed.
6. COMP-001 approval model fields and validation match this ADR.
7. COMP-002/006/009 integration tests prove approval cannot be bypassed or replayed.

## 9. Status

**Decision Status:** Proposed  
**Review Status:** Pending  
**Implementation Status:** Not Started

This ADR is a policy framework for review, not an authorization to execute protected operations.
