"""Errata, retractions and other notices about papers: from Crossref's records, and, for the
American Physical Society, from the titles of its errata."""
import datetime
import json

import pytest

import build_library as b
from helpers import blank_pdf
from litlib import updates
from litlib.library import notices as notices_mod
from litlib.settings import NetworkError, ServiceBusyError, today


def work(doi, *ups):
    """A record as Crossref gives it."""
    return {"DOI": doi, "updated-by": [
        {"DOI": d, "type": t, "source": s, "updated": {"date-parts": [[int(x) for x in day.split("-")]]}}
        for d, t, day, s in ups]}


@pytest.fixture
def crossref(monkeypatch):
    """Answers of Crossref by DOI (``.works``), and the requests made (``.asked``)."""
    class Fake:
        works, asked, error = {}, [], None

        def get(self, params):
            self.asked.append(params)
            if self.error:
                raise self.error
            dois = [d[4:] for d in params["filter"].split(",")]
            if "10.1000/bad" in dois:
                raise NetworkError("api.crossref.org: HTTP 400")
            return {"items": [self.works[d] for d in dois if d in self.works]}
    fake = Fake()
    fake.works, fake.asked = {}, []
    monkeypatch.setattr(updates, "_ask", fake.get)
    monkeypatch.setattr(notices_mod, "crossref_notices", updates.crossref_notices)
    return fake


def test_notices_of_a_retracted_paper(crossref):
    """The real case of 10.1038/nature26142, with the notice named twice (checked Dec 2026)."""
    crossref.works["10.1038/nature26142"] = work(
        "10.1038/nature26142",
        ("10.1038/s41586-021-03373-x", "correction", "2021-03-08", "publisher"),
        ("10.1038/s41586-021-03373-x", "retraction", "2021-03-08", "retraction-watch"),
        ("10.1038/s41586-020-2252-6", "expression_of_concern", "2020-04-29", "publisher"),
        ("10.1038/s41586-020-2252-6", "addendum", "2020-04-29", "publisher"),
        ("10.1038/other", "new_edition", "2022-01-01", "publisher"))
    found = updates.crossref_notices(["10.1038/nature26142", "10.1000/none"])
    assert found == {"10.1038/nature26142": [
        {"type": "concern", "doi": "10.1038/s41586-020-2252-6", "date": "2020-04-29"},
        {"type": "retraction", "doi": "10.1038/s41586-021-03373-x", "date": "2021-03-08"}]}


def test_corrected_in_place(crossref):
    crossref.works["10.1/a"] = work("10.1/A", ("10.1/a", "correction", "2020-5-1", "publisher"))
    crossref.works["10.1000/b"] = work("10.1000/B", ("10.1000/b", "correction", "2020-5-1", "publisher"))
    assert updates.crossref_notices(["10.1000/b"])["10.1000/b"] == [
        {"type": "online", "doi": "10.1000/b", "date": "2020-05-01"}]


def test_one_doi_that_crossref_refuses_does_not_stop_the_others(crossref):
    crossref.works["10.1000/a"] = work("10.1000/a", ("10.1000/e", "erratum", "2020-01-01", "publisher"))
    found = updates.crossref_notices(["10.1000/a", "10.1000/bad", "10.1000/c", "not a doi", "10.1000/with,comma"])
    assert list(found) == ["10.1000/a"]
    crossref.error = NetworkError("no route")
    with pytest.raises(NetworkError):
        updates.crossref_notices(["10.1000/a", "10.1000/c"])


@pytest.mark.parametrize("doi, title, about", [
    # real titles, as Crossref gives them
    ("10.1103/PhysRevB.64.229901", "Erratum: Debye-Waller factors in a quasicrystal [Phys. Rev. B<b>63</b>, 014202 (2000)]",
     ["physrevb.63.014202"]),
    ("10.1103/x", "Erratum: Something [Phys. Rev. B55, 12 918 (1997)]", ["physrevb.55.12918"]),
    ("10.1103/x", "Erratum: Something [Phys. Rev. B54, 15t163 (1996)]", ["physrevb.54.15163"]),
    ("10.1103/x", "Erratum: Something [Phys. Rev. Lett.PRLTAO0031-9007<b>88</b>, 046801 (2002)]", ["physrevlett.88.046801"]),
    ("10.1103/x", "Erratum: Fast [Phys. Rev. APLRAAN1050-294710.1103/PhysRevA.82.033430<b>82</b>, 033430 (2010)]",
     ["physreva.82.033430"]),
    ("10.1103/x", "Erratum: Two parts [Phys. Rev. D 9, 100 (1974); Rev. Mod. Phys. 60, 200(R) (1988)]",
     ["physrevd.9.100", "revmodphys.60.200"]),
    ("10.1103/x", "Erratum: Beams [Phys. Rev. ST Accel. Beams 9, 030701 (2006)]", ["physrevstab.9.030701"]),
    ("10.1103/x", "Erratum: Branched flow [Phys. Rev. Fluids 10, L061401 (2025)]", ["physrevfluids.10.l061401"]),
    ("10.1103/PhysRevB.27.7798.2", "Erratum: Photoinduced soliton-pair production", ["physrevb:photoinducedsolitonpairproduction"]),
    ("10.1103/x", "Erratum", []),
    ("10.1103/x", "Erratum: Elsewhere [Nature 5, 100 (1990)]", []),
])
def test_what_an_aps_erratum_is_about(doi, title, about):
    assert updates.aps_targets(doi, title) == about


def test_names_of_a_paper():
    assert updates.aps_names({"doi": "10.1103/PhysRevB.86.054504", "title": "Weyl superconductors"}) == [
        "physrevb.86.054504", "physrevb:weylsuperconductors"]
    # a DOI of 2025 or later says neither journal nor volume
    assert updates.aps_names({"doi": "10.1103/9nq3-3jbz", "title": "T", "journal": "Physical Review Letters",
                              "volume": "135", "pages": "016001"}) == ["physrevlett.135.016001"]
    assert updates.aps_names({"doi": "10.1038/nature26142", "title": "Quantized Majorana conductance"}) == []


def test_the_shipped_list():
    rows, until = updates.aps_shipped()
    assert len(rows) > 9000 and datetime.date.fromisoformat(until)
    assert all(len(r) == 3 and r[1].startswith("10.1103/") for r in rows)
    assert ("physrevb.63.014202", "10.1103/physrevb.64.229901", "2001-11-21") in rows


@pytest.fixture
def papers(library, fake_meta, scan):
    """Three papers: one of Nature, two of the American Physical Society."""
    for n, (doi, meta) in enumerate({"10.1038/one": ("Smith", 2018, "First paper on spins"),
                                     "10.1103/physrevb.63.014202": ("Jones", 2000, "Debye-Waller factors in a quasicrystal"),
                                     "10.1103/physrevb.99.111111": ("Brown", 2019, "Nothing wrong with this one")}.items()):
        fake_meta.papers[doi] = meta
        blank_pdf(library / "papers" / f"{n}.pdf", doi)
    return scan


def by_doi(lib):
    return {r["doi"].lower(): lib.notices(r) for r in lib.records}


def test_a_rescan_finds_them_and_asks_once_a_month(papers, crossref, monkeypatch, capsys):
    crossref.works["10.1038/one"] = work("10.1038/one", ("10.1038/two", "retraction", "2021-03-08", "publisher"))
    lib = papers()
    found = by_doi(lib)
    assert [n["type"] for n in found["10.1038/one"]] == ["retraction"]
    assert found["10.1103/physrevb.63.014202"] == [{"type": "erratum", "doi": "10.1103/physrevb.64.229901", "date": "2001-11-21"}]
    assert not found["10.1103/physrevb.99.111111"]
    out = capsys.readouterr().out
    assert "was retracted: https://doi.org/10.1038/two" in out and "has an erratum" in out
    assert len(crossref.asked) == 1, "one request for all"
    bib = (lib.root / "library.bib").read_text(encoding="utf-8")
    assert "etract" not in bib and "rratum" not in bib
    lib = papers()
    assert len(crossref.asked) == 1 and by_doi(lib) == found
    assert "was retracted" not in capsys.readouterr().out, "said once"
    # a month later; the erratum known by its title stays
    for r in lib.records:
        r["notices_on"] = "2020-01-01"
    crossref.works.clear()
    crossref.works["10.1103/physrevb.63.014202"] = work("10.1103/physrevb.63.014202")
    lib._check_notices()
    assert len(crossref.asked) == 2 and by_doi(lib)["10.1103/physrevb.63.014202"]


def test_busy_or_offline_is_quiet_and_asked_again(papers, crossref, monkeypatch, capsys):
    crossref.error = ServiceBusyError("api.crossref.org")
    lib = papers()
    assert all("notices_on" not in r for r in lib.records) and lib.records[0]["state"] == "ok"
    assert not b.State.offline
    crossref.error = None
    crossref.works["10.1038/one"] = work("10.1038/one", ("10.1038/two", "erratum", "2021-03-08", "publisher"))
    monkeypatch.setattr(b.State, "offline", True)
    lib._check_notices()
    assert len(crossref.asked) == 1 and not by_doi(lib)["10.1038/one"]
    monkeypatch.setattr(b.State, "offline", False)
    lib._check_notices()
    assert by_doi(lib)["10.1038/one"] and all(r["notices_on"] == today() for r in lib.records)


def test_a_corrected_doi_drops_the_old_notices(papers, crossref):
    crossref.works["10.1038/one"] = work("10.1038/one", ("10.1038/two", "retraction", "2021-03-08", "publisher"))
    lib = papers()
    rec = next(r for r in lib.records if r["doi"] == "10.1038/one")
    rec["doi"] = "10.1038/three"
    assert lib.notices(rec) == []
    lib._check_notices([rec])
    assert rec["notices_for"] == "10.1038/three" and not rec.get("notices")


def test_an_older_paper_of_the_same_title_is_not_flagged(papers, monkeypatch):
    lib = papers()
    rec = next(r for r in lib.records if r["doi"].endswith("111111"))
    name = "physrevb:nothingwrongwiththisone"
    monkeypatch.setattr(lib, "_aps_list", lambda: [(name, "10.1103/physrevb.27.1", "1983-01-01")])
    lib._check_notices()
    assert not lib.notices(rec)
    monkeypatch.setattr(lib, "_aps_list", lambda: [(name, "10.1103/physrevb.100.1", "2020-01-01")])
    lib._check_notices()
    assert [n["doi"] for n in lib.notices(rec)] == ["10.1103/physrevb.100.1"]


def test_newer_aps_errata_are_asked_for_once_a_month(papers, monkeypatch):
    asked = []

    def newer(since):
        asked.append(since)
        return [("physrevb.99.111111", "10.1103/new-one", "2027-02-01")]
    monkeypatch.setattr(notices_mod, "aps_newer", newer)
    monkeypatch.setattr(notices_mod, "aps_shipped", lambda: ([], today()))
    lib = papers()
    assert not asked, "the list that comes with the app is new enough"
    monkeypatch.setattr(notices_mod, "aps_shipped", lambda: ([], "2026-01-31"))
    lib._check_notices()
    assert asked == ["2026-01-01"]
    assert [n["doi"] for n in by_doi(lib)["10.1103/physrevb.99.111111"]] == ["10.1103/new-one"]
    lib._check_notices()
    assert len(asked) == 1
    path = lib.tools / "cache" / "aps-errata.json"
    path.write_text("broken", encoding="utf-8")
    lib._check_notices()
    assert len(asked) == 2 and json.loads(path.read_text(encoding="utf-8"))["asked"] == today()


def test_a_paper_added_by_link_is_checked_at_once(papers, crossref, fake_meta):
    lib = papers()
    crossref.asked.clear()
    fake_meta.papers["10.1038/four"] = ("Green", 2020, "A fourth paper about something else")
    crossref.works["10.1038/four"] = work("10.1038/four", ("10.1038/five", "erratum", "2021-01-01", "publisher"))
    lib.add("10.1038/four")
    assert by_doi(lib)["10.1038/four"] and len(crossref.asked) == 1


# ---------- on the page ----------

@pytest.mark.browser
def test_badges_details_and_search(demo_library, start_app, open_page):
    db_path = demo_library / "library_tools" / "library.json"
    db = json.loads(db_path.read_text(encoding="utf-8"))
    papers = [r for r in db["papers"] if r.get("doi") and r.get("files")][:3]
    bad, odd, online = papers
    for rec, found in ((bad, [("concern", "10.1000/worry", "2020-04-29"), ("retraction", "10.1000/gone", "2021-03-08")]),
                       (odd, [("erratum", "10.1000/err<1>", "2022")]), (online, [("online", online["doi"].lower(), "2023-01-01")])):
        rec.update(notices=[dict(zip(("type", "doi", "date"), n)) for n in found], notices_for=rec["doi"].lower(), notices_on=today())
    db_path.write_text(json.dumps(db, indent=2), encoding="utf-8")
    ui = open_page(start_app(demo_library))
    page = ui.page

    def row(rec):
        return page.locator(f"tr.paper:has(input[data-id='{rec['id']}'])")
    assert row(bad).locator(".badge.bad").inner_text() == "retracted"
    assert row(bad).locator(".badge", has_text="concern").count() == 0, "only the gravest in the list"
    assert row(odd).locator(".badge", has_text="erratum").count() == 1
    assert row(online).locator(".badge", has_text="correct").count() == 0
    row(bad).locator("text=Details").first.click()
    details = page.locator("tr.details")
    assert "This paper was retracted (2021-03-08)" in details.inner_text()
    assert details.locator("a", has_text="Open the notice").evaluate_all("l => l.map(a => a.href)") == [
        "https://doi.org/10.1000/worry", "https://doi.org/10.1000/gone"]
    row(bad).locator("text=Hide details").first.click()
    row(online).locator("text=Details").first.click()
    assert "a PDF downloaded before then has the old text" in details.inner_text()
    row(online).locator("text=Hide details").first.click()

    # the erratum's PDF, attached from its line in Details
    row(odd).locator("text=Details").first.click()
    details.locator("button", has_text="Attach its PDF").click()
    assert page.locator("#modal select").input_value() == "correction"
    pdf = demo_library.parent / "erratum.pdf"
    blank_pdf(pdf, "")
    page.locator("#modal input[type=file]").set_input_files(str(pdf))
    page.locator("#modal button.primary").click()
    page.wait_for_function("() => !document.querySelector('#modal select')")
    assert row(odd).locator(".badge", has_text="+ correction").count() == 1
    assert row(odd).locator(".badge", has_text="erratum").count() == 0
    assert details.locator("a", has_text="Open the notice").count() == 1, "the link stays"
    assert details.locator("button", has_text="Attach its PDF").count() == 0

    page.fill("#q", "retracted")
    page.wait_for_function("() => document.querySelectorAll('tr.paper').length === 1")
    assert row(bad).count() == 1
    assert not ui.errors
