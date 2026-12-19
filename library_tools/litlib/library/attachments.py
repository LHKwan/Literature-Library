"""Supplementary material: PDFs kept with their paper (recognised, renamed, set by hand)."""
from __future__ import annotations

from ..supplements import looks_like_supplement
from ..records import merge_into, new_record
from ..settings import say
from ..text import title_in_text


def is_supplement(f):
    """Whether a file entry is supplementary material (not the paper itself)."""
    return f.get("role") == "si"


class AttachmentMixin:
    """Part of :class:`Library`: supplementary material kept with its paper."""

    def _paper_for_supplement(self, text):
        """The one identified paper whose title appears in a supplement's first page.

        Parameters
        ----------
        text : str
            First-page text of the supplement.

        Returns
        -------
        dict or None
            The record, or None if no paper (or more than one) matches.
        """
        head = (text or "")[:3000]
        hits = [r for r in self.records if r.get("state") in ("ok", "missing")
                and title_in_text(r.get("title", ""), head)]
        return hits[0] if len(hits) == 1 else None

    def _cached_text(self, f, chars=4000):
        """Start of a file's cached search text ("" if not cached yet)."""
        cached = self.text_dir / f"{f['sha1']}.txt"
        try:
            return cached.read_text(encoding="utf-8")[:chars] if cached.exists() else ""
        except OSError:
            return ""

    def _find_supplements(self):
        """Put supplements with their papers.

        * A supplement found before its paper, in an earlier scan, with nothing on it to
          identify it, became an unidentified entry of its own: once its paper is in the
          library (its title on the supplement's first page), it moves there, with any
          notes or topics given to it meanwhile.
        * Papers with several PDFs (shown as duplicates before): supplements among them
          are marked. A file whose role was set by hand is left alone, and one PDF of each
          paper always stays its main PDF.

        Reads only the cached search text, never the PDFs.
        """
        for rec in list(self.records):
            if rec.get("state") != "unidentified" or not rec["files"] \
                    or not all(is_supplement(f) for f in rec["files"]):
                continue
            paper = self._paper_for_supplement(self._cached_text(rec["files"][0]))
            if paper is None:
                continue
            self._merge_notes(paper, rec)
            merge_into(paper, rec)
            self.records.remove(rec)
            say(f"  {rec['files'][0]['name']} is supplementary material of "
                f"{paper.get('key') or paper.get('title', '')[:60]}")
        for rec in self.records:
            main = [f for f in rec["files"] if not is_supplement(f)]
            if len(main) < 2:
                continue
            found = []
            for f in main:
                if "role" in f:
                    continue
                if looks_like_supplement(self._cached_text(f), f.get("original_name") or f["name"]):
                    found.append(f)
            if found and len(found) < len(main):
                for f in found:
                    f["role"] = "si"
                    say(f"  {f['name']} is supplementary material of "
                        f"{rec.get('key') or rec.get('title', '')[:60]}")

    def set_file_role(self, rid, sha1, folder, role):
        """Mark one PDF of a paper as its supplementary material or as the paper itself.

        Parameters
        ----------
        rid : str
            Record id.
        sha1, folder : str
            Which file.
        role : str
            ``"si"`` or ``"main"``.
        """
        if role not in ("si", "main"):
            raise ValueError(f"unknown role {role!r}")
        with self.lock:
            rec = self.find(rid)
            f = self._find_file(rec, sha1, folder)
            if role == "si" and all(is_supplement(g) or g is f for g in rec["files"]):
                raise ValueError("A paper needs one PDF that is the paper itself.")
            f["role"] = role  # set by hand: never changed automatically again
            self._rename(False)
            self.save()

    def separate_file(self, rid, sha1, folder):
        """Make one PDF of a paper into a paper of its own (unidentified until given an ID).

        Parameters
        ----------
        rid : str
            Record id.
        sha1, folder : str
            Which file.

        Returns
        -------
        dict
            ``id`` of the new paper.
        """
        with self.lock:
            rec = self.find(rid)
            f = self._find_file(rec, sha1, folder)
            if len(rec["files"]) < 2:
                raise ValueError("This is the paper's only PDF.")
            rec["files"].remove(f)
            entry = {k: v for k, v in f.items() if k != "role"}
            new = new_record(title=entry.get("original_name") or entry["name"], files=[entry])
            new["title"] = new["title"][:-4] if new["title"].lower().endswith(".pdf") else new["title"]
            if rec.get("keep_both"):
                rec["keep_both"] = [k for k in rec["keep_both"] if k != f"{sha1}:{folder}"]
            self.records.append(new)
            self._finalise()
            self.save()
            say(f"  {entry['name']} is now a paper of its own")
            return {"id": new["id"]}
