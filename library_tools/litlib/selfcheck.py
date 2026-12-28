"""Checks of the app's own work: what it saved against what the services sent, and the BibTeX it writes read back
the way BibTeX does. They use none of the code that they check, so that a fault there is seen here."""
from __future__ import annotations

import html
import re
import unicodedata

from .cleanup import tidy_title
from .settings import MANY_AUTHORS

_KEEP = re.compile(r"[^a-z0-9]+")


# two accents on one letter, as bibtex.py writes them ("\u1ed3")
_STACKED = re.compile(r"\{\\ooalign.*?\\crcr\s*\\[^A-Za-z]\{?([A-Za-z])\}?\\crcr\}\}")


def _letters(text):
    """Latin letters and digits of a text, without tags, TeX commands, accents and signs."""
    text = re.sub(r"<[^<>]*>", "", html.unescape(html.unescape(str(text or ""))))
    text = re.sub(r"\\[A-Za-z]+|\\.", "", _STACKED.sub(r"\1", text).replace(r"\ell", "l"))
    text = "".join({"ß": "ss", "ø": "o", "ł": "l", "đ": "d", "ı": "i", "æ": "ae", "œ": "oe", "ð": "d", "þ": "th"}.get(c, c) for c in text.lower())
    return _KEEP.sub("", unicodedata.normalize("NFKD", text).lower())


def raw_crossref(msg):
    """Titles and names as Crossref sent them, before anything is done to them.

    Parameters
    ----------
    msg : dict
        Its answer about a paper.

    Returns
    -------
    dict
        ``titles`` and ``names`` (lists of str).
    """
    titles, subtitles = ([str(t) for t in msg.get(k) or [] if t] for k in ("title", "subtitle"))
    people = [p for k in ("author", "editor") for p in msg.get(k) or []]
    return {"titles": titles + [a + " " + b for a in titles for b in subtitles],
            "names": [" ".join(str(p.get(k) or "") for k in ("given", "family", "suffix", "name")) for p in people]}


def altered(meta, sources):
    """What an entry has that no source sent.

    Parameters
    ----------
    meta : dict
        The details as they are saved.
    sources : list of dict
        Output of :func:`raw_crossref`, and the same of arXiv.

    Returns
    -------
    list of str
        E.g. ``["title (Crossref: “...”)"]``; empty if all is as some source has it.
    """
    out = []
    titles = [t for s in sources for t in s["titles"] if t]
    titles += [tidy_title(t) for t in titles]   # without what the publisher put in front ("RETRACTED ARTICLE:")
    titles += [re.sub(r"\$\$.*?\$\$", "", t) for t in titles]   # some have each formula twice, as MathML and as TeX
    if titles and _letters(meta.get("title")) not in {_letters(t) for t in titles}:
        out.append(f"title (sent as “{re.sub(r'<[^<>]*>', '', html.unescape(titles[0]))[:120]}”)")
    names = [_letters(n) for s in sources for n in s["names"]]
    for person in meta.get("authors") or []:
        family = _letters(person.get("family"))
        if names and family and family != "others" and not any(family in n for n in names):
            out.append(f"author {person['family']} (in no source)")
    return out


def _without_accents(name):
    """A name without TeX's accents and braces: ``Olgu{\\'\\i}n`` is "Olguin"."""
    name = re.sub(r"\\(?:[A-Za-z](?=\{)|[^A-Za-z\s])\s*\{?\\?([A-Za-z])\}?", r"\1", _STACKED.sub(r"\1", name))
    return name.replace("{", "").replace("}", "")


def _printed_name(name):
    """How BibTeX's styles print "von Last, First" or "First Last": the small-lettered start of a surname, up to its last
    word but one, is the "von" part, and a hyphen after it is lost."""
    parts, depth, start = [], 0, 0
    for i, ch in enumerate(name):
        depth += (ch == "{") - (ch == "}")
        if ch == "," and not depth:
            parts.append(name[start:i].strip())
            start = i + 1
    parts.append(name[start:].strip())
    if len(parts) == 1:
        return parts[0]
    pieces, depth, at = [], 0, 0   # words of the surname, also those joined by a hyphen
    for i, ch in enumerate(parts[0]):
        depth += (ch == "{") - (ch == "}")
        if ch in " ~-" and not depth:
            pieces.append(parts[0][at:i + 1])
            at = i + 1
    pieces.append(parts[0][at:])
    small = max((i for i, p in enumerate(pieces[:-1], 1) if p[:1].islower()), default=0)
    von = "".join(pieces[:small])
    family = (von[:-1] + " " if von else "") + "".join(pieces[small:])
    return " ".join(filter(None, (parts[-1], family, *parts[1:-1])))


def misprinted(entry, rec):
    """What a document that cites an entry would show otherwise than the entry has it.

    Parameters
    ----------
    entry : str
        Its BibTeX, as written to library.bib.
    rec : dict
        Library record.

    Returns
    -------
    list of str
        Empty if BibTeX reads the entry as it is meant.
    """
    from .bibfile import describe, read_bib   # it needs metadata.py, which needs this module
    found, unread = read_bib(entry)
    if unread or len(found) != 1:
        return ["the BibTeX entry, which BibTeX cannot read"]
    fields, out = {k: v[0] for k, v in found[0]["fields"].items()}, []
    read = describe(found[0])["meta"]
    if _letters(read["title"]) != _letters(rec.get("title")):
        out.append(f"the title in library.bib (“{read['title'][:80]}”)")
    for name in ("year", "volume", "doi"):
        if name in fields and str(read.get(name) or "").lower() != str(rec.get(name) or "").lower():
            out.append(f"{name} {read.get(name)} in library.bib ({rec.get(name)} here)")
    people = rec.get("authors") or []
    if fields.get("author") and len(people) <= MANY_AUTHORS:
        plain = lambda s: re.sub(r"\s+", " ", re.sub(r"[^a-z0-9-]+", " ", unicodedata.normalize("NFKD", s.replace("\u2010", "-")).encode("ascii", "ignore").decode().lower())).strip()  # noqa: E731
        for name, person in zip(re.split(r"\s+and\s+(?![^{}]*\})", fields["author"]), people):
            meant = f"{person.get('given', '')} {person.get('family', '')}"
            if sorted(plain(_without_accents(_printed_name(name))).split()) != sorted(plain(meant).split()):
                out.append(f"{meant.strip()} is printed as {_printed_name(name)}")
    return out
