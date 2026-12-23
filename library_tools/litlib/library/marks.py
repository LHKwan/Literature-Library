"""Which highlights and comments of a paper's PDFs were copied into its notes."""
from __future__ import annotations

NEAR = 2.0  # points: another program may round the corners of a mark


def _clean(mark):
    """A mark as kept in library.json; ValueError if it is not one."""
    try:
        page, rect = int(mark["page"]), [round(float(v), 1) for v in mark["rect"]]
        if page < 1 or len(rect) != 4 or not all(abs(v) < 1e6 for v in rect):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        raise ValueError("This highlight has no place on a page.") from None
    return {"page": page, "rect": rect, "note": str(mark.get("note") or "")[:16]}


def _same(a, b):
    """Whether two marks are at the same place."""
    return a["page"] == b["page"] and all(abs(x - y) <= NEAR for x, y in zip(a["rect"], b["rect"]))


class MarksMixin:
    """Part of :class:`Library`: the marks copied into the notes."""

    def add_noted(self, rid, marks):
        """Remember marks as copied into the notes, so that they are not offered as new again.

        Parameters
        ----------
        rid : str
            Record id.
        marks : list of dict
            ``page`` (from 1), ``rect`` (4 numbers, in points) and ``note`` (a short hash of the
            comment that was copied with it; "" if none). One at the place of an earlier one
            replaces it.

        Returns
        -------
        list of dict
            All remembered marks of the paper.
        """
        new = [_clean(m) for m in marks or []]
        with self.lock:
            rec = self.find(rid)
            rec["noted"] = self._join_noted(rec.get("noted") or [], new)
            self.save()
            return rec["noted"]

    @staticmethod
    def _join_noted(old, new):
        """Two lists of marks as one; where both have a mark, the one of ``new`` counts."""
        for mark in new:
            old = [m for m in old if not _same(m, mark)] + [mark]
        return old
