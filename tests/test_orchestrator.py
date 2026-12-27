import pytest

from agent_forge.orchestrator import Orchestrator, Result, WorkflowError


def test_correction_then_success() -> None:
    calls = []

    def run(role: str, prompt: str) -> Result:
        calls.append((role, prompt))
        if role == "reviewer" and sum(r == role for r, _ in calls) == 1:
            return Result("fix issue")
        return Result("ok", True)

    workflow = Orchestrator(run)
    assert workflow.run("task").passed
    assert [role for role, _ in calls] == [
        "architect",
        "developer",
        "reviewer",
        "developer",
        "reviewer",
        "tester",
        "pr",
    ]
    assert "fix issue" in calls[3][1]


def test_failure_stops_before_pr() -> None:
    workflow = Orchestrator(lambda role, prompt: Result("failed"), max_attempts=2)
    with pytest.raises(WorkflowError, match="Correction limit"):
        workflow.run("task")
    assert all(step.role != "pr" for step in workflow.steps)


def test_invalid_inputs() -> None:
    with pytest.raises(ValueError):
        Orchestrator(lambda role, prompt: Result(""), max_attempts=0)
    with pytest.raises(ValueError):
        Orchestrator(lambda role, prompt: Result("")).run(" ")
