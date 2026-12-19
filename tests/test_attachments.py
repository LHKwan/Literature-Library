"""Attachments set by hand: kinds of file (supplementary, correction, notes, other), PDFs
attached from the computer or moved from another entry, and the notice when the same
attachment is there already."""
import pytest

from helpers import text_pdf

TITLE = "Quantum dynamics of spin chains"
PAPERS = {"10.1/a": ("Smith", 2020, TITLE), "10.1/z": ("Jones", 2019, "Classical limits")}
STEM = "Smith2020_Quantum_Dynamics_Spin_Chains"
# opening text long enough to compare two downloads of one supplement
LINES = ["Supplemental Material for", TITLE, "A. Smith"] + [
    f"S{i}. Derivation of equation {i} from the Hamiltonian of the chain" for i in range(1, 12)]


@pytest.fixture
def meta(fake_meta):
    fake_meta.papers.update(PAPERS)
    return fake_meta


@pytest.fixture
def lib(library, meta, scan):
    text_pdf(library / "papers" / "proj" / "paper.pdf", [[TITLE, "A. Smith", "Abstract."]],
             subject="10.1/a")
    text_pdf(library / "papers" / "other.pdf", [["Classical limits", "B. Jones"]], subject="10.1/z")
    return scan()


def rec_of(lib, key="Smith2020"):
    return next(r for r in lib.records if r.get("key") == key)


def names(lib, key="Smith2020"):
    return [(f["folder"], f["name"], f.get("role", "")) for f in rec_of(lib, key)["files"]]


def row(lib, key="Smith2020"):
    return next(r for r in lib.rows()["papers"] if r["key"] == key)


def pdf_bytes(tmp_path, lines, subject="", name="x.pdf"):
    return text_pdf(tmp_path / "src" / name, [lines], subject=subject).read_bytes()


def test_attach_from_the_computer(lib, tmp_path):
    rec = rec_of(lib)
    out = lib.attach_pdf(rec["id"], "si", "41567_2020_1_MOESM1_ESM.pdf", pdf_bytes(tmp_path, LINES))
    assert out["notice"] == ""
    assert names(lib) == [("proj", f"{STEM}.pdf", ""), ("proj", f"{STEM}_SI.pdf", "si")], \
        "kept in the paper's folder, named after it"
    out = lib.attach_pdf(rec["id"], "notes", "my scribbles.pdf", pdf_bytes(tmp_path, ["My notes", "p. 3"]))
    out = lib.attach_pdf(rec["id"], "notes", "more.pdf", pdf_bytes(tmp_path, ["More notes", "eq 5"]))
    out = lib.attach_pdf(rec["id"], "correction", "erratum.pdf",
                         pdf_bytes(tmp_path, ["Erratum: " + TITLE, "A sign in Eq. (3)"]))
    assert sorted(n for _, n, _ in names(lib)) == sorted([
        f"{STEM}.pdf", f"{STEM}_SI.pdf", f"{STEM}_Notes.pdf", f"{STEM}_Notes2.pdf",
        f"{STEM}_Correction.pdf"])
    r = row(lib)
    assert r["duplicate"] is False, "attachments are not duplicates"
    assert r["files"][0]["role"] == "main", "the paper's own PDF first"
    assert {f["role"] for f in r["files"][1:]} == {"si", "notes", "correction"}


def test_the_same_supplement_twice(lib, tmp_path):
    """The same file again: nothing added. The same supplement downloaded again (another
    file, same text): added, with a notice and marked in Details."""
    rec = rec_of(lib)
    data = pdf_bytes(tmp_path, LINES)
    lib.attach_pdf(rec["id"], "si", "SM.pdf", data)
    out = lib.attach_pdf(rec["id"], "si", "SM (1).pdf", data)
    assert "already has this file" in out["notice"] and "nothing was added" in out["notice"]
    assert len(rec_of(lib)["files"]) == 2
    again = pdf_bytes(tmp_path, LINES, subject="downloaded again", name="y.pdf")
    assert again != data
    out = lib.attach_pdf(rec["id"], "si", "SM (2).pdf", again)
    assert "looks like the same file" in out["notice"]
    files = row(lib)["files"]
    assert [f["same_as"] for f in files] == ["", "", f"proj/{STEM}_SI.pdf"]


def test_a_different_supplement_is_no_notice(lib, tmp_path):
    rec = rec_of(lib)
    lib.attach_pdf(rec["id"], "si", "SM.pdf", pdf_bytes(tmp_path, LINES))
    other = ["Supplementary Information", TITLE, "Movies and data"] + [
        f"Movie S{i}: domain walls moving in a field of {i} tesla, recorded at low temperature"
        for i in range(1, 12)]
    assert lib.attach_pdf(rec["id"], "si", "SI2.pdf", pdf_bytes(tmp_path, other, name="o.pdf"))["notice"] == ""


def test_parts_of_one_supplement_are_not_the_same(lib, tmp_path):
    """SI Methods and SI Tables open with the same title, authors and affiliations."""
    rec = rec_of(lib)
    head = ["Supplementary Information for", TITLE, "A. Smith, B. Jones and C. Lee",
            "Department of Physics, University of Somewhere, Somewhere 12345"]
    methods = head + [f"Methods {i}: the sample was grown by molecular beam epitaxy at {i}00 K"
                      for i in range(1, 10)]
    tables = head + [f"Table S{i}: fitted exchange constants J{i} and anisotropies of film {i}"
                     for i in range(1, 10)]
    lib.attach_pdf(rec["id"], "si", "SI_Methods.pdf", pdf_bytes(tmp_path, methods, name="m.pdf"))
    out = lib.attach_pdf(rec["id"], "si", "SI_Tables.pdf", pdf_bytes(tmp_path, tables, name="t.pdf"))
    assert out["notice"] == ""
    assert all(f["same_as"] == "" for f in row(lib)["files"])


def test_attached_file_is_not_claimed_by_an_old_entry(lib, library, scan, tmp_path):
    """Content another entry once had (now missing) stays with the paper it is attached to."""
    data = pdf_bytes(tmp_path, LINES)
    import hashlib
    jones = rec_of(lib, "Jones2019")
    jones["removed_files"] = [{"name": "old.pdf", "folder": "", "sha1": hashlib.sha1(data).hexdigest(),
                               "size": len(data), "mtime": 0, "removed_on": "2026-01-01"}]
    lib.save()
    lib.attach_pdf(rec_of(lib)["id"], "si", "SM.pdf", data)
    lib = scan()
    assert ("proj", f"{STEM}_SI.pdf", "si") in names(lib)
    assert len(rec_of(lib, "Jones2019")["files"]) == 1


def test_attach_refusals(lib, tmp_path):
    rec = rec_of(lib)
    with pytest.raises(ValueError):
        lib.attach_pdf(rec["id"], "si", "page.pdf", b"<html>not a pdf</html>")
    with pytest.raises(ValueError, match="unknown kind"):
        lib.attach_pdf(rec["id"], "poster", "x.pdf", pdf_bytes(tmp_path, LINES))
    jones = rec_of(lib, "Jones2019")["files"][0]
    data = (lib.papers / jones["folder"] / jones["name"]).read_bytes()
    with pytest.raises(ValueError, match="already in the library"):
        lib.attach_pdf(rec["id"], "si", "copy.pdf", data)
    assert len(rec_of(lib)["files"]) == 1


def test_attach_a_stray_entry_to_its_paper(lib, library, scan):
    """A PDF that became an entry of its own joins its paper, with its topic."""
    text_pdf(library / "papers" / "scan_0001.pdf", [["handwritten page", "spin waves"]])
    lib = scan()
    stray = next(r for r in lib.records if r.get("state") == "unidentified")
    lib.update_many([stray["id"]], {"add_tags": ["magnons"]})
    f = stray["files"][0]
    out = lib.attach_to(stray["id"], f["sha1"], f["folder"], rec_of(lib)["id"], "notes")
    assert out["id"] == rec_of(lib)["id"] and out["notice"] == ""
    assert len(lib.records) == 2, "the stray entry is gone"
    assert ("proj", f"{STEM}_Notes.pdf", "notes") in names(lib), "moved beside the paper"
    assert not (library / "papers" / "scan_0001.pdf").exists()
    assert "magnons" in rec_of(lib)["tags"]
    lib = scan()
    assert len(lib.records) == 2 and ("proj", f"{STEM}_Notes.pdf", "notes") in names(lib), \
        "kept after a rescan"


def test_move_a_wrongly_filed_supplement(lib, library, scan, tmp_path):
    rec = rec_of(lib)
    lib.attach_pdf(rec["id"], "si", "SM.pdf", pdf_bytes(tmp_path, LINES))
    si = next(f for f in rec_of(lib)["files"] if f.get("role") == "si")
    lib.attach_to(rec["id"], si["sha1"], si["folder"], rec_of(lib, "Jones2019")["id"], "si")
    assert [n for _, n, _ in names(lib)] == [f"{STEM}.pdf"]
    assert ("", "Jones2019_Classical_Limits_SI.pdf", "si") in names(lib, "Jones2019")


def test_attach_to_refusals(lib):
    rec = rec_of(lib)
    f = rec["files"][0]
    with pytest.raises(ValueError, match="only PDF of an identified paper"):
        lib.attach_to(rec["id"], f["sha1"], f["folder"], rec_of(lib, "Jones2019")["id"], "si")
    assert len(lib.records) == 2, "the paper is not lost"
    with pytest.raises(ValueError, match="already with this paper"):
        lib.attach_to(rec["id"], f["sha1"], f["folder"], rec["id"], "si")
    with pytest.raises(ValueError, match="unknown kind"):
        lib.attach_to(rec["id"], f["sha1"], f["folder"], rec_of(lib, "Jones2019")["id"], "x")


def test_the_same_supplement_found_by_a_scan(lib, library, scan):
    """Downloaded twice (the publisher stamps each download): the second is marked."""
    text_pdf(library / "papers" / "proj" / "SM.pdf", [LINES])
    scan()
    text_pdf(library / "papers" / "proj" / "SM (1).pdf", [LINES], subject="downloaded 2026-12-19")
    lib = scan()
    files = row(lib)["files"]
    assert [f["role"] for f in files] == ["main", "si", "si"]
    assert files[2]["same_as"] == f"proj/{STEM}_SI.pdf"


def test_kinds_by_hand(lib, tmp_path):
    rec = rec_of(lib)
    lib.attach_pdf(rec["id"], "si", "SM.pdf", pdf_bytes(tmp_path, LINES))
    si = next(f for f in rec_of(lib)["files"] if f.get("role") == "si")
    lib.set_file_role(rec["id"], si["sha1"], si["folder"], "other")
    assert ("proj", f"{STEM}_Attachment.pdf", "other") in names(lib)
    lib.set_file_role(rec["id"], si["sha1"], si["folder"], "main")
    assert row(lib)["duplicate"] is True, "two PDFs of the paper itself"


def test_failed_move_changes_nothing(lib, library, scan, tmp_path, monkeypatch):
    """The PDF is open in another program (Windows): the move fails, the entry keeps it."""
    rec = rec_of(lib)
    lib.attach_pdf(rec["id"], "si", "SM.pdf", pdf_bytes(tmp_path, LINES))
    si = next(f for f in rec_of(lib)["files"] if f.get("role") == "si")
    import litlib.library.attaching as attaching

    def locked(*a, **k):
        raise PermissionError("in use")
    monkeypatch.setattr(attaching.shutil, "move", locked)
    with pytest.raises(ValueError, match="Could not move"):
        lib.attach_to(rec["id"], si["sha1"], si["folder"], rec_of(lib, "Jones2019")["id"], "si")
    assert len(rec_of(lib)["files"]) == 2 and len(rec_of(lib, "Jones2019")["files"]) == 1


def test_failed_attach_leaves_no_stray_file(lib, library, tmp_path, monkeypatch):
    import litlib.library.attaching as attaching

    def broken(path, *a, **k):
        raise ValueError("cannot read it")
    monkeypatch.setattr(attaching, "read_pdf", broken)
    with pytest.raises(ValueError):
        lib.attach_pdf(rec_of(lib)["id"], "si", "SM.pdf", pdf_bytes(tmp_path, LINES))
    assert sorted(p.name for p in (library / "papers" / "proj").glob("*.pdf")) == [f"{STEM}.pdf"]


def test_comparing_opening_texts_is_fast():
    import random
    import time as _t
    from litlib.library.attaching import same_text
    rnd = random.Random(1)
    a = "".join(rnd.choice("abcdefghij ") for _ in range(4000))
    b = "".join(rnd.choice("abcdefghij ") for _ in range(4000))
    t = _t.perf_counter()
    for _ in range(20):
        assert not same_text(a, b)
    assert _t.perf_counter() - t < 1, "the lock is held while comparing"
    assert same_text(a, a[:3000] + "downloaded on 19 December 2026" + a[3000:])
