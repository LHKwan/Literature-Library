"""Whether the sources of a paper's details agree: Crossref (what the entry has), INSPIRE, the journal
reference on arXiv and the PDF.

None of them is always right, so nothing is changed here: what they disagree about is named, and
you decide with the paper in hand. A detail that any second source confirms is taken as right.
"""
from __future__ import annotations

import difflib
import re

from .cleanup import surname_key
from .records import volume_pending
from .settings import BOOK_TYPES, MANY_AUTHORS
from .supplements import looks_like_supplement
from .text import (ascii_fold, first_family, fix_accents, fold_for_search, is_group, is_others,
                   latex_to_plain, norm_title, one_english, tidy_pdf_text, without_suffix)

_NEAR = 60        # letters between volume and page on a page that cites itself
_MANY = 12        # authors: more do not fit on the pages looked at
_LIKE = 0.8       # two spellings of one surname
# A journal reference with volume, page and year: "Phys. Rev. Lett. 109, 067201 (2012)", "Nucl.Phys.B 500 (1997) 3-42"
_PRINTED_RE = re.compile(r"^(?=.*\b(?:19|20)\d\d\b)[^\d]*[A-Za-z][^\d]*\d+\D+\d+\D+\d+")

_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
_DAY_RE = re.compile(rf"\b(?:\d{{1,2}}\s+{_MONTH}|{_MONTH}\s+\d{{1,2}}),?(?=\s+(?:19|20)\d\d\b)", re.I)


def _number(value):
    """A volume or page in the form in which sources agree: "D53", "053" and "53" are one."""
    plain = re.sub(r"[\W_]", "", str(value or "")).lower()
    return re.sub(r"^(?:volume|vol|issue|number|no|pages?|pp?|[a-z])?0*(?=\d)", "", plain)


def _first(pages):
    return re.split(r"[-\u2010-\u2014]", str(pages or ""))[0].strip()


def same_volume(rec, volume):
    """Whether another source means the volume of the entry; some give the issue, or a volume that is a
    year with its month ("1706" for June 2017)."""
    volume, own = _number(volume), _number(rec.get("volume"))
    year = str(rec.get("year") or "")
    return volume in (own, _number(rec.get("issue")) or own) or own == year and re.fullmatch(year[2:].lstrip("0") + r"\d\d", volume) is not None


def _same_page(rec, page):
    """The same for the first page; an article number can be cut to its end, or be that of the DOI."""
    page, own = _number(page), _number(_first(rec.get("pages")))
    return page in (own, _number(rec.get("issue")) or own) or len(page) >= 4 and (own.endswith(page) or page in re.findall(r"\d+", rec.get("doi") or ""))


def _printed(rec, text):
    """Where the PDF's first page names volume and first page of the entry close together ("" if it does not)."""
    volume, page = (re.escape(str(v)) for v in (rec.get("volume") or "", _first(rec.get("pages"))))
    if not volume or not page:
        return ""
    m = re.search(rf"(?<![\w.]){volume}(?!\w).{{0,{_NEAR}}}?(?<!\w){page}(?!\w)", text[:8000], re.S)
    return text[max(0, m.start() - _NEAR):m.end() + _NEAR] if m else ""


def _reference_says(rec, reference):
    """What arXiv's journal reference says about volume and page: True, False, or None if it has no numbers for them."""
    reference = _DAY_RE.sub(" ", reference)   # "Sciencexpress 20 September 2007": online on that day, not volume 20
    words = [_number(w) for w in re.findall(r"\w+", reference) + re.findall(r"(?<=[a-z])[A-Z]?\d+\b", reference)]   # also "Phys.Rev.B65", "Lattice2010"
    numbers = [w for w in words if re.search(r"\d", w) and w != str(rec.get("year") or "")]
    page, volume, issue = (_number(v) for v in (_first(rec.get("pages")), rec.get("volume"), rec.get("issue")))
    if page in words or volume in words and issue and issue in words:
        return True
    return None if len(set(numbers) - {volume}) < 1 or not re.search(r"\b(19|20)\d\d\b", reference) else False


def _place(p):
    """A printing as INSPIRE has it, in one line."""
    where = " ".join(filter(None, (re.sub(r"\.(?=[A-Z])", ". ", p["journal"]), p["volume"])))
    return where + (f", {p['page'] or p['number']}" if p["page"] or p["number"] else "") + (f" ({p['year']})" if p["year"] else "")


def _about_numbers(rec, inspire, text):
    """Volume, page and year (see :func:`disagreements`)."""
    if not rec.get("published"):
        there = [p for p in inspire.get("prints", []) if p["volume"] and (p["page"] or p["number"])]
        reference = rec.get("journal_ref") or ""
        if not rec.get("arxiv") or not there and not _PRINTED_RE.search(reference):
            return []
        return [f"cited as a preprint ({f'INSPIRE: {_place(there[0])}' if there else f'arXiv: {reference}'})"]
    if rec.get("type") in BOOK_TYPES and rec.get("year") and inspire.get("imprint", "").isdigit() and inspire["imprint"] != str(rec["year"]):
        return [f"year {rec['year']} (INSPIRE: {inspire['imprint']}; one of them may be a reprint)"]
    if rec.get("type") in BOOK_TYPES and rec.get("year") and abs((inspire.get("printed") or rec["year"]) - rec["year"]) > 1:
        return [f"year {rec['year']} (Open Library: {inspire['printed']} for this ISBN; one of them may be a later printing or the e-book: the title page says which)"]
    if rec.get("type") not in ("journal-article", "proceedings-article") or not rec.get("volume") or not rec.get("pages"):
        known = next((p for p in inspire.get("prints", []) if p["volume"] and (p["page"] or p["number"])), None)
        lacks = " and ".join(what for what in ("volume", "pages") if not rec.get(what))
        return [f"no {lacks} (INSPIRE: {_place(known)})"] if rec.get("type") == "journal-article" and lacks and known else []
    if volume_pending(rec):
        return []
    reference, page = rec.get("journal_ref") or "", _printed(rec, text)
    prints = [p for p in inspire.get("prints", []) if p["volume"] and (p["page"] or p["number"])]
    ours = [p for p in prints if same_volume(rec, p["volume"]) and any(_same_page(rec, p[k]) for k in ("page", "number") if p[k])]
    says = _reference_says(rec, reference)
    out = []
    if not (page or ours or says) and (prints or says is False):
        there = [f"INSPIRE: {_place(prints[0])}"] if prints else []
        out.append(f"volume {rec['volume']}, page {_first(rec['pages'])} ({'; '.join(there + ([f'arXiv: {reference}'] if says is False else []))})")
    year = str(rec.get("year") or "")
    if year and year not in page and year not in reference and not out and not re.search(r"(?:19|20)\d\d", str(rec["volume"])):   # "PoS Lattice 2010" of 2011
        years = [str(p["year"]) for p in ours if p["year"]]
        named = re.findall(r"\b(?:19|20)\d\d\b", reference) if says else []
        if years and year not in years:
            out.append(f"year {year} (INSPIRE: {years[0]})")
        elif not years and named:
            out.append(f"year {year} (arXiv: {reference})")
    return out


def _about_authors(rec, inspire, text):
    """How many there are, and surnames spelled a little differently."""
    mine = rec.get("authors") or []
    theirs = inspire.get("authors", [])
    if not mine or not theirs or max(len(mine), len(theirs)) > MANY_AUTHORS or any(
            is_others(a) or is_group(f"{a.get('given', '')} {a.get('family', '')}".strip()) for a in [*mine, *theirs]):
        return []
    if len(mine) != len(theirs):
        return [f"{len(mine)} author{'s' * (len(mine) != 1)} (INSPIRE: {len(theirs)})"]
    words = set(re.findall(r"[a-z]+", ascii_fold(fix_accents(text)).lower()))
    out = []
    for a, b in zip(mine, theirs):
        one, two = surname_key(without_suffix(a["family"])), surname_key(without_suffix(b["family"]))
        if one == two or one[:1] != two[:1] or difflib.SequenceMatcher(None, one, two).ratio() < _LIKE:
            continue
        if not set(re.findall(r"[a-z]+", ascii_fold(a["family"]).lower())) <= words:
            out.append(f"author {a['family']} (INSPIRE: {b['family']})")
    return out


def _about_pdf(rec, text):
    """A PDF whose first pages name neither the first author nor most words of the title, or that is only the supplement."""
    if looks_like_supplement(text) and not looks_like_supplement("", title=rec.get("title") or ""):
        return ["the PDF, which looks like the supplement of this paper"]
    author, start = fold_for_search(first_family(rec)), fold_for_search(fix_accents(text[:6000]))
    words = re.findall(r"[a-z]{4,}", fold_for_search(re.sub(r"\$[^$]*\$", " ", rec.get("title") or "")))
    if len(re.findall(r"[a-z]{3,}", start)) < 100 or len(words) < 3 or not author or is_group(first_family(rec)):
        return []
    named = author.split(" ")[-1] in start or sum(w in start for w in words) >= 0.4 * len(words)
    return [] if named else ["the PDF, which names neither its first author nor its title"]


def _spellings(rec, text):
    """Names and words of the title that the PDF's first pages spell a little differently."""
    flat = lambda s: re.sub(r"([aou])e", r"\1", re.sub(r"[^a-z]", "", ascii_fold(s).lower()))  # noqa: E731
    text = fix_accents(tidy_pdf_text(text))
    page, words = flat(text), sorted({flat(w) for w in re.findall(r"[^\W\d_]{4,}", text)})

    def near(word):
        found = [w for w in difflib.get_close_matches(word, words, 3, 0.85) if w[0] == word[0] and w.rstrip("s") != word.rstrip("s")]
        return found[0] if found and one_english(found[0]) != one_english(word) else ""

    out, people = [], [a for a in rec.get("authors") or [] if not (is_others(a) or is_group(a.get("family", "")))]
    gone = [a["family"] for a in people if len(flat(a["family"])) > 3 and flat(a["family"]) not in page]
    if len(people) <= _MANY and (2 * len(gone) <= len(people) or len(people) == 1):
        out += [f"author {name} (the PDF: {other})" for name, other in ((name, near(flat(name))) for name in gone) if other]
    words_of = [flat(w) for w in re.findall(r"[^\W\d_]+", re.sub(r"\$[^$]*\$", " ", rec.get("title") or ""))]

    def beside(word, other):   # in the title as the PDF prints it, not somewhere in its text
        at = words_of.index(word)
        return len(words_of) < 2 or at > 0 and words_of[at - 1] + other in page or at + 1 < len(words_of) and other + words_of[at + 1] in page

    title = {w: flat(w) for w in re.findall(r"[^\W\d_]{5,}", re.sub(r"\$[^$]*\$", " ", rec.get("title") or ""))}
    lost = [(w, near(k)) for w, k in title.items() if k not in page]
    if 2 * len(lost) < len(title):
        out += [f"“{w}” in the title (the PDF: {other})" for w, other in lost if other and beside(title[w], other)]
    return out


def _about_title(rec, inspire, text):
    """A word of the title that INSPIRE spells a little differently and the PDF does not have."""
    def words(title):
        return [one_english(w) for w in re.findall(r"[a-z]{6,}", ascii_fold(latex_to_plain(re.sub(r"\$[^$]*\$", " ", title))).lower())]
    mine, theirs = words(rec.get("title") or ""), {w for t in inspire.get("titles", []) for w in words(t)}
    page = re.sub(r"[^a-z]", "", one_english(ascii_fold(text).lower()))
    out = []
    start, there = norm_title(latex_to_plain(rec.get("title") or "")), [t for t in inspire.get("titles", []) if t]
    longer = [re.search(r"[:.]\s+(\S+\s.+)$", t) for t in there]
    if there and start and all(m and norm_title(latex_to_plain(t[:m.start()])) == start for t, m in zip(there, longer)):
        out.append(f"the title, without \u201c{longer[0][1]}\u201d (INSPIRE has it)")
    for word in mine:
        near = [w for w in difflib.get_close_matches(word, theirs - set(mine), 1, 0.85) if w[0] == word[0] and w.rstrip("s") != word.rstrip("s")]
        if near and word not in page and not any(word in w or w in word for w in theirs):
            out.append(f"“{word}” in the title (INSPIRE: {near[0]})")
    return out


def _about_roles(rec, inspire):
    """People that Crossref has as the editors of a book and INSPIRE as its authors."""
    names = lambda people: [surname_key(a.get("family", "")) for a in people]  # noqa: E731
    if inspire.get("editors") or not inspire.get("writers") or names(inspire["writers"]) != names(rec.get("authors") or []):
        return []
    return ["cited as editors (INSPIRE: they are the authors)"]


def disagreements(rec, inspire, text="", readable=True):
    """What the sources of an entry disagree about.

    Parameters
    ----------
    rec : dict
        Identified record of the library.
    inspire : dict
        INSPIRE's record of the paper (see :func:`~litlib.citations.inspire_records`), empty if it has none. For a book
        ``printed`` may be added, see :func:`~litlib.finding.printed_year`.
    text : str
        Text of the first pages of its PDF, if there is one.
    readable : bool
        Whether that text has letters that mean something.

    Returns
    -------
    list of str
        E.g. ``["year 2015 (INSPIRE: 2014)"]``: what the entry has, and who says something else. Empty
        if nothing speaks against the entry, or if a second source confirms it.
    """
    if (rec.get("doi") or "-").lower() in inspire.get("about", []):
        inspire = {}   # its record is that of the paper which this erratum corrects
    seen = (_about_pdf(rec, text) or _spellings(rec, text)) if readable else []
    return _about_numbers(rec, inspire, text) + _about_authors(rec, inspire, text) + _about_roles(rec, inspire) + seen + (
        [] if any(" in the title " in s for s in seen) else _about_title(rec, inspire, text))
