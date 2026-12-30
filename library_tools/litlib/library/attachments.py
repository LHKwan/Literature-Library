"""Files kept with their paper besides the paper itself: supplementary material
(recognised automatically), corrections, your own notes and anything else (set by hand)."""
from __future__ import annotations

from ..supplements import looks_like_supplement, title_fit
from ..files import free_path, save_text
from ..records import merge_into, new_record
from ..settings import say


# Kinds of attachment: the "role" of a file entry, and the end of its standard name. A file
# without a role (or "main") is the paper itself.
KINDS = {"si": "_SI", "correction": "_Correction", "notes": "_Notes", "other": "_Attachment"}
KIND_WORDS = {"main": "the paper itself", "si": "supplementary material",
              "correction": "a correction", "notes": "your notes", "other": "an attachment"}


def file_kind(f):
    """``"main"`` for the paper's own PDF, else its kind of attachment (a key of KINDS)."""
    role = f.get("role")
    return role if role in KINDS else "main"


def is_attachment(f):
    """Whether a file entry is kept with the paper but is not the paper itself."""
    return file_kind(f) != "main"


def own_files(rec):
    """A paper's own PDFs: its files without the attachments."""
    return [f for f in rec.get("files", []) if not is_attachment(f)]


def is_supplement(f):
    """Whether a file entry is supplementary material."""
    return f.get("role") == "si"


def order_files(files):
    """A paper's files with its own PDFs first (the first one gives its preview, summary
    text and reader), then its attachments, each in their previous order."""
    return sorted(files, key=is_attachment)


def note_condition(f, info):
    """Note in a file entry whether its PDF is damaged or needs a password.

    Parameters
    ----------
    f : dict
        File entry; ``damaged`` (why) and ``password`` are set or taken out.
    info : dict
        What :func:`~litlib.pdfs.read_pdf` found.

    Returns
    -------
    bool
        True if nothing can be read from the PDF, for either reason.
    """
    for what in ("damaged", "password"):
        f.pop(what, None)
        if info[what]:
            f[what] = info[what]
    return bool(info["damaged"] or info["password"])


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
        hits = [r for r in self.records if r.get("state") in ("ok", "missing")
                and title_fit(r.get("title", ""), text)]
        return hits[0] if len(hits) == 1 else None

    def _keep_head(self, sha1, text):
        """Keep a new PDF's opening text with its lines (the search text has none), so a
        supplement can be matched to its paper in a later scan without reading the PDF."""
        if self.dry:
            return
        try:
            self.head_dir.mkdir(parents=True, exist_ok=True)
            save_text(self.head_dir / f"{sha1}.txt", (text or "")[:4000])
        except OSError:
            pass

    def _cached_text(self, f, chars=4000):
        """Opening text of a file: with its lines if kept when it was found, else the
        start of its search text (one line); "" if neither is there yet."""
        for cached in (self.head_dir / f"{f['sha1']}.txt", self.text_dir / f"{f['sha1']}.txt"):
            try:
                if cached.exists():
                    return cached.read_text(encoding="utf-8")[:chars]
            except OSError:
                pass
        return ""

    def _own_text(self, rec):
        """Opening text of a paper's own PDF, "" if it has none."""
        own = own_files(rec)
        return self._cached_text(own[0]) if own else ""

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
            paper["files"] = order_files(paper["files"])
            self.records.remove(rec)
            say(f"  ~ {rec['files'][0]['name']} is supplementary material of "
                f"{paper.get('key') or paper.get('title', '')[:60]}")
        for rec in self.records:
            main = own_files(rec)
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
                    say(f"  ~ {f['name']} is supplementary material of "
                        f"{rec.get('key') or rec.get('title', '')[:60]}")
                rec["files"] = order_files(rec["files"])

    def set_file_role(self, rid, sha1, folder, role):
        """Set what one PDF of a paper is: the paper itself or a kind of attachment.

        Parameters
        ----------
        rid : str
            Record id.
        sha1, folder : str
            Which file.
        role : str
            ``"main"`` or a key of :data:`KINDS`.
        """
        if role != "main" and role not in KINDS:
            raise ValueError(f"unknown role {role!r}")
        with self.lock:
            rec = self.find(rid)
            f = self._find_file(rec, sha1, folder)
            if role != "main" and all(is_attachment(g) or g is f for g in rec["files"]):
                raise ValueError("A paper needs one PDF that is the paper itself.")
            f["role"] = role  # set by hand: never changed automatically again
            rec["files"] = order_files(rec["files"])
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
            if any(g["sha1"] == sha1 and g is not f for g in rec["files"]):
                raise ValueError("An identical copy of this PDF is also stored in another folder "
                                 "for this paper: move one copy to the trash instead.")
            if not is_attachment(f) and not any(not is_attachment(g) for g in rec["files"]
                                                if g is not f):
                raise ValueError("This is the paper's own PDF: separate its attachments "
                                 "instead, or mark another PDF as the paper first.")
            rec["files"].remove(f)
            entry = {k: v for k, v in f.items() if k != "role"}
            yours = entry.get("own_name")
            if entry.pop("app_name", None) and entry.get("original_name") and not yours:   # no longer the name of the other paper
                path = self.pdf_path(entry)
                target = free_path(path.parent, entry["original_name"])
                try:
                    path.rename(target)
                    entry["name"] = target.name
                except OSError:   # open in another program
                    pass
            new = new_record(title=entry["name"] if yours else entry.get("original_name") or entry["name"], files=[entry])
            new["title"] = new["title"][:-4] if new["title"].lower().endswith(".pdf") else new["title"]
            if rec.get("keep_both"):
                rec["keep_both"] = [k for k in rec["keep_both"] if k != f"{sha1}:{folder}"]
            self.records.append(new)
            self._finalise()
            self.save()
            say(f"  {entry['name']} is now a paper of its own")
            return {"id": new["id"]}
