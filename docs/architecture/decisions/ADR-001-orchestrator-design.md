
# VOLTEX DEVORA — ADR-001: Orchestrator Design

**ADR ID:** VD-ADR-001  
**Title:** Orchestrator Design  
**Project:** VOLTEX DEVORA  
**Organization:** VOLTEX NEXORA  
**Document Version:** 0.2.0-dev  
**Status:** Proposed  
**Decision Type:** Core Architecture  
**Related Document:** `docs/architecture/system-architecture.md`

---

## 1. Context

VOLTEX DEVORA is designed as a modular multi-agent software engineering platform.

The system consists of eight specialized agents responsible for different engineering activities, including planning, architecture, coding, dependency management, code review, security assessment, testing, and release documentation.

These agents require a central coordination mechanism to manage their execution and maintain workflow consistency.

The Orchestrator will serve as the central control component responsible for coordinating agents, managing tasks, tracking execution states, and enforcing human approval requirements.

This ADR defines the proposed design and responsibilities of the Orchestrator.

## 2. Decision

DEVORA will use a centralized Orchestrator architecture.

The Orchestrator will coordinate all agent activities through standardized interfaces and controlled workflow execution.

Agents will not independently control the overall workflow or directly modify another agent's internal state.

The Orchestrator will remain responsible for workflow decisions and execution coordination.

The initial implementation will follow a modular design so that internal components can evolve independently.

Workflow execution will support both sequential and parallel task execution. Independent tasks (no unresolved dependencies and no resource conflicts) may run concurrently. A resource conflict exists when two tasks need to write to the same file, branch, environment, or configuration. Concurrency must not violate dependency ordering, state consistency, or approval requirements.

## 3. Core Responsibilities

The Orchestrator will be responsible for:

1. Receiving user requests.
2. Initializing workflows.
3. Coordinating task planning.
4. Managing task dependencies.
5. Selecting appropriate agents.
6. Assigning tasks to agents.
7. Tracking task and workflow states.
8. Receiving and validating agent results.
9. Coordinating review and verification cycles.
10. Handling failures and controlled retries.
11. Managing human approval checkpoints.
12. Aggregating final results.
13. Generating workflow execution reports.
14. Coordinating concurrent task execution while enforcing dependency ordering and resource conflict rules.
15. Ensuring idempotent handling of task assignments and state updates.

The Orchestrator must not replace the specialized responsibilities of individual agents.

## 4. Internal Components

The Orchestrator will coordinate the following logical components.

| Component | Responsibility | Architecture Reference |
|---|---|---|
| Workflow Controller | Manages the workflow lifecycle inside the Orchestrator | COMP-002 |
| Task Scheduler | Determines task execution order | COMP-002 |
| Dependency Manager | Tracks dependencies and detects cycles | COMP-002 |
| Agent Registry | Maintains agent identities and capabilities | COMP-003 |
| Task Manager | Creates and manages tasks | COMP-004 |
| State Manager | Maintains workflow and task states | COMP-005 |
| Communication Layer | Routes structured messages | COMP-006 |
| Execution Manager | Controls tool and task execution | COMP-007 |
| Verification Layer | Validates agent outputs | COMP-008 |
| Human Control Interface | Handles approval checkpoints | COMP-009 |
| Observability Layer | Records workflow events | COMP-010 |

All components use the shared models and interfaces of the Core Engine (COMP-001).

These are logical responsibilities. They do not require separate processes or services in the initial implementation.

The Communication Layer carries structured, schema-validated messages. The message schema, envelope, and transport will be defined in ADR-002.

The Task Scheduler must support a configurable concurrency limit. It must not schedule tasks with unresolved dependencies or conflicting resources, and must reject dependency cycles. The State Manager must apply state updates atomically and serialize conflicting writes to the same record.

## 5. High-Level Control Flow

The proposed execution flow is:

```text
USER REQUEST
     |
     v
ORCHESTRATOR: initialize workflow
     |
     v
PLANNER AGENT: analyze and decompose
     |
     v
TASK MANAGER: create tasks
     |
     v
TASK SCHEDULER: pick eligible tasks  <-------------+
     |                                             |
     v                                             |
AGENT ASSIGNMENT (from Agent Registry)             |
     |                                             |
     v                                             |
APPROVAL (before any sensitive operation)          |
     |               \                             |
  approved or        rejected: do not execute,     |
  not required       replan or cancel              |
     |                                             |
     v                                             |
AGENT EXECUTION                                    |
     |                                             |
     v                                             |
RESULT VALIDATION -- invalid --> RETRY CHECK ------+
     |                               ^      (within limit)
   valid                             |
     |                               |
     v                               |
REVIEW, SECURITY, TESTING -- failed -+
     |
   passed                      RETRY CHECK: limit
     |                         exceeded --> escalate
     v                         to human
FINAL APPROVAL WHEN REQUIRED
     |
     v
RESULT AGGREGATION
     |
     v
FINAL REPORT
```

This is a conceptual control flow. Exact interfaces and execution mechanisms will be finalized during implementation.

## 6. Agent Coordination Model

The Orchestrator will coordinate eight specialized agents.

| Agent ID | Agent | Assigned Responsibility |
|---|---|---|
| AG-01 | Planner / Spec Agent | Requirements analysis and task decomposition |
| AG-02 | Architect Agent | System design and technical specifications |
| AG-03 | Coder Agent | Code generation and implementation |
| AG-04 | Dependency / Infra Agent | Dependencies and development environment |
| AG-05 | Reviewer Agent | Code quality and review |
| AG-06 | Security Agent | Security assessment |
| AG-07 | QA / Test Agent | Testing and verification |
| AG-08 | Release / Docs Agent | Documentation and release preparation |

### 6.1 Assignment Rules

- Every task must have a unique identifier.
- Tasks must have a clearly defined objective.
- Agent selection must be based on declared capabilities.
- Each task must specify expected outputs.
- Agents must operate within their assigned responsibilities.
- Task results must return to the Orchestrator.
- The Orchestrator must record execution outcomes.

### 6.2 Agent Availability

The Agent Registry will maintain information about:

- Agent ID.
- Agent name.
- Agent version.
- Declared capabilities.
- Availability status.
- Supported task types.

The initial implementation may use an in-process registry.

## 7. Task Management

Every task should contain the following information:

| Field | Description |
|---|---|
| Task ID | Unique task identifier |
| Workflow ID | Parent workflow identifier |
| Description | Task objective |
| Assigned Agent | Responsible agent |
| Dependencies | Required preceding tasks |
| Priority | Execution priority |
| Status | Current task state |
| Expected Output | Required result |
| Retry Count | Number of execution attempts |

### 7.1 Task Assignment

The Orchestrator will:

1. Receive tasks from the planning process.
2. Validate task definitions.
3. Check task dependencies.
4. Identify a suitable agent.
5. Assign eligible tasks.
6. Track execution progress.
7. Collect task results.

Tasks with unresolved dependencies must not be executed.

## 8. Workflow State Management

The Orchestrator will coordinate workflow states.

| State | Description |
|---|---|
| CREATED | Workflow initialized |
| PLANNING | Requirements and tasks being prepared |
| READY | Workflow ready for execution |
| RUNNING | Agents executing tasks |
| REVIEW | Outputs undergoing review |
| VERIFICATION | Testing and validation |
| WAITING_APPROVAL | Human decision required |
| COMPLETED | Workflow successfully completed |
| FAILED | Workflow execution failed |
| CANCELLED | Workflow cancelled |

### 8.1 State Management Rules

- Every workflow must have a valid current state.
- State changes must be validated.
- Every state transition must be recorded.
- Failed workflows must retain their execution history.
- Cancelled workflows must not continue normal execution.
- Completed workflows must contain a final execution result.

### 8.2 Task States

| State | Description |
|---|---|
| PENDING | Waiting for dependencies |
| READY | Eligible for scheduling |
| WAITING_APPROVAL | Human decision required |
| RUNNING | Assigned agent executing |
| VALIDATING | Result under validation, review, or testing |
| COMPLETED | Result accepted |
| FAILED | Retry limit exceeded or non-recoverable error |
| CANCELLED | Cancelled or rejected |

A retried task returns to READY with a new attempt ID.

Detailed transition rules will be defined in the Workflow State Management specification.

## 9. Result Validation and Feedback

The Orchestrator must validate agent results before using them in subsequent workflow stages.

Validation should consider:

- Required output fields.
- Task completion status.
- Expected output format.
- Relevant acceptance criteria.
- Reported errors.
- Verification evidence.

### 9.1 Feedback Process

When an output does not satisfy its acceptance criteria:

1. The Orchestrator records the validation result.
2. The relevant findings are associated with the task.
3. A correction task is created when appropriate.
4. The task is routed to the responsible agent.
5. The updated result is validated again.

### 9.2 Retry Control

- Retry limits must be configurable.
- Repeated failures must be recorded.
- Unsuccessful tasks must not enter unlimited execution loops.
- Persistent failures must be escalated.
- Critical unresolved issues must be reported for human review.

## 10. Human Approval and Control

Human supervision is a fundamental requirement of DEVORA.

The Orchestrator must enforce approval checkpoints for operations that require human authorization.

Examples include:

- Production deployment.
- Destructive repository modifications.
- Sensitive configuration changes.
- External operations with significant consequences.

### 10.1 Approval Rules

- Approval requests must identify the requested operation.
- Approval status must be recorded.
- Approval must be obtained before a sensitive operation is executed.
- Rejected operations must not proceed; the workflow returns to PLANNING for an alternative, or moves to CANCELLED.
- Agents must not bypass approval requirements.
- Approval decisions must remain traceable.

The detailed permission model will be defined in ADR-006.

## 11. Error Handling and Recovery

The Orchestrator must provide controlled error handling.

Expected error categories include:

- Invalid task definitions.
- Agent execution failures.
- Communication failures.
- Timeouts.
- Invalid agent outputs.
- Dependency failures.
- Verification failures.

### 11.1 Recovery Principles

- Errors must be associated with the relevant workflow and task.
- Recoverable failures may be retried within configured limits.
- Non-recoverable failures must be reported.
- Workflow state must remain consistent.
- Recovery actions must be logged.
- Critical failures may require human intervention.
- Workflow and task state must be persisted so that execution can resume after an Orchestrator restart.
- Each task attempt must have a unique attempt ID; late or duplicate results from old attempts must be ignored.

## 12. Security Requirements

The Orchestrator must follow these security principles:

1. Least-privilege access.
2. Validated agent inputs and outputs.
3. Controlled tool execution.
4. Secure credential handling.
5. Explicit human approval for sensitive operations.
6. Traceable execution records.
7. Separation of agent responsibilities.

Agents must only receive the permissions required for their assigned tasks.

## 13. Observability and Logging

The Orchestrator must record important workflow events.

Required event information should include:

- Workflow ID.
- Task ID.
- Agent ID.
- Event type.
- Execution status.
- Timestamp.
- Error details, when applicable.
- Approval events, when applicable.

Logs should support debugging, workflow tracking, and auditability.

Sensitive credentials and secret values must never be written to logs.

## 14. Technology Considerations

This ADR defines the logical architecture, not a mandatory programming language.

Technology selection will be evaluated separately based on:

- AI and model integration requirements.
- Performance requirements.
- Resource constraints.
- Security.
- Maintainability.
- Testing support.
- Future scalability.

The initial implementation should prioritize a modular, resource-efficient design.

Programming languages and frameworks will be finalized before implementation.

## 15. Alternatives Considered

### 15.1 Independent Agent Coordination

Each agent directly coordinates with other agents.

**Reason for not selecting:**

- Increases communication complexity.
- Makes workflow tracking difficult.
- Creates distributed control responsibilities.
- Makes approval enforcement harder.

### 15.2 Fully Centralized Monolithic Implementation

All agent logic and workflow responsibilities are implemented inside one tightly coupled component.

**Reason for not selecting:**

- Reduces modularity.
- Makes independent component testing difficult.
- Increases maintenance complexity.
- Limits future extensibility.

### 15.3 Centralized Orchestration with Modular Components

A central Orchestrator controls independently defined logical components and specialized agents.

**Decision:** Selected as the proposed architecture.

**Reason:**

- Central workflow control.
- Clear responsibility boundaries.
- Easier testing and debugging.
- Controlled agent coordination.
- Future extensibility.

## 16. Consequences

### Positive Consequences

- Centralized workflow management.
- Consistent task tracking.
- Clear agent responsibilities.
- Controlled feedback and verification.
- Easier human supervision.
- Improved execution traceability.
- Modular implementation.

### Trade-offs and Risks

- The Orchestrator becomes a critical system component.
- Incorrect orchestration decisions may affect multiple agents.
- State management requires careful validation.
- Central coordination may introduce execution overhead.
- Recovery mechanisms require thorough testing.

These risks must be addressed during implementation and verification.

## 17. Implementation Plan

The proposed implementation will proceed incrementally.

| Stage | Implementation |
|---|---|
| Stage 1 | Core Orchestrator skeleton and event logging |
| Stage 2 | State management and workflow initialization |
| Stage 3 | Task Manager |
| Stage 4 | Agent Registry |
| Stage 5 | Task assignment and coordination |
| Stage 6 | Result validation |
| Stage 7 | Error handling and retry control |
| Stage 8 | Human approval mechanism |
| Stage 9 | Security controls (permissions, credentials, execution isolation) |
| Stage 10 | Integration and testing |

The first milestone will be a minimal working Orchestrator capable of receiving a task, managing its execution state, and returning a structured result.

## 18. Acceptance Criteria

This ADR may be considered ready for acceptance when:

- Orchestrator responsibilities are clearly defined.
- Agent coordination rules are documented.
- Task management requirements are established.
- Workflow state responsibilities are identified.
- Result validation requirements are defined.
- Error and retry policies are documented.
- Human approval requirements are established.
- Security and observability requirements are included.
- The proposed design aligns with the system architecture.

Implementation completion is not implied by acceptance of this ADR.

## 19. References

1. `docs/architecture/system-architecture.md`
2. ADR-002: Agent Communication Protocol
3. ADR-003: Workflow State Management
4. ADR-005: Execution Isolation Strategy
5. ADR-006: Human Approval and Permission Model

Related ADRs are planned documents and will be linked when created.

## 20. Document Status

**ADR ID:** VD-ADR-001  
**Version:** 0.2.0-dev  
**Status:** Proposed  
**Review Status:** Pending  
**Implementation Status:** Not Started

This document represents the proposed Orchestrator design for VOLTEX DEVORA.

It must undergo technical review before being marked Accepted.

Implementation must follow the approved architectural decisions and their corresponding specifications.

---

**VOLTEX DEVORA**

BUILD. ENGINEER. DELIVER.

Engineering Intelligent Software Systems.

A VOLTEX NEXORA Initiative.
