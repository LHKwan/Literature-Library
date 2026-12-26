"""What the fourth round of test users found: citations, LaTeX, notes and files that cannot be written or read."""
import pytest

from helpers import text_pdf
from litlib import metadata
from litlib.annotated import images_of
from litlib.bibtex import bibtex
from litlib.journals import abbreviate_words
from litlib.library.bibimport import _fuller
from litlib.library.repairs import faults
from litlib.metadata import from_crossref
from litlib.records import new_record
from litlib.settings import MANY_AUTHORS
from litlib.tex import NoteTex, standard_links
from litlib.text import slug

ADA = {"given": "Ada", "family": "Byron"}


def crossref(**fields):
    return from_crossref({"DOI": "10.1/x", "type": "journal-article", "title": ["A title"], "container-title": ["Journal of Physics"],
                          "author": [ADA], "issued": {"date-parts": [[2010]]}, **fields})


def article(**fields):
    return bibtex(new_record(**{"key": "k", "title": "A title", "authors": [ADA], "year": 2010, "journal": "Journal of Physics", "journal_abbr": "J. Phys.",
                                "volume": "3", "pages": "5", "doi": "10.1/x", "type": "journal-article", "published": True, "state": "ok", **fields}))


# --- citations ------------------------------------------------------------------------------
@pytest.mark.parametrize("title, subtitle, whole", [
    ("Planck 2018 results", "VI. Cosmological parameters", "Planck 2018 results. VI. Cosmological parameters"),
    ("Dark matter", "Evidence from lensing", "Dark matter: Evidence from lensing"),
    ("Dark matter: Evidence from lensing", "Evidence from lensing", "Dark matter: Evidence from lensing"),
    ("Dark matter", "(Research Note)", "Dark matter")])
def test_the_second_half_of_a_title(title, subtitle, whole):
    assert crossref(title=[title], subtitle=[subtitle])["title"] == whole


@pytest.mark.parametrize("name, plain", [("(LIGO Scientific Collaboration", "LIGO Scientific Collaboration"), ("Virgo Collaboration)", "Virgo Collaboration"),
                                         ("(INTEGRAL)", "INTEGRAL"), ("Fermi (GBM)", "Fermi (GBM)")])
def test_brackets_around_a_group(name, plain):
    assert crossref(author=[{"name": name}])["authors"] == [{"given": "", "family": plain}]


def test_signs_that_latex_does_not_know():
    out = article(title=r"Energy with $w\lt-1$ and $a \gt b$", authors=[{"given": "S.", "family": "D\u02bcAuria"}])
    assert "$w<-1$" in out and "$a >b$" in out and "D'Auria, S." in out and "\u02bc" not in out
    assert NoteTex()(r"so $w\lt -1$, $\ltimes$").strip() == r"so $w<-1$, $\ltimes$"


def test_the_issue_is_named_only_without_a_volume():
    assert "number" not in article(issue="7")
    assert "number    = {52}" in article(issue="52", volume="") or "number  = {52}" in article(issue="52", volume="")


def test_a_list_of_very_many_authors_ends_with_others():
    many = [{"given": f"A{n}.", "family": "Name"} for n in range(MANY_AUTHORS + 1)]
    assert "author  = {Name, A0. and others}" in article(authors=many)
    assert "{Planck Collaboration} and Name, A0. and others" in article(authors=[{"given": "", "family": "Planck Collaboration"}, *many])
    assert "others" not in article(authors=many[:MANY_AUTHORS])


def test_a_series_named_like_the_book_is_not_said_twice():
    book = {"type": "book", "title": "Cosmology Today", "publisher": "Pub"}
    assert "series" not in article(**book, journal="Cosmology today") and "series" in article(**book, journal="Lectures in Physics")


@pytest.mark.parametrize("name, short", [
    ("Annales de la Faculté des sciences de Toulouse : Mathématiques", "Ann. Fac. Sci. Toulouse Math."),
    ("Journal of Cosmology and Astroparticle Physics", "J. Cosmol. Astropart. Phys."),
    ("Annales scientifiques de l'École normale supérieure", "Ann. Sci. Éc. Norm. Supér."),
    ("Comptes Rendus. Mathématique", "C. R. Math."), ("Inventiones mathematicae", "Invent. Math."),
    ("Bulletin de la Société Mathématique de France", "Bull. Soc. Math. France")])
def test_french_journals(name, short):
    assert abbreviate_words(name) == short


def test_the_file_knows_more_than_the_journal():
    old = {"title": "Resolution of singularities: I, II", "pages": "109-203, 205-326"}
    assert _fuller({"title": "Resolution of singularities: I", "pages": "109"}, old) == old
    assert _fuller({"title": "Resolution of singularities", "pages": "110"}, {"title": "Resolution", "pages": "109-203"}) == {}


@pytest.mark.parametrize("revised, found", [(2014, False), (2017, True)])
def test_a_reprint_years_later_is_not_the_publication(monkeypatch, revised, found):
    ax = {"doi": "", "title": "Generative networks", "year": 2014, "revised": revised, "authors": [ADA]}
    monkeypatch.setattr(metadata, "crossref_search", lambda *a, **k: {"year": 2020, "journal": "Magazine", "title": ax["title"]})
    assert bool(metadata._find_published({}, {}, ax)) is found


def test_every_place_with_a_lost_letter_is_named():
    rec = new_record(title="\ufffdber", journal="Zeitschrift f\ufffdr Physik", year=1922, authors=[ADA])
    assert "title and journal" in faults(rec)[0]


# --- notes ----------------------------------------------------------------------------------
def test_maths_that_ends_with_a_space():
    assert NoteTex()("follow $α\\sim 1/θ, $ they recur with $k = 3/2$.").strip() == r"follow $\alpha\sim 1/\theta,$ they recur with $k = 3/2$."
    assert NoteTex()("it costs $5 or a_b, $x$ more").strip().endswith("$x$ more")


@pytest.mark.parametrize("typed, standard", [
    ("![[fig 1.png|300]]", "![](fig%201.png)"), ("![[a.png|The gap]]", "![The gap](a.png)"),
    ("![x](images/my figure (2).png)", "![x](images/my%20figure%20%282%29.png)"), ("![](<my fig.png>)", "![](my%20fig.png)"),
    ("![](images/a.png) and ![](b.png)", "![](images/a.png) and ![](b.png)"),
    ("[the proof](Known2000.md)", "[[Known2000|the proof]]"), ("[the proof](Other.md)", "[the proof](Other.md)")])
def test_images_and_links_of_obsidian(typed, standard):
    assert standard_links(typed, lambda name: name == "Known2000") == standard


def test_images_with_spaces_are_exported():
    assert images_of("![[fig 1.png]] `![[no.png]]` ![](b.png)") == ["fig%201.png", "b.png"]


def test_topics_keep_their_accents():
    assert slug("Gödel Moiré_patterns") == "gödel-moiré-patterns"


@pytest.fixture
def lib(library, fake_meta, scan):
    title = "Fault-tolerant quantum computation by anyons"
    fake_meta.papers["10.1000/a"] = ("Kitaev", 2003, title)
    text_pdf(library / "papers" / "a.pdf", [[title, *[title] * 12]], subject="10.1000/a")
    return scan()


def test_a_topic_known_with_other_accents(lib):
    lib.records[0]["tags"] = ["moire"]
    assert lib._topic("Moiré") == "moire" and lib._topic("Gödel") == "gödel"


def test_a_read_only_note_stays(lib):
    rec = lib.records[0]
    lib.write_note(rec, "Mine")
    path = lib.note_path(rec)
    path.chmod(0o444)
    before = path.read_bytes()
    with pytest.raises(ValueError, match="read-only"):
        lib.write_note(rec, "Other")
    assert path.read_bytes() == before and lib.read_note(rec)[0] == "Mine"
    path.chmod(0o644)


def test_line_ends_of_windows_stay(lib):
    rec = lib.records[0]
    lib.write_note(rec, "One\nTwo")
    path = lib.note_path(rec)
    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    lib.write_note(rec, lib.read_note(rec)[0] + "\nThree")
    data = path.read_bytes()
    assert data.count(b"\n") == data.count(b"\r\n") and lib.read_note(rec)[0] == "One\nTwo\nThree"


def test_an_image_named_without_its_folder(lib):
    folder = lib.notes_dir / "images"
    folder.mkdir(parents=True)
    (folder / "fig 1.png").write_bytes(b"\x89PNG")
    assert lib.note_image("notes/fig 1.png")[0] == (folder / "fig 1.png").resolve()
    assert lib.note_image("notes/../library.bib") is None and lib.note_image("notes/none.png") is None


def test_a_locked_pdf_that_was_renamed_is_not_gone(lib, scan, monkeypatch):
    from litlib.library import scanning
    old = lib.pdf_path(lib.records[0]["files"][0])
    old.rename(old.with_name("other name.pdf"))
    real = scanning.file_sha1

    def closed(path):
        raise PermissionError(13, "Permission denied", str(path))
    monkeypatch.setattr(scanning, "file_sha1", closed)
    lib = scan()
    assert lib.records[0]["state"] == "ok" and len(lib.records[0]["files"]) == 1
    monkeypatch.setattr(scanning, "file_sha1", real)
    lib = scan()
    assert len(lib.records) == 1 and lib.records[0]["state"] == "ok" and not lib.records[0].get("removed_files")
