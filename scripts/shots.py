"""Regenerate the screenshots in docs/screenshots from the demo library.

Usage::

    python scripts/shots.py

Runs the app on a temporary copy of examples/demo (the repository is not changed except
for docs/screenshots). Needs ``python -m pip install playwright`` and a browser. MathJax
is loaded from its CDN, so run it online for typeset maths, or set ``MATHJAX_DIR`` to an
unpacked ``mathjax@3`` npm package (``npm pack mathjax@3``) to serve it locally. The Ask tab
is shown with a stand-in for the Gemini API, so no key is needed.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _browser import REPO, demo_app, launch  # noqa: E402

sys.path.insert(0, str(REPO / "library_tools"))
from litlib import aiconfig  # noqa: E402

OUT = REPO / "docs" / "screenshots"
W, H = 1360, 820
ANSWER = (r"The paper extracts $D(\Delta)$ from the spin structure factor: at small $k$ it fits "
          r"$$S(k,\omega) \simeq \frac{2 D k^2}{\omega^2 + (D k^2)^2},$$"
          "a Lorentzian whose width $D k^2$ grows as $k^2$, the mark of diffusion (Sec. 2, Fig. 1). "
          r"Near the isotropic point $\Delta = 1$ the width no longer scales as $k^2$, which is "
          "why the authors report superdiffusive transport there.")


def fake_gemini():
    """A stand-in for the Gemini API (one model, one prepared answer); returns its base URL."""
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, body):
            data = json.dumps(body).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self._send({"models": [{"name": "models/gemini-flash-lite-latest",
                                    "supportedGenerationMethods": ["generateContent"]}]})

        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            self._send({"candidates": [{"content": {"parts": [{"text": ANSWER}]}}]})

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_address[1]}/v1beta"


def local_mathjax(ctx):
    """Serve MathJax from MATHJAX_DIR instead of its CDN, if set."""
    folder = os.environ.get("MATHJAX_DIR")
    if not folder:
        return
    def serve(route):
        rel = route.request.url.split("/npm/mathjax@3/", 1)[1].split("?")[0]
        path = Path(folder) / rel
        route.fulfill(path=str(path)) if path.exists() else route.abort()
    ctx.route("https://cdn.jsdelivr.net/npm/mathjax@3/**", serve)


def main():
    """Take every screenshot used by README.md."""
    os.environ.pop("ANTHROPIC_API_KEY", None)  # show the claude.ai flow
    os.environ.pop("GEMINI_API_KEY", None)
    os.environ["GEMINI_BASE_URL"] = fake_gemini()
    config = tempfile.mkdtemp(prefix="litlib-shots-")  # never your own AI settings
    os.environ["LITLIB_CONFIG_DIR"] = config
    try:
        take()
    finally:
        shutil.rmtree(config, ignore_errors=True)


def take():
    """Run the demo library and take the screenshots."""
    OUT.mkdir(parents=True, exist_ok=True)
    with demo_app() as (base, _root), sync_playwright() as p:
        browser = launch(p)
        ctx = browser.new_context(viewport={"width": W, "height": H}, device_scale_factor=1.5)
        ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=base)
        local_mathjax(ctx)
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: d.accept())
        page.goto(base + "/")
        page.wait_for_timeout(2500)
        page.screenshot(path=str(OUT / "library.png"))

        paper = page.locator("tr.paper", has_text="Diffusive relaxation")
        paper.click()
        page.wait_for_timeout(2500)
        paper.scroll_into_view_if_needed()
        box, top = page.locator("tr.details").bounding_box(), paper.bounding_box()
        sy = page.evaluate("window.scrollY")
        page.screenshot(path=str(OUT / "details.png"), full_page=True,
                        clip={"x": 0, "y": top["y"] + sy - 6, "width": W,
                              "height": top["height"] + box["height"] + 16})

        topics = page.locator("tr.details .field", has_text="Topics").locator(".tp input")
        topics.click()
        topics.type("ph", delay=60)
        page.wait_for_timeout(500)
        fb = page.locator("tr.details .field", has_text="Topics").bounding_box()
        mb = page.locator(".tp-menu").bounding_box()
        x0, y0 = min(fb["x"], mb["x"]) - 16, min(fb["y"], mb["y"]) - 16
        page.screenshot(path=str(OUT / "tag-picker.png"), clip={
            "x": x0, "y": y0,
            "width": max(fb["x"] + fb["width"], mb["x"] + mb["width"]) - x0 + 16,
            "height": max(fb["y"] + fb["height"], mb["y"] + mb["height"]) - y0 + 16})
        page.keyboard.press("Escape")
        topics.fill("")
        paper.click()
        page.wait_for_timeout(300)

        page.mouse.move(5, 5)
        page.locator("tr.paper a.title", has_text="Tensor networks for pedagogical").hover()
        page.wait_for_timeout(1200)
        page.screenshot(path=str(OUT / "preview.png"))
        page.mouse.move(5, 5)
        page.wait_for_timeout(300)

        page.locator("tr.paper a.title", has_text="Diffusive relaxation").click()
        frame = page.frame_locator("#reader iframe")
        frame.locator(".page[data-page-number='1'] .textLayer span").first.wait_for(timeout=30000)
        page.wait_for_timeout(1500)
        frame.locator("#editorHighlightButton").click()
        span = frame.locator(".page[data-page-number='1'] .textLayer span",
                             has_text="Diffusive relaxation in a toy spin chain").first
        bx = span.bounding_box()
        y = bx["y"] + bx["height"] / 2
        page.mouse.move(bx["x"] + 2, y)
        page.mouse.down()
        page.mouse.move(bx["x"] + bx["width"] - 2, y, steps=12)
        page.mouse.up()
        page.wait_for_timeout(800)
        frame.locator(".editToolbar button.comment").first.click()
        page.wait_for_timeout(500)
        frame.locator("#commentManagerTextInput").fill(
            "Compare D(Δ) with our own DTWA runs at Δ = 0.5.")
        frame.locator("#commentManagerSaveButton").click()
        page.wait_for_timeout(600)
        frame.locator("#editorCommentButton").click()
        page.wait_for_timeout(800)
        page.screenshot(path=str(OUT / "reader.png"))

        frame.locator("#editorCommentButton").click()  # close the comment list
        page.wait_for_timeout(400)
        page.locator("#reader .rtabs button", has_text="Ask").click()
        page.locator(".asksetup input").fill("AIza-demo-key-7Kq2")
        page.locator(".asksetup button", has_text="Save").click()
        page.wait_for_timeout(800)
        page.locator(".askform textarea").fill("How do they get the diffusion constant, and why does it fail at Δ = 1?")
        page.locator(".askform button", has_text="Ask").click()
        page.locator(".askturn").first.wait_for()
        page.wait_for_timeout(2000)
        page.screenshot(path=str(OUT / "ask.png"))
        page.locator("#reader .rtabs button", has_text="Notes").click()
        page.locator("#reader >> text=← Library").click()
        page.wait_for_timeout(1000)
        aiconfig.update({"provider": "none"})  # the claude.ai flow for summaries
        page.reload()
        page.wait_for_timeout(2000)

        page.locator("tr.paper", has_text="Notes on discrete phase spaces").click()
        page.locator("tr.details button", has_text="Summarize with claude.ai").click()
        page.wait_for_timeout(800)
        page.locator("#mbox textarea").fill(
            "Introduces Wigner functions on discrete phase spaces of dimension $N$, focusing "
            "on qubits, and works through three examples in a common notation.")
        page.wait_for_timeout(1500)
        mb = page.locator("#mbox").bounding_box()
        page.screenshot(path=str(OUT / "summary.png"), clip={
            "x": mb["x"] - 10, "y": mb["y"] - 10, "width": mb["width"] + 20,
            "height": mb["height"] + 20})
        page.keyboard.press("Escape")
        page.wait_for_timeout(500)

        aiconfig.update({"provider": "gemini"})
        page.reload()
        page.wait_for_timeout(2000)
        page.locator("button", has_text="Settings").first.click()
        page.wait_for_timeout(600)
        mb = page.locator("#mbox").bounding_box()
        page.screenshot(path=str(OUT / "settings.png"), clip={
            "x": mb["x"] - 10, "y": mb["y"] - 10, "width": mb["width"] + 20,
            "height": mb["height"] + 20})
        page.keyboard.press("Escape")

        page.emulate_media(color_scheme="dark")
        page.goto(base + "/")
        page.wait_for_timeout(2000)
        page.screenshot(path=str(OUT / "library-dark.png"))
        browser.close()
    print(f"screenshots written to {OUT}" + (f"; page errors: {errors}" if errors else ""))


if __name__ == "__main__":
    main()
