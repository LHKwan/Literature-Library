"""Search in the PDFs' text and comments: phrases, apostrophes, accents."""
import pytest

import build_library as b
from helpers import add_comments, text_pdf
from litlib.library.search import search_terms
from litlib.pdfs import pdf_comments
from litlib.text import fast_fold, join_accents


@pytest.fixture
def lib(library, fake_meta):
    text_pdf(library / "papers" / "skin.pdf", [["The non-Hermitian skin effect of Feigel'man."], ["Page two."]])
    text_pdf(library / "papers" / "other.pdf", [["The effect of a skin on a drop."]])
    add_comments(library / "papers" / "other.pdf", {1: "Check the normalisation"})
    out = b.Library(library, library / "library_tools")
    out.scan()
    return out


def found(lib, query):
    names = {r["id"]: r["files"][0]["name"] for r in lib.records}
    return sorted(names[rid] for rid in lib.search_fulltext(query))


def test_terms():
    assert search_terms('Diósi “skin  Effect” "open') == ["diosi", "skin effect", "open"]
    assert search_terms("Feigel’man") == search_terms("Feigel'man") == ["feigel'man"]
    assert search_terms('""') == []


def test_phrase_and_words(lib):
    assert found(lib, "skin effect") == ["other.pdf", "skin.pdf"]
    assert found(lib, '"skin effect"') == ["skin.pdf"]
    assert found(lib, '"skin effect" drop') == []


def test_apostrophes_alike(lib):
    assert found(lib, "Feigel’man") == found(lib, "Feigel'man") == ["skin.pdf"]


def test_comments_are_searched(lib):
    assert found(lib, "normalisation") == ["other.pdf"]
    hit = next(iter(lib.search_fulltext("normalisation").values()))
    assert "Comment on page 1: Check the normalisation" in hit
    row = next(r for r in lib.rows()["papers"] if r["files"][0]["name"] == "other.pdf")
    assert row["comments"] == "Comment on page 1: Check the normalisation"


def test_comments_of_an_older_library_are_read_once(lib, monkeypatch):
    calls = []
    for path in lib.comment_dir.iterdir():
        path.unlink()
    again = b.Library(lib.root, lib.tools)
    monkeypatch.setattr("litlib.library.comments.pdf_comments",
                        lambda path: calls.append(path.name) or pdf_comments(path))
    again.scan()
    again.scan()
    assert sorted(calls) == ["other.pdf", "skin.pdf"]
    assert found(again, "normalisation") == ["other.pdf"]


@pytest.mark.parametrize("raw, tidy", [
    ("L. Di\u00b4osi", "L. Diósi"), ("Schr \u0308odinger", "Schrödinger"),
    ("Mart\u00b4\u0131n", "Martín"), ("Jak\u02c7si\u00b4c", "Jakšić"), ("Gar\u00b8c\u02dcoes", "Garções"),
    ("the \u00a8Osterreich", "the Österreich"), ("Universit`a", "Università"),
    ("e\u0301tale", "e\u0301tale"), ("``quoted''", "``quoted''"),
    ("operators \u02c6a and H\u02c6l", "operators \u02c6a and H\u02c6l"), ("f\u00b4 = 1", "f\u00b4 = 1"),
])
def test_accents_beside_their_letters(raw, tidy):
    assert join_accents(raw) == tidy


def test_snippet_is_around_the_match(lib):
    # characters that vanish or grow when folded must not move the snippet
    raw = "e\u0301" * 400 + "\u00df" * 50 + " here is the needle in the text " + "x" * 400
    out = lib._snippet(raw, fast_fold(raw).find("needle"), 6)
    assert "the needle in" in out and len(out) < 250
