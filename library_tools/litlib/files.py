"""Small helpers for files: a free name, a file held by another program, safe writing."""
from __future__ import annotations

import os
import time


def patiently(func, *args, tries=6):
    """Call a file operation, again every half second while another program holds the file.

    Parameters
    ----------
    func : callable
        E.g. ``os.replace``.
    *args
        Its arguments.
    tries : int
        How often to try.

    Raises
    ------
    PermissionError
        If the file is still held at the last try.
    """
    for left in range(tries - 1, -1, -1):
        try:
            return func(*args)
        except PermissionError:
            if not left:
                raise
            time.sleep(0.5)


def save_text(path, text, tries=6):
    """Write a text file atomically (temporary file, then replace).

    Parameters
    ----------
    path : Path
        Destination.
    text : str
        Content.
    tries : int
        How often to try while another program holds the file (see :func:`patiently`).

    Returns
    -------
    os.stat_result
        Size and time of the file as written here, also if another program changes it right after.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    written = os.stat(tmp)
    try:
        patiently(os.replace, tmp, path, tries=tries)  # OneDrive or an editor may hold the file for a moment
    except OSError:
        tmp.unlink(missing_ok=True)
        raise
    return written


def free_path(folder, name, ending=".pdf"):
    """A path in ``folder`` that no file has yet.

    Parameters
    ----------
    folder : Path
        The folder.
    name : str
        The name wanted.
    ending : str
        Ending of the numbered names.

    Returns
    -------
    Path
        ``folder/name`` if that is free, else ``name_2``, ``name_3``, ... with ``ending``.
    """
    path, n = folder / name, 2
    stem = path.stem
    while path.exists():
        path, n = folder / f"{stem}_{n}{ending}", n + 1
    return path


def shown_path(folder, name):
    """A PDF's place in ``papers/`` as text: ``project/name.pdf``, or ``name.pdf`` for ``papers/`` itself."""
    return f"{folder}/{name}" if folder else name
