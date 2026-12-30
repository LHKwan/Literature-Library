"""The app: a local web server for the library page, the reader and the API."""
from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import socketserver
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import access, aiconfig
from .ask import MAX_COPY_CHARS, AskError, ask, copy_pages, copy_prompt
from .library.elsewhere import DETAILS
from .messages import plain_error
from .settings import (
    PAPERS_DIR,
    MATHJAX_DIR,
    PAGE_TIMEOUT,
    PDFJS_DIR,
    PORT,
    PROGRAM_DIR,
    QUIT_GRACE,
    READER_SCRIPTS,
    READER_TEMPLATE,
    BusyError,
    ConflictError,
    NetworkError,
    START_HINT,
    _job_local,
    listeners,
    say,
)


START_WAIT = float(os.environ.get("LITLIB_START_WAIT") or 5)


class Jobs:
    """Long tasks run one at a time in the background, with a log the page can show."""

    def __init__(self):
        self.jobs = {}
        self.lock = threading.Lock()
        self.current = None   # id of the task that is running, if any
        self.before = None    # called before a task that may change the library
        self.waiting = []     # ids of the tasks that run after it, in order
        self.calls = {}       # id -> (function, args, kwargs) of tasks not finished

    def busy(self):
        """What the app is doing (the label of the running task), or ``""``."""
        with self.lock:
            return self.jobs[self.current]["label"] if self.current else ""

    def running(self):
        """The running task (``id``, ``label``...), or an empty dict."""
        with self.lock:
            return self.jobs[self.current] if self.current else {}

    def asked(self, fn):
        """What a function was asked for in the tasks that are not finished: ``(first argument, keywords)`` of each."""
        with self.lock:
            return [(args[0], kwargs) for f, args, kwargs in self.calls.values() if f == fn]

    def start(self, label, fn, *args, **kwargs):
        """Run ``fn(*args, **kwargs)`` in a thread, unless another task is running.

        Parameters
        ----------
        label : str
            Description shown in the page.
        fn : callable
            The task.

        Returns
        -------
        str
            Job id.

        Raises
        ------
        BusyError
            If another task is still running.
        """
        return self._add(False, label, fn, args, kwargs)

    def enqueue(self, label, fn, *args, **kwargs):
        """Like :meth:`start`, but wait for the tasks before it instead of refusing.

        Raises
        ------
        BusyError
            If the very same task is already running or waiting (a second click).
        """
        return self._add(True, label, fn, args, kwargs)

    def beside(self, label, fn, *args, **kwargs):
        """Run a short task that changes nothing (a search) at once, beside the one that is running.

        Returns
        -------
        str
            Job id.
        """
        with self.lock:
            jid = self._entry(label, "running", fn, args, kwargs)
        threading.Thread(target=self._run, args=(jid,), daemon=True).start()
        return jid

    def _entry(self, label, state, fn, args, kwargs):
        """Note a new task (with the lock held)."""
        jid = secrets.token_hex(4)
        self.jobs[jid] = {"id": jid, "label": label, "state": state, "log": [],
                          "result": None, "error": "", "again": True, "progress": None, "notice": ""}
        self.calls[jid] = (fn, args, kwargs)
        return jid

    def enqueue_once_more(self, label, fn, *args, **kwargs):
        """Like :meth:`enqueue`, for a task that has to run again after the same one that is running now, which
        began before something was added. One that still waits will do."""
        with self.lock:
            waits = next((j for j in self.waiting if self.calls[j] == (fn, args, kwargs)), None)
        return waits or self._add(True, label, fn, args, kwargs, again=True)

    def _add(self, wait, label, fn, args, kwargs, again=False):
        with self.lock:
            if self.current and not wait:
                raise BusyError(f"busy with: {self.jobs[self.current]['label']}")
            if not again and (fn, args, kwargs) in self.calls.values():
                raise BusyError(f"already doing this: {label}")
            jid = self._entry(label, "waiting", fn, args, kwargs)
            self.waiting.append(jid)
            if not self.current:
                self._next()
        return jid

    def _next(self):
        """Start the first waiting task, if any (with the lock held)."""
        self.current = self.waiting.pop(0) if self.waiting else None
        if self.current:
            self.jobs[self.current]["state"] = "running"
            threading.Thread(target=self._run, args=(self.current,), daemon=True).start()

    def _run(self, jid):
        job, (fn, args, kwargs), state = self.jobs[jid], self.calls[jid], "done"
        _job_local.log = job["log"]
        _job_local.job = job
        try:
            if self.before and jid == self.current:
                self.before()
            job["result"] = fn(*args, **kwargs)
        except Exception as err:  # reported to the page
            job["error"] = plain_error(err)
            job["again"] = not isinstance(err, ValueError)   # what was asked for cannot be done
            state = "error"
            say(f"  ! {job['error']}")
            if not isinstance(err, (ValueError, NetworkError)):  # those are reasons meant for the user
                traceback.print_exc()
        finally:
            _job_local.log = _job_local.job = None
            with self.lock:
                job["state"] = state
                del self.calls[jid]
                if jid == self.current:
                    self._next()


class AppServer(ThreadingHTTPServer):
    """HTTP server for one library, reachable only from this computer.

    Open pages report every few seconds that they are alive and say goodbye when they
    are closed; once the last page has closed (and no task is running), the app stops.
    """

    daemon_threads = True
    # Connections that may wait to be accepted. Python's 5 is fewer than a page opens at once: on
    # a busy computer Windows then refuses one, and part of the reader fails to load.
    request_queue_size = 64

    def __init__(self, port, lib):
        super().__init__(("127.0.0.1", port), AppHandler)
        self.lib = lib
        self.token = secrets.token_urlsafe(24)
        self.access = access.Access(self.server_address[1])
        self.jobs = Jobs()
        self.jobs.before = lambda: self.lib.follow()
        self.pages = {}          # page id -> time it was last heard from
        self.closed_at = None    # when a page last said goodbye
        self.pages_lock = threading.Lock()

    def server_bind(self):
        """Bind without the reverse DNS lookup of ``HTTPServer.server_bind``.

        ``socket.getfqdn`` can take half a minute on some Macs, and the name is not used.
        """
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def page_alive(self, page):
        """Note that a page is open."""
        with self.pages_lock:
            self.pages[page] = time.monotonic()

    def page_closed(self, page):
        """Note that a page was closed (or reloaded)."""
        with self.pages_lock:
            self.pages.pop(page, None)
            self.closed_at = time.monotonic()

    def look_outside(self):
        """Go on with a library.json that was changed outside the app, unless a task is running, which
        works on the entries of before (see :mod:`litlib.library.elsewhere`)."""
        lib = self.lib
        if self.jobs.busy() or not lib.changed_elsewhere() or not lib.lock.acquire(timeout=1):
            return
        try:
            if not self.jobs.busy():
                lib.follow()
        finally:
            lib.lock.release()

    def watch_pages(self):
        """Stop the app once no page has been open for a while (runs in its own thread)."""
        while True:
            time.sleep(2)
            with self.pages_lock:
                if self.closed_at is None:
                    continue
                now = time.monotonic()
                if any(now - t < PAGE_TIMEOUT for t in self.pages.values()):
                    self.closed_at = None  # another page is still open
                    continue
                if now - self.closed_at < QUIT_GRACE:
                    continue
            if self.jobs.busy():
                continue  # finish the task first
            say("\nThe library page was closed, so the app has stopped.")
            self.shutdown()
            return

    def handle_error(self, request, client_address):
        """Ignore browsers closing a connection early (e.g. a cancelled PDF download)."""
        err = sys.exc_info()[1]
        if isinstance(err, (ConnectionError, TimeoutError)):
            return
        super().handle_error(request, client_address)


class AppHandler(BaseHTTPRequestHandler):
    """Requests from the library page."""

    server_version = "LiteratureLibrary/2.0"

    def log_message(self, fmt, *args):  # keep the console quiet
        pass

    def _host_ok(self):
        port = self.server.server_address[1]
        return (self.headers.get("Host") or "").lower() in (f"127.0.0.1:{port}",
                                                            f"localhost:{port}")

    def _let_in(self, url):
        """Whether the request comes from the person who started the app; answers it if not.

        The link with the secret gives the browser its cookie and leads to the plain address, so
        that the secret stays out of bookmarks and the address bar.
        """
        gate = self.server.access
        key = self._query(url).get("key", "") if url.path == "/" else ""
        if key and gate.right(key):
            self._redirect("/", ("Set-Cookie", gate.set_cookie()))
            return False
        if gate.allows(self.headers.get("Cookie")):
            return True
        self._send(403, access.refused_page(START_HINT).encode("utf-8"), "text/html; charset=utf-8")
        return False

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _redirect(self, to, *headers):
        """Send the browser to another address, with more ``(name, value)`` headers if given."""
        self.send_response(302)
        for header in (("Location", to), *headers, ("Cache-Control", "no-store"), ("Content-Length", "0")):
            self.send_header(*header)
        self.end_headers()

    @staticmethod
    def _query(url):
        """The fields of an address's query, the first value of each."""
        return {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()}

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def _file(self, rel):
        lib = self.server.lib
        image = lib.note_image(rel)
        if image:
            return self._send(200, image[0].read_bytes(), image[1])
        allowed = [lib.papers.resolve(), lib.thumb_dir.resolve()]
        try:
            target = (lib.root / rel).resolve()
            inside = any(os.path.commonpath([str(target), str(a)]) == str(a) for a in allowed)
        except (OSError, ValueError):
            return self._send(404, b"Not found", "text/plain")
        if inside and not target.is_file() and target.suffix.lower() == ".pdf":
            now = lib.moved_pdf(rel)   # renamed or moved outside the app since the last scan
            if now:
                return self._redirect("/" + urllib.parse.quote(f"{PAPERS_DIR}/{now}"))
        if not inside or not target.is_file():
            return self._send(404, b"Not found", "text/plain")
        ctype = {".pdf": "application/pdf", ".png": "image/png"}.get(target.suffix.lower())
        if not ctype:
            return self._send(404, b"Not found", "text/plain")
        self._send(200, target.read_bytes(), ctype)

    def do_GET(self):  # noqa: N802 (http.server naming)
        if not self._host_ok():
            return self._send(403, b"Forbidden", "text/plain")
        url = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(url.path)
        lib, srv = self.server.lib, self.server
        if path == "/ping":
            return self._ping()
        if not self._let_in(url):
            return None
        if path == "/api/alive":
            if self.headers.get("X-Token") != srv.token:
                return self._send(403, b"Forbidden", "text/plain")
            page = self._query(url).get("page", "")[:64]
            if page:
                srv.page_alive(page)
            srv.look_outside()
            return self._json({"ok": True, "unsaved": lib.save_again() if lib.unsaved else "", "seen": lib.seen()})
        if path == "/reader":
            return self._send(200, reader_page().encode("utf-8"), "text/html; charset=utf-8")
        if path in reader_scripts():
            return self._send(200, reader_scripts()[path].read_bytes(), "text/javascript; charset=utf-8")
        if path in ("/reader-extra.css", "/reader-extra.js"):
            kind = path.rsplit(".", 1)[1]
            return self._send(200, reader_extra(kind).encode("utf-8"),
                              "text/css; charset=utf-8" if kind == "css" else "text/javascript; charset=utf-8")
        if path.startswith("/pdfjs/"):
            return self._program_file(PDFJS_DIR, path[len("/pdfjs/"):])
        if path.startswith("/mathjax/"):
            return self._program_file(MATHJAX_DIR, path[len("/mathjax/"):])
        if path in ("/", "/index.html"):
            try:
                srv.look_outside()
                with lib.lock:
                    page = lib.page("app", srv.token)
            except ConnectionError:   # the browser did not wait for the answer
                raise
            except Exception as err:   # say so, rather than drop the connection
                traceback.print_exc()
                return self._send(500, ("The library page could not be made: " + plain_error(err) + " Reload this "
                                        "page in a moment; if it stays, close the app and start it again.").encode("utf-8"),
                                  "text/plain; charset=utf-8")
            return self._send(200, page.encode("utf-8"), "text/html; charset=utf-8")
        if path.startswith("/api/"):
            if self.headers.get("X-Token") != srv.token:
                return self._send(403, b"Forbidden", "text/plain")
            try:
                return self._api_get(path, url)
            except ConnectionError:
                raise
            except Exception as err:
                traceback.print_exc()
                return self._json({"error": plain_error(err)}, 500)
        return self._file(path.lstrip("/"))

    def _program_file(self, folder, rel):
        """Send a file of a library shipped with the program (pdf.js, MathJax), never one outside it."""
        base = (PROGRAM_DIR / folder).resolve()
        try:
            target = (base / rel).resolve()
            inside = os.path.commonpath([str(target), str(base)]) == str(base)
        except (OSError, ValueError):
            inside = False
        types = {".mjs": "text/javascript", ".js": "text/javascript", ".css": "text/css",
                 ".svg": "image/svg+xml", ".png": "image/png", ".gif": "image/gif",
                 ".wasm": "application/wasm", ".bcmap": "application/octet-stream",
                 ".pfb": "application/octet-stream", ".ttf": "font/ttf", ".woff": "font/woff", ".icc": "application/octet-stream",
                 ".ftl": "text/plain; charset=utf-8", ".json": "application/json"}
        if not inside or not target.is_file() or target.suffix.lower() not in types:
            return self._send(404, b"Not found", "text/plain")
        self.send_response(200)
        body = target.read_bytes()
        self.send_header("Content-Type", types[target.suffix.lower()])
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "max-age=86400")
        self.end_headers()
        self.wfile.write(body)

    def _ping(self):
        body = json.dumps({"library": access.library_id(self.server.lib.root)}).encode("utf-8")
        self._send(200, body, "application/json")

    def _api_get(self, path, url):
        lib, srv, q = self.server.lib, self.server, self._query(url)
        if path == "/api/library":
            with lib.lock:
                return self._json(lib.rows())
        if path == "/api/map":  # how the papers cite each other
            with lib.lock:
                return self._json(lib.map())
        if path == "/api/messages":
            return self._json(lib.messages(seen=True))
        if path == "/api/backups":
            return self._json({"backups": lib.backups()})
        if path == "/api/job/current":  # for a page opened while a task runs
            return self._json(srv.jobs.running())
        if path.startswith("/api/job/"):
            job = srv.jobs.jobs.get(path.rsplit("/", 1)[-1])
            return self._json(job) if job else self._json({"error": "unknown job"}, 404)
        if path == "/api/search":
            return self._json(lib.search_fulltext(q.get("q", "")))
        if path == "/api/place":  # where a PDF was last left in the reader
            return self._json({"place": lib.place(q.get("id", ""), q.get("pdf", ""))})
        if path == "/api/pdf_state":  # was the PDF in the reader changed by another program?
            try:
                return self._json(lib.pdf_state(q.get("id", ""), q.get("sha1", ""), q.get("folder", ""), q.get("name", "")))
            except ValueError as err:
                return self._json({"error": str(err)}, 404)
        if path == "/api/note":
            rid = q.get("id", "")
            with lib.lock:
                try:
                    rec = lib.find(rid)
                except ValueError as err:
                    return self._json({"error": str(err)}, 400)
                body, version = lib.read_note(rec)
                return self._json({"body": body, "version": version})
        return self._json({"error": "unknown request"}, 404)

    def _skip_body(self):
        """Read what a refused request still sends, and forget it: closed with it unread, Windows
        breaks the connection off, and the page sees no answer instead of the refusal."""
        length = self.headers.get("Content-Length") or ""
        left = min(int(length), 50_000_000) if length.isdecimal() else 0
        self.connection.settimeout(5)   # it may announce more than it sends
        try:
            while left > 0 and (got := len(self.rfile.read(min(left, 1 << 16)))):
                left -= got
        except OSError:
            self.close_connection = True

    def do_POST(self):  # noqa: N802
        if not self._host_ok() or self.headers.get("X-Token") != self.server.token \
                or not self.server.access.allows(self.headers.get("Cookie")):
            self._skip_body()
            return self._send(403, b"Forbidden", "text/plain")
        length = int(self.headers.get("Content-Length") or 0)
        url = urllib.parse.urlsplit(self.path)
        if url.path in ("/api/save_pdf", "/api/attach_pdf", "/api/attach_imported", "/api/note_image"):
            if length > 500_000_000:
                return self._json({"error": "file too large"}, 413)
            q = self._query(url)
            lib = self.server.lib
            try:
                body = self.rfile.read(length)
                lib.check_there()
                self.server.look_outside()
                if url.path == "/api/note_image":
                    return self._json({"ok": True, "path": lib.save_note_image(q.get("id", ""), body)})
                if url.path == "/api/attach_imported":
                    return self._json({"ok": True, **lib.attach_imported(
                        q.get("id", ""), q.get("name", ""), q.get("about", ""), body, bool(q.get("keep")))})
                if url.path == "/api/attach_pdf":
                    return self._json({"ok": True, **lib.attach_pdf(
                        q.get("id", ""), q.get("kind", ""), q.get("name", ""), body)})
                old = {f["name"] for f in lib.find(q.get("id", ""))["files"]}
                new = lib.save_pdf(q.get("id", ""), q.get("sha1", ""), q.get("folder", ""), body, q.get("name", ""))
                f = next((f for f in lib.find(q.get("id", ""))["files"] if f["sha1"] == new), {})
                return self._json({"ok": True, "sha1": new, **{k: f[k] for k in ("folder", "name") if k in f},
                                   "beside": "(your highlights" in f.get("name", "") and f["name"] not in old})
            except (ValueError, OSError) as err:
                return self._json({"error": plain_error(err)}, 400)
            except Exception as err:
                traceback.print_exc()
                return self._json({"error": plain_error(err)}, 500)
        if length > 50_000_000:
            return self._json({"error": "request too large"}, 413)
        try:
            data = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            data = None
        if not isinstance(data, dict):
            return self._json({"error": "bad request"}, 400)
        lib, jobs = self.server.lib, self.server.jobs
        path = url.path
        if path == "/api/bye":
            self.server.page_closed(str(data.get("page", ""))[:64])
            return self._json({"ok": True})
        if path != "/api/quit":
            try:
                lib.check_there()
            except ValueError as err:
                return self._json({"error": str(err)}, 400)
        if path == "/api/place":
            try:
                lib.set_place(str(data.get("id", "")), str(data.get("pdf", "")), data.get("place"))
                return self._json({"ok": True})
            except (ValueError, OSError) as err:
                return self._json({"error": plain_error(err)}, 400)
        if path in ("/api/ask", "/api/ask_prompt"):
            return self._ask(path, data, lib)
        if path == "/api/ai":  # which AI, whether its key is set (the key itself never goes back)
            try:
                fields = {k: data[k] for k in ("provider", "gemini_key", "claude_key", "gemini_model",
                                               "claude_model") if k in data}
                return self._json({"ok": True, "ai": aiconfig.update(fields) if fields else aiconfig.status()})
            except ValueError as err:
                return self._json({"error": str(err)}, 400)
            except OSError as err:
                return self._json({"error": f"Could not save the setting: {err}"}, 500)
        self.server.look_outside()   # before the change, which is then made to the newest version
        if path not in ("/api/job", "/api/quit"):
            if not lib.lock.acquire(timeout=5):
                return self._json({"error": "Please wait: the app is busy with "
                                   f"{jobs.busy() or 'a task'}; "
                                   "try again when it has finished."}, 409)
            try:
                return self._dispatch(path, data, lib, jobs)
            finally:
                lib.lock.release()
        return self._dispatch(path, data, lib, jobs)

    def _ask(self, path, data, lib):
        """A question about a paper to the AI chosen in Settings, or the text to copy for another AI.

        The library is locked only while the paper's text is read, not while Gemini thinks.
        """
        if not lib.lock.acquire(timeout=5):
            return self._json({"error": "Please wait: the app is busy; try again in a moment."}, 409)
        try:
            rec, text = lib.file_text(str(data.get("id", "")), str(data.get("sha1", "")))
        except (KeyError, ValueError) as err:
            return self._json({"error": str(err)}, 404)
        finally:
            lib.lock.release()
        question = str(data.get("question", ""))[:4000]
        if path == "/api/ask_prompt":
            first = data.get("first") if isinstance(data.get("first"), int) else 1
            if len(text) > MAX_COPY_CHARS or first > 1:  # too long for the websites: some pages of it
                pages = lib.file_pages(rec["id"], str(data.get("sha1", "")))
                if pages:
                    return self._json({"ok": True, **copy_pages(question, rec, pages, first)})
            return self._json({"ok": True, "text": copy_prompt(question, rec, text)})
        history = data.get("history") if isinstance(data.get("history"), list) else []
        cfg = aiconfig.load()
        provider = aiconfig.provider(cfg)
        if not provider:
            return self._json({"error": "No AI is chosen in Settings.", "kind": "key"}, 400)
        try:
            out = ask(question, rec, text, aiconfig.key(provider, cfg), history,
                      aiconfig.model(provider, cfg), provider)
        except AskError as err:
            return self._json({"error": str(err), "kind": err.kind}, 502)
        return self._json({"ok": True, **out})

    def _dispatch(self, path, data, lib, jobs):
        """Do what the page asks for (see :data:`ACTIONS` and :data:`ANSWERS`) and answer it."""
        try:
            lost = lib.clash(self.headers.get("X-Seen"), **TOUCHED[path](data)) if path in TOUCHED else ""
            if lost:
                return self._json({"error": f"Not saved: {lost} was changed outside this app (on another computer?) since the page showed it. "
                                   "The page now shows it as it is. " + (
                                       "This window still has the values of before: Save puts them in place of the new ones; close it to keep those."
                                       if path == "/api/edit_meta" else "If you still want your change, make it again."), "elsewhere": True}, 409)
            if path in ACTIONS:
                ACTIONS[path](lib, data)
                return self._json({"ok": True})
            if path in ANSWERS:
                return self._json({"ok": True, **ANSWERS[path](lib, data)})
            if path == "/api/update":
                fields = dict(data.get("fields") or {})
                if "doi" in fields or "arxiv" in fields:   # looked up first, changed only if found
                    doi, arxiv = lib.typed_ids(data["id"], fields.pop("doi", ""), fields.pop("arxiv", ""))
                    job = jobs.enqueue("identify", lib.reidentify, data["id"], doi, arxiv, merge=bool(data.get("merge")),
                                       corrected=data.get("corrected") if data.get("corrected") in ("keep", "replace") else "")
                else:
                    job = None
                out = lib.update(data["id"], fields) if fields or not job else {}
                out.pop("needs_id", None)
                if job:
                    out["job"] = job
                return self._json({"ok": True, **out})
            if path == "/api/set_summaries":
                items = data.get("items")
                if not isinstance(items, list):
                    return self._json({"error": "bad request"}, 400)
                return self._json({"ok": True, "saved": lib.set_summaries(items)})
            if path == "/api/stop_waiting":
                lib.stop_waiting(str(data["text"]))
                return self._json({"ok": True})
            if path == "/api/answer_pdf":
                return self._json({"ok": True, "job": jobs.enqueue(
                    "your answer", lib.answer_pdf, data["id"], data.get("folder", ""), data["name"], data.get("answer"))})
            if path == "/api/restore_backup":
                if jobs.busy():  # it would go on with the entries of before
                    raise BusyError(f"busy with: {jobs.busy()}")
                lib.restore_backup(data["name"])
                return self._json({"ok": True})
            if path == "/api/job":
                return self._start_job(data, lib, jobs)
            if path == "/api/quit":
                lib.keep_unfinished(jobs.asked(lib.add_or_wait))
                lib.save_again()
                self._json({"ok": True})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return None
            return self._json({"error": "unknown request"}, 404)
        except BusyError as err:
            return self._json({"error": f"Please wait: the app is {err}."}, 409)
        except ConflictError as err:
            return self._json({"error": str(err), "conflict": True}, 409)
        except KeyError as err:
            return self._json({"error": f"missing field {err}"}, 400)
        except (ValueError, OSError, NetworkError) as err:
            return self._json({"error": plain_error(err)}, 400)
        except Exception as err:  # never drop the connection without an answer
            traceback.print_exc()
            return self._json({"error": plain_error(err)}, 500)

    def _start_job(self, data, lib, jobs):
        """Start a long task, or put it after the one that is running; the answer has its id."""
        kind = data.get("type")
        if kind == "rescan":
            jid = jobs.enqueue("rescan", lib.scan, refresh=bool(data.get("refresh")), rename=not data.get("keep_names"))
        elif kind == "add":
            how = jobs.enqueue if lib.has_number(data["text"]) else jobs.beside   # a title or an ISBN: only looked for
            jid = how("add", lib.add_or_wait, data["text"], folder=data.get("folder", ""), ask=True, arxiv=str(data.get("arxiv") or ""), reference=str(data.get("reference") or ""),
                               pdf=bool(data.get("pdf")), tags=data.get("tags", []),
                               projects=data.get("projects", []), status=data.get("status", ""))
        elif kind == "add_waiting":
            jid = jobs.enqueue("papers that wait", lib.catch_up)
        elif kind == "find":
            jid = jobs.beside("find", lib.find_online, str(data["text"]))
        elif kind == "get_pdf":
            jid = jobs.enqueue("download", lib.get_pdf, data["id"], data.get("folder", ""),
                               replaces=str(data.get("replaces") or ""))
        elif kind == "get_free_pdf":
            jid = jobs.enqueue("download", lib.get_free_pdf, data["id"], data.get("folder", ""))
        elif kind == "arxiv_watch":
            jid = jobs.enqueue("arXiv watch", lib.look_for_new_papers)
        elif kind == "references":
            jid = jobs.enqueue("reference lists", lib.fetch_references)
        elif kind == "import_preview":
            jid = jobs.enqueue("import", lib.import_preview, data["text"], data.get("known"), data.get("titles") or [])
        elif kind == "import_commit":
            jid = jobs.enqueue("import", lib.import_commit, data["items"])
        elif kind == "complete_import":
            jid = jobs.enqueue_once_more("import", lib.complete_import, data.get("files") or [], bool(data.get("keep_names")))
        elif kind == "summarize":
            ids = data.get("ids")
            if ids != "placeholders" and not (isinstance(ids, list) and ids):
                return self._json({"error": "no papers given"}, 400)
            jid = jobs.start("summarize", lib.summarize, ids)  # the AI chosen in Settings
        else:
            return self._json({"error": "unknown task"}, 400)
        return self._json({"ok": True, "job": jid})


def _the_file(d):
    """Which PDF a request is about: ``id`` of the paper, content hash and folder."""
    return d["id"], d["sha1"], d.get("folder", "")


def _note_file(lib, d, show=False):
    """Where a paper's notes file is (made if needed); ``show`` also opens it in its editor."""
    note = lib.ensure_note_file(lib.find(d["id"]))
    if show:
        open_with_default_app(note)
    return {"path": str(note), "rel": os.path.relpath(note, lib.root).replace(os.sep, "/"),
            "vscode": "vscode://file/" + urllib.parse.quote(note.resolve().as_posix(), safe="/:") if vscode_installed() else ""}


# Requests of the page by address, as functions of the library and the request's fields. A missing
# field (KeyError) or a refusal (ValueError) becomes an error message in AppHandler._dispatch.
ACTIONS = {   # answered with "ok" alone
    "/api/forget": lambda lib, d: lib.forget(d["id"]),
    "/api/keep_link": lambda lib, d: lib.keep_as_link(d["id"]),
    "/api/keep_both": lambda lib, d: lib.keep_both(d["id"]),
    "/api/accept_details": lambda lib, d: lib.accept_details(d["id"]),
    "/api/trash": lambda lib, d: lib.trash_file(*_the_file(d), str(d.get("name") or "")),
    "/api/file_role": lambda lib, d: lib.set_file_role(*_the_file(d), d["role"]),
    "/api/undo_edits": lambda lib, d: lib.undo_edits(*_the_file(d)),
    "/api/purge": lambda lib, d: lib.purge_trash(
        *map(str, d["files"] if isinstance(d.get("files"), list) else [d["file"]])),
    "/api/answer_note": lambda lib, d: lib.answer_note(d["id"], str(d.get("name") or ""), d.get("answer")),
    "/api/page_error": lambda lib, d: say(f"  ! The page made a mistake: {str(d.get('text') or '')[:300]}"),
    "/api/seen_changes": lambda lib, d: lib.seen_changes(),
    "/api/seen_arrived": lambda lib, d: lib.seen_arrived(d["lines"]),
}
TOUCHED = {   # what an action writes over, for Library.clash (notes have a version of their own, and topics of many papers are added)
    "/api/update": lambda d: {"ids": [d["id"]], "fields": set(d.get("fields") or {}) - {"notes", "notes_version"}},
    "/api/update_many": lambda d: {"ids": [i for i in d.get("ids") or [] if isinstance(i, str)],
                                   "fields": {"reading_status", "starred"} & set(d.get("changes") or {})},
    "/api/set_summaries": lambda d: {"ids": [i["id"] for i in d.get("items") or [] if isinstance(i, dict) and "id" in i], "fields": ["summary"]},
    "/api/edit_meta": lambda d: {"ids": [d["id"]], "fields": DETAILS},
    "/api/accept_details": lambda d: {"ids": [d["id"]], "fields": DETAILS},
    "/api/forget": lambda d: {"ids": [d["id"]]},
    "/api/set_macros": lambda d: {"ids": [], "settings": ["macros"]},
    "/api/set_watch": lambda d: {"ids": [], "settings": ["arxiv_watch"]},
}
ANSWERS = {   # answered with "ok" and these fields
    "/api/set_color": lambda lib, d: {"colors": lib.set_color(d.get("kind"), d.get("name"), d.get("color", ""))},
    "/api/set_title": lambda lib, d: {"title": lib.set_title(d.get("title", ""))},
    "/api/set_renaming": lambda lib, d: {"renaming": lib.set_renaming(d.get("policy", ""))},
    "/api/set_bibtex_style": lambda lib, d: {"bibtex": lib.set_bibtex_style(d.get("changes"))},
    "/api/set_watch": lambda lib, d: {"watch": lib.set_watch(d.get("on"), d)},
    "/api/dismiss": lambda lib, d: {"watch": lib.dismiss([str(n) for n in d["papers"]], back=bool(d.get("back")))},
    "/api/annotated": lambda lib, d: lib.annotated(d.get("ids"), d.get("form", ""), d.get("parts") or [], d.get("title", ""), bool(d.get("whole"))),
    "/api/bib_preview": lambda lib, d: lib.bib_preview(str(d["text"])),
    "/api/bib_import": lambda lib, d: lib.bib_import(str(d["text"]), d.get("choices") or {}),
    "/api/set_macros": lambda lib, d: {"macros": lib.set_macros(d.get("macros"))},
    "/api/set_journal_names": lambda lib, d: {"full": lib.set_journal_names(d.get("style", ""))},
    "/api/rename_project": lambda lib, d: {"name": lib.rename_project(d.get("name", ""), d.get("to", ""))},
    "/api/edit_meta": lambda lib, d: lib.edit_meta(d["id"], d.get("fields", {})),
    "/api/new_entry": lambda lib, d: lib.new_entry(dict(d.get("fields") or {}), d.get("tags", []),
                                                   d.get("projects", []), d.get("status", "")),
    "/api/update_many": lambda lib, d: lib.update_many(d.get("ids"), d.get("changes")),
    "/api/note_file": _note_file,
    "/api/open_note": lambda lib, d: _note_file(lib, d, show=True),
    "/api/noted": lambda lib, d: {"noted": lib.add_noted(d["id"], d.get("marks"))},
    "/api/attach_to": lambda lib, d: lib.attach_to(*_the_file(d), d["target"], d["kind"]),
    "/api/separate_file": lambda lib, d: lib.separate_file(*_the_file(d)),
    "/api/move_file": lambda lib, d: {"path": lib.move_to_project(*_the_file(d), d["project"])},
    "/api/restore": lambda lib, d: {"name": lib.restore_trash(d["file"])},
    "/api/summary_prompt": lambda lib, d: lib.chat_prompt(d.get("ids")),
}


def vscode_installed():
    """Whether Visual Studio Code is installed (its ``code`` command or its usual folders).

    Returns
    -------
    bool
        True if found.
    """
    if shutil.which("code"):
        return True
    places = [Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Microsoft VS Code" / "Code.exe",
              Path(os.environ.get("ProgramFiles", "")) / "Microsoft VS Code" / "Code.exe",
              Path("/Applications/Visual Studio Code.app"),
              Path.home() / "Applications" / "Visual Studio Code.app",
              Path("/usr/share/code"), Path("/snap/bin/code")]
    return any(p.exists() for p in places if str(p) not in ("", "."))


def open_with_default_app(path):
    """Open a file with the program the computer uses for its type.

    Parameters
    ----------
    path : Path
        File to open.
    """
    if sys.platform.startswith("win"):
        os.startfile(str(path))  # noqa: S606 (opening the user's own file)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])


def reader_scripts():
    """The reader's scripts in ``ui/reader/``, by the address they are served at.

    Returns
    -------
    dict of str to Path
        For example ``{"/reader-links.js": .../ui/reader/links.js}``.
    """
    return {f"/reader-{p.stem}.js": p for p in sorted((PROGRAM_DIR / READER_SCRIPTS).glob("[a-z]*.js"))}


def reader_page():
    """The PDF reader: pdf.js's viewer with the library's additions (comments, saving).

    The viewer only runs scripts and styles from files (its security policy forbids
    inline ones), so the additions in ``library_reader.html`` are linked as
    ``/reader-extra.css`` and ``/reader-extra.js`` (see :func:`reader_extra`), and
    the scripts in ``ui/reader/`` before them (see :func:`reader_scripts`).

    Returns
    -------
    str
        HTML of ``pdfjs/web/viewer.html``, its relative links pointed at ``/pdfjs/web/``.
    """
    page = (PROGRAM_DIR / PDFJS_DIR / "web" / "viewer.html").read_text(encoding="utf-8")
    page = re.sub(r"<head>", '<head>\n<base href="/pdfjs/web/">', page, count=1)
    links = '<link rel="stylesheet" href="/reader-extra.css">\n' + "".join(
        f'<script src="{src}"></script>\n' for src in [*reader_scripts(), "/reader-extra.js"])
    return page.replace("</head>", links + "</head>", 1)


def reader_extra(kind):
    """The ``<style>`` (kind "css") or ``<script>`` (kind "js") part of ``library_reader.html``."""
    text = (PROGRAM_DIR / READER_TEMPLATE).read_text(encoding="utf-8")
    tag = "style" if kind == "css" else "script"
    m = re.search(rf"<{tag}>(.*?)</{tag}>", text, re.S)
    return m.group(1) if m else ""


def open_in_browser(url, shown=""):
    """Open the page in the default browser, with ``xdg-open`` as a second try on Linux.

    Parameters
    ----------
    url : str
        The page.
    shown : str
        The address to name in the terminal if that fails, when it is another one.

    Returns
    -------
    bool
        False if no browser could be started (the terminal then says what to do).
    """
    try:
        ok = webbrowser.open(url)
    except Exception:  # noqa: BLE001 - any failure: try the next way
        ok = False
    if not ok and sys.platform.startswith("linux") and shutil.which("xdg-open"):
        try:
            subprocess.Popen(["xdg-open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            ok = True
        except OSError:
            ok = False
    if not ok:
        say(f"Could not open a browser by itself: open {shown or url} in your browser.")
    return ok


def _first_task(server, task):
    """Run the scan of the start; stop waiting for it after ``START_WAIT`` seconds."""
    jid = server.jobs.start("rescan", task)
    end = time.monotonic() + START_WAIT
    while time.monotonic() < end and server.jobs.busy():
        time.sleep(0.05)
    if server.jobs.busy():
        say("  (the page opens now; this goes on in the background)")
    return jid


def serve(lib, port=PORT, open_browser=True, first=None):
    """Start the app and (by default) open it in the browser.

    Parameters
    ----------
    lib : Library
        The library to serve.
    port : int
        First port to try; the next free one is used if it is taken.
    open_browser : bool
        Open the page in the default browser.
    first : callable, optional
        What to do before the page opens (the scan). If it takes longer than ``START_WAIT``
        seconds, because papers are looked up online, the page opens and shows how far it is.
    """
    marker = lib.tools / ".app_port"
    try:  # already running for this library? Then just open it.
        old_port = int(marker.read_text().strip())
        with urllib.request.urlopen(f"http://127.0.0.1:{old_port}/ping", timeout=2) as r:
            # (the folder itself is what earlier versions answer)
            if json.loads(r.read()).get("library") in (access.library_id(lib.root), str(lib.root)):
                url = access.running_link(lib.root, old_port)
                if not url:
                    say("The library app is already running for this library, but not for you: whoever "
                        "started it must close it first (or you did, with an older version: close that window).")
                    return
                say(f"The library app is already running; opening it: {url}")
                if open_browser:
                    open_in_browser(access.launch_target(lib.tools, url), url)
                return
    except (OSError, ValueError):
        pass
    server = None
    last = lib.tools / ".last_port"  # the port of the last run, tried first: bookmarks keep working
    try:
        before = int(last.read_text().strip())
    except (OSError, ValueError):
        before = None
    tries = list(range(port, port + 20))
    if before and before in tries:
        tries.remove(before)
        tries.insert(0, before)
    for p in tries:
        try:
            server = AppServer(p, lib)
            break
        except OSError:
            continue
    if server is None:
        say(f"No free port between {port} and {port + 19}.")
        return
    lib.serving = True
    listeners[:] = [lib.heard]
    if first:
        _first_task(server, first)
    lib.warm_up()
    url = server.access.link
    say(f"\nLibrary app running at {url}\n(If no browser window opens, copy this whole address into "
        "your browser. Its key lets in only you; it is new at every start.)")
    access.remember(lib.root, server.access)
    say("Keep this window open while you use the library. It closes by itself when you "
        "close the library page in your browser (or press Quit, or Ctrl+C here).")
    for path in (marker, last):
        try:
            path.write_text(str(server.server_address[1]))
        except OSError:
            pass
    if open_browser:
        threading.Timer(0.5, lambda: open_in_browser(access.launch_target(lib.tools, url), url)).start()
    threading.Thread(target=server.watch_pages, daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        access.forget(lib.root)
        for path in (marker, lib.tools / access.LAUNCH_NAME):
            try:
                path.unlink()
            except OSError:
                pass
        say("Library app stopped.")
