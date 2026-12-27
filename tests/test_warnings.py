"""Nothing in silence: what the app cannot put right is named, and what it does by itself is kept in the messages."""
import json

import pytest

from helpers import text_pdf
from litlib import metadata, settings
from litlib.bibtex import bibtex
from litlib.crosscheck import disagreements
from litlib.records import new_record
from litlib.selfcheck import altered, misprinted, raw_crossref
from litlib.settings import NetworkError, say
from litlib.suspicions import suspicions, text_trouble
from test_messages import PAPER

ADA, KIM = {"given": "Ada", "family": "Byron"}, {"given": "Min-Jae", "family": "Kim"}


def paper(**fields):
    return new_record(**{"state": "ok", "key": "Byron2002", "title": "Spin chains with long tails", "authors": [ADA, KIM], "year": 2002, "journal": "Physical Review B",
                         "journal_abbr": "Phys. Rev. B", "volume": "65", "pages": "165113", "doi": "10.1000/spin", "type": "journal-article", "published": True, **fields})


# --- an entry by itself -----------------------------------------------------------------------------
@pytest.mark.parametrize("fields, said", [
    ({}, ""), ({"title": "Is the vacuum stable? A review"}, ""), ({"title": "The overlap <x|y> in BCS theory"}, ""), ({"title": "BCS and BEC"}, ""),
    ({"title": "Schr?dinger operators"}, "lost in the title"), ({"title": "Spin <sub>2</sub> chains"}, "web page"), ({"title": "Chains &amp; rings"}, "web page"),
    ({"title": "Decay of $B \\to K"}, "does not end"), ({"title": "SPIN CHAINS WITH LONG TAILS"}, "capitals"), ({"title": "Спиновые цепочки"}, "Latin"),
    ({"authors": [ADA, KIM, ADA]}, "listed twice"), ({"authors": [ADA, {"given": "", "family": "Kim"}]}, "no first name for Kim"),
    ({"authors": [ADA, {"given": "", "family": "ATLAS Collaboration"}]}, ""), ({"authors": [{"given": "", "family": "Anonymous"}]}, ""),
    ({"authors": [ADA, {"given": "J.", "family": "Mu?oz"}]}, "lost in the name"), ({"year": 1066}, "year 1066")])
def test_what_looks_wrong_by_itself(fields, said):
    found = suspicions(paper(**fields))
    assert (said in found[0] and len(found) == 1) if said else found == [], found


def test_text_that_cannot_be_relied_on():
    page = "The quick theorem on classical unitary modules and their hidden structure in local field theory follows. " * 40
    assert text_trouble([page]) == "" and text_trouble(["", " "]) == "none" and text_trouble(["\x01\x02\ue000abc" * 50]) == "signs"
    assert text_trouble([page.replace("c", "")]) == "letters"


# --- what the app itself made of the details -----------------------------------------------------------
def test_saved_otherwise_than_registered():
    sent = raw_crossref({"title": ["Spin chains with <i>long</i> tails"], "author": [ADA, KIM]})
    assert altered(paper(), [sent]) == []
    assert altered(paper(title="Spin chains with tails"), [sent])
    assert altered(paper(authors=[ADA, {"given": "Min-Jae", "family": "Kin"}]), [sent])


def test_an_entry_that_bibtex_prints_otherwise():
    rec = paper(authors=[{"given": "Omar", "family": "al-Rashid"}, {"given": "Jürgen", "family": "Müller"}], title="Decay of $K^0$ in Schrödinger models")
    entry = bibtex(rec)
    assert misprinted(entry, rec) == []
    assert misprinted(entry.replace("{al-Rashid}", "al-Rashid").replace("Decay", "Decays"), rec)


def test_the_check_runs_when_a_paper_is_looked_up(monkeypatch):
    sent = {"title": ["Cold lattices"], "author": [ADA], "DOI": "10.1000/cold", "type": "journal-article", "container-title": ["Nature"],
            "issued": {"date-parts": [[2019]]}, "volume": "5", "page": "1"}
    monkeypatch.setattr(metadata, "crossref_work", lambda doi: metadata.from_crossref(sent))
    monkeypatch.setattr(metadata, "arxiv_entries", lambda params: [])
    real = metadata._merged
    assert metadata.fetch_metadata({"doi": "10.1000/cold", "arxiv": ""}, {})["altered"] == []
    monkeypatch.setattr(metadata, "_merged", lambda *a: {**real(*a), "title": "Cold lattice"})
    assert "title" in metadata.fetch_metadata({"doi": "10.1000/cold", "arxiv": ""}, {})["altered"][0]


PEOPLE = [{"given": "A.", "family": f} for f in ("Byron", "Kim", "Olsen")]


@pytest.mark.parametrize("title, authors, said", [
    ("Hydrodynamics and fluctuations of cold granular matter", PEOPLE, True), ("Hydrodynamics and fluctuations of cold granular matter", PEOPLE[:2], False), ("Hydrodynamics of warm liquids", PEOPLE, False)])
def test_printed_under_another_title(monkeypatch, title, authors, said):
    """Not taken by itself, since the same people may have written two papers; but not passed over either."""
    item = {"title": [title], "author": authors, "DOI": "10.1000/hydro", "type": "journal-article", "container-title": ["Reviews of Modern Physics"],
            "issued": {"date-parts": [[2013]]}, "volume": "85", "page": "1143"}
    arxiv = {"arxiv": "1207.00001", "arxiv_category": "cond-mat", "arxiv_latest": 1, "title": "Cold Granular Matter", "authors": PEOPLE, "year": 2012,
             "abstract": "", "doi": "", "journal_ref": "", "revised": 2012, "submitted": "2012-07-01"}
    monkeypatch.setattr(metadata, "http_get", lambda *a, **k: json.dumps({"message": {"items": [item]}}).encode())
    monkeypatch.setattr(metadata, "arxiv_lookup", lambda number: dict(arxiv))
    monkeypatch.setattr(metadata, "_by_inspire", lambda *a, **k: None)
    meta = metadata.fetch_metadata({"arxiv": "1207.00001", "doi": ""}, {})
    assert meta["title"] == "Cold Granular Matter" and not meta["published"]
    assert ("10.1000/hydro" in "".join(meta["altered"])) is said


@pytest.mark.parametrize("reference, said", [("Science, Sciencexpress 20 September 2002", False), ("Published online May 3, 2002", False),
                                             ("Phys. Rev. B 66, 052104 (2002)", True)])
def test_a_date_is_not_a_volume(reference, said):
    assert bool(disagreements(paper(arxiv="0201.00001", journal_ref=reference), {})) is said


# --- the first page of the PDF ------------------------------------------------------------------------
PAGE = "Spin chains with long tails\nAda Haverkamp and Min-Jae Kim\nWe study chains whose couplings fall off slowly. " + "Words of the text follow here. " * 30


def test_another_spelling_on_the_first_page():
    people = [{"given": "Ada", "family": "Haverkamp"}, KIM]
    assert disagreements(paper(authors=people), {}, PAGE) == []
    assert disagreements(paper(authors=[{"given": "Ada", "family": "Haverkanp"}, KIM]), {}, PAGE) == ["author Haverkanp (the PDF: haverkamp)"]
    assert "chanins" in disagreements(paper(authors=people, title="Spin chanins with long tails and slowly falling words"), {}, PAGE)[0]


def test_the_supplement_in_place_of_the_paper():
    text = "Supplemental Material for: Spin chains with long tails\nAda Byron and Min-Jae Kim\n" + "Words of the text follow here. " * 30
    assert "supplement" in disagreements(paper(), {}, text)[0]
    assert disagreements(paper(), {}, text, readable=False) == []


# --- the messages ---------------------------------------------------------------------------------------
@pytest.fixture
def heard(library, fake_meta, scan, monkeypatch):
    fake_meta.papers.update(PAPER)
    lib = scan()
    monkeypatch.setattr(settings, "listeners", [lib.heard])
    monkeypatch.setitem(say.__globals__, "listeners", [lib.heard])
    return lib


def test_messages_are_kept_and_seen_once(heard, library):
    say("  ! library.bib could not be written")
    say("  Note: no arXiv PDF exists")
    say("  ~ a.pdf was renamed to b.pdf")
    say("  comparing the sources of 3 papers ...")
    say("  ! library.bib could not be written")
    found = heard.messages()
    assert [m["text"] for m in found["messages"]] == ["a.pdf was renamed to b.pdf", "no arXiv PDF exists", "library.bib could not be written"]
    assert found["unseen"] == 2 and heard.messages(seen=True)["unseen"] == 2 and heard.messages()["unseen"] == 0
    assert json.loads((library / "library_tools" / "messages.json").read_text(encoding="utf-8"))["seen"] == 3


@pytest.mark.parametrize("damage", ["", "{", "[]", '{"seen": 1, "last": 2, "messages": [{}]}'])
def test_a_damaged_list_of_messages(library, scan, damage):
    (library / "library_tools" / "messages.json").write_text(damage, encoding="utf-8")
    assert scan().messages() == {"messages": [], "unseen": 0}


def test_many_file_names_do_not_push_out_a_warning(heard):
    say("  ! a warning")
    for n in range(400):
        say(f"  ~ {n}.pdf was renamed")
    found = heard.messages()["messages"]
    assert len(found) == 301 and found[-1]["text"] == "a warning"


# --- in the library --------------------------------------------------------------------------------------
def test_a_scan_without_text_is_named(library, fake_meta, scan, capsys):
    text_pdf(library / "papers" / "scan0001.pdf", [[]])
    lib = scan()
    assert lib.records[0]["files"][0]["text_trouble"] == "none" and "it has no text (a scan?)" in capsys.readouterr().out
    scan()
    assert "it has no text" not in capsys.readouterr().out, "said once"


def test_library_bib_changed_by_another_program(library, fake_meta, scan, capsys):
    fake_meta.papers.update(PAPER)
    lib = scan()
    lib.add("10.1234/abc", pdf=False)
    bib = library / "library.bib"
    mine = bib.read_text(encoding="utf-8")
    bib.write_bytes(mine.replace("\n", "\r\n").encode("utf-8"))   # git on Windows does this: not a change
    lib.update(lib.records[0]["id"], {"starred": True})
    lib.save()
    assert not list(library.glob("library-changed-*"))
    bib.write_text(mine + "\n@book{Mine2020, title = {My own}}\n", encoding="utf-8")
    lib.save()
    kept = list(library.glob("library-changed-*.bib"))
    assert len(kept) == 1 and "Mine2020" in kept[0].read_text(encoding="utf-8") and "Mine2020" not in bib.read_text(encoding="utf-8")
    assert "was changed outside the app" in capsys.readouterr().out
    lib.save()
    assert len(list(library.glob("library-changed-*.bib"))) == 1


def test_an_entry_taken_as_right(library, fake_meta, scan):
    fake_meta.papers.update(PAPER)
    lib = scan()
    lib.add("10.1234/abc", pdf=False)
    rec = lib.records[0]
    rec["title"] = "Schr?dinger operators"
    assert lib.doubts(rec) == ["a letter was lost in the title"]
    lib.accept_details(rec["id"])
    assert lib.doubts(rec) == []


@pytest.mark.parametrize("ask", [lambda: metadata.crossref_work("10.1000/x"), lambda: metadata.crossref_search(paper()), lambda: metadata.arxiv_entries({"id_list": "1"})])
def test_an_answer_that_cannot_be_read_is_not_a_no(monkeypatch, ask):
    monkeypatch.setattr(metadata, "http_get", lambda *a, **k: b"<html>Sign in to the guest network")
    with pytest.raises(NetworkError, match="could not be read"):
        ask()
