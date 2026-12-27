"""Command-line entry point for the development workflow."""

import argparse
import json
from pathlib import Path

from agent_forge.integrations.dsh import DshRunner
from agent_forge.orchestrator import Orchestrator


def main() -> None:
    """Run a task using a JSON command configuration."""
    parser = argparse.ArgumentParser(description="Agent Forge workflow")
    parser.add_argument("task")
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, default=Path.cwd())
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    runner = DshRunner(config["commands"], args.workspace, config.get("timeout", 600))
    workflow = Orchestrator(runner, config.get("max_attempts", 3))
    result = workflow.run(args.task)
    print(result.text)
