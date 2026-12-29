"""What INSPIRE knows of an entry and Crossref does not say: who are editors, "Jr.", the collaboration, and small letters in a title.

INSPIRE only adds here: a name or a word is never exchanged for another one, see :mod:`litlib.crosscheck` for what the two disagree about.
"""
from __future__ import annotations

from .cleanup import recased, surname_key, tidy_title
from .names import tidy_name
from .settings import BOOK_TYPES, MANY_AUTHORS
from .suspicions import in_capitals
from .text import is_group, is_others, without_suffix


def _key(person):
    return surname_key(without_suffix(person.get("family", "")))


def all_editors(people, theirs):
    """Whether INSPIRE has all these people as editors of a book, and no author among them.

    Parameters
    ----------
    people : list of dict
        Of the entry.
    theirs : dict
        See :func:`~litlib.citations.inspire_records`.
    """
    editors = {_key(a) for a in theirs.get("editors") or []}
    return bool(people) and all(_key(a) in editors for a in people if not is_others(a))


def _with_suffix(people, theirs):
    """The people with the "Jr." or "III" that INSPIRE has, where both name the same ones in the same order."""
    theirs = [tidy_name(a) for a in theirs]
    if len(people) != len(theirs) or [_key(a) for a in people] != [_key(a) for a in theirs]:
        return people
    lacks = lambda a: without_suffix(a["family"]) == a["family"]  # noqa: E731
    same = lambda a, b: a.get("given", "")[:1].lower() == b.get("given", "")[:1].lower()  # noqa: E731
    return [{**a, "family": without_suffix(b["family"]) == b["family"] and a["family"] or a["family"] + b["family"][len(without_suffix(b["family"])):]}
            if a.get("given") and lacks(a) and not lacks(b) and same(a, b) else a for a, b in zip(people, theirs)]


def complete_people(rec, theirs):
    """Add to an entry what INSPIRE knows of its people, and the small letters of a title printed in capitals (in place).

    Parameters
    ----------
    rec : dict
        Identified record.
    theirs : dict
        INSPIRE's record of it, empty if it has none.

    Returns
    -------
    str
        What was added, in words; "" if nothing.
    """
    people, said = rec.get("authors") or [], []
    if rec.get("type") in BOOK_TYPES and not rec.get("editors_only") and all_editors(people, theirs):
        rec["editors_only"] = True
        said.append("its people are editors")
    named = _with_suffix(people, theirs.get("authors") or [])
    if named != people:
        rec["authors"] = named
        said.append("“Jr.” or the like in a name")
    groups = theirs.get("groups") or []
    if len(named) > MANY_AUTHORS and groups and not any(is_group(a.get("family", "")) for a in named):
        rec["authors"] = named + [{"given": "", "family": g} for g in groups]
        said.append(" and ".join(groups))
    if in_capitals(rec.get("title") or ""):
        small = next((t for t in theirs.get("titles") or [] if not in_capitals(t) and recased(rec["title"], t)), "")
        if small:
            rec["title"] = tidy_title(recased(rec["title"], small))
            said.append("small letters in the title")
    return ", ".join(said)
