"""The app's web server: security checks, the API, background tasks and its lifetime.

Each test starts ``build_library.py --serve`` on a copy of examples/demo.
"""
import json
import socket
import time
import urllib.error
import urllib.parse
import urllib.request

import pytest


def get(url, app=None):
    """Status code of a plain GET (no token), with the cookie of ``app``."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"Cookie": app.cookie} if app else {}), timeout=10) as r:
            return r.status
    except urllib.error.HTTPError as err:
        return err.code


def papers(app):
    return {p["key"]: p for p in app.call("/api/library")[1]["papers"]}


@pytest.fixture
def app(demo_library, start_app):
    return start_app(demo_library)


def test_token_and_host_are_checked(app):
    assert app.call("/api/library")[0] == 200
    assert app.call("/api/library", token="wrong")[0] == 403
    assert app.call("/api/library", host=f"evil.com:{app.port}")[0] == 403
    assert app.call("/api/update", {"id": "x", "fields": {}}, token="wrong")[0] == 403


@pytest.mark.parametrize("path", ["/papers/../library_tools/library.json",
                                  "/papers/%2e%2e/library_tools/library.json",
                                  "/library_tools/library.json",
                                  "/library_tools/build_library.py",
                                  "/pdfjs/../build_library.py",
                                  "/mathjax/../build_library.py",
                                  "/mathjax/%2e%2e/library.json"])
def test_only_pdfs_and_previews_are_served(app, path):
    assert get(app.base + path, app) == 404


def test_pdf_and_preview_served(app):
    rec = papers(app)["Example2024"]
    f = rec["files"][0]
    url = f"{app.base}/papers/{urllib.parse.quote(f['folder'])}/{urllib.parse.quote(f['name'])}"
    assert get(url, app) == 200
    assert get(f"{app.base}/library_tools/cache/previews-hd/{f['sha1']}.png", app) == 200


def test_update_fields(app):
    rid = papers(app)["Example2024"]["id"]
    status, out = app.call("/api/update", {"id": rid, "fields": {
        "tags": ["thermalization", " phase-space ", "thermalization", ""], "starred": True,
        "reading_status": "next", "notes": "Key point: $D \\propto J$", "projects": ["extra"]}})
    assert status == 200 and out["ok"]
    rec = papers(app)["Example2024"]
    assert rec["tags"] == ["thermalization", "phase-space"]
    assert rec["starred"] and rec["reading_status"] == "next" and "extra" in rec["projects"]
    assert rec["notes"].startswith("Key point")
    assert (app.root / "notes" / "Example2024.md").read_text(encoding="utf-8").count("Key point") == 1


@pytest.mark.parametrize("body, code", [
    ({"fields": {"reading_status": "bogus"}}, 400),
    ({"fields": {"files": []}}, 400),
    ({"id": "nope", "fields": {"starred": True}}, 400),
])
def test_bad_updates_refused(app, body, code):
    body = {"id": papers(app)["Example2024"]["id"], **body}
    status, out = app.call("/api/update", body)
    assert status == code and "error" in out


def test_malformed_request_refused(app):
    assert app.call("/api/update", "not a dict")[0] == 400
    assert app.call("/api/update", raw=b"{broken")[0] == 400


def test_own_summary_and_reset(app):
    rid = papers(app)["Example2024"]["id"]
    app.call("/api/update", {"id": rid, "fields": {"summary": "My own summary."}})
    rec = papers(app)["Example2024"]
    assert rec["summary"] == "My own summary." and not rec["summary_auto"]
    app.call("/api/update", {"id": rid, "fields": {"summary": ""}})
    rec = papers(app)["Example2024"]
    assert rec["summary_auto"] and rec["summary"]


def test_note_versions_detect_conflicts(app):
    rid = papers(app)["Example2024b"]["id"]
    app.call("/api/update", {"id": rid, "fields": {"notes": "first"}})
    note = app.call("/api/note?id=" + rid)[1]
    assert note["body"] == "first" and note["version"]
    path = app.root / "notes" / "Example2024b.md"
    time.sleep(1.1)
    path.write_text(path.read_text(encoding="utf-8").replace("first", "edited elsewhere"),
                    encoding="utf-8")
    status, out = app.call("/api/update", {"id": rid, "fields": {
        "notes": "from the page", "notes_version": note["version"]}})
    assert status == 409 and out.get("conflict"), out
    assert "edited elsewhere" in path.read_text(encoding="utf-8"), "nothing overwritten"


def test_fulltext_search(app):
    keys = {p["id"]: k for k, p in papers(app).items()}
    hits = app.call("/api/search?q=" + urllib.parse.quote("tensor network"))[1]
    assert "Dummy2025" in {keys[i] for i in hits}
    assert not app.call("/api/search?q=")[1]


def test_trash_restore_and_forget(app):
    rec = papers(app)["Mock2022"]
    f = rec["files"][0]
    assert app.call("/api/trash", {"id": rec["id"], "sha1": f["sha1"], "folder": f["folder"]})[0] == 200
    lib = app.call("/api/library")[1]
    gone = next(p for p in lib["papers"] if p["id"] == rec["id"])
    assert gone["state"] == "missing" and not gone["files"] and len(lib["trash"]) == 1
    assert app.call("/api/trash", {"id": rec["id"], "sha1": f["sha1"],
                                   "folder": f["folder"]})[0] == 400, "already gone"
    tfile = lib["trash"][0]["file"]
    assert app.call("/api/restore", {"file": tfile})[0] == 200
    back = papers(app)["Mock2022"]
    assert back["state"] == "ok" and back["files"][0]["name"] == f["name"]
    assert app.call("/api/restore", {"file": tfile})[0] == 400, "restore twice refused"
    assert app.call("/api/forget", {"id": rec["id"]})[0] == 400, "forget refused while PDF exists"
    assert app.call("/api/purge", {"file": "../../library_tools/library.json"})[0] == 400


def test_rescan_job_and_busy(app):
    status, j1 = app.call("/api/job", {"type": "rescan"})
    assert status == 200
    status2, j2 = app.call("/api/job", {"type": "rescan"})
    assert status2 in (200, 409), j2  # 409 if the first is still running
    assert app.wait_job(j1["job"])["state"] == "done"
    assert app.call("/api/job", {"type": "x"})[0] == 400


def test_note_file_link(app):
    rid = papers(app)["Example2024"]["id"]
    assert "error" in app.call("/api/note_file", {"id": ""})[1]
    out = app.call("/api/note_file", {"id": rid})[1]
    assert out["rel"] == "notes/Example2024.md"
    # a link for VS Code only where it is installed (else the page says where the file is)
    assert out["vscode"] == "" or (out["vscode"].startswith("vscode://file/")
                                   and out["vscode"].endswith("notes/Example2024.md"))
    assert (app.root / "notes" / "Example2024.md").exists()


def test_vscode_found(monkeypatch, tmp_path):
    from litlib import server
    monkeypatch.setattr(server.shutil, "which", lambda name: None)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("ProgramFiles", str(tmp_path))
    monkeypatch.setattr(server.Path, "home", staticmethod(lambda: tmp_path))
    real = server.Path.exists
    monkeypatch.setattr(server.Path, "exists", lambda p: str(p).startswith(str(tmp_path)) and real(p))
    assert not server.vscode_installed()
    exe = tmp_path / "Programs" / "Microsoft VS Code" / "Code.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    assert server.vscode_installed()
    monkeypatch.setattr(server.shutil, "which", lambda name: "/usr/bin/code")
    assert server.vscode_installed()


def test_quit(app):
    assert app.call("/api/quit", {})[0] == 200
    assert app.wait_exit(15) is not None


# --- lifetime (slow: each waits for the 20 s grace period) ----------------------------
def alive(app, page):
    return app.call(f"/api/alive?page={page}")[0]


@pytest.mark.slow
def test_closing_the_only_page_stops_the_app(app):
    alive(app, "p1")
    app.call("/api/bye", {"page": "p1"})
    t = app.wait_exit(45)
    assert t is not None and 15 <= t <= 40, t
    assert app.proc.returncode == 0


@pytest.mark.slow
def test_reload_keeps_the_app_running(app):
    alive(app, "p1")
    app.call("/api/bye", {"page": "p1"})  # a reload says goodbye ...
    alive(app, "p2")                       # ... and the new page reports at once
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        alive(app, "p2")
        time.sleep(5)
    assert app.up()


@pytest.mark.slow
def test_closing_one_of_two_pages_keeps_it_running(app):
    alive(app, "a")
    alive(app, "b")
    app.call("/api/bye", {"page": "b"})
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        alive(app, "a")
        time.sleep(5)
    assert app.up()
    app.call("/api/bye", {"page": "a"})
    assert app.wait_exit(45) is not None


def test_library_name(app):
    status, out = app.call("/api/set_title", {"title": "  My   reading list  "})
    assert status == 200 and out["title"] == "My reading list"
    assert json.loads((app.root / "library_tools" / "library.json").read_text(encoding="utf-8"))["title"] \
        == "My reading list"
    assert "<title>My reading list</title>" in (app.root / "library.html").read_text(encoding="utf-8")
    status, out = app.call("/api/set_title", {"title": "x" * 200})
    assert len(out["title"]) == 80
    # empty: back to the folder's name
    status, out = app.call("/api/set_title", {"title": ""})
    assert out["title"] == (app.root.name.strip("_ .") or "Literature")


def test_ai_settings_need_the_token_and_never_return_a_key(app):
    status, _ = app.call("/api/ai", {"gemini_key": "AIza-stolen-1234"}, token="wrong")
    assert status in (401, 403)
    status, out = app.call("/api/ai", {"gemini_key": "AIza-mine-123456", "provider": "gemini"})
    assert status == 200 and "AIza-mine" not in json.dumps(out) and out["ai"]["gemini"]["end"] == "3456"
    assert "AIza-mine" not in json.dumps(app.call("/api/library")[1])
    assert app.call("/api/ai", {"provider": "chatgpt"})[0] == 400


def test_many_connections_at_once_wait_their_turn():
    """A page opens more connections at once than Python's default queue of 5 holds."""
    from litlib.server import AppServer
    server, waiting = AppServer(0, None), []   # never accepts: a computer too busy to answer yet
    try:
        for _ in range(30):
            waiting.append(socket.create_connection(server.server_address, timeout=3))
    finally:
        for s in waiting:
            s.close()
        server.server_close()
    assert len(waiting) == 30


def test_a_refused_upload_still_gets_its_answer(app):
    """The body is read before the connection closes; otherwise Windows breaks it off (error 10053)."""
    for _ in range(5):
        status, _ = app.call("/api/ai", {"gemini_key": "x" * 3_000_000}, token="wrong")
        assert status == 403
