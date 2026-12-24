"""Where each PDF was last left in the reader: page, position and zoom; and when.

Kept in ``places.json`` next to ``library.json``, so it moves with the library to another
computer or browser. It has a file of its own because it changes whenever a paper is read.
"""
from __future__ import annotations

import json
import math
import threading
import time

from ..files import save_text
from ..settings import PLACES_NAME

_LOCK = threading.Lock()  # its own: a place can be saved while a rescan holds the library's


def clean_place(place):
    """Check a place sent by the reader.

    Parameters
    ----------
    place : dict
        ``page`` (from 1), ``top`` and ``left`` (PDF units) and ``scale`` (a number such as
        1.25, or a name such as ``"page-width"``); ``pages`` (how many the PDF has), if known.

    Returns
    -------
    dict or None
        The place with only these fields, or None if it makes no sense.
    """
    try:
        page = int(place["page"])
        out = {"page": page}
        for key in ("top", "left"):
            value = float(place.get(key) or 0)
            if not math.isfinite(value):
                return None
            out[key] = round(value)
        scale = str(place.get("scale") or "")
        if scale in ("auto", "page-actual", "page-fit", "page-width"):
            out["scale"] = scale
        elif scale and 0.1 <= float(scale) <= 25:
            out["scale"] = str(round(float(scale), 3))
        if int(place.get("pages") or 0) >= page:
            out["pages"] = int(place["pages"])
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
    return out if 1 <= page <= 100_000 else None


class PlacesMixin:
    """Part of :class:`Library`: the last page and zoom of each PDF."""

    def _read_places(self):
        """``{record id: {PDF fingerprint: place}}`` (empty if missing or damaged)."""
        try:
            data = json.loads((self.tools / PLACES_NAME).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return {k: v for k, v in data.items() if isinstance(v, dict)} if isinstance(data, dict) else {}

    def place(self, rid, pdf):
        """The place where a PDF was last left.

        Parameters
        ----------
        rid : str
            Record id.
        pdf : str
            The PDF's fingerprint (its own ID, which stays the same when annotations are saved).

        Returns
        -------
        dict or None
            See :func:`clean_place`.
        """
        with _LOCK:
            place = self._read_places().get(rid, {}).get(pdf)
        return clean_place(place) if isinstance(place, dict) else None

    def last_read(self):
        """When each paper was last open in the reader, and at which page.

        Returns
        -------
        dict
            Record id -> ``{"at": "2026-12-24 16:40", "page": 3, "pages": 12}``, of the PDF read last
            (``pages`` 0 if unknown; earlier versions noted only the day).
        """
        with _LOCK:
            places = self._read_places()
        out = {}
        for rid, pdfs in places.items():
            seen = [(p["at"], clean_place(p)) for p in pdfs.values() if isinstance(p, dict) and isinstance(p.get("at"), str)]
            seen = [(at, p) for at, p in seen if p]
            if seen:
                at, place = max(seen, key=lambda s: s[0])
                out[rid] = {"at": at, "page": place["page"], "pages": place.get("pages", 0)}
        return out

    def set_place(self, rid, pdf, place):
        """Remember where a PDF was left; places of papers no longer in the library go.

        Parameters
        ----------
        rid, pdf : str
            As for :meth:`place`.
        place : dict
            See :func:`clean_place`.

        Raises
        ------
        ValueError
            If the paper is unknown or the place makes no sense.
        """
        place = clean_place(place) if isinstance(place, dict) else None
        known = {rec.get("id") for rec in list(self.records)}
        if not place or rid not in known or not pdf or len(pdf) > 200:
            raise ValueError("not a place in a paper of this library")
        with _LOCK:
            places = {k: v for k, v in self._read_places().items() if k in known}
            new = {**place, "at": time.strftime("%Y-%m-%d %H:%M")}
            if places.setdefault(rid, {}).get(pdf) == new:
                return
            places[rid][pdf] = new
            save_text(self.tools / PLACES_NAME, json.dumps(places, indent=0, sort_keys=True))
