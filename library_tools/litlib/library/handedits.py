"""Bibliographic data corrected by hand; library-wide choices (journal names, file names)."""
from __future__ import annotations

import re

from ..cleanup import abbreviate
from ..text import clean_ws, split_name

KEY_RE = re.compile(r"[A-Za-z][A-Za-z0-9_:.+\-]*")
RENAMING = ("keep_mine", "all", "off")
TEXT_FIELDS = ("title", "journal", "journal_abbr", "volume", "pages")


def parse_authors(value):
    """Authors typed by hand: one per line (or separated by ";" or " and ").

    Parameters
    ----------
    value : str or list
        ``"Alexei Kitaev"``, ``"Daley, A. J."``... or a list of such strings or of
        ``{"given", "family"}`` dicts.

    Returns
    -------
    list of dict
        ``{"given": ..., "family": ...}`` per author.
    """
    if isinstance(value, str):
        value = re.split(r"\n|;|\s+and\s+", value)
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
            ``journal``, ``journal_abbr``, ``volume``, ``pages``, ``key``, ``not_paper``.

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
            if "title" in new and not new["title"]:
                raise ValueError("The title cannot be empty.")
            if "authors" in fields:
                new["authors"] = parse_authors(fields["authors"])
            if "year" in fields:
                year = clean_ws(str(fields["year"] or ""))
                if year and not (year.isdigit() and 1000 <= int(year) <= 2999):
                    raise ValueError(f"“{year}” is not a year.")
                new["year"] = int(year) if year else 0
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
            if key is not None:
                old = rec.get("key", "")
                retired = self.db.setdefault("retired_keys", {})
                for k in [k for k in retired if k.lower() == key.lower()]:
                    del retired[k]
                if old:
                    self._retire_key(old, rec)  # a key you may have cited is never given to another paper
                rec["key"] = key
                if old:
                    self._move_note(rec, old)
            self._finalise()
            self.save()
            return {"key": rec.get("key", "")}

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
