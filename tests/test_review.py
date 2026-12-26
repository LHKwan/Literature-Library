"""What a careful reading of the whole program found: numbers in links, titles with < and >, papers that come back from Removed."""
import base64
import io
import zipfile

import build_library as b
import pytest

from helpers import text_pdf
from litlib import pdfs
from litlib.bibfile import describe, read_bib
from litlib.library import edits
from litlib.pdfs import ids_from_text
from litlib.reading_lists import papers_in_line
from litlib.text import ascii_fold, bare_doi, name_token, strip_tags

from test_note_images import picture

OLD_WILEY = "10.1002/(SICI)1521-3978(199901)47:1/3<3::AID-PROP3>3.0.CO;2-0"


# --- numbers --------------------------------------------------------------------------------
@pytest.mark.parametrize("text, number", [
    ("10.48550/arxiv.2101.00001", "2101.00001"), ("https://doi.org/10.48550/arXiv.2101.00001v2", "2101.00001"),
    ("doi:10.48550/arXiv.hep-th/9711200", "hep-th/9711200"), ("https://arxiv.org/html/2101.00001v3", "2101.00001"),
    ("https://alphaxiv.org/abs/2101.00001", "2101.00001")])
def test_the_doi_that_arxiv_gives(text, number):
    assert ids_from_text(text)["arxiv"] == number and not ids_from_text(text)["doi"]


@pytest.mark.parametrize("address, doi", [
    ("https://iopscience.iop.org/article/10.1088/1367-2630/ab1234/pdf", "10.1088/1367-2630/ab1234"),
    ("https://link.springer.com/content/pdf/10.1007/s00220-009-0890-5.pdf", "10.1007/s00220-009-0890-5"),
    ("https://www.frontiersin.org/articles/10.3389/fphy.2020.00001/full", "10.3389/fphy.2020.00001"),
    ("https://www.nature.com/articles/s41586-020-2649-2.pdf", "10.1038/s41586-020-2649-2"),
    ("https://doi.org/10.1016/0550-3213%2884%2990052-X", "10.1016/0550-3213(84)90052-X"),
    ("https://doi.org/10.1000/a.pdf", "10.1000/a.pdf"), ("(see 10.1103/PhysRevB.1.2).", "10.1103/PhysRevB.1.2"),
    ("10.1016/S0370-1573(98)", "10.1016/S0370-1573(98)"), (OLD_WILEY, OLD_WILEY), ("https://doi.org/" + OLD_WILEY, OLD_WILEY)])
def test_the_doi_in_an_address(address, doi):
    assert ids_from_text(address)["doi"] == doi
    assert [ids_from_text(url)["doi"] for _, url in papers_in_line("- " + address)] == [doi]


def test_the_doi_of_arxiv_in_a_pdf():
    info = {"text": "", "title": "", "subject": "", "doi": "10.48550/arxiv.2101.00001v3"}
    ids = pdfs.find_ids("x.pdf", info)
    assert (ids["arxiv"], ids["arxiv_v"], ids["doi"]) == ("2101.00001", 3, "")


@pytest.mark.parametrize("lt, gt", [("<", ">"), (r"{\textless}", r"{\textgreater}"), ("$<$", "$>$")])
def test_an_old_doi_in_a_bib_file(lt, gt):
    papers, _ = read_bib("@article{a, title={T}, doi={" + OLD_WILEY.replace("<", lt).replace(">", gt) + "}}")
    assert describe(papers[0])["meta"]["doi"] == OLD_WILEY


def test_a_doi_typed_with_its_address():
    assert bare_doi("DOI 10.1000/x") == bare_doi("www.doi.org/10.1000/x") == "10.1000/x"
    assert b.Library._bare_id("doi", "https://journals.aps.org/prb/abstract/10.1103/PhysRevB.102.014303") == "10.1103/PhysRevB.102.014303"


# --- text -----------------------------------------------------------------------------------
@pytest.mark.parametrize("title, plain", [
    ("Phases for U<0 and U>0", "Phases for U<0 and U>0"), ("T<Tc and T>Tc", "T<Tc and T>Tc"), ("<i>p</i>-wave", "p-wave"),
    ('A<mml:math display="inline"><mml:mi>x</mml:mi></mml:math><br/>B<!-- c -->', "A x B")])
def test_only_tags_are_taken_out(title, plain):
    assert strip_tags(title) == plain and strip_tags(plain) == plain


def test_letters_without_an_accent_of_their_own():
    assert name_token("Þórðarson") == "Thordarson" and ascii_fold("ħŊŧ") == "hNt"


# --- papers that were here already ----------------------------------------------------------
@pytest.fixture
def gone(library, fake_meta, scan, monkeypatch):
    """A library whose only paper waits in Removed; and what the app says."""
    fake_meta.papers["10.1000/gone"] = ("Moreau", 2020, "Defects in a chain")
    text_pdf(library / "papers" / "a.pdf", [["Defects in a chain"]], subject="10.1000/gone")
    monkeypatch.setattr(fake_meta, "find_ids", lambda *a: None)
    lib = scan()
    rec = lib.records[0]
    if rec["state"] != "ok":
        lib.reidentify(rec["id"], "10.1000/gone", "", merge=True)
    rec["tags"] = ["spins"]
    for f in rec["files"]:
        (library / "papers" / f["folder"] / f["name"]).unlink()
    lib.scan()
    assert lib.records[0]["state"] == "missing"
    said = []
    monkeypatch.setattr(edits, "notice", said.append)
    return lib, said


def test_a_removed_paper_is_added_again(gone):
    lib, said = gone
    lib.add("10.1000/gone")
    rec, = lib.records
    assert rec["state"] == "ok" and rec["link_only"] and rec["tags"] == ["spins"] and "was in Removed" in said[0]


def test_a_removed_paper_in_a_reading_list(gone):
    lib, said = gone
    lib.import_commit(lib.import_preview("- 10.1000/gone")["items"])
    assert [r["state"] for r in lib.records] == ["ok"] and "was in Removed" in said[0]


def test_an_entry_without_pdf_joins_a_removed_paper(gone):
    lib, _ = gone
    new = lib._new_entry(None, title="A link")
    lib.records.append(new)
    lib.reidentify(new["id"], "10.1000/gone", "", merge=True)
    assert [r["state"] for r in lib.records] == ["ok"]


def test_a_list_brings_the_published_version(library, fake_meta, scan):
    lib = scan()
    rec = lib._new_entry({"title": "Defects in a chain", "authors": [{"given": "A.", "family": "Moreau"}], "year": 2019, "arxiv": "1901.00001", "published": False})
    lib.records.append(rec)
    meta = {"title": "Defects in a chain", "authors": rec["authors"], "year": 2020, "arxiv": "1901.00001", "doi": "10.1000/d", "journal": "J. Test", "journal_abbr": "J. Test", "volume": "1",
            "pages": "2", "type": "journal-article", "abstract": "", "published": True}
    lib.import_commit([{"meta": meta, "url": "https://doi.org/10.1000/d"}])
    assert len(lib.records) == 1 and rec["published"] and rec["doi"] == "10.1000/d"


# --- files ----------------------------------------------------------------------------------
def test_a_pdf_that_is_in_the_project_already(demo_library):
    lib = b.Library(demo_library, demo_library / "library_tools")
    rec, f = next((r, f) for r in lib.records for f in r["files"] if f["folder"] and "/" not in f["folder"])
    before = f"{f['folder']}/{f['name']}"
    assert lib.move_to_project(rec["id"], f["sha1"], f["folder"], f["folder"].upper()) == before
    assert (demo_library / "papers" / before).is_file()


def test_search_after_a_pdf_moved_to_another_paper(library, scan):
    for name, word in (("a", "zebrafinch"), ("b", "ocelot")):
        text_pdf(library / "papers" / f"{name}.pdf", [[f"The {word} of the paper {name}", "and more words of it"]])
    lib = scan()
    one, two = lib.records
    word = "zebrafinch" if list(lib.search_fulltext("zebrafinch")) == [one["id"]] else "ocelot"
    f = one["files"][0]
    lib.attach_to(one["id"], f["sha1"], f["folder"], two["id"], "si")
    assert list(lib.search_fulltext(word)) == [two["id"]]


def test_one_image_under_two_names(demo_library):
    lib = b.Library(demo_library, demo_library / "library_tools")
    images = lib.notes_dir / "images"
    images.mkdir(parents=True, exist_ok=True)
    (images / "p 1.png").write_bytes(picture())
    (images / "p%1.png").write_bytes(picture() + b"0")
    rec = next(r for r in lib.records if r.get("key"))
    lib.write_note(rec, "![](images/p%201.png)\n\n![](p%201.png)\n\n![](images/p%251.png)", lib.read_note(rec)[1])
    for form in ("markdown", "latex"):
        out = lib.annotated([rec["id"]], form, ["notes"], whole=True)
        names = zipfile.ZipFile(io.BytesIO(base64.b64decode(out["data"]))).namelist()
        assert len(names) == len(set(names)) == 4
        assert form == "markdown" or all("{" + n + "}" in out["text"] for n in names[1:])
