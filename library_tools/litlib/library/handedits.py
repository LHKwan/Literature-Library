"""Bibliographic data corrected by hand; library-wide choices (journal names, file names)."""
from __future__ import annotations

import re

from ..bibtex import braces_match, bibtex
from ..cleanup import abbreviate
from ..itemtypes import DEGREES, EXTRA_FIELDS, STORED, item_kind
from ..finding import find_papers, mistyped_isbn
from ..names import tidy_name
from ..pdfs import ids_from_text
from ..records import authors_text, new_record, same_paper, venue_text
from ..settings import DOI_RE, STATUSES, State, notice, say
from ..text import SUFFIX_RE, bare_doi, clean_projects, clean_tags, clean_ws, is_group, outside_math, similarity, split_name
from .notes import note_name

KEY_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_:.+\-/&']*")   # also "2009CQGra..26p3001B", "DBLP:conf/x/Y20"
RENAMING = ("keep_mine", "all", "off")
TEXT_FIELDS = ("title", "journal", "journal_abbr", "volume", "issue", "pages", "publisher", "edition",
               "isbn", "institution", "event", "version", "howpublished", "note")


def _turned(name):
    """A typed name as "Family, Given" if it was typed as journals print it: "Daley AJ", "van der
    Waals, J. D., Jr."."""
    name = clean_ws(name)
    parts = [p.strip() for p in name.split(",")]
    if len(parts) == 3:
        for suffix, given in ((parts[2], parts[1]), (parts[1], parts[2])):
            if SUFFIX_RE.fullmatch(suffix):
                return f"{parts[0]} {suffix}, {given}"
    m = re.fullmatch(r"(.*[a-z]{2}[^\s,.]*) ((?:[A-Z]\.?[ -]?){1,3})", name)
    if m and "," not in name and not is_group(name) and not re.search(r"(^| )(II|III|IV)$", name):
        return f"{m[1]}, {m[2]}"
    return name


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
            person = tidy_name(split_name(_turned(str(item))), typed="," in str(item))
        if person["family"] or person["given"]:
            if not person["family"]:  # a single word: a family name
                person = {"given": "", "family": person["given"]}
            out.append(person)
    return out


def form_fields(rec):
    """What the form needs to know of a record besides what the list shows.

    Parameters
    ----------
    rec : dict
        Library record, or one just found.

    Returns
    -------
    dict
        ``kind`` and the fields of :meth:`HandEditMixin.edit_meta`; people as lists of
        ``{"given", "family"}``.
    """
    def people(field):
        return [{"given": a.get("given", ""), "family": a.get("family", "")} for a in rec.get(field) or []]
    return {"kind": item_kind(rec), "authors": people("authors"), "editors": people("editors"),
            "editors_only": bool(rec.get("editors_only")), "year": rec.get("year") or "",
            "doi": rec.get("doi", ""), "arxiv": rec.get("arxiv", ""), "url": rec.get("url", ""), "degree": rec.get("degree", ""), "unsure": list(rec.get("altered") or []),
            **{f: rec.get(f) or "" for f in TEXT_FIELDS}}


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
            Any of ``kind`` (see :data:`~litlib.itemtypes.STORED`), ``title``, ``authors``
            and ``editors`` (see :func:`parse_authors`), ``editors_only``, ``year``, ``journal``,
            ``journal_abbr``, ``volume``, ``issue``, ``pages``, ``publisher``, ``edition``,
            ``isbn``, ``institution``, ``degree``, ``event``, ``version``, ``howpublished``, ``note``, ``doi``, ``url``,
            ``key``, ``not_paper``.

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
            new = self._typed_fields(rec, fields)
            key = None
            if "key" in fields:
                key = clean_ws(str(fields["key"] or ""))
                if key == rec.get("key", ""):
                    key = None
                else:
                    self._check_key(rec, key)
            if "journal" in new and "journal_abbr" not in fields and new["journal"] != rec.get("journal", ""):
                new["journal_abbr"] = abbreviate(new["journal"], kind=new.get("type") or rec.get("type"))
            if "type" in new and rec.get("type"):   # a thesis has a school, a book has not
                new = {**{f: "" for f in (*EXTRA_FIELDS, "journal", "journal_abbr", "volume", "issue", "pages", "publisher")}, **new}
            changed = {k: v for k, v in new.items() if v != rec.get(k) and (v or rec.get(k))}
            rec.update(changed)
            for field in EXTRA_FIELDS:
                if not rec.get(field):
                    rec.pop(field, None)
            if "kind" in fields:
                rec["published"] = fields["kind"] != "preprint"
            elif "journal" in changed:
                rec["published"] = bool(rec.get("journal")) or bool(rec.get("published") and rec.get("doi"))
                if rec["published"] and rec.get("type") in (None, "", "preprint"):
                    rec["type"] = "journal-article"
            if changed or key is not None:
                rec["locked"] = True
            if changed:
                rec.pop("file_says", None)   # you have compared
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
                    notice(f"The citation key {old} is now {key}. Links in notes follow; in LaTeX files that cite {old}, change it to {key} too.")
                rec["key"], rec["own_key"] = key, True
                self._move_note(rec, old)   # also from the name it had while it had no key
            self._finalise()
            if key is not None:
                self._rename(False)  # the PDF's name starts with the key
            self.save()
            return {"key": rec.get("key", "")}

    def _typed_fields(self, rec, fields):
        """The typed values that can be stored, cleaned (see :meth:`edit_meta`).

        Raises
        ------
        ValueError
            If one cannot be used.
        """
        new = {}
        for field in TEXT_FIELDS:
            if field in fields:
                new[field] = clean_ws(str(fields[field] or ""))
                if not braces_match(new[field]) and new[field] != rec.get(field):
                    raise ValueError(f"In “{new[field]}” the braces {{ }} do not match, which would break "
                                     "library.bib. Correct them, or leave them out.")
        if new.get("isbn") and new["isbn"] != rec.get("isbn") and mistyped_isbn(new["isbn"]):
            raise ValueError(f"{new['isbn']} is not a valid ISBN: its last digit does not fit the others. "
                             "Compare it with the book, or leave it out.")
        if "title" in new:   # typed as in a .bib file: the braces only protect capitals, which library.bib does anyway
            new["title"] = outside_math(new["title"], lambda s: s if "\\" in s else re.sub(r"(?<=\w)--(?=\w)", "\u2013", re.sub(r"[{}]", "", s)))
        if "title" in new and not new["title"]:
            raise ValueError("The title cannot be empty.")
        if "kind" in fields:
            if fields["kind"] not in STORED:
                raise ValueError("unknown kind of entry")
            if fields["kind"] != item_kind(rec) or not rec.get("type"):   # "monograph" stays one
                new["type"] = STORED[fields["kind"]]
        for field in ("authors", "editors"):
            if field in fields:
                new[field] = parse_authors(fields[field])
        if "editors_only" in fields:
            new["editors_only"] = bool(fields["editors_only"])
        if "degree" in fields:
            new["degree"] = fields["degree"] if fields["degree"] in DEGREES else ""
        if "year" in fields:
            year = clean_ws(str(fields["year"] or ""))
            if year and not (year.isdigit() and 1000 <= int(year) <= 2999):
                raise ValueError(f"“{year}” is not a year.")
            new["year"] = int(year) if year else 0
        if "doi" in fields:
            new["doi"] = self._typed_doi(rec, fields["doi"])
        if "arxiv" in fields:
            typed = clean_ws(str(fields["arxiv"] or ""))
            number = ids_from_text(typed).get("arxiv", "") if typed else ""
            if typed and not number:
                raise ValueError(f"“{typed}” is not an arXiv number: it should look like 2004.09812 or cond-mat/0401257.")
            twin = next((r for r in self.records if number and r is not rec and r.get("arxiv") == number), None)
            if twin:
                raise ValueError(f"{twin.get('key') or 'Another paper'} already has this arXiv number.")
            new["arxiv"] = number
        if "url" in fields:
            new["url"] = clean_ws(str(fields["url"] or ""))
            if new["url"] and not re.match(r"https?://[^\s{}]+$", new["url"]):
                raise ValueError("A link starts with https:// or http:// and has no spaces.")
        return new

    def new_entry(self, fields, tags=(), projects=(), status=""):
        """Add an entry typed by hand, without a PDF.

        Parameters
        ----------
        fields : dict
            See :meth:`edit_meta`; ``title`` is needed. ``unsure``: what is still to be compared with the
            book, if its form was filled in from a catalogue and left as it was.
        tags, projects : sequence of str
            Topics and projects.
        status : str
            Reading status.

        Returns
        -------
        dict
            ``key`` and ``id`` of the entry, and ``notice``: "" or a word about an entry with
            the same title.

        Raises
        ------
        ValueError
            If a value cannot be used; nothing is added then.
        """
        projects = self.check_projects(list(projects))
        with self.lock:
            rec = new_record(link_only=True, tags=clean_tags(list(tags)), projects=clean_projects(projects),
                             reading_status=status if status in STATUSES else "")
            if not clean_ws(str(fields.get("title") or "")):
                raise ValueError("The title cannot be empty.")
            self._typed_fields(rec, fields)   # before anything is added
            if fields.get("key"):
                self._check_key(rec, clean_ws(str(fields["key"])))
            same = next((r for r in self.records if r.get("state") == "ok"
                         and similarity(r.get("title", ""), str(fields["title"])) >= 0.97), None)
            self.records.append(rec)
            try:
                key = self.edit_meta(rec["id"], {"kind": "other", **fields})["key"]
            except Exception:
                self.records.remove(rec)
                raise
            if fields.get("unsure"):
                rec["file_says"] = [clean_ws(str(s)) for s in fields["unsure"]]
            self._check_notices([rec])
            self.save()
            say(f"  added {key}: {rec['title'][:70]}")
            return {"key": key, "id": rec["id"], "notice": "" if same is None else
                    f"Added as {key}. The library also has {same.get('key')} with the same title."}

    def find_online(self, text):
        """Papers that fit a title, an author's name or an ISBN (see :func:`litlib.finding.find_papers`).

        Parameters
        ----------
        text : str
            What was typed.

        Returns
        -------
        dict
            ``missed``: the services that did not answer, in a few words each; ``hits``: list of
            dict with ``title``, ``authors`` (short), ``year``, ``venue``, ``number`` (DOI or arXiv number;
            "" if it has none), ``fields`` for the form and ``key`` ("" unless the library has it).

        Raises
        ------
        ValueError
            If it is an ISBN with a typing mistake.
        """
        if mistyped_isbn(text):
            raise ValueError(f"{clean_ws(text)} is not a valid ISBN: its last digit does not fit the others. "
                             "Compare it with the book.")
        State.offline = State.offline_requested
        out, missed = [], []
        for hit in find_papers(text, missed=missed):
            own = next((r for r in self.records if r.get("state") == "ok" and same_paper(r, hit)), {})
            out.append({"title": hit["title"], "authors": authors_text(hit)[0], "year": hit.get("year") or "",
                        "venue": venue_text(hit), "number": hit.get("doi") or hit.get("arxiv") or "",
                        "doi": hit.get("doi", ""), "arxiv": hit.get("arxiv", ""), "key": own.get("key", ""),
                        "fields": form_fields(hit)})
        return {"hits": out, "missed": missed}

    def _typed_doi(self, rec, value):
        """A DOI typed by hand, without "https://doi.org/"; refused if it cannot be one or
        belongs to another paper."""
        doi = bare_doi(value)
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
            raise ValueError("A key starts with a letter or a digit and holds only letters, digits and _ : . + - / & '")
        low = key.lower()
        if any(r is not rec and (r.get("key") or "").lower() == low for r in self.records):
            raise ValueError(f"{key} is already the key of another paper.")
        for k, ids in (self.db.get("retired_keys") or {}).items():
            if k.lower() == low and not self._stood_for(ids, rec):
                raise ValueError(f"{key} was the key of another paper (you may have cited it): "
                                 "choose another.")
        note = self.notes_dir / note_name(key)
        if note != self.note_path(rec) and (note.exists() or any(r is not rec and self.note_path(r) == note for r in self.records)):
            raise ValueError(f"The notes file {note.name} already exists: choose another key.")
