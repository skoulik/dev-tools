"""The light traceability checker.

One design document of numbered items, the plans' decisions, and the `Implements:` and
`Verifies:` comments in a project's code and tests, checked against each other. The rules
are the README's, one item each. A project describes itself in a `Config` and calls `check`
from one test.

Each check is a function of the texts it reads, and returns its problems as sentences.

Implements: AD-002
"""

from __future__ import annotations

import posixpath
import re
import warnings
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

ARROW = re.compile(r"-->|-\.->|==>|---")
FENCE = re.compile(r"^```.*?^```[ \t]*$", re.MULTILINE | re.DOTALL)
CODE = re.compile(r"`[^`]*`")
LINK = re.compile(r"\[[^\]]*\]\([^)]*\)")


class Syntax:
    """How identifiers are spelt: the item and decision prefixes, and the marks."""

    def __init__(self, item_prefix: str = "AD", decision_prefix: str = "D", not_built: str = "*Not built:*",
                 checked_by_hand: str = "*Checked by hand:*", superseded_by: str = "*Superseded by"):
        self.item_prefix = item_prefix
        self.decision_prefix = decision_prefix
        self.not_built = not_built
        self.checked_by_hand = checked_by_hand
        self.superseded_by = superseded_by
        # The mark, then at least one word saying how.
        self.by_hand = re.compile(re.escape(checked_by_hand) + r"\s*\w")
        i, d = re.escape(item_prefix), re.escape(decision_prefix)
        il, dl = re.escape(item_prefix.lower()), re.escape(decision_prefix.lower())
        # The mark, then a link to the decision that replaced this one: `*Superseded by [D73](…#d73)`.
        self.superseded = re.compile(
            re.escape(superseded_by) + rf"\s+\[{d}(\d{{1,3}})\]\([^)\s]*#{dl}(\d{{1,3}})\)"
        )
        self.definition = re.compile(rf'<a id="{il}-(\d{{3}})"></a>\*\*{i}-(\d{{3}})\*\*')
        self.anchor = re.compile(rf'<a id="{il}-(\d{{3}})"></a>')
        self.reference = re.compile(rf"\b{i}-(\d{{3}})\b")
        self.items_line = re.compile(
            rf"\*\*Items\*\* \| \[{i}-(\d{{3}})\].* to \[{i}-(\d{{3}})\].*\*\*{i}-(\d{{3}})\*\*"
        )
        self.decision = re.compile(rf"\b{d}(\d{{1,3}})\b")
        self.decision_link = re.compile(rf"\[{d}(\d{{1,3}})\]\(([^)#\s]+\.md)#{dl}(\d{{1,3}})\)")
        self.decision_anchor = re.compile(rf'<a id="{dl}(\d{{1,3}})"></a>')
        self.decision_end = re.compile(rf'<a id="{dl}\d{{1,3}}"></a>|^#', re.MULTILINE)

    def decision_label(self, number: str) -> str:
        """What follows a decision's anchor: `**D3 —`."""
        return f"**{self.decision_prefix}{number} —"


DEFAULT = Syntax()


# Implements: AD-002
@dataclass(frozen=True)
class Config:
    """A project, as the checker sees it. Paths and patterns are relative to `root`."""

    root: Path
    document: str = "ARCHITECTURE.md"
    plans: Sequence[str] = ("planning/*.md",)
    sources: Sequence[str] = ()
    tests: Sequence[str] = ("tests/**/*.py",)
    item_prefix: str = "AD"
    decision_prefix: str = "D"
    not_built: str = "*Not built:*"
    checked_by_hand: str = "*Checked by hand:*"
    superseded_by: str = "*Superseded by"
    verifies_required: bool = True
    decisions_carried: bool = True

    @property
    def syntax(self) -> Syntax:
        return Syntax(self.item_prefix, self.decision_prefix, self.not_built, self.checked_by_hand,
                      self.superseded_by)


@dataclass
class Result:
    problems: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


# --- What is read ---------------------------------------------------------------------------


# Implements: AD-003
def prose(text: str) -> str:
    """The document without its examples: fenced blocks and code spans are removed.

    Mermaid diagrams are fenced too; the arrows' check reads them from the whole text.
    """
    return CODE.sub("", FENCE.sub("", text))


def defined(text: str, syntax: Syntax = DEFAULT) -> list[str]:
    return [f"{syntax.item_prefix}-{a}" for a, _ in syntax.definition.findall(prose(text))]


# --- The document ---------------------------------------------------------------------------


# Implements: AD-004
def check_definitions(text: str, syntax: Syntax = DEFAULT) -> list[str]:
    body = prose(text)
    definitions = syntax.definition.findall(body)
    problems = []
    if not definitions:
        problems.append("no item is defined")
    if len(syntax.anchor.findall(body)) != len(definitions):
        problems.append(f"an anchor without its **{syntax.item_prefix}-nnn** label")
    p = syntax.item_prefix
    problems += [f"anchor and label disagree: {p.lower()}-{a}/{p}-{b}" for a, b in definitions if a != b]
    items = defined(text, syntax)
    problems += [f"{item} is defined more than once" for item in sorted({i for i in items if items.count(i) > 1})]
    return problems


# Implements: AD-005
def check_items_line(text: str, syntax: Syntax = DEFAULT) -> list[str]:
    match = syntax.items_line.search(prose(text))
    if not match:
        return ["the header's Items line is missing"]
    numbers = sorted(int(item.rsplit("-", 1)[1]) for item in defined(text, syntax))
    if not numbers:
        return ["the Items line names items, but none is defined"]
    stated = tuple(int(n) for n in match.groups())
    expected = (numbers[0], numbers[-1], numbers[-1] + 1)
    if stated != expected:
        return [f"the Items line says first, last, next = {stated}; the items give {expected}"]
    return []


# Implements: AD-006
def check_references(text: str, syntax: Syntax = DEFAULT) -> list[str]:
    body = syntax.items_line.sub("", prose(text))  # the Items line names the next, undefined, item
    named = {f"{syntax.item_prefix}-{n}" for n in syntax.reference.findall(body)}
    return [f"{item} is referred to but never defined" for item in sorted(named - set(defined(text, syntax)))]


# Implements: AD-007
def check_arrows(text: str, syntax: Syntax = DEFAULT) -> list[str]:
    items = set(defined(text, syntax))
    problems = []
    in_diagram = False
    for number, line in enumerate(text.splitlines(), start=1):
        if line.strip() == "```mermaid":
            in_diagram = True
        elif line.strip() == "```":
            in_diagram = False
        elif in_diagram and ARROW.search(line):
            cited = [f"{syntax.item_prefix}-{n}" for n in syntax.reference.findall(line)]
            if len(cited) != 1:
                problems.append(f"line {number}: an arrow needs exactly one item: {line.strip()}")
            elif cited[0] not in items:
                problems.append(f"line {number}: {cited[0]} is not defined")
    return problems


# --- Decisions ------------------------------------------------------------------------------


def decisions(plans: dict[str, str], syntax: Syntax = DEFAULT) -> dict[str, list[tuple[str, str]]]:
    """Decision number -> (plan, the decision's text) for each place it is defined.

    A decision's text runs from its anchor to the next decision's anchor or heading.
    """
    found: dict[str, list[tuple[str, str]]] = {}
    for plan, text in plans.items():
        for match in syntax.decision_anchor.finditer(text):
            number = match.group(1)
            if not text.startswith(syntax.decision_label(number), match.end()):
                continue
            end = syntax.decision_end.search(text, match.end())
            found.setdefault(number, []).append((plan, text[match.start() : end.start() if end else len(text)]))
    return found


# Implements: AD-008
def check_decision_links(
    text: str, plans: dict[str, str], syntax: Syntax = DEFAULT, document_dir: str = ""
) -> list[str]:
    body = prose(text)
    problems = []
    d = syntax.decision_prefix
    for label, target_file, target in syntax.decision_link.findall(body):
        plan = posixpath.normpath(posixpath.join(document_dir, target_file))
        if label != target:
            problems.append(f"[{d}{label}] links to #{d.lower()}{target}")
        elif plan not in plans:
            problems.append(f"[{d}{label}] links to {plan}, which is not a plan")
        elif f'<a id="{d.lower()}{target}"></a>{syntax.decision_label(target)}' not in plans[plan]:
            problems.append(f"[{d}{label}]: {plan} has no anchor {d.lower()}{target}")
    bare = syntax.decision.findall(LINK.sub("", body))
    problems += [f"{d}{n} is not a link to its decision" for n in sorted(set(bare), key=int)]
    return problems


# Implements: AD-009
def check_decision_anchors(plans: dict[str, str], syntax: Syntax = DEFAULT) -> list[str]:
    problems = []
    d = syntax.decision_prefix
    for plan, text in plans.items():
        for match in syntax.decision_anchor.finditer(text):
            number = match.group(1)
            if not text.startswith(syntax.decision_label(number), match.end()):
                problems.append(f"{plan}: anchor {d.lower()}{number} is not followed by {syntax.decision_label(number)}")
    for number, places in sorted(decisions(plans, syntax).items(), key=lambda kv: int(kv[0])):
        if len(places) > 1:
            problems.append(f"{d}{number} is defined more than once: {[plan for plan, _ in places]}")
    return problems


# Implements: AD-010
def check_decisions_carried(text: str, plans: dict[str, str], syntax: Syntax = DEFAULT) -> list[str]:
    carried = set()
    for line in prose(text).splitlines():
        if syntax.definition.search(line):
            carried |= {label for label, _, _ in syntax.decision_link.findall(line)}
    problems = []
    d = syntax.decision_prefix
    found = decisions(plans, syntax)
    for number, places in sorted(found.items(), key=lambda kv: int(kv[0])):
        texts = [CODE.sub("", body) for _, body in places]
        if number in carried or any(syntax.not_built in text for text in texts):
            continue
        # Implements: AD-017
        # A decision another replaced needs no item of its own: the one that replaced it is
        # checked in its turn, so a chain of them ends in a decision that is carried.
        replaced_by = [match for text in texts for match in syntax.superseded.findall(text)]
        if replaced_by:
            problems += [
                f"{d}{number} is superseded by [{d}{label}], which links to #{d.lower()}{target}"
                for label, target in replaced_by if label != target
            ]
            problems += [
                f"{d}{number} is superseded by {d}{label}, which no plan defines"
                for label, target in replaced_by if label == target and label not in found
            ]
            continue
        problems.append(f"{d}{number} is carried by no item, and its plan neither marks it {syntax.not_built}"
                        f" nor says it is {syntax.superseded_by}* another")
    return problems


# --- Code and tests -------------------------------------------------------------------------

# Implements: AD-011
# A citation opens its line, after at most a comment's opening or a docstring's quotes, so
# that a string which merely contains the word cites nothing. The openings: # (Python, YAML,
# shell, TOML, CMake, PowerShell), // and /* and * (C-like), ; (INI, Inno Setup), -- (SQL,
# Lua), <!-- (XML, HTML, Markdown), :: and rem (batch files).
COMMENT_OPENINGS = ("#", "//", "/*", "*", ";", "--", "<!--", "::", "rem ", '"""', "'''")
CITATION_OPENING = (
    r"^[ \t]*(?:(?:" + "|".join(re.escape(o) for o in sorted(COMMENT_OPENINGS, key=len, reverse=True))
    + r")[ \t]*)?"
)
IMPLEMENTS = re.compile(CITATION_OPENING + r"Implements:[ \t]*(.*)$", re.MULTILINE)
VERIFIES = re.compile(CITATION_OPENING + r"Verifies:[ \t]*(.*)$", re.MULTILINE)


def citations(files: dict[str, str], keyword: re.Pattern[str], syntax: Syntax = DEFAULT) -> dict[str, list[str]]:
    """Item -> the files citing it in a comment of the keyword's kind."""
    cited: dict[str, list[str]] = {}
    for path, text in files.items():
        for match in keyword.finditer(text):
            for number in syntax.reference.findall(match.group(1)):
                cited.setdefault(f"{syntax.item_prefix}-{number}", []).append(path)
    return cited


def check_citations(
    text: str,
    implements: dict[str, list[str]],
    verifies: dict[str, list[str]],
    syntax: Syntax = DEFAULT,
    verifies_required: bool = True,
) -> list[str]:
    items = set(defined(text, syntax))
    problems = []
    # Implements: AD-012
    for kind, cited in (("Implements", implements), ("Verifies", verifies)):
        problems += [
            f"{item} is cited in {kind}: but not defined in the document ({', '.join(sorted(set(cited[item])))})"
            for item in sorted(set(cited) - items)
        ]
    # Implements: AD-013
    if verifies_required:
        verified = set(verifies) | checked_by_hand(text, syntax)
        problems += [
            f"{item} is implemented ({', '.join(sorted(set(implements[item])))}) but no test verifies it,"
            f" and its row does not say {syntax.checked_by_hand} how"
            for item in sorted(set(implements) & items)
            if item not in verified
        ]
    return problems


# Implements: AD-016
def checked_by_hand(text: str, syntax: Syntax = DEFAULT) -> set[str]:
    """The items whose own row carries the by-hand mark, followed by how they are checked."""
    marked = set()
    for line in prose(text).splitlines():
        if syntax.by_hand.search(line):
            marked |= {f"{syntax.item_prefix}-{a}" for a, _ in syntax.definition.findall(line)}
    return marked


# --- A project ------------------------------------------------------------------------------


def files(root: Path, patterns: Iterable[str]) -> tuple[dict[str, str], list[str]]:
    """Path -> text of each text file the patterns match, and the patterns that match none."""
    texts: dict[str, str] = {}
    unmatched = []
    for pattern in patterns:
        matched = [p for p in sorted(root.glob(pattern)) if p.is_file() and "__pycache__" not in p.parts]
        if not matched:
            unmatched.append(pattern)
        for path in matched:
            try:
                texts[path.relative_to(root).as_posix()] = path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue  # binaries cite nothing
    return texts, unmatched


# Implements: AD-002, AD-014
def run(config: Config) -> Result:
    """Every problem in the project, and the notes that are only warnings."""
    root = Path(config.root)
    syntax = config.syntax
    path = root / config.document
    if not path.is_file():
        return Result(problems=[f"the design document {config.document} is missing"])
    text = path.read_text(encoding="utf-8")
    plans, no_plans = files(root, config.plans)
    sources, no_sources = files(root, config.sources)
    tests, no_tests = files(root, config.tests)
    document_dir = posixpath.dirname(Path(config.document).as_posix())

    problems = (
        check_definitions(text, syntax)
        + check_items_line(text, syntax)
        + check_references(text, syntax)
        + check_arrows(text, syntax)
        + check_decision_links(text, plans, syntax, document_dir)
        + check_decision_anchors(plans, syntax)
    )
    if config.decisions_carried:
        problems += check_decisions_carried(text, plans, syntax)
    implements = citations(sources, IMPLEMENTS, syntax)
    verifies = citations(tests, VERIFIES, syntax)
    problems += check_citations(text, implements, verifies, syntax, config.verifies_required)

    notes = [f"the pattern {p!r} matches no file" for p in [*no_plans, *no_sources, *no_tests]]
    unrealised = [item for item in defined(text, syntax) if item not in implements]
    if unrealised:
        notes.append(f"{len(unrealised)} item(s) not yet implemented: " + ", ".join(unrealised))
    return Result(problems, notes)


# Implements: AD-002, AD-014
def check(config: Config) -> None:
    """Fail with every problem at once; warn about what is only a note."""
    result = run(config)
    for note in result.notes:
        warnings.warn(note, stacklevel=2)
    if result.problems:
        raise AssertionError(f"{len(result.problems)} traceability problem(s):\n" + "\n".join(result.problems))
