"""Approval data contracts (ADR-002 sections 7.7 and 7.8).

Deciding whether an operation may run, including expiry at execution time,
belongs to COMP-009.
"""

from enum import StrEnum
from typing import Annotated, Any, Literal, Self

from pydantic import Field, model_validator

from voltex_devora.core.models.base import DevoraModel, NonEmptyStr, UtcDatetime, WireModel

# An allowlist: any ID that is not a human approver ID is rejected.
HumanId = Annotated[str, Field(pattern=r"^USER-[A-Za-z0-9_-]+$")]


# APR-DEC-003: who initiated the request. It need not equal the message sender.
RequesterId = Annotated[str, Field(pattern=r"^(ORCHESTRATOR|AG-0[1-8])$")]


class RiskLevel(StrEnum):
    """RISK-DEC-001, proposed until ADR-006 is written."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class ApprovalRequest(DevoraModel):
    approval_id: NonEmptyStr
    operation: NonEmptyStr
    target: NonEmptyStr
    description: NonEmptyStr
    requested_by: RequesterId

    def evolve(self, **changes: Any) -> Self:
        """Return a changed copy. The original requester is preserved (APR-DEC-003)."""
        changed = super().evolve(**changes)
        if changed.requested_by != self.requested_by:
            raise ValueError("requested_by cannot be changed")
        return changed


class ApprovalDecision(WireModel):
    omit_when_none = frozenset({"reason"})

    approval_id: NonEmptyStr
    decision: Literal["approved", "rejected"]
    operation: NonEmptyStr
    target: NonEmptyStr
    decision_by: HumanId
    decision_timestamp: UtcDatetime
    expires_at: UtcDatetime
    reason: NonEmptyStr | None = None

    @model_validator(mode="after")
    def _check_decision(self) -> Self:
        if self.expires_at <= self.decision_timestamp:
            raise ValueError("expires_at must be after decision_timestamp")
        return self


class ApprovalRecord(DevoraModel):
    """A request, its decision if any, and Orchestrator-assigned context."""

    request: ApprovalRequest
    # Binding required by ADR-006 section 5, assigned by the Orchestrator.
    workflow_id: NonEmptyStr
    task_id: NonEmptyStr
    attempt_id: NonEmptyStr
    created_at: UtcDatetime
    risk_level: RiskLevel
    decision: ApprovalDecision | None = None

    def evolve(self, **changes: Any) -> Self:
        """Return a changed copy. The original requester is preserved (APR-DEC-003)."""
        changed = super().evolve(**changes)
        if changed.request.requested_by != self.request.requested_by:
            raise ValueError("requested_by cannot be changed")
        return changed

    @model_validator(mode="after")
    def _decision_matches_request(self) -> Self:
        if self.decision is not None:
            if self.decision.decision_timestamp < self.created_at:
                raise ValueError("decision_timestamp is before the request was created")
            for field in ("approval_id", "operation", "target"):
                if getattr(self.decision, field) != getattr(self.request, field):
                    raise ValueError(f"decision {field} does not match the request")
        return self
