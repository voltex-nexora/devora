"""Contract offered by COMP-002 to user-facing callers such as a CLI."""

from typing import Literal, Protocol, runtime_checkable

from voltex_devora.core.models.approval import ApprovalDecision, ApprovalRecord
from voltex_devora.core.models.task import Task
from voltex_devora.core.models.workflow import Workflow


@runtime_checkable
class Orchestrator(Protocol):
    """Unknown IDs raise `NotFoundError`; lost races raise `ConcurrencyConflictError`.

    A request that is not allowed in the current state raises an error defined
    by the implementing component. Callers must authenticate the actor first.
    """

    async def submit(self, request: str, *, actor: str) -> Workflow: ...

    async def get_workflow(self, workflow_id: str) -> Workflow: ...

    async def list_tasks(self, workflow_id: str) -> tuple[Task, ...]: ...

    async def pause(self, workflow_id: str, *, actor: str) -> Workflow: ...

    async def resume(self, workflow_id: str, *, actor: str) -> Workflow: ...

    async def cancel(self, workflow_id: str, *, actor: str) -> Workflow: ...

    async def decide_approval(self, decision: ApprovalDecision) -> ApprovalRecord: ...

    async def resolve_escalation(
        self, workflow_id: str, task_id: str, *, action: Literal["replace", "fail"], actor: str
    ) -> Workflow: ...
