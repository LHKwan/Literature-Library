"""The documents: links to files, pictures and headings of the repository lead somewhere.

The only test GitHub runs when a change touches nothing but documents.
"""
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
DOCS = [REPO / "README.md", REPO / "library_tools" / "README.md", REPO / "tests" / "README.md",
        *sorted((REPO / "docs").glob("*.md")), *sorted((REPO / ".claude").glob("skills/*/*.md"))]


def prose(path):
    """Text of a document without code blocks (their links and # lines are examples)."""
    return re.sub(r"^```.*?^```", "", path.read_text(encoding="utf-8"), flags=re.S | re.M)


def anchors(path):
    """Anchors GitHub gives the headings of a document."""
    heads = re.findall(r"^#+ +(.+?) *$", prose(path), re.M)
    return {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in heads}


def broken_links(path):
    """Links of a document that lead to no file or heading of the repository."""
    text = re.sub(r"`[^`\n]*`(?!\])", "", prose(path))
    out = []
    for link in re.findall(r"\]\(([^)\s]+)\)", text):
        if re.match(r"[a-z]+:", link):   # a web address: tests run offline
            continue
        name, _, anchor = link.partition("#")
        target = (path.parent / name).resolve() if name else path
        if not target.exists() or (anchor and target.suffix == ".md" and anchor not in anchors(target)):
            out.append(link)
    return out


@pytest.mark.parametrize("path", DOCS, ids=lambda p: p.relative_to(REPO).as_posix())
def test_links_lead_somewhere(path):
    assert broken_links(path) == []


def test_broken_links_are_found(tmp_path):
    doc = tmp_path / "a.md"
    doc.write_text("# One, two\n[good](#one-two) [file](a.md) [web](https://x.org) `[code](none.md)`\n"
                   "[`gone`](none.md) [bad](#three) ![pic](no.png)\n", encoding="utf-8")
    assert broken_links(doc) == ["none.md", "#three", "no.png"]
