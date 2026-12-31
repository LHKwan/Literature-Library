"""Data for the library page, and the page itself."""
from __future__ import annotations

import datetime as _dt
import hashlib
import html
import json
import os
from collections import Counter

from .. import aiconfig
from ..records import authors_text, venue_text, volume_pending
from ..settings import CACHE_DIR, MATHJAX_WEB, PAPERS_DIR, PROGRAM_DIR, START_HINT, STATUSES, UI_DIR, pdfium
from ..text import first_family
from ..version import program_version
from .attachments import file_kind, is_attachment, own_files
from .copies import annotation_count
from .handedits import form_fields


def ui_template():
    """The page template with its style and script put in (one self-contained file).

    The page is kept as ``ui/page.html``, ``ui/style.css`` and one script file per area
    of the page in ``ui/js/`` (joined in name order, inside one function).

    Returns
    -------
    str
        HTML with the placeholders ``__TITLE__``, ``__CONFIG__`` and ``__DATA__``.
    """
    ui = PROGRAM_DIR / UI_DIR
    read = lambda path: path.read_text(encoding="utf-8")  # noqa: E731
    # Only the numbered scripts: never editor backups or macOS "._" files.
    parts = sorted(f for f in (ui / "js").glob("[0-9][0-9]-*.js") if f.is_file())
    if not parts:
        # an ordinary error: the app's request and task handlers answer it instead of dying
        raise FileNotFoundError(f"The page's scripts are missing from {ui / 'js'}: copy the folder "
                                f"{UI_DIR}/ from the repository again (or wait until OneDrive "
                                "has downloaded it).")
    script = "\n".join(read(f) for f in parts)
    return (read(ui / "page.html").replace("/*__STYLE__*/", read(ui / "style.css"))
            .replace("/*__SCRIPT__*/", script))


class PageMixin:
    """Part of :class:`Library`: data for the library page, and the page itself."""

    # --- page data -------------------------------------------------------------------
    def rows(self):
        """Data for the page: one dict per record, plus the trash and the folders.

        Returns
        -------
        dict
            ``papers``, ``trash``, ``folders``.
        """
        rows = []
        full_journal = self.full_journal()
        cites = self.citations()["cites"]
        last_read = self.last_read()
        lists = self.reference_state()
        for rec in self.records:
            notes, notes_version = self.read_note(rec)
            self._see_note(rec)
            short, full = authors_text(rec)
            # the paper's own PDFs first, then its supplementary material
            files = [{"folder": f["folder"], "name": f["name"], "sha1": f["sha1"], "names": f.get("names", []),
                      "version": f.get("version", ""), "arxiv_v": f.get("arxiv_v") or 0,
                      "edited": bool(f.get("original")), "marks": annotation_count(f),
                      "size": f.get("size") or 0, "mtime": f.get("mtime") or 0, "damaged": f.get("damaged", ""),
                      "password": bool(f.get("password")), "text": f.get("text_trouble", ""),
                      "role": file_kind(f), "same_as": self._same_as(rec, f)}
                     for f in sorted(rec["files"], key=is_attachment)]
            folder_projects = sorted({f["folder"].split("/")[0] for f in files if f["folder"]},
                                     key=str.lower)
            # duplicates: several PDFs of the paper itself (supplements do not count), not
            # all of them accepted with "Keep all copies"
            own = own_files(rec)
            # a copy added after "Keep all copies" counts, also one identical to a kept one
            more = Counter(f"{f['sha1']}:{f['folder']}" for f in own) - Counter(rec.get("keep_both") or [])
            thumb = ""
            if files and (self.thumb_dir / f"{files[0]['sha1']}.png").exists():
                thumb = files[0]["sha1"]
            rows.append({
                "id": rec["id"], "key": rec.get("key", ""), "state": rec.get("state", ""),
                "title": rec.get("title", ""), "authors": short, "authors_full": full,
                "year": rec.get("year") or "", "journal": rec.get("journal", ""),
                "venue": venue_text(rec, full_journal), "published": bool(rec.get("published")),
                "doi": rec.get("doi", ""), "arxiv": rec.get("arxiv", ""),
                "url": rec.get("url", ""),
                "summary": rec.get("summary", ""),
                "summary_auto": rec.get("summary_source", "auto") == "auto",
                "summary_by_claude": rec.get("summary_source") in ("claude", "claude-api"),
                "summary_by": {"claude": "Claude", "claude-api": "Claude", "gemini": "Gemini"}.get(
                    rec.get("summary_source", ""), ""),
                "abstract": rec.get("abstract", ""), "notes": notes, "comments": self.comments(rec),
                "notes_version": notes_version, "notes_unread": bool(notes_version) and self.note_path(rec) not in self._note_cache, "noted": rec.get("noted", []),
                "tags": rec.get("tags", []), "projects": rec.get("projects", []),
                "folder_projects": folder_projects,
                "reading_status": rec.get("reading_status", ""),
                "starred": bool(rec.get("starred")), "link_only": bool(rec.get("link_only")), "stays": self.stays_without(rec),
                "locked": bool(rec.get("locked")),
                "added": rec.get("added", ""), "removed_on": rec.get("removed_on", ""),
                "new": bool(rec.get("inbox")) and rec.get("state") != "missing",
                "files": files, "thumb": thumb,
                "duplicate": len(own) > 1 and bool(more),
                "volume_pending": volume_pending(rec),
                "versions": self.version_info(rec), "notices": self.notices(rec), "doubts": self.doubts(rec), "appeared": self.appeared(rec),
                "incomplete": rec.get("state") == "ok" and not rec.get("locked") and bool(rec.get("partial") or rec.get("imported")), "cites": cites.get(rec["id"], []),
                "refs": lists.get(rec["id"], ""),
                "no_venue": self._venue_unasked(rec), "unchecked": bool(rec.get("state") == "ok" and rec.get("doi") and not rec.get("notices_on")),
                "bibtex": self.bibtex(rec) if rec.get("state") == "ok" else "",
                "first_author": first_family(rec),
                "journal_abbr": rec.get("journal_abbr", ""),
                "authors_list": [{"given": a.get("given", ""), "family": a.get("family", "")}
                                 for a in rec.get("authors", [])],
                "volume": rec.get("volume", ""), "pages": rec.get("pages", ""),
                "form": form_fields(rec),
                "not_paper": bool(rec.get("not_paper")), "read": last_read.get(rec["id"]),
            })
        trash = []
        for t in self.db["trash"]:
            if (self.trash_dir / t["file"]).exists():
                trash.append(t)
        return {"papers": rows, "trash": trash, "folders": self.folders(), "outside": self.outside(),
                "questions": self.questions(), "changes": self.changes or {},
                "colors": dict(self.db.get("colors") or {}), "old_keys": self.old_keys(),
                "unseen": self.messages()["unseen"], "watch": self.watch(), "waiting": self.waiting(), "unfinished": self.unfinished(), "unwritten": list(self.unwritten), "unsaved": self.unsaved,
                "seen": self.seen(), "arrived": list(self.arrived)}

    def page(self, mode, token=""):
        """The library page.

        Parameters
        ----------
        mode : str
            ``"static"`` (read-only file) or ``"app"`` (served by :func:`serve`).
        token : str
            Secret the page sends with every request in app mode.

        Returns
        -------
        str
            Complete HTML document.
        """
        template = ui_template()
        title = self.title()
        tools_rel = os.path.relpath(self.tools, self.root).replace(os.sep, "/")
        config = {
            "mode": mode, "token": token, "title": title,
            # tells an open page whether an app started later serves the same library
            "library": hashlib.sha1(str(self.root).encode("utf-8")).hexdigest()[:12] if mode == "app" else "",
            "papersDir": PAPERS_DIR, "thumbDir": f"{tools_rel}/{CACHE_DIR}/previews-hd",
            "generated": _dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
            "statuses": list(STATUSES), "previews": pdfium is not None,
            "ai": aiconfig.status() if mode == "app" else None,
            "fullJournal": self.full_journal(), "bibtex": self.bibtex_style(),
            "renaming": self.db.get("renaming", "keep_mine"), "macros": self.db.get("macros", ""),
            "version": program_version(),
            "startHint": START_HINT,
        }
        rows = self.rows()
        if mode != "app":   # library.html can be shared: what you look for on arXiv, and what you read when, stays here
            del rows["watch"], rows["unwritten"], rows["unsaved"], rows["unseen"], rows["seen"], rows["arrived"]
            for row in rows["papers"]:
                del row["read"]
        safe = lambda obj: json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")  # noqa: E731
        # the app brings its own MathJax; library.html may be opened anywhere, so it uses the web's
        template = template.replace("__MATHJAX__", "/mathjax" if mode == "app" else MATHJAX_WEB)
        return (template.replace("__TITLE__", html.escape(title))
                .replace("__CONFIG__", safe(config)).replace("__DATA__", safe(rows)))
