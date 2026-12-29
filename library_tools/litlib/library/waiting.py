"""What a service did not answer for: papers to be added, and checks of papers that are here. Kept, and tried again."""
from __future__ import annotations

from ..messages import plain_error
from ..metadata import plain_reason
from ..settings import NetworkError, RefusedError, ServiceBusyError, State, notice, progress, say, today

def _why(err):
    return plain_reason(err) if getattr(err, "host", "") or ":" in str(err) else plain_error(err).rstrip(".")


GIVE_UP = 2   # busy answers in one round, before the rest waits for the next one


class WaitingMixin:
    """Part of :class:`Library`: the papers that wait to be added.

    They are kept in ``library.json`` (``waiting``) with the choices of the Add dialog. The open page
    asks for :meth:`catch_up` from time to time.
    """

    def waiting(self):
        """What waits, for the page.

        Returns
        -------
        list of dict
            ``text`` as typed, ``why`` and ``since``.
        """
        return [{k: str(w.get(k) or "") for k in ("text", "why", "since")} for w in self.db.get("waiting") or []]

    def add_or_wait(self, text, **choices):
        """:meth:`~litlib.library.adding.AddMixin.add`, but a paper that no service answers for is kept and added later.

        Parameters
        ----------
        text : str
            Link, arXiv ID, DOI or title.
        **choices
            See :meth:`~litlib.library.adding.AddMixin.add`.

        Returns
        -------
        str or dict
            As ``add``, or ``{"waiting": text}``.
        """
        try:
            return self.add(text, **choices)
        except RefusedError:
            raise   # asking again gives the same answer
        except NetworkError as err:
            if not self._has_number(text):   # a title: you pick from what is found
                raise
            with self.lock:
                kept = {"text": text, **{k: v for k, v in choices.items() if k != "ask"}, "why": _why(err), "since": today()}
                self.db["waiting"] = [w for w in self.db.get("waiting") or [] if w.get("text") != text] + [kept]
                self.save()
            notice(f"{text} is not added yet: {_why(err)}. The app keeps it and adds it by itself when it gets an answer.")
            return {"waiting": text}

    def keep_unfinished(self, asked):
        """Keep the papers whose looking up is broken off, as the app is stopped: they are added at the next start.

        Parameters
        ----------
        asked : list of tuple
            ``(text, choices)`` of each, as for :meth:`add_or_wait`.
        """
        asked = [(text, choices) for text, choices in asked if self._has_number(text)]
        if asked and self.lock.acquire(timeout=5):
            try:
                texts = [text for text, _ in asked]
                self.db["waiting"] = [w for w in self.db.get("waiting") or [] if w.get("text") not in texts] + [
                    {"text": text, **{k: v for k, v in choices.items() if k != "ask"}, "why": "the app was stopped meanwhile", "since": today()}
                    for text, choices in asked]
                self.save()
                say(f"~ {', '.join(texts)}: not added yet, kept for the next start")
            finally:
                self.lock.release()

    def add_waiting(self):
        """Try to add the papers that wait.

        Returns
        -------
        dict
            ``added``: keys of the papers added; ``left``: how many still wait.
        """
        added, busy = [], 0
        items = list(self.db.get("waiting") or [])
        for n, item in enumerate(items, 1):
            progress(n, len(items), "waiting papers")
            choices = {k: v for k, v in item.items() if k in ("folder", "pdf", "tags", "projects", "status", "arxiv")}
            why = ""
            try:
                key = self.add(item["text"], **choices)
                added.append(key)
                say(f"~ Added {key}, which waited since {item.get('since')} ({item['text']})")
            except NetworkError as err:
                why, busy = _why(err), busy + 1
                if not isinstance(err, ServiceBusyError):
                    busy = GIVE_UP   # no network: the others would wait for nothing
            except Exception as err:   # it can never be added: said, instead of tried for ever
                notice(f"{item['text']} waited to be added, but it could not be: {plain_error(err)}")
            with self.lock:
                left = [w for w in self.db.get("waiting") or [] if w != item]
                if why and len(left) < len(self.db.get("waiting") or []):   # not taken off the list meanwhile
                    left.append({**item, "why": why})   # behind the others
                self.db["waiting"] = left
                self.save()
            if busy >= GIVE_UP:
                break
        return {"added": added, "left": len(self.db.get("waiting") or [])}

    def unfinished(self):
        """How many papers a service has not answered for yet: their title, their other record, errata, or where a preprint appeared."""
        return 0 if State.offline_requested else sum(1 for r in self.records if (r.get("again") and r.get("state") == "unidentified") or r.get("state") == "ok" and (
            (not r.get("locked") and (r.get("partial") or r.get("imported"))) or (r.get("doi") and not r.get("notices_on")) or self._venue_unasked(r)))

    def catch_up(self):
        """Add the papers that wait, and ask again for what no service answered.

        Returns
        -------
        dict
            As :meth:`add_waiting`, and ``unfinished``.
        """
        out = self.add_waiting()
        if self.unfinished():
            with self.lock:
                State.offline = State.offline_requested
                half = [r["id"] for r in self.records if r.get("partial") or r.get("imported") or r.get("again")]
                if half:
                    self._retry(False)
                    self._look_up_imported()
                    self._finalise()
                if any(not (r.get("partial") or r.get("imported") or r.get("again")) for r in self.records if r["id"] in half):
                    self._rename(False)   # a year that changed, say
                    self._caches()
                    self._order_copies()
                self._check_new()
                self.save()
        return {**out, "unfinished": self.unfinished()}

    def stop_waiting(self, text):
        """Take a paper off the list of those that wait.

        Parameters
        ----------
        text : str
            As typed.
        """
        with self.lock:
            self.db["waiting"] = [w for w in self.db.get("waiting") or [] if w.get("text") != text]
            self.save()
