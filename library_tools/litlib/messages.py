"""Error messages in plain words: what happened and what to do next.

The page and the terminal show these instead of Python's own messages (``[Errno 2] No such
file or directory: '...'``, ``HTTP 429``).
"""
from __future__ import annotations

import errno
import re
from pathlib import Path

from .settings import DB_NAME, NetworkError, RefusedError, ServiceBusyError, State, service_name


def unreached(service, err):
    """That a service did not answer, and why: "INSPIRE could not be reached (timed out)". The reason may say so already."""
    return re.sub(r"^.*: (?=" + re.escape(service) + r"\b)", "", str(err)) if service in str(err) else f"{service} could not be reached ({err})"


def _name(filename):
    return Path(str(filename)).name if filename else "a file"


def plain_error(err):
    """A message for the user about an error.

    Parameters
    ----------
    err : BaseException
        The error.

    Returns
    -------
    str
        One or two sentences: what went wrong, and what to do.
    """
    if isinstance(err, ServiceBusyError):
        return (f"{service_name(err.host)} is busy just now (too many requests). Nothing was lost: "
                "try again in a minute.")
    if isinstance(err, RefusedError):
        host, _, detail = str(err).partition(": ")
        return f"{service_name(host)} refused this question ({detail})."
    if isinstance(err, NetworkError):
        text = str(err)
        if text == "offline" and State.offline_requested:
            return ("The app was started offline (--offline), so nothing is looked up online. "
                    "Start it without --offline to do this.")
        if text == "offline":
            return ("The app is working offline (the internet could not be reached earlier). "
                    "Check the connection, then try again.")
        host, _, detail = text.partition(": ")
        if "." in host and " " not in host:
            return (f"Could not reach {service_name(host)} ({detail}). Check the internet "
                    "connection and try again in a minute.")
        return f"{text}. " + ("Try again in a minute." if text.endswith("is busy") else "Check the internet connection and try again.")
    if isinstance(err, FileNotFoundError) or getattr(err, "errno", None) == errno.ENOENT:
        return (f"{_name(err.filename)} is no longer where the app expected it (moved, renamed "
                f"or deleted outside the app?). Press Rescan folder, then try again.")
    if isinstance(err, PermissionError):
        return (f"{re.sub(r'[.]tmp$', '', _name(err.filename))} could not be changed: it is open in another program, "
                "or the file or its folder is read-only. Close it, or allow changes"
                + ("; your change is kept, and the app saves it as soon as it can." if _name(err.filename).startswith(DB_NAME) else ", and try again."))
    if isinstance(err, OSError):
        what = err.strerror or str(err)
        return f"Could not read or write {_name(err.filename)}: {what}. Try again; if it persists, " \
               "restart the app."
    if isinstance(err, ValueError):
        return str(err)  # the program's own reasons are written for the user
    return (f"Something went wrong inside the app ({err.__class__.__name__}: {err}). Your library "
            "is safe. Try again; the black window (terminal) shows the details if it happens again.")

