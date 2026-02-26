"""Logseq markdown parsing utilities."""

import re
from datetime import datetime
from pathlib import Path

WIKILINK = re.compile(r"\[\[([^\]]+)\]\]")
HASHTAG_LINK = re.compile(r"#\[\[([^\]]+)\]\]")

# Logseq metadata properties to strip during indexing
_METADATA_RE = re.compile(
    r"^(collapsed|id|heading|background-color"
    r"|card-last-interval|card-repeats|card-ease-factor"
    r"|card-next-schedule|card-last-reviewed|card-last-score):: "
)


def iter_md_files(graph_path: Path):
    """Yield (relative_path, full_path) for every .md in pages/ and journals/."""
    for folder in ("pages", "journals"):
        d = graph_path / folder
        if not d.is_dir():
            continue
        for f in sorted(d.rglob("*.md")):
            yield f.relative_to(graph_path), f


def page_name(rel: Path) -> str:
    """Derive the Logseq page name from a relative path."""
    return rel.stem.replace("___", "/").replace("%2F", "/")


def parse_journal_date(name: str):
    """Try to extract a date from a journal filename like 2026_02_21.

    Returns YYYY-MM-DD string or None.
    """
    try:
        return datetime.strptime(name, "%Y_%m_%d").strftime("%Y-%m-%d")
    except ValueError:
        return None


def extract_wikilinks(text: str) -> set:
    """Return set of page names linked via [[...]] or #[[...]]."""
    links = set()
    for m in WIKILINK.finditer(text):
        links.add(m.group(1))
    for m in HASHTAG_LINK.finditer(text):
        links.add(m.group(1))
    return links


def clean_content(text: str) -> str:
    """Strip Logseq metadata properties for cleaner indexing."""
    lines = []
    for line in text.splitlines():
        stripped = line.strip()
        if _METADATA_RE.match(stripped):
            continue
        lines.append(line)
    return "\n".join(lines)
