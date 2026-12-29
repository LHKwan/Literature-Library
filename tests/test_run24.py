"""What was found before and in round 15 of the test users."""
import threading
import time

import pytest

from litlib import bibfile
from litlib.bibtex import bibtex
from litlib.cleanup import abbreviate, recased, tex_to_text, tidy_title
from litlib.crosscheck import disagreements
from litlib.finding import _without_edition
from litlib.journals import abbreviate_words
from litlib.library import checking
from litlib.messages import plain_error
from litlib.metadata import from_crossref
from litlib.pdfs import pretty_doi
from litlib.names import tidy_name
from litlib.people import complete_people
from litlib.records import new_record
from litlib.server import Jobs
from litlib.suspicions import in_capitals, suspicions
from litlib.tex import NoteTex
from litlib.updates import aps_doi


@pytest.mark.parametrize("doi, right", [("10.1103/physreva.46.r6797", "10.1103/PhysRevA.46.R6797"),
                                        ("10.1103/physrevb.103.l161101", "10.1103/PhysRevB.103.L161101"),
                                        ("10.1103/PhysRevLett.95.040602", "10.1103/PhysRevLett.95.040602")])
def test_letters_of_a_rapid_communication_are_capitals(doi, right):
    assert pretty_doi(doi) == right


def test_a_title_in_capitals_gets_the_small_letters_of_inspire():
    rec = {"type": "journal-article", "title": "A SURVEY OF PULSARS IN THE NORTH: TIMING", "authors": [{"given": "R.", "family": "Lynch"}]}
    theirs = {"titles": ["A Survey of Pulsars in the North: Timing"], "authors": []}
    assert "small letters" in complete_people(rec, theirs)
    assert rec["title"] == "A Survey of Pulsars in the North: Timing"


@pytest.mark.parametrize("titles", [["Another Survey of Pulsars"], ["A SURVEY OF PULSARS IN THE NORTH"], []])
def test_a_title_in_capitals_stays_without_the_same_title_elsewhere(titles):
    rec = {"type": "journal-article", "title": "A SURVEY OF PULSARS IN THE NORTH", "authors": []}
    assert complete_people(rec, {"titles": titles}) == ""
    assert rec["title"] == "A SURVEY OF PULSARS IN THE NORTH"


def test_authors_registered_as_editors_are_doubted():
    people = [{"given": "P.", "family": "Haensel"}, {"given": "A. Y.", "family": "Potekhin"}]
    rec = {"type": "book", "title": "Neutron Stars 1", "authors": people, "editors_only": True, "year": 2007}
    theirs = {"titles": ["Neutron Stars 1"], "writers": people, "editors": [], "authors": []}
    assert disagreements(rec, theirs) == ["cited as editors (INSPIRE: they are the authors)"]
    assert not disagreements(rec, {**theirs, "editors": people})
    assert not disagreements(rec, {**theirs, "writers": people + [{"given": "X.", "family": "Other"}]})


@pytest.mark.parametrize("title, said", [("A 350 MHz SURVEY OF PULSARS IN THE NORTH", True), ("GW170817: Measurements of Neutron Star Radii", False),
                                         ("QCD and the LHC: a review for ATLAS", False), ("DS/CFT", False)])
def test_a_unit_does_not_hide_a_title_in_capitals(title, said):
    assert in_capitals(title) is said


def test_a_collaboration_has_one_form():
    assert tidy_name({"given": "", "family": "The LIGO Scientific Collaboration"})["family"] == "LIGO Scientific Collaboration"


# --- after the round: citations ------------------------------------------------------------------------------
@pytest.mark.parametrize("macro, journal", [("jcp", "The Journal of Chemical Physics"), ("pasp", "Publications of the Astronomical Society of the Pacific"), ("ssr", "Space Science Reviews")])
def test_journals_as_commands(macro, journal):
    entries, _ = bibfile.read_bib("@article{k, title={T}, journal={\\" + macro + "}, year=1999}")
    assert bibfile.describe(entries[0])["meta"]["journal"] == journal


def test_an_unknown_command_is_marked():
    entries, _ = bibfile.read_bib("@article{k, title={T}, journal={\\myj}, year=1999}")
    assert suspicions(bibfile.describe(entries[0])["meta"]) == ["the journal is only \u201cmyj\u201d"]
    assert not suspicions({"title": "T", "journal": "eLife"})


CHAPTER = {"DOI": "10.1/ch2", "type": "other", "title": ["Small Systems"], "author": [{"given": "F.", "family": "Doe"}], "container-title": ["Advances in Physics of Things"],
           "ISBN": ["9780471435730"], "page": "31-123", "publisher": "Wiley", "published-print": {"date-parts": [[2007]]}}


def test_a_chapter_registered_without_its_kind():
    rec = new_record(state="ok", key="Doe2007", **{k: v for k, v in from_crossref(CHAPTER).items() if k in ("title", "authors", "journal", "pages", "year", "type", "publisher", "doi")}, published=True)
    entry = bibtex({**rec, "volume": "137"})
    assert entry.startswith("@incollection") and "Advances in Physics of Things" in entry and "{137}" in entry and "31--123" in entry
    assert from_crossref({**CHAPTER, "ISBN": [], "ISSN": ["1234-5678"]})["type"] == "journal-article"
    assert from_crossref({**CHAPTER, "container-title": []})["type"] == "other"


def test_the_file_says_what_a_doi_without_a_kind_is(library, scan, monkeypatch):
    from litlib.library import bibimport
    lib = scan()
    lib.bib_import("@article{k, title={Small Systems}, author={Doe, F.}, journal={Adv. Things}, volume=137, pages={31--123}, year=2007, doi={10.1/ch2}}", {"own_keys": True})
    found = {**from_crossref({**CHAPTER, "container-title": []}), "published": True, "partial": False, "arxiv": "", "arxiv_category": "", "arxiv_latest": 0, "journal_ref": ""}
    monkeypatch.setattr(bibimport, "fetch_metadata", lambda ids, info: dict(found))
    with lib.lock:
        lib._look_up_imported()
    entry = bibtex(next(r for r in lib.records if r.get("key") == "k"))
    assert entry.startswith("@article") and "{137}" in entry and "Adv. Things" in entry


def test_the_volume_of_a_series_of_proceedings():
    paper = from_crossref({"DOI": "10.1/x", "type": "proceedings-article", "title": ["Masses"], "volume": "2127", "page": "020001",
                           "container-title": ["AIP Conference Proceedings", "A WORKSHOP ON DENSE MATTER IN THE ERA OF WAVES"]})
    assert paper["journal"] == "AIP Conference Proceedings"
    assert from_crossref({"DOI": "10.1/x", "type": "proceedings-article", "title": ["M"], "container-title": ["A Series", "The Book"]})["journal"] == "The Book"


@pytest.mark.parametrize("title, tidy", [("Observations of a Merger$^*$", "Observations of a Merger"), (r"Observations of a Merger $^{\dagger}$", "Observations of a Merger"),
                                         ("Production of D$^*$", "Production of D$^*$"), ("Decays of $D^*$", "Decays of $D^*$")])
def test_a_raised_footnote_mark(title, tidy):
    assert tidy_title(title) == tidy


def test_very_many_groups():
    people = [{"given": "B.", "family": "Abbott"}] + [{"given": "", "family": f"Telescope {n} Collaboration"} for n in range(60)]
    entry = bibtex(new_record(key="k", state="ok", title="T", authors=people, year=2017, type="journal-article", published=True, journal="J"))
    assert entry.count("Collaboration") == 3 and "and others" in entry


@pytest.mark.parametrize("title, bare", [("Compact Stars (Astronomy and Astrophysics Library)", "Compact Stars"), ("Stochastic Processes (North-Holland Personal Library)", "Stochastic Processes"),
                                         ("Fields (and Strings)", "Fields (and Strings)"), ("(Lecture Notes)", "(Lecture Notes)")])
def test_the_series_is_no_part_of_a_title(title, bare):
    assert _without_edition(title)[0] == bare


@pytest.mark.parametrize("text, doi", [("Wang et al., Phys. Rev. Lett. 89, 050601 (2002)", "10.1103/PhysRevLett.89.050601"), ("PRL 89, 050601 (2002)", "10.1103/PhysRevLett.89.050601"),
                                       ("Oppenheimer, Volkoff, Phys. Rev. 55, 374 (1939)", "10.1103/PhysRev.55.374"), ("X, Rev. Mod. Phys. 89, 035002 (2017)", "10.1103/RevModPhys.89.035002"),
                                       ("Kurchan, J. Phys. A 31, 3719 (1998)", ""), ("Phys. Rev. Lett.", "")])
def test_the_doi_of_a_reference(text, doi):
    assert aps_doi(text) == doi


def test_a_reference_is_not_another_paper_of_the_volume(monkeypatch):
    from litlib import finding
    hit = {"title": "Jets", "authors": [{"given": "E.", "family": "Wang"}], "volume": "89", "year": 2002, "pages": "162301", "doi": "10.1/x", "type": "journal-article"}
    monkeypatch.setattr(finding, "find_papers", lambda line, missed=None: [dict(hit)])
    assert finding.named_in("Wang et al., Phys. Rev. Lett. 89, 050601 (2002)") == []
    assert finding.named_in("Wang et al., Phys. Rev. Lett. 89, 162301 (2002)")


def test_an_erratum_that_inspire_knows(library, scan, monkeypatch):
    lib = scan()
    lib.records.append(new_record(id="a", state="ok", key="Doe2008", title="Numbers", authors=[{"given": "T.", "family": "Doe"}], year=2008, doi="10.1/a",
                                  type="journal-article", published=True, notices_for="10.1/a", notices_on="2026-12-29"))
    monkeypatch.setattr(checking, "inspire_records", lambda papers, patient=True: [{"notices": [("erratum", "10.1/err")]} for _ in papers])
    lib._check_sources()
    assert [(n["type"], n["doi"]) for n in lib.notices(lib.records[-1])] == [("erratum", "10.1/err")]
    lib.records[-1]["sources_for"] = ""
    lib._check_sources()
    assert len(lib.notices(lib.records[-1])) == 1


# --- notes, messages, tasks ----------------------------------------------------------------------------------
@pytest.mark.parametrize("note, tex", [("PSR J0740$+$6620", "PSR J0740$+$6620"), (r"$\sim$5 K", r"$\sim$5 K"), ("it costs $5 and $10 today", r"it costs \$5 and \$10 today")])
def test_maths_before_a_digit(note, tex):
    assert NoteTex("K")(note).strip() == tex


def test_letters_in_braces():
    assert tex_to_text(r"Maes--Neto{\v{c}}n{\'{y}} and Neto{\u010d}n{\u00fd} at ${\u00e9}$".encode().decode("utf-8")).startswith("Maes")
    assert tex_to_text("Neto{\u010d}n{\u00fd}, $a{b}$") == "Neto\u010dn\u00fd, $a{b}$"


def test_who_wrote_a_summary(library, scan):
    lib = scan()
    rec = new_record(id="a", state="ok", key="Doe2008", title="Numbers", summary="Short.", summary_source="claude")
    lib.records.append(rec)
    assert "**Summary (by Claude).**" in lib.annotated(["a"], "markdown", ["summary"])["text"]


def test_a_file_that_cannot_be_written_has_its_own_name():
    said = plain_error(PermissionError(13, "Permission denied", "/x/library.json.tmp"))
    assert said.startswith("library.json could") and "read-only" in said and ".tmp" not in said


def test_a_second_import_waits_for_the_first():
    jobs, go, runs = Jobs(), threading.Event(), []

    def look_up():
        go.wait(5)
        runs.append(1)
    first = jobs.enqueue_once_more("import", look_up)
    second, third = jobs.enqueue_once_more("import", look_up), jobs.enqueue_once_more("import", look_up)
    assert first != second == third
    go.set()
    end = time.monotonic() + 5
    while jobs.busy() and time.monotonic() < end:
        time.sleep(0.02)
    assert len(runs) == 2


@pytest.mark.parametrize("title, other, want", [
    ("THE EVOLUTION OF METALLICITY FROM z = 2.7 TO 0.6 WITH KMOS$^{3D}$", "The evolution of metallicity from z=2.7-0.6 with KMOS3D", "The evolution of metallicity from z = 2.7 to 0.6 with KMOS$^{3D}$"),
    ("SYMMETRIES AND NEWTONOID VECTOR FIELDS OF NASA", "Symmetries and Newtonoids vector fields of NASA", "Symmetries and newtonoid vector fields of NASA"),
    ("A STUDY OF GALAXIES AND STARS", "Something else about the night sky", "")])
def test_small_letters_but_the_words_of_the_journal(title, other, want):
    assert recased(title, other) == want


def test_a_full_word_of_the_journal_has_no_full_stop():
    assert abbreviate("Journal of Fluid Mechanics", "J. Fluid. Mech.") == "J. Fluid Mech."
    assert abbreviate("Annals of Physics", "Ann. Phys. (N.Y.)") == "Ann. Phys. (N.Y.)"


def test_a_space_after_an_index_and_one_formula_of_two():
    assert tidy_title(r"AdS$_2$/CFT$_1$correspondence") == r"AdS$_2$/CFT$_1$ correspondence"
    assert tidy_title(r"The equation u$_t$+ uu$_x$= $\mu$$_{xx}$") == r"The equation u$_t$ + uu$_x$ = $\mu_{xx}$"
    for right in (r"The $k$th term of H$_2$O", r"MoS$_2$-based $p$-wave", r"Sr$_2$RuO$_4$", r"$x_1$$_2$"):
        assert tidy_title(right) == right


def test_names_of_journals_by_rule():
    assert abbreviate_words("Il Nuovo Cimento B Series 11") == "Nuovo Cim. B"
    assert abbreviate_words("Journal of Physical and Chemical Reference Data") == "J. Phys. Chem. Ref. Data"
    assert abbreviate_words("Philosophical Magazine") == "Philos. Mag."
