# dev-tools

Scripts shared across Sergei Kulik's projects, so that a fix lands once rather than in
every copy. The first are for traceability: a light checker, for one design document and the
code that implements it; a heavy one, for a chain of documents with sign-offs; and a checker
of the links between documents.

| | |
|---|---|
| **Package** | `skoulik-dev-tools`, imported as `skoulik_dev_tools`. Python 3.11 or later, standard library only. MIT licence |
| **Plan** | [planning/2026-12-14-dev-tools-plan.md](planning/2026-12-14-dev-tools-plan.md) |
| **Items** | [AD-001](#ad-001) to [AD-032](#ad-032). The next takes **AD-033** |

This README is also the package's design ([D4](planning/2026-12-14-dev-tools-plan.md#d4)).
Each numbered item below is cited by the code that implements it, in an `Implements:`
comment, and by the tests that verify it, in a `Verifies:` comment. The package's own
tests run its light checker on this file with every rule on.

## Contents

- [Installing](#installing)
- [The light checker](#the-light-checker)
- [Its rules](#its-rules)
- [The heavy checker](#the-heavy-checker)
- [The link checker](#the-link-checker)
- [The package checks itself](#the-package-checks-itself)

## Installing

In a project, the package is a development dependency pinned to a release tag, in an
optional-dependency group of its own named `ci`, which CI and cloud sessions install:

```toml
[project.optional-dependencies]
dev = ["pytest>=8"]
ci = ["skoulik-dev-tools @ git+https://github.com/skoulik/dev-tools@v0.3.0"]
```

On a development machine with one Python for every project, install the checkout instead,
editable, so that every project there runs the current code and a rule tightened here
shows in all of them at once ([D2](planning/2026-12-14-dev-tools-plan.md#d2)). Installing
a project's `dev` group then leaves the checkout in place:

```
uv pip install --system -e path/to/dev-tools
```

Releases are tags `vX.Y.Z`. A rule that would fail a project which passed before is a new
minor version at least, and the release notes say which rule and how to comply.

| Item | Element | Design | Decisions |
|---|---|---|---|
| <a id="ad-001"></a>**AD-001** | The package | `skoulik-dev-tools` in `pyproject.toml`, imported as `skoulik_dev_tools`, for Python 3.11 or later. It has no dependencies, and its modules import only the standard library, so a project gains nothing else by taking it | [D1](planning/2026-12-14-dev-tools-plan.md#d1) |

## The light checker

`skoulik_dev_tools.traceability.architecture` checks one design document of numbered
items, the plans' decisions, and the `Implements:` and `Verifies:` comments in a project's
code and tests against each other. A project's whole check is a configuration and one
test:

```python
# tests/test_architecture.py
from pathlib import Path

from skoulik_dev_tools.traceability import architecture

CONFIG = architecture.Config(
    root=Path(__file__).resolve().parents[1],
    document="ARCHITECTURE.md",
    plans=["planning/*.md"],
    sources=["example/**/*.py", "tests/**/*.py", "pyproject.toml"],
    tests=["tests/**/*.py"],
)


def test_the_architecture_the_plans_and_the_code_agree():
    architecture.check(CONFIG)
```

| Item | Element | Design | Decisions |
|---|---|---|---|
| <a id="ad-002"></a>**AD-002** | The interface | `Config` names the project's root; the design document (`ARCHITECTURE.md`); the plans (`planning/*.md`); the files whose `Implements:` comments count (`sources`); and the files whose `Verifies:` comments count (`tests`, by default `tests/**/*.py`). It also holds the item prefix (`AD`), the decision prefix (`D`), the not-built and checked-by-hand marks, and two switches, `verifies_required` and `decisions_carried`, both on by default. `check(config)` fails with every problem at once, and warns about what is only a note ([AD-014](#ad-014)). `run(config)` returns both lists, for use outside pytest | [D3](planning/2026-12-14-dev-tools-plan.md#d3) |

### Its rules

The examples use the default prefixes.

| Item | Rule | Design | Decisions |
|---|---|---|---|
| <a id="ad-003"></a>**AD-003** | What is read | The document's prose. Code spans and fenced blocks are examples, and are ignored, so a document can show a definition or a link without making one. Mermaid diagrams are fenced too, and [AD-007](#ad-007) reads them | |
| <a id="ad-004"></a>**AD-004** | Definitions | An item is defined by an anchor followed by its bold label, as this table does. Every anchor has its label, the two agree, and no item is defined twice. A document that defines no item fails, rather than passing with nothing checked | |
| <a id="ad-005"></a>**AD-005** | The Items line | The document's header has a row whose first cell is **Items** in bold. It links the first and the last item, and names the next free number in bold, as this README's header does. All three agree with the items defined | |
| <a id="ad-006"></a>**AD-006** | References | Every item the document names is defined in it, apart from the next free number on the Items line | |
| <a id="ad-007"></a>**AD-007** | Diagram arrows | In a Mermaid block, every arrow (`-->`, `-.->`, `==>` or `---`) carries exactly one item, and that item is defined | |
| <a id="ad-008"></a>**AD-008** | Decision links | A decision is named only as a link to its anchor in a plan, its path relative to the document: `[D3](planning/plan.md#d3)`. The label and the anchor agree, the file is one of the plans, and the plan has that anchor. A decision named in plain text fails | |
| <a id="ad-009"></a>**AD-009** | Decisions in the plans | A decision is defined where it is made, by its anchor and its bold number and a dash: `<a id="d3"></a>**D3 — …`. An anchor not followed by them fails, and no number is defined in two places across the plans | |
| <a id="ad-010"></a>**AD-010** | Decisions carried | Every decision is linked from at least one item's row, unless its text in the plan holds the mark `*Not built:*` with the reason, or says another replaced it ([AD-017](#ad-017)). A link elsewhere in the document does not count. Off when `decisions_carried` is false | |
| <a id="ad-011"></a>**AD-011** | Citations | `Implements:` and `Verifies:` open their line, after at most a comment's opening — `#`, `//`, `/*`, `*`, `;`, `--`, `<!--`, `::` or `rem` — or a docstring's opening quotes, and list items separated by commas. A line that merely contains the word cites nothing, so a string in a test can hold one. Only the `sources` files' `Implements:` and the `tests` files' `Verifies:` count | |
| <a id="ad-012"></a>**AD-012** | Cited items exist | Every item cited by `Implements:` or `Verifies:` is defined in the document | |
| <a id="ad-013"></a>**AD-013** | Implemented means verified | Every item cited by `Implements:` is cited by a `Verifies:` too, or is checked by hand ([AD-016](#ad-016)). Off when `verifies_required` is false | |
| <a id="ad-014"></a>**AD-014** | Notes | Two things warn rather than fail: an item nothing implements yet, so the design can run ahead of the code, and a pattern in `Config` that matches no file | |
| <a id="ad-016"></a>**AD-016** | Checked by hand | An item that nothing automates checking — a release a person installs, a check script itself — says so in its own row: the mark `*Checked by hand:*`, then how. That stands in for a test. The mark counts only in the item's row, outside code spans, and only with words after it. A check a workflow or a script runs is a test like any other: the project lists the file among its `tests`, and the checking step carries `Verifies:` where it runs | [D5](planning/2026-12-14-dev-tools-plan.md#d5) |
| <a id="ad-017"></a>**AD-017** | Superseded decisions | A decision another has replaced says so in its plan, as a note in italics beginning with a link to the one that replaced it: `*Superseded by [D73](plan.md#d73) …*`. It then needs no item of its own: the one that replaced it is checked in its turn, so a chain of them ends in a decision an item carries. The link's label and anchor agree, and the decision it names is defined in a plan. Only the note counts, outside code spans; a plain mention does not | [D6](planning/2026-12-14-dev-tools-plan.md#d6) |

## The heavy checker

`skoulik_dev_tools.traceability.levels` follows a project's documents from one to the next:
decisions or a brief, then requirements, then the design and the test cases, then the code
and its tests. Which documents there are, and which rests on which, is the project's to say,
in a `traceability.toml`:

```toml
retired = "requirements/CHANGELOG-IDS.md"   # anchors here are identifiers no longer in use
signoffs = "requirements/signoffs.toml"     # written by --sign
skip = ["build"]                            # folders never looked inside

[documents.PLANS]
prefix = "D"
paths = ["plans/*.md"]

[documents.FRS]
prefix = "FR"
paths = ["requirements/FRS.md"]

[documents.CODE]
format = "source"
paths = ["code/**/*.py"]
exclude = ["code/**/test_*.py"]

[[levels]]
id = "decisions"
field = "Derives from"
upstream = ["PLANS"]
downstream = ["FRS"]
required = true                             # the phase that writes the FRS has closed
```

It runs from the project's root, on any machine with the package:

```
python -m skoulik_dev_tools.traceability.levels                 report
python -m skoulik_dev_tools.traceability.levels --sign FR-012   record FR-012 as reviewed
```

### Its rules, level by level

| Item | Rule | Design | Decisions |
|---|---|---|---|
| <a id="ad-018"></a>**AD-018** | The command | Reports every level, and fails, with exit code 1, on any error or on a required level that is not complete ([AD-026](#ad-026)). `--root` names the project, by default the current folder; `--json`, `--json-out` and `--github` say how it reports ([AD-027](#ad-027)); `--sign` records a review ([AD-025](#ad-025)). `analyse(root, config)` returns the same result to a script | [D7](planning/2026-12-14-dev-tools-plan.md#d7) |
| <a id="ad-019"></a>**AD-019** | The configuration | `traceability.toml` in the project's root or, failing that, in its `tools/` folder; `--config` names another. A document has the `prefix` of its identifiers and its `paths`, patterns allowed; a level has an `id`, the `field` that carries it, and its `upstream` and `downstream` documents. A file that is missing, an unknown document or format, and a level without a field each stop the run with a sentence saying so | [D8](planning/2026-12-14-dev-tools-plan.md#d8) |
| <a id="ad-020"></a>**AD-020** | Items | An item is defined by an anchor, `<a id="fr-012"></a>`, and is three digits after its document's prefix. Its text runs to the next anchor, heading or rule, or is its table row. An `a` before the digits marks a content ID, an item only where the document sets `content`. An identifier defined twice, defined in a document another prefix belongs to, or defined again after it was retired is an error |  |
| <a id="ad-021"></a>**AD-021** | Fields | Every item of a level's downstream documents names what it rests on in that level's field, `Derives from:` for one, to the end of its paragraph or cell. Only the field counts; a mention elsewhere is allowed. It is an error to have no such field, to name nothing in it, to write a range instead of every identifier, or to cite what is retired, not defined, or in a document the level does not trace to |  |
| <a id="ad-022"></a>**AD-022** | Coverage | An upstream item is covered once any downstream item cites it in the field. The report lists what is not. With `single_document`, an item covered from two documents is an error: it is to be split upstream |  |
| <a id="ad-023"></a>**AD-023** | Items left out of a level | `only` keeps a level to the upstream items whose own field has one of the given `values`, such as the test cases that run as code. `allowed` lists every value the field may have; any other, and an item without the field, is an error |  |
| <a id="ad-024"></a>**AD-024** | Code as a document | A document whose `format` is `source` is code: it defines nothing, and cites in comments, `Implements: AD-012, AD-031` after `#`, `//`, `/*`, `*` or `<!--`. The rules of the field hold there too. `paths` and `exclude` are patterns, in which `**/` is any number of folders. No folder named `.git`, `node_modules` or in the configuration's `skip` is looked inside | [D8](planning/2026-12-14-dev-tools-plan.md#d8) |
| <a id="ad-025"></a>**AD-025** | Sign-offs | `--sign` records, for each item or document named, a fingerprint of the item's wording and of everything it cites, in the file the configuration names. An item is suspect once any of these has changed. Wrapping, emphasis, anchors and link targets do not count as wording. Items that are gone leave the file at the next signing, and what no level derives cannot be signed |  |
| <a id="ad-026"></a>**AD-026** | Gates | A level marked `required`, or named by `--require`, is complete when it has something to cover, all of it is covered, and every derived item is signed off at its present wording. An incomplete one fails the run |  |
| <a id="ad-027"></a>**AD-027** | The report | Text by default; `--json` prints the result as JSON and `--json-out` also writes it to a file. `--github` adds an annotation at the line of each error and each suspect item, and a summary of the run, in GitHub Actions |  |

## The link checker

`skoulik_dev_tools.traceability.links` checks every Markdown file of a project, whichever
documents are traced, and reads the same `traceability.toml`:

```toml
[links]
history = ["requirements/CHANGELOG-IDS.md"]   # may cite retired identifiers
```

| Item | Rule | Design | Decisions |
|---|---|---|---|
| <a id="ad-028"></a>**AD-028** | The command | `python -m skoulik_dev_tools.traceability.links`, with `--root`, `--config` and `--github` as in the heavy checker. Fails, with exit code 1, on any error | [D7](planning/2026-12-14-dev-tools-plan.md#d7) |
| <a id="ad-029"></a>**AD-029** | Links resolve | A relative link, or an HTML image's `src`, leads to a file that exists; and its `#anchor`, in a Markdown file, to an `<a id>` or to a heading as GitHub names it, repeated headings included. Links to the web are not followed |  |
| <a id="ad-030"></a>**AD-030** | Identifiers are links | A link labelled with one identifier points at that identifier's anchor. An identifier defined in some document is a link wherever it is mentioned, except at its own definition; one defined nowhere may stay plain text |  |
| <a id="ad-031"></a>**AD-031** | What is read | Every `*.md` file under the root, outside the folders [AD-024](#ad-024) skips. Code spans and fenced blocks are examples, and are ignored | [D8](planning/2026-12-14-dev-tools-plan.md#d8) |
| <a id="ad-032"></a>**AD-032** | Retired identifiers | One defined in the configuration's `retired` file is cited only in the documents that `history` lists |  |

## The package checks itself

| Item | Element | Design | Decisions |
|---|---|---|---|
| <a id="ad-015"></a>**AD-015** | The self-check | `tests/test_readme.py` runs the light checker on this README, the plans in `planning/`, the package's code, `pyproject.toml` and the tests, with every rule on | [D4](planning/2026-12-14-dev-tools-plan.md#d4) |
