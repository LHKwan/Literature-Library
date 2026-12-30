"""What the first small round of test users found beside the jumps between quotes and highlights."""
import pytest

from litlib import metadata
from litlib.bibtex import to_latex
from litlib.cleanup import tidy_title
from litlib.names import tidy_name
from litlib.records import same_paper


@pytest.fixture
def lib(library, fake_meta, scan):
    return scan()


@pytest.mark.parametrize("given, family, right", [("R. J.", "Weymann\u2021", "Weymann"), ("D.", "Walsh\u2217, \u2020", "Walsh"), ("G.", "'t Hooft", "'t Hooft")])
def test_marks_of_footnotes_are_no_part_of_a_name(given, family, right):
    assert tidy_name({"given": given, "family": family}) == {"given": given, "family": right}


def test_small_repairs_of_titles():
    assert tidy_title("Galactic Dynamics:") == "Galactic Dynamics" and tidy_title("Dynamics: a review") == "Dynamics: a review"
    assert to_latex("\u0394\u03c7\u00b2") == "$\\Delta$$\\chi$$^{2}$"


def test_a_chapter_typed_without_its_pages_or_registered_without_its_year():
    person = [{"given": "J.", "family": "Doe"}]
    typed = {"title": "Lenses", "year": 2006, "pages": "", "journal": "Lensing: strong and weak", "authors": person}
    found = {"title": "Lenses", "year": 2006, "pages": "1-55", "journal": "Lensing: Strong and Weak", "doi": "10.1/x", "authors": person}
    assert same_paper(typed, found) and same_paper({**typed, "pages": "1-55"}, {**found, "year": 0})
    assert not same_paper(typed, {**found, "year": 2007}) and not same_paper(typed, {**found, "title": "Lenses II"})
    assert not same_paper(typed, {**found, "authors": [{"given": "J.", "family": "Roe"}]})
    assert not same_paper(typed, {**found, "year": 0}), "nothing in common but the title and the book"
    assert not same_paper({**typed, "volume": "3"}, {**found, "volume": "3"}), "an article needs its page"


def test_a_talk_with_the_title_of_the_paper(monkeypatch):
    """A PDF without a number is found by its title; arXiv then says which of two printings is the paper."""
    base = {"title": "The structure of halos", "authors": [{"given": "J.", "family": "Doe"}], "type": "journal-article", "pages": "1", "year": 1996,
            "journal_abbr": "", "issue": "", "abstract": "", "arxiv": "", "publisher": "", "title_has_math": False}
    talk, paper = ({**base, "doi": d, "journal": j, "volume": v} for d, j, v in (("10.1111/talk", "Symp.", "171"), ("10.1111/paper", "ApJ", "462")))
    arxiv = {"title": base["title"], "authors": base["authors"], "year": 1995, "arxiv": "astro-ph/9500001", "arxiv_category": "", "journal_ref": "ApJ 462:1,1996",
             "abstract": "", "doi": "10.1111/paper"}
    monkeypatch.setattr(metadata, "crossref_search", lambda *a, **k: talk)
    monkeypatch.setattr(metadata, "arxiv_search", lambda target: arxiv)
    monkeypatch.setattr(metadata, "crossref_work", lambda doi: {"10.1111/talk": talk, "10.1111/paper": paper}[doi])
    monkeypatch.setattr(metadata, "_with_whole_names", lambda meta, ax: meta)
    assert metadata.fetch_metadata({"titles": [base["title"]]}, {})["doi"] == "10.1111/paper"
    assert metadata.fetch_metadata({"doi": "10.1111/talk"}, {})["doi"] == "10.1111/talk", "asked for by its number"


def test_a_paper_that_is_here_by_another_doi(lib, monkeypatch):
    told = []
    meta = {"title": "Halos", "authors": [{"given": "J.", "family": "Doe"}], "year": 1996, "journal": "Symp.", "volume": "171", "pages": "2",
            "doi": "10.1111/talk", "arxiv": "astro-ph/9500001", "type": "journal-article", "published": True}
    from litlib.library import adding
    monkeypatch.setattr(adding, "notice", told.append)
    monkeypatch.setattr(adding, "fetch_metadata", lambda ids, info: dict(meta))
    key = lib.add("10.1111/talk", pdf=False)
    monkeypatch.setattr(adding, "fetch_metadata", lambda ids, info: {**meta, "doi": "10.1111/paper"})
    assert lib.add("10.1111/paper", pdf=False) == key and any("10.1111/talk" in t and "10.1111/paper" in t for t in told)
