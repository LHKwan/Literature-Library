"""Recognise supplementary material (SI) from a PDF's text and file name.

How publishers mark it (checked on real files, Dec 2026):

* APS (Phys. Rev.): free form, written by the authors. Usually a first line
  "Supplemental Material for ..." / "Supplementary Material: ...", figures "FIG. S1.".
  The download keeps the authors' file name (often ``SM.pdf``, ``supplement.pdf``).
* Nature journals: "Supplementary Information" heading (older ones: a
  "SUPPLEMENTARY INFORMATION" banner on every page), captions
  "Supplementary Figure 1 | ...", "Supplementary Note 1"; file ``..._MOESM1_ESM.pdf``.
* Science: first page "Supplementary Materials for <title>", the paper's DOI, "This PDF
  file includes: ... Figs. S1 to S4"; file ``science.xxx_sm.pdf``.
* RSC: footer "Electronic Supplementary Material (ESI) for <journal>" or
  "Supplementary Information (SI) for <journal>", anywhere on the page.
* ACS: "Supporting Information" heading; file ``..._si_001.pdf``.
* Wiley: "Supporting Information" (+ "for Adv. Mater., DOI: ..."); file
  ``...-sup-0001-....pdf``. Elsevier: file ``mmc1.pdf``. PNAS: ``...sapp.pdf``.
  MDPI: running header "<Journal> <year> Supplementary Information".

So a file is taken as supplementary material if any of these holds:

1. a heading among its opening lines names it (not a sentence that cites it);
2. a publisher's SI line anywhere on its first pages ("... (ESI) for <journal>");
3. two or more captions numbered with S ("FIG. S1.", "Table S2:",
   "Supplementary Figure 1 |");
4. its original file name follows a publisher's SI naming.

Main papers mention their supplement too ("... in the Supplemental Material [12].",
Springer's "Electronic supplementary material The online version ... contains ..."), so
headings that read as part of a sentence are refused.
"""
from __future__ import annotations

import re

_PHRASE = re.compile(
    r"\b(?:supplement(?:al|ary)\s+(?:materials?|information|info|notes?|data|text|figures?"
    r"|methods|files?)|supporting\s+(?:information|materials?|online\s+material)"
    r"|electronic\s+supplementary\s+(?:materials?|information)"
    r"|online\s+(?:supplementary|supporting)\s+(?:materials?|information)"
    r"|supplement\s+to)\b", re.I)

# A word right before the phrase that makes it part of a sentence ("see the ...").
_BEFORE = {"see", "in", "the", "our", "and", "of", "as", "to", "online", "available", "is",
           "are", "from", "with", "at", "provided", "given", "refer", "also", "its", "this",
           "a", "an", "for", "on", "into", "detailed", "shown", "described", "found", "by"}
# A word right after it that does the same ("Supplementary Information is available").
_AFTER = re.compile(
    r"(?:is|are|was|were|can|may|will|has|have|available|accompan\w*|contain\w*|includ\w*"
    r"|provid\w*|shows?|describ\w*|gives?|the|section|online|link\w*|at|which|that)\b", re.I)

# Publisher lines that only an SI file carries, wherever they sit on the page.
_PUBLISHER = re.compile(
    r"(?:electronic\s+)?(?:supplementary|supporting)\s+(?:materials?|information)\s*"
    r"\((?:ESI|SI)\)\s*for\b"
    r"|supporting\s+information\s+for\s+[A-Z][\w.]*.{0,40}\bDOI\b"
    r"|this\s+pdf\s+file\s+includes\s*:", re.I)

# Captions numbered with S: "FIG. S1. ...", "Table S2: ...", "Supplementary Figure 1 | ...".
_CAPTION = re.compile(
    r"^(?:(?:FIG(?:URE)?|Fig(?:ure)?|TABLE|Table)\.?\s*(S\s?\d+)"
    r"|Supplementary\s+(?:Fig(?:ure)?\.?|Table|Note)\s*(\d+))\s*[.:|]\s*\S")

# Publishers' and authors' SI file names. A bare SI/SM/ESI must be the whole name or its
# last part after "_" ("SM.pdf", "science.abc1234_sm.pdf", the program's own "..._SI.pdf"),
# and not written "Si"/"Sm" (silicon, samarium); "Physics beyond the SM.pdf" is a paper.
_NAME = re.compile(
    r"MOESM\d+_ESM|_ESM\.pdf$|(?<![a-z])mmc\d+(?![a-z])|_si_\d+|-sup-\d+|sapp\.pdf$|\.DC1"
    r"|supp\d+\.pdf$|(?<![a-z])supp(?:l|lement(?:al|ary)?|orting|data|info)?(?![a-z])", re.I)
_NAME_TOKEN = re.compile(r"(?:^|_)(?:SM|SI|ESI|sm|si|esi)\d*\.pdf$")


def _lines(text):
    return [line.strip() for line in (text or "").splitlines() if line.strip()]


def _heading(line, next_line=""):
    """Whether one line reads as a heading naming supplementary material."""
    if len(line) > 160:
        return False
    m = _PHRASE.search(line)
    if not m:
        return False
    before = re.findall(r"[A-Za-z]+", line[:m.start()])
    if before and before[-1].lower() in _BEFORE:
        return False
    if len(before) > 6:
        return False
    after = line[m.end():].strip()
    if not after:  # "Electronic supplementary material" / "The online version ..."
        return not _AFTER.match(next_line)
    if after[0] in "[,;" or re.fullmatch(r"[.)\]]+", after):
        return False
    # "Supplementary Figure 3 shows ..." in an abstract is a sentence too.
    return not _AFTER.match(re.sub(r"^S?\d+[a-z]?\s*", "", after))


def supplement_name(name):
    """Whether a file name follows a publisher's (or the program's) SI naming.

    Parameters
    ----------
    name : str
        File name as downloaded, e.g. ``41567_2022_1844_MOESM1_ESM.pdf``.

    Returns
    -------
    bool
    """
    name = name or ""
    return bool(_NAME.search(name) or _NAME_TOKEN.search(name))


def looks_like_supplement(text, name="", title=""):
    """Whether a PDF is supplementary material rather than a paper.

    Parameters
    ----------
    text : str
        Text of its first page or two.
    name : str
        File name as downloaded.
    title : str
        Title in the PDF's metadata.

    Returns
    -------
    bool
    """
    lines = _lines(text)
    head = ([title] if title else []) + lines[:15]
    for i, line in enumerate(head):
        if _heading(line, head[i + 1] if i + 1 < len(head) else ""):
            return True
    page = "\n".join(lines[:400])
    if _PUBLISHER.search(page):
        return True
    captions = {m.group(1) or m.group(2) for m in map(_CAPTION.match, lines[:400]) if m}
    if len(captions) >= 2:
        return True
    return supplement_name(name)
