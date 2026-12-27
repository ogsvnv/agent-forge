"""Run an independently configured DSH command for each agent."""

import json
import subprocess
from collections.abc import Mapping
from pathlib import Path

from agent_forge.orchestrator import Result


class DshRunner:
    """Execute argv without a shell; pass the prompt on standard input."""

    def __init__(
        self, commands: Mapping[str, list[str]], workspace: Path, timeout: int = 600
    ) -> None:
        self.commands = commands
        self.workspace = workspace
        self.timeout = timeout

    def __call__(self, role: str, prompt: str) -> Result:
        """Parse a JSON response with text and a boolean passed field."""
        command = self.commands[role]
        if not command:
            raise ValueError(f"Empty command for {role}")
        response = subprocess.run(
            command,
            input=prompt,
            text=True,
            capture_output=True,
            cwd=self.workspace,
            timeout=self.timeout,
            check=True,
        )
        payload = json.loads(response.stdout)
        if not isinstance(payload, dict) or not isinstance(payload.get("text"), str):
            raise ValueError("Agent response must contain text")
        if not isinstance(payload.get("passed"), bool):
            raise ValueError("Agent response must contain a boolean passed")
        return Result(payload["text"], payload["passed"])
