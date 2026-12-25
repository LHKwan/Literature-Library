"""Repair authors' names: initials without dots, given names filed under the surname."""
from __future__ import annotations

import re

from .text import ascii_fold, clean_ws, fix_accents, is_group, without_marks

# Initials written with two letters in names transliterated from Russian ("A. Yu. Kitaev")
_PAIRS = {"Yu", "Ya", "Ye", "Zh", "Kh", "Ts", "Ch", "Sh"}
_ONE_RE = re.compile(r"[A-Z](?:-[A-Z])?")             # "A", "J-P"
_INITIAL_RE = re.compile(r"[A-Z]\.?(?:-[A-Z]\.?)?")   # with or without dots
# Given names that are not also common surnames: "J." + "Ignacio Cirac" is "J. Ignacio" + "Cirac",
# but "J." + "García Ripoll" is a double surname and stays.
_GIVEN = {"angel", "antonio", "carlos", "eduardo", "enrique", "fernando", "francisco", "guillermo",
          "ignacio", "javier", "joaquin", "jose", "juan", "luis", "manuel", "maria", "pablo",
          "rafael", "ricardo", "sergio"}
# Surnames of two words without a hyphen that Crossref and arXiv cut in two ("S. Das" + "Sarma").
# No rule can tell them from a middle name, so each one is listed: (end of the given names, surname).
_CUT_SURNAMES = {("Das", "Sarma")}


def dot_initials(given):
    """Put the dots after initials (``A Yu`` -> ``A. Yu.``, ``Steven R`` -> ``Steven R.``).

    Parameters
    ----------
    given : str
        Given names.

    Returns
    -------
    str
        The names; words that are not initials are unchanged. ``Yu`` and the like count as
        initials only among single letters without dots, since they are also whole names.
    """
    words = re.sub(r"(?<=[A-Za-z]\.)(?=[A-Z][a-z]?\.)", " ", clean_ws(given)).split(" ")  # "A.Yu."
    bare = any(_ONE_RE.fullmatch(w) for w in words)
    pairs = bare and all(_INITIAL_RE.fullmatch(w) or w in _PAIRS for w in words)
    return " ".join(w.replace("-", ".-") + "." if _ONE_RE.fullmatch(w) or (pairs and w in _PAIRS) else w
                    for w in words)


def tidy_name(person):
    """Repair one author's name.

    Parameters
    ----------
    person : dict
        ``{"given": ..., "family": ...}``.

    Returns
    -------
    dict
        The same, with initials taken out of the surname (``A J Daley``), given names moved
        back from it (``J.`` + ``Ignacio Cirac``), ``'t`` put before it, dots after initials,
        and without HTML and loose accents.
    """
    given, family = (clean_ws(fix_accents(without_marks(person.get(k)))) for k in ("given", "family"))
    whole = clean_ws(f"{given} {family}")
    if is_group(whole):  # also one that was once split into {"given": "{LIGO", "family": "Collaboration}"}
        return {"given": "", "family": whole.strip("{}")}
    words = family.split(" ")
    if not given:
        n = 0
        while n < len(words) - 1 and (_INITIAL_RE.fullmatch(words[n]) or (n and words[n] in _PAIRS)):
            n += 1
        given, words = " ".join(words[:n]), words[n:]
    elif all(_INITIAL_RE.fullmatch(w) for w in given.split(" ")):
        while len(words) > 1 and ascii_fold(words[0]).lower() in _GIVEN:
            given += " " + words.pop(0)
    first, _, last = given.rpartition(" ")
    if (last, " ".join(words)) in _CUT_SURNAMES or (first and last in ("'t", "\u2019t")):   # G. 't Hooft
        given, words = first, [last, *words]
    if re.fullmatch(r"[A-Z]{2,3}", given) and not " ".join(words).isupper():   # "AJ" of "Wakefield AJ"
        given = " ".join(given)
    return {"given": dot_initials(given), "family": " ".join(words)}


def fuller_given(given, other):
    """The longer of two spellings of a person's given names, if one continues the other.

    Parameters
    ----------
    given : str
        The names in use, e.g. ``Steven``.
    other : str
        The same person's elsewhere, e.g. ``Steven R.``.

    Returns
    -------
    str
        ``other`` if it is ``given`` with more names or initials after it, else ``given``.
    """
    split = lambda s: ascii_fold(s).lower().replace(".", " ").split()  # noqa: E731
    mine, theirs = split(given), split(other)
    return dot_initials(other) if mine and len(theirs) > len(mine) and theirs[:len(mine)] == mine else given
