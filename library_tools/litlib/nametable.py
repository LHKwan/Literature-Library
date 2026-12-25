"""Which words are given names and which begin a surname of two words, counted in INSPIRE's list of authors."""
from __future__ import annotations

from functools import lru_cache

from .settings import PROGRAM_DIR

NAMES_FILE = PROGRAM_DIR / "data" / "author-names.txt"   # made by scripts/author_names.py


@lru_cache(maxsize=1)
def _table():
    """``{kind: words}`` of the file, in lower case without accents (empty if it cannot be read)."""
    table = {}
    try:
        lines = NAMES_FILE.read_text(encoding="utf-8").splitlines()
    except OSError:
        return table
    for line in lines:
        kind, _, words = line.partition(":")
        if not line.startswith("#"):
            table[kind] = frozenset(words.split())
    return table


def is_given(word):
    """Whether a word is a given name and hardly ever the start of a surname ("ignacio", not "martin")."""
    return word in _table().get("given", ())


def starts_surname(word, sure=False):
    """Whether a word between two others belongs to the surname: "garcia" in Juan García Ripoll.

    Parameters
    ----------
    word : str
        In lower case, without accents.
    sure : bool
        Only words that are hardly ever a middle name, to correct "Juan García" + "Ripoll", as
        a journal has split it. ("J. García" + "Ripoll" needs less: a middle name is hardly
        ever written out after an initial.)

    Returns
    -------
    bool
        False for a word that is not in the table.
    """
    return word in _table().get("surname", ()) or (not sure and word in _table().get("often surname", ()))
