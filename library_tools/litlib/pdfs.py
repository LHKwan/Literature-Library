"""Reading PDFs: identifiers, text, safety checks and previews."""
from __future__ import annotations

import hashlib
import io
import os
import re
import struct
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import zlib
from pathlib import Path

from .settings import (
    APS_JOURNALS,
    APS_RE,
    ARXIV_ID_RE,
    ARXIV_NEW_NAME_RE,
    ARXIV_OLD_NAME_RE,
    ARXIV_STAMP_END_RE,
    ARXIV_STAMP_RE,
    ARXIV_URL_RE,
    COVER_PAGE_MARKERS,
    DOI_RE,
    THUMB_ASPECT,
    THUMB_WIDTH,
    pdfium,
    pypdf,
    say,
)
from .cleanup import OVERLAY_MARK_RE
from .text import clean_ws, join_hyphens

UNREADABLE = "it cannot be read"   # as in "This PDF is damaged: ..."


def file_sha1(path):
    """SHA-1 of a file's content.

    Parameters
    ----------
    path : Path
        File to hash.

    Returns
    -------
    str
        Hex digest.
    """
    digest = hashlib.sha1()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def needs_password(source):
    """Whether a PDF opens only with a password (many encrypted PDFs open without one).

    Parameters
    ----------
    source : Path or bytes
        The file, or its content.

    Returns
    -------
    bool
        False also for a file that cannot be read for another reason.
    """
    try:
        if pdfium is not None:
            try:
                pdfium.PdfDocument(source if isinstance(source, bytes) else str(source)).close()
            except pdfium.PdfiumError as err:
                return "password" in str(err).lower()
        elif pypdf is not None:
            reader = pypdf.PdfReader(io.BytesIO(source) if isinstance(source, bytes) else str(source))
            return bool(reader.is_encrypted and not reader.decrypt(""))
    except Exception:  # not a PDF, or one that pypdf cannot decrypt
        pass
    return False


def can_open(data):
    """Whether pdfium opens a PDF, or would with its password.

    Parameters
    ----------
    data : bytes
        The file.

    Returns
    -------
    bool
        False also without pdfium.
    """
    if pdfium is None:
        return False
    try:
        doc = pdfium.PdfDocument(data)
        try:
            return len(doc) > 0
        finally:
            doc.close()
    except Exception:
        return needs_password(data)


def read_pdf(path, pages=2):
    """Metadata and first-page text of a PDF.

    Parameters
    ----------
    path : Path
        PDF file.
    pages : int
        Number of pages of text to extract.

    Returns
    -------
    dict
        ``title``, ``subject``, ``doi`` (from the PDF metadata) and ``text``; ``damaged``, why
        the file cannot be shown ("" if it can); ``password``, whether it needs a password (the
        rest is empty then).
    """
    info = {"title": "", "subject": "", "doi": "", "text": "", "damaged": damage(path), "password": False}
    if not info["damaged"] and needs_password(path):
        info["password"] = True
        return info
    try:
        if pypdf is not None:
            reader = pypdf.PdfReader(str(path))
            meta = reader.metadata or {}
            info["title"] = clean_ws(str(meta.get("/Title") or ""))
            info["subject"] = clean_ws(str(meta.get("/Subject") or ""))
            info["doi"] = clean_ws(str(meta.get("/doi") or meta.get("/DOI") or ""))
            if pdfium is None:
                chunks = []
                for page in reader.pages[:pages]:
                    try:
                        chunks.append(page.extract_text() or "")
                    except Exception:  # damaged page: skip it
                        pass
                info["text"] = "\n".join(chunks)
    except Exception:  # pdfium reads files that pypdf cannot (some encrypted ones)
        if pdfium is None:
            info["damaged"] = info["damaged"] or UNREADABLE
    try:
        if pdfium is not None:
            doc = pdfium.PdfDocument(str(path))
            try:
                if pypdf is None:
                    meta = doc.get_metadata_dict()
                    info["title"] = clean_ws(meta.get("Title", ""))
                    info["subject"] = clean_ws(meta.get("Subject", ""))
                info["text"] = join_hyphens("\n".join(doc[i].get_textpage().get_text_range()
                                                      for i in range(min(pages, len(doc)))))
            finally:
                doc.close()
    except Exception:  # the caller tells the user, with what to do
        info["damaged"] = info["damaged"] or UNREADABLE
    return info


def opening_pages(path, pages=10):
    """Text of a book's first pages, where its ISBN is printed.

    Parameters
    ----------
    path : Path
        PDF file.
    pages : int
        How many pages to read.

    Returns
    -------
    str
        The text; "" for a PDF of fewer than 60 pages, or one that cannot be read.
    """
    if pdfium is None:
        return ""
    try:
        doc = pdfium.PdfDocument(str(path))
        try:
            if len(doc) < 60:
                return ""
            return "\n".join(doc[i].get_textpage().get_text_range() for i in range(pages))
        finally:
            doc.close()
    except Exception:  # damaged: the caller has told the user
        return ""


# Annotations people make (links, form fields and the pop-ups of comments are not)
_MARKS = {"/Highlight", "/Underline", "/StrikeOut", "/Squiggly", "/Text", "/FreeText", "/Ink", "/Caret"}


def count_annotations(path):
    """Number of highlights, comments, text boxes and drawings in a PDF.

    Parameters
    ----------
    path : Path
        The file.

    Returns
    -------
    int
        The number; 0 if there are none, or the file cannot be read.
    """
    if pypdf is None:
        return 0
    # a reply ("/IRT") belongs to the comment it answers
    return sum("/IRT" not in a for _, a in _annotations(path))


def pdf_comments(path):
    """What people wrote in a PDF: comments on highlights, sticky notes, text boxes, replies.

    Parameters
    ----------
    path : Path
        The file.

    Returns
    -------
    str
        One line per comment, e.g. ``"Comment on page 5: check the sign"``; "" if none.
    """
    if pypdf is None:
        return ""
    lines = []
    for page, a in _annotations(path):
        try:
            text = clean_ws(str(a.get("/Contents") or ""))
        except Exception:  # an unreadable comment
            continue
        if text:
            lines.append(f"Comment on page {page}: {text}")
    return "\n".join(lines)


def _annotations(path):
    """Yield ``(page number, annotation)`` for the annotations people made in a PDF; ends
    early in a damaged or unusual file."""
    try:
        for number, page in enumerate(pypdf.PdfReader(str(path)).pages, 1):
            for ref in page.get("/Annots") or []:
                a = ref.get_object()
                if a is not None and a.get("/Subtype") in _MARKS:
                    yield number, a
    except Exception:  # treat it as a file without (more) annotations
        return


def damage(path):
    """Why a file cannot be a whole PDF, if it cannot: checked on its first and last bytes.

    Parameters
    ----------
    path : Path
        The file.

    Returns
    -------
    str
        E.g. "it is incomplete (a download that was cut off?)"; "" for a whole PDF.
    """
    try:
        with open(path, "rb") as fh:
            head = fh.read(1024)
            fh.seek(0, os.SEEK_END)
            fh.seek(max(0, fh.tell() - 4096))
            tail = fh.read()
    except OSError:
        return UNREADABLE
    if b"%PDF" not in head:
        return "it is not a PDF (perhaps a web page saved with a .pdf name)"
    if b"%%EOF" not in tail:
        return "it is incomplete (a download that was cut off?)"
    return ""


_JUNK_TITLE_RE = re.compile(r"^(untitled|title|no title|document\d*|slide \d+|\W*|.{0,3}|arxiv:\s*\S+(\s.*)?)$", re.I)


def usable_title(title):
    """A PDF's own title if it is a real one (not "untitled", "Microsoft Word - x.docx").

    Parameters
    ----------
    title : str
        The title stored in the PDF.

    Returns
    -------
    str
        The title, or "" when the file name says more.
    """
    title = clean_ws(re.sub(r"^Microsoft (Word|PowerPoint) - ", "", title or ""))
    title = re.sub(r"\.(docx?|pptx?|tex|dvi)$", "", title, flags=re.I)
    # one word with a digit, "-" or "_" is the name of a file ("gangfive-Sep15")
    return "" if _JUNK_TITLE_RE.match(title) or re.fullmatch(r"(?=.*[\d_\-])\S+", title) else title


def full_text(path):
    """All text of a PDF, for full-text search.

    Parameters
    ----------
    path : Path
        PDF file.

    Returns
    -------
    str
        Text with normalised characters and white space ("" if none can be read).
    """
    return clean_ws(" ".join(page_texts(path)))


def page_texts(path):
    """The text of a PDF, page by page.

    Parameters
    ----------
    path : Path
        PDF file.

    Returns
    -------
    list of str
        One text per page, with normalised characters and white space ("" for a page that
        cannot be read); empty if the PDF cannot be read at all.
    """
    pages = []
    try:
        if pdfium is not None:
            doc = pdfium.PdfDocument(str(path))
            try:
                pages = [doc[i].get_textpage().get_text_range() for i in range(len(doc))]
            finally:
                doc.close()
        elif pypdf is not None:
            for page in pypdf.PdfReader(str(path)).pages:
                try:
                    pages.append(page.extract_text() or "")
                except Exception:
                    pages.append("")
    except Exception:
        if not damage(path):  # a damaged PDF was named already, with what to do
            why = "it needs a password" if needs_password(path) else "no text could be read from it"
            say(f"    ! {Path(path).name}: {why}, so a search inside PDFs will not find it")
        return []
    return [clean_ws(unicodedata.normalize("NFKC", join_hyphens(t))) for t in pages]


def _text_block(page, width, height):
    """Where the ink of a page is, with the margins trimmed (in PDF points).

    The page is looked at at low resolution; narrow strips beside the text (an arXiv stamp
    in the margin, line numbers) are ignored.

    Parameters
    ----------
    page : pypdfium2 page
        The page.
    width, height : float
        Its size in points.

    Returns
    -------
    tuple of float or None
        ``(left, right, top)``, top measured from the top edge; None for a blank page.
    """
    scale = 300 / width
    bitmap = page.render(scale=scale, grayscale=True)
    w, h, stride = bitmap.width, bitmap.height, bitmap.stride
    buf = bytes(bitmap.buffer)
    step = max(1, stride // max(w, 1))
    ink_of = bytes(255 - v if v < 200 else 0 for v in range(256))  # ignore faint background
    rows = [buf[y * stride:y * stride + w * step:step].translate(ink_of) for y in range(h)]
    cols = [0] * w
    for row in rows:
        if row.count(0) < w:
            for x, v in enumerate(row):
                cols[x] += v
    total = sum(cols)
    if not total:
        return None
    runs, gap = [], max(2, int(0.015 * w))  # columns with ink, small gaps (a gutter) bridged
    for x, v in enumerate(cols):
        if v:
            if runs and x - runs[-1][1] <= gap:
                runs[-1][1] = x
            else:
                runs.append([x, x])
    # keep blocks of text; drop faint or narrow strips (a stamp in the margin, line numbers)
    keep = [r for r in runs if sum(cols[r[0]:r[1] + 1]) >= 0.04 * total
            and r[1] - r[0] >= 0.08 * w] or runs
    left, right = min(r[0] for r in keep), max(r[1] for r in keep)
    top = next((y for y, row in enumerate(rows) if any(row[left:right + 1])), 0)
    return left / scale, (right + 1) / scale, top / scale


def png_gray4(width, height, rows):
    """Encode a 16-shade grayscale PNG (plain Python, no imaging library needed).

    Parameters
    ----------
    width, height : int
        Image size in pixels.
    rows : list of bytes
        ``height`` rows of ``width`` 8-bit gray values.

    Returns
    -------
    bytes
        The PNG file.
    """
    hi = bytes((v >> 4) << 4 for v in range(256))
    lo = bytes(v >> 4 for v in range(256))
    packed = []
    for row in rows:
        if len(row) % 2:
            row += b"\xff"
        a, b = row[0::2].translate(hi), row[1::2].translate(lo)
        # two 4-bit pixels per byte; adding the big integers never carries between bytes
        packed.append(b"\x00" + (int.from_bytes(a, "big") + int.from_bytes(b, "big")).to_bytes(len(a), "big"))

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 4, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(packed), 9)) + chunk(b"IEND", b""))


def make_thumbnail(path, out):
    """Save a preview of the top of a PDF's first page (title, authors, abstract).

    The margins are trimmed so the text is as large as possible; the image is a 16-shade
    grayscale PNG, sharp on high-resolution screens (needs pypdfium2, nothing else).

    Parameters
    ----------
    path : Path
        PDF file.
    out : Path
        Destination ``.png``.

    Returns
    -------
    bool
        True if the image was written.
    """
    if pdfium is None:
        return False
    try:
        doc = pdfium.PdfDocument(str(path))
        try:
            page = doc[0]
            if len(doc) > 1:
                first = page.get_textpage().get_text_range().lower()
                if any(m in first for m in COVER_PAGE_MARKERS):
                    page = doc[1]
            width, height = max(page.get_width(), 1.0), max(page.get_height(), 1.0)
            left, right, top = 0.0, width, 0.0
            block = _text_block(page, width, height)
            if block and block[1] - block[0] > 0.45 * width:
                pad = 0.02 * width
                left, right = max(0.0, block[0] - pad), min(width, block[1] + pad)
                top = max(0.0, block[2] - pad)
            scale = THUMB_WIDTH / (right - left)
            keep = min(height - top, (right - left) * THUMB_ASPECT)  # points shown, from the top
            bitmap = page.render(scale=scale, grayscale=True,
                                 crop=(left, height - top - keep, width - right, top))
            w, h, stride = bitmap.width, bitmap.height, bitmap.stride
            buf = bytes(bitmap.buffer)
        finally:
            doc.close()
        step = max(1, stride // max(w, 1))  # bytes per pixel: 1 if gray, else take one channel
        rows = [buf[y * stride:y * stride + w * step:step] for y in range(h)]
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_name(out.name + ".tmp")
        tmp.write_bytes(png_gray4(w, h, rows))
        os.replace(tmp, out)
        return True
    except Exception:
        if not damage(path):
            say(f"    ! no preview could be made of {Path(path).name}")
        return False


def clean_doi(doi):
    """A DOI without the punctuation after it; a bracket that closes one inside it stays.

    Parameters
    ----------
    doi : str
        A DOI as found in a text, e.g. ``10.1103/PhysRevB.102.014303).``

    Returns
    -------
    str
        The DOI.
    """
    doi = doi.strip()
    while doi and (doi[-1] in ".,;:]}>" or (doi[-1] == ")" and doi.count(")") > doi.count("("))):
        doi = doi[:-1]
    return doi


# What publishers' addresses put after the DOI: ".../10.1088/1367-2630/ab1234/pdf"
_AFTER_DOI_RE = re.compile(r"(?:/(?:e?pdf|pdfdirect|full|full-?text|abstract|abs|meta|html?|figures|references|summary))+/?$"
                           r"|\.(?:pdf|html?)$|/$", re.I)


def _doi_in_address(path):
    """The DOI in the address of a publisher's page, ``""`` if there is none."""
    m = DOI_RE.search(path)
    return clean_doi(_AFTER_DOI_RE.sub("", m[1])) if m else ""


def is_arxiv_doi(doi):
    """Whether a DOI is arXiv's own (``10.48550/arXiv.xxxx``) rather than a journal's."""
    return doi.lower().startswith("10.48550/")


def pretty_doi(doi):
    """Restore the usual capitalisation of DOIs that Crossref returns in lower case (APS,
    J. Stat. Mech., SciPost, Springer's ``BF`` numbers).

    Parameters
    ----------
    doi : str
        DOI as returned by Crossref.

    Returns
    -------
    str
        E.g. ``10.1103/PhysRevB.102.014303`` for ``10.1103/physrevb.102.014303``,
        ``10.1088/1742-5468/2004/04/P04005``, ``10.1007/BF01608499``.
    """
    m = re.match(r"(10\.1088/1742-5468/\d{4}/\d{2}/)([lpr])(\d+)$", doi, re.I)  # J. Stat. Mech.
    if m:
        return m.group(1) + m.group(2).upper() + m.group(3)
    m = re.match(r"(10\.21468/)scipost([a-z]+)(\..*)$", doi, re.I)
    if m:  # SciPostPhysLectNotes, SciPostPhysCodeb, SciPostChem...
        parts = re.findall("phys|astro|chem|math|core|proc|lect|notes|codeb|comm|rep|[a-z]+?", m.group(2).lower())
        return m.group(1) + "SciPost" + "".join(p.capitalize() if len(p) > 1 else p for p in parts) + m.group(3)
    m = re.match(r"(10\.1007/)(bf)(\d+)$", doi, re.I)  # Springer's old articles
    if m:
        return m.group(1) + "BF" + m.group(3)
    m = re.match(r"(10\.1103/)(physrev(?:lett|research|applied|materials|fluids|[a-ex])?"
                 r"|prxquantum|revmodphys)(\..*)$", doi, re.I)
    if not m:
        return doi
    code = m.group(2).lower()
    fixed = {"prxquantum": "PRXQuantum", "revmodphys": "RevModPhys"}.get(code)
    if not fixed:
        rest = code[len("physrev"):]
        fixed = "PhysRev" + (rest.upper() if len(rest) == 1 else rest.capitalize())
    return m.group(1) + fixed + m.group(3).upper()   # "46.R6797"


def find_ids(filename, info):
    """Find the arXiv ID and DOI of a PDF.

    Parameters
    ----------
    filename : str
        Current file name.
    info : dict
        Output of :func:`read_pdf`.

    Returns
    -------
    dict
        ``arxiv``, ``doi``, ``doi_trusted`` (DOI came from metadata or an APS-style name
        rather than free text), ``arxiv_trusted`` (the arXiv ID is stamped in the margin, in the
        metadata or the file's name, not just mentioned like that of a cited paper),
        ``version`` ("arxiv", "published" or "unknown") and
        ``arxiv_v`` (the arXiv version of this file, e.g. 2 for "v2"; 0 if unknown).
    """
    stem = re.sub(r"\s*\(\d+\)$", "", Path(filename).stem)  # "1208.0928v2 (1)": downloaded twice
    ids = {"arxiv": "", "doi": "", "doi_trusted": False, "arxiv_trusted": True, "version": "unknown", "arxiv_v": 0}

    mentions = list(ARXIV_STAMP_RE.finditer(info["text"]))
    stamp = next((m for m in mentions if ARXIV_STAMP_END_RE.match(info["text"], m.end())), None)
    if stamp:
        ids["arxiv"] = stamp.group(1)
        ids["arxiv_v"] = int(stamp.group(2)[1:]) if stamp.group(2) else 0
    else:
        m = ARXIV_NEW_NAME_RE.match(stem)
        if m:
            ids["arxiv"] = m.group(1)
            ids["arxiv_v"] = int(m.group(2)[1:]) if m.group(2) else 0
        m = ARXIV_OLD_NAME_RE.match(stem)
        if m:
            ids["arxiv"] = m.group(1) + "/" + m.group(2)

    for source in (info["doi"], info["subject"]):
        m = DOI_RE.search(source)
        if m and not is_arxiv_doi(m.group(1)):
            ids["doi"], ids["doi_trusted"] = clean_doi(m.group(1)), True
            break
        own = ARXIV_URL_RE.search(source)
        if own and not ids["arxiv"]:
            ids["arxiv"], ids["arxiv_v"] = own[1], int((own[2] or "v0")[1:])
    if not ids["arxiv"] and mentions:   # maybe its own, maybe a reference: to be checked
        ids["arxiv"], ids["arxiv_trusted"] = mentions[0].group(1), False
    if not ids["doi"]:
        for source in (stem, info["title"]):
            m = APS_RE.search(source)
            if m:
                code = APS_JOURNALS.get(m.group(1), m.group(1))
                ids["doi"] = f"10.1103/{code}.{m.group(2)}.{m.group(3)}"
                ids["doi_trusted"] = True
                break
    if not ids["doi"]:
        for m in DOI_RE.finditer(info["text"]):
            if not is_arxiv_doi(m.group(1)):
                ids["doi"] = clean_doi(m.group(1))
                break

    own = ids["arxiv"] and ids["arxiv_trusted"]
    if own and OVERLAY_MARK_RE.search(info["text"]):
        ids["version"] = "published"  # an arXiv overlay journal (Quantum) publishes this PDF
    elif own and not ids["doi_trusted"]:
        ids["version"] = "arxiv"
    elif ids["doi"]:
        ids["version"] = "published"
    return ids


def arxiv_version(text, arxiv_id=""):
    """The arXiv version printed in a PDF's text (arXiv stamps it in the margin of page 1).

    Parameters
    ----------
    text : str
        Text of the PDF (its first page is enough).
    arxiv_id : str
        Only a stamp with this arXiv ID counts ("" for any).

    Returns
    -------
    int
        The version, e.g. 2 for "arXiv:2004.09812v2"; 0 if none is printed.
    """
    for m in ARXIV_STAMP_RE.finditer(text or ""):
        if m.group(2) and (not arxiv_id or m.group(1).lower() == arxiv_id.lower()):
            return int(m.group(2)[1:])
    return 0


def title_hints(text):
    """Candidate titles from the text of a pasted link.

    Parameters
    ----------
    text : str
        Link text, e.g. ``"[2511.01822] Some title"`` or ``"Some title | Phys. Rev. B"``.

    Returns
    -------
    list of str
        Candidates, most likely first.
    """
    text = clean_ws(re.sub(r"^\[[^\]]*\]\s*", "", text or ""))
    out = []
    for cand in (text.split(" | ")[0], text):
        cand = clean_ws(cand)
        if cand and cand not in out:
            out.append(cand)
        short = clean_ws(re.split(r"\s[-\u2013\u2014]\s", cand)[0])
        if short and short not in out:
            out.append(short)
    return out


def ids_from_text(text, link_text=""):
    """Identifiers in a pasted link, arXiv ID, DOI or title.

    Parameters
    ----------
    text : str
        URL, ID, DOI or title.
    link_text : str
        Text shown for the link, used as a title if there is no identifier.

    Returns
    -------
    dict
        ``arxiv``, ``doi``, ``doi_trusted`` and ``titles`` (title candidates).
    """
    text = clean_ws(text)
    ids = {"arxiv": "", "doi": "", "doi_trusted": True, "titles": []}
    m = ARXIV_URL_RE.search(text) or ARXIV_ID_RE.match(text)
    if m:
        ids["arxiv"] = m.group(1)
        return ids
    url = urllib.parse.urlsplit(text) if text.lower().startswith("http") else None
    where = urllib.parse.unquote(url.path) if url else text
    m = re.search(r"nature\.com/articles/([A-Za-z0-9.\-]+)", text)
    if m:
        ids["doi"] = "10.1038/" + _AFTER_DOI_RE.sub("", m.group(1))
        return ids
    # these journals' pages have the end of the DOI in their address
    m = re.search(r"quantum-journal\.org/(?:papers|views)/(q[vt]?-\d{4}-\d{2}-\d{2}-\d+)", text, re.I)
    if m:
        ids["doi"] = "10.22331/" + m.group(1).lower()
        return ids
    m = re.search(r"scipost\.org/(SciPost[A-Za-z]+(?:\.\d+)+)", text)
    if m:
        ids["doi"] = "10.21468/" + m.group(1)
        return ids
    m = re.search(r"pubs\.rsc\.org/.*/article[a-z]*/\d{4}/[a-z]{2}/([a-z]\d[a-z0-9]{6,8})\b", text, re.I)
    if m:
        ids["doi"] = "10.1039/" + m.group(1).lower()
        return ids
    m = DOI_RE.search(where)
    if m and not is_arxiv_doi(m.group(1)):
        ids["doi"] = _doi_in_address(where) if url and not re.fullmatch(r"(?:dx\.)?doi\.org", url.hostname or "") else clean_doi(m[1])
        return ids
    m = APS_RE.search(where)
    if m:
        ids["doi"] = f"10.1103/{APS_JOURNALS.get(m.group(1), m.group(1))}.{m.group(2)}.{m.group(3)}"
        return ids
    ids["titles"] = title_hints(link_text or ("" if url else text))
    return ids
