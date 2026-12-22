"""Which AI answers questions and writes summaries, and its API key, kept safely.

The choice ("none", "chat" for a claude.ai chat by copy and paste, "gemini" or "claude") and the keys are stored per user on this computer,
outside the library folder (so they are never synced to OneDrive or copied with the
library) and outside the browser:

* Windows: ``%APPDATA%\\LiteratureLibrary\\ai.json``; keys are encrypted with Windows' own
  data protection (DPAPI), so only this Windows account on this computer can read them.
* macOS: ``~/Library/Application Support/LiteratureLibrary/ai.json``, readable only by you.
* Linux: ``~/.config/literature-library/ai.json`` (or under ``$XDG_CONFIG_HOME``), readable
  only by you.

The page never receives a key back: it only learns whether one is set and its last four
characters. ``GEMINI_API_KEY`` and ``ANTHROPIC_API_KEY`` environment variables still work
when no key is saved. Tests point ``LITLIB_CONFIG_DIR`` at a scratch folder.
"""
from __future__ import annotations

import base64
import json
import os
import sys
import threading
from pathlib import Path

from .settings import ANTHROPIC_MODEL

PROVIDERS = ("none", "chat", "gemini", "claude")
ENV_KEYS = {"gemini": "GEMINI_API_KEY", "claude": "ANTHROPIC_API_KEY"}
MAX_KEY = 300
_lock = threading.Lock()


def config_dir():
    """The folder for this user's settings of the program (created when first saved).

    Returns
    -------
    pathlib.Path
        ``LITLIB_CONFIG_DIR`` if set, else the usual place for the system.
    """
    if os.environ.get("LITLIB_CONFIG_DIR"):
        return Path(os.environ["LITLIB_CONFIG_DIR"])
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "LiteratureLibrary"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "LiteratureLibrary"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "literature-library"


def config_file():
    """Path of ``ai.json``."""
    return config_dir() / "ai.json"


# ---------- encryption of keys on Windows (DPAPI); elsewhere the file is private ----------

def _dpapi(data, protect):
    """Encrypt or decrypt ``data`` (bytes) for the current Windows account."""
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    inp = Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out = Blob()
    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    if not fn(ctypes.byref(inp), None, None, None, None, 0x1, ctypes.byref(out)):  # 0x1: no prompts
        raise OSError("Windows data protection failed")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(out.pbData, ctypes.c_void_p))


def _seal(key):
    """How a key is written to the file."""
    if not key:
        return ""
    if sys.platform == "win32":
        try:
            return "dpapi:" + base64.b64encode(_dpapi(key.encode("utf-8"), True)).decode("ascii")
        except Exception:
            pass  # the file is still in the user's own, private folder
    return key


def _unseal(stored):
    """A key as written by :func:`_seal` ("" if it cannot be read on this account)."""
    stored = str(stored or "")
    if stored.startswith("dpapi:"):
        try:
            return _dpapi(base64.b64decode(stored[6:]), False).decode("utf-8")
        except Exception:
            return ""
    return stored


# ---------- reading and writing ----------

def load():
    """The saved settings, keys decrypted.

    Returns
    -------
    dict
        ``provider`` ("" if never chosen), ``gemini_key``, ``claude_key``,
        ``gemini_model`` and ``claude_model`` ("" for the default).
    """
    raw = {}
    try:
        raw = json.loads(config_file().read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raw = {}
    except (OSError, ValueError):
        pass
    out = {"provider": raw.get("provider", "") if raw.get("provider") in PROVIDERS else ""}
    for name in ("gemini", "claude"):
        out[f"{name}_key"] = _unseal(raw.get(f"{name}_key"))
        out[f"{name}_model"] = str(raw.get(f"{name}_model", "") or "")
    return out


def _write(cfg):
    """Write ``cfg`` (keys sealed), readable only by this user."""
    folder = config_dir()
    folder.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(folder, 0o700)
    except OSError:
        pass
    data = {"provider": cfg["provider"]}
    for name in ("gemini", "claude"):
        if cfg.get(f"{name}_key"):
            data[f"{name}_key"] = _seal(cfg[f"{name}_key"])
        if cfg.get(f"{name}_model"):
            data[f"{name}_model"] = cfg[f"{name}_model"]
    path = config_file()
    tmp = path.with_suffix(".tmp")
    # created private from the start (no moment where others could read it)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def update(fields):
    """Change the choice of AI, a key or a model.

    Parameters
    ----------
    fields : dict
        Any of ``provider``, ``gemini_key``, ``claude_key``, ``gemini_model``,
        ``claude_model``; a key or model of "" removes it.

    Returns
    -------
    dict
        :func:`status` afterwards.

    Raises
    ------
    ValueError
        For an unknown provider or a key that cannot be one.
    """
    with _lock:
        cfg = load()
        if "provider" in fields:
            if fields["provider"] not in PROVIDERS:
                raise ValueError("unknown AI")
            cfg["provider"] = fields["provider"]
        for name in ("gemini", "claude"):
            if f"{name}_key" in fields:
                key = "".join(str(fields[f"{name}_key"] or "").split())
                if len(key) > MAX_KEY or not key.isprintable():
                    raise ValueError("That does not look like an API key.")
                cfg[f"{name}_key"] = key
            if f"{name}_model" in fields:
                cfg[f"{name}_model"] = str(fields[f"{name}_model"] or "").strip()[:80]
        _write(cfg)
    return status()


def key(name, cfg=None):
    """The API key for ``name`` ("gemini" or "claude"): saved, else from the environment."""
    cfg = cfg or load()
    return cfg.get(f"{name}_key") or os.environ.get(ENV_KEYS[name], "").strip()


def provider(cfg=None):
    """The AI in use: "gemini" or "claude", or "" for none (or a chat, by copy and paste).

    Returns
    -------
    str
        The chosen one; when none was ever chosen, the first with a key.
    """
    cfg = cfg or load()
    if cfg["provider"] in ("none", "chat"):
        return ""
    if cfg["provider"]:
        return cfg["provider"]
    return next((n for n in ("gemini", "claude") if key(n, cfg)), "")


def model(name, cfg=None):
    """The model for ``name``: as set, else "auto" (Gemini) or ``ANTHROPIC_MODEL`` (Claude)."""
    cfg = cfg or load()
    return cfg.get(f"{name}_model") or ("auto" if name == "gemini" else ANTHROPIC_MODEL)


def status():
    """What the page may know: the choice, and whether each key is set (never the key).

    Returns
    -------
    dict
        ``provider`` (as chosen: "", "none", "chat", "gemini" or "claude"), ``active`` (see
        :func:`provider`) and, for "gemini" and "claude": ``set``, ``end`` (last four
        characters), ``env`` (from an environment variable), ``model`` ("" for the default)
        and ``default``.
    """
    cfg = load()
    out = {"provider": cfg["provider"], "active": provider(cfg)}
    for name in ("gemini", "claude"):
        k = key(name, cfg)
        out[name] = {"set": bool(k), "end": k[-4:] if len(k) >= 12 else "",
                     "env": bool(k) and not cfg.get(f"{name}_key"), "model": cfg.get(f"{name}_model", ""),
                     "default": "auto" if name == "gemini" else ANTHROPIC_MODEL}
    return out
