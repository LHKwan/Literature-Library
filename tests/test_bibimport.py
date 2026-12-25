"""Importing a .bib file: what Zotero, Mendeley and JabRef write, and what the library makes of it."""
import pytest

import build_library as b
from helpers import text_pdf
from litlib import bibfile
from litlib.library import bibimport
from litlib.settings import NetworkError, ServiceBusyError

CHAINS, LIMITS = "Quantum dynamics of spin chains", "Classical limits of quantum maps"
ZOTERO = r"""
@article{smith_quantum_2020,
	title = {Quantum dynamics of spin chains},
	volume = {91},
	url = {https://link.aps.org/doi/10.1103/PhysRevB.91.1},
	doi = {10.1103/PhysRevB.91.1},
	number = {16},
	journal = {Physical Review B},
	author = {Smith, Anna and Schollw{\"o}ck, Ulrich},
	month = apr,
	year = {2020},
	note = {arXiv:1407.1832 [cond-mat]},
	keywords = {Spin chains, Condensed Matter - Strongly Correlated Electrons},
	pages = {165112},
	annote = {Uses \$H = {\textbackslash}sum\_i h\_i\$.

Second paragraph},
	annote = {A second note},
	file = {Full Text PDF:files/12/Smith - 2020 - Quantum.pdf:application/pdf;Supplementary:files/13/extra.pdf:application/pdf;Snapshot:files/14/x.html:text/html},
}

@phdthesis{jones_classical_2019,
	title = {Classical limits of quantum maps},
	school = {ETH Z{\"u}rich},
	author = {Jones, Bob},
	year = {2019},
}
"""


@pytest.fixture
def lib(library, fake_meta, scan):
    fake_meta.papers["10.1103/physrevb.91.1"] = ("Smith", 2020, CHAINS)
    return scan()


def by_key(lib, key):
    return next(r for r in lib.records if r.get("key") == key)


def one(text):
    entries, unread = bibfile.read_bib(text)
    assert len(entries) == 1 and not unread
    return bibfile.describe(entries[0])


# --- the file ---------------------------------------------------------------------------------
@pytest.mark.parametrize("tex, text", [
    (r"Schr{\"o}dinger's \emph{cat} in ${\mathbb Z}_2$", r"Schrödinger's cat in ${\mathbb Z}_2$"),
    (r"\'{E}lectron {\'\i}ndice {\o}re na{\"\i}ve {\v S} Erd{\H o}s {\L}ukasz \AA ngstr\"om", "Électron índice øre naïve Š Erdős Łukasz Ångström"),
    (r"{{GaAs}} at 5\% \& $\alpha$--$\beta$", r"GaAs at 5% & $\alpha$–$\beta$"),
    (r"\${\textbackslash}mathbb\{Z\}\_2\$ order in {\textalpha}-RuCl\textsubscript{3}", r"$\mathbb{Z}_2$ order in $\alpha$-RuCl$_{3}$"),
    (r"\$5 and $x$", "$5 and $x$"),
    (r"\alpha-RuCl$_3$ {\textendash} {\textquotedblleft}b{\textquotedblright}", r"$\alpha$-RuCl$_3$ – “b”"),
    (r"a\~{}b x\^{}2 \cite{foo}", "a~b x^2 foo"),
    ("{Bose}--{Einstein}\n\tcondensation", "Bose–Einstein condensation"),
])
def test_plain_text(tex, text):
    assert bibfile.plain(tex) == text


@pytest.mark.parametrize("field, names", [
    (r"Schollw{\"o}ck, Ulrich and {LIGO Scientific Collaboration} and others", ["Ulrich|Schollwöck", "|LIGO Scientific Collaboration", "|others"]),
    ("van der Waals, J. D. and King, Jr., Martin Luther", ["J. D.|van der Waals", "Martin Luther|King Jr."]),
    (r"Alexei Kitaev and Ludwig {van Beethoven} and {\"O}zg{\"u}r, A and {Smith and Co}", ["Alexei|Kitaev", "Ludwig|van Beethoven", "A.|Özgür", "|Smith and Co"]),
    ("family=Beijeren, given=H., prefix=van, useprefix=true AND Plato", ["H.|van Beijeren", "|Plato"]),
])
def test_people(field, names):
    assert [f"{p['given']}|{p['family']}" for p in bibfile.people(field)] == names


@pytest.mark.parametrize("field, path", [
    (r"Full Text PDF:files/47/a\;b\: c.pdf:application/pdf;Snapshot:files/48/x.html:text/html", "files/47/a;b: c.pdf"),
    (r"PDF:E\:\\some\\folder\\_x.pdf:application/pdf", r"E:\some\folder\_x.pdf"),
    (r"PDF:E:\some\folder\x.pdf:application/pdf", r"E:\some\folder\x.pdf"),
    (r":C$\backslash$:/Users/Jane/x.pdf:pdf", "C:/Users/Jane/x.pdf"),
    (r":C$\backslash$:/Users/Jane/My\_x \& y.pdf:pdf", "C:/Users/Jane/My_x & y.pdf"),
    (r":C$\backslash$:/U/G{\'{e}}rard.pdf:pdf", "C:/U/Gérard.pdf"),
    (":Users/me/a.pdf:pdf;::", "/Users/me/a.pdf"),
    (r"C:\Papers\a.pdf", r"C:\Papers\a.pdf"),
    ("/home/u/a.pdf", "/home/u/a.pdf"),
    ("file:///home/u/a.pdf", "/home/u/a.pdf"),
    ("a.pdf:pdf", "a.pdf"),
])
def test_paths_of_pdfs(field, path):
    files = one("@misc{x, title={T}, file = {" + field + "}}")["files"]
    assert len(files) == 1 and path in files[0]["paths"]


def test_strings_quotes_parentheses_and_what_is_broken():
    entries, unread = bibfile.read_bib("""Some words, me@example.com (yes).
@string{prb = "Phys. Rev. B"} @comment{jabref-meta: databaseType:bibtex;}
@article(a1, title="A {"}quoted{"} title" # { and more}, journal=prb, year=1999, author="A. Author", month=1#"~"#jan)
@article{broken, title={One {brace}, year=2000}

@book{b1, title={Second}, editor={Ed, I.}, year=2002}""")
    assert [e["key"] for e in entries] == ["a1", "b1"] and len(unread) == 1 and "broken" in unread[0]
    a, book = map(bibfile.describe, entries)
    assert a["meta"]["title"] == 'A "quoted" title and more' and a["meta"]["journal_abbr"] == "Phys. Rev. B"
    assert book["kind"] == "book" and book["meta"]["editors_only"] and book["meta"]["authors"][0]["family"] == "Ed"


def test_numbers_and_kinds():
    p = one("@misc{w, title={A preprint}, publisher={arXiv}, author={White, S.}, year={2020}, doi={10.48550/arXiv.2001.12345}}")
    assert (p["kind"], p["meta"]["doi"], p["meta"]["arxiv"], p["meta"]["publisher"]) == ("preprint", "", "2001.12345", "")
    p = one("@article{m, title={T}, journal={arXiv}, arxivId={cond-mat/0403310}, eprint={cond-mat/0403310}, year={in press}}")
    assert (p["kind"], p["meta"]["arxiv"], p["meta"]["journal"], p["meta"]["year"]) == ("preprint", "cond-mat/0403310", "", 0)
    p = one(r"@article{n, title={T}, journal={\prl}, doi={not a doi}, date={1999-05-01}, url={https://doi.org/10.1103/PhysRevLett.1.1}}")
    assert (p["kind"], p["meta"]["doi"], p["meta"]["journal"], p["meta"]["year"]) == ("article", "10.1103/PhysRevLett.1.1", "Physical Review Letters", 1999)
    p = one("@mastersthesis{t, title={T}, school={ETH}, year=2001}")
    assert (p["kind"], p["meta"]["degree"], p["meta"]["institution"]) == ("thesis", "master", "ETH")


def test_mendeley_tags_and_groups():
    p = one("@article{m, title={T}, mendeley-tags={spin liquid}, keywords={spin liquid,anyons}, mendeley-groups={Thesis/Chapter 1,Spin liquids}}")
    assert (p["own_keywords"], p["keywords"], p["groups"]) == (["spin liquid"], ["spin liquid", "anyons"], ["Thesis - Chapter 1", "Spin liquids"])


# --- the library ------------------------------------------------------------------------------
def test_preview_saves_nothing(lib, fake_meta):
    out = lib.bib_preview(ZOTERO)
    a, t = out["items"]
    assert (a["title"], a["authors"], a["venue"], a["usual"], a["existing"]) == (CHAINS, "Smith, Schollwöck", "Phys. Rev. B 91, 165112", "Smith2020", None)
    assert a["name"] == "Smith2020_Quantum_Dynamics_Spin_Chains" and a["topics"][0] == "spin-chains" and a["own"] == []
    assert [f["here"] for f in a["files"]] == [False, False] and not a["files"][0]["full"]
    assert t["venue"] == "PhD thesis, ETH Zürich" and not lib.records and not fake_meta.calls


def test_import_with_notes_topics_and_keys(lib, fake_meta):
    out = lib.bib_import(ZOTERO, {"topics": ["spin-chains"], "projects": ["Thesis"], "own_keys": True})
    assert (out["added"], out["known"], out["rekeyed"], len(out["files"])) == (2, 0, [], 2)
    rec, thesis = by_key(lib, "smith_quantum_2020"), by_key(lib, "jones_classical_2019")
    assert rec["tags"] == ["spin-chains"] and rec["projects"] == thesis["projects"] == ["Thesis"]
    assert lib.read_note(rec)[0] == "Uses $H = \\sum_i h_i$.\n\nSecond paragraph\n\nA second note"
    assert rec["authors"][1] == {"given": "Ulrich", "family": "Schollwöck"} and not fake_meta.calls, "no service is asked yet"
    assert thesis["locked"] and thesis["institution"] == "ETH Zürich"
    lib.complete_import()
    assert fake_meta.calls == ["10.1103/physrevb.91.1"], "only what has a number is looked up"
    assert rec["key"] == "smith_quantum_2020" and "We study it" in rec["abstract"] and "imported" not in rec
    lib.scan()
    assert len(fake_meta.calls) == 1, "once"
    assert "smith_quantum_2020" in (lib.root / "library.bib").read_text(encoding="utf-8")


def test_again_changes_nothing(lib):
    lib.bib_import(ZOTERO, {"own_keys": True})
    lib.complete_import()
    rec = by_key(lib, "smith_quantum_2020")
    lib.write_note(rec, "Only my own words now")
    out = lib.bib_import(ZOTERO, {"own_keys": True})
    lib.complete_import()
    assert (out["added"], out["known"], len(lib.records)) == (0, 2, 2)
    assert lib.read_note(rec)[0] == "Only my own words now"


def test_pdfs_get_the_name_wanted(lib, tmp_path):
    paper = text_pdf(tmp_path / "a.pdf", [[CHAINS, "A. Smith"]]).read_bytes()
    extra = text_pdf(tmp_path / "b.pdf", [["Tables of data"]]).read_bytes()
    slides = text_pdf(tmp_path / "c.pdf", [["Slides of a talk"]]).read_bytes()
    out = lib.bib_import(ZOTERO, {"projects": ["Thesis"], "own_keys": True})
    rid = out["files"][0]["id"]
    assert out["files"][0]["name"] == "Smith - 2020 - Quantum.pdf"
    lib.attach_imported(rid, "Smith - 2020 – Quantum.pdf", "Full Text PDF", paper)
    lib.attach_imported(rid, "extra.pdf", "Supplementary Material", extra)
    lib.attach_imported(rid, "talk: slides.pdf", "", slides, keep_name=True)
    rec = by_key(lib, "smith_quantum_2020")
    stem = "Smith2020_Quantum_Dynamics_Spin_Chains"
    assert [(f["folder"], f["name"], f["role"]) for f in rec["files"]] == [
        ("Thesis", f"{stem}.pdf", "main"), ("Thesis", f"{stem}_SI.pdf", "si"), ("Thesis", "talk_ slides.pdf", "other")]
    assert not rec["link_only"] and all(lib.pdf_path(f).is_file() for f in rec["files"])
    lib.complete_import()
    lib.scan()
    assert [f["name"] for f in rec["files"]][2] == "talk_ slides.pdf"
    assert not lib.bib_import(ZOTERO, {})["files"], "it has its PDF now"


def test_pdfs_with_a_full_path_are_copied_by_the_app(lib, tmp_path, capsys):
    mine = text_pdf(tmp_path / "Zotero" / "ünal.pdf", [[LIMITS]])
    before = mine.read_bytes()
    text = ("@article{a, title={%s}, author={Jones, B.}, year=2019, file={PDF:%s:application/pdf}}\n"
            "@article{b, title={Another paper of mine}, year=2020, author={X, Y}, file={PDF:%s:application/pdf}}\n") % (
        LIMITS, str(mine).replace("\\", "\\\\").replace(":", "\\:"), str(tmp_path / "gone.pdf").replace("\\", "\\\\").replace(":", "\\:"))
    items = lib.bib_preview(text)["items"]
    assert [(it["files"][0]["here"], it["files"][0]["full"]) for it in items] == [(True, True), (False, True)]
    out = lib.bib_import(text, {})
    lib.complete_import([f for f in out["files"] if f["here"]], keep_names=True)
    assert by_key(lib, "Jones2019")["files"][0]["name"] == "ünal.pdf" and mine.read_bytes() == before
    (tmp_path / "page.pdf").write_text("<html>Please sign in</html>")
    lib.complete_import([{"id": by_key(lib, "X2020")["id"], "paths": [str(tmp_path / "page.pdf")]}])
    assert "not a PDF" in capsys.readouterr().out and not by_key(lib, "X2020")["files"]


def test_a_pdf_the_library_could_not_identify(lib, tmp_path):
    data = text_pdf(lib.papers / "scan.pdf", [["Hardly any words"]]).read_bytes()
    lib.scan()
    assert lib.records[0]["state"] == "unidentified"
    rid = lib.bib_import(ZOTERO, {})["files"][0]["id"]
    lib.attach_imported(rid, "Smith.pdf", "", data)
    assert len(lib.records) == 2 and by_key(lib, "Smith2020")["files"][0]["name"].startswith("Smith2020_")
    assert len(list(lib.papers.rglob("*.pdf"))) == 1


def test_papers_known_already_get_what_they_lack(lib):
    lib.add("10.1103/PhysRevB.91.1", tags=["mine"])
    out = lib.bib_import(ZOTERO, {"topics": ["spin-chains"], "own_keys": True})
    rec = by_key(lib, "Smith2020")
    assert (out["added"], out["known"]) == (1, 1) and rec["tags"] == ["mine", "spin-chains"]
    assert rec["volume"] == "1" and "second note" in lib.read_note(rec)[0], "its data stay"


def test_listed_twice_errata_and_editions(lib):
    text = """@article{a, title={On the flow of gases}, author={X, A}, year=2001, doi={10.1000/a}}
@article{b, title={On the flow of gases}, author={X, A}, year=2001, keywords={gas}}
@article{c, title={On the flow of gases}, author={X, A}, year=2002, doi={10.1000/erratum}}
@book{d, title={Theory of heat and work}, author={Y, B}, year=1980} @book{e, title={Theory of heat and work}, author={Y, B}, year=1999}"""
    items = lib.bib_preview(text)["items"]
    assert [(it["key"], it["times"]) for it in items] == [("a", 2), ("c", 1), ("d", 1), ("e", 1)] and items[0]["topics"] == ["gas"]
    out = lib.bib_import(text, {"skip": [1, 3], "own_keys": True})
    assert out["added"] == 2 and {r["key"] for r in lib.records} == {"a", "d"}


def test_keys_that_cannot_be_kept(lib):
    lib.new_entry({"title": "Something else", "key": "taken"})
    out = lib.bib_import("@article{Taken, title={First paper}, author={A, B}, year=2001}\n@article{1999:x, title={Second paper}, author={C, D}, year=2002}",
                         {"own_keys": True})
    assert out["rekeyed"] == [["Taken", "A2001"], ["1999:x", "C2002"]] and {"A2001", "C2002"} < {r["key"] for r in lib.records}


def test_services_that_do_not_answer(lib, fake_meta, monkeypatch):
    lib.bib_import(ZOTERO, {})
    rec = by_key(lib, "Smith2020")
    for err in (ServiceBusyError("api.crossref.org: busy"), NetworkError("api.crossref.org: no network")):
        def fail(ids, info, err=err):
            raise err
        monkeypatch.setattr(bibimport, "fetch_metadata", fail)
        lib.complete_import()
        assert rec["imported"] and rec["volume"] == "91", "as in the file"
    monkeypatch.setattr(bibimport, "fetch_metadata", fake_meta.fetch)
    b.State.offline = False
    lib.scan()
    assert "imported" not in rec and rec["volume"] == "1"


def test_a_number_of_another_paper(lib, fake_meta):
    fake_meta.papers["10.1000/wrong"] = ("Else", 1990, "Growth of tomatoes in winter")
    lib.bib_import("@article{x, title={%s}, author={Jones, B}, year=2019, doi={10.1000/wrong}}\n"
                   "@article{y, title={Never registered}, author={Moore, C}, year=2011, journal={J. Old}, doi={10.1000/none}}" % LIMITS, {})
    lib.complete_import()
    assert by_key(lib, "Jones2019")["title"] == LIMITS and by_key(lib, "Moore2011")["journal"] == "J. Old"
    calls = len(fake_meta.calls)
    lib.scan()
    assert len(fake_meta.calls) == calls


def test_a_subtitle_left_out(lib, fake_meta):
    fake_meta.papers["10.1000/long"] = ("Jones", 2018, "Heat: a long account of everything that was measured between two world wars in Europe")
    lib.bib_import("@article{x, title={Heat}, author={Jones, B}, year=2019, doi={10.1000/long}}", {})
    lib.complete_import()
    assert lib.records[0]["title"].startswith("Heat: a long")


def test_two_entries_turn_out_to_be_one_paper(lib, fake_meta, monkeypatch):
    full = {**fake_meta.fetch({"doi": "10.1103/physrevb.91.1"}, {}), "arxiv": "1407.1832"}
    monkeypatch.setattr(bibimport, "fetch_metadata", lambda ids, info: dict(full))
    lib.bib_import("@misc{p, title={Quantum dynamics of long spin chains}, author={Smith, A}, year=2014, eprint={1407.1832}, archiveprefix={arXiv}, annote={One}}\n"
                   "@article{q, title={%s}, author={Smith, A}, year=2020, doi={10.1103/PhysRevB.91.1}, annote={Two}}" % CHAINS, {"own_keys": True})
    assert len(lib.records) == 2
    lib.complete_import()
    assert len(lib.records) == 1 and lib.records[0]["arxiv"] == "1407.1832"
    assert set(lib.read_note(lib.records[0])[0].split()) == {"One", "Two"}
