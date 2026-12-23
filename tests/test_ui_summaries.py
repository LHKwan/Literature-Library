"""Browser tests of summaries: the claude.ai copy-and-paste flow and one-click API summaries."""
import datetime
import json
import os
import re

import pytest

from helpers import read_saved
from test_ask import gemini  # noqa: F401  (the stand-in Gemini API)

pytestmark = pytest.mark.browser
PLACEHOLDERS = {"Example2024b", "Instance2021", "Mock2022"}  # summaries "from abstract"


@pytest.fixture
def pending_demo(demo_library):
    """The demo library with Mock2022 still waiting for its volume and page."""
    path = demo_library / "library_tools" / "library.json"
    db = json.loads(read_saved(path))
    for rec in db["papers"]:
        if rec["key"] == "Mock2022":
            rec["volume"] = rec["pages"] = ""
            rec["checked"] = datetime.date.today().isoformat()
            rec["added"] = datetime.date.today().isoformat()
    path.write_text(json.dumps(db, indent=2), encoding="utf-8")
    return demo_library


def chat_app(start_app, folder):
    """The app with "claude.ai, by copy and paste" chosen in Settings."""
    app = start_app(folder)
    app.call("/api/ai", {"provider": "chat"})
    return app


def row(page, text):
    return page.locator("tr.paper", has_text=text)


def test_claude_ai_flow_one_paper(demo_library, start_app, open_page):
    ui = open_page(chat_app(start_app, demo_library))
    page = ui.page
    row(page, "Notes on discrete phase spaces").click()
    button = page.locator("tr.details button", has_text="Summarize with claude.ai")
    assert button.count() == 1, "without an API key the button names claude.ai"
    button.click()
    page.wait_for_timeout(600)
    prompt = ui.clipboard()
    assert "Summarise this paper" in prompt and "Notes on discrete phase spaces" in prompt
    dialog = page.locator("#mbox")
    assert "Summary from claude.ai" in dialog.inner_text() and "Notes on discrete phase spaces" in dialog.inner_text()
    assert dialog.locator(".rendered").is_hidden(), "no empty box before a reply is pasted"
    page.locator("#mbox textarea").fill("Discrete Wigner functions on $d \\times d$ grids.")
    page.wait_for_timeout(400)
    page.locator("#mbox button.primary").click()
    page.wait_for_timeout(1200)
    rec = ui.db()["Mock2022"]
    assert rec["summary"].startswith("Discrete Wigner") and rec["summary_source"] == "claude"
    assert "by claude" in row(page, "Notes on discrete phase spaces").inner_text().lower()
    assert not ui.errors


def test_claude_ai_flow_all_placeholders(demo_library, start_app, open_page):
    ui = open_page(chat_app(start_app, demo_library))
    page = ui.page
    page.locator("tr.paper", has=page.locator(".auto", has_text="from abstract")).first.click()
    page.locator("tr.details button", has_text="in one claude.ai chat").click()
    page.wait_for_selector("#modal", state="visible", timeout=15000)
    page.wait_for_timeout(300)
    prompt = ui.clipboard()
    keys = re.findall(r"^=== (\S+)\s*$", prompt, re.M)[1:]  # the first one is the example
    assert set(keys) == PLACEHOLDERS
    reply = "=== Nobody1900\nWho?\n\n" + "\n\n".join(f"=== {k}:\nSummary of {k} with $x^2$." for k in keys[:-1])
    page.locator("#mbox textarea").fill(reply)
    page.wait_for_timeout(400)
    info = page.locator("#mbox").inner_text()
    assert f"{len(keys) - 1} of {len(keys)} summaries found" in info and keys[-1] in info
    assert "no paper here has this key: Nobody1900" in info
    page.locator("#mbox button.primary").click()
    page.wait_for_timeout(1200)
    db = ui.db()
    assert all(db[k]["summary"] == f"Summary of {k} with $x^2$." for k in keys[:-1])
    assert db[keys[-1]]["summary_source"] == "auto", "the missing one keeps its placeholder"


def test_claude_ai_flow_from_reader(demo_library, start_app, open_page):
    ui = open_page(chat_app(start_app, demo_library))
    page = ui.page
    page.locator("tr.paper a.title", has_text="Open quantum systems").click()
    page.locator("#reader .rtabs button", has_text="Details").click()
    page.locator("#reader button", has_text="Summarize with claude.ai").click()
    # the dialog waits for the prompt from the app: wait for it, not a fixed time (slow on CI)
    page.wait_for_selector("#modal", state="visible", timeout=15000)
    assert page.locator("#modal").is_visible(), "the dialog opens above the reader"
    page.locator("#mbox textarea").fill("Reader-made summary.")
    page.wait_for_timeout(400)
    page.locator("#mbox button.primary").click()
    page.wait_for_timeout(1500)
    assert "Reader-made summary." in page.locator("#reader .rpane").inner_text()


def test_api_summaries(pending_demo, start_app, open_page, fake_anthropic):
    base, seen, _ = fake_anthropic
    env = dict(os.environ, ANTHROPIC_API_KEY="sk-test", ANTHROPIC_BASE_URL=base)
    ui = open_page(start_app(pending_demo, env=env))
    page = ui.page
    target = row(page, "Notes on discrete phase spaces")
    assert target.locator(".badge", has_text="volume pending").count() == 1
    target.click()
    page.locator("tr.details button", has_text="Summarize with Claude").click()
    page.wait_for_function("() => [...document.querySelectorAll('tr.paper')].some("
                           "r => r.innerText.includes('Summary number'))", timeout=15000)
    assert "by claude" in row(page, "Notes on discrete phase spaces").inner_text().lower()
    assert ui.db()["Mock2022"]["summary_source"] == "claude-api"

    page.locator("tr.paper", has=page.locator(".auto", has_text="from abstract")).first.click()
    page.locator("tr.details button", has_text="Summarize all").click()
    page.wait_for_function("() => !document.querySelector('tr.paper .auto') || "
                           "![...document.querySelectorAll('tr.paper .auto')].some("
                           "e => e.textContent.includes('from abstract'))", timeout=30000)
    left = [k for k, r in ui.db().items() if r.get("summary_source", "auto") == "auto"]
    assert not left and len(seen) == len(PLACEHOLDERS)
    assert not ui.errors


def test_gemini_summary_with_a_free_key(demo_library, start_app, open_page, gemini):  # noqa: F811
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY")}
    env["GEMINI_BASE_URL"] = gemini.url
    ui = open_page(start_app(demo_library, env=env))
    page = ui.page
    # a key kept in the browser by an earlier version moves to the app and leaves the browser
    page.evaluate("localStorage.setItem('library:geminiKey', 'good-key')")
    page.reload()
    page.wait_for_function("() => localStorage.getItem('library:geminiKey') === null")
    assert "good-key" not in page.content()
    assert ui.app.call("/api/ai", {})[1]["ai"]["active"] == "gemini"
    row(page, "Notes on discrete phase spaces").click()
    page.locator("tr.details button", has_text="Summarize with Gemini").click()
    page.wait_for_function("() => [...document.querySelectorAll('tr.paper')].some("
                           "r => r.innerText.includes('Summarise this paper'))", timeout=15000)
    assert "by gemini" in row(page, "Notes on discrete phase spaces").inner_text().lower()
    assert ui.db()["Mock2022"]["summary_source"] == "gemini"
    assert gemini.posts()[-1][2] == "good-key"
    assert not ui.errors
