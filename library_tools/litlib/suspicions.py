"""What looks wrong in an entry or a PDF by itself, without another source to compare with.

The app cannot put these right, since nobody told it what is meant; so it names them, and you decide.
"""
from __future__ import annotations

import datetime as _dt
import re
import unicodedata

from .bibtex import braces_match, unprintable
from .settings import MANY_AUTHORS
from .text import is_group, is_others, other_script, outside_math, squash

_ENOUGH = 3000       # letters of a text before the lack of one means anything
_COMMON = "etaoinsrldcu"   # each is more than 1 letter in 60 in English, French, German, Spanish and Italian
_RARE = 0.002


def in_capitals(title):
    """Whether a title of several words is in capitals only, as some journals print it.

    Parameters
    ----------
    title : str
        May contain ``$...$``.
    """
    words = re.findall(r"[^\W\d_]{2,}", outside_math(title, str, lambda s: ""))
    return len(words) >= 4 and sum(w.isupper() for w in words) >= 0.8 * len(words)   # "A 350 MHz SURVEY OF ..."


def suspicions(rec):
    """What looks wrong in the title, the authors and the year of an entry.

    Parameters
    ----------
    rec : dict
        Identified record.

    Returns
    -------
    list of str
        E.g. ``["a letter was lost in the title"]``; empty if nothing looks wrong.
    """
    out, title = [], rec.get("title") or ""
    names = [f"{a.get('given', '')} {a.get('family', '')}".strip() for a in rec.get("authors") or [] if not is_others(a)]
    if re.search(r"(?:^|\s|\w)\?\w", title):   # also of a formula: "of ?4-theory"
        out.append("a letter was lost in the title")
    for name in names:
        if "?" in name:
            out.append(f"a letter was lost in the name {name}")
    if re.search(r"</?[a-z]{1,8}(\s[^<>|]*)?/?>|&(?:[a-z]{2,8}|#\d+);", title, re.I):
        out.append("the title has the marks of a web page in it")
    if title.replace(r"\$", "").count("$") % 2 or not braces_match(title):
        out.append("a formula in the title does not end")
    if in_capitals(title):
        out.append("the title is in capitals only")
    if re.fullmatch(r"[a-z]+", rec.get("journal") or ""):   # a command of the .bib file that is not known here: "\\jcp"
        out.append(f"the journal is only \u201c{rec['journal']}\u201d")
    if other_script(title):
        out.append("the title is not in Latin letters")
    for text, where in ((title, "the title"), *((name, f"the name {name}") for name in names)):
        stops = "" if other_script(text) else unprintable(text)
        if stops:
            out.append(f"{where} has \u201c{stops}\u201d, which LaTeX may not print")
    few = len(names) <= MANY_AUTHORS   # the lists of large collaborations have namesakes and groups
    seen = [squash(n) for n in names] if few else []
    twice = {n for n, s in zip(names, seen) if s and seen.count(s) > 1}
    if twice:
        out.append(f"{sorted(twice)[0]} is listed twice")
    if rec.get("year") and not 1500 <= int(rec["year"]) <= _dt.date.today().year + 1:
        out.append(f"year {rec['year']}")
    bare = [a["family"] for a in rec.get("authors") or [] if re.fullmatch(r"[^\W\d_][^\W\d_'’-]*", a.get("family") or "") and not a.get("given")
            and not is_others(a) and not is_group(a["family"])]
    if few and bare and len(names) > len(bare):   # one name alone may be how that person signs
        out.append(f"no first name for {bare[0]}")
    return out


def _no_letters(text):
    """How many characters of a text stand for nothing."""
    return sum(unicodedata.category(c) in ("Cc", "Co", "Cn") and c not in "\n\r\t" or c == "\ufffd" for c in text)


def _signs(page):
    """Whether a page has more such characters than the odd formula gives."""
    return _no_letters(page) > 0.02 * len(page)


def text_trouble(pages):
    """Why the text of a PDF cannot be relied on.

    Parameters
    ----------
    pages : list of str
        Text of each page.

    Returns
    -------
    str
        ``"none"`` (a scan), ``"signs"`` (signs instead of letters), ``"letters"`` (a letter is missing throughout)
        or "" if nothing is wrong.
    """
    text = "".join(pages)
    if not pages or len(text.strip()) < 20 * len(pages):
        return "none"
    bad = _no_letters(text)
    if bad > 0.02 * len(text) and 3 * sum(map(_signs, pages)) >= len(pages):   # not one page with a drawing made of signs
        return "signs"
    letters = [c for c in text.lower() if c.isalpha()]
    if len(letters) > _ENOUGH and sum(c.isascii() for c in letters) > 0.9 * len(letters):
        joined = "".join(letters)
        if any(joined.count(c) < _RARE * len(letters) for c in _COMMON):
            return "letters"
    return ""
