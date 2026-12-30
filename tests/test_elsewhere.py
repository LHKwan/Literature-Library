"""library.json changed on another computer while the app is open: the app goes on with it and says so."""
import json
import shutil
import threading

import pytest

import build_library as b
from litlib.library import elsewhere
from litlib.library.elsewhere import last_save, made_from, next_save
from litlib.server import AppServer


def opened(root):
    b.State.offline = b.State.offline_requested = True
    lib = b.Library(root, root / "library_tools")
    lib.scan()
    return lib


@pytest.fixture
def two(demo_library, tmp_path):
    """The same library open on two computers: ``(here, there)``."""
    opened(demo_library).save()
    shutil.copytree(demo_library, tmp_path / "there")
    return opened(demo_library), opened(tmp_path / "there")


def bring(source, target):
    """What OneDrive does: the newer file, in place of the older."""
    shutil.copy2(source.db_path, target.db_path)


def beside(lib):
    return sorted(p.name for p in lib.tools.glob("library*.json") if p != lib.db_path)


def stored(lib, rid):
    return next(r for r in json.loads(lib.db_path.read_text(encoding="utf-8"))["papers"] if r["id"] == rid)


# --- which version was made from which ------------------------------------------------------
def test_the_chain_of_savings():
    first = next_save("", "aa", "")
    assert first == "aa:1" and next_save(first, "aa", "x") == "aa:2"
    there = next_save("aa:2", "bb", "x")
    assert there == "aa:2 bb:1" and made_from(there, "aa:2") and made_from(there, "aa:1")
    back = next_save(there, "aa", "x")
    assert back == "bb:1 aa:3" and made_from(back, last_save(there, "x"))
    assert not made_from(there, last_save(back, "x")), "the other computer has not seen the third saving"
    assert not made_from("aa:2 cc:1", "bb:1") and not made_from("", "aa:1")
    assert len(next_save(" ".join(f"r{n}:1" for n in range(500)), "aa", "x").split()) == elsewhere.RUNS_KEPT


def test_a_library_of_an_earlier_version_of_the_program():
    before = last_save("", "the file")
    assert made_from(next_save("", "aa", "the file"), before)
    assert not made_from(next_save("", "aa", "another file"), before)


# --- the library ----------------------------------------------------------------------------
def test_changes_of_the_other_computer_come_in(two):
    here, there = two
    rid, key = here.records[0]["id"], here.records[0]["key"]
    there.update(rid, {"tags": ["from-there"], "summary": "Theirs"})
    bring(there, here)
    assert here.changed_elsewhere() and here.follow() and not here.changed_elsewhere()
    assert here.find(rid)["tags"] == ["from-there"]
    assert f"Changed: {key} (summary, topics)" in here.arrived[0] and here.rows()["arrived"] == here.arrived
    assert not beside(here) and not here.questions(), "it was made from the version here: nothing is lost, nothing to ask"
    here.seen_arrived(1)
    assert not here.arrived


def test_taking_turns_with_both_open(two):
    here, there = two
    one, two_ = (r["id"] for r in here.records[:2])
    for n in range(4):
        here.update(one, {"tags": [f"here-{n}"]})
        bring(here, there)
        assert there.follow()
        there.update(two_, {"tags": [f"there-{n}"]})
        bring(there, here)
        assert here.follow()
    for lib in two:
        assert lib.find(one)["tags"] == ["here-3"] and lib.find(two_)["tags"] == ["there-3"] and not beside(lib)


def test_both_changed_something_before_they_met(two):
    here, there = two
    one, other = (r["id"] for r in here.records[:2])
    here.update(one, {"tags": ["only-here"]})
    there.update(other, {"tags": ["only-there"]})
    bring(there, here)
    assert here.follow()
    kept = beside(here)
    assert len(kept) == 1 and kept[0].startswith("library-from-this-computer-")
    assert "only-here" in (here.tools / kept[0]).read_text(encoding="utf-8"), "what was done here is kept"
    assert kept[0] in here.arrived[0] and [q["kind"] for q in here.questions()] == ["database"]
    # no version is written back, else two open apps would replace each other's for ever
    assert here.db_path.read_bytes() == there.db_path.read_bytes()
    # what is saved here now is made from the version of the other computer, not from the one put aside
    here.update(one, {"tags": ["here-again"]})
    bring(here, there)
    assert there.follow() and not beside(there)


def test_an_older_version_comes_back(two):
    here, _ = two
    rid, old = here.records[0]["id"], here.db_path.read_bytes()
    here.update(rid, {"tags": ["newer"]})
    here.db_path.write_bytes(old)
    assert here.follow() and here.find(rid)["tags"] != ["newer"]
    assert "newer" in (here.tools / beside(here)[0]).read_text(encoding="utf-8")
    here.update(rid, {"tags": ["again"]})
    assert not made_from(here._saves, last_save(json.loads((here.tools / beside(here)[0]).read_text(encoding="utf-8"))["saves"], ""))


def test_the_same_version_is_not_kept_twice(two):
    here, there = two
    here.update(here.records[0]["id"], {"tags": ["only-here"]})
    there.update(here.records[1]["id"], {"tags": ["only-there"]})
    shutil.copy2(here.db_path, here.tools / "library-LAPTOP.json")   # OneDrive kept it already
    bring(there, here)
    assert here.follow() and beside(here) == ["library-LAPTOP.json"]


def test_a_hand_edit_is_taken_over(two):
    here, _ = two
    here.update(here.records[0]["id"], {"tags": ["x"]})
    db = json.loads(here.db_path.read_text(encoding="utf-8"))
    db["papers"][0]["title"] = "By hand"
    here.db_path.write_text(json.dumps(db), encoding="utf-8")
    assert here.follow() and here.records[0]["title"] == "By hand" and not beside(here)
    assert "(details)" in here.arrived[0]


def test_new_deleted_and_settings_are_named(two):
    here, there = two
    gone = there.records[0]["key"]
    there.records.pop(0)
    there.records.append({**there.records[0], "id": "new1", "key": "New2026", "files": []})
    there.set_macros("\\newcommand{\\Hil}{\\mathcal{H}}")
    bring(there, here)
    assert here.follow()
    assert "New: New2026; " in here.arrived[0] and f"no longer there: {gone}" in here.arrived[0] and "settings of the library" in here.arrived[0]


def test_only_the_time_is_new(two):
    here, _ = two
    here.db_path.touch()
    before = here.db
    assert not here.follow() and here.db is before and not here.arrived and not here.changed_elsewhere()


def test_nothing_that_the_page_shows(two):
    here, there = two
    there.records[0]["notices_on"] = "2026-12-30"
    there.save()
    bring(there, here)
    assert here.follow() and not here.arrived and here.records[0]["notices_on"] == "2026-12-30"


def test_a_file_that_is_still_arriving(two, monkeypatch, capsys):
    here, there = two
    rid = here.records[0]["id"]
    there.update(rid, {"tags": ["from-there"]})
    whole = there.db_path.read_bytes()
    here.db_path.write_bytes(whole[:len(whole) // 2])
    before = here.db
    assert not here.follow() and here.db is before and "cannot be taken over" not in capsys.readouterr().out
    monkeypatch.setattr(elsewhere, "UNREADABLE_FOR", 0)
    assert not here.follow() and not here.follow()
    assert capsys.readouterr().out.count("cannot be taken over") == 1, "told once"
    here.db_path.write_bytes(whole)
    assert here.follow() and here.find(rid)["tags"] == ["from-there"]


def test_changes_not_written_yet_are_not_given_up(two, monkeypatch):
    here, there = two
    one, other = (r["id"] for r in here.records[:2])
    with monkeypatch.context() as m:
        def held(*args, **kwargs):
            raise PermissionError(13, "held by another program")
        m.setattr("litlib.library.database.save_text", held)
        with pytest.raises(OSError):
            here.update(one, {"tags": ["only-in-the-app"]})
    there.update(other, {"tags": ["only-there"]})
    bring(there, here)
    assert not here.changed_elsewhere() and not here.follow()
    assert here.save_again() == ""
    assert stored(here, one)["tags"] == ["only-in-the-app"]
    assert "only-there" in (here.tools / beside(here)[0]).read_text(encoding="utf-8")


def test_a_version_that_cannot_be_put_aside_stays_in_the_app(two, monkeypatch):
    here, there = two
    here.update(here.records[0]["id"], {"tags": ["only-here"]})
    there.update(here.records[1]["id"], {"tags": ["only-there"]})
    bring(there, here)

    def full(*args, **kwargs):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(elsewhere, "save_text", full)
    assert not here.follow() and here.records[0]["tags"] == ["only-here"]


def test_going_back_to_a_backup_goes_on_with_the_chain(two):
    here, there = two
    rid = here.records[0]["id"]
    name = here._backup(here.db_path.read_text(encoding="utf-8"), force=True)
    here.update(rid, {"tags": ["later"]})
    bring(here, there)
    assert there.follow()
    here.restore_backup(name)
    bring(here, there)
    assert there.follow() and there.find(rid)["tags"] == here.find(rid)["tags"] != ["later"] and not beside(there)


def test_saving_without_a_change_writes_nothing(two):
    here, _ = two
    before = here.db_path.read_bytes()
    here.save()
    assert here.db_path.read_bytes() == before


def test_what_a_click_would_replace(two):
    here, there = two
    rid, other, key = here.records[0]["id"], here.records[1]["id"], here.records[0]["key"]
    seen = here.seen()
    there.update(rid, {"tags": ["from-there"]})
    bring(there, here)
    here.follow()
    assert here.clash(seen, [rid], ["tags"]) == f"{key} (topics)" and here.clash(seen, [rid]) == f"{key} (topics)"
    assert not here.clash(seen, [rid], ["starred"]) and not here.clash(seen, [other], ["tags"])
    assert not here.clash(here.seen(), [rid], ["tags"]) and not here.clash(None, [rid], ["tags"]) and not here.clash("other:0", [rid], ["tags"])


# --- the app --------------------------------------------------------------------------------
def test_not_while_a_task_runs(two):
    here, there = two
    rid = here.records[0]["id"]
    server = AppServer(0, here)
    try:
        there.update(rid, {"tags": ["from-there"]})
        bring(there, here)
        go, began = threading.Event(), threading.Event()
        here.db_path.touch()
        server.jobs.before = None
        server.jobs.start("a task", lambda: (began.set(), go.wait(10)))
        assert began.wait(10)
        server.look_outside()
        assert here.find(rid)["tags"] != ["from-there"], "the task works on the entries of before"
        go.set()
        while server.jobs.busy():
            pass
        server.look_outside()
        assert here.find(rid)["tags"] == ["from-there"]
    finally:
        server.server_close()


def test_a_task_begins_with_the_newest_version(two):
    here, there = two
    rid, done = here.records[0]["id"], threading.Event()
    server = AppServer(0, here)
    try:
        there.update(rid, {"tags": ["from-there"]})
        bring(there, here)
        tags = []
        server.jobs.start("a task", lambda: (tags.extend(here.find(rid)["tags"]), done.set()))
        assert done.wait(10) and tags == ["from-there"]
    finally:
        server.server_close()
