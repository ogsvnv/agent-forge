import json
import sys
from pathlib import Path

from agent_forge.cli import main


def test_cli_workflow(tmp_path: Path, monkeypatch, capsys) -> None:
    script = "import json; print(json.dumps({'text':'ok','passed':True}))"
    config = tmp_path / "agents.json"
    roles = ["architect", "developer", "reviewer", "tester", "pr"]
    config.write_text(
        json.dumps({"commands": {role: [sys.executable, "-c", script] for role in roles}}),
        encoding="utf-8",
    )
    monkeypatch.setattr(sys, "argv", ["agent-forge", "task", "--config", str(config)])
    main()
    assert capsys.readouterr().out.strip() == "ok"
