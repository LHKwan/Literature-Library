"""Full-text search over the PDFs' text and the comments typed into them."""
from __future__ import annotations

import re
import threading

from ..text import clean_ws, fast_fold, latex_to_plain, plain_quotes, tidy_pdf_text
from .attachments import is_attachment, order_files


def search_terms(query):
    """The words and "quoted phrases" of a search.

    Parameters
    ----------
    query : str
        What was typed; straight and curly quotation marks are the same, and a phrase whose
        second mark is still missing runs to the end.

    Returns
    -------
    list of str
        Folded terms (lower case, no accents); a phrase has single spaces between its words.
    """
    terms = []
    for phrase, word in re.findall(r'"([^"]*)"?|([^\s"]+)', plain_quotes(query)):
        term = clean_ws(fast_fold(latex_to_plain(phrase or word)))
        if term and term not in terms:
            terms.append(term)
    return terms


def _find(term, folded):
    """Position of a term in folded text (-1 if absent); any white space separates words."""
    if " " not in term:
        return folded.find(term)
    if not all(word in folded for word in term.split()):
        return -1  # much faster than the pattern
    m = re.search(r"\s+".join(map(re.escape, term.split())), folded)
    return m.start() if m else -1


class SearchMixin:
    """Part of :class:`Library`: full-text search over the PDFs' text."""

    def _search_text(self, rec, sha1):
        """A paper's text as searched: that of one PDF, then the comments in all of them."""
        try:
            text = (self.text_dir / f"{sha1}.txt").read_text(encoding="utf-8")
        except OSError:
            text = ""
        return tidy_pdf_text(text) + "\n" + self.comments(rec)

    def _load_fulltext(self, known=None):
        """Read the search text of the PDFs into memory (folded for searching).

        Parameters
        ----------
        known : dict, optional
            What was read before: only papers whose files changed since are read again.

        Returns
        -------
        dict
            Record id -> ``(files, [(text, file), ...])``, where ``files`` says which ones they are.
        """
        texts = {}
        for rec in list(self.records):
            files = order_files(rec["files"])
            which = [(f["sha1"], is_attachment(f)) for f in files]
            if known and known.get(rec["id"], ((),))[0] == which:
                texts[rec["id"]] = known[rec["id"]]
                continue
            own, parts = None, []
            for f in files:  # one PDF of the paper itself, then its supplements
                if (own is None or is_attachment(f)) and (self.text_dir / f"{f['sha1']}.txt").exists():
                    own = own or f
                    parts.append((fast_fold(self._search_text(rec, f["sha1"])), f))
            texts[rec["id"]] = (which, parts)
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
        """Search the text of every PDF, and the comments in them.

        Parameters
        ----------
        query : str
            Words and "quoted phrases" that must all appear.
        limit : int
            Maximum number of hits.
        snippets : int
            Number of hits that get a snippet of text around the match.

        Returns
        -------
        dict
            Record id -> snippet around the first match ("" beyond ``snippets`` hits).
        """
        terms = search_terms(query)
        if not terms:
            return {}
        with self.lock:
            known = self._fulltext
        texts = self._load_fulltext(known)
        with self.lock:
            if self._fulltext is known:   # else a change meanwhile asks for a new reading
                self._fulltext = texts
        records = {r["id"]: r for r in list(self.records)}
        hits = {}
        for rid, (_, parts) in texts.items():
            at = [-1]
            for folded, f in parts:
                at = [_find(term, folded) for term in terms]
                if min(at) >= 0:
                    break
            if min(at) < 0 or rid not in records:
                continue
            hits[rid] = ""
            if len(hits) <= snippets:
                hits[rid] = ("In " + f["name"] + ": " if is_attachment(f) else "") + self._snippet(
                    self._search_text(records[rid], f["sha1"]), at[0], len(terms[0]))
            if len(hits) >= limit:
                break
        return hits

    @staticmethod
    def _snippet(raw, at, length):
        """Text around a match, given its position in the folded text (whose length differs a
        little from the text's own)."""
        i = min(at, len(raw))
        for _ in range(4):
            drift = at - len(fast_fold(raw[:i]))
            if not drift:
                break
            i = max(0, min(len(raw), i + drift))
        line = raw.rfind("\n", 0, i) + 1  # a comment is shown from its own start if it is near
        start = line if i - line <= 90 else i - 90
        end = min(len(raw), i + length + 140)
        return ("…" if start else "") + raw[start:end] + ("…" if end < len(raw) else "")
