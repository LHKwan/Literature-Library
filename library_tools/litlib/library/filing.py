"""Moving a PDF into a project's folder from the app."""
from __future__ import annotations

from ..files import free_path
from ..settings import PAPERS_DIR, say
from .attachments import order_files
from .projects import check_folder_name


class FilingMixin:
    """Part of :class:`Library`: moving a PDF into a project's folder."""

    def move_to_project(self, rid, sha1, folder, project):
        """Move one PDF of a paper into ``papers/<project>/``.

        Parameters
        ----------
        rid : str
            Record id.
        sha1, folder : str
            Which file.
        project : str
            The project; its folder is made if there is none.

        Returns
        -------
        str
            Where the PDF is now, under ``papers/``.

        Raises
        ------
        ValueError
            For a name a folder cannot have, or a PDF that is no longer there.
        """
        project = check_folder_name(project)
        with self.lock:
            rec = self.find(rid)
            f = self._find_file(rec, sha1, folder)
            # an existing folder that differs only in capitals is the same one on Windows and macOS
            project = next((d for d in self.folders() if d.lower() == project.lower()), project)
            if f["folder"].lower() == project.lower():   # there already
                return f"{f['folder']}/{f['name']}"
            target_dir = self.papers / project
            target_dir.mkdir(parents=True, exist_ok=True)
            target = free_path(target_dir, f["name"])
            (self.papers / folder / f["name"]).rename(target)
            if rec.get("keep_both"):
                rec["keep_both"] = sorted(f"{sha1}:{project}" if x == f"{sha1}:{folder}" else x
                                          for x in rec["keep_both"])
            if f.get("app_name") == f["name"]:
                f["app_name"] = target.name
            f["folder"], f["name"] = project, target.name
            rec["files"] = order_files(rec["files"])
            rec["projects"] = [x for x in rec.get("projects", []) if x.lower() != project.lower()]
            say(f"  moved {target.name} into {PAPERS_DIR}/{project}/")
            self._rename(False)
            self.save()
            return f"{f['folder']}/{f['name']}"
