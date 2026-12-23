"""Which version of a paper each PDF is: the arXiv version printed on it, and whether arXiv
has a newer one or the paper has been published since.

arXiv stamps "arXiv:2004.09812v2 [quant-ph] 12 Jun 2020" in the margin of a PDF's first
page; that number is kept with the file (``arxiv_v``). The newest version on arXiv
(``arxiv_latest``) and whether the paper is published come with the paper's metadata,
which the app fetches again every ``RECHECK_DAYS`` for papers whose PDF is an arXiv
version (see ``ScanMixin._retry``).
"""
from __future__ import annotations

import datetime as _dt

from ..cleanup import OVERLAY_DOI_PREFIXES, doi_starts
from ..metadata import arxiv_entries
from ..pdfs import arxiv_version
from ..settings import RECHECK_DAYS, NetworkError, State, say, today
from .attachments import is_attachment

BATCH = 50   # arXiv IDs per request to the arXiv API


class VersionMixin:
    """Part of :class:`Library`: the arXiv version of each PDF, and newer versions."""

    def _file_versions(self):
        """Read the arXiv version of PDFs not yet looked at (from the cached text).

        Returns
        -------
        bool
            Whether any file was given its version.
        """
        changed = False
        for rec in self.records:
            for f in rec["files"]:
                if f.get("version") != "arxiv" or "arxiv_v" in f or is_attachment(f):
                    continue
                text = ""
                # the stamp is in page 1's margin, which text extraction often puts after the page
                for path in (self.text_dir / f"{f['sha1']}.txt", self.head_dir / f"{f['sha1']}.txt"):
                    if path.exists():
                        text = path.read_text(encoding="utf-8", errors="replace")[:20000]
                        break
                else:
                    continue  # no text yet: try again once it is cached
                f["arxiv_v"] = arxiv_version(text, rec.get("arxiv", ""))
                changed = True
        return changed

    def _check_versions(self):
        """Ask arXiv for the newest version of every published paper whose PDF here is an
        arXiv version, every ``RECHECK_DAYS`` (many papers per request).

        Preprints are not asked here: their metadata, newest version included, is fetched
        again when they are checked for a published version.
        """
        if State.offline:
            return
        now = _dt.date.today()

        def due(rec):
            try:
                last = _dt.date.fromisoformat(rec.get("versions_checked") or "2000-01-01")
            except ValueError:
                last = _dt.date(2000, 1, 1)
            return (rec.get("state") == "ok" and rec.get("published") and rec.get("arxiv")
                    and any(f.get("version") == "arxiv" and not is_attachment(f) for f in rec["files"])
                    and (now - last).days >= RECHECK_DAYS)

        todo = [r for r in self.records if due(r)]
        if not todo:
            return
        say(f"  checking arXiv for newer versions of {len(todo)} paper(s) ...")
        for start in range(0, len(todo), BATCH):
            chunk = todo[start:start + BATCH]
            try:
                asked = {"id_list": ",".join(r["arxiv"] for r in chunk), "max_results": len(chunk)}
                with self.unlocked():
                    found = {e["arxiv"].lower(): e for e in arxiv_entries(asked, patient=False)}
            except NetworkError as err:
                say(f"  ! arXiv could not be reached ({err}); checking again next time")
                return
            for rec in chunk:
                entry = found.get(rec["arxiv"].lower())
                if entry and entry.get("arxiv_version"):
                    was = self.version_info(rec)["newer"]
                    rec["arxiv_latest"] = entry["arxiv_version"]
                    if self.version_info(rec)["newer"] and not was:
                        say(f"  ~ {rec.get('key')}: arXiv has v{rec['arxiv_latest']}")
                rec["versions_checked"] = today()

    @staticmethod
    def version_info(rec):
        """How up to date a paper's PDFs are.

        Parameters
        ----------
        rec : dict
            Library record.

        Returns
        -------
        dict
            ``have``: the newest arXiv version among its own PDFs (0 if unknown or none);
            ``latest``: the newest version on arXiv (0 if unknown); ``newer``: arXiv has a
            newer version than every PDF here (and none of them is the published one);
            ``arxiv_only``: the paper is published but every PDF here is an arXiv version
            (not said of journals such as Quantum that publish the newest arXiv version).
        """
        own = [f for f in rec.get("files", []) if not is_attachment(f)]
        arxiv = [f for f in own if f.get("version") == "arxiv"]
        have = max((f.get("arxiv_v") or 0 for f in arxiv), default=0)
        latest = rec.get("arxiv_latest") or 0
        published_pdf = any(f.get("version") == "published" for f in own)
        # arXiv overlay journals (Quantum) publish the arXiv PDF itself
        overlay = doi_starts(rec.get("doi"), OVERLAY_DOI_PREFIXES) and (not latest or have >= latest)
        return {"have": have, "latest": latest,
                "newer": bool(have and latest > have and not published_pdf),
                "arxiv_only": bool(rec.get("published") and arxiv and len(arxiv) == len(own)
                                   and not overlay)}
