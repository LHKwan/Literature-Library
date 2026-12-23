"""Who may open the running library: only the person who started it.

The app listens on this computer alone, but every account logged in to the computer can reach
that address. So each start makes a new secret. The browser gets it once, in the link that the
app opens (``/?key=...``), and keeps it as a cookie; any other request is refused.

Programs' command lines can be read by other accounts on Linux and macOS, so there the browser
is not given the link itself but a small file, readable only by you, that leads to it. The
secret is also kept in your settings folder (see :func:`litlib.aiconfig.config_dir`) while the
app runs: starting the app a second time then opens the library that is running.
"""
from __future__ import annotations

import hashlib
import html
import http.cookies
import json
import os
import secrets
import sys

from .aiconfig import config_dir

LAUNCH_NAME = ".open-library.html"   # in library_tools/: some browsers may not read hidden folders


def library_id(root):
    """A name for a library that does not tell its place (what ``/ping`` answers).

    Parameters
    ----------
    root : Path
        The library folder.

    Returns
    -------
    str
        32 hexadecimal digits.
    """
    return hashlib.sha256(str(root).encode("utf-8")).hexdigest()[:32]


def write_private(path, text):
    """Write a file that only this account can read, from its first byte on.

    Parameters
    ----------
    path : Path
        The file; an older one is replaced.
    text : str
        Its content.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)   # never into a file someone else has put there
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)


class Access:
    """The secret of one run of the app.

    Parameters
    ----------
    port : int
        Port the app listens on.
    """

    def __init__(self, port):
        self.key = secrets.token_urlsafe(24)
        self.port = port
        # cookies are shared by all ports of an address: two libraries need two names
        self.cookie = f"library_{port}"

    @property
    def link(self):
        """Address that lets a browser in."""
        return f"http://127.0.0.1:{self.port}/?key={self.key}"

    def right(self, key):
        """Whether ``key`` is this run's secret."""
        return secrets.compare_digest(str(key or "").encode("utf-8"), self.key.encode("utf-8"))

    def allows(self, cookie_header):
        """Whether a request's ``Cookie`` header holds the secret."""
        for part in (cookie_header or "").split(";"):   # one odd cookie of another program must not hide ours
            name, _, value = part.strip().partition("=")
            if name == self.cookie and self.right(value):
                return True
        return False

    def set_cookie(self):
        """The ``Set-Cookie`` header: not for scripts, nor for requests from other sites."""
        c = http.cookies.SimpleCookie()
        c[self.cookie] = self.key
        c[self.cookie].update({"path": "/", "httponly": True, "samesite": "Lax"})
        return c[self.cookie].OutputString()


def _running_file(root):
    return config_dir() / "running" / f"{library_id(root)}.json"


def remember(root, access):
    """Keep the secret for a second start of the app by the same person (:func:`running_link`)."""
    try:
        write_private(_running_file(root), json.dumps({"port": access.port, "key": access.key}))
    except OSError:
        pass   # then a second start only says that the app is running


def forget(root):
    """Remove what :func:`remember` kept."""
    try:
        _running_file(root).unlink(missing_ok=True)
    except OSError:
        pass


def running_link(root, port):
    """The link of the library that is running, if this person started it.

    Returns
    -------
    str
        The link, or "" (someone else started it).
    """
    try:
        saved = json.loads(_running_file(root).read_text(encoding="utf-8"))
        access = Access(port)
        access.key = saved["key"]
        return access.link if saved["port"] == port else ""
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def launch_target(tools, link):
    """What to give the browser: the link, or a private file that leads to it.

    Parameters
    ----------
    tools : Path
        The library's ``library_tools`` folder.
    link : str
        The link with the secret.

    Returns
    -------
    str
        On Windows the link (other accounts cannot see it there), elsewhere the address of
        the file. The link too if the file cannot be written.
    """
    if sys.platform == "win32":
        return link
    path = tools / LAUNCH_NAME
    try:
        write_private(path, '<!DOCTYPE html><meta charset="utf-8"><title>Opening the library…</title>'
                            f'<meta http-equiv="refresh" content="0; url={html.escape(link)}">'
                            f'<p><a href="{html.escape(link)}">Open the library</a></p>\n')
        return path.resolve().as_uri()
    except OSError:
        return link


def refused_page(hint):
    """What a browser without the secret sees.

    Parameters
    ----------
    hint : str
        How to open the library, for this system.

    Returns
    -------
    str
        HTML.
    """
    return ('<!DOCTYPE html><html lang="en"><meta charset="utf-8"><title>Library</title>'
            '<body style="font: 16px/1.5 system-ui, sans-serif; max-width: 34em; margin: 12vh auto; padding: 0 1em">'
            '<h1 style="font-size: 1.3em">This library is open only to the person who started it</h1>'
            f"<p>If that is you: {html.escape(hint)}. The library then opens in this browser if it is your usual "
            "one. For another browser, copy the whole address, with its key, from the app's window.</p></body></html>")
