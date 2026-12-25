"""What the test users of the second round found in citations: names, proceedings, titles in LaTeX, keys."""
import pytest

from litlib import citations, metadata
from litlib.bibfile import describe, read_bib
from litlib.bibtex import bibtex
from litlib.cleanup import merge_authors, tidy_title
from litlib.formulas import mathml_to_tex, single_formulas
from litlib.library.handedits import parse_authors
from litlib.library.notes import note_name
from litlib.names import whole_surnames
from litlib.records import new_record
from litlib.settings import ServiceBusyError


@pytest.fixture
def lib(library, fake_meta, scan):
    return scan()


def person(name):
    family, _, given = name.partition(", ")
    return {"given": given, "family": family}


@pytest.mark.parametrize("typed", ["Das, Shankar P.", "Feynman, Richard P.", "Smith, John A.", "Smith, J. A.", "van der Waals, Johannes D."])
def test_family_name_first_with_a_middle_initial(typed):
    assert parse_authors(typed) == [person(typed)]


@pytest.mark.parametrize("here, there, kept", [
    ("Valderrama, Manuel Pavon", "Pavon Valderrama, M.", "Pavon Valderrama, Manuel"), ("Bustillo, Juan Calderón", "Calderon-Bustillo, Juan", "Calderón Bustillo, Juan"),
    ("de Mello, E. R. Bezerra", "Bezerra de Mello, E.R.", "Bezerra de Mello, E. R."), ("Lee, David Morris", "Lee, D.", "Lee, David Morris"),
    ("Das Sarma, S.", "Sarma, S. Das", "Das Sarma, S.")])
def test_surnames_as_inspire_has_them(here, there, kept):
    assert whole_surnames([person(here)], [person(there)]) == [person(kept)]


def found(authors, kind="journal-article"):
    return {"authors": [person(a) for a in authors], "type": kind, "doi": "10.1/x", "arxiv": ""}


def test_inspire_is_asked_only_in_doubt(monkeypatch):
    asked = []
    monkeypatch.setattr(metadata.State, "offline", False)
    monkeypatch.setattr(citations, "inspire_authors", lambda paper: asked.append(paper) or [person("Corda, Christian")])
    assert metadata._with_whole_names(found(["White, Steven R."]), None)["authors"] == [person("White, Steven R.")] and not asked
    proceedings = found(["Corda, Christian", "Simos, Theodore E.", "Tsitouras, Ch."], "proceedings-article")
    assert metadata._with_whole_names(proceedings, None)["authors"] == [person("Corda, Christian")] and len(asked) == 1

    def busy(paper):
        raise ServiceBusyError("inspirehep.net: busy")
    monkeypatch.setattr(citations, "inspire_authors", busy)
    assert metadata._with_whole_names(found(["Bustillo, Juan Calderón"]), None)["authors"] == [person("Bustillo, Juan Calderón")]


def test_names_in_another_script_or_with_a_lost_letter():
    arxiv = [person("Volkov, M. K."), person("Rañada, Antonio F.")]
    assert merge_authors([person("ВОЛКОВ, М.К."), person("РАНЬЯДА, А.")], arxiv) == arxiv
    assert merge_authors([person("Volkov, M. K."), person("Ra\ufffdada, Antonio F.")], arxiv) == arxiv


@pytest.mark.parametrize("title, written", [
    ("the approach to N = ∞", r"N = $\infty$"), ("Four loop 𝒩=8 supergravity", "loop N=8"), ("σ models of CO₂ with x ⩽ 3 and a − b", r"$\sigma$ models of CO$_{2}$ with x $\leq$ 3 and a $-$ b"),
    ("Schrödinger’s naïve ß", "Schrödinger’s naïve ß"), ("$α$ and β", r"$\alpha$ and $\beta$"), ("10 ± 2 °C", "10 ± 2 °C")])
def test_signs_that_latex_does_not_know(title, written):
    rec = {"key": "A2001", "title": title, "authors": [person("A, B")], "year": 2001, "published": True, "type": "journal-article", "doi": "10.1/x", "journal": "J"}
    assert written in bibtex(rec)


def test_formulas_without_packages():
    assert single_formulas(r"to $$\varvec{\alpha }({{\varvec{m}}}_{{\varvec{Z}}}^2)$$ now") == r"to $\alpha(m_Z^2)$ now"
    assert single_formulas(r"The $$\upmu $$ and $$\upsilon $$ x") == r"The $\mu$ and $\upsilon$ x"
    assert mathml_to_tex("in<math><msup><mi>e</mi><mo>±</mo></msup><mi>p</mi></math>and<math><mn>8</mn><mtext>TeV or so</mtext></math>.") \
        == r"in $e^\pm p$ and $8\mbox{TeV or so}$."


@pytest.mark.parametrize("title, kept", [("SU( N ) gauge theories", "SU(N) gauge theories"), ("EMISSION LINES*", "EMISSION LINES"), ("Imaging Sagittarius A*", "Imaging Sagittarius A*")])
def test_spaces_and_marks(title, kept):
    assert tidy_title(title) == kept


def test_a_series_of_proceedings_in_a_bib_file():
    entry = read_bib('@inproceedings{Perez:2020fqn, title="T", booktitle="37th Symposium", series="PoS", volume="LATTICE2019", pages="276", year=2020}')[0][0]
    meta = describe(entry)["meta"]
    assert (meta["journal"], meta["volume"], meta["pages"]) == ("PoS", "LATTICE2019", "276")


def test_keys_of_ads_and_dblp_are_kept(lib):
    out = lib.bib_import("@article{2009CQGra..26p3001B, title={First paper}, author={A, B}, year=2009}\n@article{2003A&A...400..1X, title={Second one}, "
                         "author={C, D}, year=2003}\n@article{DBLP:journals/x/Y20, title={Third kind}, author={E, F}, year=2020}", {"own_keys": True})
    assert out["rekeyed"] == [] and {"2009CQGra..26p3001B", "2003A&A...400..1X", "DBLP:journals/x/Y20"} <= {r["key"] for r in lib.records}


def test_notes_files_have_names_that_windows_allows(lib):
    assert note_name("DBLP:journals/x/Y20") == "DBLP-journals-x-Y20.md" and note_name("Kitaev2003") == "Kitaev2003.md"
    lib.new_entry({"title": "A paper", "key": "Perez:2020fqn"})
    rec = next(r for r in lib.records if r.get("key") == "Perez:2020fqn")
    lib.write_note(rec, "my notes")
    assert (lib.notes_dir / "Perez-2020fqn.md").exists() and not (lib.notes_dir / "Perez:2020fqn.md").exists()
    with pytest.raises(ValueError, match="already exists"):   # two keys never share a file
        lib.new_entry({"title": "Another paper", "key": "Perez-2020fqn"})


def test_a_preprint_added_again_by_the_doi_of_its_publication(lib, monkeypatch):
    preprint = {"title": "Reduced model", "authors": [person("Butti, Pietro")], "year": 2021, "arxiv": "2111.00386", "type": "preprint", "published": False}
    rec = new_record(state="ok", key="Butti2021", **preprint)
    lib.records.append(rec)
    published = {**preprint, "year": 2022, "doi": "10.22323/1.396.0334", "journal": "PoS", "volume": "LATTICE2021", "pages": "334", "published": True,
                 "type": "proceedings-article"}
    monkeypatch.setattr("litlib.library.adding.fetch_metadata", lambda ids, info: published)
    assert lib.add("10.22323/1.396.0334", pdf=False) == "Butti2021"
    assert rec["published"] and (rec["journal"], rec["pages"]) == ("PoS", "334")
