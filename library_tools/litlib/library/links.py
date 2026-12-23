"""Links between papers in the notes (``[[Key]]``): which paper an old key stands for now."""
from __future__ import annotations


class LinksMixin:
    """Part of :class:`Library`: links between papers in the notes."""

    def old_keys(self):
        """The papers that keys no longer in use stand for, so that links with them still work.

        Returns
        -------
        dict
            ``{old key: record id}``, for papers that are in the library.
        """
        ids, dois, arxivs = {}, {}, {}
        for rec in self.records:
            ids[rec["id"]] = rec["id"]
            if rec.get("doi"):
                dois[rec["doi"].lower()] = rec["id"]
            if rec.get("arxiv"):
                arxivs[rec["arxiv"]] = rec["id"]
        found = {key: ids.get(old.get("id")) or dois.get(old.get("doi")) or arxivs.get(old.get("arxiv"))
                 for key, old in (self.db.get("retired_keys") or {}).items()}
        return {key: rid for key, rid in found.items() if rid}
