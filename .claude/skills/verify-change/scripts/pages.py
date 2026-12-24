"""Click through the page of one version and write down what is on screen after every step.

    python pages.py LIBRARY_TOOLS OUT

``compare.py`` runs this for two versions on a copy of the demo library, offline. A step whose
button is missing is written down as such, so a renamed button shows as a difference.
"""
from __future__ import annotations

import contextlib
import io
import os
import re
import shutil
import sys
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

from _shared import annotated, demo_copy, fixed_names

VIEW = r"""() => {
  const copy = document.documentElement.cloneNode(true);
  copy.querySelectorAll('script, style, mjx-container, mjx-assistive-mml').forEach(e => e.remove());
  const values = [...document.querySelectorAll('input, textarea, select')]
    .map(e => e.type === 'checkbox' ? e.checked : e.value).join('|');
  return copy.outerHTML + '\nVALUES ' + values + '\nFOCUS ' + document.activeElement.cloneNode(false).outerHTML; }"""


def serve(tools, root):
    """Start the version's server inside this process.

    Returns
    -------
    AppServer
        The running server.
    """
    os.environ["LITLIB_CONFIG_DIR"] = tempfile.mkdtemp()
    fixed_names(1)
    sys.path.insert(0, str(Path(tools).resolve()))
    import build_library as program
    from litlib import server
    program.State.offline_requested = program.State.offline = True
    server.vscode_installed = lambda: False
    with contextlib.redirect_stdout(io.StringIO()):
        library = program.Library(root, root / "library_tools")
        library.scan()
        paper = next(r for r in library.records if r["files"])   # one paper with a second PDF
        library.attach_pdf(paper["id"], "si", "extra.pdf", next(root.rglob("*.pdf")).read_bytes() + b"\n")
    running = server.AppServer(0, library)
    threading.Thread(target=running.serve_forever, daemon=True).start()
    return running


class Visit:
    """One browser tab, and the views written down so far."""

    def __init__(self, page, server, root):
        self.page, self.views, self.said, self.errors = page, [], [], []
        self.hide = {str(server.server_address[1]): "PORT", str(root): "DIR",
                     server.token: "TOKEN", server.access.key: "KEY"}
        page.set_default_timeout(3000)
        page.on("pageerror", lambda err: self.errors.append(str(err)))
        page.on("dialog", lambda box: (self.said.append(box.message), box.dismiss()))

    def view(self, name):
        """Write down the page as it is now."""
        self.page.wait_for_timeout(150)
        html = re.sub(r'id="MJX[^"]*"|MathJax[^"<]*', "", self.page.evaluate(VIEW))
        for value, label in self.hide.items():
            html = html.replace(value, label)
        html = re.sub(r"\d{4}-\d\d-\d\d \d\d:\d\d", "WHEN", html)
        html = re.sub(r"Version [\d.]+( \(\w+\))?", "VERSION", html)
        html = re.sub(r'<div id="toast".*?</div>', "<TOAST>", html, flags=re.S)   # fades by the clock
        self.views.append(f"##### {name}\n" + html.replace("><", ">\n<") + f"\nSAID {self.said}")
        self.said.clear()

    def do(self, name, func):
        """Do one step, then write the page down."""
        try:
            func()
        except Exception as err:
            self.views.append(f"{name}: not possible ({type(err).__name__})")
        self.view(name)

    def click(self, selector, text=None, nth=0):
        """Click the ``nth`` element that matches; the step is named after it."""
        found = self.page.locator(selector, has_text=text) if text else self.page.locator(selector)
        self.do(f"click {text or selector} {nth}", lambda: found.nth(nth).click())

    def keys(self, *names):
        for name in names:
            self.do("key " + name, lambda: self.page.keyboard.press(name))

    def type(self, text):
        self.do("type " + text, lambda: self.page.keyboard.type(text))


def walk(v):
    """The tour: every tab, dialog and editor, by mouse and keyboard."""
    v.view("start")
    papers = v.page.locator("tr.paper").count()
    for tab in ("New", "Map", "Removed", "Duplicates", "Library"):
        v.click("#tabs button", tab)
    for i in range(papers):
        v.click("div.more button", nth=i)
    for i in range(3):
        v.click("button", re.compile("^(Write a summary|Edit summary)$"), i)
        v.type(f"Sum **b** $x$ {i}")
        v.keys(["Escape", "Control+Enter"][i % 2])
    for i in range(2):   # the picker for topics and projects
        v.click(".tp input", nth=i)
        v.keys("ArrowDown", "ArrowDown", "ArrowUp")
        v.type("a")
        v.keys("Enter", "Escape")
    for text in ("Move to trash", "Attach a PDF…", "Attach to another paper…", "Separate", "Correct details…"):
        v.click("button", text)
        v.keys("Escape")
    for text in ("+ Add paper", "Import list", "Settings"):
        v.click("#appbuttons button", text)
        v.keys("Escape")
    v.click("td.c-cite button")
    v.keys("Escape")
    v.click("input.sel", nth=0)
    v.click("input.sel", nth=1)
    v.do("search", lambda: v.page.fill("#q", "diffusive"))
    v.do("clear", lambda: v.page.fill("#q", ""))
    v.click("tr.paper a.title")
    v.do("reader open", lambda: v.page.wait_for_selector("#reader iframe"))
    for tab in ("Details", "Ask", "Notes"):
        v.click("#reader .rtabs button", tab)
    v.click("#reader button", re.compile("^(Add|Edit) notes$"))
    v.do("notes box", lambda: v.page.locator("#reader textarea").first.click())
    v.type("see [[")
    v.keys("ArrowDown", "ArrowUp", "Enter")
    v.do("back", lambda: (v.page.locator("#reader button", has_text="← Library").click(),
                          v.page.wait_for_timeout(700)))


def main(tools, out):
    """Take the tour and write the views, with the script errors at the end."""
    from conftest import _launch   # the tests' way to find a browser
    # conftest puts this checkout first on sys.path; serve() puts the wanted version before it
    for name in [n for n in sys.modules if n == "build_library" or n.split(".")[0] == "litlib"]:
        del sys.modules[name]
    root = demo_copy()
    first = sorted((root / "papers").rglob("*.pdf"))[0]
    first.with_name("not known.pdf").write_bytes(annotated(first.read_bytes(), "a comment"))
    server = serve(tools, root)
    try:
        with sync_playwright() as playwright:
            browser = _launch(playwright)
            page = browser.new_page(viewport={"width": 1300, "height": 900})
            visit = Visit(page, server, root)
            page.goto(server.access.link)
            page.wait_for_selector("tr.paper")
            walk(visit)
            browser.close()
        Path(out).write_text("\n".join([*visit.views, f"SCRIPT ERRORS {visit.errors}"]), encoding="utf-8")
        missing = [v for v in visit.views if "not possible" in v[:200] and not v.startswith("#####")]
        print(f"{len(visit.views) - len(missing)} views, script errors: {visit.errors or 'none'}")
        for line in missing:
            print("  ", line)
    finally:
        shutil.rmtree(root.parent, ignore_errors=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
