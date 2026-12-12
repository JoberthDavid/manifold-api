"""O requirements.txt (usado no deploy) tem as mesmas dependências do pyproject.toml."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_requirements_match_pyproject():
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    block = re.search(r"dependencies = \[(.*?)\n\]", pyproject, re.S).group(1)
    declared = re.findall(r'"([^"]+)"', block)
    lines = (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
    required = [line.strip() for line in lines if line.strip() and not line.startswith("#")]
    assert sorted(required) == sorted(declared)
