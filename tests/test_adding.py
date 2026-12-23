"""+ Add paper and Import list when a service is busy, papers known by title only, collaborations.

Found by the third round of simulated test users: "{LIGO Collaboration}" gave a .bib file that
BibTeX could not read, a busy Crossref looked like an unknown paper, and a title alone added
another paper without a word.
"""
import json
import threading

import pytest

import build_library as b
from litlib import metadata
from litlib.bibtex import bibtex
from litlib.cleanup import abbreviate
from litlib.library.handedits import parse_authors
from litlib.metadata import scripts_to_tex
from litlib.names import tidy_name
from litlib.reading_lists import A_REMARK, parse_reading_list
from litlib.server import Jobs
from litlib.settings import BusyError, NetworkError, ServiceBusyError
from test_cleanup import fetch, services  # noqa: F401  (a fixture)


@pytest.fixture
def lib(library):
    lib = b.Library(library, library / "library_tools")
    lib.scan()
    return lib


# --- collaborations ------------------------------------------------------------------
@pytest.mark.parametrize("typed, families", [
    ("{LIGO Collaboration}", ["LIGO Collaboration"]),
    ("LIGO Scientific Collaboration and Virgo Collaboration", ["LIGO Scientific Collaboration", "Virgo Collaboration"]),
    ("{Fermi and LAT Collaboration}\nAlexei Kitaev", ["Fermi and LAT Collaboration", "Kitaev"]),
    ("Particle Data Group; {CERN Theory}", ["Particle Data Group", "CERN Theory"]),
])
def test_groups_are_one_name(typed, families):
    authors = parse_authors(typed)
    assert [a["family"] for a in authors] == families
    bib = bibtex({"key": "x", "title": "T", "authors": authors})
    assert all("{" + f + "}" in bib for f in families if f != "Kitaev")


def test_names_split_wrongly_before_give_valid_bibtex():
    old = {"given": "{LIGO", "family": "Collaboration}"}
    assert tidy_name(old) == {"given": "", "family": "LIGO Collaboration"}
    bib = bibtex({"key": "x", "title": "T", "authors": [old, {"given": "A}", "family": "Bell"}]})
    assert "{LIGO Collaboration} and Bell, A}" in bib and bib.count("{") == bib.count("}")


def test_small_repairs():
    assert tidy_name({"given": "A.Yu.", "family": "Kitaev"})["given"] == "A. Yu."
    assert abbreviate("Journal of Superconductivity", "J Supercond.") == "J. Supercond."
    assert "$\\infty$" in bibtex({"key": "x", "title": "d = ∞", "authors": []}, latex=True)


@pytest.mark.parametrize("raw, tex", [
    ("La<sub>2</sub>CuO<sub>4</sub> films", "La$_2$CuO$_4$ films"),
    ("H\n<sub>c2</sub>\n(T)", "H$_{c2}$(T)"),
    ("liquid <sup>3</sup>He", "liquid $^3$He"),
    ("liquid\n<sup>3</sup>\nHe", "liquid $^3$He"),
    ("<mml:math>x<sub>2</sub></mml:math>", "<mml:math>x<sub>2</sub></mml:math>"),
])
def test_subscripts_in_titles(raw, tex):
    assert scripts_to_tex(raw) == tex


# --- one of the two services does not answer ---------------------------------------------
def test_arxiv_is_used_while_crossref_is_busy(services, monkeypatch):  # noqa: F811
    real = metadata.http_get

    def busy(url, **kwargs):
        if url.startswith(metadata.CROSSREF_API):
            raise ServiceBusyError("api.crossref.org")
        return real(url, **kwargs)
    monkeypatch.setattr(metadata, "http_get", busy)
    meta = fetch(arxiv="cond-mat/0403313")
    assert meta["partial"] and not meta["published"] and meta["title"]
    with pytest.raises(NetworkError):  # nothing known: not "unknown paper"
        metadata.fetch_metadata({"doi": "10.1/x"}, {})
    monkeypatch.setattr(metadata, "http_get", real)
    assert fetch(arxiv="cond-mat/0403313")["published"]


def test_partial_details_are_completed_and_never_replace_better_ones(lib, fake_meta, monkeypatch):
    fake_meta.papers["10.1111/a"] = ("Smith", 2020, "Spin chains")
    whole = fake_meta.fetch
    half = lambda ids, info: {**whole(ids, info), "journal": "", "partial": True}  # noqa: E731
    monkeypatch.setattr("litlib.library.adding.fetch_metadata", half)
    monkeypatch.setattr("litlib.library.scanning.fetch_metadata", half)
    lib.add("10.1111/a")
    rec = lib.records[0]
    assert rec["partial"] and rec["journal"] == ""
    monkeypatch.setattr("litlib.library.scanning.fetch_metadata", whole)
    lib.scan()
    assert rec["journal"] == "Phys. Rev. Test" and "partial" not in rec
    monkeypatch.setattr("litlib.library.scanning.fetch_metadata", half)
    lib.scan(refresh=True)
    assert rec["journal"] == "Phys. Rev. Test"


# --- arXiv versions --------------------------------------------------------------------------
def test_arxiv_version_listed_under_a_collaboration(monkeypatch):
    title = "Observation of Gravitational Waves from a Binary Black Hole Merger"
    entry = {"title": title, "authors": [{"given": "", "family": "The LIGO Scientific Collaboration"}],
             "year": 2016, "doi": "", "arxiv": "1602.03837"}
    monkeypatch.setattr(metadata, "arxiv_entries",
                        lambda params, **how: [] if "au:" in params["search_query"] else [entry])
    target = {"title": title, "authors": [{"given": "B. P.", "family": "Abbott"}, {"given": "R.", "family": "Abbott"}],
              "year": 2016, "doi": "10.1103/PhysRevLett.116.061102"}
    assert metadata.arxiv_search(target) is entry
    entry["authors"] = [{"given": "X.", "family": "Other"}]
    assert metadata.arxiv_search(target) is None, "the same title by other people"
    entry["doi"] = target["doi"]
    assert metadata.arxiv_search(target) is entry


def test_typed_doi_keeps_the_arxiv_number_of_the_same_paper(lib, fake_meta):
    fake_meta.papers["10.1/pub"] = ("Keimer", 2015, "From quantum matter to copper oxides")
    lib.records.append(b.new_record(state="ok", title="Superconductivity in the cuprates", year=2014, key="Keimer2014",
                                    authors=[{"given": "B.", "family": "Keimer"}, {"given": "S.", "family": "Sachdev"}],
                                    arxiv="1409.4673"))
    rec = lib.records[0]
    lib.update(rec["id"], {"doi": "10.1/pub"})
    lib.scan()
    assert rec["doi"] == "10.1/pub" and rec["arxiv"] == "", "one author in common is not enough"


@pytest.mark.parametrize("authors, year, kept", [
    (["Keimer", "Sachdev"], 2015, True), (["Keimer", "Sachdev"], 2021, False), (["Wen", "Lee"], 2015, False)])
def test_when_the_arxiv_number_is_kept(lib, authors, year, kept):
    people = lambda names: [{"given": "", "family": n} for n in names]  # noqa: E731
    rec = {"title": "Superconductivity in the cuprates", "year": 2014, "arxiv": "", "rekey": {"arxiv": "1409.4673"},
           "authors": people(["Keimer", "Sachdev"])}
    meta = {"title": "From quantum matter to copper oxides", "year": year, "arxiv": "", "authors": people(authors)}
    lib._keep_arxiv(rec, meta)
    assert (meta["arxiv"] == "1409.4673") is kept


# --- adding and importing -------------------------------------------------------------------
def test_a_title_alone_gives_a_choice(lib, monkeypatch, fake_meta):
    fake_meta.papers["10.1111/a"] = ("Smith", 2020, "Spin chains out of equilibrium")
    monkeypatch.setattr("litlib.library.handedits.find_papers", lambda text, missed: [fake_meta.fetch({"doi": "10.1111/a"}, {})])
    found = lib.add("Spin chains in equilibrium", ask=True)["found"]["hits"]
    assert found[0]["number"] == "10.1111/a" and found[0]["authors"] == "Smith" and found[0]["key"] == "" and not lib.records
    assert lib.add("10.1111/a", ask=True) == "Smith2020" and len(lib.records) == 1
    assert lib.add("Spin chains in equilibrium", ask=True)["found"]["hits"][0]["key"] == "Smith2020"


def test_import_says_which_papers_were_not_looked_up(lib, monkeypatch, fake_meta):
    fake_meta.papers.update({"10.1111/a": ("Smith", 2020, "Spin chains"), "10.1111/b": ("Jones", 2019, "Lindblad")})
    real = fake_meta.fetch

    def busy(ids, info):
        if ids["doi"] == "10.1111/b":
            raise ServiceBusyError("api.crossref.org")
        return real(ids, info)
    monkeypatch.setattr("litlib.library.adding.fetch_metadata", busy)
    text = "10.1111/a\n10.1111/b\n10.1111/typo"
    one, two, three = lib.import_preview(text)["items"]
    assert one["meta"] and not one["failed"]
    assert "Crossref is busy" in two["failed"] and not two["unknown"]
    assert three["unknown"] and not three["failed"]
    # "Try again": what was found is not asked again
    monkeypatch.setattr("litlib.library.adding.fetch_metadata", real)
    fake_meta.calls.clear()
    again = lib.import_preview(text, known={one["url"]: one["meta"]})["items"]
    assert again[1]["meta"]["title"] == "Lindblad" and "10.1111/a" not in fake_meta.calls
    # or imported as it is: the next scan looks it up
    lib.import_commit([two])
    assert lib.records[0]["state"] == "unidentified"
    lib.scan()
    assert lib.records[0]["state"] == "ok" and lib.records[0]["title"] == "Lindblad"


def test_labelled_lines_are_no_topics():
    items, unused = parse_reading_list("# Magnets\nTitle: Spin ice\nTODO: read again\n- todo: ask Ada\n1405.6694")
    assert items[0]["headings"] == ["Magnets"]
    assert [u["reason"] for u in unused] == [A_REMARK] * 3


# --- background tasks --------------------------------------------------------------------------
def wait_for(jobs, jid):
    for _ in range(500):
        if jobs.jobs[jid]["state"] in ("done", "error"):
            return jobs.jobs[jid]
        threading.Event().wait(0.01)
    raise AssertionError("the task did not end")


def test_tasks_wait_in_line():
    jobs, go, order = Jobs(), threading.Event(), []

    def task(name):
        go.wait(5)
        order.append(name)
        return name
    first = jobs.start("add", task, "a")
    second, third = jobs.enqueue("add", task, "b"), jobs.enqueue("add", task, "c")
    assert jobs.jobs[second]["state"] == "waiting" and jobs.busy() == "add"
    with pytest.raises(BusyError):
        jobs.enqueue("add", task, "b")  # a second click
    with pytest.raises(BusyError):
        jobs.start("rescan", task, "d")
    go.set()
    assert wait_for(jobs, third)["result"] == "c" and order == ["a", "b", "c"]
    assert wait_for(jobs, first)["state"] == "done" and not jobs.busy() and not jobs.calls


def test_a_task_that_fails_lets_the_next_one_run():
    jobs = Jobs()

    def fail():
        raise NetworkError("offline")
    first = jobs.start("add", fail)
    second = jobs.enqueue("add", lambda: "fine")
    assert wait_for(jobs, second)["result"] == "fine" and "offline" in jobs.jobs[first]["error"]


def test_the_library_can_be_used_while_a_scan_asks_online(lib, fake_meta, monkeypatch):
    fake_meta.papers["10.1111/a"] = ("Smith", 2020, "Spin chains")
    lib.records.extend([b.new_record(doi="10.1111/a", title="?", link_only=True),
                        b.new_record(state="ok", title="Other", key="Other", link_only=True)])
    other, asked, go = lib.records[1], threading.Event(), threading.Event()

    def slow(ids, info):
        asked.set()
        assert go.wait(10)
        return fake_meta.fetch(ids, info)
    monkeypatch.setattr("litlib.library.scanning.fetch_metadata", slow)
    scan = threading.Thread(target=lib.scan)
    scan.start()
    assert asked.wait(10)
    assert lib.lock.acquire(timeout=5), "the page waits for the services"
    lib.lock.release()
    lib.update(other["id"], {"starred": True})
    go.set()
    scan.join(20)
    saved = json.loads(lib.db_path.read_text(encoding="utf-8"))["papers"]
    assert {p["title"]: p["state"] for p in saved}["Spin chains"] == "ok"
    assert next(p for p in saved if p["title"] == "Other")["starred"]
