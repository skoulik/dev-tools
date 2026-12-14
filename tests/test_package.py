"""The package: its names, its Python, and nothing beyond the standard library."""

from __future__ import annotations

import ast
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "skoulik_dev_tools"


# Verifies: AD-001
def test_the_package_is_named_and_has_no_dependencies():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["name"] == "skoulik-dev-tools"
    assert project["requires-python"] == ">=3.11"
    assert project["dependencies"] == []
    assert PACKAGE.is_dir()


# Verifies: AD-001
def test_the_modules_import_only_the_standard_library_and_the_package():
    foreign = []
    for path in sorted(PACKAGE.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                names = [node.module or ""]
            else:
                continue
            for name in names:
                top = name.split(".")[0]
                if top not in sys.stdlib_module_names and top not in ("__future__", "skoulik_dev_tools"):
                    foreign.append(f"{path.relative_to(ROOT).as_posix()}: {name}")
    assert not foreign, foreign
