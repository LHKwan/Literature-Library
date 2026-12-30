"""Repair authors' names: initials without dots, given names filed under the surname."""
from __future__ import annotations

import difflib
import re

from .nametable import is_given, starts_surname
from .settings import NAME_PARTICLES
from .text import (SUFFIX_RE, ascii_fold, clean_ws, fix_accents, fold_for_search, is_group,
                   without_marks, without_suffix)

# Initials written with two letters in names transliterated from Russian ("A. Yu. Kitaev")
_PAIRS = {"Yu", "Ya", "Ye", "Zh", "Kh", "Ts", "Ch", "Sh"}
_ONE_RE = re.compile(r"[A-Z](?:-[A-Z])?")             # "A", "J-P"
_INITIAL_RE = re.compile(r"[A-Z]\.?(?:-[A-Z]\.?)?")   # with or without dots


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
    given = re.sub(r"(?<!\S)((?:[A-Z]\.-?)+[A-Z])(?!\S)", r"\1.", clean_ws(given))   # "J.C"
    words = re.sub(r"(?<=[A-Za-z]\.)(?=[A-Z][a-z]?\.)", " ", given).split(" ")  # "A.Yu."
    bare = any(_ONE_RE.fullmatch(w) for w in words)
    pairs = bare and all(_INITIAL_RE.fullmatch(w) or w in _PAIRS for w in words)
    return " ".join(w.replace("-", ".-") + "." if _ONE_RE.fullmatch(w) or (pairs and w in _PAIRS) else w
                    for w in words)


# An "e" or "a" with a cedilla is in no alphabet of names: the Polish letter with an ogonek is meant. Library
# catalogues tie letters together ("Kat\ufe20s\ufe21nel\u02b9son") and write the Russian soft sign, which names in print leave out.
_NO_LETTERS = {0x228: "\u0118", 0x229: "\u0119", **dict.fromkeys([*range(0xfe20, 0xfe30), 0x361, 0x35c, 0x2b9, 0x2ba])}


def tidy_name(person, typed=False):
    """Repair one author's name.

    Parameters
    ----------
    person : dict
        ``{"given": ..., "family": ...}``.
    typed : bool
        Whether a person split the name ("Family, Given"): given names and surname stay apart as typed.

    Returns
    -------
    dict
        The same, with initials taken out of the surname (``A J Daley``), given names moved
        back from it (``J.`` + ``Ignacio Cirac``, ``Juan`` + ``M. Maldacena``), particles moved to it
        (``Carsten van de`` + ``Bruck``), a cut surname put together (``S. Das`` + ``Sarma``,
        see :mod:`~litlib.nametable`), ``'t`` put before it, dots after initials,
        and without HTML and loose accents.
    """
    given, family = (clean_ws(fix_accents(without_marks(person.get(k))).translate(_NO_LETTERS)) for k in ("given", "family"))
    given, family = (re.sub(r"(?<=[^\W\d_]|\.)[\s,*\u2217\u2020\u2021\u00a7\u00b6\u2016]*[*\u2217\u2020\u2021\u00a7\u00b6\u2016]+$", "", n) for n in (given, family))   # marks of footnotes ("Walsh\u2217")
    given = re.sub(r"(?<=\.)(?=['\u2019]t$)", " ", given)   # "G.'t" + "Hooft"
    given, _, suffix = given.rpartition(" ") if SUFFIX_RE.fullmatch(given.rpartition(" ")[2]) and " " in given else (given, "", "")
    given = given.rstrip(",") if suffix else given   # "W. Kent, Jr." + "Ford"
    family = re.sub(r"^((?:[A-Z]\.)+)(?=[A-Z][a-z])", r"\1 ", family)   # "D.Anglin"
    if suffix and without_suffix(family) == family:
        family += " " + suffix
    whole = clean_ws(f"{given} {family}")
    if is_group(whole):  # also one that was once split into {"given": "{LIGO", "family": "Collaboration}"}
        whole = whole.strip("{}")
        return {"given": "", "family": whole if typed else re.sub(r"^The (?=\S+ )", "", whole)}   # one form in every entry
    words = family.split(" ")
    if not given:
        n = 0
        while n < len(words) - 1 and (_INITIAL_RE.fullmatch(words[n]) or (n and words[n] in _PAIRS)):
            n += 1
        given, words = " ".join(words[:n]), words[n:]
    elif not typed and all(_INITIAL_RE.fullmatch(w) for w in given.split(" ")):
        while len(words) > 1 and (_INITIAL_RE.fullmatch(words[0]) or is_given(ascii_fold(words[0]).lower())
                                  or (words[0] in _PAIRS and _INITIAL_RE.fullmatch(given.split(" ")[-1]) and not given.endswith("."))):
            given += " " + words.pop(0)
    elif not typed:
        n = 0
        while n < len(words) - 1 and re.fullmatch(r"[A-Z]\.(?:-?[A-Z]\.)*", words[n]):   # "Juan" + "M. Maldacena"
            n += 1
        given, words = " ".join([given, *words[:n]]), words[n:]
    names = given.split(" ")
    while len(names) > 1 and names[-1].islower() and names[-1] in NAME_PARTICLES:   # "Carsten van de" + "Bruck"
        words.insert(0, names.pop())
    given = " ".join(names)
    first, _, last = given.rpartition(" ")
    initials = all(_INITIAL_RE.fullmatch(w) for w in first.split(" "))
    if first and (last in ("'t", "\u2019t")   # G. 't Hooft
                  or not typed and words[0][:1].isupper() and words[0] != last and starts_surname(ascii_fold(last).lower(), sure=not initials)):
        given, words = first, [last, *words]
    if re.fullmatch(r"[A-Z]{2,3}", given) and not " ".join(words).isupper():   # "AJ" of "Wakefield AJ"
        given = " ".join(given)
    return {"given": dot_initials(given), "family": " ".join(words)}


def _words(name):
    return re.findall(r"[a-z]+", ascii_fold(name).lower())


def is_doubtful(person):
    """Whether the last given name may be the first word of the surname: "Manuel Pavon" + "Valderrama",
    or a particle is among the given names: "Mark de Wild" + "Propitius"."""
    last = person.get("given", "").rpartition(" ")
    if any(w in NAME_PARTICLES for w in last[0].split(" ")[1:]):
        return True
    return bool(last[0]) and len(last[2].strip(".")) > 2 and not is_given(ascii_fold(last[2]).lower())


def whole_surnames(authors, others):
    """Surnames of several words put together as another source has them.

    Parameters
    ----------
    authors, others : list of dict
        The paper's authors here and there.

    Returns
    -------
    list of dict
        ``authors``; a doubtful name (:func:`is_doubtful`) takes the longer surname that the same
        words have in ``others``. No surname gets shorter.
    """
    families = {tuple(_words(o["family"])) for o in others}
    whole = {tuple(sorted(_words(f"{o['given']} {o['family']}"))): o for o in others if o["given"]}
    out = []
    for person in authors:
        given, family = person["given"].split(" "), person["family"]
        for n in range(1, len(given)) if is_doubtful(person) else ():
            longer = " ".join([*given[n:], family])
            if tuple(_words(longer)) in families:
                person = {"given": " ".join(given[:n]), "family": longer}
                break
        else:   # the same words in another order: "Mark Wild" + "de Propitius"
            other = whole.get(tuple(sorted(_words(f"{person['given']} {family}")))) if is_doubtful(person) else None
            if other and len(_words(other["family"])) > len(_words(family)):
                person = dict(other)
        out.append(person)
    return out


def disputed(authors, others):
    """The places in a list of authors where another list of the same people spells a surname a little differently.

    Parameters
    ----------
    authors, others : list of dict
        The paper's authors here (the journal's) and there (arXiv's).

    Returns
    -------
    list of int
        E.g. ``[1]`` for "Gaberdie" and "Gaberdiel" in second place; empty if the lists are not of the same length.
    """
    letters = [["".join(_words(a["family"])) for a in people] for people in (authors, others)]
    return [n for n, (one, two) in enumerate(zip(*letters))
            if one != two and one[:1] == two[:1] and difflib.SequenceMatcher(None, one, two).ratio() >= 0.8] \
        if len(authors) == len(others) else []


def settled(authors, others, text):
    """Surnames as the paper itself prints them, where the journal's record and arXiv's differ a little.

    Parameters
    ----------
    authors, others : list of dict
        The paper's authors as the journal and arXiv have them.
    text : str
        Text of the PDF's first page.

    Returns
    -------
    list of dict
        ``authors``, with the surname of ``others`` in the places of :func:`disputed` where the page
        has that one and not the other.
    """
    printed = None
    out = list(authors)
    for n in disputed(authors, others) if text else ():
        printed = printed or set(_words(fix_accents(text)))
        if set(_words(others[n]["family"])) <= printed and not set(_words(authors[n]["family"])) <= printed:
            out[n] = {**authors[n], "family": others[n]["family"]}
    return out


def is_spelled_out(name, other):
    """Whether ``name`` is ``other`` with "ue" for "ü" and so on ("Luescher", "Lüscher")."""
    spelled = other.lower().translate({0xe4: "ae", 0xf6: "oe", 0xfc: "ue", 0xf8: "oe", 0xe5: "aa"})
    return spelled != other.lower() and fold_for_search(spelled) == fold_for_search(name)


def better_spelled(authors, others):
    """Surnames with the capitals and accents that only another source has: "LeCun" for "Lecun", "García" for "Garcia",
    "Lüscher" for "Luescher".

    Registers lose them, and nobody adds them by mistake.

    Parameters
    ----------
    authors, others : list of dict
        The same people in the same order.

    Returns
    -------
    list of dict
        ``authors`` (unchanged if the lists differ in length).
    """
    def marks(name):
        return len(re.findall(r"(?<=[a-z\u00df-\u024f])[A-Z]", name)) + sum(ord(c) > 0xbf for c in name)

    if len(authors) != len(others):
        return authors
    return [{**a, "family": b["family"]} if a.get("family") != b.get("family") and not b.get("family", "").isupper()
            and (fold_for_search(a.get("family", "")) == fold_for_search(b.get("family", "")) or is_spelled_out(a.get("family", ""), b.get("family", "")))
            and marks(b["family"]) > marks(a["family"])
            else a for a, b in zip(authors, others)]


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
