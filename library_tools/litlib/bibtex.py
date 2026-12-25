"""BibTeX entries."""
from __future__ import annotations

import re
import unicodedata

from .records import journal_name
from .itemtypes import NOT_ARTICLES, bib_kind, item_kind
from .settings import BOOK_TYPES
from .text import is_group, is_others, outside_math

_ACCENTS = {"\u0300": "`", "\u0301": "'", "\u0302": "^", "\u0303": "~", "\u0304": "=", "\u0306": "u",
            "\u0307": ".", "\u0308": '"', "\u030a": "r", "\u030b": "H", "\u030c": "v", "\u0323": "d",
            "\u0327": "c", "\u0328": "k"}
_LETTERS = {"ß": r"{\ss}", "ø": r"{\o}", "Ø": r"{\O}", "ł": r"{\l}", "Ł": r"{\L}", "æ": r"{\ae}",
            "Æ": r"{\AE}", "œ": r"{\oe}", "Œ": r"{\OE}", "å": r"{\aa}", "Å": r"{\AA}", "ı": r"{\i}",
            "\u2010": "-", "\u2011": "-", "\u2013": "--", "\u2014": "---", "\u2212": "$-$",
            "\u2018": "`", "\u2019": "'", "\u201c": "``", "\u201d": "''", "\u00a0": "~", "\u2026": r"{\ldots}",
            "\u221e": r"$\infty$", "\u00b1": r"$\pm$", "\u00d7": r"$\times$", "\u2192": r"$\to$",
            "\u2264": r"$\leq$", "\u2265": r"$\geq$", "\u2248": r"$\approx$", "\u223c": r"$\sim$",
            "\u00b7": r"$\cdot$", "\u00b0": r"$^\circ$", "\u210f": r"$\hbar$"}


# commands of maths signs
SIGNS = {"≠": "neq", "≡": "equiv", "∝": "propto", "≪": "ll", "≫": "gg", "≲": "lesssim", "≳": "gtrsim", "≃": "simeq",
          "⇒": "Rightarrow", "⇐": "Leftarrow", "⇔": "Leftrightarrow", "←": "leftarrow", "↔": "leftrightarrow",
          "↑": "uparrow", "↓": "downarrow", "↦": "mapsto", "∈": "in", "∉": "notin", "⊂": "subset", "⊆": "subseteq",
          "∪": "cup", "∩": "cap", "∂": "partial", "∇": "nabla", "∑": "sum", "∏": "prod", "∫": "int", "√": "surd",
          "⊗": "otimes", "⊕": "oplus", "†": "dagger", "⟨": "langle", "⟩": "rangle", "ℓ": "ell", "∀": "forall",
          "∃": "exists", "⊥": "perp", "∥": "parallel", "•": "bullet", "∘": "circ", "′": "prime", "✓": "checkmark",
          "☐": "square", "☑": "boxtimes", "ϵ": "epsilon", "ϕ": "phi", "⩽": "leq", "⩾": "geq"}
_TEXT_SIGNS = "\u00b1\u00d7\u00b7\u00b0"   # LaTeX knows these outside maths


def _latex_char(ch):
    """One character that is not ASCII, as LaTeX (itself if there is no simple command)."""
    if ch in _LETTERS:
        return _LETTERS[ch]
    base, *marks = unicodedata.normalize("NFD", ch)
    if len(marks) == 1 and marks[0] in _ACCENTS and base.isascii():
        command = _ACCENTS[marks[0]]
        if base in "ij" and command not in "cdk":
            base = "\\" + base
        return "{\\" + command + (f"{{{base}}}" if command.isalpha() else base) + "}"
    m = re.fullmatch(r"GREEK (SMALL|CAPITAL) LETTER ([A-Z]+)", unicodedata.name(ch, ""))
    if m and m.group(2) not in ("OMICRON", "FINAL"):
        name = {"LAMDA": "lambda"}.get(m.group(2), m.group(2).lower())
        if m.group(1) == "SMALL":
            return f"$\\{name}$"
        if name in ("gamma", "delta", "theta", "lambda", "xi", "pi", "sigma", "upsilon", "phi", "psi", "omega"):
            return f"$\\{name.capitalize()}$"
    if ch in SIGNS:
        return rf"$\{SIGNS[ch]}$"
    if unicodedata.decomposition(ch).startswith("<font>"):   # a script "N"
        return _latex_char(unicodedata.normalize("NFKC", ch))
    return ch


def _sign(m):
    """A Greek letter or a sign outside maths as its command: LaTeX stops at the character itself."""
    lowered = re.fullmatch(r"<(super|sub)> ([0-9A-F]{4})", unicodedata.decomposition(m[0]))
    if lowered and chr(int(lowered[2], 16)).isascii():   # the 2 of CO₂
        return "$" + "_^"[lowered[1] == "super"] + "{" + chr(int(lowered[2], 16)) + "}$"
    ch = _latex_char(m[0])
    return ch if (ch.isascii() and ch[0] == "$" or ch.isalnum()) and m[0] not in _TEXT_SIGNS else m[0]


def to_latex(text):
    """Write accented letters, dashes and quotation marks as LaTeX commands.

    Parameters
    ----------
    text : str
        E.g. ``Schollwöck`` or ``bulk–boundary``.

    Returns
    -------
    str
        E.g. ``Schollw{\\"o}ck`` or ``bulk--boundary``. Maths in ``$...$`` is unchanged.
    """
    return outside_math(text, lambda s: "".join(c if c.isascii() else _latex_char(c)
                                                for c in unicodedata.normalize("NFC", s)))


def _math_text(text):
    """Maths with its Greek letters and signs as commands (LaTeX does not know the letters there)."""
    def command(m):
        plain = _latex_char(m[1]).strip("$")
        return plain + (" " if m[2] and re.search(r"\\[A-Za-z]+$", plain) else "")
    return re.sub(r"([^\x00-\x7f])(?=([A-Za-z])?)", command, text)


def _bib_text(text):
    """Escape characters that break BibTeX/LaTeX outside maths."""
    text = outside_math(text, lambda s: re.sub(r"[^\x00-\u024f\s]", _sign, re.sub(r"(?<!\\)\^", r"\\^{}", re.sub(r"(?<!\\)([$_])", r"\\\1", s))),
                        _math_text)   # a price, "RuCl_3", "x^2"
    return _balanced(re.sub(r"(?<!\\)([&%#])", r"\\\1", text))


def braces_match(text):
    """Whether every ``{`` of a text has its ``}`` after it."""
    depth = 0
    for ch in text:
        depth += (ch == "{") - (ch == "}")
        if depth < 0:
            break
    return depth == 0


def _balanced(text):
    """A text without its braces if they do not match: one too many breaks the whole file."""
    return text if braces_match(text) else re.sub(r"[{}]", "", text)


def _bib_name(person):
    """One name as BibTeX writes it: "Family, Given", a group in braces, or the "others" of "and others"."""
    if is_others(person):
        return "others"
    family, given = _balanced(person.get("family", "")), _balanced(person.get("given", ""))
    whole = f"{person.get('given', '')} {person.get('family', '')}".strip()
    if is_group(whole):
        family, given = whole.strip("{}"), ""
    last, _, suffix = family.rpartition(" ")
    if given and last and re.fullmatch(r"(?i)(jr|sr)\.?|II|III", suffix):   # BibTeX's own form for "Jr."
        return f"{last.rstrip(',')}, {suffix}, {given}"
    return f"{family}, {given}" if given else "{" + family + "}"


def bibtex(record, full_journal=False, eprint=True, latex=False):
    """BibTeX entry with the essential fields only.

    Published papers give ``@article`` (author, title, journal, volume, pages, year,
    doi), books ``@book``, preprints arXiv's own ``@misc`` form with ``eprint``.

    Parameters
    ----------
    record : dict
        Identified record.
    full_journal : bool
        Write full journal names instead of abbreviations.
    eprint : bool
        Give published papers their arXiv number too (``eprint``).
    latex : bool
        Write accents as LaTeX commands (see :func:`to_latex`), for BibTeX setups that
        cannot read UTF-8.

    Returns
    -------
    str
        The entry.
    """
    def people_of(field):
        return " and ".join(_bib_name(a) for a in record.get(field) or [])

    people = "editor" if record.get("editors_only") else "author"
    fields = [(people, people_of("authors")),
              ("title", "{" + _bib_text(record.get("title", "")) + "}")]
    year, doi = ("year", str(record.get("year") or "")), ("doi", record.get("doi", ""))
    arxiv = [("eprint", record["arxiv"]), ("archivePrefix", "arXiv"),
             ("primaryClass", record.get("arxiv_category", ""))] if record.get("arxiv") else []
    kind_of = record.get("type", "")
    publisher, isbn = ("publisher", _bib_text(record.get("publisher") or "")), ("isbn", record.get("isbn", ""))
    if item_kind(record) in NOT_ARTICLES:
        kind, own = bib_kind(record)
        fields += [*((k, _bib_text(v)) for k, v in own), year, doi]
        fields += arxiv if eprint else []
        if not record.get("doi"):
            fields.append(("url", record.get("url", "")))
    elif record.get("published") and kind_of in BOOK_TYPES:
        kind = "book"
        fields += [publisher, ("edition", _bib_text(record.get("edition", ""))), year, isbn, doi]
        fields += arxiv if eprint else []
    elif record.get("published") and (record.get("doi") or record.get("journal")):
        kind = {"proceedings-article": "inproceedings",
                "book-chapter": "incollection"}.get(kind_of, "article")
        venue = journal_name(record, full_journal)
        fields.append(("journal" if kind == "article" else "booktitle", _bib_text(venue)))
        pages = re.sub(r"\s*[\u2010-\u2014]\s*", "-", record.get("pages", ""))
        if re.fullmatch(r"(\w+)-\1", pages):   # "P08024-P08024" is one article number
            pages = pages.split("-")[0]
        if re.fullmatch(r"\w+-\w+", pages):
            pages = pages.replace("-", "--")
        if kind == "incollection":
            fields += [("editor", people_of("editors")), publisher, isbn]
        fields += [("volume", record.get("volume", "")), ("pages", pages), year, doi]
        fields += arxiv if eprint else []
    elif arxiv:
        kind = "misc"
        fields += [year, *arxiv, doi]
    else:
        kind = "misc"
        fields += [year, doi, ("url", record.get("url", ""))]
    fields = [(k, to_latex(v) if latex and k not in ("doi", "url", "eprint", "isbn") else v) for k, v in fields if v]
    width = max(len(k) for k, _ in fields)
    body = ",\n".join(f"  {k.ljust(width)} = {{{v}}}" for k, v in fields)
    return f"@{kind}{{{record['key']},\n{body}\n}}"
