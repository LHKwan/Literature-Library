"""Renaming a project: its folder in ``papers/`` and its tag on papers."""
from __future__ import annotations

import os
import re
import time

from ..settings import PAPERS_DIR, say
from ..text import clean_projects, clean_ws

_RESERVED = re.compile(r"(?:con|prn|aux|nul|com\d|lpt\d)(?:\.|$)", re.I)  # not allowed by Windows


def check_folder_name(name):
    """Check that a name can be a folder's on every system.

    Parameters
    ----------
    name : str
        The name.

    Returns
    -------
    str
        The name, without white space around it.

    Raises
    ------
    ValueError
        If a folder cannot have this name.
    """
    name = clean_ws(str(name or ""))
    if not name:
        raise ValueError("Type a name for the project.")
    if re.search(r'[\\/:*?"<>|,]', name):
        raise ValueError('A project is also a folder, so its name cannot contain \\ / : * ? " < > | '
                         "or a comma.")
    if name.startswith(".") or name.endswith(".") or _RESERVED.match(name) or len(name) > 100:
        raise ValueError(f"A folder cannot be called {name}: choose another name.")
    return name


class ProjectsMixin:
    """Part of :class:`Library`: projects."""

    def check_projects(self, names):
        """Tidy a list of project names, and check the new ones (see :func:`check_folder_name`).

        Parameters
        ----------
        names : list of str or str
            Names (a comma-separated string is accepted). Projects the library has already
            are not checked.

        Returns
        -------
        list of str
            Cleaned names.
        """
        names = clean_projects(names)
        known = {f.split("/")[0] for f in self.folders()}
        for rec in self.records:
            known.update(rec.get("projects", []))
        return [name if name in known else check_folder_name(name) for name in names]

    def rename_project(self, old, new):
        """Rename a project: its folder, the project tag of papers stored elsewhere, its colour.

        Parameters
        ----------
        old : str
            Its present name.
        new : str
            The new one.

        Returns
        -------
        str
            The new name.

        Raises
        ------
        ValueError
            For a name a folder cannot have, the name of another project, or a folder that
            cannot be renamed now; nothing is changed then.
        """
        old, new = str(old or ""), check_folder_name(new)
        with self.lock:
            known = {f.split("/")[0] for f in self.folders()}
            on_disk = old in known
            for rec in self.records:
                known.update(rec.get("projects", []))
                known.update(f["folder"].split("/")[0] for f in rec["files"] if f["folder"])
            if not old or old not in known:
                raise ValueError(f"There is no project called {old}.")
            if new == old:
                return new
            if any(name.lower() == new.lower() and name != old for name in known):
                raise ValueError(f"There is already a project called {new}.")
            if on_disk:
                self._move_folder(old, new)

            def moved(folder):
                return new + folder[len(old):] if folder == old or folder.startswith(old + "/") else folder

            for rec in self.records:
                for f in rec["files"] + rec.get("removed_files", []):
                    f["folder"] = moved(f.get("folder", ""))
                if rec.get("keep_both"):
                    rec["keep_both"] = sorted(f"{sha1}:{moved(folder)}" for sha1, _, folder in
                                              (k.partition(":") for k in rec["keep_both"]))
                if old in rec.get("projects", []):
                    rec["projects"] = clean_projects(new if p == old else p for p in rec["projects"])
            for t in self.db["trash"]:
                t["folder"] = moved(t.get("folder", ""))
            colors = self.db.get("colors") or {}
            if f"project:{old}" in colors:
                colors[f"project:{new}"] = colors.pop(f"project:{old}")
            self.save()
            say(f"  project {old} is now called {new}")
            return new

    def _move_folder(self, old, new):
        """Rename a folder of ``papers/`` (retries while a program holds a file in it)."""
        for attempt in range(4):
            try:
                os.rename(self.papers / old, self.papers / new)
                return
            except PermissionError:
                if attempt == 3:
                    raise ValueError(f"The folder {PAPERS_DIR}/{old} cannot be renamed now: a PDF in it is "
                                     "open in another program. Close it and try again.") from None
                time.sleep(0.5)
            except OSError as err:
                raise ValueError(f"The folder {PAPERS_DIR}/{old} could not be renamed: "
                                 f"{err.strerror or err}.") from None
