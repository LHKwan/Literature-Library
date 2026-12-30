"""Text helpers: cleaning, names, matching titles, printing progress."""
from __future__ import annotations

import difflib
import html
import re
import unicodedata
import urllib.parse

from .nametable import is_given, starts_surname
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
    text = re.sub(rf"(</(?:{_INLINE})>)\s*\n\s*(?=[-\u2010-\u2015),.;:])", r"\1", text or "", flags=re.I)
    text = re.sub(rf"<(/?)(?:{_INLINE}){_ATTRIBUTES}>", _beside, _small_capitals(real_tags(text)), flags=re.I)
    text = re.sub(r"\$(apos|quot|amp)\$", r"&\1;", TAG_RE.sub(" ", text))   # "Man$apos$ko"
    return clean_ws(html.unescape(text))


# a tag, not what is between two signs: "phases for U<0 and U>0"
_ATTRIBUTES = r"(?:\s+[\w:.-]+\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+))*\s*/?"
TAG_RE = re.compile(rf"</?[A-Za-z][\w:.-]*{_ATTRIBUTES}>|<[!?][^>]*>")
# tags of the letters' style, which stand inside words and formulas: "<i>p</i>-wave"
_INLINE = r"i|b|em|strong|u|tt|sc|scp|span|font|(?:jats:)?(?:italic|bold|roman|sc|monospace|sans-serif|styled-content|underline)"


def real_tags(text):
    """The tags of style that a publisher escaped, once or twice, as tags: ``&amp;lt;i&amp;gt;``."""
    return re.sub(rf"&(?:amp;)*lt;(/?(?:{_INLINE}|sub|sup))&(?:amp;)*gt;", r"<\1>", text or "", flags=re.I)


def _small_capitals(text):
    """A Roman number in small capitals as capitals: the gas ``H<sc>i</sc>`` is "HI"."""
    return re.sub(r"<((?:jats:)?scp?)>([ivx]+)</\1>", lambda m: m[2].upper(), text)


def _beside(tag):
    """What a tag of style becomes: nothing, or the space that the publisher left out ("of the<i>M</i>matrix").
    One is missing where whole words meet at the tag, but not in "<i>n</i>th" or "<i>m</i>RNA". White space with
    a line break only comes from the publisher's file, so none stays before a hyphen ("<i>p</i> -adic")."""
    before, after = tag.string[:tag.start()], tag.string[tag.end():]
    if "sc" in re.findall(r"[a-z]+", tag[0].lower())[-1:] or "scp" in tag[0].lower():
        return ""
    if tag[1]:
        if re.search(r"\d(?:<[^<>]*>)?[dD]$", before) and re.match(r"[A-Za-z]{2}", after):   # "4<i>D</i>CFT"
            return " "
        words = r"(?!(?:th|st|nd|rd|s)\b)[a-z]{2}" + (r"|[A-Z][a-z]" if re.search(r"[a-z]{2}$", before) else "")
        return " " if re.search(r"\w$", before) and re.match(words, after) else ""
    if before == "A" and re.match(r"[a-z]</[^<>]*>[\s-]", after):   # "A<i>c</i>-theorem"
        return " "
    return " " if re.search(r"(?:[a-z]{2}|\ba)$", before) and re.match(r"\w", after) else ""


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
         "đ": "d", "Đ": "D", "œ": "oe", "Œ": "OE", "ı": "i", "ð": "d", "Ð": "D", "þ": "th", "Þ": "Th",
         "ħ": "h", "Ħ": "H", "ŋ": "n", "Ŋ": "N", "ŧ": "t", "Ŧ": "T", "ĸ": "k", "ə": "e", "Ə": "E", "ƒ": "f"}))
    text = unicodedata.normalize("NFKD", text)
    return text.encode("ascii", "ignore").decode("ascii")


_NON_ASCII_RE = re.compile(r"[^\x00-\x7f]+")
_FOLD_CACHE = {}


def other_script(text):
    """Whether most letters of a text are not Latin (a title in Russian), Greek letters aside."""
    letters = [unicodedata.name(c, "").split(" ")[0] for c in text or "" if c.isalpha()]
    return sum(name not in ("LATIN", "GREEK", "MATHEMATICAL", "SCRIPT") for name in letters) > len(letters) / 2


def _fold_sign(ch):
    """A character without a Latin equivalent: letters and signs as they are ("\u03f1" and an italic "\u03c1" like "\u03c1"),
    an accent as nothing, a minus and the rest as a space."""
    if unicodedata.combining(ch):
        return ""
    kept = unicodedata.normalize("NFKC", ch).casefold()
    return kept if ch != "\u2212" and all(unicodedata.category(c) in ("Ll", "Lo", "Sm") for c in kept) else " "


def _fold_run(match):
    """Fold one run of non-ASCII characters (cached: papers reuse the same few)."""
    run = match.group()
    out = _FOLD_CACHE.get(run)
    if out is None:
        out = "".join(ascii_fold(plain_quotes(ch)).lower() or _fold_sign(ch) for ch in run)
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


# Accents that TeX prints as a character of their own, before the letter ("Di\u00b4osi",
# "Schr \u0308odinger"), as the combining accent that goes with the letter
_PDF_ACCENTS = {"\u00b4": "\u0301", "\u02ca": "\u0301", "`": "\u0300", "\u02cb": "\u0300",
                "\u00a8": "\u0308", "\u02c6": "\u0302", "\u02dc": "\u0303", "\u02c7": "\u030c",
                "\u00b8": "\u0327", "\u02da": "\u030a", "\u02d8": "\u0306", "\u02dd": "\u030b"}
_ANY_ACCENT_RE = re.compile("[\u00b4\u02ca`\u02cb\u00a8\u02c6\u02dc\u02c7\u00b8\u02da\u02d8\u02dd\u0300\u0301\u0308\u030a-\u030c\u0327]")


def join_accents(text):
    """Put accents that a PDF stores beside their letters back on them.

    Parameters
    ----------
    text : str
        Text extracted from a PDF, e.g. ``"Di\u00b4osi"`` or ``"Schr \u0308odinger"``.

    Returns
    -------
    str
        Text with accented letters (``"Di\u00f3si"``). A space before the accent goes too,
        except before a capital letter, which starts a word.
    """
    out, done = [], 0
    for m in _ANY_ACCENT_RE.finditer(text):
        i, mark = m.start(), m.group()
        j = i + 1
        before = text[i - 1:i] if i else ""
        inside = before.isalpha()
        if inside:  # the accent is within a word
            if unicodedata.combining(mark):
                continue  # already right after its letter
            if mark == "`" or mark in "\u02c6\u02dc":
                # ` is also a quotation mark; a hat or tilde may be an operator's
                if mark != "`" and not re.match("[a-z\u0131]{2}", text[j:j + 2]):
                    continue
            elif text[j:j + 1] == " ":
                j += 1
        elif mark in "`\u02c6\u02dc\u02d8":
            continue
        letter = text[j:j + 1]
        if not letter.isalpha():
            continue
        # "Schr \u0308odinger": the space came with the accent, unless a capital starts a word
        start = i - 1 if before == " " and letter.islower() else i
        letter = {"\u0131": "i", "\u0237": "j"}.get(letter, letter)
        out += (text[done:start], unicodedata.normalize("NFC", letter + _PDF_ACCENTS.get(mark, mark)))
        done = j + 1
    return "".join(out) + text[done:] if out else text


# The joined letters of TeX's fonts, where a PDF does not say what they mean: their places in the font (OT1 and T1)
_FONT_LIGATURES = {chr(start + i): letters for start in (0x0b, 0x1b) for i, letters in enumerate(("ff", "fi", "fl", "ffi", "ffl"))}
_FONT_LIGATURE_RE = re.compile("(?<=[^\\W\\d_])[\x0b-\x0f\x1b-\x1f]|[\x0b-\x0f\x1b-\x1f](?=[^\\W\\d_])")
_CONTROL_RE = re.compile("[\x01-\x08\x0b-\x1f\x7f-\x9f]")


def join_ligatures(text):
    """Write out joined letters that a PDF gives as control characters (``identi\\x1ccation`` -> ``identification``)
    and leave out the other control characters, which no program shows and LaTeX stops at.

    Parameters
    ----------
    text : str
        Text with ``\\n`` as its only line break.

    Returns
    -------
    str
    """
    return _CONTROL_RE.sub("", _FONT_LIGATURE_RE.sub(lambda m: _FONT_LIGATURES[m[0]], text)) if _CONTROL_RE.search(text) else text


def tidy_pdf_text(text):
    """Text of a PDF as a reader sees it: hyphenated words and accented letters whole.

    Parameters
    ----------
    text : str
        Text extracted from a PDF.

    Returns
    -------
    str
        See :func:`join_hyphens`, :func:`join_ligatures` and :func:`join_accents`.
    """
    return join_accents(join_ligatures(join_hyphens(text).replace("\r\n", "\n").replace("\r", "\n")))


# Every apostrophe, double quotation mark and dash as the one on the keyboard
_QUOTES = str.maketrans({**dict.fromkeys("\u2018\u2019\u02bc\u2032\u00b4`", "'"),
                         **dict.fromkeys("\u201c\u201d\u201e\u00ab\u00bb", '"'),
                         **dict.fromkeys("\u2010\u2011\u2012\u2013\u2014\u2212", "-")})


def plain_quotes(text):
    """Replace typographic apostrophes, quotation marks and dashes by the keyboard's.

    Parameters
    ----------
    text : str
        Input text.

    Returns
    -------
    str
        Text of the same length.
    """
    return (text or "").translate(_QUOTES)


def fast_fold(text):
    """Lower-case, accent-free form of a long text, for full-text search.

    Like :func:`ascii_fold` followed by ``lower``, but only the (rare) non-ASCII
    characters are processed one by one, so it is fast on the text of thousands of
    PDFs. Greek letters and maths symbols stay.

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
    return clean_ws(ascii_fold(plain_quotes(latex_to_plain(strip_tags(text))))).lower()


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


def squash(text):
    """A text's letters and digits only, folded: compares texts whatever their spacing and signs."""
    return re.sub(r"[^a-z0-9]", "", fold_for_search(text))


def pieces(squashed, size=8):
    """All runs of ``size`` characters of a :func:`squash`-ed text, to compare two texts fast."""
    return {squashed[i:i + size] for i in range(len(squashed) - size + 1)}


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
    name = re.sub("([\u00b4\u00a8\u02dc\u02c6])\\s?([A-Za-z\u0131])",   # also before a dotless i
                  lambda m: m.group(2).replace("\u0131", "i") + _LOOSE_ACCENTS[m.group(1)], name or "")
    return unicodedata.normalize("NFC", re.sub("[\u00b4\u00a8\u02dc\u02c6]+$", "", name))   # "Gergely\u00b4"


_TEX_MARKS = {"'": "\u0301", "`": "\u0300", '"': "\u0308", "^": "\u0302", "~": "\u0303", "=": "\u0304",
              ".": "\u0307", "c": "\u0327", "v": "\u030c", "u": "\u0306", "H": "\u030b", "r": "\u030a",
              "d": "\u0323", "k": "\u0328", "b": "\u0331", "h": "\u0309", "textcommabelow": "\u0326"}
_TEX_ACCENT = re.compile(r"\\(?:(['`\"^~=.])\s*|([cvuHrdkbh]|textcommabelow)(?![A-Za-z])\s*)"
                         r"(?:\{\s*(?:\\([ij])(?![A-Za-z])\s*|([^\W\d_][\u0300-\u036f]*))\s*\}|\\([ij])(?![A-Za-z])\s*|([^\W\d_][\u0300-\u036f]*))")
_TEX_ACCENT_BRACED = re.compile(r"(\\[A-Za-z]+\s*)?\{(" + re.sub(r"\((?!\?)", "(?:", _TEX_ACCENT.pattern) + r")\}")


def tex_accents(text):
    """Letters with TeX's accents as letters, also with two of them.

    Parameters
    ----------
    text : str
        E.g. ``Schr{\\"o}dinger`` or ``Nguy{\\~{\\^e}}n``.

    Returns
    -------
    str
        E.g. ``Schrödinger`` or ``Nguyễn``.
    """
    def letter(m):
        return unicodedata.normalize("NFC", (m[3] or m[4] or m[5] or m[6]) + _TEX_MARKS[m[1] or m[2]])

    def whole(m):   # its braces go too, unless they belong to a command before them
        inside = _TEX_ACCENT.sub(letter, m[2])
        return f"{m[1]}{{{inside}}}" if m[1] else inside
    before = None
    while before != text:   # from the inside out
        before = text
        text = _TEX_ACCENT.sub(letter, _TEX_ACCENT_BRACED.sub(whole, text))
    return text


MATH_RE = re.compile(r"(\$\$?)(?:\\.|[^\\$])+?\1")   # $...$ and $$...$$


def outside_math(text, func, inside=str):
    """Apply a function to the parts of a text that are not maths.

    Parameters
    ----------
    text : str
        Text with ``$...$`` or ``$$...$$``.
    func : callable
        Applied to the text between the formulas.
    inside : callable
        Applied to each formula, dollar signs included (by default it stays as it is).

    Returns
    -------
    str
        The parts put together again.
    """
    out, last = [], 0
    for m in MATH_RE.finditer(text):
        out += [func(text[last:m.start()]), inside(m.group())]
        last = m.end()
    out.append(func(text[last:]))
    return "".join(out)


def bare_doi(value):
    """A typed DOI without its web address or "doi:"."""
    value = clean_ws(str(value or ""))
    m = re.match(r"(?:https?://)?(?:dx\.|www\.)?doi\.org/", value, re.I)
    value = urllib.parse.unquote(value[m.end():]) if m else re.sub(r"^doi(?::\s*|\s+(?=10\.))", "", value, flags=re.I)
    return re.sub(r"^(10\.\d+)/{2,}", r"\1/", value)


_GROUP_RE = re.compile(r"\b(?:collaborations?|consortium|group|team|project|survey|network|experiment|committee|observatory)(?:\s*\([^()]*\))?$", re.I)
_GROUPS_RE = re.compile(r"\bcollaborations$", re.I)   # "Fermilab Lattice, HPQCD, and MILC Collaborations"


def one_english(text):
    """Lower-case text with British and American spelling made alike ("behaviour", "ionization")."""
    text = re.sub(r"(?<=\w)z(?=[aei])", "s", text.replace("our", "or").replace("ogue", "og"))
    return re.sub(r"(?<=t)er(?=is)", "r", text)   # "parameterised", "parametrised"


def is_group(name):
    """Whether an author is a group of people (``LIGO Scientific Collaboration``).

    Parameters
    ----------
    name : str
        The whole name.

    Returns
    -------
    bool
        True for a name in braces (``{LIGO}``, as in BibTeX) or one that ends with
        a word for a group: "Collaboration", "Consortium", "Team", "Project", "Survey"...
    """
    name = clean_ws(name)
    return bool(re.fullmatch(r"\{.+\}", name) or (" " in name and ("," not in name and _GROUP_RE.search(name) or _GROUPS_RE.search(name))))


def without_marks(name):
    """A name without the HTML that some publishers register in it.

    Parameters
    ----------
    name : str
        E.g. ``Virgo Collaboration <a href="#n1">1, </a><a href="#n2">2</a>``.

    Returns
    -------
    str
        E.g. ``Virgo Collaboration``: links and superscripts are footnote marks and go with their text.
    """
    if not re.search(r"[<$]", name or ""):
        return name or ""
    return strip_tags(re.sub(r"(?is)<(a|sup)\b[^>]*>.*?</\1\s*>", " ", name)).rstrip(" ,;")


OTHERS = {"given": "", "family": "others"}   # the end of a list that names only its first authors


def is_others(person):
    """Whether this is the "and others" at the end of a list of authors, as BibTeX writes "et al."."""
    return not person.get("given") and person.get("family", "").lower() == "others"


def split_name(full):
    """Split a full name into given and family names.

    Parameters
    ----------
    full : str
        ``"Given Names Family"`` or ``"Family, Given"``.

    Returns
    -------
    dict
        ``{"given": ..., "family": ...}``; particles such as "van" go with the family name,
        a surname of two words is recognised by the first one (see :mod:`~litlib.nametable`),
        and a group (see :func:`is_group`) is one family name.
    """
    full = clean_ws(full)
    if is_group(full):
        return {"given": "", "family": clean_ws(re.sub(r"^\{(.+)\}$", r"\1", full))}
    if "," in full:
        family, given = [clean_ws(p) for p in full.split(",", 1)]
        suffix, _, rest = given.partition(",")
        if SUFFIX_RE.fullmatch(suffix):   # "Mach, Jr., Ernst" and "Ernst Mach, Jr."
            return {"given": clean_ws(rest), "family": f"{family} {suffix}"} if rest else split_name(f"{family} {suffix}")
        return {"given": given, "family": family}
    parts = full.split(" ")
    suffix = ""
    if len(parts) > 2 and SUFFIX_RE.fullmatch(parts[-1]):
        suffix = " " + parts.pop()
    i = len(parts) - 1
    if i > 1 and starts_surname(ascii_fold(parts[i - 1]).lower()):
        i -= 1
    while i > 1 and parts[i - 1].lower() in NAME_PARTICLES:
        i -= 1
    for j in range(1, i):   # "Mark de Wild Propitius", but "Maria de Fátima Silva"
        between = parts[j + 1:i]
        if parts[j] in NAME_PARTICLES and between and not any(len(w.strip(".")) < 2 or is_given(ascii_fold(w).lower()) for w in between):
            i = j
            break
    return {"given": " ".join(parts[:i]), "family": " ".join(parts[i:]) + suffix}


SUFFIX_RE = re.compile(r"(?:[JjSs][Rr]\.?|II|III|IV)")


def without_suffix(family):
    """A surname without the "Jr." or "III" after it."""
    first, _, last = clean_ws(family).rpartition(" ")
    return first.rstrip(",") if first and SUFFIX_RE.fullmatch(last) else family


def split_whole(author):
    """Split a person's name that a journal registered whole as the family name.

    Parameters
    ----------
    author : dict
        ``given`` and ``family``, e.g. ``{"given": "", "family": "Pasquale Calabrese"}``.

    Returns
    -------
    dict
        The name in two parts; unchanged if it has given names, is one word, starts with a
        particle ("van der Waals") or is a group.
    """
    family = author.get("family", "")
    if author.get("given") or " " not in family or family.split(" ")[0].lower() in NAME_PARTICLES or is_group(family):
        return author
    return split_name(family)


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
        Alphanumeric token, each part capitalised; without "Jr.".
    """
    parts = re.findall(r"[A-Za-z0-9]+", ascii_fold(without_suffix(family)))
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
        Lower-case words joined by hyphens; letters keep their accents.
    """
    out = re.sub(r"[\W_]+", "-", unicodedata.normalize("NFC", text).lower()).strip("-")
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


def clean_projects(names):
    """Tidy a list of project names: like :func:`clean_tags`, but spaces stay, so that a name
    is the same as its folder's.

    Parameters
    ----------
    names : list of str or str
        Names (a comma-separated string is accepted).

    Returns
    -------
    list of str
        Cleaned names.
    """
    if isinstance(names, str):
        names = names.split(",")
    out = {}
    for name in map(clean_ws, map(str, names or [])):
        if name:
            out.setdefault(name.lower(), name)
    return list(out.values())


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
    # not after an initial ("G. Jackeli") or "et al.", but after "phase B. We ..."
    sentences = re.split(r"(?:(?<=[.!?])(?<!\b[A-Z]\.)(?<!\bal\.)(?<!\b(?:Eq|vs|Dr)\.)(?<!\b(?:Fig|Ref)\.)"
                         r"|(?<=\b[A-Z]\.)(?=\s+(?:We|The|This|These|Here|In|It|Our|Its|For|Using|By|As|A|An)\s))"
                         r"\s+(?=[A-Z])", clean_ws(abstract))
    out = ""
    for count, sentence in enumerate(sentences):
        if out and (count >= 2 or len(out) + len(sentence) > max_chars):
            break
        out = (out + " " + sentence).strip()
    return out
