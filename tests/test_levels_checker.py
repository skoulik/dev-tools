"""The heavy checker's rules, each run on small synthetic documents carrying one defect."""

from __future__ import annotations

import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from skoulik_dev_tools.traceability import levels

CONFIG = {
    "retired": "CHANGELOG.md",
    "documents": {
        "BRIEF": {"prefix": "RQ", "paths": ["BRIEF.md"]},
        "FRS": {"prefix": "FR", "paths": ["FRS.md"]},
        "UX": {"prefix": "UX", "paths": ["UX.md"]},
        "DESIGN": {"prefix": "AD", "paths": ["DESIGN.md"]},
    },
    "levels": [
        {"id": "brief", "field": "Derives from", "upstream": ["BRIEF"],
         "downstream": ["FRS", "UX"], "single_document": True},
        {"id": "design", "field": "Satisfies", "upstream": ["FRS"], "downstream": ["DESIGN"]},
    ],
}

BRIEF = """# BRIEF

<a id="rq-001"></a>**RQ-001** — First.

<a id="rq-002"></a>**RQ-002** — Second.

| ID | Colour |
|---|---|
| <a id="rq-003"></a>**RQ-003** | Ivory |

<a id="rq-a001"></a>**RQ-A001 — A text**, a content ID.

> <a id="q-001"></a>**Q-001 — A question.**
"""


class TraceTest(unittest.TestCase):
    def run_trace(self, **files):
        files = {"BRIEF.md": BRIEF, "CHANGELOG.md": '<a id="rq-009"></a>RQ-009', **files}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, text in files.items():
                (root / name).write_text(text, encoding="utf-8")
            result = levels.analyse(root, CONFIG)
            result["errors"] = [levels.describe(e) for e in result["errors"]]
            return result

    def level(self, result, level_id="brief"):
        return next(lv for lv in result["levels"] if lv["id"] == level_id)

    # Verifies: AD-022
    def test_nothing_derived_yet(self):
        result = self.run_trace()
        brief = self.level(result)
        self.assertEqual((brief["covered"], brief["total"]), (0, 3))
        self.assertEqual(brief["uncovered"], ["RQ-001", "RQ-002", "RQ-003"])
        self.assertFalse(brief["downstream"]["FRS"]["exists"])
        self.assertIsNone(self.level(result, "design")["percent"])
        self.assertEqual(result["errors"], [])

    # Verifies: AD-022
    def test_declared_field_covers(self):
        result = self.run_trace(**{"FRS.md": (
            '<a id="fr-001"></a>**FR-001** — Does a thing.\n'
            '*Derives from: [RQ-001](BRIEF.md#rq-001), [RQ-003](BRIEF.md#rq-003)*\n')})
        brief = self.level(result)
        self.assertEqual(brief["uncovered"], ["RQ-002"])
        self.assertEqual(brief["percent"], 66.7)
        self.assertEqual(result["errors"], [])

    # Verifies: AD-021
    def test_field_may_wrap_and_be_bold(self):
        result = self.run_trace(**{"FRS.md": (
            '<a id="fr-001"></a>**FR-001** — Does a thing.\n\n'
            '**Derives from:** RQ-001,\nRQ-002\n\nMentions RQ-003 later.\n')})
        self.assertEqual(self.level(result)["uncovered"], ["RQ-003"])

    # Verifies: AD-021
    def test_prose_mention_does_not_cover(self):
        result = self.run_trace(**{"FRS.md": (
            '<a id="fr-001"></a>**FR-001** — Like [RQ-002](BRIEF.md#rq-002).\n'
            'Derives from: RQ-001\n')})
        self.assertEqual(self.level(result)["uncovered"], ["RQ-002", "RQ-003"])

    # Verifies: AD-020
    def test_table_row_items(self):
        result = self.run_trace(**{"UX.md": (
            '| ID | What | Derives from |\n|---|---|---|\n'
            '| <a id="ux-001"></a>**UX-001** | Ivory | Derives from: RQ-003 |\n'
            '| <a id="ux-002"></a>**UX-002** | Button | Derives from: RQ-002 |\n')})
        self.assertEqual(self.level(result)["uncovered"], ["RQ-001"])
        self.assertEqual(result["errors"], [])

    # Verifies: AD-021
    def test_missing_field(self):
        result = self.run_trace(**{"FRS.md": '<a id="fr-001"></a>**FR-001** — Orphan.\n'})
        self.assertIn("FR-001 has no “Derives from:” field", result["errors"][0])

    # Verifies: AD-021
    def test_bad_citations(self):
        result = self.run_trace(**{"FRS.md": (
            '<a id="fr-001"></a>**FR-001** — X.\n'
            'Derives from: RQ-009, Q-001, RQ-A001, RQ-777, FR-002\n\n'
            '<a id="fr-002"></a>**FR-002** — Y.\nDerives from: RQ-001\n')})
        errors = "\n".join(result["errors"])
        self.assertIn("RQ-009, which is retired", errors)
        self.assertIn("Q-001, which is no item, since no document here owns Q- identifiers", errors)
        self.assertIn("RQ-A001, which is a content ID", errors)
        self.assertIn("RQ-777, which is not defined", errors)
        self.assertIn("FR-002, which is in FRS", errors)
        self.assertEqual(len(result["errors"]), 5)

    # Verifies: AD-020
    def test_content_ids_are_items_where_configured(self):
        config = {**CONFIG, "documents": {**CONFIG["documents"],
                                          "BRIEF": {"prefix": "RQ", "paths": ["BRIEF.md"],
                                                  "content": True}}}
        files = {"BRIEF.md": BRIEF, "UX.md": (
            '<a id="ux-001"></a>**UX-001** — The page for RQ-A001.\n'
            'Derives from: [RQ-A001](BRIEF.md#rq-a001)\n')}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, text in files.items():
                (root / name).write_text(text, encoding="utf-8")
            result = levels.analyse(root, config)
        brief = self.level(result)
        self.assertEqual((brief["covered"], brief["total"]), (1, 4))
        self.assertEqual(brief["uncovered"], ["RQ-001", "RQ-002", "RQ-003"])
        self.assertEqual(result["errors"], [])

    # Verifies: AD-021
    def test_range_is_an_error(self):
        result = self.run_trace(**{"FRS.md": (
            '<a id="fr-001"></a>**FR-001** — X.\n'
            'Derives from: [RQ-001](BRIEF.md#rq-001) to [RQ-003](BRIEF.md#rq-003)\n')})
        self.assertIn("gives a range", result["errors"][0])

    # Verifies: AD-022
    def test_single_document_rule(self):
        result = self.run_trace(**{
            "FRS.md": '<a id="fr-001"></a>**FR-001** — X.\nDerives from: RQ-001\n',
            "UX.md": '<a id="ux-001"></a>**UX-001** — Y.\nDerives from: RQ-001\n'})
        self.assertIn("RQ-001 is covered from 2 documents (FRS: FR-001; UX: UX-001)",
                      result["errors"][0])

    # Verifies: AD-022
    def test_many_items_in_one_document_is_fine(self):
        result = self.run_trace(**{"FRS.md": (
            '<a id="fr-001"></a>**FR-001** — X.\nDerives from: RQ-001\n\n'
            '<a id="fr-002"></a>**FR-002** — Y.\nDerives from: RQ-001\n')})
        self.assertEqual(result["errors"], [])

    # Verifies: AD-020
    def test_duplicate_and_foreign_definitions(self):
        result = self.run_trace(**{"FRS.md": (
            '<a id="fr-001"></a>**FR-001** — X.\nDerives from: RQ-001\n\n'
            '<a id="fr-001"></a>**FR-001** — X again.\nDerives from: RQ-002\n\n'
            '<a id="ux-001"></a>**UX-001** — Wrong place.\n')})
        errors = "\n".join(result["errors"])
        self.assertIn("FR-001 is already defined at FRS.md:1", errors)
        self.assertIn("UX-001 is defined in FRS, but UX owns UX- identifiers", errors)

    # Verifies: AD-022
    def test_design_level(self):
        result = self.run_trace(**{
            "FRS.md": ('<a id="fr-001"></a>**FR-001** — X.\nDerives from: RQ-001\n\n'
                       '<a id="fr-002"></a>**FR-002** — Y.\nDerives from: RQ-002\n'),
            "DESIGN.md": '<a id="ad-001"></a>**AD-001** — Store.\nSatisfies: FR-002\n'})
        design = self.level(result, "design")
        self.assertEqual((design["covered"], design["uncovered"]), (1, ["FR-001"]))
        self.assertEqual(result["errors"], [])


class TestCodeTest(unittest.TestCase):
    """Test cases in Markdown, the test code below them, and the code below the design, the
    code in the `source` format."""
    CONFIG = {
        "retired": "CHANGELOG.md",
        "documents": {
            "FRS": {"prefix": "FR", "paths": ["FRS.md"]},
            "DESIGN": {"prefix": "AD", "paths": ["DESIGN.md"]},
            "TESTS": {"prefix": "TC", "paths": ["TESTS.md"]},
            "TEST_CODE": {"format": "source",
                          "paths": ["code/**/*.test.ts", "code/flows/*.yaml", "code/**/test_*.py"]},
            "CODE": {"format": "source", "paths": ["code/**/*.ts", "tools/*.py"],
                     "exclude": ["code/**/*.test.ts", "tools/test_*.py"]},
        },
        "levels": [
            {"id": "tests", "field": "Verifies", "upstream": ["FRS"], "downstream": ["TESTS"]},
            {"id": "design", "field": "Satisfies", "upstream": ["FRS"], "downstream": ["DESIGN"]},
            {"id": "test-code", "field": "Implements", "upstream": ["TESTS"],
             "downstream": ["TEST_CODE"],
             "only": {"field": "Runs", "values": ["unit", "browser"],
                      "allowed": ["unit", "browser", "by hand", "inspection"]}},
            {"id": "code", "field": "Implements", "upstream": ["DESIGN"], "downstream": ["CODE"]},
        ],
    }
    FRS = '<a id="fr-001"></a>**FR-001** — X.\n\n<a id="fr-002"></a>**FR-002** — Y.\n'
    DESIGN = ('<a id="ad-001"></a>**AD-001** — Store. Satisfies: FR-001\n\n'
              '<a id="ad-002"></a>**AD-002** — Send. Satisfies: FR-002\n')
    TESTS = ('| Item | Runs | Given | When | Then | Verifies |\n|---|---|---|---|---|---|\n'
             '| <a id="tc-001"></a>**TC-001** | Runs: unit | a | b | c | '
             'Verifies: [FR-001](FRS.md#fr-001) |\n'
             '| <a id="tc-002"></a>**TC-002** | Runs: browser | a | b | c | Verifies: FR-002 |\n'
             '| <a id="tc-003"></a>**TC-003** | Runs: by hand | a | b | c | Verifies: FR-002 |\n')

    def run_trace(self, tests=TESTS, **files):
        files = {"FRS.md": self.FRS, "DESIGN.md": self.DESIGN, "TESTS.md": tests,
                 "CHANGELOG.md": '<a id="tc-009"></a>TC-009', **files}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, text in files.items():
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text(text, encoding="utf-8")
            result = levels.analyse(root, self.CONFIG)
        result["errors"] = [levels.describe(e) for e in result["errors"]]
        return result, {lv["id"]: lv for lv in result["levels"]}

    # Verifies: AD-023
    def test_cases_cover_and_automated_ones_await_code(self):
        result, by_id = self.run_trace()
        self.assertEqual((by_id["tests"]["covered"], by_id["tests"]["total"]), (2, 2))
        code = by_id["test-code"]
        self.assertEqual((code["total"], code["uncovered"]), (2, ["TC-001", "TC-002"]))
        self.assertFalse(code["downstream"]["TEST_CODE"]["exists"])
        self.assertEqual(result["errors"], [])

    # Verifies: AD-024
    def test_tests_cite_their_cases_under_the_field(self):
        result, by_id = self.run_trace(**{
            "code/app/src/page.test.ts": '// Implements: TC-001\nit("opens the page", () => {});\n',
            "code/service/tests/test_store.py": "# Implements: TC-002\ndef test_stores(self):\n    pass\n"})
        code = by_id["test-code"]
        self.assertEqual((code["covered"], code["uncovered"]), (2, []))
        self.assertEqual(code["downstream"]["TEST_CODE"],
                         {"exists": True, "items": 2, "kind": "citations", "covers": 2})
        self.assertEqual(result["errors"], [])

    # Verifies: AD-024
    def test_a_mention_elsewhere_does_not_cover(self):
        result, by_id = self.run_trace(**{
            "code/app/src/page.test.ts": 'it("TC-001 opens", () => {}); // as TC-002 does\n',
            "code/service/tests/test_store.py": "def test_tc_002_stores(self):\n    pass\n"})
        self.assertEqual(by_id["test-code"]["uncovered"], ["TC-001", "TC-002"])
        self.assertEqual(result["errors"], [])

    # Verifies: AD-024
    def test_code_cites_the_design(self):
        result, by_id = self.run_trace(**{
            "code/app/src/page.ts": "/** Implements: AD-001 */\nexport function page() {}  // as AD-002\n",
            "code/app/src/page.test.ts": "// Implements: TC-001\n",
            "tools/test_content.py": "# Implements: TC-002\n"})
        self.assertEqual((self.level_of(by_id, "code")), (1, ["AD-002"]))
        self.assertEqual(result["errors"], [])

    @staticmethod
    def level_of(by_id, level_id):
        return by_id[level_id]["covered"], by_id[level_id]["uncovered"]

    # Verifies: AD-024
    def test_bad_citations_in_code(self):
        result, _ = self.run_trace(**{
            "code/flows/home.yaml": ("name: on the home screen\n# Implements: TC-003\n"
                                     "# Implements: TC-009, TC-777\n# Implements: FR-001\n"
                                     "# Implements: TC-001 to TC-002\n# Implements:\n"),
            "code/app/src/page.ts": "// Implements: TC-001\n"})
        self.assertCountEqual(result["errors"], [
            "code/flows/home.yaml:2: cites TC-003, which is not traced here, "
            "since its “Runs:” is by hand",
            "code/flows/home.yaml:3: cites TC-009, which is retired",
            "code/flows/home.yaml:3: cites TC-777, which is not defined",
            "code/flows/home.yaml:4: cites FR-001, which is in FRS, "
            "which TEST_CODE’s “Implements:” does not trace to",
            "code/flows/home.yaml:5: gives a range under “Implements:”; list every identifier",
            "code/flows/home.yaml:6: names nothing under “Implements:”",
            "code/app/src/page.ts:1: cites TC-001, which is in TESTS, "
            "which CODE’s “Implements:” does not trace to"])

    # Verifies: AD-024
    def test_installed_packages_are_not_read(self):
        result, _ = self.run_trace(**{"code/app/node_modules/x/a.test.ts": "// Implements: TC-777\n"})
        self.assertEqual(result["errors"], [])

    # Verifies: AD-023
    def test_how_a_case_runs_is_checked(self):
        result, by_id = self.run_trace(tests=(
            '<a id="tc-001"></a>**TC-001** — X. *Runs: manual* · *Verifies: FR-001*\n\n'
            '<a id="tc-002"></a>**TC-002** — Y. Verifies: FR-002\n'))
        self.assertEqual(by_id["test-code"]["total"], 0)
        errors = "\n".join(result["errors"])
        self.assertIn("TC-001 gives “Runs: manual”, which is none of unit, browser, by hand, "
                      "inspection", errors)
        self.assertIn("TC-002 has no “Runs:” field", errors)
        self.assertEqual(by_id["tests"]["uncovered"], [])

    # Verifies: AD-024
    def test_glob(self):
        regex = levels.glob_regex("code/**/*.test.ts")
        self.assertTrue(regex.match("code/a.test.ts"))
        self.assertTrue(regex.match("code/app/src/a.test.ts"))
        self.assertFalse(regex.match("code/a.test.tsx"))
        self.assertFalse(regex.match("other/code/a.test.ts"))


class SignoffTest(unittest.TestCase):
    CONFIG = {**CONFIG, "signoffs": "signoffs.toml"}
    FRS = ('<a id="fr-001"></a>**FR-001** — Does a thing.\n'
           'Derives from: [RQ-001](BRIEF.md#rq-001)\n\n'
           '<a id="fr-002"></a>**FR-002** — Does another.\nDerives from: RQ-002\n')

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.write(BRIEF=BRIEF, FRS=self.FRS, CHANGELOG='<a id="rq-009"></a>RQ-009')

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, **docs):
        for name, text in docs.items():
            (self.root / f"{name}.md").write_text(text, encoding="utf-8")

    def signoff(self):
        result = levels.analyse(self.root, self.CONFIG)
        return next(lv for lv in result["levels"] if lv["id"] == "brief")["signoff"]

    # Verifies: AD-025
    def test_unsigned_until_signed(self):
        self.assertEqual(self.signoff()["unsigned"], ["FR-001", "FR-002"])
        self.assertEqual(levels.sign(self.root, self.CONFIG, ["FR-001"]), ["FR-001"])
        s = self.signoff()
        self.assertEqual((s["signed"], s["unsigned"], s["suspect"]), (1, ["FR-002"], []))
        ledger = (self.root / "signoffs.toml").read_text(encoding="utf-8")
        self.assertIn('["FR-001"]\nself = "', ledger)
        self.assertIn('"RQ-001" = "', ledger)

    # Verifies: AD-025
    def test_upstream_change_makes_suspect_until_signed_again(self):
        levels.sign(self.root, self.CONFIG, ["FRS"])
        self.write(BRIEF=BRIEF.replace("— First.", "— First, reworded."))
        s = self.signoff()
        self.assertEqual([(x["id"], x["changed"]) for x in s["suspect"]], [("FR-001", ["RQ-001"])])
        self.assertEqual(levels.describe_suspect(s["suspect"][0]),
                         "FR-001: changed since sign-off — RQ-001")
        levels.sign(self.root, self.CONFIG, ["FR-001"])
        self.assertEqual(self.signoff()["suspect"], [])

    # Verifies: AD-025
    def test_own_change_makes_suspect(self):
        levels.sign(self.root, self.CONFIG, ["FRS"])
        self.write(FRS=self.FRS.replace("Does another.", "Does another thing."))
        s = self.signoff()
        self.assertEqual([(x["id"], x["changed"]) for x in s["suspect"]], [("FR-002", ["FR-002"])])
        self.assertIn("its own text", levels.describe_suspect(s["suspect"][0]))

    # Verifies: AD-025
    def test_wrapping_and_link_targets_do_not_count(self):
        levels.sign(self.root, self.CONFIG, ["FRS"])
        self.write(BRIEF=BRIEF.replace("— First.", "—\n**First.**"),
                   FRS=self.FRS.replace("(BRIEF.md#rq-001)", "(./BRIEF.md#rq-001)"))
        s = self.signoff()
        self.assertEqual((s["signed"], s["suspect"]), (2, []))

    # Verifies: AD-025
    def test_signing_drops_items_that_are_gone(self):
        levels.sign(self.root, self.CONFIG, ["FRS"])
        self.write(FRS=self.FRS.split("\n\n")[0] + "\n")
        levels.sign(self.root, self.CONFIG, ["FR-001"])
        self.assertNotIn("FR-002", (self.root / "signoffs.toml").read_text(encoding="utf-8"))

    # Verifies: AD-025
    def test_signing_with_code_in_the_trace(self):
        # Code's citations are read before signing; reading them once put the last source
        # file where the sign-off file belonged.
        config = {**self.CONFIG,
                  "documents": {**self.CONFIG["documents"],
                                "CODE": {"format": "source", "paths": ["code/*.ts"]}},
                  "levels": [*self.CONFIG["levels"], {"id": "code", "field": "Implements",
                                                      "upstream": ["DESIGN"], "downstream": ["CODE"]}]}
        (self.root / "code").mkdir()
        (self.root / "code" / "page.ts").write_text("// Implements: AD-001\n", encoding="utf-8")
        levels.sign(self.root, config, ["FRS"])
        self.assertEqual(self.signoff()["signed"], 2)

    # Verifies: AD-025
    def test_signing_what_cannot_be_signed(self):
        with self.assertRaises(SystemExit):
            levels.sign(self.root, self.CONFIG, ["RQ-001"])

    # Verifies: AD-018, AD-026
    def test_required_level_fails_on_suspect(self):
        self.write(FRS=self.FRS + '\n<a id="fr-003"></a>**FR-003** — Z.\nDerives from: RQ-003\n')
        config = self.root / "t.toml"
        config.write_text(
            'retired = "CHANGELOG.md"\nsignoffs = "signoffs.toml"\n'
            '[documents.BRIEF]\nprefix = "RQ"\npaths = ["BRIEF.md"]\n'
            '[documents.FRS]\nprefix = "FR"\npaths = ["FRS.md"]\n'
            '[[levels]]\nid = "brief"\nfield = "Derives from"\nupstream = ["BRIEF"]\n'
            'downstream = ["FRS"]\nrequired = true\n', encoding="utf-8")
        argv = ["--root", self.tmp.name, "--config", str(config)]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(levels.main(argv), 1)      # covered, not signed off
            self.assertEqual(levels.main(argv + ["--sign", "FRS"]), 0)
        self.write(BRIEF=BRIEF.replace("— Second.", "— Second, reworded."))
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": str(self.root / "s.md")}), \
                contextlib.redirect_stdout(out):
            self.assertEqual(levels.main(argv + ["--github"]), 1)
        self.assertIn("Suspect: 1\n  FR-002: changed since sign-off — RQ-002", out.getvalue())
        self.assertIn("::warning file=FRS.md,line=", out.getvalue())


class OutputTest(unittest.TestCase):
    # Verifies: AD-027
    def test_annotations_escape_and_locate(self):
        text = levels.annotate(
            [{"file": "requirements/FRS.md", "line": 4, "message": "50% bad,\nreally"},
             {"file": None, "line": None, "message": "no place"}], "Traceability")
        self.assertEqual(text.splitlines(), [
            "::error file=requirements/FRS.md,line=4,title=Traceability::50%25 bad,%0Areally",
            "::error title=Traceability::no place"])

    # Verifies: AD-018, AD-026
    def test_required_level_fails_while_incomplete(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "BRIEF.md").write_text(BRIEF, encoding="utf-8")
            (root / "t.toml").write_text(
                'retired = "none.md"\n'
                '[documents.BRIEF]\nprefix = "RQ"\npaths = ["BRIEF.md"]\n'
                '[documents.FRS]\nprefix = "FR"\npaths = ["FRS.md"]\n'
                '[[levels]]\nid = "brief"\nfield = "Derives from"\nupstream = ["BRIEF"]\n'
                'downstream = ["FRS"]\nrequired = REQUIRED\n', encoding="utf-8")
            config = root / "t.toml"
            text = config.read_text(encoding="utf-8")
            argv = ["--root", tmp, "--config", str(config)]
            config.write_text(text.replace("REQUIRED", "false"), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(levels.main(argv), 0)
                self.assertEqual(levels.main(argv + ["--require", "brief"]), 1)
            config.write_text(text.replace("REQUIRED", "true"), encoding="utf-8")
            out = io.StringIO()
            summary = root / "summary.md"
            # Never the real run summary: in CI this would publish the fixture.
            with mock.patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": str(summary)}), \
                    contextlib.redirect_stdout(out):
                self.assertEqual(levels.main(argv + ["--github"]), 1)
            self.assertIn("**Required but incomplete:** brief", summary.read_text(encoding="utf-8"))
            self.assertIn("Required but incomplete: brief", out.getvalue())
            self.assertIn("::error title=Traceability::level brief is required but incomplete",
                          out.getvalue())

    # Verifies: AD-027
    def test_summary_is_markdown(self):
        result = {"levels": [{"id": "brief", "field": "Derives from", "required": False,
                              "upstream": ["BRIEF"], "downstream": {
                                  "FRS": {"exists": True, "items": 1, "covers": 1}},
                              "total": 2, "covered": 1, "percent": 50.0,
                              "uncovered": ["RQ-002"]}],
                  "errors": [], "incomplete": []}
        text = levels.summary(result)
        self.assertIn("| brief: BRIEF → FRS | 1 of 2 (50.0%) | FRS 1 (1 items) | no |", text)
        self.assertIn("<details><summary>brief: 1 uncovered</summary>", text)
        self.assertIn("No errors.", text)


class ConfigurationTest(unittest.TestCase):
    TOML = ('[documents.BRIEF]\nprefix = "RQ"\npaths = ["BRIEF.md"]\n'
            '[documents.FRS]\nprefix = "FR"\npaths = ["FRS.md"]\n'
            '[[levels]]\nid = "brief"\nfield = "Derives from"\nupstream = ["BRIEF"]\n'
            'downstream = ["FRS"]\n')

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "BRIEF.md").write_text(BRIEF, encoding="utf-8")

    def run_main(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = levels.main(["--root", self.tmp.name, *argv])
        return code, out.getvalue()

    # Verifies: AD-018, AD-019
    def test_the_configuration_is_found_from_the_root(self):
        with self.assertRaisesRegex(SystemExit, "no traceability.toml or tools/traceability.toml"):
            self.run_main()
        (self.root / "tools").mkdir()
        (self.root / "tools" / "traceability.toml").write_text(self.TOML, encoding="utf-8")
        code, out = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("Covered:   0 of 3 (0.0%)", out)
        # The root's own comes first, and one given comes before both.
        (self.root / "traceability.toml").write_text("documents = 1 =", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.run_main()
        self.assertEqual(
            self.run_main("--config", str(self.root / "tools" / "traceability.toml"))[0], 0)

    # Verifies: AD-019
    def test_a_configuration_that_makes_no_sense_stops_the_run(self):
        document = {"FRS": {"prefix": "FR", "paths": ["FRS.md"]}}
        level = {"id": "x", "field": "Derives from", "upstream": ["FRS"], "downstream": ["FRS"]}
        for config, message in (
                ({"documents": {"FRS": {**document["FRS"], "format": "word"}}, "levels": []},
                 "document FRS has unknown format 'word'"),
                ({"documents": document, "levels": [{**level, "upstream": ["GONE"]}]},
                 "level x names unknown document GONE"),
                ({"documents": document, "levels": [{k: level[k] for k in level if k != "field"}]},
                 "level x names no `field`")):
            with self.assertRaisesRegex(SystemExit, message):
                levels.analyse(self.root, config)

    # Verifies: AD-024
    def test_a_project_names_more_folders_to_skip(self):
        (self.root / "code" / "built").mkdir(parents=True)
        (self.root / "code" / "built" / "a.ts").write_text("// Implements: AD-777\n",
                                                          encoding="utf-8")
        config = {"documents": {"DESIGN": {"prefix": "AD", "paths": ["DESIGN.md"]},
                                "CODE": {"format": "source", "paths": ["code/**/*.ts"]}},
                  "levels": [{"id": "code", "field": "Implements", "upstream": ["DESIGN"],
                              "downstream": ["CODE"]}]}
        self.assertEqual(len(levels.analyse(self.root, config)["errors"]), 1)
        self.assertEqual(levels.analyse(self.root, {**config, "skip": ["built"]})["errors"], [])
