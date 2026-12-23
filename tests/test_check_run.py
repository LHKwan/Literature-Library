"""The points of the check run: PDFs that swap names, identical copies, going back to a backup, notes
in other encodings, a mistyped number of a real paper, braces, links with brackets, and services."""
import json
import os

import pytest

from helpers import blank_pdf, text_pdf
from litlib import metadata
from litlib.bibtex import bibtex, braces_match
from litlib.cleanup import merge_authors
from litlib.library.notes import decode_note
from litlib.reading_lists import parse_reading_list


@pytest.fixture
def two(library, scan, fake_meta):
    """Two identified papers with different PDFs."""
    for name, family in (("a", "Alpha"), ("b", "Beta")):
        fake_meta.papers[f"10.1111/{name}"] = (family, 2001, f"Paper of {family} about quantum spins")
        text_pdf(library / "papers" / f"{name}.pdf", [f"Paper of {family} about quantum spins\n{family}\n10.1111/{name}"])
    fake_meta.papers["10.1111/c"] = ("Gamma", 2003, "Mitochondrial genomes of wolves")
    lib = scan()
    for name, rec in zip("ab", sorted(lib.records, key=lambda r: r["files"][0]["original_name"])):
        lib.reidentify(rec["id"], f"10.1111/{name}", "", merge=True)
    return lib


def pdf(lib, rec, i=0):
    return lib.papers / rec["files"][i]["folder"] / rec["files"][i]["name"]


def of(lib, family):
    return next(r for r in lib.records if (r.get("key") or "").startswith(family))


def test_two_pdfs_that_swapped_names_keep_their_papers(two):
    lib, a, b = two, of(two, "Alpha"), of(two, "Beta")
    pa, pb = pdf(lib, a), pdf(lib, b)
    data, seen = {r["key"]: pdf(lib, r).read_bytes() for r in (a, b)}, dict(a["files"][0])
    os.rename(pa, pa.with_suffix(".tmp"))
    os.rename(pb, pa)
    os.rename(pa.with_suffix(".tmp"), pb)
    now = lib.pdf_state(a["id"], seen["sha1"], "", seen["name"])   # the reader looks, before any rescan
    assert now == {"sha1": seen["sha1"], "folder": "", "name": pb.name}
    # the reader showed Beta's PDF under Alpha's address: its highlights go into neither
    with pytest.raises(ValueError, match="nothing was saved"):
        lib.save_pdf(a["id"], seen["sha1"], "", data["Beta2001"] + b"\n% highlight\n", seen["name"])
    lib.scan()
    assert {r["key"]: pdf(lib, r).read_bytes() for r in (of(lib, "Alpha"), of(lib, "Beta"))} == data


def test_the_named_one_of_identical_copies_goes_to_the_trash(two):
    lib, a = two, of(two, "Alpha")
    path = pdf(lib, a)
    for name in ("second copy.pdf", "third copy.pdf"):
        (lib.papers / name).write_bytes(path.read_bytes())
    lib.quick_sync()
    lib.trash_file(a["id"], a["files"][0]["sha1"], "", "third copy.pdf")
    assert sorted(f["name"] for f in of(lib, "Alpha")["files"]) == sorted([path.name, "second copy.pdf"])


def test_a_copy_added_after_keep_all_is_listed(two):
    lib, a = two, of(two, "Alpha")
    row = lambda: next(r for r in lib.rows()["papers"] if r["id"] == a["id"])  # noqa: E731
    (lib.papers / "second.pdf").write_bytes(pdf(lib, a).read_bytes())
    lib.quick_sync()
    lib.keep_both(a["id"])
    assert not row()["duplicate"]
    (lib.papers / "third.pdf").write_bytes(pdf(lib, a).read_bytes())
    lib.quick_sync()
    assert row()["duplicate"]


def test_going_back_keeps_the_trash_and_your_names(two):
    lib, b = two, of(two, "Beta")
    lib._backup(lib.db_path.read_text(encoding="utf-8"), force=True)
    name = lib.backups()[0]["name"]
    path = pdf(lib, of(lib, "Alpha"))
    os.rename(path, path.with_name("my name.pdf"))
    lib.scan()
    f = of(lib, "Alpha")["files"][0]
    lib.save_pdf(of(lib, "Alpha")["id"], f["sha1"], "", (lib.papers / "my name.pdf").read_bytes() + b"\n% note\n", f["name"])
    lib.trash_file(b["id"], b["files"][0]["sha1"], "")
    lib.restore_backup(name)
    assert [t["record"] for t in lib.rows()["trash"]] == [b["id"]], "still listed, so it can be restored"
    lib.restore_trash(lib.db["trash"][0]["file"])
    lib.scan()
    assert (lib.papers / "my name.pdf").exists()
    assert of(lib, "Beta")["files"]


@pytest.mark.parametrize("coding", ["latin-1", "utf-16", "utf-16-le", "utf-8-sig"])
def test_a_note_saved_in_another_encoding(two, coding):
    lib, a = two, of(two, "Alpha")
    lib.update(a["id"], {"notes": "old"})
    lib.note_path(a).write_bytes("Schrödinger, für später".encode(coding))
    text, version = lib.read_note(a)
    assert text == "Schrödinger, für später"
    lib.write_note(a, text + "\nmore", version)
    assert lib.note_path(a).read_text(encoding="utf-8").endswith("Schrödinger, für später\nmore\n")
    assert decode_note(b"") == ""


def test_a_note_that_cannot_be_read_is_not_written_over(two, monkeypatch):
    lib, a = two, of(two, "Alpha")
    lib.note_path(a).parent.mkdir(exist_ok=True)
    lib.note_path(a).write_text("precious", encoding="utf-8")
    from pathlib import Path
    read = Path.read_bytes
    monkeypatch.setattr(Path, "read_bytes", lambda p: (_ for _ in ()).throw(OSError("offline")) if p.suffix == ".md" else read(p))
    with pytest.raises(ValueError, match="cannot be read"):
        lib.update(a["id"], {"notes": "new"})
    monkeypatch.undo()
    assert lib.note_path(a).read_text(encoding="utf-8") == "precious"


def test_the_number_of_a_real_but_other_paper_is_asked_about(two):
    lib, a = two, of(two, "Alpha")
    before = dict(a)
    assert lib.reidentify(a["id"], "10.1111/c", "")["other"]["title"] == "Mitochondrial genomes of wolves"
    assert a == before
    assert lib.reidentify(a["id"], "10.1111/a", "") == {"key": "Alpha2001"}, "the PDF names it: no question"
    assert lib.reidentify(a["id"], "10.1111/c", "", merge=True) == {"key": "Gamma2003"}


def test_braces_that_do_not_match(two):
    lib, a = two, of(two, "Alpha")
    for title in ("A {brace", "Theory} @article{x"):
        with pytest.raises(ValueError, match="braces"):
            lib.edit_meta(a["id"], {"title": title})
        assert braces_match(bibtex({**a, "title": title}))
    assert "Cost \\$5 of $T_c$" in bibtex({**a, "title": "Cost $5 of $T_c$"}) or \
        "\\$" in bibtex({**a, "title": "Cost $5"})


def test_links_with_brackets():
    url = "https://doi.org/10.1016/0550-3213(84)90052-X"
    for line in (f"[BPZ]({url})", url, f"({url})", "10.1016/0550-3213(84)90052-X", f"see <{url}>, good"):
        found = json.dumps(parse_reading_list(line), default=str)
        assert url in found and url + ")" not in found, line


def test_authors_who_joined_for_the_journal_stay():
    ax, cr = [{"given": "S.", "family": "Trebst"}], [{"given": "S.", "family": "Trebst"}, {"given": "C.", "family": "Hickey"}]
    assert len(merge_authors(cr, ax, proceedings=False)) == 2
    assert len(merge_authors(cr, ax, proceedings=True)) == 1, "a volume's editors"


def test_a_chapter_names_its_book_not_the_series():
    work = metadata.from_crossref({"type": "book-chapter", "title": ["Lanczos"], "DOI": "10.1/x", "container-title":
                                   ["Springer Series in Solid-State Sciences", "Strongly Correlated Systems"]})
    assert work["journal"] == "Strongly Correlated Systems"


def test_no_chemical_abstract_instead_of_the_paper(monkeypatch):
    item = {"type": "journal-article", "title": ["ChemInform Abstract: Spin Models"], "DOI": "10.1002/chin.1",
            "container-title": ["ChemInform"], "author": [{"given": "A", "family": "Dutta"}]}
    monkeypatch.setattr(metadata, "http_get", lambda *a, **k: json.dumps({"message": {"items": [item]}}))
    assert metadata.crossref_search({"title": "Spin Models", "authors": [{"given": "A", "family": "Dutta"}]}) is None


def test_a_check_that_can_wait_does_not_hold_up_a_scan(monkeypatch):
    asked = []

    def slow(request, timeout):
        asked.append(timeout)
        raise OSError("timed out")
    monkeypatch.setattr(metadata.State, "offline", False)
    monkeypatch.setattr(metadata.urllib.request, "urlopen", slow)
    with pytest.raises(metadata.NetworkError):
        metadata.http_get("https://example.org/x", patient=False)
    assert asked == [20]


@pytest.mark.parametrize("name", ["..", "CON", "a:b"])
def test_a_new_project_folder_is_checked_when_adding(library, scan, fake_meta, name):
    lib = scan()
    fake_meta.papers["10.1111/a"] = ("Alpha", 2001, "First paper about spins")
    with pytest.raises(ValueError):
        lib.add("10.1111/a", folder=name, pdf=True)
    assert not lib.records


def test_added_before(library, scan, fake_meta, capsys):
    fake_meta.papers["10.1111/a"] = ("Alpha", 2001, "First paper about spins")
    lib = scan()
    blank_pdf(library / "papers" / "a.pdf", "10.1111/a")
    lib.scan()
    assert lib.add("10.1111/a") == lib.records[0]["key"] and len(lib.records) == 1
