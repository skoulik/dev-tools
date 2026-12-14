"""The light checker's rules, each run on small synthetic documents carrying one defect.

A check that stopped matching would pass on a real document by finding nothing; here every
rule has to find the defect it exists for.
"""

from __future__ import annotations

import warnings
from pathlib import Path

import pytest

from skoulik_dev_tools.traceability.architecture import (
    IMPLEMENTS,
    VERIFIES,
    Config,
    Syntax,
    check,
    check_arrows,
    check_citations,
    check_decision_anchors,
    check_decision_links,
    check_decisions_carried,
    check_definitions,
    check_items_line,
    check_references,
    checked_by_hand,
    citations,
    defined,
    run,
)

PLAN = "planning/2026-01-01-plan.md"
LINK = f"[D1]({PLAN}#d1)"
D2_UNCARRIED = (
    "D2 is carried by no item, and its plan neither marks it *Not built:* nor says it is"
    " *Superseded by* another"
)
GOOD_PLAN = '# Plan\n\n- <a id="d1"></a>**D1 — One** (2026-01-01). Carried.\n'
GOOD = f"""| **Items** | [AD-001](#ad-001) to [AD-002](#ad-002). The next takes **AD-003** |

```mermaid
flowchart LR
    a -->|call · AD-001| b
```

| Item | From | To | Decisions |
|---|---|---|---|
| <a id="ad-001"></a>**AD-001** | a | b | {LINK} |
| <a id="ad-002"></a>**AD-002** | b | c, see [AD-001](#ad-001) | |
"""


def _all(text: str, plans: dict[str, str]) -> list[str]:
    return (
        check_definitions(text)
        + check_items_line(text)
        + check_references(text)
        + check_arrows(text)
        + check_decision_links(text, plans)
        + check_decision_anchors(plans)
        + check_decisions_carried(text, plans)
    )


# Verifies: AD-004, AD-005, AD-006, AD-007, AD-008, AD-009, AD-010
def test_a_well_formed_document_has_no_problems():
    assert _all(GOOD, {PLAN: GOOD_PLAN}) == []


# Verifies: AD-003
def test_code_spans_and_fenced_blocks_are_examples_and_are_ignored():
    examples = (
        GOOD
        + '\nA definition is written `<a id="ad-009"></a>**AD-009**`, and a link `[D7](x.md#d7)`.\n'
        + "\n```\n| <a id=\"ad-008\"></a>**AD-008** | cites AD-077 and D5 |\n```\n"
    )
    assert defined(examples) == ["AD-001", "AD-002"]
    assert _all(examples, {PLAN: GOOD_PLAN}) == []


# Verifies: AD-004
def test_a_document_with_no_items_fails_rather_than_passing_empty():
    assert "no item is defined" in check_definitions("# Nothing here\n")


# Verifies: AD-004
def test_a_malformed_or_duplicated_definition_fails():
    unlabelled = GOOD.replace('<a id="ad-002"></a>**AD-002**', '<a id="ad-002"></a>AD-002')
    assert "an anchor without its **AD-nnn** label" in check_definitions(unlabelled)
    mislabelled = GOOD.replace('<a id="ad-002"></a>**AD-002**', '<a id="ad-002"></a>**AD-004**')
    assert "anchor and label disagree: ad-002/AD-004" in check_definitions(mislabelled)
    twice = GOOD.replace('<a id="ad-002"></a>**AD-002**', '<a id="ad-001"></a>**AD-001**')
    assert "AD-001 is defined more than once" in check_definitions(twice)


# Verifies: AD-005
def test_an_items_line_that_disagrees_with_the_items_fails():
    stale = GOOD.replace("**AD-003**", "**AD-004**")
    assert check_items_line(stale) == [
        "the Items line says first, last, next = (1, 2, 4); the items give (1, 2, 3)"
    ]
    assert check_items_line(GOOD.replace("**Items**", "Items")) == ["the header's Items line is missing"]


# Verifies: AD-006
def test_a_reference_to_an_undefined_item_fails():
    assert check_references(GOOD + "See AD-009.\n") == ["AD-009 is referred to but never defined"]


# Verifies: AD-007
def test_an_arrow_without_exactly_one_defined_item_fails():
    bare = GOOD.replace("|call · AD-001|", "|call|")
    assert check_arrows(bare) == ["line 5: an arrow needs exactly one item: a -->|call| b"]
    two = GOOD.replace("|call · AD-001|", "|call · AD-001, AD-002|")
    assert len(check_arrows(two)) == 1
    unknown = GOOD.replace("|call · AD-001|", "|call · AD-007|")
    assert check_arrows(unknown) == ["line 5: AD-007 is not defined"]
    for arrow in ("-.->", "==>", "---"):
        assert check_arrows(bare.replace("-->", arrow)), f"{arrow} was not seen as an arrow"


# Verifies: AD-008
def test_a_decision_named_without_its_link_or_linked_wrongly_fails():
    plans = {PLAN: GOOD_PLAN}
    assert check_decision_links(GOOD + "As D1 says.\n", plans) == ["D1 is not a link to its decision"]
    assert check_decision_links(GOOD + "As `D1` says.\n", plans) == []
    wrong = GOOD.replace(f"{PLAN}#d1", f"{PLAN}#d2")
    assert check_decision_links(wrong, plans) == ["[D1] links to #d2"]
    assert check_decision_links(GOOD, {}) == [f"[D1] links to {PLAN}, which is not a plan"]
    unanchored = GOOD_PLAN.replace('<a id="d1"></a>', "")
    assert check_decision_links(GOOD, {PLAN: unanchored}) == [f"[D1]: {PLAN} has no anchor d1"]


# Verifies: AD-008
def test_a_decision_link_is_relative_to_the_document():
    nested = GOOD.replace(f"({PLAN}#d1)", f"(../{PLAN}#d1)")
    assert check_decision_links(nested, {PLAN: GOOD_PLAN}, document_dir="design") == []
    assert check_decision_links(nested, {PLAN: GOOD_PLAN}) == [
        f"[D1] links to ../{PLAN}, which is not a plan"
    ]


# Verifies: AD-009
def test_a_decision_number_defined_twice_or_mislabelled_fails():
    other = "planning/2026-02-01-plan.md"
    assert check_decision_anchors({PLAN: GOOD_PLAN, other: GOOD_PLAN}) == [
        f"D1 is defined more than once: ['{PLAN}', '{other}']"
    ]
    mislabelled = GOOD_PLAN.replace("**D1 —", "**D2 —")
    assert check_decision_anchors({PLAN: mislabelled}) == [f"{PLAN}: anchor d1 is not followed by **D1 —"]
    hyphen = GOOD_PLAN.replace("**D1 —", "**D1 -")
    assert check_decision_anchors({PLAN: hyphen}) == [f"{PLAN}: anchor d1 is not followed by **D1 —"]


# Verifies: AD-010
def test_a_decision_no_item_carries_fails_unless_marked_not_built():
    second = '- <a id="d2"></a>**D2 — Two** (2026-01-01). How we work.\n'
    plan = GOOD_PLAN + second
    missing = [D2_UNCARRIED]
    assert check_decisions_carried(GOOD, {PLAN: plan}) == missing
    marked = GOOD_PLAN + second.replace("How we work.", "*Not built:* how we work.")
    assert check_decisions_carried(GOOD, {PLAN: marked}) == []
    # The mark belongs to the decision it is written in, not to the one after it,
    leaking = GOOD_PLAN.replace("Carried.", "*Not built:* x.") + second
    assert check_decisions_carried(GOOD, {PLAN: leaking}) == missing
    # and an example of the mark in a code span is not the mark.
    quoted = GOOD_PLAN + second.replace("How we work.", "Unlike `*Not built:*`.")
    assert check_decisions_carried(GOOD, {PLAN: quoted}) == missing


# Verifies: AD-010
def test_a_decision_linked_only_outside_an_items_row_is_not_carried():
    second = '- <a id="d2"></a>**D2 — Two** (2026-01-01).\n'
    prose_link = GOOD + f"\nAs [D2]({PLAN}#d2) explains.\n"
    assert check_decisions_carried(prose_link, {PLAN: GOOD_PLAN + second}) == [D2_UNCARRIED]


_REPLACED = '- <a id="d2"></a>**D2 — Two** (2026-01-01). Once so. {note}\n'


# Verifies: AD-017
def test_a_superseded_decision_needs_no_item_of_its_own():
    note = "*Superseded by [D1](2026-01-01-plan.md#d1) (2026-02-01): now otherwise.*"
    assert check_decisions_carried(GOOD, {PLAN: GOOD_PLAN + _REPLACED.format(note=note)}) == []
    # The one that replaced it is checked in its turn.
    uncarried_d1 = GOOD.replace(f" {LINK} |", " |")
    assert check_decisions_carried(uncarried_d1, {PLAN: GOOD_PLAN + _REPLACED.format(note=note)}) == [
        D2_UNCARRIED.replace("D2", "D1")
    ]


# Verifies: AD-017
def test_a_superseding_decision_must_exist_and_be_linked_as_itself():
    plans = {PLAN: GOOD_PLAN + _REPLACED.format(note="*Superseded by [D9](x.md#d9).*")}
    assert check_decisions_carried(GOOD, plans) == ["D2 is superseded by D9, which no plan defines"]
    plans = {PLAN: GOOD_PLAN + _REPLACED.format(note="*Superseded by [D1](x.md#d3).*")}
    assert check_decisions_carried(GOOD, plans) == ["D2 is superseded by [D1], which links to #d3"]
    for not_a_note in ("Superseded by [D1](x.md#d1).", "`*Superseded by [D1](x.md#d1)`",
                       "*Superseded by D1.*"):
        plans = {PLAN: GOOD_PLAN + _REPLACED.format(note=not_a_note)}
        assert check_decisions_carried(GOOD, plans) == [D2_UNCARRIED], not_a_note


# Verifies: AD-011, AD-013
def test_an_implemented_item_no_test_verifies_fails_unless_switched_off():
    code = {"example/a.py": "# Implements: AD-001, AD-002\n"}
    tests = {"tests/test_a.py": "# Verifies: AD-001\n"}
    implements, verifies = citations(code, IMPLEMENTS), citations(tests, VERIFIES)
    assert check_citations(GOOD, implements, verifies) == [
        "AD-002 is implemented (example/a.py) but no test verifies it,"
        " and its row does not say *Checked by hand:* how"
    ]
    assert check_citations(GOOD, implements, verifies, verifies_required=False) == []
    tests["tests/test_a.py"] += "# Verifies: AD-002\n"
    assert check_citations(GOOD, implements, citations(tests, VERIFIES)) == []


# Verifies: AD-012
def test_a_citation_of_an_undefined_item_fails():
    code = {"example/a.py": '"""Implements: AD-009"""\n'}
    tests = {"tests/test_a.py": "# Verifies: AD-008\n"}
    assert check_citations(GOOD, citations(code, IMPLEMENTS), citations(tests, VERIFIES)) == [
        "AD-009 is cited in Implements: but not defined in the document (example/a.py)",
        "AD-008 is cited in Verifies: but not defined in the document (tests/test_a.py)",
    ]


# Verifies: AD-011
def test_only_a_line_that_opens_with_the_word_cites():
    text = 'x = "# Implements: AD-001"\n"""Implements: AD-002"""\n    #Implements: AD-003, AD-004\n'
    assert sorted(citations({"a.py": text}, IMPLEMENTS)) == ["AD-002", "AD-003", "AD-004"]


# Verifies: AD-011
def test_the_common_comment_openings_cite_and_a_mid_sentence_mention_does_not():
    openings = {
        "a.xml": "  <!-- Implements: AD-001 -->\n",
        "a.iss": "; Implements: AD-002\n",
        "a.ts": "// Implements: AD-003\n",
        "a.c": "/* Implements: AD-004 */\n",
        "b.c": " * Implements: AD-005\n",
        "a.sql": "-- Implements: AD-006\n",
        "a.cmd": "rem Implements: AD-007\n:: Implements: AD-008\n",
        "a.yml": "      # Implements: AD-009\n",
        "b.yml": "      # the folder beside it. Implements: AD-010\n",
        "c.py": "x = 1  # Implements: AD-011\n",
    }
    assert sorted(citations(openings, IMPLEMENTS)) == [f"AD-00{n}" for n in range(1, 10)]


_BY_HAND_ROW = '| <a id="ad-002"></a>**AD-002** | b | c, see [AD-001](#ad-001) | |'


# Verifies: AD-013, AD-016
def test_an_item_checked_by_hand_needs_no_test():
    code = {"example/a.py": "# Implements: AD-001, AD-002\n"}
    tests = {"tests/test_a.py": "# Verifies: AD-001\n"}
    implements, verifies = citations(code, IMPLEMENTS), citations(tests, VERIFIES)
    marked = GOOD.replace(_BY_HAND_ROW, _BY_HAND_ROW[:-3] + " *Checked by hand:* installing it | |")
    assert checked_by_hand(marked) == {"AD-002"}
    assert check_citations(marked, implements, verifies) == []


# Verifies: AD-016
def test_the_mark_counts_only_in_the_items_row_outside_code_and_with_how():
    without_how = GOOD.replace(_BY_HAND_ROW, _BY_HAND_ROW[:-3] + " *Checked by hand:* | |")
    quoted = GOOD.replace(_BY_HAND_ROW, _BY_HAND_ROW[:-3] + " `*Checked by hand:* x` | |")
    elsewhere = GOOD + "\nAD-002 is *Checked by hand:* installing it.\n"
    for text in (without_how, quoted, elsewhere):
        assert checked_by_hand(text) == set(), text
    assert checked_by_hand(GOOD.replace(_BY_HAND_ROW, _BY_HAND_ROW[:-3] + " *By eye:* y | |"),
                           Syntax(checked_by_hand="*By eye:*")) == {"AD-002"}


# Verifies: AD-002
def test_the_prefixes_and_the_mark_are_settings():
    syntax = Syntax(item_prefix="DS", decision_prefix="Q", not_built="*Process:*")
    plan = '- <a id="q1"></a>**Q1 — One**.\n- <a id="q2"></a>**Q2 — Two**. *Process:* only.\n'
    text = (
        "| **Items** | [DS-001](#ds-001) to [DS-001](#ds-001). The next takes **DS-002** |\n"
        f'| <a id="ds-001"></a>**DS-001** | x | [Q1]({PLAN}#q1) |\n'
    )
    assert defined(text, syntax) == ["DS-001"]
    assert check_items_line(text, syntax) == []
    assert check_decision_links(text, {PLAN: plan}, syntax) == []
    assert check_decision_anchors({PLAN: plan}, syntax) == []
    assert check_decisions_carried(text, {PLAN: plan}, syntax) == []
    assert check_definitions(text) == ["no item is defined"]  # the default prefix finds none


# --- A whole project, on disk ---------------------------------------------------------------


def _project(root: Path, code: str, test: str) -> Config:
    (root / "planning").mkdir()
    (root / PLAN).write_text(GOOD_PLAN, encoding="utf-8")
    (root / "ARCHITECTURE.md").write_text(GOOD, encoding="utf-8")
    (root / "example").mkdir()
    (root / "example" / "a.py").write_text(code, encoding="utf-8")
    (root / "tests").mkdir()
    (root / "tests" / "test_a.py").write_text(test, encoding="utf-8")
    return Config(root=root, sources=["example/**/*.py"], tests=["tests/**/*.py"])


# Verifies: AD-002, AD-014
def test_a_clean_project_passes_and_warns_about_what_is_not_implemented(tmp_path):
    config = _project(tmp_path, "# Implements: AD-001\n", "# Verifies: AD-001\n")
    assert run(config).problems == []
    with pytest.warns(UserWarning, match=r"1 item\(s\) not yet implemented: AD-002"):
        check(config)


# Verifies: AD-002
def test_a_project_with_problems_fails_with_all_of_them(tmp_path):
    config = _project(tmp_path, "# Implements: AD-001, AD-002, AD-005\n", "\n")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with pytest.raises(AssertionError) as failure:
            check(config)
    message = str(failure.value)
    assert message.startswith("3 traceability problem(s):")
    assert "AD-005 is cited in Implements:" in message
    assert "AD-001 is implemented" in message and "AD-002 is implemented" in message


# Verifies: AD-002
def test_a_missing_document_fails(tmp_path):
    assert run(Config(root=tmp_path)).problems == ["the design document ARCHITECTURE.md is missing"]


# Verifies: AD-014
def test_a_pattern_that_matches_nothing_is_a_note(tmp_path):
    _project(tmp_path, "# Implements: AD-001\n", "# Verifies: AD-001\n")
    config = Config(root=tmp_path, sources=["example/**/*.py", "nowhere/*.py"], tests=["tests/**/*.py"])
    assert "the pattern 'nowhere/*.py' matches no file" in run(config).notes
