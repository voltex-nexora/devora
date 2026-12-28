"""Approval data contracts (ADR-002 sections 7.7 and 7.8).

Deciding whether an operation may run, including expiry at execution time,
belongs to COMP-009.
"""

from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from voltex_devora.core.models.base import DevoraModel, NonEmptyStr, UtcDatetime, WireModel

# An allowlist: any ID that is not a human approver ID is rejected.
HumanId = Annotated[str, Field(pattern=r"^USER-[A-Za-z0-9_-]+$")]


class ApprovalRequest(DevoraModel):
    approval_id: NonEmptyStr
    operation: NonEmptyStr
    target: NonEmptyStr
    description: NonEmptyStr
    requested_by: NonEmptyStr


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
    attempt_id: NonEmptyStr
    risk_level: NonEmptyStr  # Allowed values are to be defined in ADR-006.
    decision: ApprovalDecision | None = None

    @model_validator(mode="after")
    def _decision_matches_request(self) -> Self:
        if self.decision is not None:
            for field in ("approval_id", "operation", "target"):
                if getattr(self.decision, field) != getattr(self.request, field):
                    raise ValueError(f"decision {field} does not match the request")
        return self
