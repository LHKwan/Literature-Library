"""Details corrected by hand: kept by rescans, keys checked, notes PDFs without a DOI."""
import pytest

from helpers import blank_pdf
from litlib.library.handedits import parse_authors


@pytest.fixture
def two(library, fake_meta, scan):
    """A library with two identified papers (Young2020, Old2019)."""
    blank_pdf(library / "papers" / "a.pdf", doi="10.1/a")
    blank_pdf(library / "papers" / "b.pdf", doi="10.1/b")
    fake_meta.papers.update({"10.1/a": ("Young", 2020, "A paper"), "10.1/b": ("Old", 2019, "B paper")})
    return scan()


def rec_of(lib, key):
    return next(r for r in lib.records if r.get("key") == key)


def test_parse_authors():
    assert parse_authors("Alexei Kitaev\nDaley, A. J.; Ulrich Schollwöck and G. Vidal") == [
        {"given": "Alexei", "family": "Kitaev"}, {"given": "A. J.", "family": "Daley"},
        {"given": "Ulrich", "family": "Schollwöck"}, {"given": "G.", "family": "Vidal"}]
    assert parse_authors("Feynman\n\n") == [{"given": "", "family": "Feynman"}]


def test_edit_locks_and_rescan_keeps_it(two, library, scan, fake_meta):
    rec = rec_of(two, "Young2020")
    two.edit_meta(rec["id"], {"title": "Periodic table", "authors": "Alexei Kitaev",
                              "journal": "AIP Conference Proceedings", "volume": "1134", "pages": "22-30"})
    assert rec["locked"] and rec["journal_abbr"] == "AIP Conf. Proc."
    assert rec["key"] == "Young2020", "the key is never changed by other edits"
    lib = scan()
    lib._retry(refresh=True)  # "re-fetch all metadata" must leave it alone too
    again = rec_of(lib, "Young2020")
    assert again["title"] == "Periodic table" and again["authors"] == [{"given": "Alexei", "family": "Kitaev"}]
    bib = (library / "library.bib").read_text(encoding="utf-8")
    assert "Kitaev, Alexei" in bib and "{AIP Conf. Proc.}" in bib and "{1134}" in bib


def test_bad_values_change_nothing(two):
    rec = rec_of(two, "Young2020")
    for fields, words in (({"title": " "}, "title"), ({"year": "20x0"}, "not a year"),
                          ({"key": "Old2019"}, "already the key"), ({"key": "1bad key"}, "starts with a letter")):
        with pytest.raises(ValueError, match=words):
            two.edit_meta(rec["id"], {"volume": "99", **fields})
        assert rec.get("volume") != "99" and not rec["locked"]


def test_new_key_moves_notes_and_reserves_the_old_one(two, library, fake_meta, scan):
    rec = rec_of(two, "Young2020")
    two.write_note(rec, "my note")
    assert two.edit_meta(rec["id"], {"key": "Young2020tn"}) == {"key": "Young2020tn"}
    assert (library / "notes" / "Young2020tn.md").exists() and not (library / "notes" / "Young2020.md").exists()
    assert "my note" in two.read_note(rec)[0]
    # the old key is never given to another paper
    blank_pdf(library / "papers" / "c.pdf", doi="10.1/c")
    fake_meta.papers["10.1/c"] = ("Young", 2020, "C paper")
    lib = scan()
    assert {r["key"] for r in lib.records} == {"Young2020tn", "Old2019", "Young2020b"}
    other = rec_of(lib, "Young2020b")
    with pytest.raises(ValueError, match="was the key of another paper"):
        lib.edit_meta(other["id"], {"key": "Young2020"})
    lib.edit_meta(rec_of(lib, "Young2020tn")["id"], {"key": "Young2020"})  # its own old key: fine


def test_notes_pdf_gets_a_title(library, fake_meta, scan):
    blank_pdf(library / "papers" / "my notes.pdf")
    lib = scan()
    rec = lib.records[0]
    assert rec["state"] == "unidentified"
    lib.edit_meta(rec["id"], {"title": "Notes on MPS", "authors": "Me Myself", "year": "2026"})
    assert rec["state"] == "ok" and rec["key"] == "Myself2026" and rec["locked"]
    assert "@misc{Myself2026" in (library / "library.bib").read_text(encoding="utf-8")
    assert scan().records[0]["title"] == "Notes on MPS"


def test_not_a_paper(library, fake_meta, scan):
    blank_pdf(library / "papers" / "thesis.pdf")
    lib = scan()
    rec = lib.records[0]
    lib.edit_meta(rec["id"], {"not_paper": True})
    row = lib.rows()["papers"][0]
    assert row["not_paper"] and row["state"] == "unidentified" and not row["bibtex"]
    lib = scan()
    assert lib.records[0]["not_paper"]
    lib.edit_meta(rec["id"], {"not_paper": False})
    assert "not_paper" not in lib.records[0]

