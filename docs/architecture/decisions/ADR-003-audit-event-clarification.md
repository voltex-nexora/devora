# ADR-003 Audit Event Clarification

**Related decision:** [ADR-003 — Workflow State & Lifecycle Management](ADR-003-workflow-state-lifecycle.md)  
**Status:** Proposed clarification for architectural review

ADR-003 section 21 uses a compact generic list of audit fields. Read together with the discriminated event contract in COMP-001, the fields are scoped by event entity:

| Event entity | Required identity/state context |
|---|---|
| `workflow` | `workflow_id`, `previous_state`, `requested_state` |
| `task` | `workflow_id`, `task_id`, `previous_state`, `requested_state` |

A task event's `attempt_id` identifies the execution attempt associated with the transition. It is null only for transitions that occur before an execution attempt exists (for example, initial task creation or readiness transitions). Once an attempt exists, the producer must include the active attempt identifier. Workflow-level events do not carry task- or attempt-specific identifiers.

All event types also include `trigger`, `actor`, `timestamp`, `reason`, and `accepted`. Rejected transition events must preserve the attempted transition context without changing the state record.

This clarification aligns the generic audit statement with the two concrete event variants; it does not authorize COMP-001 to validate transition legality. That remains COMP-005's responsibility.

**Review required:** incorporate this scoped wording into ADR-003 section 21 during the next full ADR revision and approve it with ADR-003. Until then, ADR-003 remains Proposed/Pending.
