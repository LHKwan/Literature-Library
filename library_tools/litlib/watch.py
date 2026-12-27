"""New papers on arXiv for the keywords and authors you typed: the questions to arXiv.

arXiv finds a phrase in the singular and the plural, with or without a hyphen. Papers have
"A. Kitaev" as well as "Alexei Kitaev", so an author is asked for by surname with the first name or its
initial; arXiv may find these words in two different authors, which is sorted out here.
"""
from __future__ import annotations

import re

from .metadata import arxiv_entries
from .text import ascii_fold, clean_ws, fold_for_search, other_script, split_name

PAGE = 100         # papers per request
AT_MOST = 300      # papers per question; more means that it is too wide
TERMS = 15         # keywords or authors per question, so that its address is not too long
LINES = 60         # keywords, and authors, that can be typed
# archives, those with parts as "archive: parts"
_TAXONOMY = """
astro-ph: CO EP GA HE IM SR
cond-mat: dis-nn mes-hall mtrl-sci other quant-gas soft stat-mech str-el supr-con
cs: AI AR CC CE CG CL CR CV CY DB DC DL DM DS ET FL GL GR GT HC IR IT LG LO MA MM MS NA NE NI OH OS PF PL RO SC SD SE SI SY
econ: EM GN TH
eess: AS IV SP SY
gr-qc
hep-ex
hep-lat
hep-ph
hep-th
math: AC AG AP AT CA CO CT CV DG DS FA GM GN GR GT HO IT KT LO MG MP NA NT OA OC PR QA RA RT SG SP ST
math-ph
nlin: AO CD CG PS SI
nucl-ex
nucl-th
physics: acc-ph ao-ph app-ph atm-clus atom-ph bio-ph chem-ph class-ph comp-ph data-an ed-ph flu-dyn gen-ph geo-ph hist-ph ins-det med-ph optics plasm-ph pop-ph soc-ph space-ph
q-bio: BM CB GN MN NC OT PE QM SC TO
q-fin: CP EC GN MF PM PR RM ST TR
quant-ph
stat: AP CO ME ML OT TH
"""
ARCHIVES = {line.split(":")[0]: line.partition(":")[2].split() for line in _TAXONOMY.strip().splitlines()}
_CATEGORIES = {name.lower(): name for archive, parts in ARCHIVES.items() for name in [archive, *(f"{archive}.{p}" for p in parts)]}


def categories(text):
    """The arXiv categories in a text such as "quant-ph, cond-mat.str-el".

    Parameters
    ----------
    text : str
        Names separated by commas, spaces or lines, in any case.

    Returns
    -------
    list of str
        The categories as arXiv writes them, each once.

    Raises
    ------
    ValueError
        If arXiv has no such category.
    """
    out = []
    for name in re.split(r"[\s,;]+", text.strip().lower()):
        name = name.removesuffix(".*").strip(".")
        if not name:
            continue
        if name not in _CATEGORIES:
            archive = _CATEGORIES.get(name.split(".")[0])
            hint = (f"{archive} has: " + ", ".join(ARCHIVES[archive]) if archive and ARCHIVES.get(archive)
                    else "write them as arXiv does, e.g. quant-ph or cond-mat.str-el")
            raise ValueError(f"arXiv has no category “{name[:40]}” ({hint}).")
        out.append(_CATEGORIES[name])
    return list(dict.fromkeys(out))


def _askable(words):
    """Whether arXiv's search can find words: without Latin letters nothing would be left to ask, which fits every paper."""
    return bool(re.search(r"[A-Za-z]", ascii_fold(words))) and not other_script(words)


def lines(text, what):
    """Keywords or authors, one per line (or separated by semicolons), without quotation marks.

    Parameters
    ----------
    text : str
        What was typed.
    what : str
        ``"keywords"`` or ``"authors"``, for the error message.

    Returns
    -------
    list of str
        Each once.

    Raises
    ------
    ValueError
        If there are too many, or one is too long or has no letter.
    """
    out = [clean_ws(re.sub(r'["“”„()\[\]]', " ", part)).strip(" ,.") for part in re.split(r"[\n;]", text)]
    out = list({p.lower(): p for p in reversed(out) if p}.values())[::-1]
    for part in out:
        if len(part) > 100 or not re.search(r"[^\W\d_]", part):
            raise ValueError(f"“{part[:60]}” cannot be searched for: write one of the {what} per line.")
        if not _askable(part):
            raise ValueError(f"“{part[:60]}” cannot be searched for: arXiv has titles, abstracts and names in Latin letters only.")
    if len(out) > LINES:
        raise ValueError(f"at most {LINES} {what}, please")
    return out


def _phrase(words):
    """A phrase for arXiv's search, which knows letters and digits only."""
    return '"' + " ".join(re.findall(r"\w+", ascii_fold(words))) + '"'


def _author(name):
    """arXiv's search for an author, by whole words: ``au:"kitaev" AND (au:"alexei" OR au:"a")`` for "Alexei
    Kitaev". To arXiv an accent makes no difference and a hyphenated name is one word, so a surname is asked
    with hyphens and with spaces. An initial alone says too little to be asked for."""
    who = split_name(name)
    plain = lambda s: re.sub(r"[^\w\s'-]", "", ascii_fold(re.sub("[\u2010-\u2015]", "-", s.replace("\u2019", "'")))).lower()  # noqa: E731
    either = lambda words: " OR ".join(f'au:"{w}"' for w in dict.fromkeys(words))  # noqa: E731
    family = re.split(r"[\s-]+", plain(who["family"]).strip(" -"))
    asked = either(["-".join(family), " ".join(family)])
    first = plain(re.split(r"[\s.]+", who["given"].strip())[0])
    short = first.split("-")[0]
    if len(short) > 1:
        asked = f"({asked}) AND ({either([first, short, short[0]])})"
    return f"({asked})"


def _by(entry, name):
    """Whether a paper has the author ``name``: the surname, and the first name as far as both give it."""
    who = split_name(name)
    fold = lambda s: re.sub(r"\W+", " ", fold_for_search(s)).strip()  # noqa: E731
    for author in entry["authors"]:
        if fold(author.get("family", "")) != fold(who["family"]):
            continue
        typed, has = fold(who["given"]).split(" ")[0], fold(author.get("given", "")).split(" ")[0]
        if typed.startswith(has) or has.startswith(typed):
            return True
    return False


def _names(entry, phrase):
    """Whether a phrase is in the title or abstract, allowing for other endings and hyphens."""
    stems = [re.escape(re.sub(r"(?<=\w{3})(e?s|ing|ed)$", "", w)) + r"\w{0,4}" for w in re.findall(r"\w+", fold_for_search(phrase))]
    return bool(stems and re.search(r"\b" + r"\W+".join(stems) + r"\b", fold_for_search(entry["title"] + " . " + entry["abstract"])))


def new_papers(wish, since, until):
    """Papers submitted to arXiv between two days that fit a watch.

    Parameters
    ----------
    wish : dict
        ``categories``, ``words`` and ``authors`` (lists; no category means all of arXiv).
    since, until : datetime.date
        First and last day.

    Returns
    -------
    found : list of dict
        Records of :func:`..metadata.arxiv_entries`, the newest first, with ``why``: the keywords
        and authors that were found in them.
    more : bool
        Whether there were more than :data:`AT_MOST` for a question.

    Raises
    ------
    NetworkError
        If arXiv cannot be reached.
    """
    place = " OR ".join(f"cat:{part}" for c in wish["categories"] for part in ([f"{c}.{p}" for p in ARCHIVES.get(c, [])] or [c]))
    days = f"submittedDate:[{since:%Y%m%d}0000 TO {until:%Y%m%d}2359]"
    found, more = {}, False
    for kind, terms in (("words", [f"ti:{_phrase(w)} OR abs:{_phrase(w)}" for w in wish["words"] if _askable(w)]),
                        ("authors", [_author(a) for a in wish["authors"] if _askable(a)])):
        for first in range(0, len(terms), TERMS):
            query = " AND ".join([f"({x})" for x in (place, " OR ".join(terms[first:first + TERMS])) if x] + [days])
            for start in range(0, AT_MOST, PAGE):
                entries = arxiv_entries({"search_query": query, "sortBy": "submittedDate", "sortOrder": "descending",
                                         "start": start, "max_results": PAGE})
                for entry in entries:
                    if kind == "words" or any(_by(entry, a) for a in wish["authors"]):
                        found.setdefault(entry["arxiv"], entry)
                if len(entries) < PAGE:
                    break
            else:
                more = True
    for entry in found.values():
        entry["why"] = [w for w in wish["words"] if _names(entry, w)] + [a for a in wish["authors"] if _by(entry, a)]
    return sorted(found.values(), key=lambda e: (e["submitted"], e["arxiv"]), reverse=True), more
