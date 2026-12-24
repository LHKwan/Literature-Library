"""Random clicks, keys and typing in the real page, while files change outside.

    python monkey.py --seeds 4 --seconds 50 [--width 900]

Each seed uses its own copy of the demo library, offline. Reports script errors, failed
requests, words like "undefined" on the page, dialogs off the screen, a page wider than the
window, a page that hangs or stays empty, Python errors in the terminal and PDFs that are gone.
"""
from __future__ import annotations

import argparse
import os
import random
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from playwright.sync_api import sync_playwright

from _shared import demo_copy, python_errors
from conftest import App, _launch
from helpers import text_pdf

KEYS = ["Escape", "Escape", "Enter", "Tab", "Shift+Tab", "Backspace", "Delete", "/", "?", "j", "k", "n", "p",
        "h", "s", "e", "ArrowDown", "ArrowUp", "ArrowLeft", "ArrowRight", "PageDown", "End", "Home", " ",
        "Control+z", "Control+f", "Control+s", "Control+a", "Control+Enter", "Alt+ArrowLeft", "F5", "+", "-", "1"]
WORDS = ["spin", "$x^2$", "\\alpha $\\frac{1}{0", "[[", "[[{key}]] ", "[[Nobody2020|text]]",
         "<b>x</b><script>1</script>", "# T\n- a\n  - b\n", "| a | b |\n|---|---|\n| 1 | 2 |", "é ü 中文 🙂",
         "10.1103/PhysRevB.1.1", "2001.00001", '"quoted', "a'b", "%&{}\\", "", "x" * 3000,
         "![i](images/none.png)", "[p](#page=2)"]
NEVER = re.compile(r"quit|vs code|show in folder|open in new tab|open folder|empty trash|for good|delete", re.I)
EXPECTED = re.compile(r"Timeout|not attached|detached|outside of the viewport|navigat|interrupted|destroyed"
                      r"|not visible|ERR_ABORTED|not an <|not stable|intercepts", re.I)   # of a random click
FIND = r"""() => {   // number what can be clicked: in the dialog if there is one
  document.querySelectorAll('[data-monkey]').forEach(e => delete e.dataset.monkey);
  const box = document.querySelector('#mbox'), front = box && box.getBoundingClientRect().width > 1 ? box : document;
  const seen = {}, out = [];
  for (const e of front.querySelectorAll('button, summary, select, input, textarea, a, [role=button], .chip, tr.paper td')) {
    const r = e.getBoundingClientRect();
    if (r.width < 2 || r.height < 2 || r.bottom < 0 || r.top > innerHeight || e.disabled) continue;
    if (e.tagName === 'A' && (e.target === '_blank' || /^(https?|vscode|mailto|file):/.test(e.getAttribute('href') || ''))) continue;
    const label = (e.innerText || e.title || e.placeholder || e.type || e.tagName).trim().replace(/\s+/g, ' ').slice(0, 40);
    seen[label] = (seen[label] || 0) + 1;
    if (seen[label] > 3) continue;
    e.dataset.monkey = out.length; out.push([label, e.tagName, e.type || '']); }
  return out; }"""
TROUBLE = r"""() => {
  const copy = document.body.cloneNode(true);
  copy.querySelectorAll('script, style, textarea, mjx-container').forEach(e => e.remove());
  const word = /.{0,40}(\bundefined\b|\bNaN\b|\[object |\bnull\b).{0,30}/.exec(copy.textContent);
  const box = document.querySelector('#mbox'), r = box && box.getBoundingClientRect();
  const scrolls = box && getComputedStyle(box.parentElement).overflowY === 'auto';
  const off = r && r.width > 1 && ((!scrolls && (r.top < -1 || r.bottom > innerHeight + 2)) || r.left < -1 || r.right > innerWidth + 2);
  return [word ? 'odd word: ' + word[0] : '', off ? 'dialog off the screen' : '',
          document.documentElement.scrollWidth > innerWidth + 3 ? 'page wider than the window' : '']; }"""


class Monkey:
    """One app, one browser tab and one random user.

    Parameters
    ----------
    seed : int
        Decides every action.
    width : int
        Width of the window in pixels.
    """

    def __init__(self, seed, width):
        self.rnd, self.width, self.root = random.Random(seed), width, demo_copy()
        filler = [f"words of a long enough line to look like the text of a paper, number {i}" for i in range(40)]
        text_pdf(self.root / "papers" / "links.pdf", [   # a paper with references to follow
            ["Introduction", "As shown in Eq. (2) and Fig. 1, see also [2].", *filler],
            [*filler[:18], [(150, "E = m c^2"), (500, "(2)")], "", "", "FIG. 1. A figure and its caption."],
            ["References", "[1] A. Author, First paper (2020).", "[2] B. Author, Second (2021)."]])
        self.start = self.pdfs()
        self.app = App(self.root)
        self.found, self.log, self.steps = {}, [], 0

    def pdfs(self):
        return [p.read_bytes() for p in self.root.rglob("*.pdf") if "cache" not in p.parts]

    def note(self, what):
        what = re.sub(r"127\.0\.0\.1:\d+|key=\S+|[0-9a-f]{12,}", "…", what)[:260]
        self.found.setdefault(what, " < ".join(self.log[-7:][::-1]))

    def watch(self, page):
        """Note errors of the page and answer its questions, yes or no at random."""
        page.set_default_timeout(3000)
        page.on("pageerror", lambda err: self.note(f"PAGE ERROR {str(err).splitlines()[0]}"))
        page.on("console", lambda m: self.note("console: " + m.text)
                if m.type == "error" and "status of 4" not in m.text else None)
        page.on("response", lambda r: self.note(f"HTTP {r.status} " + r.url.split("/", 3)[3].split("?")[0])
                if r.status >= 500 else None)
        page.on("dialog", lambda box: box.accept() if self.rnd.random() < .6 else box.dismiss())

    def home(self, page):
        """Leave everything open behind and load the list anew."""
        for _ in range(5):
            page.keyboard.press("Escape")
            page.wait_for_timeout(80)
        self.log.append("HOME")
        page.set_viewport_size({"width": self.width, "height": 720})
        page.goto(self.app.link)
        try:
            page.wait_for_selector("tr.paper", timeout=8000)
        except Exception:
            self.note("no papers after opening the page anew: " + page.inner_text("body")[:120])

    def act(self, page):
        """Do one random thing."""
        rnd = self.rnd
        reader = [f for f in page.frames if "/reader" in f.url]
        where = reader[0] if reader and rnd.random() < .5 else page
        name = rnd.choice(["click"] * 9 + ["key"] * 5 + ["type"] * 4 + ["open"] * 2
                          + ["hover", "back", "forward", "reload", "outside", "size", "drag"])
        self.log.append(name)
        getattr(self, "_" + name)(page, where, rnd)
        page.wait_for_timeout(rnd.choice([20, 60, 200, 400]))

    def _click(self, page, where, rnd):
        found = [(i, *c) for i, c in enumerate(where.evaluate(FIND)) if not NEVER.search(c[0]) and c[2] != "file"]
        if not found:
            return
        number, label, tag, _ = rnd.choice(found)
        self.log[-1] = "click " + label
        control = where.locator(f"[data-monkey='{number}']").first
        if tag == "SELECT":
            control.select_option(index=rnd.randrange(control.evaluate("e => e.options.length")))
        else:
            control.click(timeout=700, click_count=rnd.choice([1, 1, 1, 2]))

    def _key(self, page, where, rnd):
        for key in rnd.choices(KEYS, k=rnd.choice([1, 1, 2, 4])):
            self.log.append(key)
            page.keyboard.press(key)

    def _type(self, page, where, rnd):
        boxes = [e for e in where.query_selector_all("textarea, input[type=text], input[type=search], input:not([type])")
                 if e.is_visible() and e.is_enabled()]
        if boxes:
            box, text = rnd.choice(boxes), rnd.choice(WORDS).replace("{key}", "Example2024")
            self.log[-1] = f"type {text[:20]!r}"
            box.click(timeout=700)
            if len(text) > 100 or rnd.random() < .4:
                box.fill(text)
            else:
                page.keyboard.type(text)

    def _open(self, page, where, rnd):
        titles = page.locator("tr.paper a.title")
        if titles.count():
            titles.nth(rnd.randrange(titles.count())).click(timeout=700)

    def _hover(self, page, where, rnd):
        page.mouse.move(rnd.randrange(self.width), rnd.randrange(720))
        page.wait_for_timeout(300)

    def _back(self, page, where, rnd):
        page.go_back()

    def _forward(self, page, where, rnd):
        page.go_forward()

    def _reload(self, page, where, rnd):
        page.reload()

    def _size(self, page, where, rnd):
        page.set_viewport_size({"width": rnd.choice([self.width, 700, 900, 1500]), "height": rnd.choice([600, 900])})

    def _drag(self, page, where, rnd):
        x, y = rnd.randrange(100, 600), rnd.randrange(150, 550)
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x + rnd.randrange(300), y + rnd.randrange(60), steps=4)
        page.mouse.up()

    def _outside(self, page, where, rnd):
        notes = sorted((self.root / "notes").glob("*.md"))
        if notes and rnd.random() < .6:
            path = rnd.choice(notes)
            path.write_text(path.read_text(encoding="utf-8", errors="replace") + f"\noutside {self.steps}",
                            encoding="utf-8")
        else:
            path = rnd.choice(sorted((self.root / "papers").rglob("*.pdf")))
            path.rename(path.with_name(f"moved{self.steps}.pdf"))

    def run(self, seconds):
        """Go on for some seconds; returns what was found, with the actions before each."""
        end = time.time() + seconds
        try:
            with sync_playwright() as playwright:
                context = _launch(playwright).new_context(viewport={"width": self.width, "height": 720},
                                                          accept_downloads=True)
                context.grant_permissions(["clipboard-read", "clipboard-write"], origin=self.app.base)
                page = context.new_page()
                self.watch(page)
                page.goto(self.app.link)
                page.wait_for_selector("tr.paper")
                while time.time() < end:
                    self.steps += 1
                    try:
                        self.act(page)
                        if self.steps % 4 == 0:
                            for what in filter(None, page.evaluate(TROUBLE)):
                                self.note(what)
                        if self.steps % 60 == 0:
                            self.home(page)
                    except Exception as err:
                        self._failed(page, str(err).splitlines()[0])
                self.home(page)
                context.close()
            self._check_end()
        finally:
            self.app.stop()
        return self.found

    def _failed(self, page, message):
        """A random click may miss; a page that no longer answers is an error."""
        if not EXPECTED.search(message):
            self.note("driver: " + message)
        try:
            page.wait_for_function("1", timeout=5000)
        except Exception as err:
            if "Timeout" in str(err):
                self.note("page hangs")

    def _check_end(self):
        if self.app.proc.poll() is not None:
            self.note("the app ended")
        now = self.pdfs()
        gone = sum(not any(n.startswith(old) for n in now) for old in self.start)
        if gone:
            self.note(f"{gone} original PDFs are gone")
        for error in python_errors(self.app.log.read_text(encoding="utf-8")):
            self.note("Python error in the terminal: " + error)


def one(seed, seconds, width):
    """Run one seed and print what was found; True if nothing."""
    monkey = Monkey(seed, width)
    found = monkey.run(seconds)
    shutil.rmtree(monkey.root.parent, ignore_errors=True)
    print(f"seed {seed}: {monkey.steps} steps, {len(found)} findings")
    for what, before in found.items():
        print(f"  - {what}\n      after: {before}")
    return not found


def main():
    """Run the seeds side by side, each in a process of its own."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, default=4, help="how many random users")
    parser.add_argument("--first", type=int, default=1, help="number of the first seed")
    parser.add_argument("--seconds", type=float, default=50, help="how long each one goes on")
    parser.add_argument("--width", type=int, default=1280, help="width of the window")
    parser.add_argument("--one", type=int, help=argparse.SUPPRESS)
    options = parser.parse_args()
    if options.one is not None:
        sys.exit(not one(options.one, options.seconds, options.width))

    def start(seed):
        return subprocess.run([sys.executable, __file__, "--one", str(seed), "--seconds", str(options.seconds),
                               "--width", str(options.width)], capture_output=True, text=True)
    with ThreadPoolExecutor(min(options.seeds, os.cpu_count() or 2)) as pool:
        runs = list(pool.map(start, range(options.first, options.first + options.seeds)))
    for run in runs:
        print((run.stdout + run.stderr[-1500:]).strip())
    sys.exit(any(run.returncode for run in runs))


if __name__ == "__main__":
    main()
