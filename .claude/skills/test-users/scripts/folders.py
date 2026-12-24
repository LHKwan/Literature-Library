"""Prepare the messy paper folder of each test user.

    python folders.py PEOPLE.json BASE

Downloads real PDFs (arXiv, Quantum, SciPost), gives them the names people really use, adds
earlier highlights and awkward files, and writes ``BASE/<name>/INVENTORY.md``: what the user
remembers about each file. ``people.example.json`` shows the format:

- ``papers``: ``[source, file name, [comments made earlier]]``, where the source is an arXiv
  number, ``q-...`` of quantum-journal.org or ``SciPost...`` of scipost.org;
- ``extras``: ``["copy", source, file]`` a second download, ``["v1", arXiv number, file]`` an
  old version, ``["si", source, file]`` supplementary material, ``["notes", file]`` typed notes,
  ``["cut", source, file]`` a broken download, ``["html", file]`` a web page saved as a PDF.

Downloads are kept in ``BASE/downloads``. A site that blocks programs is never got round:
choose another paper.
"""
from __future__ import annotations

import json
import logging
import re
import shutil
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from pypdf.annotations import Highlight, Text
from pypdf.generic import ArrayObject, FloatObject

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "tests"))
from helpers import text_pdf  # noqa: E402

logging.getLogger("pypdf").setLevel(logging.ERROR)   # its remarks on odd PDFs
AGENT = {"User-Agent": "literature-library-usability-test/1.0"}
ATOM = "{http://www.w3.org/2005/Atom}"
WEB_PAGE = ("<!DOCTYPE html><html><head><title>Just a moment...</title></head>"
            "<body>Checking your browser before accessing the site.</body></html>")


def download(url, tries=4):
    """Bytes at an address; waits between requests, and longer after a failure."""
    for attempt in range(1, tries + 1):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=60) as answer:
                data = answer.read()
            time.sleep(3)
            return data
        except OSError as err:
            print(f"  {url}: {err}", flush=True)
            if attempt < tries:
                time.sleep(10 * attempt)
    sys.exit(f"Could not get {url}: choose another paper, or try later.")


def address(source):
    """Where the PDF of a source is, and what to call the source in the inventory."""
    if source.startswith("q-"):
        return f"https://quantum-journal.org/papers/{source}/pdf/", f"https://quantum-journal.org/papers/{source}/"
    if source.startswith("SciPost"):
        return f"https://scipost.org/{source}/pdf", f"https://scipost.org/{source}"
    return f"https://arxiv.org/pdf/{source}", f"arXiv:{source}"


class Shelf:
    """The downloaded PDFs and the titles arXiv gives for them."""

    def __init__(self, folder, people):
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self.titles = self._ask_titles(sorted({
            p[0] for person in people.values() for p in person["papers"]
            if not p[0].startswith(("q-", "SciPost"))}))

    @staticmethod
    def _ask_titles(numbers):
        """Titles and authors of all arXiv papers in one request, as arXiv asks for."""
        if not numbers:
            return {}
        feed = ET.fromstring(download("https://export.arxiv.org/api/query?max_results=100&id_list="
                                      + ",".join(numbers)))
        found = {}
        for item in feed.findall(ATOM + "entry"):
            number = re.sub(r"v\d+$", "", item.find(ATOM + "id").text.split("/abs/")[1])
            names = [a.find(ATOM + "name").text for a in item.findall(ATOM + "author")]
            found[number] = (" ".join(item.find(ATOM + "title").text.split()), names)
        return found

    def get(self, source):
        """Path of the PDF, downloaded once."""
        path = self.folder / (source.replace("/", "_") + ".pdf")
        if not path.exists():
            data = download(address(source)[0])
            if not data.startswith(b"%PDF"):
                sys.exit(f"{source}: the site did not send a PDF (perhaps a bot check). Choose another paper.")
            path.write_bytes(data)
        return path

    def describe(self, source):
        """What a user knows of the paper."""
        title, names = self.titles.get(source, ("", []))
        who = f"{names[0]}{' et al.' if len(names) > 1 else ''}, \"{title}\", " if names else ""
        return who + address(source)[1]


def annotate(path, comments):
    """Add a highlight and a comment for each text, one on each of the first pages."""
    writer = PdfWriter()
    writer.append(PdfReader(path))
    for i, text in enumerate(comments):
        number = min(i, len(writer.pages) - 1)
        box = writer.pages[number].mediabox
        x, y = float(box.left) + 80, float(box.top) - 200 - 40 * i
        corners = ArrayObject([FloatObject(v) for v in (x, y + 14, x + 300, y + 14, x, y, x + 300, y)])
        writer.add_annotation(number, Highlight(rect=(x, y, x + 300, y + 14), quad_points=corners,
                                                highlight_color="ffff00"))
        writer.add_annotation(number, Text(text=text, rect=(x + 310, y, x + 330, y + 20), open=False))
    with open(path, "wb") as out:
        writer.write(out)


def add_extra(shelf, folder, kind, *values):
    """Write one awkward file; returns its line of the inventory."""
    name = values[-1]
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    if kind == "copy":
        shutil.copy(shelf.get(values[0]), path)
        return f"- `{name}`: probably a second download of {address(values[0])[1]} (you are not sure)"
    if kind == "v1":
        shutil.copy(shelf.get(values[0] + "v1"), path)
        return f"- `{name}`: the old first version of arXiv:{values[0]}; you also have the newer one"
    if kind == "si":
        title = shelf.titles.get(values[0], ("the paper",))[0]
        text_pdf(path, [["Supplementary Information for:", title, "S1. Details of the derivation",
                         "S2. Numerical methods", "Figure S1. Error estimates"]])
        return f"- `{name}`: the supplementary information of {address(values[0])[1]}"
    if kind == "notes":
        text_pdf(path, [["My notes", "Written by me.", "Open questions:", "1. check the sign convention",
                         "2. redo the numerics"]])
        return f"- `{name}`: your own typed notes, not a paper"
    if kind == "cut":
        data = shelf.get(values[0]).read_bytes()
        path.write_bytes(data[: len(data) // 3])
        return f"- `{name}`: a download you started on the train; you don't remember what it was"
    if kind == "html":
        path.write_text(WEB_PAGE, encoding="utf-8")
        return f"- `{name}`: you think you downloaded this journal paper last month"
    sys.exit(f"Unknown extra: {kind}")


def main(plan, base):
    """Make every user's folder anew inside ``base``."""
    people, base = json.loads(Path(plan).read_text(encoding="utf-8")), Path(base).resolve()
    shelf = Shelf(base / "downloads", people)
    for name, person in people.items():
        folder = base / name / "home" / person["folder"]
        if folder.exists():
            sys.exit(f"{folder} exists already: use a new base folder for a new run.")
        folder.mkdir(parents=True)
        lines = [f"# What {name} has in ~/{person['folder']}", "", f"Field: {person['field']}.", "",
                 "Files as named on disk, with what you know about each one:", ""]
        for source, file, comments in person["papers"]:
            path = folder / file
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(shelf.get(source), path)
            if comments:
                annotate(path, comments)
            lines.append(f"- `{file}`: {shelf.describe(source)}"
                         + ("; you highlighted and commented it earlier" if comments else ""))
        lines += [add_extra(shelf, folder, *extra) for extra in person.get("extras", [])]
        (base / name / "INVENTORY.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(name, len(list(folder.rglob("*.pdf"))), "PDFs")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
