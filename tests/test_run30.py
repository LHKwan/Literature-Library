"""What the first full round after the jumps between quotes and highlights found, in the program."""
import pytest

from litlib import metadata
from litlib.bibfile import _attached
from litlib.crosscheck import disagreements
from litlib.library import adding
from litlib.library.backups import compared
from litlib.names import better_spelled, tidy_name
from litlib.records import authors_text, other_printing
from litlib.tex import PAGE_LINK
from litlib.text import is_group


@pytest.fixture
def lib(library, fake_meta, scan):
    return scan()


def person(family, given="J."):
    return {"given": given, "family": family}


def test_a_particle_glued_to_an_initial():
    assert tidy_name(person("Hooft", "G.'t")) == person("'t Hooft", "G.") == tidy_name(person("Hooft", "G. 't"))
    assert tidy_name(person("Smith", "J.T.")) == person("Smith", "J. T.")


@pytest.mark.parametrize("mine, other, right", [("Luescher", "L\u00fcscher", "L\u00fcscher"), ("Moeller", "M\u00f8ller", "M\u00f8ller"), ("Luscher", "L\u00fcscher", "L\u00fcscher"),
                                               ("Luescher", "Luscher", "Luescher"), ("Bauer", "Baur", "Bauer")])
def test_umlauts_written_with_an_e(mine, other, right):
    assert better_spelled([person(mine)], [person(other)]) == [person(right)]


def test_groups_with_a_short_name_or_several():
    assert is_group("Flavour Lattice Averaging Group (FLAG)") and is_group("Fermilab Lattice, HPQCD, and MILC Collaborations")
    assert not is_group("Smith, J. (Jr)") and not is_group("Group, A.")
    people = [person(f"Name{i}") for i in range(20)]
    rec = {"title": "A review", "authors": [*people, person("Flavour Lattice Averaging Group (FLAG)", "")], "published": True, "type": "journal-article", "year": 2022}
    assert disagreements(rec, {"authors": people}) == []


def test_a_collaboration_in_the_list():
    people = [person("Abbott"), person("Abbott", "R."), person("Abbott", "T. D."), person("Abernathy")]
    groups = [person("LIGO Scientific Collaboration", ""), person("Virgo Collaboration", "")]
    assert authors_text({"authors": people + groups})[0] == "Abbott et al. (LIGO Scientific, Virgo)"
    assert authors_text({"authors": people})[0] == "Abbott, Abbott, Abbott et al."
    assert authors_text({"authors": people[:2] + groups[:1]})[0] == "Abbott, Abbott, LIGO Scientific Collaboration"


def test_another_edition_of_a_review(monkeypatch):
    """By its title only, the arXiv text of the edition of 2002 is not taken for that of 2014."""
    old = {"title": "Radiation from Sources", "authors": [person("Doe")], "year": 2002, "doi": "", "arxiv": "gr-qc/0202016", "journal_ref": "Living Rev.Rel.5:3,2002"}
    new = {**old, "title": "Theory for Waves", "year": 2013, "arxiv": "1310.1528", "journal_ref": ""}
    target = {"title": old["title"], "authors": old["authors"], "year": 2014, "volume": "17", "pages": "2", "doi": "10.1294/lrr-2014-2"}
    monkeypatch.setattr(metadata, "arxiv_entries", lambda *a, **k: [old])
    monkeypatch.setattr(metadata, "_numbered_by_inspire", lambda target: None)
    assert metadata.arxiv_search(target) is None
    assert metadata.arxiv_search({**target, "year": 2002, "volume": "5", "pages": "3"}) == old
    monkeypatch.undo()
    from litlib import citations
    monkeypatch.setattr(metadata.State, "offline", False)
    monkeypatch.setattr(citations, "inspire_records", lambda *a, **k: [{"arxiv": "1310.1528"}])
    monkeypatch.setattr(metadata, "arxiv_lookup", lambda number: new)
    assert metadata.arxiv_search(target) == new, "INSPIRE has it by its number, though its title is another one now"
    monkeypatch.setattr(metadata, "arxiv_lookup", lambda number: {**new, "authors": [person("Roe")]})
    assert metadata._numbered_by_inspire(target) is None


def test_the_reference_means_another_edition(lib, monkeypatch):
    rec = {"volume": "23", "year": 2020, "pages": "3"}
    assert other_printing(rec, "[78] B. P. Abbott et al., Living Rev. Relativity 19, 1 (2016).")
    assert not other_printing(rec, "Living Rev. Relativity 23, 3 (2020)") and not other_printing(rec, "arXiv:1304.0670 (2019)")
    assert not other_printing(rec, "Abbott et al., Prospects") and not other_printing({"volume": "", "year": 2020}, "PRL 19, 1 (2016)")
    told = []
    meta = {"title": "Prospects", "authors": [person("Doe")], "year": 2020, "journal": "Living Rev.", "volume": "23", "pages": "3", "doi": "10.1007/x", "arxiv": "1304.0670",
            "type": "journal-article", "published": True}
    monkeypatch.setattr(adding, "notice", told.append)
    monkeypatch.setattr(adding, "fetch_metadata", lambda ids, info: dict(meta))
    lib.add("1304.0670", reference="Living Rev. 19, 1 (2016)")
    assert any("another edition" in t for t in told)


def test_a_paper_typed_by_hand_is_added_by_its_number(lib, monkeypatch):
    told = []
    monkeypatch.setattr(adding, "notice", told.append)
    lib.records.append(dict(lib._new_entry({"title": "Gravitational waves", "authors": [person("Roe")], "year": 2007, "doi": "", "arxiv": "", "type": "misc"}), state="ok"))
    lib._finalise()
    meta = {"title": "Gravitational waves", "authors": [person("Roe")], "year": 2007, "journal": "Les Houches", "volume": "", "pages": "3-52", "doi": "10.1016/x", "arxiv": "0709.4682",
            "type": "book-chapter", "published": True}
    monkeypatch.setattr(adding, "fetch_metadata", lambda ids, info: dict(meta))
    lib.add("0709.4682")
    assert any("may be the same paper" in t for t in told)


@pytest.mark.parametrize("typed", ["astro-ph/9301", "2004.098", "arXiv: hep-th/971120"])
def test_a_number_that_is_cut_off(lib, typed):
    with pytest.raises(ValueError, match="cut off"):
        lib.add(typed, ask=True)


def test_small_points():
    assert _attached(r":papers/Husa et al\_2016.pdf:pdf")[0]["paths"][0] == "papers/Husa et al_2016.pdf"
    assert _attached(r"a:C\:\\Users\\me\\x_1.pdf:application/pdf")[0]["paths"][0] == r"C:\Users\me\x_1.pdf"
    a = {"key": "A", "tags": ["x"], "starred": False}
    assert compared({1: a}, {1: {**a, "tags": ["y"], "starred": True}})["fields"] == ["star", "topics"]
    link = "[1] \u201crates [8\u2013\u201d ([p. 1](#page=1&at=1,2,3,4)) and [see [2]](#page=3)"
    assert [m[1] for m in PAGE_LINK.finditer(link)] == ["p. 1", "see [2]"]


def test_the_notes_of_a_collaboration_have_a_short_header(lib):
    rec = {"id": "r1", "key": "Abbott2016", "title": "T", "year": 2016, "authors": [person(f"Name{i}") for i in range(900)]}
    assert "Name19 et al." in lib._front_matter(rec) and "Name20" not in lib._front_matter(rec)


def test_a_name_without_its_umlaut_takes_that_of_arxiv():
    from litlib.cleanup import merge_authors
    assert merge_authors([person("Luescher", "Martin")], [person("L\u00fcscher", "Martin")]) == [person("L\u00fcscher", "Martin")]
