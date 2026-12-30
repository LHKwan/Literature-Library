"""Attaching PDFs to a paper by hand: from your computer, or a PDF the library already has
as an entry of its own. Warns when the same attachment is there already."""
from __future__ import annotations

import hashlib
import re
import shutil
import unicodedata
from pathlib import Path

from ..files import free_path, shown_path
from ..metadata import check_pdf
from ..pdfs import file_sha1, read_pdf
from ..records import merge_into
from ..settings import say
from ..text import first_family, fold_for_search, pieces, squash, title_in_text
from .attachments import KIND_WORDS, KINDS, file_kind, is_attachment, note_condition, order_files, own_files


def _squashed(text, chars=4000):
    return squash((text or "")[:chars])


def same_text(a, b):
    """Whether two PDFs' opening text reads the same (a PDF downloaded twice is often not
    the same file: the publisher stamps the download date or adds a cover page).

    The whole kept opening (about two pages) is compared, not only the first lines: parts
    of one supplement ("SI Methods", "SI Tables") open with the same title and authors.
    """
    a, b = _squashed(a), _squashed(b)
    if min(len(a), len(b)) < 200 or min(len(a), len(b)) < 0.9 * max(len(a), len(b)):
        return False
    if a == b:
        return True
    # share of 8-letter pieces in common (fast, and a stamped date or page number barely counts)
    sa, sb = pieces(a), pieces(b)
    return len(sa & sb) >= 0.9 * len(sa | sb)


def _safe_name(name):
    """A plain file name for an uploaded PDF (no folders, no odd characters)."""
    stem = Path(str(name or "")).name
    stem = re.sub(r"\.pdf$", "", stem, flags=re.I)
    stem = re.sub(r"[^\w\- .()]+", "_", stem).strip(" ._") or "attachment"
    return stem[:120] + ".pdf"


def _kept_name(name):
    """A file's name as it is, without what Windows does not allow in one."""
    stem = re.sub(r"\.pdf$", "", str(name or ""), flags=re.I)
    stem = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", unicodedata.normalize("NFC", stem)).strip(" .")
    return (stem[:150].rstrip(" .") or "attachment") + ".pdf"


class AttachingMixin:
    """Part of :class:`Library`: attach PDFs to a paper by hand."""

    def _similar_file(self, rec, text, kind, sha1=""):
        """Another file of ``rec`` of the same kind that is, or reads like, this one.

        Parameters
        ----------
        rec : dict
            The paper.
        text : str
            Opening text of the new file.
        kind : str
            Its kind (see :func:`file_kind`).
        sha1 : str
            Its content hash.

        Returns
        -------
        dict or None
            The file entry already there.
        """
        for g in rec["files"]:
            if sha1 and g["sha1"] == sha1:
                return g
        for g in rec["files"]:
            if file_kind(g) == kind and g["sha1"] != sha1 and same_text(text, self._cached_text(g)):
                return g
        return None

    def _same_as(self, rec, f):
        """Name of another attachment of the paper that ``f`` repeats ("" if none)."""
        if not is_attachment(f):
            return ""
        for g in rec["files"]:
            if g is not f and (g["sha1"] == f["sha1"] or g["sha1"] == f.get("similar_to")):
                return shown_path(g["folder"], g["name"])
        return ""

    def _paper_folder(self, rec):
        """Folder of a paper's own PDF (where its attachments go)."""
        own = own_files(rec) or rec["files"]
        return own[0]["folder"] if own else ""

    def _forget_removed(self, sha1, keep=None):
        """Drop this content from other entries' lists of PDFs that went missing (or the
        next scan could give the file back to them)."""
        for other in self.records:
            if other is not keep and other.get("removed_files"):
                other["removed_files"] = [g for g in other["removed_files"] if g["sha1"] != sha1]

    @staticmethod
    def _notice(rec, kind, twin):
        word = KIND_WORDS.get(kind, "an attachment")
        where = shown_path(twin["folder"], twin["name"])
        same = "the same file" if twin.get("_identical") else "what looks like the same file"
        return (f"Note: {rec.get('key') or rec.get('title', '')[:60]} already has {same} "
                f"({where}); this one was added as {word} too. Move one to the trash if you "
                f"do not need both.")

    @staticmethod
    def _has_pdf_again(rec):
        """An entry that waited in *Removed* is a paper like the others once it has a PDF."""
        if rec.get("link_only"):
            rec["was_link"] = True
        rec["link_only"] = False
        if rec.get("state") == "missing":
            rec["state"] = "ok" if rec.get("key") else "unidentified"
            rec.pop("removed_on", None)

    def attach_pdf(self, rid, kind, name, data, folder="", keep_name=False):
        """Add a PDF from your computer to a paper, as one of its attachments.

        Parameters
        ----------
        rid : str
            Record id of the paper.
        kind : str or callable
            A key of :data:`KINDS`, or ``"main"`` for another copy of the paper itself; or a
            function that tells it from the file's opening text.
        name : str
            The file's name on your computer.
        data : bytes
            Its content.
        folder : str
            Folder under ``papers/`` for a paper without files; otherwise the paper's own.
        keep_name : bool
            Keep the file's name rather than naming it after the paper.

        Returns
        -------
        dict
            ``notice``: what to tell you when the paper already has this file (then nothing
            is added) or one that reads the same (then it is added, marked as such); "" if
            neither.

        Raises
        ------
        ValueError
            For a file that is not a safe PDF, or one the library has under another paper.
        """
        if not callable(kind) and kind != "main" and kind not in KINDS:
            raise ValueError(f"unknown kind {kind!r}")
        check_pdf(data, "The file", active=False)  # your own file, as it would be in papers/
        sha1 = hashlib.sha1(data).hexdigest()
        with self.lock:
            rec = self.find(rid)
            for other in self.records:
                if other is not rec and any(g["sha1"] == sha1 for g in other["files"]):
                    raise ValueError(
                        "This PDF is already in the library, under "
                        f"\u201c{other.get('title', '')[:80]}\u201d. Use \u201cAttach to another "
                        "paper\u201d in that entry's Details to move it here.")
            same = next((g for g in rec["files"] if g["sha1"] == sha1), None)
            if same is not None:  # nothing to add
                where = shown_path(same["folder"], same["name"])
                return {"notice": f"This paper already has this file ({where}): nothing was added."}
            folder = self._paper_folder(rec) if rec["files"] else folder
            target = self.papers / folder
            target.mkdir(parents=True, exist_ok=True)
            path = free_path(target, _kept_name(name) if keep_name else _safe_name(name))
            fname = path.name
            self._write_pdf(path, data)
            try:
                info = read_pdf(path)
                text = info["text"]
                st = path.stat()
            except Exception:
                path.unlink(missing_ok=True)  # no stray copy for the next scan to find
                raise
            self._keep_head(sha1, text)
            kind = kind(text) if callable(kind) else kind
            twin = self._similar_file(rec, text, kind, sha1)
            entry = {"name": fname, "folder": folder, "sha1": file_sha1(path), "size": st.st_size,
                     "mtime": int(st.st_mtime), "version": "unknown", "original_name": fname,
                     "role": kind}
            note_condition(entry, info)
            if keep_name:
                entry["own_name"] = True
            notice = ""
            if twin is not None:
                if twin["sha1"] != sha1:
                    entry["similar_to"] = twin["sha1"]
                notice = self._notice(rec, kind, {**twin, "_identical": twin["sha1"] == sha1})
            about = kind != "correction" or notice or self._about_paper(rec, info)
            if about is None:
                notice = ("Attached, but the text of this PDF cannot be read, so the app cannot say whether it is about "
                          f"{rec.get('key') or 'this paper'}. Look at it once.")
            elif not about:
                notice = (f"Attached, but look at it again: neither the title, the first author nor the DOI of {rec.get('key') or 'this paper'} is on the "
                          "first pages of this PDF. If it is the wrong file, move it to the trash under PDFs in Details.")
            rec["files"] = order_files(rec["files"] + [entry])
            self._has_pdf_again(rec)
            self._forget_removed(sha1, keep=rec)
            say(f"  + {fname} attached to {rec.get('key') or rec['title'][:60]} as {KIND_WORDS[kind]}")
            self._rename(False)
            self._caches()  # preview and search text of the new file
            self.save()
            return {"notice": notice}

    @staticmethod
    def _about_paper(rec, info):
        """Whether an erratum or a notice names the paper it is said to belong to; None if its text cannot be read."""
        text = fold_for_search(info.get("text") or "")
        family = fold_for_search(first_family(rec))
        if len(re.findall(r"[^\W\d_]{2,}", text)) < 3:
            return None
        return (bool(family and re.search(rf"\b{re.escape(family)}\b", text)) or title_in_text(rec.get("title") or "", text)
                or bool(rec.get("doi")) and rec["doi"].lower() in text)

    def attach_to(self, rid, sha1, folder, target_id, kind):
        """Move one PDF to another paper, as one of its attachments.

        A PDF that was an entry of its own (say, an unidentified one) joins the other paper,
        with any notes, topics or star given to it.

        Parameters
        ----------
        rid : str
            Record id of the entry the PDF is under now.
        sha1, folder : str
            Which file.
        target_id : str
            Record id of the paper it belongs to.
        kind : str
            A key of :data:`KINDS`, or ``"main"`` (the paper itself, e.g. a better copy).

        Returns
        -------
        dict
            ``id`` of the paper it went to, and ``notice`` as for :meth:`attach_pdf`.
        """
        if kind != "main" and kind not in KINDS:
            raise ValueError(f"unknown kind {kind!r}")
        with self.lock:
            rec, target = self.find(rid), self.find(target_id)
            if rec is target:
                raise ValueError("The PDF is already with this paper.")
            f = self._find_file(rec, sha1, folder)
            if any(g["sha1"] == sha1 and g is not f for g in rec["files"]):
                raise ValueError("An identical copy of this PDF is also stored in another folder "
                                 "for this entry: move one copy to the trash first.")
            if len(rec["files"]) == 1 and rec.get("state") != "unidentified":
                raise ValueError("This is the only PDF of an identified paper: it would be left "
                                 "without one. Attach a copy from your computer instead.")
            if len(rec["files"]) > 1 and not is_attachment(f) \
                    and not any(not is_attachment(g) for g in rec["files"] if g is not f):
                raise ValueError("This is the entry's own PDF and it has attachments: move "
                                 "those first, or mark another PDF as the paper.")
            twin = self._similar_file(target, self._cached_text(f), kind, sha1)
            entry = {k: v for k, v in f.items() if k not in ("role", "similar_to")}
            entry["role"] = kind
            dest = self._paper_folder(target)
            if dest != f["folder"]:  # into the paper's own folder, beside it (first: may fail)
                (self.papers / dest).mkdir(parents=True, exist_ok=True)
                path = free_path(self.papers / dest, f["name"])
                try:
                    shutil.move(str(self.pdf_path(f)), str(path))
                except OSError as err:
                    raise ValueError(f"Could not move {f['name']} (open in another program?): {err}")
                entry["folder"], entry["name"] = dest, path.name
                entry.pop("app_name", None)  # moved by the app: the next rename names it
            rec["files"].remove(f)
            notice = ""
            if twin is not None:
                if twin["sha1"] != sha1:
                    entry["similar_to"] = twin["sha1"]
                notice = self._notice(target, kind, {**twin, "_identical": twin["sha1"] == sha1})
            if rec.get("keep_both"):
                rec["keep_both"] = [k for k in rec["keep_both"] if k != f"{sha1}:{folder}"]
            if not rec["files"]:  # the entry was only this PDF: it joins the paper
                self._merge_notes(target, rec)
                merge_into(target, rec)
                self._retire_key(rec.get("key"), rec, target)
                self.records.remove(rec)
            target["files"] = order_files(target["files"] + [entry])
            self._order_copies()
            self._has_pdf_again(target)
            self._forget_removed(sha1, keep=target)
            say(f"  {entry['name']} now with {target.get('key') or target['title'][:60]} "
                f"as {KIND_WORDS[kind]}")
            self._finalise()
            self._rename(False)
            self.save()
            return {"id": target["id"], "notice": notice}

