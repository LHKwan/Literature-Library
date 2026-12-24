"""One browser per test user, driven by short snippets that answer in few words.

    python browser.py HOME up URL        open the user's browser at URL
    python browser.py HOME do <<'EOF'    run Playwright lines in the open tab (it stays open)
    python browser.py HOME down          close the browser

HOME is the user's own folder. Inside a snippet: ``page`` (the tab), ``ctx``, ``R`` (the PDF
viewer's frame, or None), ``look(sel='body', n=2500)`` prints what is on screen as text,
``shot('name')`` saves a small picture, ``new()`` opens a second tab, ``annots(path)`` lists
the annotations in a PDF, ``wait(seconds)``, ``toast()``. Script errors, dialogs (accepted)
and failed requests are printed by themselves.
"""
from __future__ import annotations

import os
import signal
import socket
import subprocess
import sys
import time
import traceback
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

SIZE = {"width": 1366, "height": 768}


def up(home, url):
    """Start a browser that stays open between calls; its port and number are kept in ``home``."""
    (home / "shots").mkdir(parents=True, exist_ok=True)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    with sync_playwright() as playwright:
        program = playwright.chromium.executable_path
    process = subprocess.Popen(
        [program, "--headless", "--no-sandbox", f"--remote-debugging-port={port}",
         f"--user-data-dir={home / 'browser'}", f"--window-size={SIZE['width']},{SIZE['height']}", url],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    (home / "browser.txt").write_text(f"{port} {process.pid}")
    for _ in range(60):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1)
            print("browser open")
            return
        except OSError:
            time.sleep(.25)
    sys.exit("The browser did not start.")


def do(home, port, code):
    """Run a snippet in the last tab and print what went wrong meanwhile."""
    said = []

    def note(text):
        if text not in said and len(said) < 12:
            said.append(text)

    def watch(tab):
        tab.set_default_timeout(8000)
        tab.set_viewport_size(SIZE)
        tab.on("pageerror", lambda err: note(f"PAGE ERROR: {str(err)[:300]}"))
        tab.on("console", lambda m: note("console: " + m.text[:200]) if m.type == "error" else None)
        tab.on("response", lambda r: note(f"HTTP {r.status} {r.url[:120]}") if r.status >= 400 else None)
        tab.on("dialog", lambda box: (note("DIALOG: " + box.message[:400]), box.accept()))

    with sync_playwright() as playwright:
        ctx = playwright.chromium.connect_over_cdp(f"http://127.0.0.1:{port}").contexts[0]
        ctx.grant_permissions(["clipboard-read", "clipboard-write"])
        for tab in ctx.pages:
            watch(tab)
        ctx.on("page", watch)
        page = ctx.pages[-1]

        def look(sel="body", n=2500, where=None):
            text = (where or page).locator(sel).first.aria_snapshot()
            more = f"\n... ({len(text) - n} more characters: look at a smaller part)" if len(text) > n else ""
            print(text[:n] + more)

        def shot(label, sel=None):
            path = home / "shots" / f"{label}.jpg"
            (page.locator(sel).first if sel else page).screenshot(path=str(path), type="jpeg", quality=55)
            print("picture:", path)

        def new(url=None):
            tab = ctx.new_page()
            tab.goto(url or page.url)
            return tab

        def annots(path):
            from pypdf import PdfReader
            for number, sheet in enumerate(PdfReader(path).pages, 1):
                for item in sheet.get("/Annots") or []:
                    item = item.get_object()
                    if item["/Subtype"] not in ("/Link", "/Popup"):
                        print(f"p{number} {item['/Subtype']} {str(item.get('/Contents', ''))[:80]!r}")

        names = {"page": page, "ctx": ctx, "look": look, "shot": shot, "new": new, "annots": annots,
                 "wait": lambda seconds: page.wait_for_timeout(seconds * 1000),
                 "toast": lambda: print("toast:", page.locator("#toast").inner_text()),
                 "R": next((f for f in page.frames if "/reader" in f.url), None)}
        try:
            exec(compile(code, "snippet", "exec"), names)
        except Exception as err:   # short: the first lines say what was not found
            line = next((f.lineno for f in reversed(traceback.extract_tb(err.__traceback__))
                         if f.filename == "snippet"), "?")
            print(f"STOPPED at line {line}: " + "\n".join(str(err).splitlines()[:6])[:600])
        try:
            page.wait_for_timeout(300)   # for errors that come a moment later
        except Exception:   # the snippet closed this tab
            pass
    for text in said:
        print("!", text)


def main():
    """Do what the command line asks."""
    home, what = Path(sys.argv[1]).resolve(), sys.argv[2]
    if what == "up":
        up(home, sys.argv[3])
        return
    port, pid = (home / "browser.txt").read_text().split()
    if what == "down":
        os.kill(int(pid), signal.SIGTERM)
        print("browser closed")
    else:
        do(home, port, sys.stdin.read())


if __name__ == "__main__":
    main()
