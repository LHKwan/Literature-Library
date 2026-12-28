"""What rounds 9 and 10 left open: papers that wait for a busy service, the conference of a preprint filled in,
books by title, and lines of a reading list that are only titles."""
import json

import pytest

from helpers import blank_pdf
from litlib import finding
from litlib.library import adding, checking
from litlib.reading_lists import may_be_title, parse_reading_list
from litlib.records import new_record
from litlib.settings import NetworkError, RefusedError, ServiceBusyError
from test_finding import web  # noqa: F401 (a fixture)

ADA = {"given": "Ada", "family": "Byron"}


def busy(host="api.crossref.org"):
    err = ServiceBusyError(f"{host}: HTTP 429")
    err.host = host
    return err


# --- papers that wait ---------------------------------------------------------------------------------------
@pytest.fixture
def services(monkeypatch, fake_meta):
    """``services["error"]``: raised by each look-up while set."""
    state, real = {"error": None}, adding.fetch_metadata

    def fetch(ids, info):
        if state["error"]:
            raise state["error"]
        return real(ids, info)
    fake_meta.papers["10.1111/a"] = ("Byron", 2020, "A paper that waits")
    fake_meta.papers["10.1111/b"] = ("Curie", 2021, "Another one")
    monkeypatch.setattr(adding, "fetch_metadata", fetch)
    return state


def test_a_paper_waits_for_a_busy_service(scan, services, capsys):
    lib = scan()
    services["error"] = busy()
    assert lib.add_or_wait("10.1111/a", tags=["heat"], ask=True, status="next") == {"waiting": "10.1111/a"}
    assert lib.add_or_wait("10.1111/a", tags=["heat"], ask=True, status="next") == {"waiting": "10.1111/a"}
    assert "adds it by itself" in capsys.readouterr().out and not lib.records
    assert [w["text"] for w in lib.rows()["waiting"]] == ["10.1111/a"] and "Crossref is busy" in lib.waiting()[0]["why"]
    assert lib.add_waiting() == {"added": [], "left": 1}
    services["error"] = None
    assert json.loads(lib.db_path.read_text(encoding="utf-8"))["waiting"], "it waits also when the app is closed"
    out = lib.add_waiting()
    assert out["left"] == 0 and lib.records[0]["key"] == out["added"][0]
    assert lib.records[0]["tags"] == ["heat"] and lib.records[0]["reading_status"] == "next"
    assert any("waited since" in m["text"] for m in lib.messages()["messages"]) or "waited since" in capsys.readouterr().out


def test_checks_that_wait_are_caught_up(scan, services, monkeypatch):
    lib = scan()
    lib.records.append(new_record(id="a", state="ok", key="Byron2014", title="A method", authors=[ADA], year=2014, arxiv="1412.00001", type="preprint", published=False))
    answer = {"error": busy("api.semanticscholar.org")}

    def venues(papers, fields, patient=True):
        if answer["error"]:
            raise answer["error"]
        return [{"venue": "Conference on Learning"}]
    monkeypatch.setattr(checking, "semantic_fields", venues)
    lib._check_new()
    assert lib.rows()["unfinished"] == 1 and lib.rows()["papers"][0]["no_venue"]
    assert lib.catch_up()["unfinished"] == 1
    answer["error"] = None
    assert lib.catch_up() == {"added": [], "left": 0, "unfinished": 0} and lib.doubts(lib.records[0])


def test_what_is_here_already_needs_no_service(scan, services):
    lib = scan()
    key = lib.add("10.1111/a")
    services["error"] = busy()
    assert lib.add_or_wait("https://doi.org/10.1111/A", tags=["heat"]) == key and lib.records[0]["tags"] == ["heat"] and not lib.waiting()


def test_what_can_never_be_added_does_not_wait_for_ever(scan, services, capsys):
    lib = scan()
    services["error"] = busy()
    lib.add_or_wait("10.1111/none")
    lib.add_or_wait("10.1111/b")
    services["error"] = None
    assert lib.add_waiting()["left"] == 0 and len(lib.records) == 1
    assert "10.1111/none waited to be added, but it could not be" in capsys.readouterr().out
    services["error"] = RefusedError("no")
    with pytest.raises(RefusedError):
        lib.add_or_wait("10.1111/a")
    services["error"] = busy()
    lib.add_or_wait("10.1111/a")
    lib.stop_waiting("10.1111/a")
    assert not lib.waiting()


def test_no_network_is_asked_once_for_all(scan, services, monkeypatch):
    lib, asked = scan(), []
    services["error"] = busy()
    for n in range(4):
        lib.add_or_wait(f"10.1111/{n}")

    def add(text, **k):
        asked.append(text)
        raise NetworkError("no network")
    monkeypatch.setattr(lib, "add", add)
    assert lib.add_waiting()["left"] == 4 and asked == ["10.1111/0"]
    monkeypatch.setattr(lib, "add", lambda text, **k: asked.append(text) or (_ for _ in ()).throw(busy()))
    lib.add_waiting()
    assert asked[1:] == ["10.1111/1", "10.1111/2"], "the one that failed goes behind the others"


def test_the_arxiv_number_of_a_hit_is_used_too(scan, monkeypatch, fake_meta):
    lib, asked = scan(), []
    monkeypatch.setattr(adding, "fetch_metadata", lambda ids, info: asked.append(ids) or fake_meta.fetch(ids, info))
    fake_meta.papers["10.1111/a"] = ("Byron", 2020, "A paper")
    lib.add("10.1111/a", arxiv="2001.00001")
    assert (asked[0]["doi"], asked[0]["arxiv"]) == ("10.1111/a", "2001.00001")


# --- where a preprint appeared --------------------------------------------------------------------------------
@pytest.mark.parametrize("found, entry", [
    ({"year": 2017, "venue": "CL", "publicationVenue": {"name": "Conference on Learning", "type": "conference"}, "journal": {"pages": "5998 -- 6008"},
      "externalIds": {"DOI": "10.48550/arXiv.1412.00001"}}, ("conference", "Conference on Learning", "", "5998-6008", 2017, "")),
    ({"year": 2015, "venue": "Conference on Learning", "publicationTypes": ["JournalArticle", "Conference"], "journal": {"name": "arXiv", "volume": "abs/1412.00001"}},
     ("conference", "Conference on Learning", "", "", 2015, "")),
    ({"year": 2016, "journal": {"name": "Heat", "volume": "3", "pages": "7"}, "externalIds": {"DOI": "10.1000/h."}}, ("article", "Heat", "3", "7", 2016, "10.1000/h"))])
def test_the_published_entry(found, entry):
    assert tuple(checking._entry_there(found)[k] for k in ("kind", "journal", "volume", "pages", "year", "doi")) == entry


def test_the_page_gets_it_only_while_it_is_open(scan, monkeypatch):
    lib = scan()
    lib.records.append(new_record(id="a", state="ok", key="Byron2014", title="A method", authors=[ADA], year=2014, arxiv="1412.00001", type="preprint", published=False,
                                  venue_on="2999-01-01", venue_says="cited as a preprint (Semantic Scholar: Conference on Learning)"))
    monkeypatch.setattr(checking, "semantic_fields", lambda papers, fields, patient=True: [{"venue": "Conference on Learning", "year": 2015}])
    lib._check_venues()   # marked by an earlier version, which did not keep the rest
    assert lib.rows()["papers"][0]["appeared"]["year"] == 2015
    lib.accept_details("a")
    assert lib.rows()["papers"][0]["appeared"] is None


# --- books ------------------------------------------------------------------------------------------------------
BOOKS = {"docs": [{"title": "Learning machines", "subtitle": "An introduction", "author_name": ["Jane Doe", "Max Roe"], "first_publish_year": 1998, "publisher": ["A Press", "B Press"]},
                  {"title": "Learning machines without an author"}]}


def test_a_book_by_its_title(web):  # noqa: F811
    web["openlibrary.org"] = BOOKS
    hits = finding.find_papers("Learning machines Doe")
    assert [h["title"] for h in hits] == ["Learning machines: An introduction"]
    book = hits[0]
    assert ([a["family"] for a in book["authors"]], book["year"], book["publisher"], book["type"]) == (["Doe", "Roe"], 1998, "", "book")
    assert "first edition" in book["altered"][0]
    assert finding.find_papers("Heat in crystals") == [], "what the catalogue gives for any word"


def test_the_authors_of_the_edition(web, monkeypatch):  # noqa: F811
    edition = {"authors": [{"name": "Jane Doe"}, {"name": "Max Roe"}]}

    def answer(url, params, patient=False):
        if "crossref" in url:
            return {}
        if params.get("jscmd") == "details":
            return {"ISBN:9780521635035": {"details": edition}}
        return {"ISBN:9780521635035": {"title": "Learning machines", "authors": [{"name": "Jane Doe"}], "publish_date": "2018"}} if params.get("jscmd") else {}
    monkeypatch.setattr(finding, "_json", answer)
    assert [a["family"] for a in finding.book_by_isbn("9780521635035")[0]["authors"]] == ["Doe", "Roe"]
    edition.clear()
    assert [a["family"] for a in finding.book_by_isbn("9780521635035")[0]["authors"]] == ["Doe"]


# --- titles in a reading list ---------------------------------------------------------------------------------
LIST = """# Heat
- Slow heat in a chain of spins
  - the key paper for chapter two

Heat flow in one dimension
# Learning
Now
A line nobody wrote a paper about
2001.00002
"""


def hit(title, doi, family="Byron", **more):
    return {"title": title, "doi": doi, "authors": [{"given": "", "family": family}], "year": 2020, **more}


@pytest.fixture
def found(monkeypatch, fake_meta):
    papers = {"Heat flow in one dimension": [hit("Heat flow in one dimension", "10.1111/1"), hit("Heat flow in one dimension", "10.1111/2", "Curie")],
              "Slow heat in a chain of spins": [hit("Slow heat in a chain of spins", "10.1111/3")]}
    fake_meta.papers.update({h["doi"]: (h["authors"][0]["family"], 2020, h["title"]) for hits in papers.values() for h in hits})
    fake_meta.papers["2001.00002"] = ("Noether", 2020, "By number")
    asked = []
    monkeypatch.setattr(adding, "named_in", lambda line: asked.append(line) or papers.get(line, []))
    return asked


def test_titles_are_looked_up(scan, found):
    lib = scan()
    out = lib.import_preview(LIST)
    items = {i.get("line") or i["url"]: i for i in out["items"]}
    two = items["Heat flow in one dimension"]
    assert len(two["choices"]) == 2 and two["headings"] == ["Heat"] and two["url"] == "https://doi.org/10.1111/1"
    assert items["Slow heat in a chain of spins"]["headings"] == ["Heat"]
    assert out["items"][0]["url"].endswith("2001.00002"), "those with a number first"
    assert [u["text"] for u in out["unused"]] == ["the key paper for chapter two", "Now"]
    assert "A line nobody wrote a paper about" in [h["name"] for h in out["headings"]]
    assert "Heat" in [h["name"] for h in out["headings"]], "it has papers now"
    lib.import_commit([{**i, "include": True, "tags": [], "projects": []} for i in out["items"]])
    assert len(lib.records) == 3
    # again: nothing is asked twice
    known = {"title:" + i["line"]: [c["meta"] for c in i["choices"]] for i in out["items"] if i.get("line")}
    known["title:the key paper for chapter two"] = None
    found.clear()
    again = lib.import_preview(LIST, known)
    assert not found and all(i["existing"] for i in again["items"] if i.get("line")) and next(i for i in again["items"] if len(i.get("choices") or []) == 2)["choices"][1]["existing"] is None


def test_a_heading_that_is_a_paper(scan, found):
    text = "Heat flow in one dimension\n2001.00002"
    lib = scan()
    out = lib.import_preview(text)
    assert [h["name"] for h in out["headings"]] == ["Heat flow in one dimension"] and not found
    out = lib.import_preview(text, titles=["Heat flow in one dimension"])
    assert not out["headings"] and len(out["items"]) == 2


def test_a_title_when_the_services_are_busy(scan, found, monkeypatch):
    monkeypatch.setattr(adding, "named_in", lambda line: (_ for _ in ()).throw(NetworkError("Crossref is busy")))
    out = scan().import_preview("# Heat\nHeat flow in one dimension")
    line = next(u for u in out["unused"] if u["text"].startswith("Heat flow"))
    assert line["failed"] and "Crossref is busy" in line["reason"]


@pytest.mark.parametrize("line, hits, fits", [
    ("Heat flow in one dimension", [hit("Heat flow in one dimension", "1"), hit("Heat flow in two crystals", "2")], ["1"]),
    ("Byron, Heat flow, Phys. Rev. B 3, 7 (2020)", [hit("Quite another title", "1", volume="3"), hit("Another", "2", volume="4"), hit("A third", "3", "Curie", volume="3")], ["1"]),
    ("Read Byron on heat flow in one dimension", [hit("Heat flow in one dimension", "1"), hit("Heat flow in one dimension", "2", "Curie")], ["1", "2"]),
    ("something about heat and flow", [hit("Heat flow in one dimension", "1")], [])])
def test_what_a_line_names(monkeypatch, line, hits, fits):
    monkeypatch.setattr(finding, "find_papers", lambda text, missed: hits)
    got = [h["doi"] for h in finding.named_in(line)]
    assert got == fits or (fits == ["1", "2"] and got == ["1"])


def test_a_later_copy_does_not_hide_the_paper(web):  # noqa: F811
    """Someone registered an old preprint again, many years later."""
    copy = {"DOI": "10.1000/copy", "title": ["Heat Is All You Feel"], "author": [{"given": "Ada", "family": "Byron"}], "type": "posted-content", "issued": {"date-parts": [[2025]]}}
    web["api.crossref.org"] = {"message": {"items": [copy]}}
    web["export.arxiv.org"] = """<feed xmlns='http://www.w3.org/2005/Atom'><entry><id>http://arxiv.org/abs/1706.00001v5</id><title>Heat Is All You Feel</title>
      <published>2017-06-12T00:00:00Z</published><summary>x</summary><author><name>Ada Byron</name></author></entry></feed>"""
    assert [h["year"] for h in finding.named_in("Heat is all you feel")] == [2017, 2025]
    web["export.arxiv.org"] = busy("export.arxiv.org")
    with pytest.raises(NetworkError):
        finding.named_in("Heat is all you feel")
    copy["issued"] = {"date-parts": [[2018]]}
    web["export.arxiv.org"] = web["export.arxiv.org"] if isinstance(web["export.arxiv.org"], str) else "<feed xmlns='http://www.w3.org/2005/Atom'/>"
    assert len(finding.named_in("Heat is all you feel")) == 1


def test_a_line_of_two_words_is_a_topic():
    assert may_be_title("Heat flow in crystals") and not may_be_title("Heat flow") and not may_be_title("To do 2024")
    assert parse_reading_list("Heat flow\n10.1000/a")[0][0]["headings"] == ["Heat flow"]


def test_going_back_and_forward_again_gives_each_paper_its_pdf(library, scan, fake_meta):
    """The backup knows the paper under another entry, whose PDF was another file."""
    blank_pdf(library / "papers" / "one.pdf", keywords="1")
    lib = scan()
    lib.edit_meta(lib.records[0]["id"], {"title": "Heat flow", "doi": "10.1111/a", "authors": [{"given": "Ada", "family": "Byron"}], "year": 2020})
    old = lib.records[0]["id"]
    lib._backup(lib.db_path.read_text(encoding="utf-8"), force=True)
    name = lib.backups()[0]["name"]
    lib.trash_file(old, lib.records[0]["files"][0]["sha1"], "", lib.records[0]["files"][0]["name"])
    lib.forget(old)
    blank_pdf(library / "papers" / "two.pdf", keywords="2")
    lib.scan()
    new = lib.records[0]
    lib.edit_meta(new["id"], {"title": "Heat flow", "doi": "10.1111/a", "authors": [{"given": "Ada", "family": "Byron"}], "year": 2020})
    lib.update(new["id"], {"tags": ["mine"], "notes": "about heat"})
    new, there = new["id"], lib.records[0]["files"][0]["name"]
    assert new != old
    lib.restore_backup(name)
    lib.scan()
    assert [r["id"] for r in lib.shown()] == [old] and lib.read_note(lib.find(old))[0].strip() == "about heat"
    newest = next(b["name"] for b in lib.backups() if b["name"] != name)
    lib.restore_backup(newest)
    lib.scan()
    assert [(r["id"], r["tags"], r["files"][0]["name"]) for r in lib.shown()] == [(new, ["mine"], there)]
    assert lib.read_note(lib.find(new))[0].strip() == "about heat"


def test_going_back_and_forward_again_copies_no_note(library, scan):
    """The key of a paper without PDF was another paper's at the time of the backup."""
    blank_pdf(library / "papers" / "one.pdf", keywords="1")
    lib = scan()
    who = {"authors": [{"given": "Ada", "family": "Byron"}], "year": 2020}
    lib.edit_meta(lib.records[0]["id"], {"title": "Heat flow", **who, "key": "Mine2020"})
    first = lib.records[0]["id"]
    lib._backup(lib.db_path.read_text(encoding="utf-8"), force=True)
    name = lib.backups()[0]["name"]
    lib.edit_meta(first, {"key": "Other2020"})
    second = {**new_record(), "id": "aaaa1111", "key": "Mine2020", "state": "ok", "link_only": True, "title": "By hand", **who}
    lib.records.append(second)
    lib.update("aaaa1111", {"notes": "about the second"})
    lib.restore_backup(name)
    assert [r["id"] for r in lib.records] == [first] and lib.read_note(lib.records[0])[0].strip() == "about the second"
    lib.restore_backup(next(b["name"] for b in lib.backups() if b["name"] != name))
    assert {r["id"]: lib.read_note(r)[0].strip() for r in lib.records} == {first: "", "aaaa1111": "about the second"}


def test_a_paper_whose_key_was_another_papers_stays_with_a_new_key(library, scan, capsys):
    blank_pdf(library / "papers" / "one.pdf", keywords="1")
    lib = scan()
    who = {"authors": [{"given": "Ada", "family": "Byron"}], "year": 2020}
    first = lib.records[0]["id"]
    lib.edit_meta(first, {"title": "Heat flow", **who})
    lib._backup(lib.db_path.read_text(encoding="utf-8"), force=True)
    name, key = lib.backups()[0]["name"], lib.records[0]["key"]
    lib.edit_meta(first, {"key": "Other2020"})
    blank_pdf(library / "papers" / "two.pdf", keywords="2")
    lib.scan()
    second = next(r["id"] for r in lib.records if r["id"] != first)
    lib.edit_meta(second, {"title": "Spin waves in a magnet", **who})
    lib.find(second)["key"] = key
    lib.update(second, {"notes": "about the second", "tags": ["spin"]})
    lib.restore_backup(name)
    lib.scan()
    now = {r["id"]: r for r in lib.records}
    assert set(now) == {first, second} and now[first]["key"] == key and now[second]["key"] not in ("", key)
    assert now[second]["tags"] == ["spin"] and lib.read_note(now[second])[0].strip() == "about the second"
    assert [len(r["files"]) for r in lib.records] == [1, 1] and "was the key of another paper then" in capsys.readouterr().out


def test_keys_that_went_round_leave_no_note_behind(library, scan):
    """Two papers exchanged a key since the backup, and only one of them has notes."""
    for n in "12":
        blank_pdf(library / "papers" / f"{n}.pdf", keywords=n)
    lib = scan()
    one, two = (r["id"] for r in lib.records)
    for rid, title, key in ((one, "Heat flow", "A2020"), (two, "Spin waves in a magnet", "B2020")):
        lib.edit_meta(rid, {"title": title, "authors": [{"given": "Ada", "family": "Byron"}], "year": 2020, "key": key})
    lib.update(one, {"notes": "about heat"})
    lib._backup(lib.db_path.read_text(encoding="utf-8"), force=True)
    name = lib.backups()[0]["name"]
    for r in lib.records:
        r["key"] = {"A2020": "C2020", "B2020": "A2020"}[r["key"]]
    (lib.notes_dir / "A2020.md").rename(lib.notes_dir / "C2020.md")
    lib.save()
    for back in (name, None):
        lib.restore_backup(back or next(b["name"] for b in lib.backups() if b["name"] != name))
        assert [lib.read_note(lib.find(rid))[0].strip() for rid in (one, two)] == ["about heat", ""]
        assert len(list(lib.notes_dir.glob("*.md"))) == 1
