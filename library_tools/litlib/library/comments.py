"""Comments typed into the PDFs (on highlights, sticky notes, text boxes), for the search."""
from __future__ import annotations

from ..pdfs import pdf_comments, pypdf
from ..records import save_text

ONLINE_ONLY = 0x400000 | 0x1000  # Windows: OneDrive would download the file to read it
SHOWN_CHARS = 20_000             # per paper, sent to the page for its own search


class CommentsMixin:
    """Part of :class:`Library`: the comments in the PDFs, read once per content of a file."""

    def _comments_unread(self, f):
        """Whether a PDF's comments still have to be read and its marks counted (files only
        online are left alone)."""
        if pypdf is None or f.get("marks_of") == f["sha1"] and (self.comment_dir / f"{f['sha1']}.txt").exists():
            return False
        try:
            info = (self.papers / f["folder"] / f["name"]).stat()
        except OSError:
            return False
        return not getattr(info, "st_file_attributes", 0) & ONLINE_ONLY

    def _read_comments(self, f):
        """Keep the comments of a PDF in the cache, and the number of its marks in its entry (to
        notice when a file without them takes its place)."""
        self._count_annotations(f)
        save_text(self.comment_dir / f"{f['sha1']}.txt",
                  pdf_comments(self.papers / f["folder"] / f["name"]))

    def comments(self, rec):
        """The comments in all PDFs of a paper.

        Parameters
        ----------
        rec : dict
            Library record.

        Returns
        -------
        str
            One line per comment (``"Comment on page 5: ..."``), at most ``SHOWN_CHARS``
            characters; "" if there are none.
        """
        lines = []
        for f in rec["files"]:
            sha1 = f["sha1"]
            if sha1 not in self._comment_cache:
                try:
                    self._comment_cache[sha1] = (self.comment_dir / f"{sha1}.txt").read_text(encoding="utf-8")
                except OSError:
                    continue  # not read yet
            lines += self._comment_cache[sha1].splitlines()
        return "\n".join(dict.fromkeys(lines))[:SHOWN_CHARS]
