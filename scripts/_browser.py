"""Helpers shared by the scripts: start a browser and run the app on a demo copy."""
from __future__ import annotations

import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from contextlib import contextmanager
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def launch(playwright):
    """Start Playwright's Chromium, else installed Chrome or Edge.

    Parameters
    ----------
    playwright : playwright.sync_api.Playwright
        A running Playwright.

    Returns
    -------
    Browser
        A headless browser.
    """
    for kwargs in ({}, {"channel": "chrome"}, {"channel": "msedge"}):
        try:
            return playwright.chromium.launch(**kwargs)
        except Exception:
            continue
    sys.exit("No browser found: run  python -m playwright install chromium")


@contextmanager
def demo_app(prepare=None):
    """Run the app on a temporary copy of examples/demo.

    Parameters
    ----------
    prepare : callable, optional
        Called with the copy's folder before the app starts.

    Yields
    ------
    tuple of (str, pathlib.Path, str)
        Base URL, library folder, and the link that lets a browser in.
    """
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "demo"
        shutil.copytree(REPO / "examples" / "demo", root,
                        ignore=shutil.ignore_patterns("cache", "backups", "trash", ".app_port"))
        if prepare:
            prepare(root)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        log = Path(tmp) / "app.log"
        proc = subprocess.Popen([sys.executable, str(REPO / "library_tools" / "build_library.py"),
                                 str(root), "--serve", "--no-browser", "--offline",
                                 "--port", str(port)],
                                stdout=log.open("w"), stderr=subprocess.STDOUT)
        marker = root / "library_tools" / ".app_port"
        try:
            for _ in range(150):
                if marker.exists() and marker.read_text().strip():
                    base = f"http://127.0.0.1:{int(marker.read_text())}"
                    try:
                        urllib.request.urlopen(base + "/ping", timeout=1)
                        break
                    except OSError:
                        pass
                time.sleep(0.2)
            else:
                sys.exit("The app did not start.")
            yield base, root, re.findall(r"http://127\.0\.0\.1:\d+/\?key=\S+", log.read_text(encoding="utf-8"))[-1]
        finally:
            proc.terminate()
            proc.wait(10)
