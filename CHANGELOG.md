# Changelog

## [Unreleased]

### Added

- COMP-006 Communication Layer: in-process channels, sender and message checks, duplicate and ordering handling, outbox dispatch, and timeouts.
- COMP-005 State Manager: transition rules, guards, audit events, and SQLite storage with an outbox.
- Acceptance of ADR-001 to ADR-003, the COMP-001 design and model documents; approval policy decisions in ADR-006.
- Approval binding fields, recovery queries, ownership boundaries, and blank database path rejection.
- Task model format rules for `task_type` and `resources`, and default sources in the model documents.
- Stricter model checks: assignment for `VALIDATING` and `COMPLETED` tasks, `resume_state` values, and message direction.
- Proposed decisions APR-DEC-003 (requester), AG-DEC-005 (agent version), and RISK-DEC-001 (risk levels).
- COMP-001 configuration, serialization, interface contracts, and CI workflow.
- COMP-001 shared data models (task, workflow, agent, message, approval, audit event) with tests.
- COMP-001 Core Engine technical design (proposed).
- ADR-003: Workflow State & Lifecycle Management.
- ADR-002: Agent Communication Protocol (v0.3.0-dev) with a formal message JSON Schema.
- Documentation index, contribution guide, security policy, and issue and pull request templates.
- ADR-001: parallel execution, task states, and recovery requirements.

### Changed
- State definitions now live only in ADR-003; ADR-001, ADR-002, and the System Architecture reference it.
- README and documentation index updated with ADR-003 links.
- README restructured with navigation, project status, and roadmap.
- Aligned components and control flow between ADR-001 and the System Architecture.

### Fixed
- ADR-003: human escalation for persistent task failures.
- ADR-001: task fields used by ADR-003; outdated ADR-002 wording. ADR-002: link to ADR-003.
- ADR-003: replacement tasks so a replanned workflow can complete; rules for partial results and blocked progress.
- Aligned retry behavior, planning responsibility, and ADR references across documents.
- Corrected the outdated ADR-003 title and filename references.
- Removed duplicate workflow and task state definitions outside ADR-003.
