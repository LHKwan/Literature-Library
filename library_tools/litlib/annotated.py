"""An annotated bibliography: papers with their summaries and notes, as Markdown or LaTeX."""
from __future__ import annotations

import re
import urllib.parse

from .records import journal_name, names_text, venue_text
from .tex import IMAGE, LINK, PAGE_LINK, NoteTex, document, macro_list, standard_links, tex_link, text_to_tex
from .text import clean_ws, outside_math, strip_tags

MANY_AUTHORS = 10   # a longer list is cut after the first ones
FORMS = {"markdown": ".md", "latex": ".tex"}


def _people(rec):
    """The authors with their given names."""
    text = names_text(rec.get("authors") or [], MANY_AUTHORS)
    return text + (" (eds.)" if text and rec.get("editors_only") else "")


def _venue(rec, full_journal):
    """Where it appeared: the text before the volume, the volume, and the text after it."""
    text = "" if not rec.get("published") and rec.get("arxiv") else venue_text(rec, full_journal)
    name, volume = journal_name(rec, full_journal), str(rec.get("volume") or "")
    if volume and name and text.startswith(f"{name} {volume}"):
        return name, volume, text[len(name) + 1 + len(volume):]
    return re.sub(r" \(book\)$", "", text), "", ""


def _sentence(where, people, rest):
    """The authors, then where it appeared; without a second full stop after "et al."."""
    return ((" " if people.endswith(".") else ". ") if where else " ").join(filter(None, [people, rest]))


def _links(rec):
    """``(words, address)`` of its DOI and arXiv number, or of its web page."""
    out = []
    if rec.get("doi"):
        out.append((f"doi:{rec['doi']}", "https://doi.org/" + urllib.parse.quote(rec["doi"], safe="/:;,.")))
    if rec.get("arxiv"):
        out.append((f"arXiv:{rec['arxiv']}", "https://arxiv.org/abs/" + rec["arxiv"]))
    if not out and rec.get("url"):
        out.append((rec["url"], rec["url"]))
    return out


def _outside_code(text, pattern, change):
    """``re.sub`` for the parts of a Markdown text that are not code."""
    return re.sub(rf"^```[\s\S]*?^```|`[^`\n]+`|{pattern}", lambda m: m[0] if m[0][0] == "`" else change(m), text, flags=re.M)


def _standard(text, paper=lambda name: None):
    """:func:`standard_links` for the parts of a note that are not code."""
    return "".join(part if part[:1] == "`" else standard_links(part, paper)
                   for part in re.split(r"(^```[\s\S]*?^```|`[^`\n]+`)", text, flags=re.M))


def _markdown_note(text, paper):
    """A note that goes below the heading of its paper, without links that work only in the app."""
    def link(m):
        known = paper(m[2])
        page = re.fullmatch(r"#page=(\d+)", m[3] or "")
        return m[0] if not known else m[4] or known[0] + (f", p. {page[1]}" if page else "")
    text = _outside_code(_standard(text, paper), LINK.pattern, link)
    text = _outside_code(text, r"^\s*\|.*\|\s*$", lambda m: _bars_in_formulas(m[0]))
    text = _outside_code(text, PAGE_LINK.pattern, lambda m: re.match(PAGE_LINK, m[0])[1])
    return _outside_code(text, r"^#{1,4}(?=\s)", lambda m: m[0] + "##").strip()


def _bars_in_formulas(row):
    """A row of a table whose formulas have no "|", which other programs take for the end of the cell."""
    return re.sub(r"(?<!\\)\$[^$]+\$", lambda m: re.sub(r"(\\?)\|", lambda b: r"\Vert " if b[1] else r"\vert ", m[0]), row)


def _plain_markdown(text):
    """A title or name whose signs should not be read as Markdown."""
    return outside_math(clean_ws(text), lambda s: re.sub(r"([\\*_`\[\]<>])", r"\\\1", s))


def markdown(title, date, entries, paper):
    """The bibliography as Markdown (see :func:`annotated`)."""
    out = [f"# {_plain_markdown(title)}", f"*{date}*"]
    for e in entries:
        rec = e["record"]
        name, volume, rest = e["venue"]
        where = (f"*{_plain_markdown(name)}*" if name else "") + (f" **{volume}**" if volume else "") + rest
        year = f"({rec['year']})" if rec.get("year") else ""
        links = " · ".join(f"[{_plain_markdown(words)}]({url})" for words, url in _links(rec))
        first = _sentence(where, _plain_markdown(_people(rec)), clean_ws(f"{where} {year}"))
        out.append("## " + _plain_markdown(strip_tags(rec.get("title") or "Untitled")))
        out.append("  \n".join(filter(None, [first, links, f"Key: `{rec['key']}`" if rec.get("key") else ""])))
        out += [f"**{words}** [Notice]({url})" for words, url in e["notices"]]
        out += [f"**{name}.** " + text for name, text in e["texts"]]
        if e["note"]:
            out.append("**Notes.**\n\n" + _markdown_note(e["note"], paper))
    return "\n\n".join(out) + "\n"


def latex(title, date, entries, paper, image, macros):
    """The bibliography as a LaTeX document (see :func:`annotated`)."""
    out = []
    for e in entries:
        rec = e["record"]
        tex = NoteTex(rec.get("key") or rec["id"], paper, image)
        name, volume, rest = e["venue"]
        where = (rf"\emph{{{text_to_tex(name)}}}" if name else "") + (rf" \textbf{{{text_to_tex(volume)}}}" if volume else "") + re.sub(r"(?<=\d)-(?=\d)", "--", text_to_tex(rest))
        year = f"({rec['year']})" if rec.get("year") else ""
        links = r" $\cdot$ ".join(tex_link(url, text_to_tex(words)) for words, url in _links(rec))
        first = _sentence(where, text_to_tex(_people(rec)), clean_ws(f"{where} {year}"))
        lines = [first, links, rf"Key: \texttt{{{text_to_tex(rec['key'])}}}" if rec.get("key") else ""]
        out.append(r"\phantomsection" + (rf"\label{{paper:{rec['key']}}}" if rec.get("key") else "") + "\n"
                   rf"\section*{{{tex.line(strip_tags(rec.get('title') or 'Untitled'))}}}")
        out.append("\\\\\n".join(filter(None, lines)))
        out += [rf"\textbf{{{text_to_tex(words)}}} {tex_link(url, 'Notice')}" for words, url in e["notices"]]
        out += [rf"\textbf{{{name}.}} " + tex(text) for name, text in e["texts"]]
        if e["note"]:
            out.append("\\textbf{Notes.}\n\n" + tex(e["note"]))
    return document(title, date, "\n\n".join(out), macros)


def annotated(form, title, date, papers, paper, image, macros="", full_journal=False):
    """Write an annotated bibliography.

    Parameters
    ----------
    form : str
        ``markdown`` or ``latex``.
    title, date : str
        Of the document.
    papers : list of dict
        For each paper its ``record``, its ``notices`` (sentence, address), the ``texts`` to
        print (name, text) and its ``note`` in Markdown.
    paper, image : callable
        See :class:`..tex.NoteTex`.
    macros : str, optional
        Your own LaTeX macros.
    full_journal : bool
        Full names of the journals instead of abbreviations.

    Returns
    -------
    str
        The text of the file.
    """
    entries = [{**p, "venue": _venue(p["record"], full_journal)} for p in papers]
    if form == "latex":
        return latex(title, date, entries, paper, image, macros)
    text, own = markdown(title, date, entries, paper), [m for m in macro_list(macros) if re.match(r"\\[A-Za-z]+\*?\s*\{?\s*\\[A-Za-z]+", m)]
    if any(re.search(re.escape(re.match(r"\\[A-Za-z]+\*?\s*\{?\s*(\\[A-Za-z]+)", m)[1]) + r"(?![A-Za-z])", text) for m in own):
        text = text.rstrip("\n") + "\n\n"   # Obsidian and VS Code know a macro once a formula defines it
        head, _, rest = text.partition("\n\n")
        text = head + "\n\n$$\n" + "\n".join(own) + "\n$$\n\n" + rest.rstrip("\n") + "\n"
    return text


def images_of(note):
    """Paths of the images that a note shows."""
    found = []
    _outside_code(_standard(note), IMAGE.pattern, lambda m: found.append(m.group(m.re.groups)) or m[0])
    return found
