"""Use one version of the program at random and write down all it answers and stores.

    python random_use.py LIBRARY_TOOLS OUT SEED STEPS

``compare.py`` runs this for two versions with the same seed and compares the two files. The
library is made up, the internet is replaced by ``_services.py``, and times, addresses and
random names are taken out of the log.
"""
from __future__ import annotations

import contextlib
import hashlib
import http.client
import io
import json
import os
import random
import re
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import quote, urlencode

import _services
from _shared import annotated, fixed_names
from helpers import text_pdf

_sleep = time.sleep
ACTIONS = {}
NO_FILE = {"sha1": "x", "folder": "", "name": ""}
ROUTES = ("update edit_meta new_entry set_renaming set_bibtex_style set_macros set_journal_names set_watch dismiss "
          "rename_project set_title set_color update_many note_file open_note forget keep_link keep_both "
          "trash file_role attach_to separate_file summary_prompt set_summaries answer_pdf answer_note "
          "noted undo_edits restore purge move_file restore_backup job place ask ask_prompt ai "
          "nothing bye bib_preview bib_import").split()


def action(weight=1):
    """Register a function as something a user may do, ``weight`` times as often as the others."""
    def register(func):
        ACTIONS[func.__name__] = (func, weight)
        return func
    return register


class User:
    """A library in a temporary folder, the program serving it, and one random user.

    Parameters
    ----------
    tools : Path
        The ``library_tools`` folder of the version to run.
    seed : int
        Decides the papers and every step.
    """

    def __init__(self, tools, seed):
        self.tmp = Path(tempfile.mkdtemp(prefix="litlib-use-"))
        self.root = self.tmp / "Library"
        self.rnd, self.log, self.serial = random.Random(seed * 7 + 1), [], 0
        self._prepare_python(tools, seed)
        import build_library as program
        import litlib
        from litlib import server
        if Path(tools).resolve() not in Path(litlib.__file__).resolve().parents:
            sys.exit(f"The program was taken from {litlib.__file__}, not from {tools}")
        self.services = _services.Services(seed, text_pdf(self.tmp / "any.pdf", [["A paper"]]).read_bytes())
        self.services.install()
        server.vscode_installed = lambda: False
        server.open_with_default_app = lambda path: self.log.append("OPEN " + Path(path).name)
        self._fill_library()
        self.said = io.StringIO()
        with contextlib.redirect_stdout(self.said):
            self.lib = program.Library(self.root, self.root / "library_tools")
        self.server = server.AppServer(0, self.lib)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.port = self.server.server_address[1]
        self.cookie = self.server.access.set_cookie().split(";")[0]

    def _prepare_python(self, tools, seed):
        """No keys, no waiting, and the same "random" names in both versions."""
        os.environ["LITLIB_CONFIG_DIR"] = str(self.tmp / "config")
        for name in ("GEMINI_API_KEY", "ANTHROPIC_API_KEY"):
            os.environ.pop(name, None)
        fixed_names(seed)
        time.sleep = lambda s: _sleep(0 if s >= .3 else s)
        sys.path.insert(0, str(tools))

    def _fill_library(self):
        (self.root / "library_tools").mkdir(parents=True)
        (self.root / "papers" / "proj" / "sub").mkdir(parents=True)
        for i in range(12):
            folder = self.rnd.choice(["papers", "papers/proj", "papers/proj/sub", "."])
            known = self.rnd.random() < .85
            self.pdf(self.root / folder / f"f{i}.pdf",
                     self.rnd.randrange(len(self.services.papers)) if known else None)

    def pdf(self, path, number=None):
        """Write a PDF of made-up paper ``number``, or of one nobody knows."""
        self.serial += 1
        rnd = self.rnd
        title, doi, arxiv = (self.services.papers[number] if number is not None
                             else (" ".join(rnd.sample(_services.WORDS, 5)), "", ""))
        head = [title]
        if rnd.random() < .2:
            head = rnd.choice([[title, "Supplementary Material"], ["Supplemental Material for", title]])
        head.append(f"S. Das Sarma and J. Garcia, Institute {self.serial}")
        if doi and rnd.random() < .7:
            head.append("DOI: " + doi)
        if arxiv and rnd.random() < .7:
            head.append(f"arXiv:{arxiv}v{rnd.randrange(1, 4)} [quant-ph] 1 Jan 2020")
        body = random.Random(self.serial if number is None else number)
        text = [" ".join(body.choice(_services.WORDS) for _ in range(9)) for _ in range(12)]
        return text_pdf(path, [[x.encode("ascii", "replace").decode() for x in head] + text])

    # --- talking to the program -------------------------------------------------------------
    def clean(self, text):
        """Take out what differs between any two runs: folders, ports, secrets, times."""
        for value, name in ((quote(str(self.tmp)), "TMP"), (str(self.tmp), "TMP"),
                            (self.server.token, "TOKEN"), (self.server.access.key, "KEY"),
                            (f":{self.port}", ":PORT"), (f"library_{self.port}", "library_PORT")):
            text = text.replace(value, name)
        for pattern, name in (
                (r'"library": "[0-9a-f]{12,32}"', "LIBRARY"),
                (r'("?(?:mtime|notes_version|version)"?: ?)("\d[^"]*"|\d+)', r"\1T"),
                (r',\n  "saves": "[^"]*"', ""), (r'"seen": "\w+:\d+"', "SEEN"),   # name the run of the app
                (r"\d{8}-\d{6}(_\d+)?", "STAMP"), (r"\.renaming_\d+", "RENAMING"),
                (r"\d{4}-\d\d-\d\d[ T]\d\d:\d\d(:\d\d)?", "WHEN"),
                (r"\d\d? \w+ 20\d\d,? \d\d:\d\d", "WHEN")):
            text = re.sub(pattern, name, text)
        return text

    def ask(self, method, path, body=None, raw=None, token=True, headers=None):
        """Send one request, write the answer down, and return it decoded."""
        data = raw if raw is not None else None if body is None else json.dumps(body)
        send = {"Cookie": self.cookie, **({"X-Token": self.server.token} if token else {}), **(headers or {})}
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        connection.request(method, path, data, send)
        answer = connection.getresponse()
        got = answer.read()
        connection.close()
        text = got.decode("utf-8", "replace")
        if len(got) > 3e6 or got.startswith((b"%PDF", b"\x89PNG")):
            text = hashlib.sha1(got).hexdigest()
        if path.split("?")[0] in ("/", "/index.html"):   # the page's own code may change
            text = re.sub(r"<(script|style)>.*?</\1>", "", text, flags=re.S)
        heads = [(k, v) for k, v in answer.getheaders() if k not in ("Date", "Content-Length")]
        self.log.append(self.clean(f"{method} {path} {json.dumps(body)} -> {answer.status} {heads} {text}"))
        try:
            return json.loads(got)
        except ValueError:
            return {}

    def post(self, name, body):
        return self.ask("POST", "/api/" + name, body)

    def wait(self):
        """Wait until no task runs; returns nothing."""
        end = time.time() + 60
        while self.server.jobs.busy() and time.time() < end:
            _sleep(.005)

    def finish(self, answer):
        """Wait for the task an answer names; returns its result, or None without a task."""
        if not isinstance(answer, dict) or not answer.get("job"):
            return None
        self.wait()
        return self.ask("GET", "/api/job/" + answer["job"]).get("result")

    def job(self, kind, **values):
        return self.finish(self.post("job", {"type": kind, **values}))

    def write_state(self):
        """Write down the database, library.bib, and every file with its checksum."""
        self.log.append(self.clean((self.root / "library_tools" / "library.json").read_text(encoding="utf-8")))
        self.log.append((self.root / "library.bib").read_text(encoding="utf-8"))
        files = {p.relative_to(self.root).as_posix():
                 hashlib.sha1(p.read_bytes()).hexdigest() if p.suffix in (".pdf", ".md", ".txt", ".png") else ""
                 for p in self.root.rglob("*") if p.is_file() and not p.name.startswith(".")}
        self.log.append(self.clean(json.dumps(files, sort_keys=True)))

    # --- the random user --------------------------------------------------------------------
    def step(self, number):
        """Do one random thing."""
        rnd = self.rnd
        self.number, self.now = number, self.lib.rows()
        self.paper, self.other = rnd.choice(self.now["papers"]), rnd.choice(self.now["papers"])
        self.file = rnd.choice(self.paper["files"]) if self.paper["files"] else None
        self.ref = {"id": self.paper["id"], **{k: (self.file or NO_FILE)[k] for k in NO_FILE}}
        self.disk = self.root / "papers" / self.ref["folder"] / self.ref["name"]
        self.on_disk = bool(self.file) and self.disk.exists()
        self.known = rnd.choice(self.services.papers)
        name = rnd.choice([n for n, (_, weight) in ACTIONS.items() for _ in range(weight)])
        self.log.append(f"--- {number} {name} {self.paper['id']}")
        ACTIONS[name][0](self, rnd)
        self.wait()
        self.log.append(self.clean(json.dumps(self.lib.rows(), sort_keys=True)))
        if number % 5 == 0:
            self.write_state()
        self.log += self.services.asked
        self.services.asked.clear()
        self.log.append(self.clean(self.said.getvalue()))
        self.said.seek(0)
        self.said.truncate()

    def update(self, **fields):
        return self.post("update", {"id": self.paper["id"], "fields": fields})

    def note_path(self):
        return self.root / "notes" / ((self.paper["key"] or "_unidentified-" + self.paper["id"]) + ".md")


# --- what a user may do; each takes the user and its random numbers -------------------------
@action()
def note(u, rnd):
    text = rnd.choice(["", "x [[%s]] $a_1$\nline" % u.other["key"], f"café {u.number}"])
    u.update(notes=text, **rnd.choice([{}, {"notes_version": u.paper["notes_version"]},
                                       {"notes_version": "old"}]))


@action()
def link(u, rnd):
    u.update(notes="see [[%s]]" % u.other["key"])


@action()
def tags(u, rnd):
    u.update(tags=rnd.choice([["a", "B b"], "x, y", []]),
             projects=rnd.choice([["proj"], ["new p"], ["a/b"], []]),
             reading_status=rnd.choice(["read", "next", "", "odd"]))


@action()
def many(u, rnd):
    papers = rnd.sample(u.now["papers"], min(3, len(u.now["papers"])))
    u.post("update_many", {"ids": [p["id"] for p in papers], "changes": rnd.choice(
        [{"add_tags": ["m"]}, {"remove_tags": ["A"]}, {"inbox": False}, {"starred": True}, {"x": 1}])})


@action()
def star(u, rnd):
    u.update(starred=True, locked=rnd.random() < .3)


@action()
def summary(u, rnd):
    u.update(summary=rnd.choice(["", "mine "]))


@action()
def references(u, rnd):
    u.job("references") if rnd.random() < .6 else u.ask("GET", "/api/map")


@action()
def arxiv_watch(u, rnd):
    if rnd.random() < .5:
        u.post("set_watch", {"on": rnd.random() < .8, "words": rnd.choice(["spin lattice gauge", "", "x" * 200]),
                             "authors": rnd.choice(["", "A Yu Kitaev"]), "categories": rnd.choice(["", "quant-ph", "zz"])})
    elif rnd.random() < .7:
        u.job("arxiv_watch")
    else:
        u.post("dismiss", {"papers": rnd.sample([a for _, _, a in u.services.papers if a], 3), "back": rnd.random() < .3})


@action()
def annotated_bibliography(u, rnd):
    u.post("annotated", {"ids": [p["id"] for p in rnd.sample(u.now["papers"], min(3, len(u.now["papers"])))], "form": rnd.choice(["markdown", "latex"]), "whole": rnd.random() < .5,
                         "parts": rnd.sample(["summary", "notes", "abstract"], rnd.randint(0, 3)), "title": rnd.choice(["", "a/b: c", "x" * 300])})


@action(3)
def save_pdf(u, rnd):
    if not u.on_disk:
        return
    data = u.disk.read_bytes() if rnd.random() < .8 else u.services.any_pdf
    if rnd.random() < .3:   # another program saved it meanwhile
        u.disk.write_bytes(annotated(u.disk.read_bytes(), f"other{u.number}"))
    u.ask("POST", "/api/save_pdf?" + urlencode(u.ref), raw=annotated(data, f"mine{u.number}"))


@action()
def trash(u, rnd):
    u.post("trash", u.ref)


@action()
def restore(u, rnd):
    if u.now["trash"]:
        u.post("restore", {"file": rnd.choice(u.now["trash"])["file"]})


@action()
def purge(u, rnd):
    if u.now["trash"]:
        name = rnd.choice(u.now["trash"])["file"]
        u.post("purge", rnd.choice([{"file": name}, {"files": [name]}, {"files": []}]))


@action()
def one_file(u, rnd):
    route = rnd.choice(["forget", "keep_link", "keep_both", "separate_file", "undo_edits",
                        "note_file", "open_note"])
    u.post(route, u.ref)


@action()
def role(u, rnd):
    u.post("file_role", {**u.ref, "role": rnd.choice(["main", "si", "notes", "correction", "bad"])})


@action()
def attach_to(u, rnd):
    u.post("attach_to", {**u.ref, "target": u.other["id"], "kind": rnd.choice(["main", "si", "other", "bad"])})


@action()
def attach_pdf(u, rnd):
    path = u.disk if u.on_disk and rnd.random() < .3 else u.pdf(u.tmp / "up.pdf", rnd.choice([None, 3]))
    values = {"id": u.paper["id"], "kind": rnd.choice(["si", "main", "notes", "zz"]),
              "name": rnd.choice(["a b?.pdf", "SI.PDF", "../../x", ""])}
    u.ask("POST", "/api/attach_pdf?" + urlencode(values), raw=path.read_bytes())


@action()
def entry(u, rnd):
    u.post("new_entry", {"tags": ["t"], "projects": ["q"], "fields": {
        "title": f"Typed {u.number}", "authors": "Das Sarma, S.\nJ. Ignacio Cirac\n{LIGO Collaboration}",
        "year": rnd.choice(["2001", "x"]), "kind": rnd.choice(["thesis", "book", "talk", "article"])}})


@action(2)
def edit(u, rnd):
    fields = rnd.choice([{"title": "T {x} & 1%"}, {"authors": "S. Das Sarma"}, {"year": "19999"},
                         {"doi": "https://doi.org/" + (u.other["doi"] or "10.1/z")}, {"doi": "doi: bad"},
                         {"not_paper": True}, {"journal": "Physical Review B", "volume": "3"}, {"url": "ftp"},
                         {"key": f"K{rnd.randrange(5)}"}, {"key": "a b"}, {"key": u.other["key"]}])
    u.post("edit_meta", {"id": u.paper["id"], "fields": fields})


@action(3)
def settings(u, rnd):
    route, values = rnd.choice([
        ("set_color", {"kind": rnd.choice(["project", "topic", "zz"]), "name": "proj",
                       "color": rnd.choice(["#123456", "", "red"])}),
        ("set_title", {"title": rnd.choice(["", "My library"])}),
        ("set_renaming", {"policy": rnd.choice(["all", "keep_mine", "off", "x"])}),
        ("set_bibtex_style", {"changes": rnd.choice([{}, {"eprint": False}, {"zz": 1}, None])}),
        ("set_macros", {"macros": rnd.choice([r"\newcommand{\ket}[1]{|#1\rangle}", "", "x"])}),
        ("set_journal_names", {"style": rnd.choice(["full", "abbreviated", "z"])}),
        ("ai", rnd.choice([{}, {"provider": "none"}, {"provider": "zz"}])),
        ("seen_changes", {})])
    u.post(route, values)


@action()
def project(u, rnd):
    u.post("rename_project", {"name": rnd.choice(["proj", "new p", "q", "zz"]),
                              "to": rnd.choice(["proj", "q", "a:b", f"P{u.number}"])})


@action()
def move(u, rnd):
    u.post("move_file", {**u.ref, "project": rnd.choice(["proj", "PROJ", "con", f"n{rnd.randrange(3)}"])})


@action(2)
def answer(u, rnd):
    if not u.now["questions"]:
        return
    q = rnd.choice(u.now["questions"])
    if q["kind"] == "pdf":
        u.finish(u.post("answer_pdf", {"id": q["id"], "folder": q["folder"], "name": q["name"],
                                       "answer": rnd.choice(["keep", "other", "zz"])}))
    elif q["kind"] == "note":
        u.post("answer_note", {"id": q["id"], "name": q["found"],
                               "answer": rnd.choice(["join", "leave", "gone", "x"])})


@action()
def noted(u, rnd):
    marks = rnd.choice([[{"page": 1, "rect": [1, 2, 3, 4], "note": "n"}], "x", None])
    u.post("noted", {"id": u.paper["id"], "marks": marks})


@action()
def backup(u, rnd):
    found = u.ask("GET", "/api/backups").get("backups")
    if found and rnd.random() < .5:
        u.post("restore_backup", {"name": found[-1]["name"]})
        u.job("rescan")


@action()
def import_list(u, rnd):
    lines = []
    for title, doi, arxiv in rnd.sample(u.services.papers, 4):
        title = title.strip().replace("\n", " ")
        lines.append(f"- [{title}](https://" + (f"doi.org/{doi})" if doi else f"arxiv.org/abs/{arxiv})"))
    found = u.job("import_preview", text="\n".join(
        ["# Topic one", "Now", *lines, "Someday", "- 10.1/none", "- nothing here", ""]))
    if found:
        u.job("import_commit", items=[
            {**item, "tags": ["imported"], "projects": rnd.choice([[], ["proj"], ["a?b"]]),
             "status": "next", "include": rnd.random() < .8} for item in found["items"]])


@action()
def import_bib(u, rnd):
    entries = [f"@article{{{rnd.choice([f'own{rnd.randrange(9)}', '9x', ''])},\n title = {{{{{title}}}}}, author = {{Smith, A. and M{{\\\"u}}ller, B.}}, "
               f"year = {rnd.randint(1990, 2025)}, doi = {{{doi}}}, eprint = {{{arxiv}}}, archiveprefix = {{arXiv}}, keywords = {{a b, c}}, "
               f"mendeley-groups = {{G/1}}, annote = {{Note {n}}}, file = {{PDF:files/{n}.pdf:application/pdf;:{u.disk}:PDF}}\n}}"
               for n, (title, doi, arxiv) in enumerate(rnd.sample(u.services.papers, 3))]
    text = "\n".join([*entries, f"@book{{b, title={{A book {rnd.randrange(3)}}}, year=2001}}", "@misc{broken, title={x"])
    found = u.post("bib_preview", {"text": text})
    if not found.get("items"):
        return
    out = u.post("bib_import", {"text": text, "choices": {
        "skip": [i for i in range(len(found["items"])) if rnd.random() < .2], "topics": ["a-b"], "groups": rnd.random() < .5,
        "projects": rnd.choice([[], ["proj"], ["a?b"]]), "own_keys": rnd.random() < .5}})
    for f in out.get("files") or []:
        if not f["here"] and rnd.random() < .7:
            values = {"id": f["id"], "name": f["name"], "about": rnd.choice(["Full Text PDF", "Supplementary"]), **rnd.choice([{}, {"keep": 1}])}
            u.ask("POST", "/api/attach_imported?" + urlencode(values), raw=u.pdf(u.tmp / "up.pdf", rnd.choice([None, 3])).read_bytes())
    if rnd.random() < .8:   # else the page was closed before it came to this
        u.job("complete_import", files=[f for f in out.get("files") or [] if f["here"]], keep_names=rnd.random() < .5)


@action(2)
def add(u, rnd):
    title, doi, arxiv = u.known
    text = rnd.choice([doi or arxiv, "https://arxiv.org/abs/" + (arxiv or "2001.00001"), title,
                       "10.5281/zenodo.123", "nonsense"])
    u.job("add", text=text, folder=rnd.choice(["", "proj", "x/y", "a:b"]), pdf=rnd.random() < .5,
          tags=["added"], status="next")


@action()
def get_pdf(u, rnd):
    u.job("get_pdf", id=u.paper["id"], folder=rnd.choice(["", "proj", "../.."]),
          replaces=rnd.choice(["", u.ref["sha1"]]))


@action()
def get_free_pdf(u, rnd):
    u.job("get_free_pdf", id=u.paper["id"], folder=rnd.choice(["", "proj", "../.."]))


@action(2)
def wrong_paper(u, rnd):
    _, doi, arxiv = u.known
    fields = {"doi": rnd.choice([doi, u.paper["doi"], "https://doi.org/" + doi, ""]),
              "arxiv": rnd.choice([arxiv, u.paper["arxiv"], "", "arXiv:" + arxiv])}
    u.finish(u.post("update", {"id": u.paper["id"], "fields": fields, "merge": rnd.random() < .5}))


@action()
def summaries(u, rnd):
    mine, both = [u.paper["id"]], [u.paper["id"], u.other["id"]]
    u.post("summary_prompt", {"ids": rnd.choice([mine, both, "placeholders", [], ["zz"]])})
    u.post("ask_prompt", {"id": u.paper["id"], "sha1": rnd.choice(["", u.ref["sha1"], "zz"]),
                          "question": "why?", "first": rnd.choice([1, 2, "x"])})
    u.post("set_summaries", {"items": rnd.choice([[{"id": u.paper["id"], "summary": "chat"}], [{}], "x"])})
    u.job("summarize", ids=rnd.choice([mine, [], "placeholders"]))
    u.post("ask", {"id": u.paper["id"], "question": "q"})


@action(3)
def bad_request(u, rnd):
    mine = u.paper["id"]
    u.post(rnd.choice(ROUTES), rnd.choice([
        {}, {"id": "zz"}, {"id": mine}, {"id": mine, "sha1": "zz"}, {"id": mine, "fields": 3},
        {"type": "zz"}, {"type": "get_pdf"}, {"name": 5, "id": 7}, {"file": "zz"}, {"files": ["zz"]},
        {k: u.ref[k] for k in ("id", "sha1", "folder")}, [1]]))


@action(2)
def rescan(u, rnd):
    u.job("rescan", keep_names=rnd.random() < .2, refresh=rnd.random() < .3)


@action(8)
def outside_pdf(u, rnd):
    """Another program moves, deletes, edits, swaps or replaces a PDF."""
    if not u.on_disk:
        return
    what = rnd.choice(["move", "delete", "edit", "swap", "replace"])
    if what == "move":
        folder = u.root / "papers" / rnd.choice(["", "moved"])
        folder.mkdir(exist_ok=True)
        u.disk.rename(folder / f"r{u.number}.pdf")
    elif what == "delete":
        u.disk.unlink()
    elif what == "edit":
        u.disk.write_bytes(annotated(u.disk.read_bytes(), f"laptop{u.number}"))
    elif what == "swap" and u.other["files"]:
        file = u.other["files"][0]
        path = u.root / "papers" / file["folder"] / file["name"]
        if path.exists() and path != u.disk:
            mine, theirs = u.disk.read_bytes(), path.read_bytes()
            u.disk.write_bytes(theirs)
            path.write_bytes(mine)
    elif what == "replace" and rnd.random() < .3:
        u.disk.write_bytes(b"%PDF-1.4 broken")
    elif what == "replace":
        u.pdf(u.disk, rnd.randrange(len(u.services.papers)))


@action(3)
def outside_note(u, rnd):
    """Another program writes, renames, deletes or copies a note."""
    path, what = u.note_path(), rnd.choice(["write", "rename", "delete", "copy"])
    if what == "write":
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(f"outside {u.number} é".encode(rnd.choice(["utf-8", "latin-1", "utf-16"])))
    elif path.exists() and what == "rename":
        path.rename(path.with_name(f"gone{u.number}.md"))
    elif path.exists() and what == "delete":
        path.unlink()
    elif path.exists():
        shutil.copyfile(path, path.with_name(path.stem + " (conflicted copy).md"))


@action()
def old_checks(u, rnd):
    """Let the yearly and weekly checks of the records be due."""
    for record in u.lib.records:
        if rnd.random() < .5:
            field = rnd.choice(["checked", "versions_checked", "notices_on"])
            record[field] = rnd.choice(["2020-01-01", "junk", ""])
        if rnd.random() < .1:
            record["meta_v"] = 0
    u.job("rescan")


@action(2)
def read(u, rnd):
    u.ask("GET", "/api/search?q=" + quote(" ".join(rnd.sample(_services.WORDS, 2))))
    u.post("place", {"id": u.paper["id"], "pdf": u.ref["name"], "place": {"page": 3}})
    u.ask("GET", "/api/place?" + urlencode({"id": u.paper["id"], "pdf": u.ref["name"]}))
    u.ask("GET", "/api/pdf_state?" + urlencode(u.ref))
    u.ask("GET", "/api/note?id=" + u.paper["id"])
    u.job("find", text=u.known[0])


@action()
def addresses(u, rnd):
    """Pages, files, and requests that must be refused."""
    pdf = "/papers/" + quote("/".join(filter(None, (u.ref["folder"], u.ref["name"]))))
    for path in ("/", pdf, "/papers/none.pdf", "/x", "/?key=zz", "/reader", "/ping", "/api/zz",
                 "/api/job/zz", "/api/note"):
        u.ask("GET", path)
    u.ask("GET", "/api/library", token=False)
    u.ask("GET", "/", headers={"Cookie": ""})
    u.ask("GET", "/", headers={"Host": "evil"})


def main(tools, out, seed, steps):
    """Run ``steps`` random steps and write the log to ``out``."""
    user = User(Path(tools).resolve(), seed)
    try:
        with contextlib.redirect_stdout(user.said):
            user.job("rescan")
            for number in range(steps):
                user.step(number)
            user.ask("GET", "/api/library")
            user.write_state()
        Path(out).write_text("\n".join(user.log), encoding="utf-8")
    finally:
        shutil.rmtree(user.tmp, ignore_errors=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
