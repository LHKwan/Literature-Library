"""Summaries: Anthropic API (against a fake server), claude.ai prompts, volume-pending checks."""
import datetime

import pytest

import build_library as b
from helpers import text_pdf
from litlib.library import summaries as summaries_mod
from test_ask import gemini  # noqa: F401  (the stand-in Gemini API)

TITLE = "Quantum diffusion in spin chains"
PAPERS = {"10.1/long": ("Wurtz", 2020, TITLE),
          "10.1/short": ("Gibbons", 2004, "Phase space for finite systems"),
          "10.1/gone": ("Polkovnikov", 2010, "Phase space representation of quantum dynamics")}
LINE = "The truncated Wigner approximation samples classical trajectories in phase space."


@pytest.fixture
def summary_library(library, fake_meta, scan):
    """Three papers: one with a long text, one short, one kept without its PDF."""
    fake_meta.papers.update(PAPERS)
    pages = [[TITLE] + [f"{LINE} ({p}.{i})" for i in range(60)] for p in range(12)]
    text_pdf(library / "papers" / "dTWA" / "long.pdf", pages, subject="10.1/long")
    text_pdf(library / "papers" / "dTWA" / "short.pdf", [["Short paper"]], subject="10.1/short")
    text_pdf(library / "papers" / "dTWA" / "gone.pdf", [["Gone"]], subject="10.1/gone")
    lib = scan()
    gone = next(r for r in lib.records if r.get("doi") == "10.1/gone")["files"][0]
    (library / "papers" / gone["folder"] / gone["name"]).unlink()  # renamed by the scan
    lib = scan()
    lib.keep_as_link(next(r["id"] for r in lib.records if r.get("doi") == "10.1/gone"))
    return b.Library(library, library / "library_tools")


@pytest.fixture
def fake_api(fake_anthropic, monkeypatch):
    """The fake Anthropic API, with the program pointed at it."""
    base, seen, mode = fake_anthropic
    monkeypatch.setenv("ANTHROPIC_BASE_URL", base)
    return seen, mode


def rec_by(lib, doi):
    return next(r for r in lib.records if r.get("doi") == doi)


def test_no_key_gives_setup_hint(summary_library):
    with pytest.raises(b.SummaryError, match="API key"):
        summary_library.summarize([rec_by(summary_library, "10.1/long")["id"]])


def test_api_summary_saved_and_request_correct(summary_library, fake_api, monkeypatch):
    seen, _ = fake_api
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-123")
    lib = summary_library
    rec = rec_by(lib, "10.1/long")
    assert lib.summarize([rec["id"]])["done"] == 1
    assert rec["summary"].startswith("Summary number") and rec["summary_source"] == "claude-api"
    path, headers, body = seen[-1]
    assert path == "/v1/messages"
    assert headers.get("x-api-key") == "sk-test-123"
    assert body["model"] == b.ANTHROPIC_MODEL
    prompt = body["messages"][0]["content"]
    assert TITLE in prompt and len(prompt) > 20000, "prompt holds the title and the paper"
    assert len(prompt) < b.SUMMARY_CHARS + 3000
    row = next(r for r in lib.rows()["papers"] if r["id"] == rec["id"])
    assert row["summary_by_claude"] and not row["summary_auto"]
    reloaded = b.Library(lib.root, lib.tools)
    assert rec_by(reloaded, "10.1/long")["summary_source"] == "claude-api", "saved to disk"


def test_prompt_is_capped(summary_library):
    """Long papers are shortened in the middle, keeping the start and the conclusions."""
    lib = summary_library
    rec = rec_by(lib, "10.1/long")
    text = lib._paper_text(rec)
    prompt = b.make_summary_prompt(rec, text, limit=10_000)
    assert len(text) > 50_000
    assert "(shortened)" in prompt and len(prompt) < 10_000 + 3000
    assert text[:200] in prompt and text[-200:] in prompt


def test_paper_without_pdf_uses_abstract(summary_library, fake_api, monkeypatch):
    seen, _ = fake_api
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    summary_library.summarize([rec_by(summary_library, "10.1/gone")["id"]])
    assert "No PDF is available" in seen[-1][2]["messages"][0]["content"]


@pytest.mark.parametrize("code, words", [(401, "did not accept"), (400, "credit is used up")])
def test_api_errors_explained(summary_library, fake_api, monkeypatch, code, words):
    _, mode = fake_api
    mode["code"] = code
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    with pytest.raises(b.SummaryError, match=words):
        summary_library.summarize([rec_by(summary_library, "10.1/long")["id"]])


def test_unreachable_api_explained(summary_library, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:9")
    with pytest.raises(b.SummaryError, match="Could not reach"):
        summary_library.summarize([rec_by(summary_library, "10.1/long")["id"]])


def test_all_placeholders_summarised(summary_library, fake_api, monkeypatch):
    seen, _ = fake_api
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    lib = summary_library
    waiting = [r for r in lib.records if r.get("state") == "ok"
               and r.get("summary_source", "auto") == "auto"]
    assert len(waiting) == 3
    assert lib.summarize("placeholders")["done"] == 3 and len(seen) == 3
    assert all(r.get("summary_source") == "claude-api" for r in waiting)


def test_gemini_summaries_free_key(summary_library, gemini, monkeypatch):  # noqa: F811
    lib = summary_library
    rec = rec_by(lib, "10.1/long")
    assert lib.summarize([rec["id"]], gemini_key="good-key")["done"] == 1
    assert rec["summary_source"] == "gemini" and "Summarise this paper" in rec["summary"]
    sent = gemini.posts()[-1][3]["contents"][0]["parts"][0]["text"]
    assert TITLE in sent and LINE in sent, "the paper's text went along"
    row = next(r for r in lib.rows()["papers"] if r["id"] == rec["id"])
    assert row["summary_by"] == "Gemini" and not row["summary_by_claude"]
    # the free limit per minute: wait once, then go on
    gemini.fail["*"] = (429, "RESOURCE_EXHAUSTED", "Quota exceeded for requests per minute")
    waits = []
    monkeypatch.setattr(summaries_mod.time, "sleep", lambda s: (waits.append(s), gemini.fail.clear()))
    assert lib.summarize("placeholders", gemini_key="good-key")["done"] == 2
    assert waits == [summaries_mod.GEMINI_WAIT]
    # a key Google no longer accepts: a readable reason, nothing changed
    with pytest.raises(b.SummaryError, match="did not accept"):
        lib.summarize([rec["id"]], gemini_key="old-key")


def test_claude_ai_prompt_and_pasted_replies(summary_library):
    lib = summary_library
    one = lib.chat_prompt([rec_by(lib, "10.1/long")["id"]])
    assert TITLE in one["prompt"] and len(one["papers"]) == 1
    assert len(one["prompt"]) < b.PASTE_CHARS + 3000
    many = lib.chat_prompt("placeholders")
    keys = [p["key"] for p in many["papers"]]
    assert len(keys) == 3 and all(k in many["prompt"] for k in keys)
    items = [{"id": p["id"], "summary": f"Pasted summary of {p['key']}."} for p in many["papers"]]
    items.append({"id": many["papers"][0]["id"], "summary": "  "})  # blank replies are skipped
    assert lib.set_summaries(items) == 3
    assert all(r["summary_source"] == "claude" for r in lib.records if r.get("state") == "ok")
    with pytest.raises(ValueError, match="No paper needs"):
        lib.chat_prompt("placeholders")


def test_volume_pending_checked_weekly(library, fake_meta, scan):
    fake_meta.papers["10.1/vp"] = ("Hiranandani", 2026, "Quantum Fisher information via TWA")
    text_pdf(library / "papers" / "P" / "vp.pdf", [["x"]], subject="10.1/vp")
    lib = scan()
    rec = lib.records[0]
    rec["volume"] = rec["pages"] = ""
    rec["checked"] = None
    rec["added"] = (datetime.date.today() - datetime.timedelta(days=3)).isoformat()
    lib.save()
    assert b.volume_pending(rec)
    assert next(r for r in lib.rows()["papers"] if r["id"] == rec["id"])["volume_pending"]
    fake_meta.calls.clear()
    lib.scan(rename=False)
    assert not fake_meta.calls, "not checked again within a week"

    lib = b.Library(library, library / "library_tools")
    lib.records[0]["added"] = (datetime.date.today() - datetime.timedelta(days=8)).isoformat()
    lib.save()
    lib.scan(rename=False)
    rec = lib.records[0]
    assert fake_meta.calls == ["10.1/vp"]
    assert rec["volume"] == "1" and rec["pages"] == "1" and not b.volume_pending(rec)
    lib.scan(rename=False)
    assert len(fake_meta.calls) == 1, "complete papers are not checked again"
