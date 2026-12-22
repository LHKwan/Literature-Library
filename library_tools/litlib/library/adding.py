"""Adding papers by link, arXiv ID or DOI, and importing reading lists."""
from __future__ import annotations

import re

from ..metadata import download_arxiv_pdf, fetch_metadata
from ..pdfs import file_sha1, ids_from_text, title_hints
from ..reading_lists import parse_reading_list
from ..records import (META_FIELDS, apply_meta, authors_text, file_stem, new_record, same_paper,
                       venue_text)
from ..messages import plain_error
from ..settings import (NO_TAG_HEADINGS, PAPERS_DIR, STATUS_WORDS, STATUSES, NetworkError,
                        ServiceBusyError, State, notice, progress, say)
from ..text import clean_projects, clean_tags, first_family, slug
from .attachments import is_attachment, order_files
from .copies import has_annotations


class AddMixin:
    """Part of :class:`Library`: adding papers by link, arXiv ID or DOI, and importing reading lists."""

    # --- adding ----------------------------------------------------------------------
    def _new_entry(self, meta, url="", title=""):
        """A record for a paper without a PDF (link-only)."""
        rec = new_record(link_only=True, url=url, title=title or url)
        if meta:
            apply_meta(rec, meta)
        return rec

    def add(self, text, folder="", pdf=False, tags=(), projects=(), status="", ask=False):
        """Add a paper from a link, arXiv ID or DOI.

        Parameters
        ----------
        text : str
            Link, arXiv ID, DOI or title.
        folder : str
            Project folder for the PDF (``""`` = ``papers/`` itself).
        pdf : bool
            Download the arXiv PDF.
        tags, projects : sequence of str
            Topic and project tags.
        status : str
            Reading status.
        ask : bool
            With only a title to go by, add nothing: return the paper found, to be confirmed.

        Returns
        -------
        str or dict
            Key of the new or existing entry; or, to be confirmed, ``{"found": ...}`` with
            the ``title``, ``authors``, ``year``, ``venue`` and ``text`` (DOI or arXiv ID).
        """
        ids = ids_from_text(text)
        say(f"Looking up {text} ...")
        State.offline = State.offline_requested
        meta = fetch_metadata(ids, {})
        if not meta:
            raise ValueError("Could not identify that paper: check the link, arXiv ID or DOI.")
        if ask and not (ids.get("arxiv") or ids.get("doi")):
            say(f"  found {first_family(meta)} {meta['year']}: {meta['title'][:70]}")
            return {"found": {"title": meta["title"], "authors": authors_text(meta)[0], "year": meta["year"],
                              "venue": venue_text(meta), "text": meta.get("doi") or meta.get("arxiv")}}
        with self.lock:
            rec = next((r for r in self.records if r.get("state") in ("ok", "missing")
                        and same_paper(r, meta)), None)
            if rec is None:
                rec = self._new_entry(meta, url=text if text.startswith("http") else "")
                self.records.append(rec)
                say(f"  added {first_family(rec)} {rec['year']}: {rec['title'][:70]}")
            else:
                say(f"  already in the library as {rec.get('key')}")
                if pdf and any(not is_attachment(f) and (self.papers / f["folder"] / f["name"]).is_file()
                               for f in rec["files"]):
                    say("  it already has its PDF: nothing downloaded")
                    pdf = False
            rec["tags"] = clean_tags(rec["tags"] + list(tags))
            rec["projects"] = clean_projects(rec["projects"] + list(projects))
            if status in STATUSES:
                rec["reading_status"] = status
            self._finalise()
            self.save()
        if pdf and not rec.get("arxiv"):
            where = f"{PAPERS_DIR}/{folder + '/' if folder else ''}"
            notice(f"Added {rec.get('key') or 'the paper'}. It has no arXiv version, so there was no "
                   f"PDF to download: save the journal's PDF into {where} and press Rescan folder.")
        elif pdf:
            try:
                self.get_pdf(rec["id"], folder)
            except (NetworkError, ValueError) as err:
                notice(f"Added {rec.get('key') or 'the paper'}, but its PDF could not be downloaded: "
                       f"{plain_error(err)} Later, Details → Download PDF from arXiv tries again.")
        return rec.get("key", "")

    def get_pdf(self, rid, folder="", replaces=""):
        """Download a paper's arXiv PDF into a project folder and attach it.

        Parameters
        ----------
        rid : str
            Record id.
        folder : str
            Folder under ``papers/``.
        replaces : str
            Content hash of an older PDF of the paper to put in the trash once the new one
            is there. It stays if it has annotations.
        """
        rec = self.find(rid)
        if not rec.get("arxiv"):
            raise ValueError("this paper has no arXiv version to download")
        folder = "/".join(p for p in re.split(r"[\\/]+", folder.strip()) if p not in ("", ".", ".."))
        stem = file_stem(rec) if rec.get("key") else re.sub(r"[^A-Za-z0-9.\-]+", "_", rec["arxiv"])
        dest, n = self.papers / folder / f"{stem}.pdf", 2
        while dest.exists():
            dest, n = self.papers / folder / f"{stem}_{n}.pdf", n + 1
        say(f"Downloading arXiv:{rec['arxiv']} ...")
        State.offline = State.offline_requested
        download_arxiv_pdf(rec["arxiv"], dest)
        with self.lock:
            rec = self.find(rid)  # the record may have been edited during the download
            st = dest.stat()
            rec["files"].append({"name": dest.name, "folder": folder, "sha1": file_sha1(dest),
                                 "size": st.st_size, "mtime": int(st.st_mtime),
                                 "version": "arxiv", "original_name": dest.name})
            rec["files"] = order_files(rec["files"])  # before supplementary material
            rec["link_only"] = False
            if rec.get("state") == "missing":
                rec["state"] = "ok"
                rec.pop("removed_on", None)
            say(f"  saved {PAPERS_DIR}/{folder + '/' if folder else ''}{dest.name}")
            self._caches()        # reads the arXiv version printed on the PDF
            self._order_copies()  # looks for annotations
            old = next((f for f in rec["files"] if f["sha1"] == replaces), None) if replaces else None
            if old is not None and has_annotations(old):
                notice(f"{old['name']} has annotations, so it stays beside the new PDF.")
            elif old is not None and old["sha1"] != file_sha1(dest):
                self.trash_file(rid, old["sha1"], old["folder"])
            self._rename(False)
            self.save()

    def _known(self, ids):
        """The paper of the library with these identifiers, if any (without asking online)."""
        return next((r for r in self.records if r.get("state") in ("ok", "missing")
                     and same_paper(r, ids)), None)

    def import_preview(self, text, known=None):
        """Look up every link of a pasted reading list (nothing is saved).

        Parameters
        ----------
        text : str
            The reading list.
        known : dict, optional
            Address -> metadata of papers found in an earlier preview of the list, which are
            not looked up again.

        Returns
        -------
        dict
            ``items`` (one per paper, with metadata and the existing entry if any; ``failed``
            says why a look-up did not work, ``unknown`` that no paper has the number given),
            ``headings``, ``sections`` and ``unused`` (the lines that give nothing, each
            with the reason).
        """
        raw, unused = parse_reading_list(text)
        say(f"Found {len(raw)} paper(s); looking them up (arXiv asks for a few seconds "
            "between requests) ...")
        State.offline = State.offline_requested
        items = []
        for n, item in enumerate(raw, 1):
            ids = ids_from_text(item["url"], item["text"])
            label = item["text"] or item["url"]
            say(f"  {n}/{len(raw)}: {label[:80]}")
            progress(n, len(raw), "papers")
            here = self._known(ids)
            if here:  # nothing to look up
                say(f"    already in the library as {here.get('key')}")
                items.append({**item, "meta": {k: here.get(k) for k in META_FIELDS}})
                continue
            meta, failed = (known or {}).get(item["url"]), ""
            if not meta:
                try:
                    meta = fetch_metadata(ids, {})
                except NetworkError as err:
                    failed = plain_error(err)
                    say(f"    ! {failed}")
                    if not isinstance(err, ServiceBusyError):
                        State.offline = True  # no waiting for every other paper of the list
            if not meta and not failed:
                say("    not identified (it will be added from its title and link)")
            items.append({**item, "meta": meta, "failed": failed,
                          "unknown": bool(not meta and not failed and (ids.get("arxiv") or ids.get("doi")))})
        merged, index = [], {}
        rank = {"next": 0, "reading": 1, "someday": 2, "read": 3}
        for item in items:
            meta = item["meta"]
            ident = ((meta.get("doi") or "").lower() or meta.get("arxiv")) if meta else item["url"]
            if meta and ident not in index:  # listed before by its other ID?
                ident = next((k for k, it in index.items() if it["meta"] and same_paper(it["meta"], meta)), ident)
            if ident in index:
                other = index[ident]
                other["headings"] = list(dict.fromkeys(other["headings"] + item["headings"]))
                other["urls"].append(item["url"])
                a = rank.get(STATUS_WORDS.get(other["section"].lower(), ""), 9)
                b = rank.get(STATUS_WORDS.get(item["section"].lower(), ""), 9)
                if b < a:
                    other["section"] = item["section"]
                continue
            item["urls"] = [item["url"]]
            existing = next((r for r in self.records if meta and r.get("state") in
                             ("ok", "missing") and same_paper(r, meta)), None)
            item["existing"] = ({"id": existing["id"], "key": existing.get("key", ""),
                                 "tags": existing["tags"], "projects": existing["projects"]}
                                if existing else None)
            index[ident] = item
            merged.append(item)
        headings = list(dict.fromkeys(h for it in merged for h in it["headings"]))
        sections = list(dict.fromkeys(it["section"] for it in merged if it["section"]))
        return {
            "items": merged, "unused": unused,
            "headings": [{"name": h, "tag": "" if h.lower() in NO_TAG_HEADINGS else slug(h), "slug": slug(h),
                          "kind": "topic"} for h in headings],
            "sections": [{"name": s, "status": STATUS_WORDS.get(s.lower(), "")} for s in sections],
        }

    def import_commit(self, items):
        """Add the papers chosen in the import preview.

        Parameters
        ----------
        items : list of dict
            Preview items with ``include``, ``tags``, ``projects`` and ``status`` set.

        Returns
        -------
        dict
            Counts of ``added`` and ``updated`` entries.
        """
        added = updated = 0
        with self.lock:
            for item in items:
                if not item.get("include", True):
                    continue
                meta = item.get("meta")
                rec = None
                if item.get("existing"):
                    rec = next((r for r in self.records if r["id"] == item["existing"]["id"]), None)
                if rec is None and meta:
                    rec = next((r for r in self.records if r.get("state") in ("ok", "missing")
                                and same_paper(r, meta)), None)
                if rec is None:
                    title = (title_hints(item.get("text", "")) or [item["url"]])[0]
                    rec = self._new_entry(meta, url=item["url"], title=title)
                    if not meta and item.get("failed"):  # the next scan looks it up
                        ids = ids_from_text(item["url"], item.get("text", ""))
                        rec.update({"arxiv": ids["arxiv"], "doi": ids["doi"]})
                    self.records.append(rec)
                    added += 1
                else:
                    updated += 1
                rec["tags"] = clean_tags(rec["tags"] + list(item.get("tags", [])))
                rec["projects"] = clean_projects(rec["projects"] + list(item.get("projects", [])))
                if item.get("status") in STATUSES:
                    rec["reading_status"] = item["status"]
            self._finalise()
            self.save()
        say(f"Imported: {added} new, {updated} already in the library.")
        return {"added": added, "updated": updated}
