"""Citation keys: clashes, accents and case, retired keys, notes files, corrections."""
import shutil

import build_library as b
from helpers import blank_pdf

PAPERS = {
    "10.1/a": ("Smith", 2020, "Quantum dynamics of spin chains at long times"),
    "10.1/b": ("Smith", 2020, "Quantum dynamics of spin chains with disorder"),
    "10.1/c": ("Smith", 2020, "Entanglement growth in bosonic ladders"),
    "10.1/d": ("Smith", 2020, "Truncated Wigner methods revisited"),
    "10.1/e": ("Jones", 2018, "Phase space approaches to open systems"),
    "10.1/f": ("Müller", 2021, "Cluster expansions of the Wigner function"),
    "10.1/g": ("Muller", 2021, "Spin squeezing in dipolar gases"),
    "10.1/h": ("de Jong", 2019, "Measurement-induced transitions"),
    "10.1/i": ("De Jong", 2019, "Quantum Zeno dynamics in chains"),
    "10.1/j": ("Jones", 2019, "Classical limits of discrete phase spaces"),
    "10.1/k": ("Brown", 2017, "Dissipative phase transitions"),
    "10.1/l": ("Smith", 2020, "Another Smith paper"),
    "10.1/m": ("Smith", 2020, "Yet another Smith paper"),
}


def by_doi(lib, doi):
    return next((r for r in lib.records if (r.get("doi") or "").lower() == doi), None)


def pdf(library, folder, name, doi):
    return blank_pdf(library / "papers" / folder / name, doi)


def test_same_author_and_year_get_distinct_keys(library, fake_meta, scan):
    fake_meta.papers.update(PAPERS)
    pdf(library, "dTWA", "one.pdf", "10.1/a")
    pdf(library, "dTWA", "two.pdf", "10.1/b")
    pdf(library, "to-learn", "three.pdf", "10.1/c")
    lib = scan()
    keys = [by_doi(lib, d)["key"] for d in ("10.1/a", "10.1/b", "10.1/c")]
    assert len({k.lower() for k in keys}) == 3
    names = sorted(p.name for p in (library / "papers").rglob("*.pdf"))
    assert len({n.lower() for n in names}) == 3
    scan()
    assert names == sorted(p.name for p in (library / "papers").rglob("*.pdf")), \
        "a second scan renames nothing"
    bib = (library / "library.bib").read_text(encoding="utf-8")
    assert all(bib.count("{" + k + ",") == 1 for k in keys)


def test_notes_are_kept_apart(library, fake_meta, scan):
    fake_meta.papers.update(PAPERS)
    pdf(library, "dTWA", "one.pdf", "10.1/a")
    pdf(library, "dTWA", "two.pdf", "10.1/b")
    lib = scan()
    lib.update(by_doi(lib, "10.1/a")["id"], {"notes": "notes on A"})
    lib.update(by_doi(lib, "10.1/b")["id"], {"notes": "notes on B"})
    assert lib.read_note(by_doi(lib, "10.1/a"))[0] == "notes on A"
    assert lib.read_note(by_doi(lib, "10.1/b"))[0] == "notes on B"


def test_accent_and_case_variants_get_distinct_keys(library, fake_meta, scan):
    fake_meta.papers.update(PAPERS)
    for name, doi in (("f.pdf", "10.1/f"), ("g.pdf", "10.1/g"), ("h.pdf", "10.1/h"),
                      ("i.pdf", "10.1/i")):
        pdf(library, "dTWA", name, doi)
    lib = scan()
    keys = [by_doi(lib, d)["key"] for d in ("10.1/f", "10.1/g", "10.1/h", "10.1/i")]
    assert len({k.lower() for k in keys}) == 4, keys
    assert by_doi(lib, "10.1/f")["key"].startswith("Muller2021"), "accents removed"


def test_deleted_key_is_retired_and_restored_for_same_paper(library, fake_meta, scan):
    fake_meta.papers.update(PAPERS)
    pdf(library, "dTWA", "one.pdf", "10.1/a")
    lib = scan()
    a = by_doi(lib, "10.1/a")
    old_key = a["key"]
    lib.trash_file(a["id"], a["files"][0]["sha1"], a["files"][0]["folder"])
    lib.forget(a["id"])
    pdf(library, "dTWA", "four.pdf", "10.1/d")
    lib = scan()
    new_key = by_doi(lib, "10.1/d")["key"]
    assert new_key.lower() != old_key.lower(), "a deleted paper's key goes to no other paper"
    assert not (library / "notes" / f"{new_key}.md").exists()
    pdf(library, "dTWA", "one_again.pdf", "10.1/a")
    lib = scan()
    assert by_doi(lib, "10.1/a")["key"] == old_key, "re-adding the same paper restores its key"


def test_existing_notes_file_counts_as_taken(library, fake_meta, scan):
    fake_meta.papers.update(PAPERS)
    (library / "notes").mkdir()
    (library / "notes" / "Jones2019.md").write_text("my stray file\n", encoding="utf-8")
    pdf(library, "dTWA", "j.pdf", "10.1/j")
    lib = scan()
    assert (library / "notes" / "Jones2019.md").read_text(encoding="utf-8") == "my stray file\n"
    assert lib.read_note(by_doi(lib, "10.1/j"))[0] == ""


def test_notes_follow_paper_identified_later(library, fake_meta, scan):
    fake_meta.papers.update(PAPERS)
    pdf(library, "dTWA", "mystery.pdf", "")
    lib = scan()
    m = next(r for r in lib.records if r.get("state") == "unidentified")
    lib.update(m["id"], {"notes": "notes before identification"})
    lib = b.Library(library, library / "library_tools")
    lib.update(m["id"], {"doi": "10.1/e"})
    lib = scan()
    m = by_doi(lib, "10.1/e")
    assert lib.read_note(m)[0] == "notes before identification"
    assert not any(p.name.startswith("_unidentified") for p in (library / "notes").iterdir())


def test_wrong_paper_correction_rekeys_and_retires_old_key(library, fake_meta, scan):
    fake_meta.papers.update(PAPERS)
    pdf(library, "dTWA", "two.pdf", "10.1/b")
    lib = scan()
    rec = by_doi(lib, "10.1/b")
    old_key = rec["key"]
    lib.update(rec["id"], {"notes": "notes on B"})
    lib.update(rec["id"], {"doi": "10.1/k"})
    lib = scan()
    rec = by_doi(lib, "10.1/k")
    assert rec["key"].startswith("Brown2017")
    assert lib.read_note(rec)[0] == "notes on B"
    assert not (library / "notes" / f"{old_key}.md").exists()
    pdf(library, "dTWA", "l.pdf", "10.1/l")
    lib = scan()
    assert by_doi(lib, "10.1/l")["key"].lower() != old_key.lower(), "abandoned key not reused"


def test_same_pdf_in_two_folders_is_one_entry(library, fake_meta, scan):
    fake_meta.papers.update(PAPERS)
    src = pdf(library, "to-learn", "three.pdf", "10.1/c")
    (library / "papers" / "dTWA").mkdir()
    shutil.copy(src, library / "papers" / "dTWA" / "copy_of_c.pdf")
    lib = scan()
    assert len([r for r in lib.records if r.get("doi") == "10.1/c"]) == 1
    assert len(by_doi(lib, "10.1/c")["files"]) == 2


def test_correcting_doi_to_existing_paper_merges(library, fake_meta, scan):
    fake_meta.papers.update(PAPERS)
    pdf(library, "dTWA", "c.pdf", "10.1/c")
    pdf(library, "dTWA", "l.pdf", "10.1/l")
    lib = scan()
    key_l, key_c = by_doi(lib, "10.1/l")["key"], by_doi(lib, "10.1/c")["key"]
    lib.update(by_doi(lib, "10.1/l")["id"], {"notes": "notes on L"})
    lib.update(by_doi(lib, "10.1/c")["id"], {"notes": "notes on C"})
    lib = b.Library(library, library / "library_tools")
    lib.update(by_doi(lib, "10.1/l")["id"], {"doi": "10.1/c"})
    lib = scan()
    c = by_doi(lib, "10.1/c")
    note = lib.read_note(c)[0]
    assert c["key"] == key_c and "notes on L" in note and "notes on C" in note
    assert not (library / "notes" / f"{key_l}.md").exists()
    pdf(library, "dTWA", "m.pdf", "10.1/m")
    lib = scan()
    assert by_doi(lib, "10.1/m")["key"].lower() != key_l.lower(), "merged-away key not reused"


def test_everything_consistent_after_many_papers(library, fake_meta, scan):
    fake_meta.papers.update(PAPERS)
    for i, doi in enumerate(PAPERS):
        pdf(library, "dTWA" if i % 2 else "to-learn", f"p{i}.pdf", doi)
    lib = scan()
    keys = [r["key"] for r in lib.records if r.get("key")]
    assert len(keys) == len(PAPERS)
    assert len(keys) == len({k.lower() for k in keys})
    names = [str(p.relative_to(library)).lower() for p in (library / "papers").rglob("*.pdf")]
    assert len(names) == len(set(names))
    bib = (library / "library.bib").read_text(encoding="utf-8")
    assert all(bib.count("{" + k + ",") == 1 for k in keys)
