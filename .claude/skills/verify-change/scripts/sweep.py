"""Press every button of the page once, each from a fresh page, and report what goes wrong.

    python sweep.py

Uses the demo library, offline. Reports script errors, failed requests, dialogs beyond the
window, a page wider than the window, and buttons that something covers. Questions asked by
the browser are dismissed and listed: some are right (deleting asks), so read them.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

from playwright.sync_api import sync_playwright

from _shared import demo_copy
from conftest import App, _launch

ROW = "tr.paper:has-text('Diffusive')"
DETAILS = f"{ROW} >> text=Details, notes & tags"
OPEN = "tr.paper >> nth=0 >> .title >> nth=0"
STATES = {   # name: what to click to get there
    "library": [],
    "details": [DETAILS],
    "notes editor": [DETAILS, "tr.details >> text=/(Edit|Add) notes/"],
    "correct": [DETAILS, "tr.details >> text=Correct details"],
    "summary": [DETAILS, "tr.details >> text=/(Edit|Write a) summary/"],
    "attach": [DETAILS, "tr.details >> text=Attach a PDF"],
    "ticked": ["tr.paper input[type=checkbox] >> nth=0", "tr.paper input[type=checkbox] >> nth=1"],
    "settings": ["header >> text=Settings"],
    "add": ["header >> text=+ Add paper"],
    "import": ["header >> text=Import list"],
    "map": ["#tabs >> text=/^Map/"],
    "removed": ["#tabs >> text=/^Removed/"],
    "duplicates": ["#tabs >> text=/^Duplicates/"],
    "reader": [OPEN],
    "reader details": [OPEN, "#reader .rtabs >> text=/^Details/"],
    "reader ask": [OPEN, "#reader .rtabs >> text=/^Ask/"],
}
NEVER = ("Quit", "Open in VS", "Show in folder")   # would end the app or start other programs
FIND = r"""() => {   // number the controls of what is in front: a dialog, the reader or the page
  const shown = e => { const r = e.getBoundingClientRect();
    return r.width > 1 && r.height > 1 && e.checkVisibility({visibilityProperty: true}) && !e.disabled; };
  const front = ['#mbox', '#reader'].map(s => document.querySelector(s)).find(e => e && shown(e)) || document.body;
  const seen = {}, out = [];
  for (const e of front.querySelectorAll('button, summary, select, input[type=checkbox], input[type=radio], a[href^="#"], a:not([href])')) {
    if (!shown(e)) continue;
    const label = (e.innerText || e.title || e.type || e.tagName).trim().replace(/\s+/g, ' ').slice(0, 45);
    seen[label] = (seen[label] || 0) + 1;
    if (seen[label] > 2) continue;   // the same button of the next papers
    e.dataset.sweep = out.length; out.push(label); }
  return out; }"""
SIZES = """() => { const box = document.querySelector('#mbox'), r = box && box.getBoundingClientRect();
  const scrolls = box && getComputedStyle(box.parentElement).overflowY === 'auto';
  return [document.documentElement.scrollWidth > innerWidth + 2 ? 'page wider than the window' : '',
          r && r.width && !scrolls && (r.top < 0 || r.bottom > innerHeight + 1) ? 'dialog beyond the window' : '']; }"""


class Sweep:
    """The app on a demo copy, a browser, and what went wrong."""

    def __init__(self, browser, app):
        self.browser, self.app, self.found, self.pressed = browser, app, {}, 0

    def note(self, where, what):
        self.found.setdefault(" ".join(what.split())[:230], []).append(where)

    def press(self, state, number):
        """Open a fresh page in ``state`` and press control ``number``.

        Returns
        -------
        int
            How many controls the state has.
        """
        context = self.browser.new_context(viewport={"width": 1280, "height": 720}, accept_downloads=True)
        context.grant_permissions(["clipboard-read", "clipboard-write"], origin=self.app.base)
        page, where = context.new_page(), [state]
        page.set_default_timeout(2500)
        at = lambda what: self.note(" > ".join(where), what)   # noqa: E731
        page.on("pageerror", lambda err: at(f"PAGE ERROR {err}"))
        page.on("console", lambda m: at("console: " + m.text) if m.type == "error" else None)
        page.on("response", lambda r: at(f"HTTP {r.status} " + r.url.split("/", 3)[3].split("?")[0])
                if r.status >= 400 else None)
        page.on("dialog", lambda box: (at("asks: " + box.message), box.dismiss()))
        labels = []
        try:
            page.goto(self.app.link)
            page.wait_for_selector("tr.paper")
            for selector in STATES[state]:
                page.locator(selector).first.click()
                page.wait_for_timeout(250)
            labels = page.evaluate(FIND)
            if number < len(labels) and not labels[number].startswith(NEVER):
                where.append(labels[number])
                control = page.locator(f"[data-sweep='{number}']")
                if control.evaluate("e => e.tagName") == "SELECT":
                    control.select_option(index=control.evaluate("e => e.options.length - 1"))
                else:
                    control.click()
                self.pressed += 1
                page.wait_for_timeout(300)
                for what in filter(None, page.evaluate(SIZES)):
                    at(what)
        except Exception as err:
            lines = str(err).splitlines()
            at("could not press: " + lines[0] + next((" / " + x.strip() for x in lines if "intercepts" in x), ""))
        context.close()
        return len(labels)


def one(states):
    """Sweep some states in this process and print what was found; True if nothing went wrong."""
    root = demo_copy()
    app = App(root)
    try:
        with sync_playwright() as playwright:
            sweep = Sweep(_launch(playwright), app)
            for state in states:
                total, number = 1, 0
                while number < total:
                    total = sweep.press(state, number)
                    number += 1
                print(f"{state}: {total} controls")
    finally:
        app.stop()
        shutil.rmtree(root.parent, ignore_errors=True)
    for what, where in sweep.found.items():
        print(f"  - {what}  [{len(where)}x: {'; '.join(where[:3])}]")
    return all(what.startswith("asks: ") for what in sweep.found)


def main():
    """Share the states out over some processes."""
    if len(sys.argv) > 1:
        sys.exit(not one(sys.argv[1:]))
    count = min(2 * (os.cpu_count() or 2), len(STATES))   # they mostly wait
    parts = [list(STATES)[i::count] for i in range(count)]
    with ThreadPoolExecutor(count) as pool:
        runs = list(pool.map(lambda part: subprocess.run([sys.executable, __file__, *part],
                                                         capture_output=True, text=True), parts))
    for run in runs:
        print((run.stdout + run.stderr[-1500:]).strip())
    sys.exit(any(run.returncode for run in runs))


if __name__ == "__main__":
    main()
