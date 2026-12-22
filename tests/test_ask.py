"""The reader's Ask tab: questions about a paper to Gemini, and copying them for another AI
when Gemini cannot answer. A stand-in for the Gemini API runs locally (``GEMINI_BASE_URL``)."""
import json
import os
import threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from helpers import text_pdf
from litlib import ask as ask_mod
from litlib.ask import AskError, ask, copy_prompt, models

MODELS = ["gemini-9.0-flash", "gemini-9.5-flash-lite", "gemini-9.0-flash-lite", "gemini-9.9-flash-lite-preview",
          "gemini-9.5-pro", "text-embedding-9", "gemini-9.5-flash-image"]


class FakeGemini:
    """Answers like the Gemini API. ``fail`` maps a model name (or "*") to (code, status, message)."""

    def __init__(self):
        self.fail, self.requests = {}, []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _send(self, code, body):
                data = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                fake.requests.append(("GET", self.path, self.headers.get("x-goog-api-key"), None))
                self._send(200, {"models": [{"name": "models/" + m, "supportedGenerationMethods":
                                             ["embedContent"] if "embedding" in m else ["generateContent"]} for m in MODELS]})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                model = self.path.split("/models/")[1].split(":")[0]
                fake.requests.append(("POST", model, self.headers.get("x-goog-api-key"), body))
                if self.headers.get("x-goog-api-key") != "good-key":
                    return self._send(400, {"error": {"code": 400, "status": "INVALID_ARGUMENT",
                                                      "message": "API key not valid. Please pass a valid API key."}})
                failure = fake.fail.get(model) or fake.fail.get("*")
                if failure:
                    return self._send(failure[0], {"error": {"code": failure[0], "status": failure[1], "message": failure[2]}})
                question = body["contents"][-1]["parts"][0]["text"].split("\n\n--- The paper ---")[0]
                answer = f"About $E = mc^2$: you asked **{question}** ({len(body['contents'])} parts)."
                self._send(200, {"candidates": [{"content": {"parts": [{"text": "thinking...", "thought": True},
                                                                         {"text": answer}]}}]})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/v1beta"

    def posts(self):
        return [r for r in self.requests if r[0] == "POST"]


@pytest.fixture
def gemini(monkeypatch):
    fake = FakeGemini()
    monkeypatch.setenv("GEMINI_BASE_URL", fake.url)
    ask_mod._models_cache.clear()
    yield fake
    fake.server.shutdown()


REC = {"title": "Truncated Wigner approximation for spins", "authors": [{"given": "J.", "family": "Hartmann"}, {"given": "T.", "family": "Schlegel"}], "year": 2026}


def test_auto_picks_the_newest_free_light_model(gemini):
    assert models("good-key")[:3] == ["gemini-9.5-flash-lite", "gemini-9.0-flash-lite", "gemini-9.0-flash"]
    assert "gemini-9.5-pro" not in models("good-key"), "pro models are not free"
    out = ask("What is TWA?", REC, "The paper text.", "good-key")
    assert out == {"answer": "About $E = mc^2$: you asked **What is TWA?** (1 parts).", "model": "gemini-9.5-flash-lite"}
    method, model, key, body = gemini.posts()[0]
    assert key == "good-key" and "Truncated Wigner" in body["systemInstruction"]["parts"][0]["text"]
    assert body["contents"][0]["parts"][0]["text"].endswith("--- The paper ---\nThe paper text.")


def test_earlier_questions_go_along(gemini):
    history = [{"q": "First?", "a": "One."}, {"q": "Second?", "a": "Two."}]
    out = ask("Third?", REC, "text", "good-key", history)
    assert "(5 parts)" in out["answer"]
    roles = [c["role"] for c in gemini.posts()[0][3]["contents"]]
    assert roles == ["user", "model", "user", "model", "user"]


@pytest.mark.parametrize("failure, kind", [
    ((429, "RESOURCE_EXHAUSTED", "Quota exceeded for metric: generate_content_free_tier_requests"), "limit"),
    ((403, "PERMISSION_DENIED", "This model requires billing to be enabled."), "paid"),
    ((404, "NOT_FOUND", "models/x is not found"), "model"),
])
def test_another_model_is_tried_when_one_is_used_up_or_not_free(gemini, failure, kind):
    gemini.fail["gemini-9.5-flash-lite"] = failure
    out = ask("Q?", REC, "text", "good-key")
    assert out["model"] == "gemini-9.0-flash-lite"
    gemini.fail["*"] = failure
    with pytest.raises(AskError) as err:
        ask("Q?", REC, "text", "good-key")
    assert err.value.kind == kind


def test_a_key_that_is_not_accepted(gemini):
    with pytest.raises(AskError) as err:
        ask("Q?", REC, "text", "old-key", model="gemini-9.0-flash")
    assert err.value.kind == "key" and "aistudio.google.com/apikey" in str(err.value)
    with pytest.raises(AskError) as err:
        ask("Q?", REC, "text", "")
    assert err.value.kind == "key"


def test_a_chosen_model_is_not_swapped(gemini):
    gemini.fail["gemini-9.0-flash"] = (429, "RESOURCE_EXHAUSTED", "Quota exceeded")
    with pytest.raises(AskError) as err:
        ask("Q?", REC, "text", "good-key", model="gemini-9.0-flash")
    assert err.value.kind == "limit" and len(gemini.posts()) == 1


def test_no_connection(monkeypatch):
    monkeypatch.setenv("GEMINI_BASE_URL", "http://127.0.0.1:9/v1beta")
    with pytest.raises(AskError) as err:
        ask("Q?", REC, "text", "good-key", model="gemini-9.0-flash")
    assert err.value.kind == "network"


def test_overloaded_model_moves_on_to_the_next(gemini):
    gemini.fail["gemini-9.5-flash-lite"] = (503, "UNAVAILABLE", "The model is overloaded. Please try again later.")
    out = ask("Q?", REC, "text", "good-key")
    assert out["model"] == "gemini-9.0-flash-lite"
    with pytest.raises(AskError) as err:
        ask("Q?", REC, "text", "good-key", model="gemini-9.5-flash-lite")
    assert err.value.kind == "busy" and "not your limit" in str(err.value)


def test_summary_by_gemini(gemini):
    text = ask_mod.summary(REC, "The paper says TWA works well.", "good-key")
    sent = gemini.posts()[-1][3]["contents"][0]["parts"][0]["text"]
    assert sent.startswith("Summarise this paper") and "TWA works well" in sent and "Hartmann" in sent
    assert "Summarise this paper" in text and "\n" not in text


def test_instructions_name_the_authors_as_the_library_keeps_them():
    text = ask_mod.instructions(REC)
    assert "by J. Hartmann, T. Schlegel (2026)" in text
    assert "by A. Plain" in ask_mod.instructions({"title": "T", "authors": ["A. Plain"]})
    assert " by " not in ask_mod.instructions({"title": "T", "authors": []})


def test_copy_prompt_has_the_question_and_fits_the_websites():
    text = copy_prompt("Why spins?", REC, "x" * (ask_mod.MAX_COPY_CHARS + 50))
    assert "Question: Why spins?" in text and "Truncated Wigner" in text
    assert "(shortened)" in text and text.count("x") <= ask_mod.MAX_COPY_CHARS + 5


# ---------- in the reader ----------

@pytest.fixture
def reader(library, start_app, open_page, gemini):
    text_pdf(library / "papers" / "spins.pdf", [["Truncated Wigner spins", "The paper says TWA works well."]])
    # the whole environment (Windows needs SystemRoot to open sockets), minus any real key
    env = {k: v for k, v in os.environ.items() if k != "GEMINI_API_KEY"}
    env["GEMINI_BASE_URL"] = gemini.url
    app = start_app(library, env=env)
    app.call("/api/ai", {"provider": "gemini"})  # chosen in Settings, without a key yet
    ui = open_page(app, viewport=(1400, 900))
    ui.context.route("https://aistudio.google.com/**", lambda route: route.abort())
    ui.page.locator("tr.paper a.title").first.click()
    ui.page.locator(".rtabs button", has_text="Ask").click()
    return ui


@pytest.mark.browser
def test_ask_tab_with_a_key(reader, gemini):
    page = reader.page
    assert page.locator(".asksetup", has_text="aistudio.google.com/apikey").is_visible()
    page.locator(".asksetup input").fill("good-key")
    page.locator(".asksetup button", has_text="Save").click()
    page.locator("#toast", has_text="Key saved").wait_for()
    assert page.locator(".asksetup").inner_text() == ""
    page.locator(".askform textarea").fill("Does TWA work?")
    page.keyboard.press("Control+Enter")
    turn = page.locator(".askturn").first
    turn.wait_for()
    assert "Does TWA work?" in turn.locator(".askq").inner_text()
    assert "you asked" in turn.inner_text() and turn.locator("strong").count() == 1, "Markdown shown"
    assert "TWA works well" in gemini.posts()[0][3]["contents"][-1]["parts"][0]["text"], "the paper's text went along"
    turn.locator("button", has_text="Add to notes").click()
    page.locator("button", has_text="Added to notes").wait_for()
    notes = "".join(f.read_text(encoding="utf-8") for f in (reader.app.root / "notes").glob("*.md"))
    assert "**Q:** Does TWA work?" in notes and "you asked" in notes
    # a second question carries the first along
    page.locator(".askform textarea").fill("And spins?")
    page.locator(".askform button", has_text="Ask").click()
    page.locator(".askturn").nth(1).wait_for()
    assert "(3 parts)" in page.locator(".askturn").nth(1).inner_text()
    # the conversation stays when switching tabs
    page.locator(".rtabs button", has_text="Notes").click()
    assert "Does TWA work?" in page.locator(".rpane .rendered").inner_text()
    page.locator(".rtabs button", has_text="Ask").click()
    assert page.locator(".askturn").count() == 2
    assert not reader.errors


@pytest.mark.browser
def test_when_gemini_cannot_answer_generate_a_prompt(reader, gemini):
    page = reader.page
    page.locator(".asksetup input").fill("good-key")
    page.locator(".asksetup button", has_text="Save").click()
    page.locator("#toast", has_text="Key saved").wait_for()
    gemini.fail["*"] = (429, "RESOURCE_EXHAUSTED", "Quota exceeded for free tier")
    page.locator(".askform textarea").fill("Why spins?")
    page.locator(".askform button", has_text="Ask").click()
    problem = page.locator(".askproblem")
    problem.wait_for()
    assert "free Gemini limit" in problem.inner_text()
    problem.locator("button", has_text="Generate prompt").click()
    page.locator("#toast", has_text="Prompt copied").wait_for()
    assert len(reader.context.pages) == 1, "no website opened"
    copied = reader.clipboard()
    assert "Question: Why spins?" in copied and "TWA works well" in copied
    assert not reader.errors


@pytest.mark.browser
def test_a_key_google_no_longer_accepts(reader):
    page = reader.page
    page.locator(".asksetup input").fill("old-key")
    page.locator(".asksetup button", has_text="Save").click()
    page.locator("#toast", has_text="Key saved").wait_for()
    page.locator(".askform textarea").fill("Q?")
    page.locator(".askform button", has_text="Ask").click()
    problem = page.locator(".askproblem")
    problem.wait_for()
    assert "did not accept" in problem.inner_text()
    problem.locator("button", has_text="Enter another key").click()
    assert page.locator(".asksetup input").is_visible()
    assert page.locator(".askform button.askcopy", has_text="Generate prompt").count() == 1


@pytest.mark.browser
def test_key_kept_by_the_app_not_the_page(reader):
    page = reader.page
    page.locator(".asksetup input").fill("good-key-1234567890")
    page.locator(".asksetup button", has_text="Save").click()
    page.locator("#toast", has_text="Key saved").wait_for()
    assert page.evaluate("JSON.stringify(localStorage)").find("good-key") < 0, "not in the browser"
    status = reader.app.call("/api/ai", {})[1]["ai"]
    assert status["provider"] == "gemini" and status["gemini"]["set"] and status["gemini"]["end"] == "7890"
    assert "good-key" not in json.dumps(status), "the key never goes back to the page"
    page.reload()
    assert "good-key" not in page.content()
    assert "good-key" not in (reader.app.root / "library_tools" / "library.json").read_text(encoding="utf-8")
    config = Path(os.environ["LITLIB_CONFIG_DIR"]) / "ai.json"
    assert config.exists()
    if os.name != "nt":
        assert config.stat().st_mode & 0o077 == 0, "readable only by the user"
    assert not reader.errors


@pytest.mark.browser
def test_settings_ai_none_keeps_generate_prompt(reader):
    page = reader.page
    page.locator("#reader button", has_text="\u2190 Library").click()
    page.click("header button:has-text('Settings')")
    page.locator("#mbox input[name=aiprovider][value=none]").check()
    page.locator("#toast", has_text="Saved").wait_for()
    assert reader.app.call("/api/ai", {})[1]["ai"]["provider"] == "none"
    page.keyboard.press("Escape")
    page.locator("tr.paper a.title").first.click()
    page.locator(".rtabs button", has_text="Ask").click()
    assert "AI answers are off" in page.locator(".asksetup").inner_text()
    assert page.locator(".askform button", has_text="Ask").is_hidden()
    page.locator(".askform textarea").fill("Why spins?")
    page.keyboard.press("Control+Enter")
    page.locator("#toast", has_text="Prompt copied").wait_for()
    assert "Question: Why spins?" in reader.clipboard()
    assert not reader.errors


@pytest.mark.browser
def test_settings_choose_claude_and_save_its_key(reader):
    page = reader.page
    page.locator("#reader button", has_text="\u2190 Library").click()
    page.click("header button:has-text('Settings')")
    page.locator("#mbox input[name=aiprovider][value=claude]").check()
    page.locator("#mbox .aidetail", has_text="platform.claude.com").wait_for()
    page.locator("#mbox .aidetail input[type=password]").fill("sk-ant-test-abcdefgh")
    page.locator("#mbox .aidetail button", has_text="Save").click()
    page.locator("#mbox .aidetail", has_text="ending \u2026efgh").wait_for()
    ai = reader.app.call("/api/ai", {})[1]["ai"]
    assert ai["active"] == "claude" and ai["claude"]["set"]
    assert not reader.errors


# ---------- Claude ----------

def test_claude_answers_with_the_paper(fake_anthropic, monkeypatch):
    base, seen, _ = fake_anthropic
    monkeypatch.setenv("ANTHROPIC_BASE_URL", base)
    out = ask("Does TWA work?", REC, "The paper says TWA works well.", "sk-test",
              [{"q": "Earlier?", "a": "Yes."}], "auto", provider="claude")
    assert out["answer"] and out["model"] == ask_mod.ANTHROPIC_MODEL
    path, headers, body = seen[-1]
    assert path == "/v1/messages" and headers.get("x-api-key") == "sk-test"
    assert "Truncated Wigner" in body["system"]
    assert [m["role"] for m in body["messages"]] == ["user", "assistant", "user"]
    assert "TWA works well" in body["messages"][-1]["content"]


@pytest.mark.parametrize("code, kind", [(401, "key"), (400, "paid"), (429, "limit"), (529, "busy"), (404, "model")])
def test_claude_errors_explained(fake_anthropic, monkeypatch, code, kind):
    base, _, mode = fake_anthropic
    monkeypatch.setenv("ANTHROPIC_BASE_URL", base)
    mode["code"] = code
    with pytest.raises(AskError) as err:
        ask("Q?", REC, "text", "sk-test", provider="claude")
    assert err.value.kind == kind
