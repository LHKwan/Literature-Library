"""What round 16 of the test users found: a library.json that cannot be written, quitting while papers are added, a PDF
replaced by another paper, reference lists that lack papers, letters from library catalogues, wrong errata."""
import pytest

from helpers import text_pdf
from litlib import bibfile, citations, metadata
from litlib.bibtex import bibtex
from litlib.cleanup import tidy_title
from litlib.library import database, outside
from litlib.library.citing import _united
from litlib.messages import unreached
from litlib.metadata import from_crossref
from litlib.names import tidy_name
from litlib.records import new_record
from litlib.server import Jobs
from litlib.settings import NetworkError
from test_outside_rules import WORDS, asked, lib, paper, pdf, place  # noqa: F401


@pytest.fixture
def locked(monkeypatch):
    """A library.json that cannot be written while ``locked["on"]``."""
    state, write = {"on": True}, database.save_text

    def save_text(path, *args, **kwargs):
        if state["on"] and path.name == "library.json":
            raise PermissionError(13, "Permission denied", str(path))
        return write(path, *args, **kwargs)

    monkeypatch.setattr(database, "save_text", save_text)
    return state


def test_a_change_that_cannot_be_saved_is_said_and_saved_later(lib, locked):  # noqa: F811
    rid = paper(lib, "Anyons")["id"]
    with pytest.raises(PermissionError):
        lib.update(rid, {"starred": True})
    assert "library.json could not be changed" in lib.rows()["unsaved"] and "library.json" in lib.save_again()
    assert '"starred": true' not in lib.db_path.read_text(encoding="utf-8")
    locked["on"] = False
    assert lib.save_again() == "" == lib.rows()["unsaved"]
    assert '"starred": true' in lib.db_path.read_text(encoding="utf-8")


def test_without_a_backup_the_change_is_saved_all_the_same(lib, monkeypatch, capsys):  # noqa: F811
    def no(*args, **kwargs):
        raise PermissionError(13, "Permission denied", "backups")

    monkeypatch.setattr(lib, "_backup", no)
    lib.update(paper(lib, "Anyons")["id"], {"starred": True})
    assert '"starred": true' in lib.db_path.read_text(encoding="utf-8") and not lib.unsaved
    assert "No backup of the library could be made" in capsys.readouterr().out


def test_papers_being_looked_up_are_kept_when_the_app_stops(lib):  # noqa: F811
    jobs = Jobs()
    jobs.calls = {"1": (lib.add_or_wait, ("10.1103/PhysRevLett.1.1",), {"tags": ["x"], "ask": True}),
                  "2": (lib.add_or_wait, ("a title only",), {}), "3": (lib.scan, (), {})}
    lib.keep_unfinished(jobs.asked(lib.add_or_wait))
    assert [w["text"] for w in lib.waiting()] == ["10.1103/PhysRevLett.1.1"]
    assert lib.db["waiting"][0]["tags"] == ["x"] and "ask" not in lib.db["waiting"][0]


def test_the_number_on_the_page_counts_more_than_a_title_in_a_title(lib, monkeypatch):  # noqa: F811
    """A paper whose title holds the whole title of another one is not that one."""
    other = paper(lib, "Magnons")
    other["arxiv"] = "0801.0002"
    info = {"text": f"Periodic table for {other['title']}\nA. Magnonsson\n" + WORDS["Magnons"]}
    for number, right in (("0901.2686", False), ("0801.0002", True)):
        monkeypatch.setattr(outside, "find_ids", lambda name, info, n=number: {"arxiv": n, "arxiv_trusted": True, "doi": ""})
        assert lib._names(other, info) is right


def test_it_is_none_of_the_papers_here(lib, scan, fake_meta):  # noqa: F811
    path, like = place(lib, "Anyons"), paper(lib, "Magnons")
    text_pdf(path, [["Periodic Table for " + like["title"], *[WORDS["Magnons"]] * 8]])
    lib = scan()
    (q,) = lib.questions()
    assert q["like"] == like["key"]
    out = lib.answer_pdf(q["id"], q["folder"], q["name"], "new")
    assert asked(lib) == [] and paper(lib, "Anyons")["state"] == "missing"
    assert out["title"] != like["title"]


def test_a_question_stays_when_the_file_was_away(lib, scan):  # noqa: F811
    path = place(lib, "Anyons")
    pdf(path, "Magnons", title="Something Else Entirely About Magnets")
    lib = scan()
    away = lib.root.parent / "away.pdf"
    path.rename(away)
    lib = scan()
    assert asked(lib) == []
    away.rename(path)
    assert asked(scan()) == [("pdf", "other", "Anyonsson2001")]


def test_lists_of_references_are_put_together():
    best = [{"doi": "10.1/a"}, {"doi": "10.1/b"}, {"doi": "10.1/c"}, {"title": "No number"}]
    other = [{"doi": "10.1/a", "arxiv": "1"}, {"arxiv": "1503.01409"}, {"title": "Nothing to know it by"}]
    assert _united([other, best]) == best + [{"arxiv": "1503.01409", "more": True}]
    assert _united([[]]) == []


def test_an_erratum_that_names_another_paper(lib, tmp_path):  # noqa: F811
    rid, words = paper(lib, "Anyons")["id"], ["growth of thin films on glass under pressure in a chamber"] * 6
    data = text_pdf(tmp_path / "x.pdf", [["Epitaxy", *words]]).read_bytes()
    assert "look at it again" in lib.attach_pdf(rid, "correction", "x.pdf", data)["notice"]
    data = text_pdf(tmp_path / "y.pdf", [["Erratum: Anyons in Two Dimensional Quantum Matter", *words]]).read_bytes()
    assert lib.attach_pdf(rid, "correction", "y.pdf", data)["notice"] == ""


@pytest.mark.parametrize("given, family, right", [
    ("K.", "Gaw\u0229dzki", "Gaw\u0119dzki"), ("M. I.", "Kat\ufe20s\ufe21nel\u02b9son", "Katsnelson"), ("F.", "Fran\u00e7ois", "Fran\u00e7ois")])
def test_letters_from_catalogues(given, family, right):
    assert tidy_name({"given": given, "family": family}) == {"given": given, "family": right}


def test_letters_that_latex_does_not_read():
    rec = new_record(key="K", title="On \u01d2 and \u0229 and \u00e9", authors=[], state="ok")
    assert r"{\v{o}} and {\c{e}} and " + "\u00e9" in bibtex(rec)


def test_titles():
    assert tidy_title("The SIESTA method for ab initio order- N materials") == "The SIESTA method for ab initio order-N materials"
    assert tidy_title("One- and two-body terms") == "One- and two-body terms"
    old = {"title": ["XXIX. An experimental investigation"], "type": "journal-article", "issued": {"date-parts": [[1883]]}, "DOI": "10.1/x"}
    assert from_crossref(old)["title"] == "An experimental investigation"
    assert from_crossref({**old, "issued": {"date-parts": [[1983]]}})["title"] == "XXIX. An experimental investigation"


def test_commands_for_journals():
    found, _ = bibfile.read_bib("@article{x, title={T}, author={A, B}, journal={\\jfm}, volume={1}, pages={2}, year={2001}}")
    assert bibfile.describe(found[0])["meta"]["journal"] == "Journal of Fluid Mechanics"


def test_a_service_is_named_once():
    assert unreached("INSPIRE", NetworkError("INSPIRE could not be reached just now")) == "INSPIRE could not be reached just now"
    assert unreached("INSPIRE", NetworkError("timed out")) == "INSPIRE could not be reached (timed out)"


def test_the_arxiv_number_that_inspire_knows(monkeypatch):
    title, someone = "Good quantum error-correcting codes exist", {"given": "A. R.", "family": "Calderbank"}
    entry = {"title": title, "authors": [someone], "year": 1995, "doi": "", "arxiv": "quant-ph/9512032", "journal_ref": ""}
    monkeypatch.setattr(citations, "inspire_records", lambda papers, patient=True: [{"arxiv": "quant-ph/9512032"}])
    monkeypatch.setattr(metadata, "arxiv_lookup", lambda number: entry)
    monkeypatch.setattr(metadata, "arxiv_entries", lambda params, **how: [])   # the search finds nothing
    target = {"title": title, "authors": [someone], "year": 1996, "doi": "10.1103/PhysRevA.54.1098"}
    assert metadata.arxiv_search(target) is entry
    entry.update(title="Something else", authors=[{"given": "X.", "family": "Other"}])
    assert metadata.arxiv_search(target) is None
