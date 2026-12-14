# dev-tools

Scripts shared across Sergei Kulik's projects, so that a fix lands once rather than in
every copy. The first is a traceability checker.

| | |
|---|---|
| **Package** | `skoulik-dev-tools`, imported as `skoulik_dev_tools`. Python 3.11 or later, standard library only. MIT licence |
| **Plan** | [planning/2026-12-14-dev-tools-plan.md](planning/2026-12-14-dev-tools-plan.md) |
| **Items** | [AD-001](#ad-001) to [AD-017](#ad-017). The next takes **AD-018** |

This README is also the package's design ([D4](planning/2026-12-14-dev-tools-plan.md#d4)).
Each numbered item below is cited by the code that implements it, in an `Implements:`
comment, and by the tests that verify it, in a `Verifies:` comment. The package's own
tests run its light checker on this file with every rule on.

## Contents

- [Installing](#installing)
- [The light checker](#the-light-checker)
- [Its rules](#its-rules)
- [The package checks itself](#the-package-checks-itself)

## Installing

In a project, the package is a development dependency pinned to a release tag, in an
optional-dependency group of its own named `ci`, which CI and cloud sessions install:

```toml
[project.optional-dependencies]
dev = ["pytest>=8"]
ci = ["skoulik-dev-tools @ git+https://github.com/skoulik/dev-tools@v0.2.0"]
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

## The package checks itself

| Item | Element | Design | Decisions |
|---|---|---|---|
| <a id="ad-015"></a>**AD-015** | The self-check | `tests/test_readme.py` runs the light checker on this README, the plans in `planning/`, the package's code, `pyproject.toml` and the tests, with every rule on | [D4](planning/2026-12-14-dev-tools-plan.md#d4) |
