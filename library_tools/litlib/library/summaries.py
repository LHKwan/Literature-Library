"""Summaries written by Claude (API or claude.ai copy and paste)."""
from __future__ import annotations

import os

from ..metadata import SummaryError, claude_summary, make_summaries_prompt, make_summary_prompt
from ..pdfs import full_text
from ..settings import NO_KEY_MESSAGE, PASTE_CHARS, say
from ..text import join_hyphens
from .attachments import order_files


class SummaryMixin:
    """Part of :class:`Library`: summaries written by Claude (API or claude.ai copy and paste)."""

    def _paper_text(self, rec):
        """A paper's full text from the search cache (or its PDF), or "" if it has none."""
        for f in order_files(rec["files"]):  # the paper's own PDF, not its supplement
            cached = self.text_dir / f"{f['sha1']}.txt"
            if cached.exists():
                return join_hyphens(cached.read_text(encoding="utf-8"))
            path = self.papers / f["folder"] / f["name"]
            if path.exists():
                return full_text(path)
        return ""

    def file_text(self, rid, sha1=""):
        """The text of one of a paper's PDFs (by default its own one), for questions about it.

        Parameters
        ----------
        rid : str
            Record id.
        sha1 : str
            Which PDF ("" for the paper's own, not a supplement).

        Returns
        -------
        tuple of (dict, str)
            The record and the text ("" if no text can be read).
        """
        rec = self.find(rid)
        for f in rec["files"]:
            if sha1 and f["sha1"] == sha1:
                cached = self.text_dir / f"{sha1}.txt"
                if cached.exists():
                    return rec, join_hyphens(cached.read_text(encoding="utf-8"))
                path = self.papers / f["folder"] / f["name"]
                return rec, full_text(path) if path.exists() else ""
        return rec, self._paper_text(rec)

    def _summary_targets(self, ids):
        """Records named by ids, or every paper whose summary is still a placeholder."""
        if ids == "placeholders":
            return [r for r in self.records if r.get("state") == "ok"
                    and r.get("summary_source", "auto") == "auto"]
        if not isinstance(ids, list) or not ids:
            raise ValueError("No papers given.")
        return [self.find(rid) for rid in ids]

    def chat_prompt(self, ids):
        """A prompt to paste into a claude.ai chat, which then writes the summaries.

        Parameters
        ----------
        ids : list of str or "placeholders"
            Record ids, or every paper whose summary is still the start of its abstract.

        Returns
        -------
        dict
            ``prompt`` and ``papers`` (id, key and title of each paper in it).
        """
        with self.lock:
            recs = self._summary_targets(ids)
            if not recs:
                raise ValueError("No paper needs a summary.")
            items = [(rec.get("key") or rec["id"], rec, self._paper_text(rec)) for rec in recs]
        if len(items) == 1:
            prompt = make_summary_prompt(items[0][1], items[0][2], PASTE_CHARS)
        else:
            prompt = make_summaries_prompt(items)
        return {"prompt": prompt,
                "papers": [{"id": r["id"], "key": k, "title": r["title"]} for k, r, _ in items]}

    def set_summaries(self, items):
        """Save summaries written by Claude in a chat (pasted into the page).

        Parameters
        ----------
        items : list of dict
            ``id`` and ``summary`` of each paper.

        Returns
        -------
        int
            Number of summaries saved.
        """
        with self.lock:
            done = 0
            for item in items:
                text = str(item.get("summary", "")).replace("\r\n", "\n").strip()
                if not text:
                    continue
                rec = self.find(str(item.get("id", "")))
                rec["summary"], rec["summary_source"] = text, "claude"
                done += 1
            if done:
                self.save()
            return done

    def summarize(self, ids):
        """Have Claude write the summaries of some papers (needs ANTHROPIC_API_KEY).

        Parameters
        ----------
        ids : list of str or "placeholders"
            Record ids, or "placeholders" for every paper whose summary is still the
            start of its abstract.

        Returns
        -------
        dict
            ``done``: number of summaries written.

        Raises
        ------
        SummaryError
            If there is no API key, or a request fails (summaries written before it stay).
        """
        api_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
        if not api_key:
            raise SummaryError(NO_KEY_MESSAGE)
        with self.lock:
            todo = []
            for rec in self._summary_targets(ids):
                rid = rec["id"]
                todo.append((rid, {k: rec.get(k) for k in ("title", "authors", "editors_only", "year",
                                                         "journal", "journal_abbr", "arxiv", "abstract")},
                             self._paper_text(rec), rec.get("key") or rec["title"][:50]))
        done = 0
        for rid, info, text, label in todo:
            say(f"  asking Claude to summarise {label} ...")
            summary = claude_summary(info, text, api_key)  # slow: the library stays usable
            with self.lock:
                rec = self.find(rid)
                rec["summary"], rec["summary_source"] = summary, "claude-api"
                self.save()
            done += 1
        say(f"  {done} summar{'y' if done == 1 else 'ies'} written by Claude")
        return {"done": done}
