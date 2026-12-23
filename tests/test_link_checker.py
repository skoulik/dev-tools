"""The link checker's rules, each run on small synthetic documents carrying one defect."""

from __future__ import annotations

import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from skoulik_dev_tools.traceability import levels, links

CONFIG = {"retired": "CHANGELOG.md", "links": {"history": ["CHANGELOG.md", "BRIEF.md"]}}

BRIEF = """# BRIEF

## 1. The product — what it is

<a id="rq-001"></a>**RQ-001** — First. See [RQ-002](#rq-002).

<a id="rq-002"></a>**RQ-002** — Second.

## Repeated
## Repeated
"""

CHANGELOG = """| <a id="rq-009"></a>RQ-009 | Retired, replaced by [RQ-002](BRIEF.md#rq-002) |
"""


class LinksTest(unittest.TestCase):
    def check(self, config=CONFIG, **files):
        files = {"BRIEF.md": BRIEF, "CHANGELOG.md": CHANGELOG, **files}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, text in files.items():
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text(text, encoding="utf-8")
            result = links.check(root, config)
            return [levels.describe(e) for e in result["errors"]]

    # Verifies: AD-029
    def test_clean_documents(self):
        self.assertEqual(self.check(**{"docs/A.md": (
            "[RQ-001](../BRIEF.md#rq-001), [the product](../BRIEF.md#1-the-product--what-it-is), "
            "[again](../BRIEF.md#repeated-1), [web](https://example.com), ![img](../BRIEF.md)\n")}),
            [])

    # Verifies: AD-029
    def test_missing_file_and_anchor(self):
        errors = self.check(**{"A.md": "[x](nowhere.md) and [y](BRIEF.md#no-such)\n"})
        self.assertEqual(errors, [
            "A.md:1: links to nowhere.md, which does not exist",
            "A.md:1: links to #no-such in BRIEF.md, which has no such anchor"])

    # Verifies: AD-029
    def test_html_images_are_checked(self):
        errors = self.check(**{"A.md": '| <img src="BRIEF.md" width="140" alt="x"> | '
                                       '<img width="140" src="gone.svg"> |\n'})
        self.assertEqual(errors, ["A.md:1: links to gone.svg, which does not exist"])
        self.assertEqual(self.check(**{"RQ-001.svg": "x", "A.md": '<img src="RQ-001.svg">\n'}),
                         [])

    # Verifies: AD-030
    def test_label_must_match_anchor(self):
        errors = self.check(**{"A.md": "[RQ-001](BRIEF.md#rq-002) and [**RQ-002**](BRIEF.md)\n"})
        self.assertEqual(errors, [
            "A.md:1: link labelled RQ-001 points at #rq-002",
            "A.md:1: link labelled RQ-002 points at no anchor"])

    # Verifies: AD-030
    def test_defined_identifier_must_be_linked(self):
        errors = self.check(**{"A.md": "As RQ-001 says; Q-777 and RQ-500 are not defined.\n"})
        self.assertEqual(errors, [
            "A.md:1: mentions RQ-001 without linking it to its definition"])

    # Verifies: AD-031
    def test_code_is_ignored(self):
        self.assertEqual(self.check(**{"A.md": (
            "Write `<a id=\"rq-001\"></a>` and `RQ-001`.\n\n```\nRQ-002 [x](gone.md)\n```\n")}),
            [])

    # Verifies: AD-032
    def test_retired_only_in_history(self):
        errors = self.check(**{"A.md": "[RQ-009](CHANGELOG.md#rq-009); RQ-009 again.\n"})
        self.assertEqual(errors, [
            "A.md:1: cites RQ-009, which is retired; cite what replaced it",
            "A.md:1: mentions RQ-009, which is retired; cite what replaced it"])
        self.assertEqual(self.check(**{"BRIEF.md": BRIEF + "Was [RQ-009](CHANGELOG.md#rq-009).\n"}),
                         [])

    # Verifies: AD-031
    def test_folders_to_skip(self):
        broken = {"node_modules/x/README.md": "[x](gone.md)\n", "site/a/README.md": "[x](gone.md)\n"}
        self.assertEqual(self.check(**broken),
                         ["site/a/README.md:1: links to gone.md, which does not exist"])
        self.assertEqual(self.check(config={**CONFIG, "skip": ["site"]}, **broken), [])

    # Verifies: AD-028
    def test_the_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "traceability.toml").write_text("", encoding="utf-8")
            (root / "A.md").write_text("[web](https://example.com) [a](A.md)\n", encoding="utf-8")
            out, summary = io.StringIO(), root / "summary.txt"
            with contextlib.redirect_stdout(out), \
                    mock.patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": str(summary)}):
                self.assertEqual(links.main(["--root", tmp]), 0)
                (root / "A.md").write_text("[a](gone.md)\n", encoding="utf-8")
                self.assertEqual(links.main(["--root", tmp, "--github"]), 1)
            self.assertIn("Checked 1 links in 1 Markdown files.\nErrors: none", out.getvalue())
            self.assertIn("::error file=A.md,line=1,title=Links::links to gone.md", out.getvalue())
            self.assertIn("**Errors: 1**", summary.read_text(encoding="utf-8"))
