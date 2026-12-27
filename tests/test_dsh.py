import json
import sys
from pathlib import Path

import pytest

from agent_forge.integrations.dsh import DshRunner


def test_runner_reads_json(tmp_path: Path) -> None:
    script = "import sys,json; print(json.dumps({'text':sys.stdin.read(),'passed':True}))"
    runner = DshRunner({"reviewer": [sys.executable, "-c", script]}, tmp_path)
    result = runner("reviewer", "hello")
    assert result.text == "hello"
    assert result.passed


def test_runner_rejects_invalid_response(tmp_path: Path) -> None:
    script = "print(" + repr(json.dumps({"text": "bad", "passed": "yes"})) + ")"
    runner = DshRunner({"reviewer": [sys.executable, "-c", script]}, tmp_path)
    with pytest.raises(ValueError, match="boolean"):
        runner("reviewer", "")
