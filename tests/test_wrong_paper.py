"""*Wrong paper?*: looked up first, changed only when found, asked before two papers are merged."""
import pytest

from helpers import blank_pdf
from litlib.bibtex import bibtex
from litlib.library import adding
from litlib.library.repairs import repair_record
from litlib.settings import NetworkError
from litlib.text import split_whole

PAPERS = {"10.1111/a": ("Alpha", 2001, "First paper about spins"),
          "10.1111/b": ("Beta", 2002, "Second paper about charges"),
          "10.1111/c": ("Gamma", 2003, "Third paper about phonons")}


@pytest.fixture
def lib(library, fake_meta, scan):
    fake_meta.papers.update(PAPERS)
    for name in "ab":
        blank_pdf(library / "papers" / f"{name}.pdf", f"10.1111/{name}")
    blank_pdf(library / "papers" / "unknown.pdf")
    return scan()


def rec_of(lib, key):
    return next(r for r in lib.records if r.get("key") == key)


def look_up(lib, rec, doi, **more):
    return lib.reidentify(rec["id"], *lib.typed_ids(rec["id"], doi, rec.get("arxiv", "")), **more)


@pytest.mark.parametrize("fault", ["not found", "offline"])
def test_a_wrong_number_changes_nothing(lib, library, monkeypatch, fault):
    rec, bib = rec_of(lib, "Alpha2001"), (library / "library.bib").read_text(encoding="utf-8")
    before = {k: v for k, v in rec.items()}
    if fault == "offline":
        def fail(ids, info):
            raise NetworkError("no internet")
        monkeypatch.setattr(adding, "fetch_metadata", fail)
    with pytest.raises(ValueError, match="[Nn]othing was changed"):
        look_up(lib, rec, "10.1111/typo")
    lib.scan()
    assert rec == before
    assert (library / "library.bib").read_text(encoding="utf-8") == bib and "Alpha2001" in bib


def test_the_right_number_gives_the_right_key(lib, library):
    lib.write_note(rec_of(lib, "Alpha2001"), "my notes")
    rec = rec_of(lib, "Alpha2001")
    asked = look_up(lib, rec, "https://doi.org/10.1111/c")
    assert asked["other"]["title"] == "Third paper about phonons" and rec["key"] == "Alpha2001", "asked first"
    assert look_up(lib, rec, "https://doi.org/10.1111/c", merge=True) == {"key": "Gamma2003"}
    assert lib.read_note(rec)[0] == "my notes" and rec["files"][0]["name"].startswith("Gamma2003")
    assert "Alpha2001" in lib.db["retired_keys"]
    assert "Gamma2003" in (library / "library.bib").read_text(encoding="utf-8")


def test_a_key_of_your_own_stays(lib):
    rec = rec_of(lib, "Alpha2001")
    lib.edit_meta(rec["id"], {"key": "SpinThesis"})
    look_up(lib, rec, "10.1111/c", merge=True)
    look_up(lib, rec, "10.1111/a", merge=True)
    lib.scan()
    assert rec["key"] == "SpinThesis" and rec["title"] == PAPERS["10.1111/a"][2]


def test_the_number_of_another_paper_asks_first(lib):
    one, two = rec_of(lib, "Alpha2001"), rec_of(lib, "Beta2002")
    lib.write_note(one, "notes on one")
    out = look_up(lib, one, "10.1111/b")
    assert out["twin"]["key"] == "Beta2002" and out["twin"]["title"] == two["title"]
    assert one["doi"] == "10.1111/a" and one in lib.records
    assert look_up(lib, one, "10.1111/b", merge=True) == {"key": "Beta2002"}
    assert one not in lib.records and len(two["files"]) == 2 and "notes on one" in lib.read_note(two)[0]


def test_an_unidentified_pdf_joins_its_paper_without_a_question(lib):
    rec = next(r for r in lib.records if r["state"] == "unidentified")
    with pytest.raises(ValueError, match="No paper was found"):
        look_up(lib, rec, "10.1111/typo")
    assert look_up(lib, rec, "10.1111/b") == {"key": "Beta2002"}
    assert len(rec_of(lib, "Beta2002")["files"]) == 2


def test_empty_boxes_are_refused(lib):
    with pytest.raises(ValueError, match="Type a DOI"):
        lib.typed_ids(rec_of(lib, "Alpha2001")["id"], " ", "")


@pytest.mark.parametrize("family, want", [
    ("Pasquale Calabrese", ("Pasquale", "Calabrese")), ("John van der Berg", ("John", "van der Berg")),
    ("van der Waals", ("", "van der Waals")), ("ATLAS Collaboration", ("", "ATLAS Collaboration")),
    ("Sukarno", ("", "Sukarno"))])
def test_names_registered_whole(family, want):
    out = split_whole({"given": "", "family": family})
    assert (out["given"], out["family"]) == want


def test_an_entry_in_the_library_is_repaired(lib):
    rec = rec_of(lib, "Alpha2001")
    rec.update(authors=[{"given": "", "family": "Pasquale Calabrese"}, {"given": "", "family": "John Cardy"}],
               pages="P06002-P06002", key="PasqualeCalabrese2004")
    assert repair_record(rec)
    entry = bibtex(rec)
    assert "{Calabrese, Pasquale and Cardy, John}" in entry and "{P06002}" in entry
    assert rec["key"] == "PasqualeCalabrese2004", "a key you may have cited never changes"


@pytest.mark.browser
def test_in_the_page(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library), viewport=(1400, 900))
    page, before = ui.page, (demo_library / "library.bib").read_text(encoding="utf-8")
    page.locator("tr.paper", has_text="Diffusive").first.click()
    page.locator("tr.details summary", has_text="Wrong paper?").click()
    box = page.locator("tr.details input[placeholder^='DOI']")
    box.fill("10.1103/PhysRevLett.62.3244444")
    page.locator("tr.details button", has_text="Look it up").click()
    page.locator("#job .jhead", has_text="did not work").wait_for(timeout=30000)
    assert "othing was changed" in page.locator("#job").inner_text()
    assert box.input_value() == "10.1103/PhysRevLett.62.3244444"
    assert (demo_library / "library.bib").read_text(encoding="utf-8") == before
    # the question before two papers become one
    page.route("**/api/job/*", lambda r: r.fulfill(json={"id": "x", "state": "done", "log": [], "error": "", "notice": "", "progress": None,
        "result": {"twin": {"key": "Beta2002", "title": "Second paper", "authors": "A. Beta", "year": 2002, "venue": "PRB"}}}))
    page.locator("tr.details button", has_text="Look it up").click()
    page.locator("#mbox", has_text="in the library already").wait_for()
    sent = []
    page.on("request", lambda r: sent.append(r.post_data_json) if r.url.endswith("/api/update") else None)
    page.locator("#mbox button", has_text="Leave both").click()
    assert not sent
    page.locator("tr.details button", has_text="Look it up").click()
    page.locator("#mbox button", has_text="Merge them").click()
    page.wait_for_timeout(300)
    assert sent[-1]["merge"] is True and not ui.errors
