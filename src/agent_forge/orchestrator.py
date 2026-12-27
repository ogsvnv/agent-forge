"""Sequential development workflow with bounded correction loops."""

from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Result:
    """Agent response and explicit acceptance decision."""

    text: str
    passed: bool = False


@dataclass(frozen=True)
class Step:
    """One independently executed agent invocation."""

    role: str
    prompt: str
    result: Result


Runner = Callable[[str, str], Result]


class WorkflowError(RuntimeError):
    """Workflow could not reach an accepted result."""


class Orchestrator:
    """Coordinate agents without sharing their conversation sessions."""

    def __init__(self, runner: Runner, max_attempts: int = 3) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be positive")
        self.runner = runner
        self.max_attempts = max_attempts
        self.steps: list[Step] = []

    def _run(self, role: str, prompt: str) -> Result:
        result = self.runner(role, prompt)
        self.steps.append(Step(role, prompt, result))
        return result

    def run(self, task: str) -> Result:
        """Plan, implement, review and test before requesting a PR."""
        if not task.strip():
            raise ValueError("task must not be empty")
        self.steps.clear()
        plan = self._run("architect", task)
        context = f"Task:\n{task}\n\nPlan:\n{plan.text}"
        feedback = ""
        for _ in range(self.max_attempts):
            development = self._run("developer", f"{context}\n\nFeedback:\n{feedback}")
            review = self._run(
                "reviewer", f"{context}\n\nImplementation report:\n{development.text}"
            )
            if not review.passed:
                feedback = f"Review failed:\n{review.text}"
                continue
            tests = self._run(
                "tester", f"{context}\n\nImplementation report:\n{development.text}"
            )
            if not tests.passed:
                feedback = f"Tests failed:\n{tests.text}"
                continue
            return self._run(
                "pr",
                f"{context}\n\nImplementation:\n{development.text}"
                f"\n\nReview:\n{review.text}\n\nTests:\n{tests.text}",
            )
        raise WorkflowError(f"Correction limit reached: {feedback}")
