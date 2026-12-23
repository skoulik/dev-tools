"""The heavy traceability checker: how far each document is covered by those derived from it.

A project declares its documents, and the levels of the trace between them, in a
`traceability.toml`. The rules are the README's, one item each.

    python -m skoulik_dev_tools.traceability.levels                 report; fail on errors, or
                                                                    on an incomplete level
                                                                    marked required
    python -m skoulik_dev_tools.traceability.levels --require ID    also fail unless this level
                                                                    is complete
    python -m skoulik_dev_tools.traceability.levels --json          the same report, as JSON
    python -m skoulik_dev_tools.traceability.levels --github        also annotate errors and
                                                                    write the run summary, in
                                                                    GitHub Actions
    python -m skoulik_dev_tools.traceability.levels --sign UX-012   record UX-012 as reviewed
                                                                    against what it cites now;
                                                                    a document's name signs
                                                                    every item in it

It runs from the project's root, and finds `traceability.toml` there or in `tools/`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import textwrap
import tomllib
from dataclasses import dataclass
from pathlib import Path

# Where a project keeps its configuration, looked for in this order.
CONFIG_FILES = ("traceability.toml", "tools/traceability.toml")

# A definition is an anchor: <a id="fr-012"></a>. An "a" after the prefix marks a content
# ID (RQ-A001), which is an item only in a document whose `content` is set.
ANCHOR = re.compile(r'<a id="([a-z]+)-(a?)(\d{3})"></a>')
REF = re.compile(r"\b([A-Z]+)-(A?)(\d{3})\b")
LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
ANY_ANCHOR = re.compile(r'<a id="[^"]*"></a>')
ID = r"\b[A-Z]+-A?\d{3}\b"
RANGE = re.compile(rf"{ID}(?:\s+to\s+|\s*[–—]\s*){ID}")
FORMATS = {"markdown", "source"}
# Folders never looked inside, whatever the project; its `skip` names more.
SKIP = frozenset({".git", "node_modules"})


# Implements: AD-019
def load_config(root: Path, path: Path | None = None) -> dict:
    """The project's configuration: the file given, or the one found from its root."""
    if path is None:
        path = next((root / name for name in CONFIG_FILES if (root / name).is_file()), None)
        if path is None:
            raise SystemExit(f"no {' or '.join(CONFIG_FILES)} in {root}; run from the "
                             f"project's root, or give --config")
    with open(path, "rb") as f:
        return tomllib.load(f)


# Implements: AD-024, AD-031
def skipped(config: dict) -> frozenset[str]:
    """The names of the folders neither checker looks inside."""
    return SKIP | frozenset(config.get("skip", []))


@dataclass
class Item:
    id: str
    doc: str
    path: Path
    line: int
    text: str


def error(message: str, path: Path | None = None, line: int | None = None,
          root: Path | None = None) -> dict:
    file = path.relative_to(root).as_posix() if path and root else None
    return {"file": file, "line": line, "message": message}


def describe(e: dict) -> str:
    return f"{e['file']}:{e['line']}: {e['message']}" if e["file"] else e["message"]


def make_id(prefix: str, content: str, number: str) -> str:
    return f"{prefix.upper()}-{content.upper()}{number}"


def sort_key(item_id: str, order: dict[str, int]) -> tuple:
    prefix, _, rest = item_id.partition("-")
    return (order.get(prefix, len(order)), prefix, rest)


def files_of(root: Path, patterns: list[str]) -> list[Path]:
    found: list[Path] = []
    for pattern in patterns:
        if any(c in pattern for c in "*?["):
            found.extend(sorted(p for p in root.glob(pattern) if p.is_file()))
        elif (root / pattern).is_file():
            found.append(root / pattern)
    return found


def glob_regex(pattern: str) -> re.Pattern:
    """A glob as a regular expression over a path relative to the root, with "/" between
    its parts: "**/" matches any number of folders, "*" and "?" stay within one."""
    out, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif pattern[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif pattern[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(pattern[i]), i + 1
    return re.compile(out + r"\Z")


# Implements: AD-024
def source_files(root: Path, patterns: list[str], exclude: list[str] | None = None,
                 skip: frozenset[str] = SKIP) -> list[Path]:
    """The files matching any of the patterns and none of those excluded, walked from each
    pattern's fixed folder and never inside a folder named in `skip`."""
    found: dict[Path, None] = {}
    left_out = [glob_regex(p) for p in exclude or []]
    for pattern in patterns:
        regex = glob_regex(pattern)
        parts = pattern.split("/")
        fixed = next((i for i, p in enumerate(parts) if "*" in p or "?" in p), len(parts))
        base = root.joinpath(*parts[:fixed])
        if base.is_file():
            found[base] = None
            continue
        for folder, dirs, files in os.walk(base):
            dirs[:] = sorted(d for d in dirs if d not in skip)
            for file in sorted(files):
                path = Path(folder, file)
                relative = path.relative_to(root).as_posix()
                if regex.match(relative) and not any(x.match(relative) for x in left_out):
                    found[path] = None
    return list(found)


# Implements: AD-024
def citations(paths: list[Path], label: str) -> tuple[list[tuple[str, Path, int]],
                                                       list[tuple[str, Path, int]]]:
    """Each identifier the files cite in a comment naming `label` — `// Implements: AD-085,
    AD-086`, `# Implements: TC-014` — with where; and what is wrong with any such comment."""
    marker = re.compile(rf"(?:#|//|/\*|\*|<!--)\s*{re.escape(label)}\s*:(.*)")
    found, problems = [], []
    for path in paths:
        for i, line in enumerate(path.read_text(encoding="utf-8").splitlines()):
            m = marker.search(line)
            if not m:
                continue
            value = re.sub(r"\*/|-->", "", m.group(1))
            refs = [make_id(*r.groups()) for r in REF.finditer(value)]
            if RANGE.search(value):
                problems.append((f"gives a range under “{label}:”; list every identifier",
                                 path, i + 1))
            if not refs:
                problems.append((f"names nothing under “{label}:”", path, i + 1))
            found += [(ref, path, i + 1) for ref in refs]
    return found, problems


# Implements: AD-023
def field_value(text: str, label: str) -> str | None:
    """The value an item gives under `label`, lower-cased: to the end of its paragraph,
    its table cell, or a "·". None if the item has no such field."""
    m = re.search(rf"{re.escape(label)}\s*:", LINK.sub(r"\1", text.replace("*", "")))
    if not m:
        return None
    value = re.split(r"\n\s*\n|\||·", m.string[m.end():], maxsplit=1)[0]
    return " ".join(value.split()).rstrip(".").lower()


# Implements: AD-020
def parse(root: Path, name: str, spec: dict, owners: dict[str, str],
          errors: list[dict]) -> tuple[list[Item], bool]:
    """The items a document defines, and whether any of its files exist."""
    prefix = spec["prefix"].lower()
    items: list[Item] = []
    paths = files_of(root, spec["paths"])
    for path in paths:
        lines = path.read_text(encoding="utf-8").splitlines()
        breaks = [i for i, line in enumerate(lines)
                  if ANCHOR.search(line) or line.startswith("#") or line.strip() == "---"]
        for i, line in enumerate(lines):
            for m in ANCHOR.finditer(line):
                anchor_prefix, content, number = m.groups()
                item_id = make_id(anchor_prefix, content, number)
                if anchor_prefix != prefix:
                    owner = owners.get(anchor_prefix)
                    if owner:
                        errors.append(error(f"{item_id} is defined in {name}, but {owner} "
                                            f"owns {anchor_prefix.upper()}- identifiers",
                                            path, i + 1, root))
                    continue
                if content and not spec.get("content", False):
                    continue
                if line.lstrip().startswith("|"):
                    span = [line]
                else:
                    end = next((b for b in breaks if b > i), len(lines))
                    span = lines[i:end]
                items.append(Item(item_id, name, path, i + 1, "\n".join(span)))
    return items, bool(paths)


# Implements: AD-021
def declared(text: str, label: str) -> tuple[list[str], bool] | None:
    """The IDs an item declares under `label`, and whether it wrote a range.

    None if the item has no such field. The field runs to the end of its
    paragraph, or of its table cell.
    """
    text = LINK.sub(r"\1", text.replace("*", ""))
    found = False
    ids: list[str] = []
    has_range = False
    for m in re.finditer(rf"{re.escape(label)}\s*:", text):
        found = True
        value = re.split(r"\n\s*\n|\|", text[m.end():], maxsplit=1)[0]
        has_range = has_range or bool(RANGE.search(value))
        ids.extend(make_id(*r.groups()) for r in REF.finditer(value))
    return (list(dict.fromkeys(ids)), has_range) if found else None


# Implements: AD-025
def fingerprint(text: str) -> str:
    """A short hash of an item's wording, blind to anchors, link targets, emphasis
    and line wrapping."""
    text = LINK.sub(r"\1", ANY_ANCHOR.sub("", text)).replace("*", "")
    return hashlib.sha256(" ".join(text.split()).encode("utf-8")).hexdigest()[:12]


LEDGER_HEADER = """\
# Sign-offs: what each derived item was reviewed against, as fingerprints of its own
# text ("self") and of each item it cites. Written only by
#     python -m skoulik_dev_tools.traceability.levels --sign <item or document> ...
# after a person has reviewed the item. The commit that changes this file is the
# record of who signed off what.
"""


def ledger_path(root: Path, config: dict) -> Path | None:
    return root / config["signoffs"] if config.get("signoffs") else None


def read_ledger(path: Path) -> dict[str, dict[str, str]]:
    if not path.is_file():
        return {}
    with open(path, "rb") as f:
        return tomllib.load(f)


def write_ledger(path: Path, ledger: dict[str, dict[str, str]], order: dict[str, int]) -> None:
    lines = [LEDGER_HEADER.rstrip("\n")]
    for item_id in sorted(ledger, key=lambda i: sort_key(i, order)):
        entry = ledger[item_id]
        lines += ["", f'["{item_id}"]', f'self = "{entry["self"]}"']
        lines += [f'"{ref}" = "{entry[ref]}"'
                  for ref in sorted((k for k in entry if k != "self"),
                                    key=lambda i: sort_key(i, order))]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def retired_ids(root: Path, config: dict) -> set[str]:
    path = root / config["retired"] if config.get("retired") else None
    if not path or not path.is_file():
        return set()
    return {make_id(*m.groups()) for m in ANCHOR.finditer(path.read_text(encoding="utf-8"))}


# Implements: AD-019, AD-022
def analyse(root: Path, config: dict) -> dict:
    """Every level's coverage and sign-offs, and every error, as the JSON report gives them."""
    return _analyse(root, config)[0]


def _analyse(root: Path, config: dict) -> tuple[dict, dict]:
    """The result, and what `sign` needs: each derived item with the items it cites."""
    errors: list[dict] = []
    documents: dict = config["documents"]
    named = {name: spec for name, spec in documents.items() if "prefix" in spec}
    owners = {spec["prefix"].lower(): name for name, spec in named.items()}
    order = {spec["prefix"]: i for i, spec in enumerate(named.values())}

    for name, spec in documents.items():
        if spec.get("format", "markdown") not in FORMATS:
            raise SystemExit(f"the configuration: document {name} has unknown format "
                             f"{spec['format']!r}; implemented: {', '.join(sorted(FORMATS))}")
    for level in config["levels"]:
        for name in level["upstream"] + level["downstream"]:
            if name not in documents:
                raise SystemExit(f"the configuration: level {level['id']} names unknown "
                                 f"document {name}")
        if "field" not in level:
            raise SystemExit(f"the configuration: level {level['id']} names no `field` "
                             f"for its documents to declare")

    retired = retired_ids(root, config)
    items: dict[str, list[Item]] = {}
    present: dict[str, bool] = {}
    defined: dict[str, Item] = {}
    sources_of: dict[str, list[Path]] = {}
    for name, spec in documents.items():
        if spec.get("format") == "source":
            sources_of[name] = source_files(root, spec["paths"], spec.get("exclude"),
                                            skipped(config))
            items[name], present[name] = [], bool(sources_of[name])
            continue
        items[name], present[name] = parse(root, name, spec, owners, errors)
        for item in items[name]:
            first = defined.setdefault(item.id, item)
            if first is not item:
                errors.append(error(f"{item.id} is already defined at "
                                    f"{first.path.relative_to(root).as_posix()}:{first.line}",
                                    item.path, item.line, root))
            if item.id in retired:
                errors.append(error(f"{item.id} is retired but defined again",
                                    item.path, item.line, root))

    path = ledger_path(root, config)
    ledger = read_ledger(path) if path else None
    cites: dict[str, tuple[Item, list[Item]]] = {}
    levels = []
    for level in config["levels"]:
        label = level.get("field")
        upstream, left_out = [], {}
        only = level.get("only")
        for it in (it for name in level["upstream"] for it in items[name]):
            if only is None:
                upstream.append(it)
                continue
            value = field_value(it.text, only["field"])
            if value is None:
                errors.append(error(f"{it.id} has no “{only['field']}:” field",
                                    it.path, it.line, root))
            elif value not in only.get("allowed", only["values"]):
                errors.append(error(f"{it.id} gives “{only['field']}: {value}”, which is none "
                                    f"of {', '.join(only.get('allowed', only['values']))}",
                                    it.path, it.line, root))
            if value in only["values"]:
                upstream.append(it)
            else:
                left_out[it.id] = value
        upstream_ids = {it.id for it in upstream}
        cited: dict[str, dict[str, list[str]]] = {}
        mentions: dict[str, int] = {}

        def why_not(ref: str, field: str) -> str:
            if ref in retired:
                return "is retired"
            prefix, content, _ = REF.fullmatch(ref).groups()
            if prefix.lower() not in owners:
                return f"is no item, since no document here owns {prefix}- identifiers"
            if content and ref not in defined:
                return "is a content ID, and no document here counts it as an item"
            if ref in left_out:
                return (f"is not traced here, since its “{only['field']}:” is "
                        f"{left_out[ref] or 'missing'}")
            if ref in defined:
                return f"is in {defined[ref].doc}, which {field} does not trace to"
            return "is not defined"

        for name in level["downstream"]:
            if name in sources_of:
                found, problems = citations(sources_of[name], label)
                errors += [error(message, source, line, root) for message, source, line in problems]
                mentions[name] = len(found)
                for ref, source, line in found:
                    if ref in upstream_ids:
                        where = f"{source.relative_to(root).as_posix()}:{line}"
                        cited.setdefault(ref, {}).setdefault(name, []).append(where)
                    else:
                        errors.append(error(f"cites {ref}, which "
                                            f"{why_not(ref, f'{name}’s “{label}:”')}",
                                            source, line, root))
                continue
            for item in items[name]:
                def fail(message: str) -> None:
                    errors.append(error(message, item.path, item.line, root))

                decl = declared(item.text, label)
                if decl is None:
                    fail(f"{item.id} has no “{label}:” field")
                    continue
                refs, has_range = decl
                if has_range:
                    fail(f"{item.id} gives a range under “{label}:”; list every identifier")
                if not refs:
                    fail(f"{item.id} names nothing under “{label}:”")
                cites[item.id] = (item, [defined[r] for r in refs if r in upstream_ids])
                for ref in refs:
                    if ref in upstream_ids:
                        cited.setdefault(ref, {}).setdefault(name, []).append(item.id)
                        continue
                    fail(f"{item.id} cites {ref}, which {why_not(ref, f'“{label}:”')}")

        if level.get("single_document"):
            for ref, by_doc in sorted(cited.items(), key=lambda kv: sort_key(kv[0], order)):
                if len(by_doc) > 1:
                    detail = "; ".join(f"{d}: {', '.join(ids)}" for d, ids in by_doc.items())
                    target = defined[ref]
                    errors.append(error(
                        f"{ref} is covered from {len(by_doc)} documents ({detail}); split it "
                        f"in {target.doc} so that each part is covered from one",
                        target.path, target.line, root))

        total = len(upstream)
        covered = sum(1 for it in upstream if it.id in cited)
        signoff = None
        if ledger is not None:
            derived = [it for name in level["downstream"] for it in items[name]]
            signoff = {"signed": 0, "unsigned": [], "suspect": []}
            for item in derived:
                entry = ledger.get(item.id)
                if entry is None:
                    signoff["unsigned"].append(item.id)
                    continue
                own, upstream_cited = cites.get(item.id, (item, []))
                changed = [it.id for it in [own] + upstream_cited
                           if entry.get("self" if it is own else it.id) != fingerprint(it.text)]
                if changed:
                    signoff["suspect"].append({
                        "id": item.id, "changed": changed,
                        "file": item.path.relative_to(root).as_posix(), "line": item.line})
                else:
                    signoff["signed"] += 1
        levels.append({
            "id": level["id"],
            "field": label,
            "required": bool(level.get("required", False)),
            "upstream": level["upstream"],
            "downstream": {name: {"exists": present[name],
                                  "items": mentions.get(name, len(items[name])),
                                  "kind": "citations" if name in sources_of else "items",
                                  "covers": sum(1 for by in cited.values() if name in by)}
                           for name in level["downstream"]},
            "total": total,
            "covered": covered,
            "percent": round(100 * covered / total, 1) if total else None,
            "uncovered": sorted((it.id for it in upstream if it.id not in cited),
                                key=lambda i: sort_key(i, order)),
            **({"signoff": signoff} if signoff is not None else {}),
        })

    return ({"levels": levels, "errors": errors},
            {"cites": cites, "items": items, "order": order, "ledger": path})


# Implements: AD-025
def sign(root: Path, config: dict, targets: list[str]) -> list[str]:
    """Record the items named, or every item of a document named, as signed off against
    what they cite now. Entries for items that no longer exist are dropped. Returns the
    IDs signed."""
    _, context = _analyse(root, config)
    path = context["ledger"]
    if path is None:
        raise SystemExit("the configuration names no `signoffs` file")
    cites = context["cites"]
    chosen: list[str] = []
    for target in targets:
        if target in config["documents"]:
            chosen += [it.id for it in context["items"][target] if it.id in cites]
        elif target in cites:
            chosen.append(target)
        else:
            raise SystemExit(f"{target} is neither a derived item with a trace field "
                             f"nor a document")
    ledger = {k: v for k, v in read_ledger(path).items() if k in cites}
    for item_id in chosen:
        item, upstream = cites[item_id]
        ledger[item_id] = {"self": fingerprint(item.text),
                           **{it.id: fingerprint(it.text) for it in upstream}}
    write_ledger(path, ledger, context["order"])
    return list(dict.fromkeys(chosen))


def pending(level: dict) -> bool:
    """Whether a level has derived items not signed off at their current text."""
    s = level.get("signoff")
    return bool(s and (s["unsigned"] or s["suspect"]))


def describe_suspect(s: dict) -> str:
    what = ["its own text" if i == s["id"] else i for i in s["changed"]]
    return f"{s['id']}: changed since sign-off — {', '.join(what)}"


def coverage(level: dict) -> str:
    if not level["total"]:
        return f"nothing to cover yet — {', '.join(level['upstream'])} define no items"
    return f"{level['covered']} of {level['total']} ({level['percent']:.1f}%)"


def sources(level: dict) -> str:
    return "; ".join(f"{name} {d['covers']} ({d['items']} {d.get('kind', 'items')}"
                     f"{'' if d['exists'] else ', no file'})"
                     for name, d in level["downstream"].items())


# Implements: AD-027
def report(result: dict) -> str:
    out: list[str] = []
    for level in result["levels"]:
        gate = ", required" if level["required"] else ""
        how = f"“{level['field']}:”" if level["field"] else "cited in code"
        out.append(f"== {level['id']}: {', '.join(level['upstream'])} → "
                   f"{', '.join(level['downstream'])}  ({how}{gate}) ==")
        out.append(f"Covered:   {coverage(level)}")
        out.append(f"From:      {sources(level)}")
        if level["uncovered"]:
            out.append(f"Uncovered: {len(level['uncovered'])}")
            out.extend(textwrap.wrap(", ".join(level["uncovered"]), 88,
                                     initial_indent="  ", subsequent_indent="  "))
        s = level.get("signoff")
        if s and (s["signed"] or s["unsigned"] or s["suspect"]):
            derived = s["signed"] + len(s["unsigned"]) + len(s["suspect"])
            out.append(f"Signed off: {s['signed']} of {derived} derived items")
            if s["unsigned"]:
                out.append(f"Not signed off: {len(s['unsigned'])}")
                out.extend(textwrap.wrap(", ".join(s["unsigned"]), 88,
                                         initial_indent="  ", subsequent_indent="  "))
            if s["suspect"]:
                out.append(f"Suspect: {len(s['suspect'])}")
                out.extend(f"  {describe_suspect(x)}" for x in s["suspect"])
        out.append("")
    if result["errors"]:
        out.append(f"Errors: {len(result['errors'])}")
        out.extend(f"  {describe(e)}" for e in result["errors"])
    else:
        out.append("Errors: none")
    if result["incomplete"]:
        out.append(f"Required but incomplete: {', '.join(result['incomplete'])}")
    return "\n".join(out)


# Implements: AD-027
def summary(result: dict) -> str:
    """The report as Markdown, for the GitHub Actions run summary."""
    out = ["## Traceability", "",
           "| Level | Covered | From | Required |", "|---|---|---|---|"]
    for level in result["levels"]:
        name = f"{level['id']}: {', '.join(level['upstream'])} → {', '.join(level['downstream'])}"
        out.append(f"| {name} | {coverage(level)} | {sources(level)} | "
                   f"{'yes' if level['required'] else 'no'} |")
    for level in result["levels"]:
        if level["uncovered"]:
            out += ["", f"<details><summary>{level['id']}: {len(level['uncovered'])} "
                        f"uncovered</summary>", "", ", ".join(level["uncovered"]), "", "</details>"]
        s = level.get("signoff")
        if s and s["unsigned"]:
            out += ["", f"<details><summary>{level['id']}: {len(s['unsigned'])} not signed "
                        f"off</summary>", "", ", ".join(s["unsigned"]), "", "</details>"]
        if s and s["suspect"]:
            out += ["", f"**{level['id']}: {len(s['suspect'])} suspect**", ""]
            out += [f"- {describe_suspect(x)}" for x in s["suspect"]]
    out.append("")
    if result["errors"]:
        out.append(f"**Errors: {len(result['errors'])}**")
        out += [""] + [f"- {describe(e)}" for e in result["errors"]]
    else:
        out.append("No errors.")
    if result["incomplete"]:
        out += ["", f"**Required but incomplete:** {', '.join(result['incomplete'])}"]
    return "\n".join(out) + "\n"


# Implements: AD-027
def annotate(errors: list[dict], title: str, kind: str = "error") -> str:
    """GitHub Actions workflow commands, one annotation (error or warning) each."""
    def escape(value: str, prop: bool = False) -> str:
        value = value.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
        return value.replace(":", "%3A").replace(",", "%2C") if prop else value

    lines = []
    for e in errors:
        where = f"file={escape(e['file'], True)},line={e['line']}," if e["file"] else ""
        lines.append(f"::{kind} {where}title={escape(title, True)}::{escape(e['message'])}")
    return "\n".join(lines)


def publish(markdown: str) -> None:
    """Append to the GitHub Actions run summary, if there is one."""
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(markdown)


# Implements: AD-018, AD-026
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=Path("."),
                        help="the project's root; by default the current folder")
    parser.add_argument("--config", type=Path,
                        help="the configuration; by default " + " or ".join(CONFIG_FILES))
    parser.add_argument("--require", action="append", default=[], metavar="LEVEL",
                        help="fail unless this level is fully covered; repeatable, or 'all'")
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    parser.add_argument("--json-out", type=Path, metavar="FILE",
                        help="also write the result as JSON to FILE")
    parser.add_argument("--github", action="store_true",
                        help="annotate errors and write the run summary (GitHub Actions)")
    parser.add_argument("--sign", nargs="+", metavar="ITEM",
                        help="record these derived items, or every item of a document "
                             "named, as reviewed; sign only what a person has reviewed")
    args = parser.parse_args(argv)

    root = args.root.resolve()
    config = load_config(root, args.config)
    if args.sign:
        signed = sign(root, config, args.sign)
        print(f"Signed off: {', '.join(signed) or 'nothing'}\n")
    result = analyse(root, config)

    ids = [level["id"] for level in result["levels"]]
    for level_id in args.require:
        if level_id != "all" and level_id not in ids:
            parser.error(f"unknown level {level_id!r}; levels are {', '.join(ids)}")
    result["incomplete"] = [
        level["id"] for level in result["levels"]
        if (level["required"] or level["id"] in args.require or "all" in args.require)
        and (not level["total"] or level["uncovered"] or pending(level))]

    if args.json_out:
        args.json_out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n",
                                 encoding="utf-8")
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(report(result))
    if args.github:
        incomplete = [error(f"level {i} is required but incomplete")
                      for i in result["incomplete"]]
        commands = annotate(result["errors"] + incomplete, "Traceability")
        suspects = [{"file": x["file"], "line": x["line"],
                     "message": describe_suspect(x) + "; review it, then --sign it"}
                    for level in result["levels"]
                    for x in level.get("signoff", {}).get("suspect", [])]
        warnings = annotate(suspects, "Traceability", "warning")
        for text in (commands, warnings):
            if text:
                print(text)
        publish(summary(result))
    return 1 if result["errors"] or result["incomplete"] else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # a piped Windows console is not UTF-8
    sys.exit(main())
