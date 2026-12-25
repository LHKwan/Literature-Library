"""PDFs and projects: what the second round of test users of 25 December 2026 found."""
import hashlib
import io

import pytest

from helpers import text_pdf
from litlib import metadata, pdfs
from litlib.metadata import UnsafePDF, check_pdf
from litlib.pdfs import needs_password, read_pdf
from pypdf import PdfReader, PdfWriter


def encrypted(path, user, owner="owner"):
    """Encrypt a PDF in place (RC4, which pypdf can do without another package)."""
    writer = PdfWriter()
    writer.append(PdfReader(io.BytesIO(path.read_bytes())))
    writer.encrypt(user, owner_password=owner, algorithm="RC4-128")
    writer.write(str(path))
    return path


@pytest.fixture
def pdf(tmp_path):
    return lambda user=None, name="notes.pdf": (lambda p: p if user is None else encrypted(p, user))(
        text_pdf(tmp_path / name, [["Notes on spin chains", "and their dynamics"]]))


def test_a_password_is_not_damage(pdf):
    locked = pdf("secret")
    info = read_pdf(locked)
    assert info["password"] and not info["damaged"] and needs_password(locked.read_bytes())
    check_pdf(locked.read_bytes(), active=False)   # your own file
    with pytest.raises(UnsafePDF, match="needs a password"):
        check_pdf(locked.read_bytes())   # a download has to be checked
    free = read_pdf(pdf("", "open.pdf"))   # only printing or copying is restricted
    assert "spin chains" in free["text"] and not (free["password"] or free["damaged"])
    broken = pdf(name="broken.pdf")
    broken.write_bytes(broken.read_bytes()[:300])
    assert read_pdf(broken)["damaged"] and not read_pdf(broken)["password"]


def test_encryption_that_pypdf_cannot_read(pdf, monkeypatch):
    """AES needs a package that need not be installed; pdfium reads such files all the same."""
    def refuse(*args, **kwargs):
        raise RuntimeError("cryptography>=3.1 is required for AES algorithm")
    path = pdf()
    for module in (pdfs, metadata):
        monkeypatch.setattr(module.pypdf, "PdfReader", refuse)
    assert "spin chains" in read_pdf(path)["text"] and not read_pdf(path)["damaged"]
    check_pdf(path.read_bytes(), active=False)
    with pytest.raises(UnsafePDF):
        check_pdf(path.read_bytes())
    with pytest.raises(UnsafePDF):
        check_pdf(b"%PDF-1.4 nothing %%EOF", active=False)


def test_a_pdf_with_a_password_in_the_library(library, scan):
    path = encrypted(text_pdf(library / "papers" / "lecture.pdf", [["Lectures"]]), "secret")
    lib = scan()
    (rec,), (f,) = lib.records, lib.records[0]["files"]
    assert f["password"] and "damaged" not in f and lib.rows()["papers"][0]["files"][0]["password"] is True
    old = path.read_bytes()
    lib.save_pdf(rec["id"], f["sha1"], "", old + b"\n% a highlight\n%%EOF\n")
    f = lib.records[0]["files"][0]
    assert path.read_bytes() != old and f["password"] and f["original"]["sha1"] == hashlib.sha1(old).hexdigest()
    lib.undo_edits(rec["id"], f["sha1"], "")
    assert path.read_bytes() == old
    lib.records[0]["files"][0].update(damaged="it cannot be read")   # as an earlier version noted it
    del lib.records[0]["files"][0]["password"]
    lib.save()
    (f,) = scan().records[0]["files"]
    assert f["password"] and "damaged" not in f
    text_pdf(path, [["Lectures without a password"]])
    (f,) = scan().records[0]["files"]
    assert "password" not in f and "doubt" not in f
    encrypted(path, "secret")   # and a password given to it in another program
    (f,) = scan().records[0]["files"]
    assert f["password"] and "doubt" not in f


def test_the_project_folder_for_a_paper_already_here(library, scan, fake_meta, capsys):
    fake_meta.papers["10.1000/chain"] = ("Meyer", 2020, "Spin chains")
    lib = scan()
    key = lib.add("10.1000/chain")
    assert lib.records[0]["projects"] == []
    assert lib.add("10.1000/chain", folder="thesis/chapter 1") == key
    assert lib.records[0]["projects"] == ["thesis"] and "now in the project thesis" in capsys.readouterr().out
    lib.add("10.1000/chain", folder="thesis")
    assert lib.records[0]["projects"] == ["thesis"] and "now in the project" not in capsys.readouterr().out
