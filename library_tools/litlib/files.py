"""Small helpers for files: a free name, a file held by another program, safe writing."""
from __future__ import annotations

import os
import time
import unicodedata
from pathlib import Path

from .settings import ConflictError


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


def same_file(path):
    """A check, to be made later, that no other program has written a file since now.

    Parameters
    ----------
    path : Path
        The file; it may not exist yet.

    Returns
    -------
    callable
        Without arguments; True while the file has the same time and size (or is still missing).
    """
    def state():
        try:
            st = os.stat(path)
        except OSError:
            return None
        return st.st_mtime_ns, st.st_size
    before = state()
    return lambda: state() == before


def put_in_place(tmp, path, unchanged=None, tries=6):
    """Replace a file by a new version of it, waiting while another program holds it.

    Parameters
    ----------
    tmp, path : Path
        The new version (removed if this fails), and the file.
    unchanged : callable, optional
        Asked before each try: when it answers False, the other program has saved the file
        meanwhile, and that is never written over.
    tries : int
        How often to try (see :func:`patiently`).

    Raises
    ------
    ConflictError
        If another program changed the file.
    PermissionError
        If the file is still held at the last try.
    """
    def replace():
        if unchanged is not None and not unchanged():
            raise ConflictError("The file was changed in another program at the same moment, so nothing was "
                                "saved. Try again.")
        os.replace(tmp, path)
    try:
        patiently(replace, tries=tries)
    except (OSError, ConflictError):
        Path(tmp).unlink(missing_ok=True)
        raise


def save_text(path, text, tries=6, unchanged=None, newline="\n"):
    """Write a text file atomically (temporary file, then replace).

    Parameters
    ----------
    path : Path
        Destination.
    text : str
        Content.
    tries : int
        How often to try while another program holds the file (see :func:`patiently`).
    unchanged : callable, optional
        See :func:`put_in_place`; for files that people edit in other programs too.
    newline : str
        How lines end in the file.

    Returns
    -------
    os.stat_result
        Size and time of the file as written here, also if another program changes it right after.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline=newline) as fh:
        fh.write(text)
    written = os.stat(tmp)
    put_in_place(tmp, path, unchanged, tries)  # OneDrive or an editor may hold the file for a moment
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


def one_spelling(name):
    """A name with each accented letter as one letter: the same however it was written."""
    return unicodedata.normalize("NFC", str(name))


def usual_name(folder, name, rename=False):
    """The name of a file or folder with each accented letter written as one letter.

    "é" can be written as one letter or as "e" with an accent after it. Macs write many names the
    second way, and also find a file by the other spelling; Windows and Linux take the two for
    different names. So one spelling is used everywhere.

    Parameters
    ----------
    folder : Path
        Where it is.
    name : str
        Its name on the disk.
    rename : bool
        Give it that name on the disk, where the disk tells the two apart.

    Returns
    -------
    str
        The usual spelling, or ``name`` if the file cannot be found by that.
    """
    usual = one_spelling(name)
    if usual == name:
        return name
    old, new = os.path.join(folder, name), os.path.join(folder, usual)
    try:
        if not os.path.lexists(new):
            if not rename:
                return name
            os.rename(old, new)
            print(f"  renamed (accents written as one letter, as Windows and Linux do): {usual}")
        return usual if rename and not os.path.lexists(old) or os.path.samefile(old, new) else name
    except OSError:   # open in another program, or no permission
        return name


def shown_path(folder, name):
    """A PDF's place in ``papers/`` as text: ``project/name.pdf``, or ``name.pdf`` for ``papers/`` itself."""
    return f"{folder}/{name}" if folder else name
