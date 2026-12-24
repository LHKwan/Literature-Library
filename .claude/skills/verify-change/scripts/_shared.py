"""What the checking scripts share: paths, a copy of the demo library, annotated PDFs."""
from __future__ import annotations

import io
import random
import re
import secrets
import shutil
import sys
import tempfile
from pathlib import Path

from pypdf import PdfWriter
from pypdf.annotations import Text
from pypdf.generic import NullObject

REPO = Path(__file__).resolve().parents[4]
TESTS = REPO / "tests"
DEMO = REPO / "examples" / "demo"
sys.path.insert(0, str(TESTS))


def demo_copy():
    """Copy the demo library into a new temporary folder.

    Returns
    -------
    Path
        The copy. The caller removes its parent folder.
    """
    root = Path(tempfile.mkdtemp(prefix="litlib-check-")) / "demo"
    shutil.copytree(DEMO, root, ignore=shutil.ignore_patterns(
        "cache", "backups", "trash", ".app_port", ".last_port"))
    return root


def annotated(data, comment):
    """Add a sticky note to a PDF as another program would, after the bytes already there.

    Parameters
    ----------
    data : bytes
        The PDF.
    comment : str
        Text of the note.

    Returns
    -------
    bytes
        The longer file; it starts with ``data``. A broken PDF only gets one byte more.
    """
    if b"%%EOF" not in data[-2000:]:
        return data + b"x"
    writer = PdfWriter(io.BytesIO(data), incremental=True)
    writer._add_object(NullObject())
    writer.add_annotation(0, Text(text=comment, rect=(50, 50, 70, 70)))
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def fixed_names(seed):
    """Make ``secrets.token_hex`` repeatable, so two versions give their records the same ids.

    Parameters
    ----------
    seed : int
        Same seed, same names.
    """
    names = random.Random(seed)
    secrets.token_hex = lambda n=8: "%0*x" % (2 * n, names.getrandbits(8 * n))


def python_errors(terminal):
    """Python errors in what the app printed, except for a browser that hung up.

    Parameters
    ----------
    terminal : str
        The app's output.

    Returns
    -------
    list of str
        The end of each traceback.
    """
    found = re.findall(r"^Traceback .*?^(\w[\w.]*(?:Error|Exception|Interrupt)\b.*?)$", terminal, re.M | re.S)
    return [line for line in found if not re.match(r"Connection\w*Error|BrokenPipeError", line)]
