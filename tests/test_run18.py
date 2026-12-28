"""What the tenth round found: a library.json that is missing or damaged, what going back to a backup tells,
an answer of half the services, books from a catalogue, and .bib files imported again."""
import datetime as dt
import json
import os

import pytest

from helpers import blank_pdf
from litlib import cli
from litlib.firststart import offer_backup
from litlib.library import Library, database
from litlib.library.bibimport import _same_journal
from litlib.names import better_spelled


@pytest.fixture
def lib(library, scan, fake_meta):
    """One paper with a key of its own, a topic and notes, all in a backup."""
    fake_meta.papers["10.1000/one"] = ("Kitaev", 2003, "Anyons")
    blank_pdf(library / "papers" / "one.pdf", "10.1000/one")
    lib = scan()
    rid = lib.records[0]["id"]
    lib.edit_meta(rid, {"key": "MyKey"})
    lib.update(rid, {"tags": ["anyons"], "notes": "mine"})
    lib._backup(lib.db_path.read_text(encoding="utf-8"), force=True)
    return lib


def test_a_missing_library_json(lib, library, capsys):
    """It was made anew from the PDFs, in silence: other keys, no topics, notes that nobody showed."""
    before = sorted(p.name for p in (library / "papers").iterdir())
    os.remove(lib.db_path)
    again = Library(lib.root, lib.tools)
    again.scan()
    rec = again.records[0]
    assert (rec["key"], rec["tags"], again.read_note(rec)[0].strip()) == ("MyKey", ["anyons"], "mine")
    assert "library.json was missing" in capsys.readouterr().out and lib.db_path.exists()
    assert sorted(p.name for p in (library / "papers").iterdir()) == before
    again.scan()
    assert "was missing" not in capsys.readouterr().out, "told once"


def test_a_damaged_library_json(lib, monkeypatch, capsys):
    good = lib.backups()[0]["name"]
    (lib.backup_dir / "library_20990101-000000.json").write_text('{"papers": [', encoding="utf-8")   # damaged too
    lib.db_path.write_text('{"papers": [{', encoding="utf-8")
    with pytest.raises(SystemExit, match=good):
        Library(lib.root, lib.tools)
    offer_backup(lib.db_path, lib.backup_dir)   # nobody to ask: as it was
    assert lib.db_path.exists()
    monkeypatch.setattr("litlib.firststart.ask_yes", lambda *a, **k: True)
    offer_backup(lib.db_path, lib.backup_dir)
    assert (lib.tools / "damaged-library.json").read_text(encoding="utf-8") == '{"papers": [{'
    assert Library(lib.root, lib.tools).records[0]["key"] == "MyKey" and "is damaged" in capsys.readouterr().out


def test_the_program_offers_the_backup(lib, monkeypatch):
    lib.db_path.write_text("", encoding="utf-8")
    assert cli.main([str(lib.root), "--yes", "--offline"]) in (0, None)
    assert json.loads(lib.db_path.read_text(encoding="utf-8"))["papers"][0]["key"] == "MyKey"


def test_what_a_backup_differs_in(lib, library, fake_meta):
    b = lib.backups()[0]
    assert (b["papers"], b["gone"], b["newer"], b["changed"]) == (1, 0, 0, 0)
    lib.update(lib.records[0]["id"], {"tags": ["other"]})
    fake_meta.papers["10.1000/two"] = ("Toner", 1995, "Flocks")
    lib.add("10.1000/two", pdf=False)
    b = lib.backups()[0]
    assert (b["gone"], b["newer"], b["changed"]) == (0, 1, 1)


def test_going_back_tells_what_leaves_the_list(lib, fake_meta, capsys):
    fake_meta.papers["10.1000/two"] = ("Toner", 1995, "Flocks")
    lib.add("10.1000/two", pdf=False)
    lib.update(lib.records[1]["id"], {"notes": "birds"})
    lib.trash_file(lib.records[0]["id"], *(lib.records[0]["files"][0][k] for k in ("sha1", "folder", "name")))
    lib.scan()
    capsys.readouterr()
    here = {b["name"] for b in lib.backups()}
    lib.restore_backup(max(here))
    said = capsys.readouterr().out
    assert "no longer in the list: Toner1995" in said and "MyKey are in the trash" in said
    lib.restore_backup([b["name"] for b in lib.backups() if b["name"] not in here][-1])
    assert lib.read_note(next(r for r in lib.records if r["key"] == "Toner1995"))[0].strip() == "birds"


def test_going_back_keeps_the_names_of_pdfs(lib, library):
    """The key of then was another one: the next start renamed the PDF."""
    rec = lib.records[0]
    name = lib.backups()[0]["name"]
    lib.edit_meta(rec["id"], {"key": "Another"})
    lib.db["renaming"] = "keep_mine"
    lib.scan()
    before = sorted(p.name for p in (library / "papers").iterdir())
    lib.restore_backup(name)
    lib.scan()
    assert lib.records[0]["key"] == "MyKey" and sorted(p.name for p in (library / "papers").iterdir()) == before


def test_notes_of_a_paper_that_the_backup_has_under_another_entry(lib):
    name, rec = lib.backups()[0]["name"], lib.records[0]
    lib.db["papers"][0] = {**rec, "id": "other", "key": "Newer"}   # deleted and found again since
    lib.update("other", {"notes": "written since"})
    lib.restore_backup(name)
    assert [r["key"] for r in lib.records] == ["MyKey"]
    text = lib.read_note(lib.records[0])[0]
    assert "mine" in text and "written since" in text


def test_half_an_answer_changes_nothing(lib, fake_meta, monkeypatch):
    """With Crossref busy, a journal article became a preprint."""
    whole = fake_meta.fetch
    monkeypatch.setattr("litlib.library.adding.fetch_metadata", lambda ids, info: {**whole(ids, info), "journal": "", "published": False, "partial": True})
    rec = lib.records[0]
    was = dict(rec)
    with pytest.raises(ValueError, match="nothing was changed"):
        lib.reidentify(rec["id"], "10.1000/one", "")
    assert rec == was


def test_a_book_taken_from_a_catalogue_is_marked(scan):
    lib = scan()
    fields = {"kind": "book", "title": "Deep Learning", "authors": [{"given": "Ian", "family": "Goodfellow"}], "year": 2017, "unsure": ["year, which is from a catalogue"]}
    rec = lib.find(lib.new_entry(fields)["id"])
    assert lib.doubts(rec) == ["year, which is from a catalogue"]
    lib.edit_meta(rec["id"], {"year": "2016"})
    assert lib.doubts(rec) == [], "you have compared"


def test_importing_again_keeps_the_mark(scan, fake_meta, monkeypatch):
    lib = scan()
    fake_meta.papers["10.1000/other"] = ("Mnih", 2015, "Human level control")
    text = "@article{a, title={Mastering the game of Go}, author={Silver, David}, journal={Nature}, year={2016}, doi={10.1000/other}}"
    for _ in range(2):
        lib.bib_import(text, {"own_keys": True})
        lib.complete_import()
        assert any("belongs to" in d for d in lib.doubts(lib.records[0]))


def test_capitals_and_accents_that_a_register_lost():
    def spelled(*pairs):
        return [a["family"] for a in better_spelled([{"family": a} for a, _ in pairs], [{"family": b} for _, b in pairs])]
    assert spelled(("Lecun", "LeCun"), ("Garcia", "García"), ("LeCun", "Lecun"), ("Bottou", "BOTTOU"), ("Smith", "Jones")) == \
        ["LeCun", "García", "LeCun", "Bottou", "Smith"]


def test_one_conference_under_two_names():
    same = lambda a, b: _same_journal({"journal": a}, {"journal": b})  # noqa: E731
    assert same("2016 IEEE Conference on Computer Vision and Pattern Recognition (CVPR)", "Proceedings of the IEEE conference on computer vision and pattern recognition")
    assert not same("International Conference on Machine Learning", "Conference on Computer Vision and Pattern Recognition")


def test_which_backups_are_kept(monkeypatch):
    """The newest 30, one a day for a month and one a month for a year, always the last of its day or month."""
    start = dt.datetime(2025, 1, 1)
    names = [f"library_{start + dt.timedelta(hours=6 * n):%Y%m%d-%H%M%S}.json" for n in range(4 * 730)]   # two years, four a day
    kept = []
    for name in names:
        kept.append(name)
        for old in database.too_old(kept):
            kept.remove(old)
    assert set(names[-30:]) <= set(kept)
    assert {n[8:16] for n in names[-4 * 30:]} <= {n[8:16] for n in kept} and len(kept) <= 30 + 30 + 12
    assert len({n[8:14] for n in kept}) == 12 and all(n.endswith("-180000.json") for n in kept if n not in names[-30:])
    assert database.too_old(["my own.json", "library_old.json"]) == []
    monkeypatch.setattr(database, "KEEP_DAILY", 0)
    monkeypatch.setattr(database, "KEEP_MONTHLY", 0)
    assert sorted(set(names) - set(database.too_old(names))) == names[-30:]
