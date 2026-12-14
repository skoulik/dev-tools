"""The package checks itself: its light checker, on this repository's README.

Implements: AD-015
"""

from __future__ import annotations

from pathlib import Path

from skoulik_dev_tools.traceability import architecture

CONFIG = architecture.Config(
    root=Path(__file__).resolve().parents[1],
    document="README.md",
    plans=["planning/*.md"],
    sources=["skoulik_dev_tools/**/*.py", "tests/**/*.py", "pyproject.toml"],
    tests=["tests/**/*.py"],
)


# Verifies: AD-015
def test_the_readme_the_plans_and_the_code_agree():
    architecture.check(CONFIG)
