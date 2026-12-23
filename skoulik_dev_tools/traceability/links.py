"""The link checker: every link in a project's Markdown, and every identifier a link.

It shares the heavy checker's `traceability.toml`. The rules are the README's, one item each.

    python -m skoulik_dev_tools.traceability.links             report; fail on errors
    python -m skoulik_dev_tools.traceability.links --github    also annotate errors and write
                                                               the run summary, in GitHub
                                                               Actions

It runs from the project's root, and finds `traceability.toml` there or in `tools/`.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path
from urllib.parse import unquote

from skoulik_dev_tools.traceability import levels
from skoulik_dev_tools.traceability.levels import describe, error

ANCHOR = re.compile(r'<a id="([^"]+)"></a>')
DEFINITION = re.compile(r'<a id="([a-z]+-a?\d{3})"></a>\s*\**\s*([A-Z]+-A?\d{3})?')
IDENTIFIER = re.compile(r"\b[A-Z]{1,4}-A?\d{3}\b")
LINK = re.compile(r"!?\[([^\]]*)\]\(\s*<?([^)\s>]*)>?(?:\s+\"[^\"]*\")?\s*\)")
IMAGE = re.compile(r'<img\b[^>]*?\bsrc="([^"]*)"')
HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.*?)\s*#*\s*$")
EXTERNAL = re.compile(r"^[a-z][a-z0-9+.-]*:", re.IGNORECASE)


# Implements: AD-031
def without_code(text: str) -> list[str]:
    """The file's lines, with fenced blocks blanked and code spans removed."""
    lines, fence = [], None
    for line in text.splitlines():
        marker = re.match(r"^\s*(`{3,}|~{3,})", line)
        if fence:
            if marker and marker.group(1)[0] == fence[0] and len(marker.group(1)) >= len(fence):
                fence = None
            lines.append("")
            continue
        if marker:
            fence = marker.group(1)
            lines.append("")
            continue
        lines.append(re.sub(r"(`+).*?\1", "", line))
    return lines


def slug(heading: str) -> str:
    """GitHub's anchor for a heading."""
    text = re.sub(r"<[^>]+>", "", heading)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[^\w\- ]", "", text.strip().lower())
    return text.replace(" ", "-")


# Implements: AD-029
def anchors_of(lines: list[str]) -> set[str]:
    found: set[str] = set()
    seen: dict[str, int] = {}
    for line in lines:
        found.update(ANCHOR.findall(line))
        m = HEADING.match(line)
        if m:
            base = slug(m.group(1))
            n = seen.get(base, 0)
            seen[base] = n + 1
            found.add(base if n == 0 else f"{base}-{n}")
    return found


# Implements: AD-031
def markdown_files(root: Path, skip: frozenset[str] = levels.SKIP) -> list[Path]:
    """Every Markdown file of the project, outside the folders named in `skip`."""
    found = []
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in skip]
        found += [Path(folder, f) for f in files if f.endswith(".md")]
    return sorted(found)


# Implements: AD-029, AD-030, AD-032
def check(root: Path, config: dict) -> dict:
    files = markdown_files(root, levels.skipped(config))
    text = {p: without_code(p.read_text(encoding="utf-8")) for p in files}
    anchors = {p.resolve(): anchors_of(lines) for p, lines in text.items()}
    defined = {a.upper() for lines in text.values() for line in lines
               for a in ANCHOR.findall(line) if re.fullmatch(r"[a-z]+-a?\d{3}", a)}
    retired = levels.retired_ids(root, config)
    history = {(root / p).resolve() for p in config.get("links", {}).get("history", [])}
    errors: list[dict] = []
    links = 0

    for path, lines in text.items():
        may_cite_retired = path.resolve() in history
        for number, line in enumerate(lines, 1):
            def fail(message: str) -> None:
                errors.append(error(message, path, number, root))

            targets = [m.groups() for m in LINK.finditer(line)]
            targets += [("", m.group(1)) for m in IMAGE.finditer(line)]
            for label, target in targets:
                if not target or EXTERNAL.match(target):
                    continue
                links += 1
                file_part, _, anchor = target.partition("#")
                resolved = (path.parent / unquote(file_part)).resolve() if file_part \
                    else path.resolve()
                if not resolved.exists():
                    fail(f"links to {file_part}, which does not exist")
                    continue
                if anchor and resolved.suffix == ".md" and anchor not in anchors.get(
                        resolved, set()):
                    fail(f"links to #{anchor} in {resolved.name}, which has no such anchor")
                    continue
                labelled = label.replace("*", "").strip()
                if IDENTIFIER.fullmatch(labelled):
                    if anchor != labelled.lower():
                        fail(f"link labelled {labelled} points at "
                             f"{'#' + anchor if anchor else 'no anchor'}")
                    elif labelled in retired and not may_cite_retired:
                        fail(f"cites {labelled}, which is retired; cite what replaced it")

            rest = DEFINITION.sub(
                lambda d: "" if not d.group(2) or d.group(2).lower() == d.group(1)
                else d.group(2), line)
            rest = re.sub(r"<img\b[^>]*>", "", LINK.sub("", rest))
            for mention in IDENTIFIER.findall(rest):
                if mention not in defined:
                    continue
                if mention in retired and not may_cite_retired:
                    fail(f"mentions {mention}, which is retired; cite what replaced it")
                else:
                    fail(f"mentions {mention} without linking it to its definition")

    return {"files": len(files), "links": links, "errors": errors}


def report(result: dict) -> str:
    out = [f"Checked {result['links']} links in {result['files']} Markdown files."]
    if result["errors"]:
        out.append(f"Errors: {len(result['errors'])}")
        out.extend(f"  {describe(e)}" for e in result["errors"])
    else:
        out.append("Errors: none")
    return "\n".join(out)


def summary(result: dict) -> str:
    out = ["## Links", "",
           f"Checked {result['links']} links in {result['files']} Markdown files.", ""]
    if result["errors"]:
        out.append(f"**Errors: {len(result['errors'])}**")
        out += [""] + [f"- {describe(e)}" for e in result["errors"]]
    else:
        out.append("No errors.")
    return "\n".join(out) + "\n"


# Implements: AD-028
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=Path("."),
                        help="the project's root; by default the current folder")
    parser.add_argument("--config", type=Path,
                        help="the configuration; by default " + " or ".join(levels.CONFIG_FILES))
    parser.add_argument("--github", action="store_true",
                        help="annotate errors and write the run summary (GitHub Actions)")
    args = parser.parse_args(argv)

    root = args.root.resolve()
    result = check(root, levels.load_config(root, args.config))
    print(report(result))
    if args.github:
        commands = levels.annotate(result["errors"], "Links")
        if commands:
            print(commands)
        levels.publish(summary(result))
    return 1 if result["errors"] else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # a piped Windows console is not UTF-8
    sys.exit(main())
