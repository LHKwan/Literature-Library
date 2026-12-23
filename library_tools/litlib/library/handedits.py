"""Bibliographic data corrected by hand; library-wide choices (journal names, file names)."""
from __future__ import annotations

import re

from ..bibtex import braces_match, bibtex
from ..cleanup import abbreviate
from ..settings import DOI_RE
from ..text import clean_ws, split_name

KEY_RE = re.compile(r"[A-Za-z][A-Za-z0-9_:.+\-]*")
RENAMING = ("keep_mine", "all", "off")
TEXT_FIELDS = ("title", "journal", "journal_abbr", "volume", "pages")


def parse_authors(value):
    """Authors typed by hand: one per line (or separated by ";" or " and ").

    Parameters
    ----------
    value : str or list
        ``"Alexei Kitaev"``, ``"Daley, A. J."``, ``"LIGO Scientific Collaboration"``,
        ``"{Any Name Kept Whole}"``... or a list of such strings or of
        ``{"given", "family"}`` dicts.

    Returns
    -------
    list of dict
        ``{"given": ..., "family": ...}`` per author.
    """
    if isinstance(value, str):
        # "and" inside braces belongs to the name: {Fermi and LAT Collaboration}
        value = re.split(r"\n|;|\s+and\s+(?![^{}\n]*\})", value)
    out = []
    for item in value or []:
        if isinstance(item, dict):
            person = {"given": clean_ws(item.get("given", "")), "family": clean_ws(item.get("family", ""))}
        else:
            person = split_name(str(item))
        if person["family"] or person["given"]:
            if not person["family"]:  # a single word: a family name
                person = {"given": "", "family": person["given"]}
            out.append(person)
    return out


class HandEditMixin:
    """Part of :class:`Library`: corrections by hand that rescans keep."""

    def full_journal(self):
        """Whether BibTeX and the list use full journal names (a Settings choice).

        Returns
        -------
        bool
            True for "Physical Review B", False for "Phys. Rev. B" (the default).
        """
        return self.db.get("journal_names") == "full"

    def set_journal_names(self, style):
        """Choose abbreviated or full journal names.

        Parameters
        ----------
        style : str
            ``"full"`` or ``"abbreviated"``.

        Returns
        -------
        bool
            The new :meth:`full_journal`.
        """
        with self.lock:
            if style == "full":
                self.db["journal_names"] = "full"
            else:
                self.db.pop("journal_names", None)
            self.save()
        return self.full_journal()

    def bibtex_style(self):
        """How BibTeX entries are written (Settings choices).

        Returns
        -------
        dict
            ``eprint``: published papers carry their arXiv number (default True);
            ``latex``: accents are LaTeX commands (default False).
        """
        saved = self.db.get("bibtex") or {}
        return {"eprint": saved.get("eprint", True), "latex": saved.get("latex", False)}

    def set_bibtex_style(self, changes):
        """Change how BibTeX entries are written.

        Parameters
        ----------
        changes : dict
            ``eprint`` and/or ``latex``, true or false (see :meth:`bibtex_style`).

        Returns
        -------
        dict
            The new :meth:`bibtex_style`.
        """
        style = self.bibtex_style()
        if not isinstance(changes, dict) or not all(k in style and isinstance(v, bool)
                                                    for k, v in changes.items()):
            raise ValueError("unknown choice for BibTeX entries")
        with self.lock:
            self.db["bibtex"] = {**style, **changes}
            self.save()
        return self.bibtex_style()

    def bibtex(self, rec):
        """A paper's BibTeX entry in the style chosen in Settings."""
        if not rec.get("key"):   # just identified: the running scan gives it its key at the end
            return ""
        return bibtex(rec, self.full_journal(), **self.bibtex_style())

    def set_macros(self, text):
        """Keep your own LaTeX macros, which the page gives to MathJax.

        Parameters
        ----------
        text : str
            Definitions as in a LaTeX preamble (``\\newcommand``, ``\\def``,
            ``\\DeclareMathOperator``), at most 20 000 characters.

        Returns
        -------
        str
            The text as kept.
        """
        if not isinstance(text, str) or len(text) > 20000:
            raise ValueError("the macros must be text of at most 20 000 characters")
        with self.lock:
            self.db["macros"] = text.strip()
            self.save()
        return self.db["macros"]

    def set_renaming(self, policy):
        """Choose how PDFs are named.

        Parameters
        ----------
        policy : str
            ``"keep_mine"`` (rename to Author2024_Title.pdf, but keep a name you gave a
            PDF yourself; the default), ``"all"`` (rename every PDF) or ``"off"``.

        Returns
        -------
        str
            The policy now in force.
        """
        if policy not in RENAMING:
            raise ValueError(f"unknown choice {policy!r}")
        with self.lock:
            self.db["renaming"] = policy
            self.save()
        return policy

    def edit_meta(self, rid, fields):
        """Correct a paper's title, authors, year, journal, volume, pages or key by hand.

        The entry is then locked: rescans and "check for updates" leave it as typed. An
        unidentified PDF (your own notes, a thesis...) given a title this way becomes an
        entry of its own with a key; marked "not a paper" it is no longer listed as
        unidentified.

        Parameters
        ----------
        rid : str
            Record id.
        fields : dict
            Any of ``title``, ``authors`` (see :func:`parse_authors`), ``year``,
            ``journal``, ``journal_abbr``, ``volume``, ``pages``, ``doi``, ``key``, ``not_paper``.

        Returns
        -------
        dict
            ``key``: the entry's key now.

        Raises
        ------
        ValueError
            If a value cannot be used (the message says why); nothing is changed then.
        """
        with self.lock:
            rec = self.find(rid)
            new = {}
            for field in TEXT_FIELDS:
                if field in fields:
                    new[field] = clean_ws(str(fields[field] or ""))
                    if not braces_match(new[field]) and new[field] != rec.get(field):
                        raise ValueError(f"In “{new[field]}” the braces {{ }} do not match, which would break "
                                         "library.bib. Correct them, or leave them out.")
            if "title" in new and not new["title"]:
                raise ValueError("The title cannot be empty.")
            if "authors" in fields:
                new["authors"] = parse_authors(fields["authors"])
            if "year" in fields:
                year = clean_ws(str(fields["year"] or ""))
                if year and not (year.isdigit() and 1000 <= int(year) <= 2999):
                    raise ValueError(f"“{year}” is not a year.")
                new["year"] = int(year) if year else 0
            if "doi" in fields:
                new["doi"] = self._typed_doi(rec, fields["doi"])
            key = None
            if "key" in fields:
                key = clean_ws(str(fields["key"] or ""))
                if key == rec.get("key", ""):
                    key = None
                else:
                    self._check_key(rec, key)
            if "journal" in new and "journal_abbr" not in fields and new["journal"] != rec.get("journal", ""):
                new["journal_abbr"] = abbreviate(new["journal"])
            changed = {k: v for k, v in new.items() if v != rec.get(k)}
            rec.update(changed)
            if "journal" in changed:
                rec["published"] = bool(rec.get("journal")) or bool(rec.get("published") and rec.get("doi"))
                if rec["published"] and rec.get("type") in (None, "", "preprint"):
                    rec["type"] = "journal-article"
            if changed or key is not None:
                rec["locked"] = True
            if "not_paper" in fields:
                rec["not_paper"] = bool(fields["not_paper"])
                if not rec["not_paper"]:
                    rec.pop("not_paper")
            if rec.get("state") == "unidentified" and changed.get("title") and not rec.get("not_paper"):
                rec["state"] = "ok"  # identified by hand: gets a key and a BibTeX entry
                rec.setdefault("type", "")
                for f in rec["files"]:   # a file only you could name keeps the name you gave it
                    if not f.get("app_name"):
                        f["own_name"] = True
            if key is not None:
                old = rec.get("key", "")
                retired = self.db.setdefault("retired_keys", {})
                for k in [k for k in retired if k.lower() == key.lower()]:
                    del retired[k]
                if old:
                    self._retire_key(old, rec, rec)  # a key you may have cited is never given to another paper
                rec["key"], rec["own_key"] = key, True
                self._move_note(rec, old)   # also from the name it had while it had no key
            self._finalise()
            if key is not None:
                self._rename(False)  # the PDF's name starts with the key
            self.save()
            return {"key": rec.get("key", "")}

    def _typed_doi(self, rec, value):
        """A DOI typed by hand, without "https://doi.org/"; refused if it cannot be one or
        belongs to another paper."""
        doi = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", clean_ws(str(value or "")), flags=re.I)
        if doi and not DOI_RE.fullmatch(doi):
            raise ValueError(f"“{doi}” is not a DOI: it should look like 10.1103/PhysRevB.102.014303.")
        twin = next((r for r in self.records if doi and r is not rec
                     and (r.get("doi") or "").lower() == doi.lower()), None)
        if twin:
            raise ValueError(f"{twin.get('key') or 'Another paper'} already has this DOI.")
        return doi

    def _check_key(self, rec, key):
        """Refuse a key that is malformed or belongs (or belonged) to another paper."""
        if not KEY_RE.fullmatch(key):
            raise ValueError("A key starts with a letter and holds only letters, digits and _ : . + -")
        low = key.lower()
        if any(r is not rec and (r.get("key") or "").lower() == low for r in self.records):
            raise ValueError(f"{key} is already the key of another paper.")
        doi, ax = (rec.get("doi") or "").lower(), rec.get("arxiv") or ""
        for k, ids in (self.db.get("retired_keys") or {}).items():
            mine = (doi and ids.get("doi") == doi) or (ax and ids.get("arxiv") == ax)
            if k.lower() == low and not mine:
                raise ValueError(f"{key} was the key of another paper (you may have cited it): "
                                 "choose another.")
        note = self.notes_dir / f"{key}.md"
        if note.exists() and note != self.note_path(rec):
            raise ValueError(f"The notes file {key}.md already exists: choose another key.")
