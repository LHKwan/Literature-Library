"""Full-text search over the PDFs' text."""
from __future__ import annotations

import threading

from ..text import fast_fold, fold_for_search, join_hyphens
from .attachments import order_files


class SearchMixin:
    """Part of :class:`Library`: full-text search over the PDFs' text."""

    def _load_fulltext(self):
        """Read the search text of every PDF into memory (folded for searching)."""
        texts = {}
        for rec in list(self.records):
            for f in order_files(rec["files"]):  # the paper's own text, not its supplement's
                path = self.text_dir / f"{f['sha1']}.txt"
                if rec["id"] in texts:
                    break
                try:
                    texts[rec["id"]] = (fast_fold(join_hyphens(path.read_text(encoding="utf-8"))), f["sha1"])
                except OSError:
                    continue
        return texts

    def warm_up(self):
        """Load the full-text index in the background (called when the app starts)."""
        def run():
            texts = self._load_fulltext()
            with self.lock:
                if self._fulltext is None:
                    self._fulltext = texts
        threading.Thread(target=run, daemon=True).start()

    def search_fulltext(self, query, limit=500, snippets=80):
        """Search the text of every PDF.

        Parameters
        ----------
        query : str
            Words that must all appear.
        limit : int
            Maximum number of hits.
        snippets : int
            Number of hits that get a snippet of text around the match.

        Returns
        -------
        dict
            Record id -> snippet around the first match ("" beyond ``snippets`` hits).
        """
        words = fold_for_search(query).split()
        if not words:
            return {}
        with self.lock:
            texts = self._fulltext
        if texts is None:
            texts = self._load_fulltext()
            with self.lock:
                self._fulltext = texts
        hits = {}
        for rid, (folded, sha1) in texts.items():
            if all(w in folded for w in words):
                snippet = ""
                if len(hits) < snippets:
                    try:
                        raw = join_hyphens((self.text_dir / f"{sha1}.txt").read_text(encoding="utf-8"))
                    except OSError:
                        raw = ""
                    i = max(fast_fold(raw).find(words[0]), 0)
                    start, end = max(0, i - 90), min(len(raw), i + len(words[0]) + 140)
                    snippet = ("…" if start else "") + raw[start:end] + ("…" if end < len(raw) else "")
                hits[rid] = snippet
                if len(hits) >= limit:
                    break
        return hits
