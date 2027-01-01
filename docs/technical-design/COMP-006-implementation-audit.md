# COMP-006 Implementation Audit

**Audit date:** 2027-01-01  
**Branch reviewed:** `comp-006-design`  
**Pull request:** [#20](https://github.com/voltex-nexora/devora/pull/20)  
**Scope:** Static review of the Communication Layer implementation, unit tests, technical design, and ADR-002. This is not an independent runtime test run.

## Summary

The in-process Communication Layer is implemented and its existing CI run is green. The current implementation is not yet ready for final acceptance. The gaps below must remain visible rather than being represented as completed work.

## Verified implementation

- Per-agent bound channels and duplicate-registration protection.
- Incoming message size, sender, registry, protocol-version, schema, task, and attempt checks.
- Processed-message deduplication backed by the State Manager storage.
- Per-attempt sequence ordering and sequence-gap notification.
- Outbox dispatch, assignment acknowledgement, execution, cancellation, and approval-response routing.
- Acknowledgement and execution timeout notification.
- Tests cover the above behaviors, including duplicate delivery after a new layer instance is created.

## Findings and required follow-up

### AUD-006-001 — ADR-002 implementation status is stale
**Severity:** High  
ADR-002 section 21.1 and section 23 still say that the Communication Layer has not been built and that only message contracts are implemented. This contradicts the code and the COMP-006 TDD. Update the ADR through a documented revision after the project owner accepts the implementation-status change. Do not change the ADR's accepted decision status as a side effect.

### AUD-006-002 — Duplicate outcome semantics differ from ADR-002
**Severity:** High  
ADR-002 section 12.2 requires returning or preserving the previous processing outcome where appropriate. The implementation drops duplicate messages and logs them; it does not persist or replay a prior outcome. The TDD records this as CL-DEC-004, but that implementation choice is not yet reconciled with the accepted ADR. Either implement outcome replay or obtain and record an explicit ADR amendment before acceptance.

### AUD-006-003 — Ordering state is process-local
**Severity:** High  
Per-attempt expected sequence numbers and held messages live in memory. A restart loses this state. The TDD records CL-DEC-001, but ADR-002 requires persisted deduplication and recoverable incomplete processing. Restart recovery for ordering gaps and held messages needs an explicit, tested recovery contract; the current behavior must not be described as durable ordering.

### AUD-006-004 — Timeout scope is narrower than ADR-002
**Severity:** Medium  
The implementation exposes acknowledgement and execution timeouts. ADR-002 section 12.3 also lists result-submission and communication-processing timeouts. The TDD records CL-DEC-003 as a proposed scope interpretation. Confirm and formally record this deviation or implement the additional timeout boundaries.

### AUD-006-005 — Integration acceptance remains outstanding
**Severity:** High  
The current unit tests use a test inbox and directory. They do not establish production integration with COMP-002's Orchestrator inbox, COMP-003's Agent Directory, and COMP-009's approval flow. Add integration tests using the actual component adapters when available, including approval authorization and cancellation races.

### AUD-006-006 — Independent review and fresh validation are outstanding
**Severity:** Medium  
PR #20 has no submitted reviews. The recorded CI run passed, but this audit did not execute a fresh local test suite. Require an independent reviewer for `layer.py` and `validation.py`, then rerun the full CI matrix on the final head SHA.

## Progress update (2027-01-01)

- The stale ADR-002 implementation-status statement has been corrected without changing the accepted protocol requirements.
- The TDD now records that implementation choices do not amend ADR-002 by themselves.
- Ordering cursor and held messages are persisted in SQLite; startup recovery and database-reopen tests have been added. The Orchestrator must call `recover_pending()` at startup.
- The latest CI run is still being verified; do not treat the new persistence work as passed until both Python jobs complete successfully.

## Acceptance gate

COMP-006 should remain **Implemented — Review Pending**, not Completed, until:
1. Duplicate-outcome semantics are reconciled with ADR-002 or formally amended.
2. Timeout-scope requirements are reconciled with ADR-002.
3. The COMP-002 startup path calls `recover_pending()` and integration tests cover real COMP-002/003/009 boundaries (these components are not yet implemented in this branch).
4. An independent review is completed.
5. CI passes on the final commit.
6. The project owner accepts the TDD and implementation.

## Scope boundary

This audit does not authorize merging PR #20, closing Issue #7, or changing accepted ADR decisions.