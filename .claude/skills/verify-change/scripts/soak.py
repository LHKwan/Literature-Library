"""Random use of the running app, with changes outside and ``kill -9``: is anything ever lost?

    python soak.py --seeds 4 --seconds 50

Each seed gets its own copy of the demo library, offline. After every kill, and at the end:

- every PDF content there ever was still exists, in ``papers/`` or in the trash;
- every note is where the user left it, or waits in a file the page asks about;
- typed entries, links between notes and copied highlights are still there;
- ``library.bib`` has balanced braces, every paper, and no key twice;
- no request answered with an error of the program, and none without its secret.

When a user finds a loss that this script missed, imitate it here as a new action.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import shutil
import signal
import subprocess
import sys
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

from _shared import annotated, demo_copy, python_errors
from conftest import App
from helpers import text_pdf

ACTIONS = {}


def action(weight=1):
    """Register a function as something that may happen, ``weight`` times as often as the others."""
    def register(func):
        ACTIONS[func.__name__] = (func, weight)
        return func
    return register


def sha1(data):
    return hashlib.sha1(data).hexdigest()


class Soak:
    """One library under random use, and what must still be in it.

    Parameters
    ----------
    seed : int
        Decides every action.
    """

    def __init__(self, seed):
        self.rnd, self.root = random.Random(seed), demo_copy()
        self.pdfs = [p.read_bytes() for p in self.pdf_paths()]   # contents that must survive
        self.originals = list(self.pdfs)
        self.others = set()        # contents saved by "another program": Undo must spare them
        self.notes = {}            # paper id -> text that must be in its note
        self.loose = {}            # paper id -> text of a note file renamed outside
        self.entries, self.links, self.marks = {}, {}, {}
        self.theirs = {}           # paper id -> summary that "another computer" wrote into library.json
        self.attached = set()      # entries that became an attachment of another paper
        self.reused = set()        # keys given to another paper by hand
        self.problems, self.done, self.count, self.kills = {}, {}, 0, 0
        self.app = App(self.root)

    # --- helpers ----------------------------------------------------------------------------
    def pdf_paths(self):
        return [p for p in self.root.rglob("*.pdf") if "cache" not in p.parts]

    def problem(self, text):
        self.problems.setdefault(text, f"after {self.count} actions")

    def library(self):
        return self.app.call("/api/library")[1]

    def papers(self):
        return self.library()["papers"]

    def database(self):
        return json.loads((self.root / "library_tools" / "library.json").read_text(encoding="utf-8"))

    def call(self, name, body):
        """Send a request; an answer of 500 or more is a problem. Returns (status, answer)."""
        status, answer = self.app.call("/api/" + name, body)
        if status >= 500:
            self.problem(f"{name} answered {status}: {str(answer)[:150]}")
        return status, answer

    def rescan(self):
        """Rescan and wait until it is done."""
        job = self.call("job", {"type": "rescan"})[1].get("job")
        if job:
            self.app.wait_job(job)

    def path(self, paper, file):
        return self.root / "papers" / file["folder"] / file["name"]

    def note_path(self, paper):
        return self.root / "notes" / ((paper.get("key") or "_unidentified-" + paper["id"]) + ".md")

    def write_note(self, paper, text):
        status, _ = self.call("update", {"id": paper["id"], "fields": {
            "notes": text, "notes_version": paper.get("notes_version", "")}})
        if status == 200:
            self.notes[paper["id"]] = text
        return status == 200

    # --- the run ----------------------------------------------------------------------------
    def run(self, seconds):
        """Act for some seconds, check, and stop the app; returns the problems found."""
        names = [n for n, (_, weight) in ACTIONS.items() for _ in range(weight)]
        end = time.time() + seconds
        try:
            while time.time() < end:
                papers = self.papers()
                self.reused |= {p["key"] for p in papers if self.links.get(p.get("key"), p["id"]) != p["id"]}
                paper = self.rnd.choice(papers)
                file = self.rnd.choice(paper["files"]) if paper.get("files") else None
                name = self.rnd.choice(names)
                self.count += 1
                try:
                    ACTIONS[name][0](self, self.rnd, paper, file)
                    self.done[name] = self.done.get(name, 0) + 1
                except FileNotFoundError:   # moved outside since the app last looked
                    pass
            self.rescan()
            self.check("at the end")
            for error in python_errors(self.app.log.read_text(encoding="utf-8")):
                self.problem("Python error in the terminal: " + error)
        finally:
            self.app.stop()
        return self.problems

    def check(self, when):
        """Compare the library with what must be in it."""
        now = [p.read_bytes() for p in self.pdf_paths()]
        for content in self.pdfs:
            if not any(n.startswith(content) for n in now):
                self.problem(f"{when}: a PDF content is gone ({len(content)} bytes)")
        self._check_notes(when)
        self._check_records(when)
        self._check_bib(when)

    def _check_notes(self, when):
        from litlib.library.notes import decode_note
        papers = {p["id"]: p for p in self.papers()}
        for rid, text in self.notes.items():
            if rid in papers and text.strip() not in (papers[rid].get("notes") or ""):
                self.problem(f"{when}: note of {papers[rid].get('key')} lost: {text[:40]!r}")
        files = [*(self.root / "notes").glob("*.md"), *(self.root / "library_tools" / "trash").glob("*.md")]
        everything = " ".join(decode_note(p.read_bytes()) for p in files)
        for text in self.loose.values():
            if text.strip() not in everything:
                self.problem(f"{when}: renamed note is nowhere: {text[:40]!r}")

    def _check_records(self, when):
        found = self.library()
        papers = {p["id"]: p for p in found["papers"]}
        keys, old = {p.get("key") for p in papers.values()}, found.get("old_keys") or {}
        for rid, title in self.entries.items():
            if rid not in papers:
                self.problem(f"{when}: typed entry gone: {title}")
        for key, rid in self.links.items():
            known = key in keys or old.get(key) == rid
            if rid in papers and not known and rid not in self.attached and key not in self.reused:
                self.problem(f"{when}: link [[{key}]] leads nowhere")
        kept = [p.read_text(encoding="utf-8") for p in (self.root / "library_tools").glob("library*.json")]
        for rid, text in self.theirs.items():
            if rid in papers and not any(text in db for db in kept):
                self.problem(f"{when}: a change from another computer is nowhere: {text}")
        for rid, text in self.marks.items():
            if rid in papers and not any(m["note"] == text for m in papers[rid].get("noted") or []):
                self.problem(f"{when}: a highlight copied to the notes was forgotten")

    def _check_bib(self, when):
        bib = (self.root / "library.bib").read_text(encoding="utf-8")
        if bib.count("{") != bib.count("}"):
            self.problem(f"{when}: braces of library.bib")
        for paper in self.papers():
            if paper.get("key") and paper.get("state") == "ok" and "{" + paper["key"] + "," not in bib:
                self.problem(f"{when}: {paper['key']} is not in library.bib")
        keys = [r["key"].lower() for r in self.database()["papers"] if r.get("key")]
        if len(keys) != len(set(keys)):
            self.problem(f"{when}: a key twice")


# --- in the app: each takes the run, its random numbers, a paper and one of its files or None --
@action()
def note(s, rnd, paper, file):
    s.write_note(paper, f"note {s.count} $x^2$ é")


@action(3)
def link(s, rnd, paper, file):
    other = rnd.choice(s.papers())
    if other.get("key") and s.write_note(paper, f"see [[{other['key']}]] {s.count}"):
        s.links[other["key"]] = other["id"]


@action(3)
def fields(s, rnd, paper, file):
    s.call("update", {"id": paper["id"], "fields": rnd.choice([
        {"tags": [f"t{rnd.randrange(5)}", 'a, b{"']}, {"reading_status": rnd.choice(["read", "next"])},
        {"starred": True}, {"projects": [f"p{rnd.randrange(3)}"]}])})


@action(2)
def details(s, rnd, paper, file):
    s.call("edit_meta", {"id": paper["id"], "fields": rnd.choice(
        [{"title": f"T{{x}} & 100% {s.count}"}, {"key": f"K{rnd.randrange(4)}"}])})


@action()
def wrong_number(s, rnd, paper, file):
    s.call("update", {"id": paper["id"], "fields": {"doi": f"10.9999/typo{s.count}",
                                                    "arxiv": paper.get("arxiv", "")}})


@action(3)
def highlight(s, rnd, paper, file):
    if not file:
        return
    path = s.path(paper, file)
    new = annotated(path.read_bytes(), f"mine {s.count}")
    query = urllib.parse.urlencode({"id": paper["id"], **{k: file[k] for k in ("sha1", "folder", "name")}})
    status, _ = s.app.call("/api/save_pdf?" + query, raw=new)
    if status == 200:
        s.pdfs.append(new)
    elif status >= 500:
        s.problem(f"save_pdf answered {status}")


@action()
def undo_highlights(s, rnd, paper, file):
    if not file:
        return
    path = s.path(paper, file)
    before = path.read_bytes()
    status, _ = s.call("undo_edits", {"id": paper["id"], "sha1": file["sha1"], "folder": file["folder"]})
    if status == 200:   # the user's own highlights go, those of other programs stay
        after = path.read_bytes() if path.exists() else b""
        s.pdfs = [c for c in s.pdfs if c in s.others or c in s.originals
                  or not (before.startswith(c) and len(c) > len(after))]


@action()
def copy_highlight(s, rnd, paper, file):
    mark = {"page": rnd.randrange(1, 4), "rect": [s.count, 10, s.count + 50, 20], "note": f"n{s.count}"}
    if s.call("noted", {"id": paper["id"], "marks": [mark]})[0] == 200:
        s.marks[paper["id"]] = mark["note"]


@action()
def other_computer(s, rnd, paper, file):
    """OneDrive brings a library.json that another computer made from ours."""
    path, db = s.root / "library_tools" / "library.json", s.database()
    record = next((r for r in db["papers"] if r["id"] == paper["id"]), None)
    if record:
        record.update(summary=f"theirs {s.count}.", summary_source="manual")
        db["saves"] = f"{db.get('saves', '')} other:{s.count}".strip()
        new = path.with_name("incoming.tmp")
        new.write_text(json.dumps(db, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(new, path)
        s.theirs[paper["id"]] = record["summary"]


@action()
def trash(s, rnd, paper, file):
    if file:
        s.call("trash", {"id": paper["id"], "sha1": file["sha1"], "folder": file["folder"]})


@action(2)
def restore(s, rnd, paper, file):
    found = s.database()["trash"]
    if found:
        s.call("restore", {"file": rnd.choice(found)["file"]})


@action(2)
def files(s, rnd, paper, file):
    if not file:
        return
    ref = {"id": paper["id"], "sha1": file["sha1"], "folder": file["folder"]}
    name, more = rnd.choice([
        ("move_file", {"project": f"m{rnd.randrange(3)}"}), ("separate_file", {}),
        ("file_role", {"role": rnd.choice(["main", "si", "notes", "other", "correction"])})])
    s.call(name, {**ref, **more})


@action()
def attach(s, rnd, paper, file):
    other = rnd.choice(s.papers())
    if file and other["id"] != paper["id"] and paper["id"] not in s.notes:
        s.call("attach_to", {"id": paper["id"], "sha1": file["sha1"], "folder": file["folder"],
                             "target": other["id"], "kind": rnd.choice(["si", "notes", "other"])})
        s.attached.add(paper["id"])


@action(2)
def typed_entry(s, rnd, paper, file):
    values = {"kind": rnd.choice(["article", "book", "chapter", "talk", "dataset", "other"]),
              "title": rnd.choice(["Hand", "Größe & {x} 100% #", "$H$ of [[x]]", "<b>bold</b>"]) + f" {s.count}",
              "authors": rnd.choice(["Ann Smith; Bo Lee", "{LIGO Collaboration}", "Müller, K.", ""]),
              "year": rnd.choice(["2001", "", "1999"])}
    status, answer = s.call("new_entry", {"fields": values, "projects": ["p1"], "tags": ["t1"], "status": "next"})
    if status == 200:
        s.entries[answer["id"]] = values["title"]


@action()
def delete_entry(s, rnd, paper, file):
    if paper["id"] in s.entries and s.call("forget", {"id": paper["id"]})[0] == 200:
        for kept in (s.entries, s.notes, s.marks, s.loose):
            kept.pop(paper["id"], None)
        s.attached.add(paper["id"])


@action()
def rename_project(s, rnd, paper, file):
    s.call("rename_project", {"name": f"p{rnd.randrange(3)}", "to": rnd.choice(["p9", "p1", "P1", "a/b", "..", ""])})


@action(4)
def answer_question(s, rnd, paper, file):
    questions = [q for q in s.library()["questions"] if q["kind"] in ("pdf", "note")]
    if not questions:
        return
    q = rnd.choice(questions)
    if q["kind"] == "pdf":
        _, got = s.call("answer_pdf", {"id": q["id"], "folder": q["folder"], "name": q["name"],
                                       "answer": rnd.choice(["keep", "other"])})
        if got.get("job"):
            s.app.wait_job(got["job"])
        return
    reply = rnd.choice(["join", "join", "leave"]) if q["found"] else "gone"
    status, _ = s.call("answer_note", {"id": q["id"], "name": q["found"], "answer": reply})
    text = s.loose.get(q["id"])
    if status == 200 and reply == "join" and text:
        now = next((p for p in s.papers() if p["id"] == q["id"]), {})
        if text.strip() in (now.get("notes") or ""):
            s.notes[q["id"]] = s.loose.pop(q["id"])


@action()
def old_backup(s, rnd, paper, file):
    """Back to an earlier database: files and note texts stay, what was typed since may go."""
    found = s.app.call("/api/backups")[1].get("backups")
    if found and rnd.random() < .4 and s.call("restore_backup", {"name": rnd.choice(found)["name"]})[0] == 200:
        s.theirs.clear()   # they are in the backup of the state that was left
        for kept in (s.notes, s.loose, s.marks, s.entries, s.links):
            kept.clear()
        s.rescan()


@action()
def there_and_back(s, rnd, paper, file):
    """Back to an earlier database and forward again: PDFs keep their names, notes their text, papers added
    since their key and topics; and the state before comes back as it was."""
    s.rescan()
    found = s.app.call("/api/backups")[1].get("backups")
    if not found or s.library()["questions"]:   # what waits for an answer may change meanwhile
        return
    name = rnd.choice(found)["name"]
    then = {p["id"]: (p.get("key") or "").lower() for p in json.loads((s.root / "library_tools" / "backups" / name).read_text(encoding="utf-8"))["papers"]}

    def state():
        return {p["id"]: {k: p.get(k) for k in ("key", "title", "tags", "projects", "notes", "status")}
                for p in s.papers() if p.get("files")}

    def names():
        return sorted(str(p) for p in s.pdf_paths() if "trash" not in p.parts)
    before, files = state(), names()
    made = {b["name"] for b in found}
    if s.call("restore_backup", {"name": name})[0] != 200:
        return
    s.rescan()
    after = state()
    if names() != files:
        s.problem(f"going back to {name} renamed PDFs: {sorted(set(files) ^ set(names()))[:4]}")
    texts = [p.get("notes") or "" for p in s.papers()]
    for rid, was in before.items():
        if (was["notes"] or "").strip() and not any(was["notes"].strip() in t for t in texts):
            s.problem(f"going back to {name} lost the notes of {was['key']}")
        if (was["key"] or "").lower() in then.values() and rid in after:   # it was another paper's then: this one gets a new key
            was = {**was, "key": after[rid]["key"]}
        if rid not in then and rid in after and after[rid] != was:
            s.problem(f"going back to {name} changed {was['key']}, added since: {after[rid]}")
    here = next((b["name"] for b in reversed(s.app.call("/api/backups")[1]["backups"]) if b["name"] not in made), None)
    if here is None:
        s.problem("going back made no backup of the present state")
    elif s.call("restore_backup", {"name": here})[0] == 200:
        s.theirs.clear()
        s.rescan()
        now = state()
        lost = {was["key"]: (was, now.get(rid)) for rid, was in before.items() if now.get(rid) != was}
        if lost:
            s.problem(f"back to {name} and forward again: {str(lost)[:300]}")
        if names() != files:
            s.problem(f"forward again after {name} renamed PDFs: {sorted(set(files) ^ set(names()))[:4]}")


@action()
def without_secret(s, rnd, paper, file):
    for path in ("/", "/api/library", "/library.bib"):
        if s.app.call(path, cookie="x=1")[0] not in (401, 403, 404):
            s.problem("open without the secret: " + path)


# --- outside the app --------------------------------------------------------------------------
@action(3)
def edited_outside(s, rnd, paper, file):
    if file:
        path = s.path(paper, file)
        new = annotated(path.read_bytes(), f"laptop {s.count}")
        path.write_bytes(new)
        s.pdfs.append(new)
        s.others.add(new)


@action(2)
def renamed_outside(s, rnd, paper, file):
    if file:
        path = s.path(paper, file)
        path.rename(path.with_name(f"r{s.count}.pdf"))


@action(2)
def swapped_outside(s, rnd, paper, file):
    """Two PDFs exchange their names: each paper must keep its own PDF."""
    other = rnd.choice(s.papers())
    if not file or not other.get("files") or other["id"] == paper["id"]:
        return
    file2 = rnd.choice(other["files"])
    one, two = s.path(paper, file), s.path(other, file2)
    mine, theirs = one.read_bytes(), two.read_bytes()
    if mine == theirs or sha1(mine) != file["sha1"] or sha1(theirs) != file2["sha1"]:
        return   # also edited since the app last looked: it cannot know which is which
    between = one.with_suffix(".tmp")
    one.rename(between)
    two.rename(one)
    between.rename(two)
    s.rescan()
    now = {p["id"]: [s.path(p, f).read_bytes() for f in p["files"]] for p in s.papers()}
    if mine not in now.get(paper["id"], []) or theirs not in now.get(other["id"], []):
        s.problem(f"swapped names: {paper.get('key')} or {other.get('key')} lost its PDF to the other")


@action()
def replaced_outside(s, rnd, paper, file):
    """Another paper saved under the name: the app must ask, not take it for the same paper."""
    if not file or [f["sha1"] for f in paper["files"]].count(file["sha1"]) > 1:
        return   # with an identical copy beside it, the paper keeps that one and the new PDF is a new paper
    path = s.path(paper, file)
    old = path.read_bytes()
    if sha1(old) != file["sha1"]:
        return
    lines = [" ".join("".join(rnd.sample("abcdefghiklmnoprstuvw", 7)) for _ in range(9)) for _ in range(12)]
    text_pdf(path, [[f"Replacement Paper Number {s.count}", *lines]])
    now = [p.read_bytes() for p in s.pdf_paths()]   # the old content is gone by the user's own hand
    s.pdfs = [c for c in s.pdfs if not old.startswith(c) or any(n.startswith(c) for n in now)]
    s.pdfs.append(path.read_bytes())
    s.rescan()
    if not any(q["kind"] == "pdf" and (q["folder"], q["name"]) == (file["folder"], file["name"])
               for q in s.library()["questions"]):
        s.problem(f"no question about a replaced PDF ({file['name']})")


@action(2)
def note_written_outside(s, rnd, paper, file):
    path, text = s.note_path(paper), f"étude ü {s.count}"
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(text.encode(rnd.choice(["latin-1", "utf-16", "utf-8-sig", "utf-8"])))
    s.notes[paper["id"]] = text


@action(3)
def note_moved_outside(s, rnd, paper, file):
    path = s.note_path(paper)
    if not paper.get("notes") or not path.exists():
        return
    what = rnd.choice(["rename", "delete", "copy"])
    if what == "rename":
        path.rename(path.with_name(f"ren{s.count}.md"))
        s.loose[paper["id"]] = s.notes.pop(paper["id"], None) or paper["notes"]
    elif what == "delete":
        path.unlink()
        s.notes.pop(paper["id"], None)
    else:
        shutil.copy(path, path.with_name(f"{path.stem}-OFFICE{s.count}.md"))
    if rnd.random() < .5:
        s.rescan()


@action()
def rescan(s, rnd, paper, file):
    s.call("job", {"type": "rescan"})   # goes on while the next actions happen


@action(2)
def kill(s, rnd, paper, file):
    """End the program as a power cut would, often in the middle of a rescan; start it again."""
    if rnd.random() < .5:
        s.call("job", {"type": "rescan"})
        time.sleep(rnd.random() * .3)
    s.app.proc.send_signal(getattr(signal, "SIGKILL", signal.SIGTERM))
    s.app.proc.wait()
    for marker in s.root.rglob(".app_port"):
        marker.unlink()
    s.app = App(s.root)
    s.kills += 1
    s.check(f"kill {s.kills}")


def one(seed, seconds):
    """Run one seed, print what happened, and return True if nothing was wrong."""
    soak = Soak(seed)
    problems = soak.run(seconds)
    print(f"seed {seed}: {soak.count} actions of {len(soak.done)} kinds, {soak.kills} kills, "
          f"{len(problems)} problems" + (f"  (library kept: {soak.root})" if problems else ""))
    for text, when in list(problems.items())[:10]:
        print(f"  - {text}  [{when}]")
    if not problems:
        shutil.rmtree(soak.root.parent, ignore_errors=True)
    return not problems


def main():
    """Run the seeds side by side, each in a process of its own."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, default=4, help="how many random users")
    parser.add_argument("--first", type=int, default=1, help="number of the first seed")
    parser.add_argument("--seconds", type=float, default=50, help="how long each one goes on")
    parser.add_argument("--one", type=int, help=argparse.SUPPRESS)
    options = parser.parse_args()
    if options.one is not None:
        sys.exit(not one(options.one, options.seconds))

    def start(seed):
        return subprocess.run([sys.executable, __file__, "--one", str(seed), "--seconds", str(options.seconds)],
                              capture_output=True, text=True)
    with ThreadPoolExecutor(min(options.seeds, os.cpu_count() or 2)) as pool:
        runs = list(pool.map(start, range(options.first, options.first + options.seeds)))
    for run in runs:
        print((run.stdout + run.stderr[-1500:]).strip())
    sys.exit(any(run.returncode for run in runs))


if __name__ == "__main__":
    main()
