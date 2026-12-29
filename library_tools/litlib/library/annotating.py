"""Annotated bibliography of some papers, for the page."""
from __future__ import annotations

import base64
import datetime as _dt
import io
import re
import urllib.parse
import zipfile

from ..annotated import FORMS, annotated, images_of
from ..settings import NOTES_DIR
from .notices import WORDS

PARTS = ("summary", "notes", "abstract")


class AnnotatingMixin:
    """Part of :class:`Library`: an annotated bibliography of some papers."""

    def _paper_named(self, chosen):
        """A function that finds the paper of ``[[name]]``: its key, and whether it is one of ``chosen``."""
        ids = {rid: rec for rec in self.records for rid in [rec["id"]] if rec.get("key")}
        keys = {key.lower(): ids[rid] for key, rid in self.old_keys().items() if rid in ids}
        keys.update({rec["key"].lower(): rec for rec in ids.values()})

        def paper(name):
            rec = keys.get(re.sub(r"\.md$", "", name.strip().rsplit("/", 1)[-1], flags=re.I).lower())
            return (rec["key"], rec["id"] in chosen) if rec else None
        return paper

    def annotated(self, ids, form="markdown", parts=("summary", "notes"), title="", whole=False):
        """An annotated bibliography.

        Parameters
        ----------
        ids : list of str
            Record ids, in the order wanted.
        form : str
            ``markdown`` or ``latex``.
        parts : list of str
            What to print below each paper: some of ``summary``, ``notes`` and ``abstract``.
        title : str, optional
            Of the document.
        whole : bool
            Give the file too, not only its text.

        Returns
        -------
        dict
            ``text``; ``name`` of the file; ``images``, how many the notes show; ``bare``, how many
            papers have none of the parts; ``unread``, keys of papers whose notes cannot be read now;
            and if ``whole``, ``data``: the file in base64, a ZIP file if there are images.
        """
        if form not in FORMS or not isinstance(ids, list) or not ids or not set(parts or ()) <= set(PARTS):
            raise ValueError("choose at least one paper, and Markdown or LaTeX")
        title = " ".join(str(title or "Annotated bibliography").split())[:200]
        with self.lock:
            papers, images, unread, bare = [], {}, [], 0
            for rec in map(self.find, dict.fromkeys(ids)):
                note, version = self.read_note(rec) if "notes" in parts else ("", "")
                if version and self.note_path(rec) not in self._note_cache:
                    unread.append(rec.get("key") or rec.get("title") or rec["id"])
                auto = rec.get("summary_source", "auto") == "auto"   # the first sentences of the abstract, not your words
                by = {"claude": "Claude", "claude-api": "Claude", "gemini": "Gemini"}.get(rec.get("summary_source"), "")
                texts = [(name, rec[part].strip()) for part, name in (("summary", "Summary (from the abstract)" if auto else f"Summary (by {by})" if by else "Summary"), ("abstract", "Abstract"))
                         if part in parts and (rec.get(part) or "").strip()
                         # a summary the app took from the abstract says nothing more than that
                         and not (part == "summary" and "abstract" in parts and rec.get("abstract") and auto)]
                bare += not (texts or note.strip())
                for path in images_of(note):
                    found = self.note_image(f"{NOTES_DIR}/{urllib.parse.unquote(path)}")
                    if found:   # a name that LaTeX takes; the Markdown text keeps its links
                        name = urllib.parse.unquote(path)
                        if form == "latex":
                            name = re.sub(r"[^\w./-]", "-", path, flags=re.A)
                            while any(to == name and source != found[0] for source, to in images.values()):
                                name = "-" + name if "/" not in name else name.replace("/", "/-", 1)
                        images[path] = (found[0], name)
                papers.append({"record": rec, "texts": texts, "note": note.strip(), "notices": [
                    (f"This paper {WORDS[n['type']]}.", f"https://doi.org/{n['doi']}") for n in self.notices(rec) if n["type"] != "online"]})
            now = _dt.date.today()
            text = annotated(form, title, f"{now.day} {now:%B %Y}", papers, self._paper_named({p["record"]["id"] for p in papers}),
                             lambda path: images[path][1] if path in images else None, self.db.get("macros", ""), self.full_journal())
        name = re.sub(r'[\\/:*?"<>|\s\x00-\x1f]+', " ", title).strip(" .") or "Annotated bibliography"
        out = {"text": text, "name": name + (f" ({form})".replace("latex", "LaTeX").replace("markdown", "Markdown") + ".zip" if images else FORMS[form]), "images": len(images), "bare": bare, "unread": unread}
        if whole:
            data = text.encode("utf-8")
            if images:
                packed = io.BytesIO()
                with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as z:
                    z.writestr(name + FORMS[form], data)
                    for path, to in dict.fromkeys(images.values()):
                        z.write(path, to)
                data = packed.getvalue()
            out["data"] = base64.b64encode(data).decode("ascii")
        return out
