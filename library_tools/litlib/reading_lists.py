"""Reading lists pasted into the app (e.g. from Obsidian)."""
from __future__ import annotations

import re

from .pdfs import clean_doi, ids_from_text
from .settings import (APS_RE, BULLET_RE, DOI_RE, HEADING_RE, LINK_RE, OLD_ARCHIVES, STATUS_WORDS,
                       URL_RE)
from .text import clean_ws

_NEW = r"\d{2}(?:0[1-9]|1[0-2])\.\d{4,5}"
_OLD = r"[a-z][a-z\-]+(?:\.[A-Z]{2})?/\d{7}"
# "arXiv:..." may be followed by any ID; without it, an old ID must start with a real archive
_ARXIV_TYPED_RE = re.compile(
    r"arxiv:\s*(" + _OLD + "|" + _NEW + r")(?:v\d+)?(?!\w)"
    r"|(?<![\w.\-])((?:" + "|".join(OLD_ARCHIVES) + r")(?:\.[A-Z]{2})?/\d{7}|" + _NEW + r")(?:v\d+)?(?![\w]|\.\d)",
    re.I)
_CHECKBOX_RE = re.compile(r"^\[[ xX\-]\]\s+")
_PROSE_CHARS = 80   # a longer plain line is a remark, not a heading
_PROSE_WORDS = 5    # one in small letters with more of them is a remark, not a heading

NO_NUMBER = "a link without a title, and no arXiv number or DOI in it"
NO_PAPER = "no link, DOI or arXiv ID found in it"


A_REMARK = "a remark, not a paper"
# "TODO: check the units", "Title: ..." copied from a listing: neither a paper nor a topic
_LABEL_RE = re.compile(r"(?:to-?do|title|authors?|abstract|comments?|journal(?:-ref)?|notes?|subjects?|"
                       r"categories|date|year|doi|url|links?|report-no|msc-class)\s*:", re.I)

# "+ Add paper" looks books up, and a list of papers does not
NO_DOI = "found, but it has no DOI or arXiv number: \u201c+ Add paper\u201d adds it by its title"
A_BOOK = "a book: add it with \u201c+ Add paper\u201d, which takes its ISBN or title"
_BOOK_RE = re.compile(r"\bISBN(?:-1[03])?\s*:?\s*\d[\d -]{7,}[\dX]|^\W*97[89][ -]?\d[\d -]{8,13}\W*$", re.I)

# "Wilczek, Quantum time crystals, PRL 109 (2012)", "Iemini et al. 2018": a paper without a number, not a topic
_REFERENCE_RE = re.compile(r"\bet al\b|,.*\d|\d.*,.*,", re.I)

EMPTY_HEADING = "a heading with no paper under it"


def papers_in_line(line):
    """The papers a line names: links, DOIs and arXiv IDs, in the order typed.

    Parameters
    ----------
    line : str
        One line of a reading list.

    Returns
    -------
    list of tuple
        ``(text, url)`` per paper. ``text`` is the text of a Markdown link, or the rest of
        the line if it names a single paper; a DOI or arXiv ID becomes its web address.
    """
    bullet = BULLET_RE.match(line)
    found, rest = [], _CHECKBOX_RE.sub("", bullet.group(2)) if bullet else line

    def take(pattern, make):
        nonlocal rest
        for m in pattern.finditer(rest):
            found.append((m.start(), *make(m)))
        rest = pattern.sub(lambda m: " " * len(m.group()), rest)

    take(LINK_RE, lambda m: (clean_ws(m.group(1)), m.group(2)))
    take(URL_RE, lambda m: ("", m.group().rstrip(".,;")))
    take(DOI_RE, lambda m: ("", "https://doi.org/" + clean_doi(m.group(1))))
    take(_ARXIV_TYPED_RE, lambda m: ("", "https://arxiv.org/abs/" + (m.group(1) or m.group(2))))
    take(APS_RE, lambda m: ("", "https://doi.org/" + ids_from_text(m.group())["doi"]))
    found.sort(key=lambda hit: hit[0])
    if len(found) == 1 and not found[0][1]:
        words = re.sub(r"\b(?:doi|arxiv|https?)\s*:?\s*$|\(\s*\)|\[\s*\]", " ", clean_ws(rest), flags=re.I)
        found = [(0, clean_ws(words).strip(" ,;:.-\u2013\u2014|<>()[]"), found[0][2])]
    return [hit[1:] for hit in found]


def may_be_title(line):
    """Whether a line without a number may be the title of a paper, or a reference to one: three words or more.

    Parameters
    ----------
    line : str
        One line of a reading list.

    Returns
    -------
    bool
    """
    return len(re.findall(r"[^\W\d_]{2,}", line)) >= 3


def parse_reading_list(text, titles=()):
    """Find the papers in a pasted reading list (e.g. an Obsidian note) and their headings.

    A paper is a link, a DOI or an arXiv ID. A line without one is a heading, and so is a
    bullet point with others indented under it: headings can become tags. A reading-order
    word ("Now", "Someday"...) sets the reading status of the papers below it, up to the next
    heading that is not part of it:

    * under ``# Topic``, a line ``Now`` belongs to the topic and ends with it;
    * ``Now`` before any heading holds the headings that follow, up to ``Someday``;
    * with Markdown headings, ``#`` signs say what belongs to what.

    Parameters
    ----------
    text : str
        Markdown or plain text.
    titles : collection of str
        Headings (as in ``headings``) that are the titles of papers after all.

    Returns
    -------
    tuple
        ``(items, unused)``: one dict per paper (``text``, ``url``, ``headings``,
        ``section``), and one dict per line that gives nothing (``text``, ``reason``, and ``headings`` and
        ``section`` too: it may be the title of a paper).
    """
    items, lines = [], []
    plain = 7      # level of a heading without "#": below every "######"
    heads = []     # headings in force, outermost first: {"level", "name", "status", "holds"}
    gap = False    # an empty line came just before
    bullets = []   # bullet points in force: {"indent", "name", "status"}

    def topic(name, reason, status=False, **more):
        above = heads + bullets
        entry = {"name": name, "status": status, "count": 0, "reason": reason, "above": above, **more}
        lines.append(entry)
        return entry

    for raw in text.splitlines():
        line = raw.rstrip()
        if not re.search(r"\w", line):  # empty, or a rule such as "---"
            gap = True
            continue
        papers = papers_in_line(line)
        bullet = BULLET_RE.match(line)
        if bullet:   # what is under another point is indented
            indent = len(bullet.group(1).expandtabs(4))
            while bullets and bullets[-1]["indent"] >= indent:
                bullets.pop()
        if not papers and _LABEL_RE.match(_CHECKBOX_RE.sub("", bullet.group(2)) if bullet else line):
            topic(clean_ws(line).lstrip("-*+ "), A_REMARK)
            continue
        if not papers and _BOOK_RE.search(line):
            topic(clean_ws(line).lstrip("-*+ "), A_BOOK)
            continue
        if not papers and _REFERENCE_RE.search(re.sub(r"^\s*#.*", "", line)) and not re.fullmatch(r"\W*\d+\W*", line):
            topic(clean_ws(line).lstrip("-*+ "), NO_PAPER)
            continue
        if bullet:
            if not papers:
                name = clean_ws(_CHECKBOX_RE.sub("", bullet.group(2))).strip(":*_ ")
                bullets.append(topic(name, NO_PAPER, name.lower() in STATUS_WORDS, indent=indent))
                gap = False
                continue
        elif not papers:
            mark = HEADING_RE.match(line)
            name = clean_ws(mark.group(2) if mark else line).strip(":*_ ")
            if not mark and (len(name) > _PROSE_CHARS or name.endswith((".", "!", "?")) or name[0].islower() and len(name.split()) > _PROSE_WORDS):
                topic(name, NO_PAPER)  # leaves "gap" as it is
                continue
            if name in titles:   # the headings above it stay in force
                topic(name, NO_PAPER)
                continue
            bullets, gap = [], False
            level, status = len(mark.group(1)) if mark else plain, name.lower() in STATUS_WORDS
            _close(heads, level, status, bool(mark))
            heads.append(topic(name, EMPTY_HEADING if mark or status else NO_PAPER, status,
                               level=level, holds=False))
            continue
        if gap and not bullet and line[0] not in " \t":  # no longer part of the bullet points
            bullets = []
        gap = False
        above = heads + bullets
        for entry in above:
            entry["count"] += len(papers)
        section = next((e["name"] for e in reversed(above) if e["status"]), "")
        for link_text, url in papers:
            items.append({"text": link_text, "url": url, "section": section,
                          "headings": [e["name"] for e in above if not e["status"]]})
    used = lambda e: e["count"] and e["name"] not in titles  # noqa: E731
    for item in items:
        item["headings"] = [h for h in item["headings"] if h not in titles]
    return items, [{"text": e["name"], "reason": e["reason"],
                    "headings": [a["name"] for a in e["above"] if not a["status"]],
                    "section": next((a["name"] for a in reversed(e["above"]) if a["status"]), "")} for e in lines if not used(e)]


def _close(heads, level, status, marked):
    """End the headings that a new one of this level does not belong to (in place).

    Headings without "#" all have the same level, so there the order decides: a status word
    under a topic belongs to it; a topic straight after a status word is held by it, and so
    are the topics that follow.
    """
    while heads:
        last = heads[-1]
        if last["level"] < level:
            return
        if last["level"] == level and not marked:
            if status and not last["status"] and not (len(heads) > 1 and heads[-2]["holds"]):
                return
            if not status and last["status"]:
                if last["holds"] or (not last["count"] and len(heads) == 1):
                    last["holds"] = True
                    return
        heads.pop()
