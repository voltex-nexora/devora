# COMP-006 Implementation Audit

**Audit date:** 2027-01-01  
**Branch reviewed:** `comp-006-design`  
**Pull request:** [#20](https://github.com/voltex-nexora/devora/pull/20)  
**Scope:** Static review of the Communication Layer implementation, unit tests, technical design, and ADR-002. This is not an independent runtime test run.

## Summary

The in-process Communication Layer and durable ordering recovery are implemented. CI passed on commit `3778f8c7abadf2494b2ef46546c85931c6016a9f` (Python 3.12, Python 3.13, schema validation, tests, and wheel build). The component is not yet ready for final acceptance; unresolved ADR conformance and integration gaps remain.

## Verified implementation

- Per-agent bound channels and duplicate-registration protection.
- Incoming message size, sender, registry, protocol-version, schema, task, and attempt checks.
- Processed-message deduplication backed by the State Manager storage.
- Per-attempt sequence ordering and sequence-gap notification.
- Durable SQLite storage for expected sequence cursors and held messages, with schema-v1-to-v2 migration.
- Startup recovery that revalidates the sender and active attempt, discarding held messages for cancelled or stale attempts.
- Outbox dispatch, assignment acknowledgement, execution, cancellation, and approval-response routing.
- Acknowledgement and execution timeout notification.
- Tests cover the above behaviors, including SQLite database reopen, held-message recovery, cancelled-attempt recovery, and schema migration.

## Findings and required follow-up

### AUD-006-001 — ADR-002 implementation status is stale
**Severity:** Resolved  
ADR-002 section 21.1 and section 23 now accurately record that the initial COMP-006 implementation exists and that conformance and acceptance remain pending. The accepted protocol requirements and decision status were not changed.

### AUD-006-002 — Duplicate outcome semantics differ from ADR-002
**Severity:** High  
ADR-002 section 12.2 requires returning or preserving the previous processing outcome where appropriate. The implementation drops duplicate messages and logs them; it does not persist or replay a prior outcome. The TDD records this as CL-DEC-004, but that implementation choice is not yet reconciled with the accepted ADR. Either implement outcome replay or obtain and record an explicit ADR amendment before acceptance.

### AUD-006-003 — Ordering state is process-local
**Severity:** Resolved in implementation; startup integration pending  
Per-attempt expected sequence numbers and held messages are now persisted in SQLite. `CommunicationLayer.recover_pending()` restores held messages and resumes gap timers after restart. Tests reopen the SQLite database between deliveries. COMP-002 must call `recover_pending()` during startup; that integration remains pending because COMP-002 is not yet implemented.

### AUD-006-004 — Timeout scope is narrower than ADR-002
**Severity:** Medium  
The implementation exposes acknowledgement and execution timeouts. ADR-002 section 12.3 also lists result-submission and communication-processing timeouts. The TDD records CL-DEC-003 as a proposed scope interpretation. Confirm and formally record this deviation or implement the additional timeout boundaries.

### AUD-006-005 — Integration acceptance remains outstanding
**Severity:** High  
The current unit tests use a test inbox and directory. They do not establish production integration with COMP-002's Orchestrator inbox, COMP-003's Agent Directory, and COMP-009's approval flow. Add integration tests using the actual component adapters when available, including approval authorization and cancellation races.

### AUD-006-006 — Independent review is outstanding
**Severity:** Medium  
PR #20 has no submitted independent reviews. CI passed on commit `3778f8c7abadf2494b2ef46546c85931c6016a9f`, including Python 3.12, Python 3.13, schema validation, tests, and wheel build. A reviewer is still required for `layer.py` and `validation.py`. Require an independent reviewer for `layer.py` and `validation.py`, then rerun the full CI matrix on the final head SHA.

## Progress update (2027-01-01)

- The stale ADR-002 implementation-status statement has been corrected without changing the accepted protocol requirements.
- The TDD now records that implementation choices do not amend ADR-002 by themselves.
- Ordering cursor and held messages are persisted in SQLite; startup recovery and database-reopen tests have been added. The Orchestrator must call `recover_pending()` at startup.
- CI passed on commit `3778f8c7abadf2494b2ef46546c85931c6016a9f` across both supported Python versions and the package build.

## Acceptance gate

COMP-006 should remain **Implemented — Review Pending**, not Completed, until:
1. Duplicate-outcome semantics are reconciled with ADR-002 or formally amended.
2. Timeout-scope requirements are reconciled with ADR-002.
3. The COMP-002 startup path calls `recover_pending()` and integration tests cover real COMP-002/003/009 boundaries (these components are not yet implemented in this branch).
4. An independent review is completed.
5. CI passes on the final commit after all remaining changes.
6. The project owner accepts the TDD and implementation.

## Scope boundary

This audit does not authorize merging PR #20, closing Issue #7, or changing accepted ADR decisions.