"""Shared helpers for the tests: synthetic PDFs and a fake metadata service.

Nothing here touches the network or a real library; every test works in a
temporary folder created by pytest.
"""
from __future__ import annotations

import time
import zlib
from pathlib import Path

from pypdf import PdfWriter


def blank_pdf(path, doi="", keywords=""):
    """Write a one-page blank PDF whose DOI is stored in the Subject field.

    The fake identification service (`FakeMetadata`) reads the DOI from there,
    so a test decides which paper each file is.

    Parameters
    ----------
    path : Path
        File to write; parent folders are created.
    doi : str
        DOI to store, or "" for an unidentifiable file.
    keywords : str
        Extra text for the Keywords field, to make otherwise equal files differ.

    Returns
    -------
    Path
        The path written.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    writer = PdfWriter()
    writer.add_blank_page(100, 100)
    writer.add_metadata({"/Title": "x", "/Subject": doi, "/Keywords": keywords})
    with open(path, "wb") as fh:
        writer.write(fh)
    return path


def read_saved(path, binary=False):
    """Content of a file the app may be replacing at this moment.

    Windows refuses to open a file while it is being replaced, for a few milliseconds.

    Parameters
    ----------
    path : Path
        The file.
    binary : bool
        Return its bytes instead of its text.

    Returns
    -------
    str or bytes
        Its content.
    """
    read = path.read_bytes if binary else lambda: path.read_text(encoding="utf-8")
    for _ in range(40):
        try:
            return read()
        except PermissionError:
            time.sleep(0.05)
    return read()


def _escape(text):
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def text_pdf(path, pages, subject="", links=()):
    """Write a PDF with real, extractable text (Helvetica), without extra packages.

    Parameters
    ----------
    path : Path
        File to write; parent folders are created.
    pages : list of list of (str or sequence of (float, str))
        Lines of text for each page (ASCII). A line given as pieces ``(x, text)`` puts each
        piece at its own distance from the left edge, like an equation and its number; ``(x, text,
        0.6, 4)`` makes it 0.6 times as large and 4 points higher, like the number of a footnote.
    subject : str
        Value of the Subject field (the fake service reads a DOI from it).
    links : sequence of (int, int, int)
        Internal links ``(page, line, target page)`` (0-based): line ``line`` of page
        ``page`` links to the top of ``target page``, like a link to an equation. ``(..., height, name)``
        links to that height in points, by a name such as ``cite.Prandtl``.

    Returns
    -------
    Path
        The path written.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    objects = []  # bodies of objects 1..n

    def add(body):
        objects.append(body)
        return len(objects)

    font = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    pages_id = add(b"")  # placeholder, filled in below
    kids = []
    annots = {}  # page index -> link annotation object numbers (added once pages exist)
    for lines in pages:
        ops = ["BT", "/F1 10 Tf"]
        for i, line in enumerate(lines):
            for x, piece, *small in ([(50, line)] if isinstance(line, str) else line):
                k, up = small or (1, 0)
                ops.append(f"{k} 0 0 {k} {x} {778 - 12 * i + up} Tm ({_escape(piece)}) Tj")
        ops.append("ET")
        stream = zlib.compress("\n".join(ops).encode("latin-1"))
        content = add(b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(stream)
                      + stream + b"\nendstream")
        kids.append(add(b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 595 842] "
                        b"/Resources << /Font << /F1 %d 0 R >> >> /Contents %d 0 R >>"
                        % (pages_id, font, content)))
    named = {}
    for page, line, target, *place in links:
        y = 790 - 12 * (line + 1)
        to = b"[%d 0 R /XYZ 0 %d null]" % (kids[target], place[0] if place else 842)
        if place:
            named[place[1]] = to
        annot = add(b"<< /Type /Annot /Subtype /Link /Rect [45 %d 400 %d] /Border [0 0 0] /Dest %s >>"
                    % (y - 3, y + 10, b"/" + place[1].encode() if place else to))
        annots.setdefault(page, []).append(annot)
    for page, numbers in annots.items():
        refs = b" ".join(b"%d 0 R" % n for n in numbers)
        objects[kids[page] - 1] = objects[kids[page] - 1][:-2] + b" /Annots [" + refs + b"] >>"
    objects[pages_id - 1] = (b"<< /Type /Pages /Count %d /Kids [%s] >>"
                             % (len(kids), b" ".join(b"%d 0 R" % k for k in kids)))
    catalog = add(b"<< /Type /Catalog /Pages %d 0 R /Dests << %s >> >>"
                  % (pages_id, b" ".join(b"/%s %s" % (n.encode(), to) for n, to in named.items())))
    info = add(b"<< /Title (x) /Subject (%s) >>" % _escape(subject).encode("latin-1"))

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += (b"trailer\n<< /Size %d /Root %d 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n"
            % (len(objects) + 1, catalog, info, xref))
    path.write_bytes(bytes(out))
    return path


class FakeMetadata:
    """Stand-in for arXiv and Crossref: papers are looked up in a dictionary.

    Parameters
    ----------
    papers : dict
        DOI -> (family name, year, title).
    """

    def __init__(self, papers):
        self.papers = dict(papers)
        self.calls = []

    def fetch(self, ids, info):
        """Replacement for ``build_library.fetch_metadata``."""
        doi = (ids.get("doi") or "").lower()
        self.calls.append(doi)
        if doi not in self.papers:
            return None
        family, year, title = self.papers[doi]
        return {"title": title, "authors": [{"given": "A.", "family": family}], "year": year,
                "journal": "Phys. Rev. Test", "journal_abbr": "Phys. Rev. T", "volume": "1",
                "pages": "1", "doi": doi, "type": "journal-article", "arxiv": "",
                "published": True, "abstract": title + ". We study it."}

    @staticmethod
    def find_ids(name, info):
        """Replacement for ``build_library.find_ids``: the DOI is the Subject field."""
        return {"arxiv": "", "doi": info.get("subject", ""), "doi_trusted": True,
                "version": "published", "titles": []}


def add_comments(path, comments):
    """Add sticky notes to a PDF, as another PDF program would.

    Parameters
    ----------
    path : Path
        The PDF, rewritten in place.
    comments : dict
        Page number (from 1) -> text of the note.
    """
    from pypdf.annotations import Text
    writer = PdfWriter(clone_from=str(path))
    for page, text in comments.items():
        writer.add_annotation(page - 1, Text(rect=(50, 50, 70, 70), text=text))
    with open(path, "wb") as fh:
        writer.write(fh)
