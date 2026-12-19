"""Regenerate the screenshots in docs/screenshots from the demo library.

Usage::

    python scripts/shots.py

Runs the app on a temporary copy of examples/demo (the repository is not changed except
for docs/screenshots). Needs ``python -m pip install playwright`` and a browser. MathJax
is loaded from its CDN, so run it online for typeset maths.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _browser import REPO, demo_app, launch  # noqa: E402

OUT = REPO / "docs" / "screenshots"
W, H = 1360, 820


def main():
    """Take every screenshot used by README.md."""
    os.environ.pop("ANTHROPIC_API_KEY", None)  # show the claude.ai flow
    OUT.mkdir(parents=True, exist_ok=True)
    with demo_app() as (base, _root), sync_playwright() as p:
        browser = launch(p)
        ctx = browser.new_context(viewport={"width": W, "height": H}, device_scale_factor=1.5)
        ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=base)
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
        page.locator("#reader >> text=← Library").click()
        page.wait_for_timeout(1500)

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

        page.emulate_media(color_scheme="dark")
        page.goto(base + "/")
        page.wait_for_timeout(2000)
        page.screenshot(path=str(OUT / "library-dark.png"))
        browser.close()
    print(f"screenshots written to {OUT}" + (f"; page errors: {errors}" if errors else ""))


if __name__ == "__main__":
    main()
