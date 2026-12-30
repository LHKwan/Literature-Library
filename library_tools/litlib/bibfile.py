"""Reading ``.bib`` files as Zotero, Mendeley, JabRef and other programs write them."""
from __future__ import annotations

import re
import unicodedata

from .bibtex import braces_match, from_latex
from .cleanup import abbreviate, tex_to_text, tidy_journal, tidy_title
from .finding import mistyped_isbn
from .itemtypes import STORED
from .names import tidy_name
from .pdfs import ids_from_text, is_arxiv_doi
from .settings import ARXIV_ID_RE, ARXIV_URL_RE, DOI_RE
from .text import OTHERS, bare_doi, clean_ws, is_others, norm_title, split_name, tex_accents

_START = re.compile(r"@\s*([A-Za-z]+)\s*([{(])")
_LINE_START = re.compile(r"^[ \t]*@\s*[A-Za-z]+\s*[{(]", re.M)
_FIELD = re.compile(r"\s*([^\s=,{}\"#]+)\s*=\s*")
_MONTHS = {m: m for m in "jan feb mar apr may jun jul aug sep oct nov dec".split()}

# --- TeX ------------------------------------------------------------------------------------
_SIGNS = {"ss": "ß", "ng": "ŋ", "NG": "Ŋ", "o": "ø", "O": "Ø", "l": "ł", "L": "Ł", "ae": "æ", "AE": "Æ", "oe": "œ", "OE": "Œ",
          "aa": "å", "AA": "Å", "i": "ı", "j": "ȷ", "dh": "ð", "DH": "Ð", "th": "þ", "TH": "Þ", "dj": "đ",
          "DJ": "Đ", "S": "§", "P": "¶", "ldots": "…", "dots": "…", "textellipsis": "…", "textendash": "–",
          "textemdash": "—", "textquoteright": "’", "textquoteleft": "‘", "textquotedblleft": "“",
          "textquotedblright": "”", "textquotesingle": "'", "textquotedbl": '"', "guillemotleft": "«",
          "guillemotright": "»", "textdegree": "°", "textmu": "µ", "textperiodcentered": "·", "textbullet": "•",
          "copyright": "©", "textregistered": "®", "texttrademark": "™", "pounds": "£", "textless": "<",
          "textgreater": ">", "textbar": "|", "slash": "/", "quad": " ", "qquad": " ", "newline": " ", "par": " "}
# signs that TeX, or tex_to_text, would read as something else: put in at the very end
_LATER = {"textbackslash": "\\", "backslash": "\\", "textasciitilde": "~", "textasciicircum": "^",
          "textunderscore": "_", "textdollar": "$", "{": "{", "}": "}", "$": "$", "~": "~"}
_HELD = {name: chr(0xE000 + i) for i, name in enumerate(_LATER)}   # private characters stand for them
_FORMULA = re.compile(r"(?<!\\)(\$\$?)((?:\\.|[^\\$])+?)\1", re.S)
_GREEK = ("alpha|beta|gamma|delta|epsilon|zeta|eta|theta|kappa|lambda|mu|nu|xi|pi|rho|sigma|tau|upsilon|phi|chi|psi|omega")
_COMMAND = re.compile(r"\\([A-Za-z]+)\*?\s*(\{\})?")


def _words(text):
    """A piece of TeX without formulas as plain text."""
    text = re.sub(r"\\(?:url|path)\s*\{([^{}]*)\}", r"\1", text)
    text = re.sub(r"\\href\s*\{[^{}]*\}\s*\{([^{}]*)\}", r"\1", text)
    text = re.sub(r"\\([{}$~])(?!\{\})", lambda m: _HELD[m[1]] if m[1] != "~" else m[0], text)
    text = tex_accents(from_latex(text))
    text = re.sub(r"\\([~^])\{\}", lambda m: _HELD["~" if m[1] == "~" else "textasciicircum"], text)
    text = re.sub(r"\\[,;: ]|\\\\", " ", re.sub(r"\\[-/!]", "", text))

    def command(m):
        name = m[1]
        if name in _LATER:
            return _HELD[name]
        if name in _SIGNS:
            return _SIGNS[name]
        if re.fullmatch("text(" + _GREEK + ")", name, re.I):   # {\\textalpha}
            return "\\" + name[4:] + "\ue101"
        return m[0]
    text = _COMMAND.sub(command, text)
    text = tex_to_text("\ue100" + text + "\ue100").strip("\ue100")   # styles, dashes, quotation marks (its ends keep their spaces)
    text = re.sub(r"\\[A-Za-z]+\*?\s*(?=\{)", "", text)         # another command: what it is applied to
    text = re.sub(r"(\\[A-Za-z]+)\ue101?", r"$\1$", text)   # a sign without its dollars: \alpha-RuCl3
    return re.sub(r"[{}]", "", text)


def _outside(text, func):
    out, last = [], 0
    for m in _FORMULA.finditer(text):
        out += [func(text[last:m.start()]), m[0]]
        last = m.end()
    return "".join([*out, func(text[last:])])


def plain(value, lines=False):
    """The text of a BibTeX field.

    Parameters
    ----------
    value : str
        The field as in the file.
    lines : bool
        Keep the line breaks (for notes).

    Returns
    -------
    str
        With accented letters and signs instead of commands, without the braces that protect
        capitals; formulas in ``$...$`` stay.
    """
    if lines:
        text = str(value).replace("\r\n", "\n")
        return re.sub(r"\n{3,}", "\n\n", "\n".join(plain(line) for line in text.split("\n"))).strip()
    text = re.sub(r"\\text(sub|super)script\s*\{([^{}]*)\}", lambda m: f"${'_' if m[1] == 'sub' else '^'}{{{m[2]}}}$", str(value))
    text = _outside(text, _words)
    for name, held in _HELD.items():
        text = text.replace(held, _LATER[name])
    return clean_ws(text)


def _split(text, at):
    """Pieces of a text at a pattern, where it is not inside braces."""
    out, depth, last = [], 0, 0
    for m in re.finditer(r"\\.|[{}]|" + at, text, re.S):
        if m[0] == "{":
            depth += 1
        elif m[0] == "}":
            depth -= 1
        elif m[0][0] != "\\" and depth <= 0:
            out.append(text[last:m.start()])
            last = m.end()
    return [p.strip() for p in [*out, text[last:]] if p.strip()]


# --- the file -------------------------------------------------------------------------------
class _Broken(ValueError):
    """An entry that ends too early or whose braces do not match."""


def _braced(text, at):
    """End of the group that starts with the brace at ``at`` (the place after its last brace)."""
    depth = 0
    for m in re.compile(r"[{}]").finditer(text, at):
        depth += 1 if m[0] == "{" else -1
        if not depth:
            return m.end()
    raise _Broken


def _quoted(text, at):
    """End of a value in quotation marks; those inside braces do not count."""
    depth = 0
    for m in re.compile(r'[{}"]').finditer(text, at + 1):
        if m[0] == '"' and not depth:
            return m.end()
        depth += (m[0] == "{") - (m[0] == "}")
    raise _Broken


def _value(text, at, strings):
    """A field's value from ``at``, with ``#`` and abbreviations; and the place after it."""
    parts = []
    while True:
        while text[at:at + 1].isspace():
            at += 1
        if text[at:at + 1] == "{":
            end = _braced(text, at)
            parts.append(text[at + 1:end - 1])
        elif text[at:at + 1] == '"':
            end = _quoted(text, at)
            parts.append(text[at + 1:end - 1])
        else:
            m = re.compile(r"[^\s,#{}()\"]+").match(text, at)
            if not m:
                raise _Broken
            end = m.end()
            parts.append(strings.get(m[0].lower(), m[0]))
        if _LINE_START.search(parts[-1]):   # a brace is missing: this holds the entries after it
            raise _Broken
        m = re.compile(r"\s*#").match(text, end)
        if not m:
            return "".join(parts), end
        at = m.end()


def _fields(text, at, closing, strings):
    """The ``name = value`` pairs from ``at`` to the end of an entry, and the place after it."""
    out = []
    while True:
        at = re.compile(r"[\s,]*").match(text, at).end()
        if text[at:at + 1] == closing:
            return out, at + 1
        m = _FIELD.match(text, at)
        if not m:
            raise _Broken
        value, at = _value(text, m.end(), strings)
        out.append((m[1].lower(), value))


def read_bib(text):
    """The entries of a ``.bib`` file.

    Parameters
    ----------
    text : str
        The file.

    Returns
    -------
    tuple of (list of dict, list of str)
        Per entry ``type``, ``key`` and ``fields`` (name -> list of the values as written, since
        Zotero repeats ``annote``); and the first lines of entries that cannot be read.
    """
    strings, entries, unread, at = dict(_MONTHS), [], [], 0
    while True:
        m = _START.search(text, at)
        if not m:
            return entries, unread
        kind, closing = m[1].lower(), "}" if m[2] == "{" else ")"
        try:
            if kind in ("comment", "preamble"):   # JabRef keeps its settings in comments
                at = _braced(text, m.end() - 1) if m[2] == "{" else m.end()
            elif kind == "string":
                pairs, at = _fields(text, m.end(), closing, strings)
                strings.update(pairs)
            else:
                k = re.compile(r"\s*([^\s,=}\"{]*)\s*(?:,|(?=[}]))").match(text, m.end())
                if not k:   # an address like name@example(...) in a comment, or no key
                    k = re.compile(r"\s*()(?=[A-Za-z\-]+\s*=)").match(text, m.end())
                    if not k:
                        raise _Broken
                pairs, at = _fields(text, k.end(), closing, strings)
                fields = {}
                for name, value in pairs:
                    fields.setdefault(name, []).append(value)
                if fields:
                    entries.append({"type": kind, "key": k[1], "fields": fields})
        except _Broken:
            if text.rfind("\n", 0, m.start()) == -1 or not text[text.rfind("\n", 0, m.start()) + 1:m.start()].strip():
                if kind not in ("comment", "preamble", "string"):
                    unread.append(clean_ws(text[m.start():m.start() + 100].partition("\n")[0]))
            after = _LINE_START.search(text, m.end())
            if not after:
                return entries, unread
            at = after.start()


# what an entry with ``crossref`` takes over from the entry it names, if it lacks it
_INHERITED = ("journal", "journaltitle", "shortjournal", "year", "date", "publisher", "editor", "volume", "number", "series",
              "isbn", "edition", "eventtitle", "school", "institution")


def inherit(entries):
    """Fill in what entries take over by ``crossref``, as BibTeX and biber do (in place).

    Parameters
    ----------
    entries : list of dict
        Those of :func:`read_bib`. The title of the named volume becomes ``booktitle``.
    """
    by_key = {}
    for entry in entries:
        by_key.setdefault(entry["key"].lower(), entry)

    def fill(entry, below=()):
        named = next((v.strip() for v in entry["fields"].get("crossref", ()) if v.strip()), "")
        parent = by_key.get(named.lower())
        if parent is None or parent is entry or any(parent is e for e in below):
            return
        fill(parent, (*below, entry))
        mine, theirs = entry["fields"], parent["fields"]
        if parent["type"] != "article":
            mine.setdefault("booktitle", theirs.get("booktitle") or theirs.get("title") or [""])
        dated = "year" in mine or "date" in mine
        for name in _INHERITED:
            if name in theirs and not (dated and name in ("year", "date")):
                mine.setdefault(name, theirs[name])
    for entry in entries:
        fill(entry)


_LINK = re.compile(r"https?://[^\s{}]+")

# --- what an entry says ---------------------------------------------------------------------
_TYPES = {"article": "article", "book": "book", "booklet": "book", "mvbook": "book", "collection": "book",
          "mvcollection": "book", "proceedings": "book", "inbook": "chapter", "incollection": "chapter",
          "bookinbook": "chapter", "inreference": "chapter", "inproceedings": "conference", "conference": "conference",
          "phdthesis": "thesis", "mastersthesis": "thesis", "thesis": "thesis", "dataset": "dataset", "software": "software"}
# what kinds of entry are called that the library has no kind of its own for
_CALLED = {"techreport": "Technical report", "report": "Report", "patent": "Patent", "standard": "Standard", "manual": "Manual"}
# journals as commands: all of aas_macros.sty, which the Astrophysics Data System uses
_JOURNALS = {"prl": "Physical Review Letters", "rmp": "Reviews of Modern Physics", "physrep": "Physics Reports",
             "apj": "The Astrophysical Journal", "apjl": "The Astrophysical Journal Letters", "aj": "The Astronomical Journal",
             "apjs": "The Astrophysical Journal Supplement Series", "nat": "Nature", "araa": "Annual Review of Astronomy and Astrophysics",
             "mnras": "Monthly Notices of the Royal Astronomical Society", "aap": "Astronomy & Astrophysics",
             "jcap": "Journal of Cosmology and Astroparticle Physics", "nphysa": "Nuclear Physics A",
             "apjlett": "The Astrophysical Journal Letters", "apjsupp": "The Astrophysical Journal Supplement Series", "astap": "Astronomy & Astrophysics",
             "actaa": "Acta Astronomica", "ao": "Applied Optics", "applopt": "Applied Optics", "apss": "Astrophysics and Space Science",
             "aapr": "The Astronomy and Astrophysics Review", "aaps": "Astronomy and Astrophysics Supplement Series", "azh": "Astronomicheskii Zhurnal",
             "baas": "Bulletin of the American Astronomical Society", "bain": "Bulletin of the Astronomical Institutes of the Netherlands",
             "caa": "Chinese Astronomy and Astrophysics", "cjaa": "Chinese Journal of Astronomy and Astrophysics", "icarus": "Icarus",
             "jrasc": "Journal of the Royal Astronomical Society of Canada", "memras": "Memoirs of the Royal Astronomical Society",
             "na": "New Astronomy", "nar": "New Astronomy Reviews", "pasa": "Publications of the Astronomical Society of Australia",
             "pasp": "Publications of the Astronomical Society of the Pacific", "pasj": "Publications of the Astronomical Society of Japan",
             "rmxaa": "Revista Mexicana de Astronom\u00eda y Astrof\u00edsica", "qjras": "Quarterly Journal of the Royal Astronomical Society",
             "skytel": "Sky and Telescope", "solphys": "Solar Physics", "sovast": "Soviet Astronomy", "ssr": "Space Science Reviews",
             "zap": "Zeitschrift f\u00fcr Astrophysik", "iaucirc": "IAU Circulars", "aplett": "Astrophysical Letters", "apspr": "Astrophysics Space Physics Research",
             "fcp": "Fundamentals of Cosmic Physics", "gca": "Geochimica et Cosmochimica Acta", "grl": "Geophysical Research Letters",
             "jcp": "The Journal of Chemical Physics", "jgr": "Journal of Geophysical Research",
             "jqsrt": "Journal of Quantitative Spectroscopy and Radiative Transfer", "memsai": "Memorie della Societ\u00e0 Astronomica Italiana",
             "physscr": "Physica Scripta", "planss": "Planetary and Space Science", "procspie": "Proceedings of SPIE", "psj": "The Planetary Science Journal",
             # not in those: what people call journals of other fields of physics
             "jfm": "Journal of Fluid Mechanics", "pof": "Physics of Fluids", "pop": "Physics of Plasmas", "physd": "Physica D", "physa": "Physica A",
             "physb": "Physica B", "arfm": "Annual Review of Fluid Mechanics", "arcmp": "Annual Review of Condensed Matter Physics",
             "jpa": "Journal of Physics A", "jpb": "Journal of Physics B", "jpcm": "Journal of Physics: Condensed Matter", "jsp": "Journal of Statistical Physics",
             "jstat": "Journal of Statistical Mechanics: Theory and Experiment", "jmp": "Journal of Mathematical Physics", "cmp": "Communications in Mathematical Physics",
             "jhep": "Journal of High Energy Physics", "plb": "Physics Letters B", "pla": "Physics Letters A", "npb": "Nuclear Physics B",
             "epl": "Europhysics Letters", "epjc": "The European Physical Journal C", "epjb": "The European Physical Journal B", "njp": "New Journal of Physics",
             "cqg": "Classical and Quantum Gravity", "apl": "Applied Physics Letters", "jap": "Journal of Applied Physics", "pnas": "Proceedings of the National Academy of Sciences",
             "rpp": "Reports on Progress in Physics", "natphys": "Nature Physics", "natmat": "Nature Materials", "natcom": "Nature Communications", "sci": "Science",
             "prx": "Physical Review X", "prxq": "PRX Quantum", "prresearch": "Physical Review Research", "prfluids": "Physical Review Fluids",
             "prapplied": "Physical Review Applied", "ptp": "Progress of Theoretical Physics", "jpsj": "Journal of the Physical Society of Japan",
             "zphys": "Zeitschrift f\u00fcr Physik", "annphys": "Annals of Physics", "ijmpa": "International Journal of Modern Physics A",
             "ijmpb": "International Journal of Modern Physics B", "mpla": "Modern Physics Letters A", "jcompphys": "Journal of Computational Physics",
             **{"pr" + x: f"Physical Review {x.upper()}" for x in "abcdex"}}


def _whole(name):
    """Whether braces hold a whole name together: ``{LIGO Scientific Collaboration}``."""
    try:
        return name.startswith("{") and not name.startswith("{\\") and _braced(name, 0) == len(name)
    except _Broken:
        return False


def people(value):
    """The names of an ``author`` or ``editor`` field.

    Parameters
    ----------
    value : str
        E.g. ``"Schollw{\\"o}ck, Ulrich and {LIGO Collaboration} and others"``.

    Returns
    -------
    list of dict
        ``{"given": ..., "family": ...}`` per person; the last is ``OTHERS`` for "and others".
    """
    out = []
    for name in _split(value, r"(?i:(?<=\s)and(?=\s))"):
        parts = _split(name, ",")
        if not parts:
            continue
        if name.lower() == "others":
            if out:
                out.append(dict(OTHERS))
            continue
        named = dict(p.split("=", 1) for p in parts if re.match(r"(family|given|prefix|suffix|useprefix)=", p))
        if named:   # BibLaTeX: family=Beijeren, given=H., prefix=van
            person = {"given": plain(named.get("given", "")),
                      "family": plain(" ".join(filter(None, map(named.get, ("prefix", "family", "suffix")))))}
        elif _whole(name):
            person = {"given": "", "family": plain(name)}
        elif len(parts) == 1:
            words = _split(name, r"\s+")
            person = {"given": plain(" ".join(words[:-1])), "family": plain(words[-1])} \
                if len(words) > 1 and _whole(words[-1]) else split_name(plain(name))
        else:   # Family, Given or Family, Jr., Given
            person = {"given": plain(parts[-1]), "family": clean_ws(" ".join(map(plain, parts[:-1])))}
        if person["family"] or person["given"]:
            out.append(tidy_name(person, typed=len(parts) > 1) if person["family"] and person["given"]
                       else {"given": "", "family": person["family"] or person["given"]})
    return out


def _with_group(authors, value):
    """The authors with the collaboration that INSPIRE and REVTeX keep in a field of its own.

    Parameters
    ----------
    authors : list of dict
        See :func:`people`.
    value : str
        E.g. ``LIGO Scientific, Virgo``.

    Returns
    -------
    list of dict
        With ``LIGO Scientific and Virgo Collaborations`` after the persons, unless it is there.
    """
    word = r"(?i)\b(?:the|collaborations?)\b"
    names = [clean_ws(re.sub(word, "", plain(v))) for v in _split(value, r",|;|(?i:(?<=\s)and(?=\s))")]
    names = list(dict.fromkeys(filter(None, names)))
    there = " ".join(a["family"] for a in authors if not a["given"]).lower()
    if not names or all(n.lower() in there for n in names):
        return authors
    whole = " and ".join(names)
    if not re.search(r"(?i)\b(consortium|group|team)$", whole):
        whole += " Collaborations" if len(names) > 1 else " Collaboration"
    at = len(authors) - (1 if authors and is_others(authors[-1]) else 0)
    return authors[:at] + [{"given": "", "family": whole}] + authors[at:]


def _numbers(get):
    """DOI and arXiv number of an entry ("" if it has none)."""
    doi, arxiv = bare_doi(re.sub(r"\$([<>_#&%])\$", r"\1", plain(get("doi")))), ""   # "$<$3::AID" in an old DOI
    eprint = clean_ws(get("arxivid") or get("eprint"))
    where = (get("archiveprefix") or get("eprinttype")).lower()
    if where in ("", "arxiv") or get("arxivid"):
        m = ARXIV_ID_RE.match(eprint) or ARXIV_URL_RE.search(eprint)
        arxiv = m[1] if m else ""
    links = [plain(get("url")), plain(get("link"))]
    if is_arxiv_doi(doi):
        links, doi = [re.sub(r"(?i)^10\.48550/arxiv\.", "arXiv:", doi)] + links, ""
    m = DOI_RE.fullmatch(doi)
    doi = m[1] if m else ""
    for text in links:
        if text and not (doi and arxiv):
            ids = ids_from_text(text)
            doi, arxiv = doi or ids["doi"], arxiv or ids["arxiv"]
    for name in ("journal", "journaltitle", "note", "number", "howpublished", "annotation" if get("note") else "note"):
        m = re.search(r"arXiv:\s*([^\s,;\[\]{}]+)", get(name), re.I)
        m = m and ARXIV_ID_RE.match(m[1].rstrip("."))
        if m:
            arxiv = arxiv or m[1]
    return doi, arxiv


def _letters(path):
    """A path with ``{\\aa}`` or ``{\\"{o}}`` as letters; other backslashes stay, as Windows has them."""
    return re.sub(r"\{\\(?:[A-Za-z]+|[^\sA-Za-z0-9])\s*(?:[A-Za-z]|\{[^{}]*\})?\}", lambda m: plain(m[0]), path)


def _attached(value):
    """The PDFs of a ``file`` field.

    Zotero, JabRef and Mendeley write ``title:path:type``, several with ``;`` between them, and a
    backslash before a ``:``, ``;`` or backslash of the path. Older versions leave it out.

    Returns
    -------
    list of dict
        ``about`` (the attachment's title) and ``paths``: how its path may be meant, the likeliest first.
    """
    value = re.sub(r"(?<!\\)\\([_&#%$])", r"\1", value)   # signs of LaTeX: Mendeley's "al\_2016.pdf"
    value = re.sub(r"\{?\$?\\(?:text)?backslash\$?(?:\{\}|\})?\$?", lambda m: "\\", value)
    out = []
    for one in re.split(r"(?<!\\);", re.sub(r"file:/+(?=[A-Za-z]:)|file://(?=/)", "", value)):
        parts = re.split(r"(?<!\\):", one)
        if len(parts) > 2:
            about, path, kind = parts[0], ":".join(parts[1:-1]), parts[-1]
            if re.fullmatch(r"\s*[A-Za-z]", about) and re.match(r"[\\/]", path) and re.search(r"\.pdf\s*$", kind, re.I):
                about, path = "", one   # C:\...: no title and no type
        else:
            about, path, kind = "", one, ""
            if len(parts) == 2 and not re.fullmatch(r"\s*[A-Za-z]", parts[0]):
                about, path = ("", parts[0]) if re.search(r"\.pdf\s*$", parts[0], re.I) else parts
        path = path.strip()
        if not re.search(r"\.pdf$", path, re.I) and "pdf" not in kind.lower() or not path:
            continue
        usual = re.sub(r"\\([\\:;])", r"\1", path)
        forms = [usual, plain(re.sub(r"\\(?=[A-Za-z0-9])", r"{\\textbackslash}", _letters(usual))), path]
        if re.match(r"(Users|home|Volumes|media|mnt)/", usual):   # Mendeley and JabRef drop the first slash
            forms = ["/" + usual, "/" + forms[1], usual]
        elif len(parts) > 2 and not about and "/" in usual and not re.match(r"[\\/]|[A-Za-z]:", usual):
            forms += ["/" + f for f in forms[:2]]   # the same for a library kept elsewhere
        out.append({"about": plain(about), "paths": list(dict.fromkeys(forms))})
    return out


def _list(value):
    """Keywords or groups, separated by commas or semicolons."""
    return list(dict.fromkeys(filter(None, map(plain, _split(value, ";" if ";" in value else ",")))))


def describe(entry):
    """What an entry says about its paper, in the library's words.

    Parameters
    ----------
    entry : dict
        One of :func:`read_bib`.

    Returns
    -------
    dict
        ``key``; ``meta`` (fields of a library record); ``keywords``, ``own_keywords`` (those you
        gave it in Mendeley), ``groups``, ``notes`` and ``files`` (see :func:`_attached`).
    """
    fields = entry["fields"]

    def get(*names):
        return next((v for n in names for v in fields.get(n, ()) if v.strip()), "")

    doi, arxiv = _numbers(get)
    m = re.search(r"(?<!\d)(1[0-9]|20)\d\d(?!\d)", get("year") or get("date"))
    series = get("series") if entry["type"] in ("inproceedings", "conference") and get("volume") else ""
    kind = _TYPES.get(entry["type"], "other")
    if entry["type"] == "inbook" and not get("booktitle", "journal", "journaltitle"):   # BibTeX: a part of the book that the title names
        kind = "book"
    if kind == "book":
        series = get("series")
    journal = clean_ws(get("journal", "journaltitle") or series or get("booktitle"))   # "PoS LATTICE2019, 276"
    macro = re.fullmatch(r"\{?\\([A-Za-z]+)\}?", journal)
    journal = tidy_journal(_JOURNALS.get(macro[1].lower(), macro[1]) if macro else plain(journal))
    on_arxiv = bool(arxiv) and (not journal or bool(re.match(r"arxiv|corr\b", journal, re.I)))
    if on_arxiv and kind in ("article", "other"):
        kind, journal = "preprint", ""
    elif kind == "other" and journal:
        kind = "article"
    authors, editors = _with_group(people(get("author")), get("collaboration")), people(get("editor"))
    short = plain(get("shortjournal", "journalabbreviation"))
    title, subtitle = plain(get("title")), plain(get("subtitle"))   # BibLaTeX
    if title and subtitle and norm_title(subtitle) not in norm_title(title):
        title += (" " if title[-1] in ":?!.\u2013\u2014" else ": ") + subtitle
    meta = {"title": tidy_title(title), "authors": authors or editors, "year": int(m[0]) if m else 0,
            "journal": journal, "journal_abbr": short or (journal if "." in journal else abbreviate(journal, kind=STORED.get(kind, kind))),
            "volume": plain(get("volume") or (get("number") if kind == "book" and journal else "")), "issue": plain(get("number", "issue")) if kind == "article" else "",
            "pages": re.sub(r"\s*[-\u2013\u2014]+\s*", "-", plain(get("pages"))) or plain(get("eid")),
            "publisher": plain(get("publisher")) if kind != "preprint" else "", "doi": doi, "arxiv": arxiv,
            "abstract": plain(get("abstract")), "published": kind != "preprint"}
    if arxiv:
        meta["arxiv_category"] = plain(get("primaryclass", "eprintclass"))
    if editors and not authors:
        meta["editors_only"] = True
    isbn = plain(get("isbn")).split(" ")[0]
    extra = {"editors": editors if authors else [], "edition": plain(get("edition")), "isbn": "" if mistyped_isbn(isbn) else isbn,
             "institution": plain(get("school", "institution", "organization", "holder")) if kind in ("thesis", "other") else "",
             "event": plain(get("eventtitle")), "version": plain(get("version"))}
    if kind == "thesis":
        said = entry["type"] + " " + plain(get("type"))
        extra["degree"] = next((d for d, words in (("master", r"master|\bm\.?sc|diplom|magister"), ("bachelor", r"bachelor|\bb\.?sc"),
                                                   ("habilitation", "habilitation")) if re.search(words, said, re.I)), "phd")
    if not (doi or arxiv):   # no service knows more: what the file says of it is all there is
        how = _LINK.sub("", plain(get("howpublished"))).strip(" ,;:.")
        part = f"Chapter {plain(get('chapter'))}" if entry["type"] == "inbook" and kind == "book" and get("chapter") else ""
        note = [part, plain(get("note", "addendum")), f"Accessed {plain(get('urldate'))}" if get("urldate") else ""]
        if kind == "other":
            called = plain(get("type")) if " " in get("type") else ""   # not BibLaTeX's own words, such as "techreport"
            called = called or _CALLED.get(entry["type"], "")
            how = how or clean_ws(f"{called} {plain(get('number', 'version'))}" if called else "")
        else:
            note.insert(0, how)
        extra["howpublished"] = how if kind == "other" else ""
        extra["note"] = ". ".join(dict.fromkeys(n.rstrip(".") for n in note if n and not re.match(r"cited by", n, re.I) and not _LINK.fullmatch(n)))
    for name, value in extra.items():
        if value:
            meta[name] = value
    for name, value in meta.items():   # one brace too many would break library.bib
        if isinstance(value, str) and name != "abstract" and not braces_match(value):
            meta[name] = re.sub(r"[{}]", "", value)
    links = _LINK.search(plain(get("url", "link"))), _LINK.search(plain(get("howpublished"))), _LINK.fullmatch(plain(get("note")))
    url = next((m[0].rstrip(".,;") for m in links if m), "")
    if url and not re.search(r"//(dx\.)?doi\.org/|//arxiv\.org/", url):
        meta["url"] = url
    own = _list(get("mendeley-tags"))
    notes = [plain(v, lines=True) for n in ("annote", "annotation", "comment") for v in fields.get(n, ())]
    return {"key": plain(entry["key"]), "kind": kind, "meta": meta, "own_keywords": own,
            "keywords": list(dict.fromkeys(own + _list(get("keywords", "keyword")))),
            "groups": [re.sub(r"\s*/\s*", " - ", g) for g in _list(get("mendeley-groups", "groups"))],
            "notes": "\n\n".join(filter(None, dict.fromkeys(notes))),
            "files": [f for n in ("file", "pdf", "local-url") for v in fields.get(n, ()) for f in _attached(v)]}
