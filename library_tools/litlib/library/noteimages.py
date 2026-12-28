"""Images in the notes: files in ``notes/images``, linked from the Markdown text."""
from __future__ import annotations

import hashlib
import os
import re

from ..files import one_spelling
from ..settings import NOTES_DIR

IMAGES_DIR = "images"          # inside the notes folder, so links work in any Markdown editor
MAX_IMAGE_BYTES = 30_000_000
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
               ".gif": "image/gif", ".webp": "image/webp"}


def image_suffix(data):
    """The file type of an image, read from its first bytes.

    Parameters
    ----------
    data : bytes
        The file's content.

    Returns
    -------
    str
        ``.png``, ``.jpg``, ``.gif`` or ``.webp``; "" for anything else.
    """
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return ".gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return ""


class NoteImagesMixin:
    """Part of :class:`Library`: images in the notes."""

    def save_note_image(self, rid, data):
        """Keep an image for a paper's notes as a file of its own.

        The name ends with a piece of the content's hash: the same image is kept once, and
        no image ever replaces another. Files keep their names when the paper's key
        changes, so links in the notes stay valid.

        Parameters
        ----------
        rid : str
            Record id.
        data : bytes
            The image (PNG, JPEG, GIF or WebP).

        Returns
        -------
        str
            Its path relative to the notes folder, as linked in the notes.

        Raises
        ------
        ValueError
            If the data is no such image, or is too large.
        """
        suffix = image_suffix(data)
        if not suffix:
            raise ValueError("This is not an image the notes can show (PNG, JPEG, GIF or WebP).")
        if len(data) > MAX_IMAGE_BYTES:
            raise ValueError(f"This image is too large (over {MAX_IMAGE_BYTES // 1_000_000} MB).")
        with self.lock:
            key = re.sub(r"[^A-Za-z0-9-]+", "", self.find(rid).get("key") or "") or "note"
            name = f"{key}-{hashlib.sha1(data).hexdigest()[:10]}{suffix}"
            path = self.notes_dir / IMAGES_DIR / name
            if not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                tmp = path.with_name(name + ".tmp")
                tmp.write_bytes(data)
                os.replace(tmp, path)
            return f"{IMAGES_DIR}/{name}"

    def note_image(self, rel):
        """An image file in the notes folder, for the page.

        Parameters
        ----------
        rel : str
            Path relative to the library folder, e.g. ``notes/images/Wurtz2020-1a2b3c4d5e.png``.

        Returns
        -------
        tuple of (Path, str) or None
            The file and its content type; None for anything that is not an image inside
            the notes folder.
        """
        if not rel.startswith(NOTES_DIR + "/"):
            return None
        try:
            target, base = (self.root / rel).resolve(), self.notes_dir.resolve()
            if target.is_relative_to(base) and not target.is_file():   # Obsidian names it without its folder
                target = next((p.resolve() for p in sorted(base.rglob("*")) if one_spelling(p.name) == one_spelling(target.name)), target)
            inside = target.is_relative_to(base) and target.is_file()
        except (OSError, ValueError):
            return None
        ctype = IMAGE_TYPES.get(target.suffix.lower())
        return (target, ctype) if inside and ctype else None
