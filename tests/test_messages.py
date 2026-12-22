"""Messages a physicist can read: plain words instead of Python's own errors.

Found by the simulated test users: "[Errno 2] No such file or directory", "HTTP 429",
"+ Add paper" that silently added no PDF, damaged downloads that looked like unidentified
papers, and a rescan that kept saying a replaced file was "no longer in papers/".
"""
import errno

import litlib.settings as settings
from helpers import blank_pdf
from litlib.messages import plain_error
from litlib.pdfs import damage, usable_title
from litlib.settings import NetworkError, ServiceBusyError

PAPER = {"10.1234/abc": ("Smith", 2020, "Quantum dynamics of spin chains")}


# --- plain_error ---------------------------------------------------------------------------

def test_busy_service_is_named():
    text = plain_error(ServiceBusyError("api.crossref.org"))
    assert text.startswith("Crossref is busy")
    assert "429" not in text and "Nothing was lost" in text


def test_unreachable_service_is_named():
    text = plain_error(NetworkError("export.arxiv.org: HTTP 500"))
    assert text.startswith("Could not reach arXiv")
    assert "internet" in text


def test_offline():
    assert "working offline" in plain_error(NetworkError("offline"))


def test_missing_file_names_the_file_and_the_next_step():
    err = FileNotFoundError(errno.ENOENT, "No such file or directory", "/x/papers/Smith2020.pdf")
    text = plain_error(err)
    assert "Smith2020.pdf" in text and "Rescan folder" in text
    assert "Errno" not in text and "/x/" not in text


def test_file_in_use():
    text = plain_error(PermissionError(errno.EACCES, "Permission denied", "C:/l/notes.md"))
    assert "notes.md" in text and "another program" in text


def test_program_reasons_pass_through():
    assert plain_error(ValueError("Type a DOI.")) == "Type a DOI."


def test_unexpected_error_reassures():
    text = plain_error(KeyError("files"))
    assert "Your library is safe" in text and "KeyError" in text


# --- damaged PDFs and junk titles ----------------------------------------------------------

def test_damage(tmp_path):
    whole = blank_pdf(tmp_path / "whole.pdf")
    assert damage(whole) == ""
    cut = tmp_path / "cut.pdf"
    cut.write_bytes(whole.read_bytes()[:-60])
    assert "incomplete" in damage(cut)
    page = tmp_path / "page.pdf"
    page.write_text("<!DOCTYPE html><html><body>Please verify you are human</body></html>")
    assert "not a PDF" in damage(page)


def test_usable_title():
    assert usable_title("Microsoft Word - draft_v3.docx") == "", "a file name: the PDF's own says as much"
    assert usable_title("gangfive-Sep15") == "" and usable_title("Superconductivity") == "Superconductivity"
    assert usable_title("untitled") == ""
    assert usable_title("x") == ""
    assert usable_title("Spin liquids in frustrated magnets") == "Spin liquids in frustrated magnets"


def test_damaged_pdf_is_marked_after_a_scan(library, fake_meta, scan, capsys):
    whole = blank_pdf(library / "papers" / "whole.pdf")
    (library / "papers" / "cut.pdf").write_bytes(whole.read_bytes()[:-60])
    whole.unlink()
    lib = scan()
    f = lib.records[0]["files"][0]
    assert "incomplete" in f["damaged"]
    assert "this PDF is damaged" in capsys.readouterr().out


# --- + Add paper tells what happened to the PDF --------------------------------------------

def _with_job(monkeypatch):
    job = {"notice": ""}
    monkeypatch.setattr(settings._job_local, "job", job, raising=False)
    return job


def test_add_with_pdf_but_no_arxiv_version_says_so(library, fake_meta, scan, monkeypatch):
    fake_meta.papers.update(PAPER)
    lib = scan()
    job = _with_job(monkeypatch)
    calls = []
    monkeypatch.setattr("litlib.library.adding.download_arxiv_pdf", lambda *a, **k: calls.append(a))
    key = lib.add("10.1234/abc", pdf=True)
    assert key and not calls
    assert "no arXiv version" in job["notice"] and "Rescan folder" in job["notice"]


def test_add_when_the_download_fails_keeps_the_paper(library, fake_meta, scan, monkeypatch):
    fake_meta.papers.update(PAPER)
    lib = scan()
    job = _with_job(monkeypatch)
    monkeypatch.setattr("litlib.library.adding.fetch_metadata",
                        lambda ids, info: {**fake_meta.fetch(ids, info), "arxiv": "2001.00001"})

    def busy(rid, folder=""):
        raise ServiceBusyError("export.arxiv.org")

    monkeypatch.setattr(lib, "get_pdf", busy)
    key = lib.add("10.1234/abc", pdf=True)
    assert any(r.get("key") == key for r in lib.records), "the paper is added all the same"
    assert "could not be downloaded" in job["notice"] and "arXiv is busy" in job["notice"]


# --- a replaced version is not reported missing --------------------------------------------

def test_new_version_under_the_old_name_is_not_reported_missing(library, fake_meta, scan, capsys):
    """v1 was put in the trash and v3 saved under the same name: v1 is not "no longer here"."""
    fake_meta.papers.update(PAPER)
    blank_pdf(library / "papers" / "paper.pdf", "10.1234/abc", keywords="v1")
    lib = scan()
    rec = lib.records[0]
    v1 = rec["files"][0]
    lib.trash_file(rec["id"], v1["sha1"], v1["folder"])
    blank_pdf(library / "papers" / v1["folder"] / v1["name"], "10.1234/abc", keywords="v3")
    scan()
    capsys.readouterr()
    lib = scan()
    out = capsys.readouterr().out
    assert "no longer in" not in out, out
    assert len([r for r in lib.records if r.get("doi") == "10.1234/abc"]) == 1
