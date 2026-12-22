"""Questions about a paper, answered by Google's Gemini (free API key from Google AI Studio)
or by Claude (Anthropic API key, paid per use).

The reader's *Ask* tab sends a question with the paper's text; the answer comes back in the
tab. When the AI cannot answer (no key, a key that stopped working, the free daily limit, a
model that is no longer free), or none is chosen, the tab copies the question and the
paper's text for ChatGPT, Gemini or Claude on their websites instead (:func:`copy_prompt`).
Which AI is used, and its key, is kept by :mod:`litlib.aiconfig`.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

from .metadata import make_summary_prompt
from .settings import ANTHROPIC_MODEL
from .text import clean_ws

ANTHROPIC_URL = "https://api.anthropic.com"
CLAUDE_MAX_TOKENS = 8000       # room for its thinking and a long answer (paid per token used)
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta"
MAX_PAPER_CHARS = 400_000      # about 100k tokens: any paper; free models take 1M
MAX_COPY_CHARS = 120_000       # what fits in the free ChatGPT / Gemini / Claude websites
MAX_HISTORY = 12               # earlier questions and answers sent along (each way)
# Models tried in "auto" mode, by name: the light free ones first ("flash-lite"), then
# "flash". The newest of each is taken from Google's list of models.
PREFERENCE = ("flash-lite", "flash")

_models_cache: dict[str, list[str]] = {}


class AskError(Exception):
    """The AI could not answer.

    Parameters
    ----------
    message : str
        What went wrong, in plain words.
    kind : str
        "key" (missing or not accepted), "limit" (free limit reached), "paid" (this model or
        key needs billing now, or the Anthropic credit is used up), "model" (no such model),
        "busy" (the servers are overloaded), "network" (no connection) or "other".
    """

    def __init__(self, message, kind="other"):
        super().__init__(message)
        self.kind = kind


def base_url():
    """Address of the Gemini API (tests point ``GEMINI_BASE_URL`` at a stand-in)."""
    return os.environ.get("GEMINI_BASE_URL", GEMINI_URL).rstrip("/")


def _request(path, key, body=None, timeout=120):
    """Call the Gemini API; returns the JSON reply or raises :class:`AskError`."""
    request = urllib.request.Request(
        base_url() + path, data=json.dumps(body).encode() if body is not None else None,
        headers={"x-goog-api-key": key, "content-type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        try:
            error = json.loads(err.read().decode("utf-8")).get("error", {})
        except Exception:
            error = {}
        raise _explain(err.code, error.get("status", ""), error.get("message", "")) from None
    except (urllib.error.URLError, OSError) as err:
        raise AskError(f"Could not reach Gemini (no internet connection?): {err}", "network") from None
    except ValueError:
        raise AskError("Gemini sent an answer that could not be read.") from None


def _explain(code, status, detail):
    """An :class:`AskError` for an error reply of the Gemini API."""
    low = detail.lower()
    if "api key" in low and ("not valid" in low or "invalid" in low or "expired" in low) \
            or status in ("UNAUTHENTICATED",) or code == 401:
        return AskError("Google did not accept the Gemini key. It may have been deleted or "
                        "expired: make a new one at aistudio.google.com/apikey.", "key")
    if code == 429 or status == "RESOURCE_EXHAUSTED":
        if "free" in low and ("limit: 0" in low or "not available" in low):
            return AskError("This Gemini model is no longer free for your key.", "paid")
        return AskError("The free Gemini limit is used up for now (it renews every minute "
                        "and every day).", "limit")
    if code == 403 or status == "PERMISSION_DENIED":
        if "billing" in low or "paid" in low or "free tier" in low:
            return AskError("Gemini now asks for billing for this key or model.", "paid")
        return AskError("Google refused this request" + (f": {detail}" if detail else "."), "key")
    if "billing" in low or "free tier" in low:
        return AskError("Gemini now asks for billing for this key or model.", "paid")
    if code == 404:
        return AskError("This Gemini model does not exist (any more).", "model")
    if code >= 500:
        return AskError("Google's Gemini servers are overloaded right now (this is not your limit): "
                        "try again in a minute.", "busy")
    return AskError(detail or f"Gemini error {code}.", "other")


def models(key):
    """Names of Gemini models to try, best first (for "auto").

    Parameters
    ----------
    key : str
        Gemini API key.

    Returns
    -------
    list of str
        Model names such as "gemini-3.5-flash-lite", newest first within each kind of
        :data:`PREFERENCE`; previews and experiments last.
    """
    if key in _models_cache:
        return _models_cache[key]
    names, token = [], ""
    for _ in range(10):
        reply = _request("/models?pageSize=200" + (f"&pageToken={token}" if token else ""), key, timeout=30)
        for m in reply.get("models", []):
            if "generateContent" in m.get("supportedGenerationMethods", []):
                names.append(m.get("name", "").split("/")[-1])
        token = reply.get("nextPageToken", "")
        if not token:
            break

    def rank(name):
        kind = 0 if "flash-lite" in name else 1
        odd = any(w in name for w in ("preview", "exp", "image", "audio", "tts", "live", "thinking", "embedding"))
        version = [int(x) if x.isdigit() else 0 for x in name.replace("gemini-", "").split("-")[0].split(".")]
        return (odd, kind, [-v for v in version], name)

    good = sorted((n for n in names if n.startswith("gemini-") and any(f"-{k}" in n for k in PREFERENCE)), key=rank)
    _models_cache[key] = good
    return good


def instructions(record):
    """What the model is told about its job and the paper (title, authors, year)."""
    authors = record.get("authors") or []
    if isinstance(authors, list):  # the library keeps {"given": ..., "family": ...}; plain names work too
        authors = ", ".join(" ".join(filter(None, (a.get("given", ""), a.get("family", "")))) if isinstance(a, dict)
                            else str(a) for a in authors[:8])
    about = f"\"{record.get('title', '')}\"" + (f" by {authors}" if authors else "") + \
        (f" ({record.get('year')})" if record.get("year") else "")
    return ("You help a researcher in physics and mathematics read a paper: " + about + ". Its text, extracted from "
            "the PDF (equations may be garbled), follows the question. Answer from the paper, say "
            "where in it (section, equation, figure) when you can, and say so when the paper does "
            "not answer the question. Be concise. Write mathematics in LaTeX between $...$ or "
            "$$...$$.")


def ask(question, record, text, key, history=(), model="auto", provider="gemini"):
    """Ask Gemini or Claude a question about a paper.

    Parameters
    ----------
    question : str
        The question.
    record : dict
        The paper's library record (title, authors, year).
    text : str
        The paper's text.
    key : str
        API key of the provider.
    history : sequence of dict
        Earlier ``{"q": question, "a": answer}`` about the same paper, oldest first.
    model : str
        A model name; for Gemini "auto" takes the best free one (others are tried when one
        fails because of its limit or price).
    provider : str
        "gemini" or "claude".

    Returns
    -------
    dict
        ``{"answer": str, "model": str}``.

    Raises
    ------
    AskError
        With a readable reason and its kind.
    """
    key = (key or "").strip()
    if not key:
        raise AskError("No " + ("Anthropic API" if provider == "claude" else "Gemini") + " key yet.", "key")
    if not question.strip():
        raise AskError("Type a question first.")
    paper = (text or "")[:MAX_PAPER_CHARS] or "(No text could be read from this PDF.)"
    if provider == "claude":
        messages = []
        for turn in list(history)[-MAX_HISTORY:]:
            if turn.get("q") and turn.get("a"):
                messages += [{"role": "user", "content": str(turn["q"])},
                             {"role": "assistant", "content": str(turn["a"])}]
        messages.append({"role": "user", "content": question.strip() + "\n\n--- The paper ---\n" + paper})
        name = model if model and model != "auto" else ANTHROPIC_MODEL
        return {"answer": claude(messages, key, name, system=instructions(record)), "model": name}
    contents = []
    for turn in list(history)[-MAX_HISTORY:]:
        if turn.get("q") and turn.get("a"):
            contents += [{"role": "user", "parts": [{"text": str(turn["q"])}]},
                         {"role": "model", "parts": [{"text": str(turn["a"])}]}]
    contents.append({"role": "user", "parts": [{"text": question.strip() + "\n\n--- The paper ---\n" + paper}]})
    body = {"systemInstruction": {"parts": [{"text": instructions(record)}]}, "contents": contents,
            "generationConfig": {"maxOutputTokens": 4096}}
    answer, name = generate(body, key, model)
    return {"answer": answer, "model": name}


def generate(body, key, model="auto"):
    """Send a generateContent request, moving on to the next free model when one can't answer.

    Parameters
    ----------
    body : dict
        The request body (systemInstruction, contents, generationConfig).
    key : str
        Gemini API key.
    model : str
        A model name, or "auto": the free models of :func:`models` in turn, the next one
        when a model's limit is used up, it is no longer free, missing or overloaded.

    Returns
    -------
    tuple of (str, str)
        The reply's text and the model that wrote it.

    Raises
    ------
    AskError
        If no model could answer (the last model's reason).
    """
    tried = [model] if model and model != "auto" else (models(key) or ["gemini-flash-lite-latest"])
    last = None
    for name in tried[:4]:
        try:
            reply = _request(f"/models/{name}:generateContent", key, body)
        except AskError as err:
            if err.kind in ("limit", "paid", "model", "busy") and model in ("", "auto"):
                last = err
                continue
            raise
        parts = ((reply.get("candidates") or [{}])[0].get("content") or {}).get("parts", [])
        answer = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
        if not answer:
            reason = (reply.get("candidates") or [{}])[0].get("finishReason", "") or \
                reply.get("promptFeedback", {}).get("blockReason", "")
            raise AskError("Gemini gave no answer" + (f" ({reason.lower()})." if reason else "."))
        return answer, name
    raise last or AskError("No Gemini model could answer.")


def summary(record, text, key, model="auto", provider="gemini"):
    """Have Gemini or Claude write the two- or three-sentence summary of a paper.

    Parameters
    ----------
    record : dict
        Library record (title, authors, year, journal and abstract are used).
    text : str
        The paper's text ("" if it has no PDF: the abstract is used).
    key : str
        API key of the provider.
    model : str
        A model name, or "auto".
    provider : str
        "gemini" or "claude".

    Returns
    -------
    str
        The summary.

    Raises
    ------
    AskError
        If the AI could not write it.
    """
    if provider == "claude":
        name = model if model and model != "auto" else ANTHROPIC_MODEL
        return clean_ws(claude([{"role": "user", "content": make_summary_prompt(record, text)}], key, name))
    body = {"contents": [{"role": "user", "parts": [{"text": make_summary_prompt(record, text)}]}],
            "generationConfig": {"maxOutputTokens": 4096}}
    return clean_ws(generate(body, key, model)[0])


def claude(messages, key, model=ANTHROPIC_MODEL, system=""):
    """Ask Claude through the Anthropic Messages API.

    Parameters
    ----------
    messages : list of dict
        The conversation, ``{"role": "user" | "assistant", "content": str}``, ending with
        the user's turn.
    key : str
        Anthropic API key.
    model : str
        Claude model name.
    system : str
        Instructions for the model ("" for none).

    Returns
    -------
    str
        The reply's text.

    Raises
    ------
    AskError
        With a readable reason and its kind.
    """
    body = {"model": model, "max_tokens": CLAUDE_MAX_TOKENS, "messages": messages}
    if system:
        body["system"] = system
    request = urllib.request.Request(
        os.environ.get("ANTHROPIC_BASE_URL", ANTHROPIC_URL).rstrip("/") + "/v1/messages",
        data=json.dumps(body).encode(),
        headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            reply = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        try:
            detail = json.loads(err.read().decode("utf-8")).get("error", {}).get("message", "")
        except Exception:
            detail = ""
        raise _explain_claude(err.code, detail) from None
    except (urllib.error.URLError, OSError) as err:
        raise AskError(f"Could not reach Claude (no internet connection?): {err}", "network") from None
    except ValueError:
        raise AskError("Claude sent an answer that could not be read.") from None
    if reply.get("stop_reason") == "refusal":
        raise AskError("Claude declined to answer this question.")
    answer = "".join(b.get("text", "") for b in reply.get("content", []) if b.get("type") == "text").strip()
    if not answer:
        raise AskError("Claude gave no answer" + (" (it ran out of room)." if reply.get("stop_reason") == "max_tokens" else "."))
    return answer


def _explain_claude(code, detail):
    """An :class:`AskError` for an error reply of the Anthropic API."""
    low = detail.lower()
    if code == 401:
        return AskError("Anthropic did not accept the API key. It may have been deleted: make a new "
                        "one at platform.claude.com.", "key")
    if "credit balance" in low or "billing" in low:
        return AskError("Your Anthropic credit is used up: add credit at platform.claude.com.", "paid")
    if code == 403:
        return AskError("This API key may not use Claude" + (f": {detail}" if detail else "."), "key")
    if code == 404:
        return AskError("This Claude model does not exist (any more).", "model")
    if code == 429:
        return AskError("Too many requests to Claude: wait a minute and try again.", "limit")
    if code >= 500:
        return AskError("Claude is overloaded right now: try again in a minute.", "busy")
    return AskError(detail or f"Anthropic API error {code}.", "other")


def copy_prompt(question, record, text):
    """The question with the paper's text, to paste into ChatGPT, Gemini or Claude.

    Parameters
    ----------
    question : str
        The question ("" for none yet).
    record : dict
        The paper's library record.
    text : str
        The paper's text.

    Returns
    -------
    str
        Instructions, the question and the paper's text (shortened to fit the websites).
    """
    paper = text or ""
    cut = len(paper) > MAX_COPY_CHARS
    return _to_copy(question, record, paper[:MAX_COPY_CHARS], " (shortened)" if cut else "")


def _to_copy(question, record, paper, note):
    return (instructions(record) + "\n\nQuestion: " + (question.strip() or "(I will ask below.)") +
            f"\n\n--- The paper{note} ---\n" + paper)


def copy_pages(question, record, pages, first=1):
    """:func:`copy_prompt` for a long paper: as many whole pages as fit, from a given one.

    Parameters
    ----------
    question, record
        See :func:`copy_prompt`.
    pages : list of str
        The text of each page.
    first : int
        The page to start from.

    Returns
    -------
    dict
        ``text`` (the prompt), ``first`` and ``last`` (the pages in it) and ``pages`` (how
        many the PDF has).
    """
    first = min(max(first, 1), len(pages))
    last, size = first, len(pages[first - 1])
    while last < len(pages) and size + len(pages[last]) + 1 <= MAX_COPY_CHARS:
        size += len(pages[last]) + 1
        last += 1
    paper = "\n".join(pages[first - 1:last])[:MAX_COPY_CHARS]
    whole = first == 1 and last == len(pages)
    note = "" if whole else f" (pages {first} to {last} of {len(pages)})"
    return {"text": _to_copy(question, record, paper, note), "first": first, "last": last,
            "pages": len(pages)}
