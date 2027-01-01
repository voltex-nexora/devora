"""Retry and failure-policy decisions for COMP-002."""

import pytest

from voltex_devora.core.models import ExpectedOutput, Task, TaskState, WorkflowState
from voltex_devora.core.models.task import FailurePolicy
from voltex_devora.orchestrator.policies import (
    FailureDisposition,
    can_retry,
    failure_disposition,
)


def make_task(
    *,
    status: TaskState = TaskState.RUNNING,
    retry_count: int = 0,
    failure_policy: FailurePolicy = FailurePolicy.FAIL_WORKFLOW,
    optional: bool = False,
) -> Task:
    active = status in {
        TaskState.ASSIGNED,
        TaskState.ACCEPTED,
        TaskState.RUNNING,
        TaskState.VALIDATING,
    }
    return Task(
        task_id="T1",
        workflow_id="W1",
        description="Run a task",
        context={},
        constraints=(),
        task_type="code",
        expected_output=ExpectedOutput(format="code", acceptance_criteria=()),
        status=status,
        retry_count=retry_count,
        attempt_id="attempt-1" if active else None,
        assigned_agent="AG-01" if active else None,
        failure_policy=failure_policy,
        optional=optional,
    )


def test_failure_disposition_maps_persisted_policy() -> None:
    assert failure_disposition(make_task()) is FailureDisposition.ESCALATE
    assert (
        failure_disposition(make_task(failure_policy=FailurePolicy.REPLAN))
        is FailureDisposition.REPLAN
    )
    assert (
        failure_disposition(
            make_task(failure_policy=FailurePolicy.CONTINUE, optional=True)
        )
        is FailureDisposition.CONTINUE
    )


def test_continue_policy_is_rejected_for_required_task() -> None:
    with pytest.raises(ValueError, match="continue failure policy requires an optional task"):
        make_task(failure_policy=FailurePolicy.CONTINUE)


def test_retry_requires_every_safety_gate() -> None:
    task = make_task()

    assert can_retry(
        task,
        recoverable=True,
        workflow_status=WorkflowState.RUNNING,
        prior_attempt_inactive=True,
        side_effects_safe=True,
        max_retries=3,
    )
    assert not can_retry(
        task,
        recoverable=False,
        workflow_status=WorkflowState.RUNNING,
        prior_attempt_inactive=True,
        side_effects_safe=True,
        max_retries=3,
    )
    assert not can_retry(
        task,
        recoverable=True,
        workflow_status=WorkflowState.RUNNING,
        prior_attempt_inactive=False,
        side_effects_safe=True,
        max_retries=3,
    )
    assert not can_retry(
        task,
        recoverable=True,
        workflow_status=WorkflowState.RUNNING,
        prior_attempt_inactive=True,
        side_effects_safe=False,
        max_retries=3,
    )
    assert not can_retry(
        task,
        recoverable=True,
        workflow_status=WorkflowState.PAUSED,
        prior_attempt_inactive=True,
        side_effects_safe=True,
        max_retries=3,
    )


def test_retry_limit_and_task_state_are_enforced() -> None:
    assert not can_retry(
        make_task(retry_count=3),
        recoverable=True,
        workflow_status=WorkflowState.RUNNING,
        prior_attempt_inactive=True,
        side_effects_safe=True,
        max_retries=3,
    )
    assert not can_retry(
        make_task(status=TaskState.READY),
        recoverable=True,
        workflow_status=WorkflowState.RUNNING,
        prior_attempt_inactive=True,
        side_effects_safe=True,
        max_retries=3,
    )


def test_negative_retry_limit_is_rejected() -> None:
    with pytest.raises(ValueError, match="must not be negative"):
        can_retry(
            make_task(),
            recoverable=True,
            workflow_status=WorkflowState.RUNNING,
            prior_attempt_inactive=True,
            side_effects_safe=True,
            max_retries=-1,
        )
