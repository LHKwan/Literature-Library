"""The program's version, shown at the bottom of Settings."""
from __future__ import annotations

import re

from .settings import PROGRAM_DIR

VERSION = "2026.12.23"  # the day of the last change; set it anew in every pull request


def commit():
    """The commit the program's folder is at, when it is a clone of the repository.

    Read from the ``.git`` folder, so Git itself is not needed.

    Returns
    -------
    str
        The first seven characters, or "" outside a clone.
    """
    git = PROGRAM_DIR.parent / ".git"
    try:
        head = (git / "HEAD").read_text(encoding="utf-8").strip()
        if head.startswith("ref: "):
            ref = head[5:]
            if (git / ref).is_file():
                head = (git / ref).read_text(encoding="utf-8").strip()
            else:
                packed = (git / "packed-refs").read_text(encoding="utf-8")
                head = next((line.split()[0] for line in packed.splitlines() if line.endswith(" " + ref)), "")
    except OSError:
        return ""
    return head[:7] if re.fullmatch(r"[0-9a-f]{40,64}", head) else ""


def program_version():
    """Version and, in a clone, commit: ``"2026.12.23 (9fc4d74)"``."""
    sha = commit()
    return VERSION + (f" ({sha})" if sha else "")
