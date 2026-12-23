# dev-tools: plan

*2026-12-14. Agreed with Sergei, with decisions D1–D8 below.*

## What it is for

One home for the scripts that Sergei's projects share, so that a fix lands once rather
than in every copy. The first is the traceability checker. Two variants exist today, each
written for one project:

- **The light checker**, from IBKR-to-Xero's `tests/test_architecture.py`, since extended
  in another project with two rules. One architecture document of numbered items
  (`AD-nnn`), the plans' decisions (`Dnn`), Mermaid diagrams whose every arrow is an item,
  and `Implements:` and `Verifies:` comments in code and tests. It runs under pytest.
- **The heavy checker**, written for a project that is not public. Documents and levels are
  declared in a TOML file, each derived item declares what it covers in a field, sign-offs
  keep fingerprints of the wording reviewed, phase gates make a level required, and CI gets
  GitHub annotations. It runs from the command line.

Later scripts need not be about traceability.

## Decisions

- <a id="d1"></a>**D1 — The home and its names** (Sergei, 2026-12-14). The repository is
  `skoulik/dev-tools`: public, so that CI and cloud sessions install it without a token,
  and MIT-licensed, like IBKR-to-Xero. The package installs as `skoulik-dev-tools` and
  imports as `skoulik_dev_tools`. A package called `dev-tools` on PyPI already imports as
  `dev_tools`, and a development machine with one Python for every project would mix them
  up, so both names are kept apart from it. Projects take the package as a dependency
  pinned to a tag (`skoulik-dev-tools @ git+https://github.com/skoulik/dev-tools@v0.1.0`).
  Code is not copied into projects.

- <a id="d2"></a>**D2 — On the development machine, the checkout; elsewhere, the pin**
  (Sergei, 2026-12-14). The machine has one Python for every project, so only one version
  of the package can be installed at a time; two projects pinning different tags would each
  swap in their own, silently. So on that machine the checkout itself is installed,
  editable (`uv pip install --system -e <checkout>`), and every local project runs the
  current code: a rule tightened in dev-tools fails in every project at once, locally,
  before any CI does. A project's pin is installed only by its CI and by cloud sessions. It
  sits in an extra of its own, `ci`, so that installing the project's `dev` extra on the
  machine never replaces the checkout.

  Rejected: pins everywhere, where the version on the machine is whichever project was
  installed last; and an environment per project, which breaks the one-Python rule.

  *Not built:* it is how projects install the package, and nothing in dev-tools realises
  it; the README's *Installing* says how.

- <a id="d3"></a>**D3 — A project configures the light checker in its own test file**
  (Sergei, 2026-12-14, "for now"). The configuration is a few lines of Python above the one
  test, as [below](#the-light-checker-in-a-project), so everything about the check is read
  in the file that runs it. The light checker serves Python projects only; the heavy
  checker keeps its TOML file, which a project without Python tests needs.

  Rejected for now: a `[tool.skoulik-dev-tools.traceability]` table in `pyproject.toml`,
  which would put the check in two places and its settings in the packaging file. It is the
  way back if a command line for the light checker is ever wanted.

- <a id="d4"></a>**D4 — dev-tools traces itself, with its README as the design** (Sergei,
  2026-12-14), for consistency with the projects it checks and so that the checker runs on
  a real document on every test run. The README lists what the package does, every rule of
  each checker included, as numbered items `AD-nnn` with anchors; a project needs that list
  to use the package anyway. The code cites the items in `Implements:` comments and the
  tests in `Verifies:` comments, and the package's own tests run its light checker on the
  README with every rule on. There is no separate `ARCHITECTURE.md`.

  Rejected: the rules in prose only, where a rule added without a test would go unnoticed.

- <a id="d5"></a>**D5 — What no test can check is checked by a workflow, or by hand, and says so**
  (Sergei, 2026-12-14), found moving IBKR-to-Xero to the light checker with every rule on. Some
  of its items are checked only outside its test suite: the frozen build by the release
  workflow's smoke tests, the DuckDB wheels by the wheel workflow's check, the installer by
  a person installing it. A step of a workflow or a script that checks something is a test:
  the project lists the file among its `tests`, and the step carries `Verifies:` where it
  runs. What nothing automates says so in its own row in the design document: the mark
  `*Checked by hand:*`, then how. The checker accepts that in place of a test.

  Rejected: switching the rule off for such a project, where a new untested item would go
  unnoticed; and the mark alone, which would cover the workflows' checks too, though each of
  them is a real check that can carry its citation.

- <a id="d6"></a>**D6 — A decision another replaced needs no item** (Sergei, 2026-12-14). Plans
  already note it in the replaced decision's own text: IBKR-to-Xero's D67 carries
  `*Superseded by [D73](…#d73) (2026-12-01): …*`. The checker reads that note, so the plan
  needs no other mark, and the decision that replaced it is checked in its turn.

  Rejected: marking such a decision `*Not built:*` with the reason, which needs no change here
  but calls built and replaced what was never built.

- <a id="d7"></a>**D7 — The heavy checker moves in, and the link checker with it** (Sergei,
  2026-12-23). A second project needs the heavy checker, and the owner of the one it was
  written for agreed. That project's link checker is general too, reads the same
  configuration and is built on the same functions, so it comes along. The project itself
  switches to the package at once and drops its copies, so that there is one of each from the
  start. Both are carried over as they were, and give the same results on its documents.

  Rejected: copying them into the second project, where every later fix is made twice.

- <a id="d8"></a>**D8 — What was particular to one project becomes a setting** (Sergei,
  2026-12-23). The scripts knew where they lay in their project; a package does not, so it
  runs from the project's root and finds `traceability.toml` there or in `tools/`. The
  folders of generated code they skipped by name become the setting `skip`, with `.git` and
  `node_modules` always skipped; the link checker obeys it too, for a project that builds
  something with Markdown of its own inside its checkout. The one prefix they gave a meaning
  of its own, for questions, gets the same answer now as any prefix no document owns.

  Rejected: reading `.gitignore` for the folders to skip, which needs git at hand and hides
  why a file was not looked at.

## The package

- Python 3.11 or later, standard library only, so that a project gains no dependencies by
  taking it.
- `skoulik_dev_tools.traceability.architecture` — the light checker.
- `skoulik_dev_tools.traceability.levels` — the heavy checker, with its command line
  (`python -m skoulik_dev_tools.traceability.levels`).
- `skoulik_dev_tools.traceability.links` — the link checker, likewise.
- Each check is a function of the texts it reads and returns its problems. The package's
  own tests run every check on small synthetic documents, each carrying one defect, so
  that a check which stops matching cannot pass by finding nothing.
- Releases are tags `vX.Y.Z`. A rule that would fail a project which passed before is a
  new minor version at least, and the release notes say which rule and how to comply.

### The light checker in a project

A project's whole check becomes a configuration and one test:

```python
# tests/test_architecture.py
from pathlib import Path

from skoulik_dev_tools.traceability import architecture

CONFIG = architecture.Config(
    root=Path(__file__).resolve().parents[1],
    document="ARCHITECTURE.md",
    plans=["planning/*.md"],
    sources=["example/**/*.py", "tests/**/*.py", "pyproject.toml", ".gitattributes"],
    tests=["tests/**/*.py"],
)


def test_the_architecture_the_plans_and_the_code_agree():
    architecture.check(CONFIG)  # fails with every problem; warns on items not yet implemented
```

Every rule is on by default. A project may switch off the two that IBKR-to-Xero lacks,
`verifies_required` and `decisions_carried`, until it complies. The prefixes `AD` and `D`,
and the not-built mark `*Not built:*`, are settings with those defaults.

## Stages

Each is agreed before it is built.

1. **The light checker**, with its synthetic tests, and the README that lists its rules as
   items ([D4](#d4)), checked by it. The project it was extended in then
   takes it as a development dependency, and its check shrinks to the configuration above.
   Tagged `v0.1.0`.
2. **The heavy checker**, generalised from the project it was written for, whose owner has
   agreed, and the link checker ([D7](#d7)). Tagged `v0.3.0`. Whatever is particular to that project stays in its own
   configuration file; the project's CI installs the package instead of carrying the
   tools. Its other document tools may follow, if they turn out to be general.
3. **Adoption elsewhere.** IBKR-to-Xero, which Sergei wants moved (2026-12-14): its
   checker becomes the configuration above, with the two newer rules switched off until it has `Verifies:`
   comments.

## Questions settled

1. **Versions, with one Python on the machine.** *Settled as [D2](#d2).*
2. **Where the light checker's configuration lives.** *Settled as [D3](#d3).*
3. **Whether dev-tools traces itself.** *Settled as [D4](#d4).*
