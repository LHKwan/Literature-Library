"""Adding papers by link, arXiv ID or DOI, and importing reading lists."""
from __future__ import annotations

import re

from ..citations import numbers_of_inspire
from ..cleanup import with_lost_letters
from ..files import free_path, shown_path
from ..metadata import download_arxiv_pdf, fetch_metadata, same_people
from ..openaccess import free_pdf
from ..pdfs import file_sha1, find_ids, ids_from_text, is_arxiv_doi, read_pdf, title_hints
from ..finding import named_in
from ..reading_lists import A_BOOK, NO_DOI, NO_NUMBER, NO_PAPER, may_be_title, parse_reading_list
from ..records import (META_FIELDS, apply_meta, authors_text, differences, same_number, file_stem, has_pdf, new_record, other_printing, same_paper,
                       typed_twin, venue_text)
from ..messages import plain_error
from ..settings import (ARXIV_ID_RE, ARXIV_URL_RE, BOOK_TYPES, DOI_RE, NO_TAG_HEADINGS, PAPERS_DIR, STATUS_WORDS, STATUSES,
                        NetworkError, RefusedError, ServiceBusyError, State, notice, progress, say, today)
from ..text import (ascii_fold, bare_doi, clean_projects, clean_tags, first_family, fold_for_search, similarity, slug,
                    title_in_text)
from ..updates import APS_PREFIX, aps_targets
from .projects import check_folder_name
from .attachments import order_files, own_files
from .copies import has_annotations

_CUT_NUMBER_RE = re.compile(r"(?:arxiv:\s*)?(?:(?:astro-ph|cond-mat|gr-qc|hep-(?:ex|lat|ph|th)|math-ph|nlin|nucl-(?:ex|th)|physics|quant-ph|math|cs|q-bio)"
                            r"(?:\.[A-Z]{2})?/\d{1,6}|\d{4}\.\d{1,3})", re.I)


class AddMixin:
    """Part of :class:`Library`: adding papers by link, arXiv ID or DOI, and importing reading lists."""

    # --- adding ----------------------------------------------------------------------
    def _new_entry(self, meta, url="", title=""):
        """A record for a paper without a PDF (link-only)."""
        rec = new_record(link_only=True, url=url, title=title or url)
        if meta:
            apply_meta(rec, meta)
        return rec

    @staticmethod
    def has_number(text):
        """Whether an arXiv ID, a DOI or a link was typed, not a title or an ISBN."""
        ids = ids_from_text(text)   # a link to INSPIRE is one too
        return bool(ids.get("arxiv") or ids.get("doi")) or text.startswith("http")

    def add(self, text, folder="", pdf=False, tags=(), projects=(), status="", ask=False, arxiv="", reference=""):
        """Add a paper from a link, arXiv ID or DOI.

        Parameters
        ----------
        text : str
            Link, arXiv ID, DOI or title.
        folder : str
            Project folder for the PDF (``""`` = ``papers/`` itself).
        pdf : bool
            Download the PDF from arXiv, or an open-access one.
        tags, projects : sequence of str
            Topic and project tags.
        status : str
            Reading status.
        ask : bool
            With only a title or an ISBN to go by, add nothing: return what fits, to choose from.
        arxiv : str
            Its arXiv ID, if known besides the DOI in ``text``: enough when Crossref does not answer.
        reference : str
            The reference in another paper that it was looked for with: a remark is made if that names another printing.

        Returns
        -------
        str or dict
            Key of the new or existing entry; or, to choose from, ``{"found": {...}}`` (see
            :meth:`~litlib.library.handedits.HandEditMixin.find_online`).
        """
        projects = self.check_projects(list(projects))
        if folder not in self.folders():
            folder = "/".join(check_folder_name(part) for part in folder.split("/") if part)
        ids = ids_from_text(text)
        say(f"Looking up {text} ...")
        State.offline = State.offline_requested
        if arxiv and not ids.get("arxiv"):
            ids["arxiv"] = arxiv
        ids = numbers_of_inspire(text, ids)
        if _CUT_NUMBER_RE.fullmatch(text.strip()):
            raise ValueError(f"\u201c{text.strip()}\u201d looks like an arXiv number that is cut off: they look like 2004.09812 or hep-th/9711200.")
        if ask and not self.has_number(text):
            return {"found": self.find_online(text)}
        try:
            meta = fetch_metadata(ids, {})
        except NetworkError:
            own = self._known(ids)
            if not own:
                raise
            meta = {k: own.get(k) for k in META_FIELDS}   # it is here already: nothing needs to be looked up
        if not meta:
            if text.startswith("http") and not (ids.get("doi") or ids.get("arxiv")):
                raise ValueError("The address of that page does not contain a DOI or an arXiv number. Copy the DOI from the page, or type the title.")
            raise ValueError("Could not identify that paper: check the link, arXiv ID or DOI.")
        with self.lock:
            rec = self._known(meta)
            new = rec is None
            if new:
                rec = self._new_entry(meta, url=text if text.startswith("http") else "")
                self.records.append(rec)
                say(f"  added {first_family(rec)} {rec['year']}: {rec['title'][:70]}")
            else:
                say(f"  already in the library as {rec.get('key')}")
                self._wanted(rec, meta)
                asked = ids.get("doi") or ""
                if asked and not rec.get("doi"):   # typed by hand, or from a file without it
                    rec["doi"] = meta.get("doi") or ""
                    filled = [k for k in ("journal", "volume", "issue", "pages", "arxiv") if meta.get(k) and not rec.get(k)]
                    for k in filled + (["journal_abbr"] if "journal" in filled else []):   # what you typed stays
                        rec[k] = meta[k]
                    notice(f"{rec.get('key')}, which had no DOI, has it now"
                           + (f", and its {', '.join('arXiv number' if k == 'arxiv' else k for k in filled)}" if filled else "") + ".")
                elif asked and rec["doi"].lower() != asked.lower() and not is_arxiv_doi(asked):
                    notice(f"{rec.get('key')} was in the library already, cited by another DOI ({rec['doi']}: {venue_text(rec)}). "
                           f"To cite it by {asked} instead, use Details \u2192 Wrong paper?.")
                if pdf and any(self.pdf_path(f).is_file() for f in own_files(rec)):
                    say("  it already has its PDF: nothing downloaded")
                    pdf = False
            rec["tags"] = clean_tags(rec["tags"] + list(tags))
            rec["projects"] = clean_projects(rec["projects"] + list(projects))
            if status in STATUSES:
                rec["reading_status"] = status
            top = folder.split("/")[0]
            if not new and not pdf and top and top not in rec["projects"] + [f["folder"].split("/")[0] for f in rec["files"]]:
                rec["projects"] = clean_projects(rec["projects"] + [top])
                notice(f"{rec.get('key') or 'This paper'} was in the library already: it is now in the project {top}"
                       + (", and its PDF stays where it is." if rec["files"] else "."))
            self._finalise()
            self.save()
            if new:
                self._check_new([rec])
                self.save()
        preprint = next((r for r in self.records if new and rec.get("doi") and r is not rec
                         and any(f"doi:{rec['doi']}".lower() in w.lower() for w in r.get("altered") or [])), None)
        if preprint:
            notice(f"{preprint.get('key')}, a preprint by the same authors, may be the same paper as {rec.get('key')}: compare the two. If it is, "
                   f"look {preprint.get('key')} up by the DOI {rec['doi']} (Details → Wrong paper?), and the two become one.")
        twin = next((r for r in self.records if new and r is not rec and typed_twin(r, rec)), None)
        if twin:
            notice(f"{twin.get('key')}, which you typed without a DOI or arXiv number, may be the same paper as {rec.get('key')}: compare the two. If it is, "
                   f"look {twin.get('key')} up by {rec.get('doi') or rec.get('arxiv')} (Details \u2192 Wrong paper?), and the two become one.")
        if new and other_printing(rec, reference):
            notice(f"{rec.get('key')} is cited as {venue_text(rec)}, but the reference you added it from says \u201c{reference.strip()[:300]}\u201d: "
                   "it may mean another edition. Compare the two before you cite.")
        about = self._erratum_of(rec) if new else ""
        if about:   # its record in Crossref does not say so
            notice(f"{rec.get('key')} is not a paper of its own: that DOI is an erratum (or a comment) about "
                   f"https://doi.org/10.1103/{about}. To cite the paper itself, add that one.")
        elif new and re.match(r"(erratum|corrigendum|publisher.s note|author correction|(editorial )?expression of concern"
                            r"|(article )?retract(ion|ed)( note)?)\b", rec.get("title", ""), re.I):
            notice(f"{rec.get('key')} is a notice about another paper. To keep it with that paper instead, open the "
                   "paper's Details, press Attach a PDF and choose Correction.")
        if pdf and not rec.get("arxiv"):
            where = f"{PAPERS_DIR}/{shown_path(folder, '')}"
            try:
                if not rec.get("doi"):
                    raise ValueError("there is nowhere to look for one")
                self.get_free_pdf(rec["id"], folder)
            except (NetworkError, ValueError) as err:
                say(f"  {plain_error(err)}")
                version = "It has no arXiv version" if not rec.get("partial") else "Its arXiv version could not be looked for (the next Rescan folder does)"
                notice(f"{'Added' if new else 'Already in the library:'} {rec.get('key') or 'the paper'}. {version} and no free "
                       f"PDF could be downloaded{f' ({plain_error(err).rstrip(chr(46))})' if isinstance(err, NetworkError) or 'busy' in str(err) else ''}: "
                       f"save {'a' if rec.get('type') in BOOK_TYPES else 'the journal’s'} PDF into {where} and press Rescan folder.")
        elif pdf:
            m = re.search(r"(?:\d{4}\.\d{4,5}|/\d{7})v(\d+)", text)
            try:
                self.get_pdf(rec["id"], folder)
                has = max((f.get("arxiv_v") or 0 for f in self.find(rec["id"])["files"]), default=0) or rec.get("arxiv_latest", 0)
                if m and has > int(m[1]):
                    notice(f"You gave version {m[1]} of arXiv:{rec['arxiv']}. The PDF is that of the newest one, version {has}.")
            except (NetworkError, ValueError) as err:
                notice(f"Added {rec.get('key') or 'the paper'}, but its PDF could not be downloaded: "
                       f"{plain_error(err)} Later, Details → Download PDF from arXiv tries again.")
        with self.lock:   # without a PDF in the folder chosen, a tag says which project it is in
            rec = self.find(rec["id"])
            if top and top not in rec["projects"] + [f["folder"].split("/")[0] for f in rec["files"]]:
                rec["projects"] = clean_projects(rec["projects"] + [top])
                self.save()
        return rec.get("key", "")

    def _erratum_of(self, rec):
        """The paper that an erratum of the American Physical Society is about, as in its DOI
        (``physrevlett.77.3865``); "" for anything else."""
        doi, title = (rec.get("doi") or "").lower(), rec.get("title") or ""
        about = [target for target, own, _ in self._aps_list(ask=False) if own == doi]
        if not about and doi.startswith(APS_PREFIX) and title.endswith("]"):   # "Title [Phys. Rev. Lett. 77, 3865 (1996)]"
            about = aps_targets(doi, title)
        return next((t for t in about if ":" not in t), "")

    def typed_ids(self, rid, doi, arxiv):
        """The DOI and arXiv number to look a paper up by, from the two boxes in Details.

        Parameters
        ----------
        rid : str
            Record id.
        doi, arxiv : str
            What the boxes hold. A number left as it was belongs to the old match, so it
            does not count once the other one was changed.

        Returns
        -------
        tuple of str
            ``(doi, arxiv)``.

        Raises
        ------
        ValueError
            If both are empty.
        """
        rec = self.find(rid)
        doi, arxiv = self._bare_id("doi", doi), self._bare_id("arxiv", arxiv)
        if ARXIV_ID_RE.match(doi) or ARXIV_URL_RE.search(doi):   # an arXiv number in the DOI's box
            doi, arxiv = "", self._bare_id("arxiv", doi)
        elif arxiv and not ARXIV_ID_RE.match(arxiv):
            if not DOI_RE.fullmatch(bare_doi(arxiv)):
                raise ValueError(f"“{arxiv}” is not an arXiv number: it should look like 2004.09812 or hep-th/9711200. Nothing was changed.")
            doi, arxiv = bare_doi(arxiv), ""   # a DOI in arXiv's box
        if not doi and not arxiv:
            raise ValueError("Type a DOI or an arXiv ID first: with both boxes empty nothing was changed.")
        same_doi, same_arxiv = doi == (rec.get("doi") or ""), arxiv == (rec.get("arxiv") or "")
        if same_arxiv and not same_doi and doi:
            arxiv = ""
        elif same_doi and not same_arxiv and arxiv:
            doi = ""
        return doi, arxiv

    @staticmethod
    def _looks_right(rec, meta, text, known):
        """Whether the paper found by a typed number is the one in the PDF (or in the entry).

        Parameters
        ----------
        rec : dict
            The entry to change.
        meta : dict
            The paper found.
        text : str
            First pages of its PDF ("" if there is none, or only pictures of pages).
        known : bool
            Whether the entry was identified before.

        Returns
        -------
        bool
            False if the person should be asked.
        """
        if similarity(rec.get("title", ""), meta["title"]) >= 0.8:
            return True
        if known and title_in_text(rec.get("title", ""), text[:4000]):   # the PDF has the title it is filed under: a sister paper shares its words
            return False
        if title_in_text(meta["title"], text):
            return True
        if len(text) < 200:   # nothing to compare with
            return not known
        start = fold_for_search(text[:4000])
        words = [w for w in re.findall(r"[a-z]{4,}", fold_for_search(meta["title"]))]
        found = sum(w in start for w in words)
        return fold_for_search(first_family(meta)) in start and found >= 0.6 * len(words)

    def reidentify(self, rid, doi, arxiv, merge=False, corrected=""):
        """Look a paper up by another DOI or arXiv number; change it only once that is found.

        Parameters
        ----------
        rid : str
            Record id.
        doi, arxiv : str
            Output of :meth:`typed_ids`.
        merge : bool
            Confirmed: merge the two if the number belongs to another paper of the library, and
            change the entry though the PDF does not name the paper found.
        corrected : str
            For an entry corrected by hand: ``"replace"`` its details by those found, or ``"keep"`` them and
            store only the numbers. "" asks, if they differ.

        Returns
        -------
        dict
            ``key`` of the entry; or ``twin`` (``key``, ``title``, ``authors``, ``year``,
            ``venue`` of the other paper), or ``other`` (the same of the paper found, when the PDF
            does not seem to be it), or ``corrected`` (what would change in an entry corrected by hand: list of
            ``field``, ``mine`` and ``found``), to be confirmed: nothing has changed then.

        Raises
        ------
        ValueError
            If no paper has that number or the services cannot be asked. An identified
            paper stays as it was; an unidentified one keeps the number for the next rescan
            if the services could not be asked.
        """
        rec = self.find(rid)
        what = " and ".join(filter(None, (doi and f"the DOI {doi}", arxiv and f"the arXiv number {arxiv}")))
        say(f"Looking up {what} ...")
        own = own_files(rec)
        info = {"text": self._cached_text(own[0], 20_000) if own else ""}  # names with accents
        State.offline = State.offline_requested
        try:
            meta = fetch_metadata({"doi": doi, "arxiv": arxiv, "doi_trusted": True}, info)
        except NetworkError as err:   # also a busy service
            with self.lock:
                rec = self.find(rid)
                if rec.get("state") != "unidentified":
                    raise ValueError(f"{plain_error(err)} Nothing was changed.")
                rec["doi"], rec["arxiv"] = doi, arxiv
                self.save()
            raise ValueError(f"{plain_error(err)} The number is kept: the next Rescan folder looks it up.")
        if meta and meta.get("partial") and rec.get("state") != "unidentified":   # half an answer is no better than what is here
            raise ValueError("Crossref or arXiv did not answer in full (busy?), so nothing was changed. Try again in a few minutes.")
        if not meta:
            raise ValueError(f"No paper was found with {what}, so nothing was changed. Check the number and try again.")
        with self.lock:
            rec = self.find(rid)
            if any(not self.pdf_path(f).is_file() for f in rec["files"]):   # moved in the file manager while you were asked
                self.quick_sync()
            known = rec.get("state") != "unidentified"
            twin = self._known(meta, but=rec)
            if twin is not None and known and not merge:
                return {"twin": {"key": twin.get("key", ""), "title": twin["title"], "year": twin.get("year"),
                                 "authors": authors_text(twin)[0], "venue": venue_text(twin)}}
            own_number = rec.get("locked") and same_number(rec, meta)   # then the title differs because you corrected it
            if twin is None and not merge and not own_number and not self._looks_right(rec, meta, info["text"], known):
                return {"other": {"title": meta["title"], "year": meta.get("year"), "authors": authors_text(meta)[0],
                                  "venue": venue_text(meta)}}
            if twin is None and known and rec.get("locked") and corrected != "replace":
                changes = differences(rec, meta)
                if corrected == "keep" or not changes:
                    rec["doi"], rec["arxiv"] = meta.get("doi") or rec.get("doi", ""), meta.get("arxiv") or rec.get("arxiv", "")
                    self.save()
                    say(f"  {rec.get('key')}: your corrections stay")
                    return {"key": rec.get("key", "")}
                return {"corrected": changes}
            old_key = rec.get("key", "")
            if twin is not None:
                self._absorb(twin, rec)
                rec = twin
                notice(f"This paper was in the library already: its PDFs, notes and topics are now with {twin.get('key')}.")
            else:
                if old_key and not same_people(rec, meta):   # the journal's version of a preprint keeps the key you cite
                    rec["rekey"] = {"doi": rec.get("doi", ""), "arxiv": rec.get("arxiv", "")}
                rec["doi"] = rec["arxiv"] = ""
                self._keep_arxiv(rec, meta)
                apply_meta(rec, meta)
                rec["checked"] = today()
                rec["locked"] = False   # its details are those of the services again
            self._finalise()
            self._rename(False)
            self._caches()
            self._order_copies()
            self.save()
            self._check_new([rec])
            self.save()
            key = rec.get("key", "")
            say(f"  {key}: {rec['title'][:70]}")
            if old_key and twin is None and key == old_key and str(rec.get("year")) not in key:
                say(f"  its citation key stays {key}")
            if old_key and twin is None and key != old_key:
                notice(f"Its citation key was {old_key} and is now {key}, for its real first author and year.")
            return {"key": key}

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
        folder, dest = self._download_path(rec, folder)
        say(f"Downloading arXiv:{rec['arxiv']} ...")
        State.offline = State.offline_requested
        download_arxiv_pdf(rec["arxiv"], dest)
        self._keep_download(rid, folder, dest, "arxiv", replaces)

    def get_free_pdf(self, rid, folder=""):
        """Look for an open-access PDF of a paper that is not on arXiv (see
        :mod:`litlib.openaccess`), download it into a project folder and attach it.

        Parameters
        ----------
        rid, folder : str
            As for :meth:`get_pdf`.
        """
        rec = self.find(rid)
        if not rec.get("doi"):
            raise ValueError("this paper has no DOI to look for its PDF with")
        say(f"Looking for a free PDF of {rec.get('key') or rec['doi']} ...")
        State.offline = State.offline_requested
        data, arxiv = free_pdf(dict(rec))
        folder, dest = self._download_path(rec, folder)
        dest.parent.mkdir(parents=True, exist_ok=True)
        self._write_pdf(dest, data)
        version = "arxiv" if arxiv else find_ids("", read_pdf(dest))["version"]
        with self.lock:
            rec = self.find(rid)
            if arxiv and not rec.get("arxiv") and not rec.get("locked"):
                rec["arxiv"] = arxiv
        self._keep_download(rid, folder, dest, version)

    def _download_path(self, rec, folder):
        """The folder under ``papers/``, cleaned, and the path for a paper's downloaded PDF."""
        folder = "/".join(p for p in re.split(r"[\\/]+", folder.strip()) if p not in ("", ".", ".."))
        stem = file_stem(rec) if rec.get("key") else re.sub(r"[^A-Za-z0-9.\-]+", "_", rec.get("arxiv") or rec["doi"])
        return folder, free_path(self.papers / folder, f"{stem}.pdf")

    def _keep_download(self, rid, folder, dest, version, replaces=""):
        """Attach a PDF just downloaded to ``dest`` (see :meth:`get_pdf`)."""
        with self.lock:
            rec = self.find(rid)  # the record may have been edited during the download
            st = dest.stat()
            rec["files"].append({"name": dest.name, "folder": folder, "sha1": file_sha1(dest),
                                 "size": st.st_size, "mtime": int(st.st_mtime),
                                 "version": version, "original_name": dest.name})
            rec["files"] = order_files(rec["files"])  # before supplementary material
            has_pdf(rec)
            say(f"  saved {PAPERS_DIR}/{shown_path(folder, dest.name)}")
            self._caches()        # reads the arXiv version printed on the PDF
            self._order_copies()  # looks for annotations
            old = next((f for f in rec["files"] if f["sha1"] == replaces), None) if replaces else None
            if old is not None and has_annotations(old):
                notice(f"{old['name']} has annotations, so it stays beside the new PDF.")
            elif old is not None and old["sha1"] != file_sha1(dest):
                self.trash_file(rid, old["sha1"], old["folder"])
            self._rename(False)
            self._check_sources([rec])   # the names and numbers printed on the new PDF
            self.save()

    def _known(self, meta, but=None):
        """The library's entry of a paper, if any (without asking online).

        Parameters
        ----------
        meta : dict
            Its metadata, or only its identifiers.
        but : dict, optional
            An entry that does not count.
        """
        return next((r for r in self.records if r is not but and r.get("state") in ("ok", "missing")
                     and same_paper(r, meta)), None)

    def import_preview(self, text, known=None, titles=()):
        """Look up every link of a pasted reading list (nothing is saved).

        Parameters
        ----------
        text : str
            The reading list.
        known : dict, optional
            Address -> metadata of papers found in an earlier preview of the list (None if no
            paper has that number), which are not looked up again; for a line without a number,
            ``"title:" + line`` -> list of metadata.
        titles : sequence of str
            Headings that are the titles of papers after all.

        Returns
        -------
        dict
            ``items`` (one per paper, with metadata and the existing entry if any; ``failed``
            says why a look-up did not work, ``unknown`` that no paper has the number given),
            ``headings``, ``sections`` and ``unused`` (the lines that give nothing, each
            with the reason).
        """
        raw, unused = parse_reading_list(text, set(titles))
        lines = [u for u in unused if u["text"] in titles or (u["reason"] == NO_PAPER and may_be_title(u["text"]))]
        say(f"Found {len(raw)} paper(s){f' and {len(lines)} line(s) that may be titles' if lines else ''}; looking them up (arXiv asks for a few seconds "
            "between requests) ...")
        State.offline = State.offline_requested
        items = []
        for n, item in enumerate(raw, 1):
            ids, failed = ids_from_text(item["url"], item["text"]), ""
            try:
                ids = numbers_of_inspire(item["url"], ids) if item["url"] not in (known or {}) else ids
            except NetworkError as err:
                failed = plain_error(err)
                say(f"    ! {failed}")
            label = item["text"] or item["url"]
            say(f"  {n}/{len(raw)}: {label[:80]}")
            progress(n, len(raw) + len(lines), "papers")
            here = self._known(ids)
            if here:  # nothing to look up
                say(f"    already in the library as {here.get('key')}")
                items.append({**item, "meta": {k: here.get(k) for k in META_FIELDS}})
                continue
            meta = (known or {}).get(item["url"])
            if not failed and not meta and item["url"] not in (known or {}):
                try:
                    meta = fetch_metadata(ids, {})
                except NetworkError as err:
                    failed = plain_error(err)
                    say(f"    ! {failed}")
                    if not isinstance(err, (ServiceBusyError, RefusedError)):
                        State.offline = True  # no waiting for every other paper of the list
            if not meta and not failed and not item["text"] and not (ids.get("arxiv") or ids.get("doi")):
                unused.append({"text": item["url"], "reason": NO_NUMBER})
                continue
            if not meta and not failed:
                say("    not identified (it will be added from its title and link)")
            items.append({**item, "meta": meta, "failed": failed,
                          "unknown": bool(not meta and not failed and (ids.get("arxiv") or ids.get("doi")))})
        for n, line in enumerate(reversed(lines), len(raw) + 1):   # from the last: what has a paper under it is a heading
            progress(n, len(raw) + len(lines), "titles")
            if any(line["text"] in i["headings"] for i in items) and line["text"] not in titles:
                unused.remove(line)
                continue
            self._look_for_title(line, known or {}, items, unused)
        items.sort(key=lambda i: i.get("line") is not None)
        used = {h for i in items for h in [*i["headings"], i.get("section")]}   # also of papers found by title
        unused = [u for u in unused if u["text"] not in used]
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
            existing = self._known(meta) if meta else None
            item["existing"] = self._in_short(existing)
            for choice in item.get("choices") or []:
                choice["existing"] = self._in_short(self._known(choice["meta"]))
            index[ident] = item
            merged.append(item)
        headings = list(dict.fromkeys(h for it in merged for h in it["headings"]))
        sections = list(dict.fromkeys(it["section"] for it in merged if it["section"]))
        return {
            "items": merged, "unused": unused,
            "headings": [{"name": h, "tag": "" if h.lower() in NO_TAG_HEADINGS else self._topic(h), "slug": self._topic(h),
                          "kind": "topic"} for h in headings],
            "sections": [{"name": s, "status": STATUS_WORDS.get(s.lower(), "")} for s in sections],
        }

    @staticmethod
    def _in_short(rec):
        """An entry as the import preview shows it; None if there is none."""
        return {"id": rec["id"], "key": rec.get("key", ""), "tags": rec["tags"], "projects": rec["projects"]} if rec else None

    def _look_for_title(self, line, known, items, unused):
        """Look up a line of a reading list that has no number: into ``items`` if a paper has that title.

        Parameters
        ----------
        line : dict
            One of ``unused`` (see :func:`~litlib.reading_lists.parse_reading_list`).
        known : dict
            See :meth:`import_preview`.
        items, unused : list of dict
            Changed in place.
        """
        text = line["text"]
        say(f"  looking for “{text[:80]}”")
        metas = known.get("title:" + text)
        if "title:" + text not in known:
            try:
                hits = named_in(text)
                metas = [m for m in (fetch_metadata({"doi": h.get("doi") or "", "arxiv": h.get("arxiv") or ""}, {}) for h in hits if h.get("doi") or h.get("arxiv")) if m]
            except NetworkError as err:
                line.update(reason=f"could not be looked for: {plain_error(err)}", failed=True)
                say(f"    ! “{text[:60]}” {line['reason']}")
                return
            if hits and not metas:
                line["reason"] = A_BOOK if all(h.get("type") in BOOK_TYPES for h in hits) else NO_DOI
                return
        for m in metas or []:   # letters that the service has lost, as you typed them
            m["title"] = with_lost_letters(m["title"], [text])
        line["searched"] = True
        if not metas:
            line["reason"] = "no number in it, and no paper with this title was found: “+ Add paper” finds more, with a word of the title and an author"
            return
        unused.remove(line)
        choices = [{"meta": m, "url": f"https://doi.org/{m['doi']}" if m.get("doi") else f"https://arxiv.org/abs/{m['arxiv']}"} for m in metas]
        items.append({"text": text, "line": text, "section": line["section"], "headings": line["headings"], "failed": "", "unknown": False,
                      **choices[0], "choices": choices})

    def _topic(self, name):
        """The topic that a heading or keyword stands for: one that the library has, also with other accents, or a new one."""
        new = slug(name)
        known = {t for r in self.records for t in r.get("tags") or []}
        return new if new in known else next((t for t in sorted(known) if ascii_fold(t).lower() == ascii_fold(new)), new)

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
        new = []
        with self.lock:
            for item in items:
                if item.get("include", True):
                    item["projects"] = self.check_projects(list(item.get("projects", [])))
            for item in items:
                if not item.get("include", True):
                    continue
                meta = item.get("meta")
                rec = None
                if item.get("existing"):
                    rec = next((r for r in self.records if r["id"] == item["existing"]["id"]), None)
                if rec is None and meta:
                    rec = self._known(meta)
                if rec is None:
                    title = (title_hints(item.get("text", "")) or [item["url"]])[0]
                    rec = self._new_entry(meta, url=item["url"], title=title)
                    if not meta and item.get("failed"):  # the next scan looks it up
                        ids = ids_from_text(item["url"], item.get("text", ""))
                        rec.update({"arxiv": ids["arxiv"], "doi": ids["doi"]})
                    self.records.append(rec)
                    new.append(rec)
                    added += 1
                else:
                    updated += 1
                    self._wanted(rec, meta)
                rec["tags"] = clean_tags(rec["tags"] + list(item.get("tags", [])))
                rec["projects"] = clean_projects(rec["projects"] + list(item.get("projects", [])))
                if item.get("status") in STATUSES:
                    rec["reading_status"] = item["status"]
            self._finalise()
            self.save()
            self._check_new(new)
            self.save()
        say(f"Imported: {added} new, {updated} already in the library.")
        return {"added": added, "updated": updated}
