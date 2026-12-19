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
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "library_tools"
DEMO = REPO / "examples" / "demo"
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_library as b  # noqa: E402
from helpers import FakeMetadata  # noqa: E402


@pytest.fixture(autouse=True)
def _isolated(monkeypatch):
    """Keep tests independent: no API key, no shared module state, offline by default."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)
    monkeypatch.setattr(b.State, "offline", False, raising=False)
    monkeypatch.setattr(b.State, "offline_requested", False, raising=False)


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
    monkeypatch.setattr(b, "fetch_metadata", fake.fetch)
    monkeypatch.setattr(b, "find_ids", fake.find_ids)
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
                                                              ".app_port"))
    return root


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
        self.proc = subprocess.Popen(
            [sys.executable, str(TOOLS / "build_library.py"), str(self.root), "--serve",
             "--no-browser", "--offline", "--port", str(port)],
            stdout=open(self.log, "w"), stderr=subprocess.STDOUT, env=env)
        marker = self.root / "library_tools" / ".app_port"
        deadline = time.monotonic() + 30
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
            raise RuntimeError("app did not start in 30 s:\n" + self.log.read_text())
        self.base = f"http://127.0.0.1:{self.port}"
        page = urllib.request.urlopen(self.base + "/").read().decode("utf-8")
        cfg = re.search(r'<script id="cfg" type="application/json">(.*?)</script>', page, re.S)
        self.token = json.loads(cfg.group(1))["token"]

    def up(self):
        """True if the app answers /ping."""
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{self.port}/ping", timeout=1)
            return True
        except OSError:
            return False

    def call(self, path, body=None, token=None, host=None, raw=None):
        """Request ``path``; returns (status, decoded JSON or raw bytes)."""
        data = raw if raw is not None else (None if body is None else json.dumps(body).encode())
        req = urllib.request.Request(self.base + path, data=data, headers={
            "X-Token": self.token if token is None else token,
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
