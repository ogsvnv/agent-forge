import re
from pathlib import Path

import agent_forge


def test_version_is_semver() -> None:
    assert re.fullmatch(r"\d+\.\d+\.\d+", agent_forge.__version__)


def test_version_matches_pyproject() -> None:
    pyproject = Path("pyproject.toml").read_text(encoding="utf-8")
    match = re.search(r'^version = "([^"]+)"', pyproject, re.MULTILINE)
    assert match is not None
    assert match.group(1) == agent_forge.__version__
