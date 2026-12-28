"""What round 12 found: a correction by hand that a look-up undid, groups that were read as persons, articles without
a volume, books by ISBN, PDFs with a drawing made of signs, and smaller ones."""
import json

import pytest

from helpers import blank_pdf
from litlib import finding, metadata
from litlib.bibtex import bibtex
from litlib.crosscheck import disagreements
from litlib.library import adding, checking
from litlib.names import tidy_name
from litlib.reading_lists import parse_reading_list
from litlib.records import new_record, volume_pending
from litlib.suspicions import text_trouble
from test_finding import web  # noqa: F401 (a fixture)

ADA = {"given": "Ada", "family": "Byron"}
MINE = {"title": "Heat flow in solids, corrected", "authors": "{Heat Study Circle}", "journal": "Physical Review B", "volume": "7", "pages": "77"}


# --- corrections by hand ------------------------------------------------------------------------------------
@pytest.fixture
def corrected(library, scan, fake_meta):
    """A paper with a DOI whose details were corrected by hand, and what they are."""
    fake_meta.papers["10.1000/one"] = ("Byron", 2020, "Heat flow in solids")
    blank_pdf(library / "papers" / "one.pdf", doi="10.1000/one")
    lib = scan()
    lib.edit_meta(lib.records[0]["id"], MINE)
    return lib


def details(lib):
    return {k: lib.records[0].get(k) for k in ("title", "authors", "journal", "volume", "pages", "year", "key")}


def test_nothing_undoes_a_correction_without_asking(corrected, monkeypatch):
    lib, rid = corrected, corrected.records[0]["id"]
    mine = details(lib)
    monkeypatch.setattr(checking, "inspire_records", lambda papers, **kw: [{} for _ in papers])
    ways = {"rescan": lib.scan, "full rescan": lambda: lib.scan(refresh=True), "catching up": lib.catch_up,
            "added again": lambda: lib.add("10.1000/one", pdf=False), "import": lambda: lib.import_commit([
                {"include": True, "url": "https://doi.org/10.1000/one", "text": "x", "tags": [], "projects": [], "status": "",
                 "meta": metadata_of(lib, "10.1000/one")}]),
            "its own number": lambda: lib.reidentify(rid, "10.1000/one", "")}
    for way, do in ways.items():
        do()
        assert details(lib) == mine and lib.records[0]["locked"], way


def metadata_of(lib, doi):
    return adding.fetch_metadata({"doi": doi, "arxiv": ""}, {})


def test_a_look_up_asks_before_it_replaces_a_correction(corrected):
    lib, rid = corrected, corrected.records[0]["id"]
    mine = details(lib)
    asked = {c["field"]: (c["mine"], c["found"]) for c in lib.reidentify(rid, "10.1000/one", "")["corrected"]}
    assert asked["Title"] == ("Heat flow in solids, corrected", "Heat flow in solids") and asked["Authors"][0] == "Heat Study Circle" and "Year" not in asked
    assert "key" in lib.reidentify(rid, "10.1000/one", "", corrected="keep") and details(lib) == mine
    lib.reidentify(rid, "10.1000/one", "", corrected="replace")
    assert lib.records[0]["title"] == "Heat flow in solids" and not lib.records[0]["locked"], "no longer said to be yours"


# --- groups -------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("given, family", [("The Supernova Cosmology", "Project"), ("Sloan Digital Sky", "Survey"), ("Event Horizon Telescope", "Collaboration")])
def test_a_group_is_no_person(given, family):
    assert tidy_name({"given": given, "family": family}) == {"given": "", "family": f"{given} {family}"}


def test_the_first_of_very_many_authors_stays_first():
    group, many = {"given": "", "family": "Wave Collaboration"}, [{"given": f"A{n}.", "family": "Name"} for n in range(60)]
    entry = lambda people: bibtex({**new_record(), "key": "k", "state": "ok", "title": "T", "authors": people, "year": 2016, "type": "journal-article"})  # noqa: E731
    assert "{Name, A0. and {Wave Collaboration} and others}" in entry([*many, group])
    assert "{{Wave Collaboration} and Name, A0. and others}" in entry([group, *many])


# --- a volume that is missing -------------------------------------------------------------------------------
def test_an_article_without_its_volume():
    rec = {**new_record(), "state": "ok", "published": True, "type": "journal-article", "doi": "10.1093/mnras/stz1960", "year": 2019, "title": "Fast cosmology",
           "authors": [ADA], "pages": "stz1960", "volume": ""}
    prints = {"prints": [{"journal": "Mon.Not.Roy.Astron.Soc.", "volume": "488", "page": "4440", "number": "", "year": 2019}]}
    assert volume_pending(rec), "the number under which it went online is no page"
    assert any(d.startswith("no volume (INSPIRE:") and "488" in d for d in disagreements(rec, prints))
    assert not volume_pending({**rec, "pages": "12", "doi": "10.1/12"}), "a series without volumes"
    assert not any("no volume" in d for d in disagreements({**rec, "volume": "488", "pages": "4440"}, prints))


def test_british_and_american_words_do_not_differ():
    from litlib.text import one_english
    assert one_english("behaviour") == one_english("behavior") and one_english("ionisation") == one_english("ionization")


# --- books by ISBN ------------------------------------------------------------------------------------------
@pytest.mark.parametrize("edition, authors, told", [
    (["M. Doi", "M. Doi"], ["Doi", "Edwards"], False),                  # one person twice: the list is broken
    (["M. Doi", "S. F. Edwards"], ["Doi", "Edwards"], False),
    (["M. Doi"], ["Doi"], True),                                        # a co-author, or the editor of a series: said
])
def test_the_authors_of_a_book_by_isbn(monkeypatch, edition, authors, told):
    code = "9780198520337"

    def answer(url, params, patient=False):
        if "search" in url:
            return {"docs": [{"first_publish_year": 1986, "author_name": ["M. Doi", "S. F. Edwards"]}]}
        if params.get("jscmd") == "details":
            return {f"ISBN:{code}": {"details": {"authors": [{"name": n} for n in edition]}}}
        return {f"ISBN:{code}": {"title": "The theory of polymer dynamics", "publish_date": "1986", "authors": [{"name": "M. Doi"}]}}
    monkeypatch.setattr(finding, "_json", answer)
    monkeypatch.setattr(finding, "_crossref", lambda params: [])
    book = finding.book_by_isbn(code)[0]
    assert [a["family"] for a in book["authors"]] == authors and ("Edwards" in book["altered"][0]) is told


# --- PDFs ---------------------------------------------------------------------------------------------------
def test_a_drawing_made_of_signs_does_not_make_a_pdf_unreadable():
    page, signs = "The quick brown fox jumps over the lazy dog near the heated chain. " * 60, "\x01\x02\x03\x04" * 400
    assert text_trouble([page] * 7 + [page + signs]) == ""
    assert text_trouble([page + signs] * 4 + [page] * 4) == "signs"


def test_a_separated_pdf_gets_its_name_back(library, scan, fake_meta):
    fake_meta.papers["10.1000/one"] = ("Byron", 2020, "Heat flow in solids")
    blank_pdf(library / "papers" / "one.pdf", doi="10.1000/one")
    blank_pdf(library / "papers" / "calc.pdf", keywords="2")
    lib = scan()
    paper = next(r for r in lib.records if r["state"] == "ok")
    lone = next(r for r in lib.records if r is not paper)
    lone["files"][0].update(role="other", app_name=True, name="Byron2020_Attachment.pdf")
    (library / "papers" / "calc.pdf").rename(library / "papers" / "Byron2020_Attachment.pdf")
    paper["files"] += lone["files"]
    lib.records.remove(lone)
    new = lib.find(lib.separate_file(paper["id"], paper["files"][1]["sha1"], "")["id"])
    assert new["files"][0]["name"] == "calc.pdf" and (library / "papers" / "calc.pdf").exists()


# --- smaller ones -------------------------------------------------------------------------------------------
def test_points_beside_each_other_are_no_headings():
    items, unused = parse_reading_list("Read\n- Swarming and swimming in dense suspensions\n- Wensink et al, meso-scale turbulence, PNAS 2012\n")
    assert not items and [u["headings"] for u in unused if "Wensink" in u["text"]] == [[]]


def test_an_arxiv_number_of_no_month_is_not_asked_for(monkeypatch):
    monkeypatch.setattr(metadata, "arxiv_entries", lambda *a, **k: pytest.fail("asked"))
    assert metadata.arxiv_lookup("astro-ph/9899999") is None and metadata.arxiv_lookup("2413.00001") is None


def test_a_preprint_by_hand_has_its_number(library, scan):
    lib = scan()
    out = lib.new_entry({"kind": "preprint", "title": "A method", "authors": "Ada Byron", "year": "2015", "arxiv": "arXiv:1511.01451v2"})
    assert lib.find(out["id"])["arxiv"] == "1511.01451" and "1511.01451" in lib.bibtex(lib.find(out["id"]))
    with pytest.raises(ValueError, match="not an arXiv number"):
        lib.edit_meta(out["id"], {"arxiv": "hello"})
    with pytest.raises(ValueError, match="already has"):
        lib.new_entry({"kind": "preprint", "title": "Another", "arxiv": "1511.01451"})


def test_backups_and_a_second_database_say_which_papers_differ(corrected):
    lib = corrected
    lib._backup(lib.db_path.read_text(encoding="utf-8"), force=True)
    lib.update(lib.records[0]["id"], {"starred": True})
    key = lib.records[0]["key"]
    assert next(b for b in lib.backups() if not b["same"])["names"]["changed"] == [key]
    other = json.loads(lib.db_path.read_text(encoding="utf-8"))
    other["papers"][0]["tags"] = ["elsewhere"]
    (lib.tools / "library-LAPTOP.json").write_text(json.dumps(other), encoding="utf-8")
    asked = next(q for q in lib.questions() if q["kind"] == "database")
    assert f"status there: {key}" in asked["other"]
