"""Several PDFs of one paper: which copy comes first, and what tells them apart.

The first copy gets the paper's plain file name and opens when you click the paper. It is
the one with your annotations, else the journal version, else the newest arXiv version.
"""
from __future__ import annotations

from ..pdfs import count_annotations
from .attachments import is_attachment, own_files

VERSION_RANK = {"published": 0, "unknown": 1, "arxiv": 2}


def renamed(f, name):
    """Give the entry of a PDF its new name; the old ones stay known, for the links in your notes.

    Parameters
    ----------
    f : dict
        File entry, changed in place.
    name : str
        The new name.
    """
    if f["name"] != name:
        f["names"] = [n for n in f.get("names", []) if n not in (name, f["name"])][-9:] + [f["name"]]
        f["name"] = name


def has_annotations(f):
    """Whether a PDF is known to hold annotations: saved in the reader, or found in it.

    Annotations made in other programs are only looked for in papers with several copies
    (reading every PDF would download OneDrive's online-only files).
    """
    return bool(f.get("original")) or annotation_count(f) > 0


def annotation_count(f):
    """Annotations found in this content of the file (0 if none, or not looked at)."""
    return f.get("marks", 0) if f.get("marks_of") == f.get("sha1") else 0


def copy_rank(f, published=True):
    """Sort key that puts the best copy of a paper first.

    Parameters
    ----------
    f : dict
        File entry.
    published : bool
        Whether the paper is published (else its PDFs are all preprints).

    Returns
    -------
    tuple
        Whole before damaged, annotated before clean, journal before arXiv, newer arXiv
        version before older; then the one that has the plain name already; then by name, so that the order stays the same.
    """
    return (bool(f.get("damaged")), not has_annotations(f),
            VERSION_RANK.get(f.get("version"), 1) if published else 0,
            -(f.get("arxiv_v") or 0), f.get("app_name") != f["name"], f["name"].lower(), f["folder"].lower())


def copy_suffix(f, best, copies, number):
    """End of the file name of a copy that is not the best one in its folder.

    Parameters
    ----------
    f, best : dict
        The copy, and the best copy, which has the plain name.
    copies : list of dict
        All copies in the folder.
    number : int
        Position of the copy (2 for the second).

    Returns
    -------
    str
        ``_v1`` beside another arXiv version, ``_arXiv`` beside the journal's PDF,
        ``_Journal`` beside an annotated arXiv PDF, else ``_2``, ``_3``, ...
    """
    version, best_version = f.get("version"), best.get("version")
    v = f.get("arxiv_v") or 0
    if version == "arxiv" and best_version == "arxiv":
        return f"_v{v}" if v and v != best.get("arxiv_v") else f"_{number}"
    if version == "arxiv" and best_version == "published":
        several = sum(g.get("version") == "arxiv" for g in copies) > 1
        return "_arXiv" + (f"_v{v}" if several and v else "")
    if version == "published" and best_version == "arxiv":
        return "_Journal"
    return f"_{number}"


class CopiesMixin:
    """Part of :class:`Library`: papers with several PDFs of their own."""

    def _count_annotations(self, f):
        """Look for annotations in a PDF, once per content."""
        if f.get("marks_of") != f["sha1"]:
            f["marks"] = count_annotations(self.pdf_path(f))
            f["marks_of"] = f["sha1"]

    def _order_copies(self):
        """Put the best copy of every paper first, before its attachments."""
        for rec in self.records:
            own = own_files(rec)
            if len(own) < 2:
                continue
            for f in own:
                self._count_annotations(f)
            own.sort(key=lambda f: copy_rank(f, bool(rec.get("published"))))
            rec["files"] = own + [f for f in rec["files"] if is_attachment(f)]
