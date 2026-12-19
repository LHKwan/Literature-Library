"""Text helpers: cleaning, names, matching titles, printing progress."""
from __future__ import annotations

import difflib
import html
import re
import unicodedata

from .settings import NAME_PARTICLES, STOPWORDS, TITLE_CHARS


def clean_ws(text):
    """Collapse runs of white space.

    Parameters
    ----------
    text : str or None
        Input text.

    Returns
    -------
    str
        Text with single spaces and no leading/trailing white space.
    """
    return re.sub(r"\s+", " ", text or "").strip()


def strip_tags(text):
    """Remove HTML/XML tags (e.g. JATS or MathML from Crossref) and unescape entities.

    Parameters
    ----------
    text : str or None
        Input text.

    Returns
    -------
    str
        Plain text.
    """
    return clean_ws(html.unescape(re.sub(r"<[^>]+>", " ", text or "")))


def ascii_fold(text):
    """Transliterate to ASCII (``Šmíd`` -> ``Smid``, ``ß`` -> ``ss``).

    Parameters
    ----------
    text : str
        Input text.

    Returns
    -------
    str
        ASCII-only text.
    """
    text = (text or "").translate(str.maketrans(
        {"ß": "ss", "ø": "o", "Ø": "O", "ł": "l", "Ł": "L", "æ": "ae", "Æ": "AE",
         "đ": "d", "Đ": "D", "œ": "oe", "Œ": "OE", "ı": "i"}))
    text = unicodedata.normalize("NFKD", text)
    return text.encode("ascii", "ignore").decode("ascii")


_NON_ASCII_RE = re.compile(r"[^\x00-\x7f]+")
_FOLD_CACHE = {}


def _fold_run(match):
    """Fold one run of non-ASCII characters (cached: papers reuse the same few)."""
    run = match.group()
    out = _FOLD_CACHE.get(run)
    if out is None:
        out = "".join(ascii_fold(ch).lower() or ("" if unicodedata.combining(ch) else " ")
                      for ch in run)
        if len(_FOLD_CACHE) < 100_000:
            _FOLD_CACHE[run] = out
    return out


_PDF_HYPHEN_RE = re.compile("[\ufffe\u00ad\x02]\\s*")


def join_hyphens(text):
    """Undo the line-end hyphenation marks in text read from a PDF.

    pdfium marks a word split across lines with U+FFFE ("map\\ufffeping"); soft hyphens
    (U+00AD) do the same. The word is joined again ("mapping"), except before a capital
    letter, where the hyphen is likely real ("Kardar-Parisi").

    Parameters
    ----------
    text : str
        Text extracted from a PDF.

    Returns
    -------
    str
        Text with the marks removed.
    """
    if "\ufffe" not in text and "\u00ad" not in text and "\x02" not in text:
        return text
    return _PDF_HYPHEN_RE.sub(lambda m: "-" if text[m.end():m.end() + 1].isupper() else "", text)


def fast_fold(text):
    """Lower-case, accent-free form of a long text, for full-text search.

    Like :func:`ascii_fold` followed by ``lower``, but only the (rare) non-ASCII
    characters are processed one by one, so it is fast on the text of thousands of
    PDFs. Characters without a Latin equivalent (Greek, maths symbols) become spaces.

    Parameters
    ----------
    text : str
        Text to fold.

    Returns
    -------
    str
        Folded text.
    """
    return _NON_ASCII_RE.sub(_fold_run, text.lower())


def latex_to_plain(text):
    """Drop LaTeX markup but keep its letters (``$\\mathbb{Z}_2$`` -> ``Z2``).

    Parameters
    ----------
    text : str
        Text that may contain inline LaTeX.

    Returns
    -------
    str
        Text without commands, braces, ``$``, ``_`` or ``^``.
    """
    text = re.sub(r"\\[A-Za-z]+\*?", "", text or "")
    return re.sub(r"[{}$_^\\]", "", text)


def fold_for_search(text):
    """Lower-case ASCII text used for searching and sorting.

    Parameters
    ----------
    text : str
        Input text.

    Returns
    -------
    str
        Folded text.
    """
    return clean_ws(ascii_fold(latex_to_plain(strip_tags(text)))).lower()


def norm_title(text):
    """Normalise a title for comparison: plain, ASCII, lower case, alphanumerics only.

    Parameters
    ----------
    text : str
        A title.

    Returns
    -------
    str
        Words separated by single spaces.
    """
    return clean_ws(re.sub(r"[^a-z0-9]+", " ", fold_for_search(text)))


def similarity(a, b):
    """Similarity of two titles in [0, 1].

    Parameters
    ----------
    a, b : str
        Titles.

    Returns
    -------
    float
        ``difflib`` ratio of the normalised titles.
    """
    a, b = norm_title(a), norm_title(b)
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def title_in_text(title, text):
    """Whether a title appears (ignoring spacing and punctuation) in a page's text.

    Parameters
    ----------
    title : str
        Candidate title.
    text : str
        Text extracted from the PDF.

    Returns
    -------
    bool
        True if the squashed title is a substring of the squashed text.
    """
    squash = lambda s: re.sub(r"[^a-z0-9]", "", fold_for_search(s))  # noqa: E731
    t = squash(title)
    return len(t) > 15 and t in squash(text)


_LOOSE_ACCENTS = {"\u00b4": "\u0301", "\u00a8": "\u0308", "\u02dc": "\u0303", "\u02c6": "\u0302"}


def fix_accents(name):
    """Repair accents stored as separate characters (``´Angel`` -> ``Ángel``).

    Parameters
    ----------
    name : str
        A name as some databases return it.

    Returns
    -------
    str
        The name with proper accented letters.
    """
    name = re.sub("([\u00b4\u00a8\u02dc\u02c6])\\s?([A-Za-z])",
                  lambda m: m.group(2) + _LOOSE_ACCENTS[m.group(1)], name or "")
    return unicodedata.normalize("NFC", name)


def split_name(full):
    """Split a full name into given and family names.

    Parameters
    ----------
    full : str
        ``"Given Names Family"`` or ``"Family, Given"``.

    Returns
    -------
    dict
        ``{"given": ..., "family": ...}``; particles such as "van" go with the family name.
    """
    full = clean_ws(full)
    if "," in full:
        family, given = [clean_ws(p) for p in full.split(",", 1)]
        return {"given": given, "family": family}
    parts = full.split(" ")
    suffix = ""
    if len(parts) > 2 and parts[-1].rstrip(".").lower() in {"jr", "sr", "ii", "iii"}:
        suffix = " " + parts.pop()
    i = len(parts) - 1
    while i > 1 and parts[i - 1].lower() in NAME_PARTICLES:
        i -= 1
    return {"given": " ".join(parts[:i]), "family": " ".join(parts[i:]) + suffix}


def first_family(meta):
    """Family name of the first author, or ``""``.

    Parameters
    ----------
    meta : dict
        Record with an ``authors`` list.

    Returns
    -------
    str
        Family name.
    """
    authors = meta.get("authors") or []
    return authors[0].get("family", "") if authors else ""


def name_token(family):
    """File-name/key form of a family name (``van der Berg`` -> ``VanDerBerg``).

    Parameters
    ----------
    family : str
        Family name.

    Returns
    -------
    str
        Alphanumeric token, each part capitalised.
    """
    parts = re.findall(r"[A-Za-z0-9]+", ascii_fold(family))
    return "".join(p[:1].upper() + p[1:] for p in parts) or "Unknown"


def short_title(title, limit=TITLE_CHARS):
    """Title part of a file name: capitalised words, stop words dropped, length-capped.

    Parameters
    ----------
    title : str
        Paper title (may contain LaTeX or tags).
    limit : int
        Maximum number of characters.

    Returns
    -------
    str
        Words joined by underscores.
    """
    plain = ascii_fold(latex_to_plain(strip_tags(title)))
    words = re.findall(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", plain)
    if any(w.lower() not in STOPWORDS for w in words):
        words = [w for w in words if w.lower() not in STOPWORDS]
    keep = []
    for word in words:
        word = "-".join(p[:1].upper() + p[1:] for p in word.split("-"))
        if keep and len("_".join(keep + [word])) > limit:
            break
        keep.append(word)
    return "_".join(keep)[:limit] or "Untitled"


def slug(text, limit=32):
    """Tag-style form of a heading (``Thermalization in MPS`` -> ``thermalization-in-mps``).

    Parameters
    ----------
    text : str
        Heading text.
    limit : int
        Maximum length.

    Returns
    -------
    str
        Lower-case words joined by hyphens.
    """
    out = re.sub(r"[^a-z0-9]+", "-", ascii_fold(text).lower()).strip("-")
    if len(out) > limit:
        out = out[:limit + 1].rsplit("-", 1)[0] if "-" in out[:limit + 1] else out[:limit]
    return out.rstrip("-")


def clean_tags(tags):
    """Tidy a list of tags: strip, drop empties and duplicates, keep the order.

    Parameters
    ----------
    tags : list of str or str
        Tags (a comma-separated string is accepted).

    Returns
    -------
    list of str
        Cleaned tags.
    """
    if isinstance(tags, str):
        tags = tags.split(",")
    out, seen = [], set()
    for tag in tags or []:
        tag = re.sub(r"\s+", "-", str(tag).strip())
        if tag and tag.lower() not in seen:
            seen.add(tag.lower())
            out.append(tag)
    return out


def auto_summary(abstract, max_chars=400):
    """Placeholder summary: the first one or two sentences of the abstract.

    Parameters
    ----------
    abstract : str
        The paper's abstract.
    max_chars : int
        Soft cap on the length.

    Returns
    -------
    str
        Excerpt of the abstract.
    """
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z])", clean_ws(abstract))
    out = ""
    for count, sentence in enumerate(sentences):
        if out and (count >= 2 or len(out) + len(sentence) > max_chars):
            break
        out = (out + " " + sentence).strip()
    return out
