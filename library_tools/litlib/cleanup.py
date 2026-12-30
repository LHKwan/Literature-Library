"""Tidy the metadata that Crossref and arXiv return before it reaches the library.

Crossref passes on whatever each publisher deposited, and some deposits are wrong in ways
that end up in a BibTeX file: conference editors listed as authors, initials glued to the
surname ("A J Daley"), names without their accents, "Commun.Math. Phys.", a space before
a colon. arXiv abstracts keep the author's TeX (``{\\it ...}``, ``--``). The functions
here repair what can be repaired safely; anything else can be corrected by hand in the
paper's Details (the record is then locked, so rescans leave it alone).
"""
from __future__ import annotations

import re
import unicodedata

from .journals import abbreviate_words
from .names import fuller_given, is_spelled_out, settled, tidy_name
from .text import ascii_fold, clean_ws, fix_accents, other_script, outside_math, tex_accents

# Raised when the repairs below change: entries made before are repaired once more
# (library/repairs.py). Those older than REFETCH_VERSION are looked up again instead.
CLEANUP_VERSION = 21
REFETCH_VERSION = 2

# Journals that publish the arXiv preprint itself (arXiv "overlay" journals): a PDF of the
# newest arXiv version is the published paper. Quantum, Episciences journals, Discrete
# Analysis.
OVERLAY_DOI_PREFIXES = ("10.22331/", "10.46298/", "10.19086/")
# Lines printed on the PDFs of overlay journals.
OVERLAY_MARK_RE = re.compile(r"(Accepted|Published) in\s+Quantum\b|quantum-journal\.org/papers/")
# JHEP and JCAP number their papers anew every month and are cited as "JHEP 05 (2011) 036", but
# Crossref has the year as the volume and often "36" or "1-9" as the page. Their DOIs say it right.
_MONTHLY_RE = re.compile(r"10\.1007/jhep(?P<month>\d\d)\((?P<year>\d{4})\)(?P<paper>\d{3})"
                         r"|10\.1088/(?:1126-6708|1475-7516)/(?P<year2>\d{4})/(?P<month2>\d\d)/(?P<paper2>\d{3})", re.I)

# Usual abbreviations that differ from the rule for their words (abbreviate_words) or are kept as
# journals write them; used where Crossref has none (lower-case keys).
JOURNAL_ABBREVIATIONS = {
    "europhysics letters": "EPL",
    "journal of cosmology and astroparticle physics": "JCAP",
    "journal of high energy physics": "JHEP",
    "journal of statistical mechanics: theory and experiment": "J. Stat. Mech.",
    "proceedings of the national academy of sciences": "Proc. Natl. Acad. Sci. USA",
}


def surname_key(name):
    """Compare names regardless of accents, case and German-style ``oe`` spellings."""
    key = ascii_fold(fix_accents(name)).lower()
    key = key.replace("oe", "o").replace("ue", "u").replace("ae", "a")
    return re.sub(r"[^a-z]", "", key)


def _has_accents(text):
    return any(ord(c) > 127 for c in text)


# Chinese, Japanese and Korean characters
_EAST_ASIAN_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\uf900-\ufaff]+")


def _printed_name(person):
    """A name as a reference list prints it: "He 贺, Peng-Zhang 鹏璋" without the second spelling, which
    LaTeX cannot print, and "MATHUR, SAMIR D." without the capitals."""
    given, family = person.get("given", ""), person.get("family", "")
    if re.search(r"[A-Za-z]", _EAST_ASIAN_RE.sub("", family)):
        given, family = (clean_ws(re.sub(r"\(\s*\)", "", _EAST_ASIAN_RE.sub(" ", s))) for s in (given, family))
    # a whole word in capitals in both parts: "J. D." or "LIGO" alone say nothing
    if (given + family).isupper() and re.search(r"[^\W\d_]{3}", given) and re.search(r"[^\W\d_]{3}", family):
        given, family = (re.sub(r"[^\W\d_]{2,}", lambda m: m[0].capitalize(), s) for s in (given, family))
    return {"given": given, "family": re.sub(r"(?<=\w)[\u2010-\u2014](?=\w)", "-", family)}   # "Arkani\u2013Hamed"


def _not_in_capitals(authors):
    """A list printed in capitals all through (``MURAKAMI, M.``) as names are written: ``Murakami, M.``"""
    people = [a for a in authors if a.get("given")]
    letters = "".join(a["given"] + a.get("family", "") for a in people)
    if not letters.isupper() or not any(re.search(r"[^\W\d_]{4}", a.get("family", "")) for a in people):
        return authors

    def written(name):
        name = re.sub(r"[^\W\d_]{2,}", lambda m: m[0].capitalize(), name)
        return re.sub(r"\bMc([a-z])(?=[a-z]{2})", lambda m: "Mc" + m[1].upper(), name)

    return [{**a, "family": written(a["family"])} if a in people else a for a in authors]


def merge_authors(crossref, arxiv, proceedings=True):
    """Authors for the library from Crossref's and arXiv's lists.

    Crossref's list is used (it has the published names), without a second spelling in Chinese
    characters and without capitals throughout, and with repairs taken from arXiv's list of
    the same paper:

    * people appended after arXiv's authors are dropped: some proceedings deposit the
      volume's editors as authors (Kitaev's "Periodic table" lists Lebedev and
      Feigel'man);
    * where Crossref has the first author only, arXiv's list is used, and a name whose parts
      are exchanged is turned round;
    * a name Crossref gives without accents takes arXiv's spelling when arXiv has them,
      and given names that arXiv has more of ("Steven R." for "Steven") are completed.

    Parameters
    ----------
    crossref : list of dict
        Crossref's authors (may be empty).
    arxiv : list of dict
        arXiv's authors (may be empty).
    proceedings : bool
        Whether the paper is in a volume with editors. In a journal, people after arXiv's
        authors are authors who joined later.

    Returns
    -------
    list of dict
        The authors to keep.
    """
    crossref = [tidy_name(_printed_name(a)) for a in crossref or []]
    arxiv = [tidy_name(a) for a in arxiv or []]
    if not crossref:
        return arxiv
    if not arxiv:
        return crossref
    if all(other_script(a["family"]) for a in crossref):   # registered in Russian
        return arxiv
    if len(crossref) == 1 < len(arxiv) and any(surname_key(a["family"]) == surname_key(crossref[0]["family"]) for a in arxiv):
        return arxiv   # some publishers register the first author only
    turned = {(surname_key(a["given"]), surname_key(a["family"])): a for a in arxiv if a["given"]}
    crossref = [turned.get((surname_key(a["family"]), surname_key(a["given"])), a) for a in crossref]   # "Jiang" + "Ke-Xia"
    cr_keys = [surname_key(a["family"]) for a in crossref]
    ax_keys = [surname_key(a.get("family", "")) for a in arxiv]
    if proceedings and len(ax_keys) < len(cr_keys) and cr_keys[:len(ax_keys)] == ax_keys:
        crossref, cr_keys = crossref[:len(ax_keys)], ax_keys
    out = []
    for i, a in enumerate(crossref):
        key = surname_key(a["family"])
        same = [b for b in arxiv if surname_key(b["family"]) == key]
        # the same place in the same list of names, else the only author of that name
        twin = arxiv[i] if cr_keys == ax_keys else same[0] if len(same) == 1 else None
        if "\ufffd" in a["family"] + a["given"] and len(arxiv) == len(crossref) and re.fullmatch(
                re.escape(a["family"]).replace("\ufffd", "."), arxiv[i]["family"]):   # "Ra?ada": a letter was lost
            a = arxiv[i]
        if twin and _has_accents(twin.get("family", "") + twin.get("given", "")) \
                and not _has_accents(a["family"] + a["given"]) \
                and (ascii_fold(twin.get("family", "")) == a["family"] or is_spelled_out(a["family"], twin.get("family", ""))):
            given = twin.get("given", "") if ascii_fold(twin.get("given", "")) == a["given"] else a["given"]
            a = {"given": given, "family": twin["family"]}
        if twin:
            a = {"given": fuller_given(a["given"], twin["given"]), "family": a["family"]}
        out.append(a)
    return out


LOST_LETTER = re.compile(r"\ufffd+|(?<=\w)\?(?=\w)")   # what stands where a service has lost a letter or a sign


def with_lost_letters(text, others):
    """A title or name whose letters were lost ("Ba?La?Cu?O"), as another source writes it.

    Parameters
    ----------
    text : str
        As a service sent it.
    others : iterable of str
        The same in other sources.

    Returns
    -------
    str
        The first of ``others`` that is the same but for the lost places, spaces, capitals and the signs of formulas; else ``text``.
    """
    if not LOST_LETTER.search(text or ""):
        return text
    bare = lambda s: re.sub(r"[\s$^_{}]+", "", s).casefold()   # noqa: E731
    pattern = ".{0,6}".join(re.escape(bare(part)) for part in LOST_LETTER.split(text))
    return next((clean_ws(o) for o in others if o and not LOST_LETTER.search(o) and re.fullmatch(pattern, bare(o))), text)


def keep_better_names(authors, before):
    """The authors as looked up, with what the entry had better before: a letter that the service has
    lost, an accent, or given names written out ("Kosuke" for "K.").

    Parameters
    ----------
    authors, before : list of dict
        Those looked up, and the entry's. Unless both name the same people in the same order,
        those looked up are used as they are.

    Returns
    -------
    list of dict
        The authors to keep.
    """
    if len(authors) != len(before):
        return authors

    def same(new, old):   # "\ufffd" stands for any letter
        pattern = ".{0,2}".join(re.escape(ascii_fold(part).lower()) for part in re.split("\ufffd+", new))
        return bool(re.fullmatch(pattern, ascii_fold(old).lower()))

    def begins(short, long):   # "K. J." and "Kosuke Jan"
        words = [re.sub(r"[^a-z]", "", w) for w in re.split(r"[\s.-]+", ascii_fold(short).lower()) if w]
        whole = [re.sub(r"[^a-z]", "", w) for w in re.split(r"[\s.-]+", ascii_fold(long).lower()) if w]
        return len(words) == len(whole) and all(b.startswith(a) if len(a) == 1 else a == b for a, b in zip(words, whole))
    out = []
    for new, old in zip(authors, before):
        if not same(new["family"], old["family"]):
            return authors
        family, given = new["family"], new["given"]
        if "\ufffd" in family or _has_accents(old["family"]) and not _has_accents(family):
            family = old["family"]
        if "\ufffd" in given and same(given, old["given"]) or old["given"] and begins(given, old["given"]) and (
                len(old["given"]) > len(given) or _has_accents(old["given"]) and not _has_accents(given)):
            given = old["given"]
        out.append({"given": given, "family": family})
    return out


_WORD_RE = re.compile(r"[^\W\d_]+(?:[-’'][^\W\d_]+)*")


def accents_from_text(authors, text):
    """Give names their accents back from the first page of the PDF.

    Crossref and arXiv sometimes store ``Navascues`` where the paper prints
    ``Navascués``; a word on the first page that differs from a name only by its accents
    is taken to be the right spelling.

    Parameters
    ----------
    authors : list of dict
        Authors (changed copies are returned, the input is left alone).
    text : str
        Text of the first page(s), as read from the PDF.

    Returns
    -------
    list of dict
        The authors, with accents where the PDF has them.
    """
    if not text or not authors:
        return authors
    spelled = {}
    for word in _WORD_RE.findall(fix_accents(text[:6000])):
        if _has_accents(word):
            spelled.setdefault(ascii_fold(word), word)
    if not spelled:
        return authors

    def fix(name):
        return " ".join(spelled.get(w, w) if len(w) > 2 and not _has_accents(w) else w
                        for w in name.split(" "))

    return [{"given": fix(a.get("given", "")), "family": fix(a.get("family", ""))} for a in authors]


def tidy_title(title):
    """Remove the space a publisher put before punctuation (``Colloquium : ...``) and the
    ``RETRACTED ARTICLE:`` it put in front (the page says so by itself, and a reference list has the title).

    Parameters
    ----------
    title : str
        Title (inline maths is left alone).

    Returns
    -------
    str
        The tidied title.
    """
    title = re.sub(r"\s*[\u00b6\u2028\u2029]\s*", " ", title or "")   # the end of a line on the title page
    title = re.sub(r"^\s*(?:RETRACTED(?: ARTICLE)?|WITHDRAWN)\s*:\s*(?=\S)", "", title, flags=re.I)
    title = clean_ws(outside_math(title, lambda s: re.sub(r"\s+([:;,.?!])", r"\1", s)))
    title = re.sub(r"(?<!\S)([^\W\d_]) (?=[-\u2010\u2011][a-z]{2})", r"\1", title)   # "P -adic L -functions"
    title = re.sub(r"(?<=[A-Za-z]{2}-) (?=\$)", "", title)   # "Lyman- $\\alpha$"
    title = re.sub(r"(\$[^$]+)\$\$([_^])", lambda m: m[1] + m[2] if m[2] not in m[1] else m[0], title)   # "$\\mu$$_{xx}$"
    title = re.sub(r"(\$[^$]+\$)([a-z]{4}|[+=] )?", lambda m: m[1] + (" " if m[2] and "_" in m[1] else "") + (m[2] or ""), title)   # "CFT$_1$correspondence"
    title = re.sub(r"(?<=[a-z]{2}-) (?=[A-Z]\b)", "", title)   # "order- N"
    title = re.sub(r"(?<=[a-z]{5})\.$", "", title)
    title = re.sub(r"(?<=\w)\s*[:;,/]+$", "", title)   # a catalogue left out the subtitle or the edition
    title = re.sub(r"\u2018\u2018([^\u2018\u2019]+)\u2019\u2019", "\u201c\\1\u201d", title)   # a double quote made of two single ones
    title = re.sub(r"(?<=[a-z]{3})\s*\$\^\{?(?:[*\u2217\u2020\u2021]|\\(?:ast|star|d?dagger)\s*)+\}?\$$", "", title)   # the same, raised
    title = re.sub(r"(?:(?<=[a-z]{2}|[A-Z]{2})|\s)[*\u2217\u2020\u2021]+$", "", title)   # the mark of a footnote ("EMISSION LINES*")
    return re.sub(r"(\w\() ([^\s()]+) \)", r"\1\2)", title)   # "SU( N )"


def _title_key(title):
    """A title's letters and digits, without its TeX."""
    return re.sub(r"[\W_]", "", re.sub(r"\\[A-Za-z]+", "", title)).lower()


def recased(title, other):
    """A title that a journal prints in capitals, with the small letters of another source, but its own words.

    Parameters
    ----------
    title : str
        ``THE EVOLUTION OF METALLICITY FROM z = 2.7 TO 0.6 WITH KMOS``.
    other : str
        The same paper's title elsewhere: ``The evolution of metallicity from z=2.7-0.6 with KMOS``.

    Returns
    -------
    str
        The title; "" if fewer than three fifths of its words are in the other one.
    """
    if same_letters(title, other):
        return other
    word = r"[^\W\d_]{2,}"
    known = {w.lower(): w for w in reversed(re.findall(word, outside_math(other, str, lambda s: " ")))}   # the first of each
    words = re.findall(word, outside_math(title, str, lambda s: " "))
    if sum(w.lower() in known for w in words) < 0.6 * max(1, len(words)):
        return ""
    small = lambda m: known.get(m[0].lower(), m[0].lower()) if m[0].isupper() else m[0]  # noqa: E731
    out = outside_math(title, lambda s: re.sub(word, small, s))
    return out[:1].upper() + out[1:]


def same_letters(title, other):
    """Whether two titles read the same without regard to spaces, signs, capitals and TeX."""
    return _title_key(title) == _title_key(other)


def _spaces_at_formulas(title, other):
    """``CdCl$_2$Treatment`` with the space that ``other``, a title with the same letters, has beside the formula."""
    def letters(text):
        text = re.sub(r"\\[A-Za-z]+", lambda m: "\0" * len(m[0]), text)
        return [m.start() for m in re.finditer(r"[^\W_]", text)]

    places, theirs = letters(title), letters(other)
    if len(places) != len(theirs):
        return title
    for k in range(len(places) - 1, 0, -1):
        start, end = places[k - 1] + 1, places[k]
        dollar = title.find("$", start, end)
        if dollar < 0 or re.search(r"\s", title[start:end]) or not re.search(r"\s", other[theirs[k - 1] + 1:theirs[k]]):
            continue
        at = dollar + title[:dollar].count("$") % 2   # before a formula, or after it
        if title[at - 1] in "-\u2010\u2011\u2013/(":   # "High-$p_T$"
            continue
        title = title[:at] + " " + title[at:]
    return title


def title_with_spaces(title, *others):
    """The title as another source has it, if words run together only here (``QED2without``).

    Parameters
    ----------
    title : str
        Title in use.
    *others : str
        The same paper's title elsewhere.

    Returns
    -------
    str
        The first of ``others`` that has the same letters without such words, else ``title``.
    """
    joined = lambda t: re.search(r"[a-z]{3}[A-Z]|\d[a-z]{4}", outside_math(t, lambda s: s))  # noqa: E731
    for other in others:
        if not other or not same_letters(title, other):
            continue
        if joined(title) and not joined(other):
            return other
        title = _spaces_at_formulas(title, other)
    return title


def words_apart(title, *others):
    """The title with a space in words that another source writes as two, where a formula or a tag of style stood
    between them: ``4DCFT``, ``Ac-theorem``. The rest of the titles may differ.

    Parameters
    ----------
    title : str
        Title in use.
    *others : str
        The same paper's title elsewhere.

    Returns
    -------
    str
        The title. Words of small letters only (``blackhole``) and names with a number (``AdS3``) stay.
    """
    for other in filter(None, others):
        theirs = other.split()
        pairs = {a + b: f"{a} {b}" for a, b in zip(theirs, theirs[1:])
                 if (a in ("A", "a") or re.search(r"[A-Z\d]", a[1:] + b[:1])) and not b[0].isdigit() and len(b) > 1 and "$" not in a + b}
        title = " ".join(w if w in theirs else pairs.get(w, w) for w in title.split(" "))
    return title


def scripts_joined(title, *others):
    """The title without the space that a lost index left: ``high-p T`` where another source has ``high-pT``."""
    for other in filter(None, others):
        theirs = {ascii_fold(w).lower(): w for w in other.split()}
        title = outside_math(title, lambda s: re.sub(
            r"(\S*[^\W\d_]) ([A-Z]{1,2}|\d{1,2})(?=[\s,.:;]|$)",
            lambda m: m[1] + m[2] if ascii_fold(m[1] + m[2]).lower() in theirs and ascii_fold(m[1]).lower() not in theirs else m[0], s))
    return title


def title_with_maths(title, *others):
    """The title with its formulas, if another source has them and this one lost them.

    Parameters
    ----------
    title : str
        Title in use, e.g. ``AdS4/CFT3`` or ``AdS_2n gravity``.
    *others : str
        The same paper's title elsewhere, e.g. ``AdS$_{4}$/CFT$_{3}$``.

    Returns
    -------
    str
        The first of ``others`` with a formula that otherwise reads the same, else ``title``.
    """
    if "$" in title:
        return title
    return next((o for o in others if o and re.search(r"\$[^$]+\$", o) and _title_key(o) == _title_key(title)), title)


def title_with_capitals(title, *others):
    """The title with the capitals inside its words that another source has: ``dS/CFT``, not ``DS/CFT``.

    Parameters
    ----------
    title : str
        Title in use.
    *others : str
        The same paper's title elsewhere.

    Returns
    -------
    str
        The title, where words that differ from another source only in capitals are spelled as there if
        only there small and capital letters are mixed. Unchanged if no other title has the same words.
    """
    word = re.compile(r"[^\W\d_]+")
    mixed = lambda w: not w.isupper() and not w[1:].islower() and len(w) > 1  # noqa: E731
    for other in others:
        theirs = word.findall(other or "")
        capitals = [w for w in theirs if w.isupper() and len(w) > 1]
        short = capitals if 3 * len(capitals) <= len(theirs) else []   # "GADGET", but not a title in capitals
        if [w.lower() for w in word.findall(title)] == [w.lower() for w in theirs]:
            spelled = iter(theirs)
            title = word.sub(lambda m: (lambda w: w if (mixed(w) or w in short and not m[0].isupper()) and not mixed(m[0]) else m[0])(next(spelled)), title)
    return title


LOST_FORMULA_RE = re.compile(r"(?:^|(?<=\s))(?<!und )(?<!oder )[-\u2010\u2011][^\W\d_]{3,}")


def title_with_lost_formulas(title, *others):
    """The title of another source if this one lost its formulas: ``The -adic -functions of ...``.

    Parameters
    ----------
    title : str
        Title in use.
    *others : str
        The same paper's title elsewhere, e.g. ``The $p$-adic $L$-functions of ...``.

    Returns
    -------
    str
        The first of ``others`` that has all words of the title and nothing left out, else ``title``.
    """
    def words(text):
        return set(re.findall(r"[^\W\d_]{3,}", re.sub(r"\$[^$]*\$", " ", text).lower()))

    if not LOST_FORMULA_RE.search(title):
        return title
    return next((o for o in others if o and not LOST_FORMULA_RE.search(o) and words(title) <= words(o)
                 and len(words(o) - words(title)) <= 1), title)


def better_title(title, *others):
    """The title with the formulas (:func:`title_with_maths`) and the capitals
    (:func:`title_with_capitals`) that it lost in one source and has in another, and the spaces
    (:func:`title_with_spaces`)."""
    title = scripts_joined(title_with_lost_formulas(title, *others), *others)
    return title_with_capitals(title_with_maths(title_with_spaces(words_apart(title, *others), *others), *others), *others)


def monthly_numbers(doi):
    """Volume, page and year of a paper in JHEP or JCAP, as these journals are cited.

    Parameters
    ----------
    doi : str
        E.g. ``10.1007/JHEP05(2011)036``.

    Returns
    -------
    dict
        E.g. ``{"volume": "05", "issue": "", "pages": "036", "year": 2011}``; empty for any other DOI.
    """
    m = _MONTHLY_RE.fullmatch(doi or "")
    return {"volume": m["month"] or m["month2"], "issue": "", "pages": m["paper"] or m["paper2"],
            "year": int(m["year"] or m["year2"])} if m else {}


def tidy_journal(name):
    """Add the missing space in abbreviations such as ``Commun.Math. Phys.``, and the capitals of ``Nat. commun.``.

    Parameters
    ----------
    name : str
        Journal name or abbreviation.

    Returns
    -------
    str
        E.g. ``Commun. Math. Phys.``.
    """
    name = re.sub(r"(?<=[A-Za-z]{2})\.(?=[A-Z])", ". ", name or "")
    name = re.sub(r"\b([A-Z])\.(?=[A-Z][a-z])|(?<=\. )J\.(?=[A-Z]$)", lambda m: m[0] + " ", name)   # "J.Geom. Phys.", "Eur. Phys. J.C"
    return clean_ws(re.sub(r"(?<= )[a-z](?=[a-z]+\.(?: |$))", lambda m: m[0].upper(), name))


_LEGAL_RE = re.compile(r"[\s,]+(?:LLC|L\.L\.C\.|Ltd\.?|Limited|Inc\.?|B\.?V\.?|GmbH|PLC|S\.?A\.?|A\.?G\.?|Co\.? KG|Pte\.?|Co\.)$")


def tidy_publisher(name):
    """A publisher as a reference list has it: without its legal form, its own abbreviation in brackets, or capitals throughout.

    Parameters
    ----------
    name : str
        As Crossref has it, e.g. ``WORLD SCIENTIFIC`` or ``Cambridge University Press (CUP)``.

    Returns
    -------
    str
        E.g. ``World Scientific``.
    """
    name = clean_ws(name or "")
    name = re.sub(r"(?<=\w) \([A-Z&]{2,8}\)$", "", name)
    name = re.sub(r"(Press|House|Verlag)[A-Z][a-z]+$", r"\1", name)   # "Oxford University PressOxford": its town
    while _LEGAL_RE.search(name):
        name = _LEGAL_RE.sub("", name)
    if name.isupper() and len(name.split()) > 1:
        small = ("and", "of", "the", "for")
        name = " ".join(w.lower() if i and w.lower() in small else w.capitalize() if len(w) > 3 else w for i, w in enumerate(name.split()))
    return name


def abbreviate(journal, abbr="", kind="journal-article"):
    """Abbreviated journal name.

    Parameters
    ----------
    journal : str
        Full name.
    abbr : str
        Crossref's abbreviation, if it has one.
    kind : str
        The type of the paper in it, as in Crossref. Of a book or of a meeting's proceedings
        the title is not shortened by rule, of a series of proceedings it is.

    Returns
    -------
    str
        The abbreviation: Crossref's, the usual one, or by rule; "" for a name of one word.
    """
    journal, abbr = clean_ws(journal), tidy_journal(abbr)
    usual = JOURNAL_ABBREVIATIONS.get(journal.lower(), "")
    if usual in ("JHEP", "JCAP"):   # never "J. High Energ. Phys."
        return usual
    series = kind == "proceedings-article" and not re.search(r"^proc|\d|workshop|symposium|conference on", journal, re.I)
    if not usual and (kind == "journal-article" or series):
        usual = abbreviate_words(journal)
    if not abbr or abbr == journal:  # none, or the full name again
        return usual or abbr
    if usual and re.fullmatch(r"[A-Za-z]+\.?", abbr):  # letters only: "QIC.", "ApJ", "ijam"
        return usual
    if re.search(r"\s[A-Z]\.$", abbr) and re.search(rf"\b{abbr[-2]}(?:$|:)", journal):   # "Phil. Trans. R. Soc. A."
        abbr = abbr[:-1]
    whole = {w.lower() for w in re.findall(r"[^\W\d_]{3,}", journal)}
    abbr = re.sub(r"([^\W\d_]{3,})\.(?=\s)", lambda m: m[1] if m[1].lower() in whole else m[0], abbr)   # Cambridge's "J. Fluid. Mech."
    if "." in abbr:  # "J Supercond. Nov. Magn."
        return re.sub(r"^J (?=[A-Z])", "J. ", abbr) if journal.lower().startswith("journal") else abbr
    return usual or _dot_words(abbr, journal)


def _dot_words(abbr, journal):
    """Put the dots into an abbreviation such as ``Sci Rep``, given the full name."""
    full = [w.lower() for w in re.findall(r"\w+", journal)]

    def dot(m):
        word = m.group().lower()
        short = word not in full and any(w[0] == word[0] and len(w) > len(word) for w in full)
        return m.group() + ("." if short and len(word) > 1 else "")

    return re.sub(r"\w+", dot, abbr)


_TEX_STYLE = r"(?:it|em|bf|sl|rm|sc|tt|sf|textit|textbf|emph|textrm|texttt|textsc|textsl|textsf|mathrm)"


def _plain(text):
    text = re.sub(r"(?<![\\\w^])\{([^\W\d_a-zA-Z])\}|(?<=[^\W\d_])\{([^\W\d_a-zA-Z])\}", r"\1\2", tex_accents(text))   # "Neto{\u010d}n{\u00fd}"
    for _ in range(3):  # nested styles
        text = re.sub(r"\{\\" + _TEX_STYLE + r"\s+([^{}]*)\}", r"\1", text)
        text = re.sub(r"\\" + _TEX_STYLE + r"\{([^{}]*)\}", r"\1", text)
    text = text.replace("---", "\u2014").replace("--", "\u2013")
    text = text.replace("``", "\u201c").replace("''", "\u201d")
    text = re.sub(r"\\([%&#_$])", r"\1", text)
    text = re.sub(r"(?<!\\)~", " ", text)
    return text


def tex_to_text(text):
    """Turn the TeX markup of an arXiv abstract into plain text, keeping ``$...$`` maths.

    Parameters
    ----------
    text : str
        Abstract.

    Returns
    -------
    str
        E.g. ``the {\\it XXZ} chain -- exactly`` becomes ``the XXZ chain – exactly``.
    """
    return clean_ws(outside_math(text or "", _plain))


def keep_doi_case(doi, *others):
    """The DOI in the capitals it was given by the PDF or arXiv, not Crossref's lower case.

    Parameters
    ----------
    doi : str
        The DOI from Crossref.
    *others : str
        The same DOI as found elsewhere (in the PDF, on arXiv, typed by the user).

    Returns
    -------
    str
        The first of ``others`` equal to ``doi`` ignoring case and with more capitals,
        else ``doi``. One typed all in capitals (``PHYSREVX``, not ``JHEP04``) does not count.
    """
    caps = lambda text: sum(c.isupper() for c in text)  # noqa: E731
    for other in others:
        if other and other.lower() == (doi or "").lower() and caps(other) > caps(doi) \
                and (other != other.upper() or not re.search(r"[A-Z]{5}", other)):
            return other
    return doi


_JREF_RE = re.compile(r"(\d+)\s*(?:\(\d{4}\))?\s*[,:]\s*([A-Za-z]?\d+)")
_AIP_URL_RE = re.compile(r"pubs\.aip\.org/[^/]+/[^/]+/article/(\d+)/")


def find_volume(pages, journal_ref="", url=""):
    """Volume of a paper for which Crossref has none (AIP Conference Proceedings).

    Parameters
    ----------
    pages : str
        Pages from Crossref (``22-30``).
    journal_ref : str
        arXiv's journal reference, e.g. ``AIP Conf. Proc. 1134, 22 (2009)``.
    url : str
        The paper's page at the publisher; AIP's addresses hold the volume.

    Returns
    -------
    str
        The volume, or "".
    """
    m = _AIP_URL_RE.search(url or "")
    if m:
        return m.group(1)
    first = re.split(r"[-–]", pages or "")[0].strip()
    for m in _JREF_RE.finditer(journal_ref or ""):
        if first and m.group(2).lower() == first.lower():
            return m.group(1)
    return ""


def doi_starts(doi, prefixes):
    """Whether a DOI begins with one of ``prefixes`` (ignoring case)."""
    return (doi or "").lower().startswith(prefixes)


def clean_meta(meta, cr_authors=None, ax_authors=None, text="", known_dois=(), url=""):
    """Apply every repair to merged metadata (see :func:`litlib.metadata.fetch_metadata`).

    Parameters
    ----------
    meta : dict
        Merged metadata, changed in place.
    cr_authors, ax_authors : list of dict or None
        The two services' author lists.
    text : str
        First-page text of the PDF, if any.
    known_dois : iterable of str
        The DOI as the PDF, arXiv or the user wrote it.
    url : str
        Publisher's page for the paper (from Crossref).

    Returns
    -------
    dict
        ``meta``.
    """
    if cr_authors is not None or ax_authors is not None:
        venue = meta.get("journal", "")
        meta["authors"] = merge_authors(cr_authors or [], ax_authors or [], meta.get("type") != "journal-article" or bool(
            re.search(r"proceedings|\bconf", venue, re.I) and not re.search(r"academy|royal society", venue, re.I)))
    meta["authors"] = settled(meta.get("authors", []), ax_authors or [], text)
    meta["authors"] = accents_from_text([tidy_name(a) for a in _not_in_capitals(meta.get("authors", []))], text)
    meta["title"] = tidy_title(meta.get("title", ""))
    meta["journal"] = tidy_journal(meta.get("journal", ""))
    meta["publisher"] = tidy_publisher(meta.get("publisher", ""))
    if meta.get("published"):
        meta["journal_abbr"] = abbreviate(meta["journal"], meta.get("journal_abbr", ""), meta.get("type", ""))
        if not meta.get("volume"):
            meta["volume"] = find_volume(meta.get("pages", ""), meta.get("journal_ref", ""), url)
        if not meta["volume"] and not meta.get("pages"):   # "SIGMA 8 (2012), 082" of 10.3842/SIGMA.2012.082
            m = re.search(r"(\d+)\s*\((?:19|20)\d\d\),?\s*(\w*\d)\b", meta.get("journal_ref") or "")
            if m and re.search(rf"\W{m[2]}$", meta.get("doi") or ""):
                meta["volume"], meta["pages"] = m[1], m[2]
    meta["pages"] = re.sub(r"^(\w+)[-\u2013]\1$", r"\1", str(meta.get("pages") or ""))   # "1396-1396"
    if meta.get("published"):
        meta.update(monthly_numbers(meta.get("doi")))
    from .formulas import signs_of_commands   # it needs this module by way of bibtex.py
    meta["abstract"] = outside_math(tex_to_text(meta.get("abstract", "")), signs_of_commands)
    if meta.get("doi"):
        meta["doi"] = keep_doi_case(meta["doi"], *known_dois)
    return meta
