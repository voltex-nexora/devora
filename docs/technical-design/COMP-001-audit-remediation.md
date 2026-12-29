# COMP-001 Audit Remediation Record

**Component:** COMP-001 Core Engine  
**Status:** Completed  
**Branch:** `fix/comp-001-audit-remediation`  
**Baseline:** `main` after COMP-001 implementation merge

This record tracks the final consistency review. It does not mark proposed architecture decisions as approved.

## Audit findings and disposition

| Area | Finding | Remediation / disposition |
|---|---|---|
| Six model contracts | The earlier documentation check covered field names and requiredness only. | PR #5 adds automated parity checks for field inventory, requiredness, documented types, and default values across all six model modules. Validation-rule semantics still require targeted behavior tests and architectural review; they are not inferred from prose tables. |
| Audit events | ADR-003's generic audit sentence can be read as requiring task and attempt IDs for workflow-level transitions too; task attempt ID can be absent before an attempt exists. | Use the discriminated event shape: workflow events carry workflow state context; task events carry task context; task `attempt_id` is nullable only when no attempt has yet been created. ADR-003 section 21 and the event model document have been updated to scope task/attempt identifiers correctly; the clarification remains Proposed pending architectural sign-off. |
| Configuration | Defaults and limits are implementation defaults, not approved deployment policy. | Keep them explicit and validated; operators must override for deployment needs. No production capacity or timeout guarantee is implied by these defaults. |
| Serialization | Lone surrogate text was rejected only when a byte limit was supplied; public codec error behavior needed consistency. | UTF-8 encodability is now checked regardless of whether `max_bytes` is supplied. Public decoders normalize malformed input and validation failures to `SerializationError`; unsupported message versions retain `UnsupportedVersionError`. |
| Interfaces | Protocol conformance existed, but transaction rollback and idempotency behavior had limited executable coverage. | Add tests for rollback on arbitrary exceptions, duplicate message processing, and duplicate task insertion, in addition to the version-conflict test. |
| ADR consistency | ADR-002/003 reference ADR-006, but the approval policy document was missing. | Add ADR-006 as a Proposed policy framework. It explicitly blocks protected operations until roles, risk categories, expiry, revocation, and identity requirements are formally approved. |
| TDD acceptance | Automated checks cover implementation mechanics, not architectural approval. | Keep implementation readiness separate from architecture sign-off. Do not change ADR/TDD status to Accepted until owners review and approve open decisions. |

## Sign-off

Approved by the project owner on 2026-12-29. The review was assisted by Claude, which also wrote much of the content, so it was not an independent review.

ADR-001, ADR-002, ADR-003, the TDD, and the six model documents are Accepted. ADR-006 remains Proposed until COMP-002, COMP-006, and COMP-009 integration tests exist. Configuration defaults are confirmed as the initial baseline, not as production capacity guarantees.
