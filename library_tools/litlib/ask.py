"""Questions about a paper, answered by Google's Gemini (free API key from Google AI Studio).

The reader's *Ask* tab sends a question with the paper's text; the answer comes back in the
tab. When Gemini cannot answer (no key, a key that stopped working, the free daily limit, a
model that is no longer free), the tab offers to copy the question and the paper's text for
ChatGPT, Gemini or Claude on their websites instead (:func:`copy_prompt`).
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

from .metadata import make_summary_prompt
from .text import clean_ws

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta"
MAX_PAPER_CHARS = 400_000      # about 100k tokens: any paper; free models take 1M
MAX_COPY_CHARS = 120_000       # what fits in the free ChatGPT / Gemini / Claude websites
MAX_HISTORY = 12               # earlier questions and answers sent along (each way)
# Models tried in "auto" mode, by name: the light free ones first ("flash-lite"), then
# "flash". The newest of each is taken from Google's list of models.
PREFERENCE = ("flash-lite", "flash")

_models_cache: dict[str, list[str]] = {}


class AskError(Exception):
    """Gemini could not answer.

    Parameters
    ----------
    message : str
        What went wrong, in plain words.
    kind : str
        "key" (missing or not accepted), "limit" (free limit reached), "paid" (this model or
        key needs billing now), "network" (no connection) or "other".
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


def ask(question, record, text, key, history=(), model="auto"):
    """Ask Gemini a question about a paper.

    Parameters
    ----------
    question : str
        The question.
    record : dict
        The paper's library record (title, authors, year).
    text : str
        The paper's text.
    key : str
        Gemini API key.
    history : sequence of dict
        Earlier ``{"q": question, "a": answer}`` about the same paper, oldest first.
    model : str
        A model name, or "auto" for the best free one (others are tried when one fails
        because of its limit or price).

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
        raise AskError("No Gemini key yet.", "key")
    if not question.strip():
        raise AskError("Type a question first.")
    contents = []
    for turn in list(history)[-MAX_HISTORY:]:
        if turn.get("q") and turn.get("a"):
            contents += [{"role": "user", "parts": [{"text": str(turn["q"])}]},
                         {"role": "model", "parts": [{"text": str(turn["a"])}]}]
    paper = (text or "")[:MAX_PAPER_CHARS] or "(No text could be read from this PDF.)"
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


def summary(record, text, key, model="auto"):
    """Have Gemini write the two- or three-sentence summary of a paper (as Claude would).

    Parameters
    ----------
    record : dict
        Library record (title, authors, year, journal and abstract are used).
    text : str
        The paper's text ("" if it has no PDF: the abstract is used).
    key : str
        Gemini API key.
    model : str
        A model name, or "auto".

    Returns
    -------
    str
        The summary.

    Raises
    ------
    AskError
        If Gemini could not write it.
    """
    body = {"contents": [{"role": "user", "parts": [{"text": make_summary_prompt(record, text)}]}],
            "generationConfig": {"maxOutputTokens": 4096}}
    return clean_ws(generate(body, key, model)[0])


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
    paper = paper[:MAX_COPY_CHARS]
    return (instructions(record) + "\n\nQuestion: " + (question.strip() or "(I will ask below.)") +
            "\n\n--- The paper" + (" (shortened)" if cut else "") + " ---\n" + paper)
