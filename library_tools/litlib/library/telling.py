"""What the app told you, or did by itself: kept, so that nothing passes unseen in the window behind the page."""
from __future__ import annotations

import datetime as _dt
import json

from ..bibtex import bibtex
from ..files import save_text
from ..selfcheck import misprinted
from ..suspicions import suspicions
from .repairs import faults

KEPT = 300        # warnings, and as many of the other messages
WARNING, DONE = ("!", "Note:"), ("~", "-")   # how the lines begin that are kept


class TellingMixin:
    """Part of :class:`Library`: messages, and what looks wrong in an entry by itself."""

    def heard(self, line):
        """Keep a line of the app's report, if it is a warning or something the app did by itself.

        Parameters
        ----------
        line : str
            As given to :func:`~litlib.settings.say`.
        """
        text = str(line).strip()
        start = text.partition(" ")[0]
        if start not in WARNING + DONE or self.dry:
            return
        text = text[len(start):].strip()
        with self._telling:
            told = self._told()
            if any(m["text"] == text for m in told["messages"][-60:] if m["at"][:10] == f"{_dt.date.today()}"):
                return   # said today already
            told["last"] += 1
            told["messages"].append({"id": told["last"], "at": f"{_dt.datetime.now():%Y-%m-%d %H:%M}", "text": text, "warn": start in WARNING})
            for warn in (True, False):
                for old in [m for m in told["messages"] if m["warn"] is warn][:-KEPT]:
                    told["messages"].remove(old)
            self._save_told()

    def _told(self):
        """The messages kept, read once from ``messages.json``."""
        if self._messages is None:
            try:
                told = json.loads(self.messages_path.read_text(encoding="utf-8"))
                self._messages = {"seen": int(told["seen"]), "last": int(told["last"]), "messages": [
                    {"id": int(m["id"]), "at": str(m["at"]), "text": str(m["text"]), "warn": bool(m["warn"])} for m in told["messages"]]}
            except (OSError, ValueError, KeyError, TypeError):   # none yet, or damaged: only a list of what was said
                self._messages = {"seen": 0, "last": 0, "messages": []}
        return self._messages

    def _save_told(self):
        try:
            save_text(self.messages_path, json.dumps(self._messages, ensure_ascii=False, indent=1))
        except OSError:
            pass   # the page has them until the app is closed

    def messages(self, seen=False):
        """What was told, the newest first.

        Parameters
        ----------
        seen : bool
            Note that you have looked at them.

        Returns
        -------
        dict
            ``messages`` (each ``at``, ``text``, ``warn`` and ``new``) and ``unseen``, how many warnings are new.
        """
        with self._telling:
            told = self._told()
            out = [{**m, "new": m["id"] > told["seen"]} for m in reversed(told["messages"])]
            if seen and told["seen"] != told["last"]:
                told["seen"] = told["last"]
                self._save_told()
        return {"messages": out, "unseen": sum(m["new"] and m["warn"] for m in out)}

    def looks_wrong(self, rec):
        """What looks wrong in an entry without another source to compare with: see :mod:`litlib.suspicions` and
        :mod:`litlib.selfcheck`.

        Parameters
        ----------
        rec : dict
            Library record.

        Returns
        -------
        list of str
        """
        if rec.get("state") != "ok" or rec.get("not_paper"):
            return []
        typed = rec.get("locked")
        out = [] if typed or rec.get("imported") else [*(rec.get("altered") or []), *faults(rec)]
        entry = bibtex(rec) if rec.get("key") else ""
        if entry and entry not in self._misprints:   # the page is made at every change
            self._misprints[entry] = misprinted(entry, rec)
        return list(dict.fromkeys([*out, *suspicions(rec), *self._misprints.get(entry, [])]))
