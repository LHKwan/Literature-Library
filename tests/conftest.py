"""pytest fixtures shared by all tests.

Run from the repository folder::

    python -m pytest tests            # fast tests (a few seconds)
    python -m pytest tests -m slow    # also the slow ones (app lifetime)

Every test works in its own temporary folder; the real library is never touched.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "library_tools"
DEMO = REPO / "examples" / "demo"
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_library as b  # noqa: E402
from helpers import FakeMetadata, read_saved  # noqa: E402
from litlib import citations, finding  # noqa: E402
from litlib.library import adding, checking, notices, scanning  # noqa: E402


def nothing_free(rec):
    """In the place of ``free_pdf``: no journal or archive is asked for real."""
    raise ValueError("No free PDF of this paper is known.")


@pytest.fixture(autouse=True)
def _isolated(monkeypatch, tmp_path):
    """Keep tests independent: no API key, no shared module state, offline by default, and
    the user's AI settings (``litlib.aiconfig``) in a scratch folder, never the real ones."""
    monkeypatch.setenv("LITLIB_CONFIG_DIR", str(tmp_path / "user-config"))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)
    monkeypatch.setattr(b.State, "offline", False, raising=False)
    monkeypatch.setattr(b.State, "offline_requested", False, raising=False)
    monkeypatch.setattr(notices, "crossref_notices", lambda dois: {})  # errata: never asked for real
    monkeypatch.setattr(notices, "aps_newer", lambda since: [])
    monkeypatch.setattr(scanning, "identify_more", lambda path, info, ids: None)
    monkeypatch.setattr(adding, "free_pdf", nothing_free)
    for module in (checking, citations):   # INSPIRE knows none of the papers
        monkeypatch.setattr(module, "inspire_records", lambda papers, patient=True: [{} for _ in papers])
    monkeypatch.setattr(checking, "printed_year", lambda code: 0)
    monkeypatch.setattr(checking, "semantic_fields", lambda papers, fields, patient=True: [None for _ in papers])
    monkeypatch.setattr(finding, "people_of_book", lambda code: ([], False))


@pytest.fixture
def library(tmp_path):
    """An empty library folder with ``library_tools/`` and ``papers/``."""
    root = tmp_path / "Library"
    (root / "library_tools").mkdir(parents=True)
    (root / "papers").mkdir()
    return root


@pytest.fixture
def fake_meta(monkeypatch):
    """Replace arXiv/Crossref by a dictionary; returns the `FakeMetadata` to fill in."""
    fake = FakeMetadata({})
    # Each module of the program imports these functions by name: replace them everywhere.
    for name, module in list(sys.modules.items()):
        if name == "build_library" or name.startswith("litlib"):
            for func, repl in (("fetch_metadata", fake.fetch), ("find_ids", fake.find_ids)):
                if hasattr(module, func):
                    monkeypatch.setattr(module, func, repl)
    return fake


@pytest.fixture
def scan(library):
    """Function that opens the library afresh and rescans it, like a new app start."""
    def _scan():
        lib = b.Library(library, library / "library_tools")
        lib.scan()
        return lib
    return _scan


@pytest.fixture
def demo_library(tmp_path):
    """A copy of examples/demo (six fictional papers, identified offline)."""
    root = tmp_path / "demo"
    shutil.copytree(DEMO, root, ignore=shutil.ignore_patterns("cache", "backups", "trash",
                                                              ".app_port", ".last_port"))
    return root


@pytest.fixture
def fake_anthropic():
    """A local stand-in for api.anthropic.com.

    Yields
    ------
    tuple
        (base URL, list of requests seen as (path, headers, body), mode dict whose
        ``"code"`` chooses the answer: 200, 401 or 400).
    """
    seen, mode = [], {"code": 200}

    class Fake(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):  # noqa: N802
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append((self.path, {k.lower(): v for k, v in self.headers.items()}, body))
            if mode["code"] == 200:
                out = {"content": [{"type": "text", "text":
                                    f"Summary number {len(seen)}: the paper studies $H$."}]}
            else:
                msg = {401: "invalid x-api-key",
                       400: "Your credit balance is too low to access the Anthropic API."}
                out = {"type": "error", "error": {"type": "x", "message": msg.get(mode["code"], "error")}}
            data = json.dumps(out).encode()
            self.send_response(mode["code"])
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}", seen, mode
    srv.shutdown()


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class App:
    """A running ``build_library.py --serve`` process and helpers to call its API."""

    def __init__(self, root, env=None):
        self.root = Path(root)
        self.log = self.root.parent / f"app-{os.getpid()}-{time.monotonic_ns()}.log"
        port = _free_port()
        # the page opens once the scan is done, however slow the computer
        env = {"LITLIB_START_WAIT": "60", **(env or os.environ)}
        self.proc = subprocess.Popen(
            [sys.executable, str(TOOLS / "build_library.py"), str(self.root), "--serve",
             "--no-browser", "--offline", "--port", str(port)],
            stdout=open(self.log, "w"), stderr=subprocess.STDOUT, env=env)
        marker = self.root / "library_tools" / ".app_port"
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            if marker.exists() and marker.read_text().strip():
                self.port = int(marker.read_text())
                if self.up():
                    break
            if self.proc.poll() is not None:
                raise RuntimeError("app did not start:\n" + self.log.read_text())
            time.sleep(0.2)
        else:
            self.stop()
            raise RuntimeError("app did not start in 60 s:\n" + self.log.read_text())
        self.base = f"http://127.0.0.1:{self.port}"
        self.link = re.findall(r"http://127\.0\.0\.1:\d+/\?key=\S+", self.log.read_text())[-1]   # as the terminal shows it
        self.cookie = f"library_{self.port}=" + self.link.partition("key=")[2]
        page = self.get("/").decode("utf-8")
        cfg = re.search(r'<script id="cfg" type="application/json">(.*?)</script>', page, re.S)
        self.token = json.loads(cfg.group(1))["token"]

    def get(self, path):
        """Body of a page or file, asked for as the browser does (with its cookie)."""
        req = urllib.request.Request(self.base + path, headers={"Cookie": self.cookie})
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.read()

    def up(self):
        """True if the app answers /ping."""
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{self.port}/ping", timeout=1)
            return True
        except OSError:
            return False

    def call(self, path, body=None, token=None, host=None, raw=None, cookie=None):
        """Request ``path``; returns (status, decoded JSON or raw bytes)."""
        data = raw if raw is not None else (None if body is None else json.dumps(body).encode())
        req = urllib.request.Request(self.base + path, data=data, headers={
            "X-Token": self.token if token is None else token, "Cookie": self.cookie if cookie is None else cookie,
            "Content-Type": "application/json"})
        if host:
            req.add_header("Host", host)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                status, payload = r.status, r.read()
        except urllib.error.HTTPError as err:
            status, payload = err.code, err.read()
        try:
            return status, json.loads(payload or b"{}")
        except ValueError:
            return status, payload

    def wait_job(self, job_id, timeout=60):
        """Wait for a background task; returns its final state record."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            job = self.call("/api/job/" + job_id)[1]
            if job.get("state") != "running":
                return job
            time.sleep(0.3)
        raise TimeoutError(job_id)

    def wait_exit(self, limit):
        """Seconds until the process ended, or None if it is still running after ``limit``."""
        start = time.monotonic()
        while time.monotonic() - start < limit:
            if self.proc.poll() is not None:
                return round(time.monotonic() - start, 1)
            time.sleep(0.5)
        return None

    def stop(self):
        """End the process if it is still running."""
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()


@pytest.fixture
def start_app():
    """Factory: ``start_app(folder)`` starts the app on a library; stopped after the test."""
    apps = []

    def _start(root, env=None):
        app = App(root, env)
        apps.append(app)
        return app
    yield _start
    for app in apps:
        app.stop()


# --- browser tests ----------------------------------------------------------------------
def _launch(playwright):
    """Start a Chromium-type browser: Playwright's own, else installed Chrome or Edge."""
    errors = []
    channel = os.environ.get("LIBRARY_TEST_BROWSER", "")  # e.g. msedge: test in Edge itself
    if channel:
        return playwright.chromium.launch(channel=channel)
    for kwargs in ({}, {"channel": "chrome"}, {"channel": "msedge"}):
        try:
            return playwright.chromium.launch(**kwargs)
        except Exception as err:  # not installed: try the next one
            errors.append(str(err).splitlines()[0])
    pytest.skip("no browser for Playwright (run: python -m playwright install chromium); "
                + " / ".join(errors))


@pytest.fixture(scope="session")
def chrome():
    """A headless browser shared by all browser tests (skipped without Playwright)."""
    sync_api = pytest.importorskip("playwright.sync_api",
                                   reason="browser tests need: python -m pip install playwright")
    with sync_api.sync_playwright() as p:
        browser = _launch(p)
        yield browser
        browser.close()


class Page:
    """A browser page on a running app, with its JavaScript errors and dialogs recorded."""

    def __init__(self, chrome, app, viewport=(1440, 920), scale=1):
        self.app = app
        self.context = chrome.new_context(viewport={"width": viewport[0], "height": viewport[1]},
                                          device_scale_factor=scale)
        self.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=app.base)
        # Only library.html (the read-only page) uses the web's MathJax; tests run offline.
        self.context.route("https://cdn.jsdelivr.net/**", lambda route: route.abort())
        self.page = self.context.new_page()
        self.errors, self.dialogs = [], []
        self.accept_dialogs = True
        self.waiting = set()   # requests to the app that are not answered yet, in any tab
        self.context.on("request", lambda r: "/api/" in r.url and self.waiting.add(r))
        for event in ("requestfinished", "requestfailed"):
            self.context.on(event, lambda request: self.waiting.discard(request))
        self._pause = self.page.wait_for_timeout
        self.page.wait_for_timeout = self.pause   # used by the tests after a click
        self.page.on("pageerror", lambda err: self.errors.append(str(err)))
        self.page.on("dialog", self._dialog)

    def _dialog(self, dialog):
        self.dialogs.append(dialog.message)
        if self.accept_dialogs:
            dialog.accept()
        else:
            dialog.dismiss()

    def open(self):
        """Load the library page and wait for its rows."""
        self.page.goto(self.app.link)
        self.page.wait_for_selector("tr.paper")
        return self.page

    def pause(self, ms):
        """Wait ``ms`` milliseconds, and longer if the app has not answered the page yet."""
        self._pause(ms)
        self.settle()

    def settle(self, limit=5000):
        """Wait until no request to the app is unanswered for 100 ms (at most ``limit`` ms)."""
        quiet = 0
        for _ in range(limit // 50):
            quiet = 0 if self.waiting else quiet + 1
            if quiet > 2:
                break
            self._pause(50)

    def db(self):
        """Records of library.json by key, as saved on disk once the app has answered: on a busy
        computer that can take longer than a test's pause after a click."""
        self.settle()
        path = self.app.root / "library_tools" / "library.json"
        return {r.get("key"): r for r in json.loads(read_saved(path))["papers"]}

    def clipboard(self):
        return self.page.evaluate("navigator.clipboard.readText()")


@pytest.fixture
def open_page(chrome):
    """Factory: ``open_page(app)`` opens the library page in a fresh browser context."""
    pages = []

    def _open(app, **kwargs):
        pg = Page(chrome, app, **kwargs)
        pages.append(pg)
        pg.open()
        return pg
    yield _open
    for pg in pages:
        for tab in pg.context.pages:   # a request a test answers itself may still be under way
            try:
                tab.unroute_all(behavior="ignoreErrors")
            except Exception:  # the test closed this page itself
                pass
        pg.context.close()
