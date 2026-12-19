"""Supplementary material: recognised, kept with its paper, renamed ``..._SI.pdf``, and
never shown as a duplicate."""
import json

import pytest

import build_library as b
from helpers import text_pdf
from litlib.supplements import looks_like_supplement, supplement_name

TITLE = "Quantum dynamics of spin chains"
PAPERS = {"10.1/a": ("Smith", 2020, TITLE), "10.1/z": ("Jones", 2019, "Classical limits")}


def main_pdf(path, doi="10.1/a"):
    return text_pdf(path, [[TITLE, "A. Smith", "Abstract. We study spin chains.",
                            "Details are in the Supplemental Material [12]."]], subject=doi)


def si_pdf(path, doi="", heading="Supplemental Material for"):
    return text_pdf(path, [[heading, TITLE, "A. Smith", "S1. Derivation of Eq. (3)"]], subject=doi)


def files(lib, key="Smith2020"):
    rec = next(r for r in lib.records if r.get("key") == key)
    return sorted((f["name"], f.get("role", "")) for f in rec["files"])


def row(lib, key="Smith2020"):
    return next(r for r in lib.rows()["papers"] if r["key"] == key)


# First lines of real supplements (Science, MDPI, RSC, Nature, APS, ACS, Wiley).
FILLER = "x\n" * 30


@pytest.mark.parametrize("text", [
    "Supplemental Material for: Quantum dynamics",
    "SUPPLEMENTARY INFORMATION\ndoi:10.1038/nature12345",
    "Supporting Information\nfor\nQuantum dynamics",
    "Phys. Rev. B 102, 014303\nSupplementary Note 1",
    "Electronic Supplementary Information (ESI)",
    "Supplement to \u201cQuantum dynamics\u201d",
    "www.sciencemag.org/content/348/6239/1115/suppl/DC1\nSupplementary Materials for\nTuning",
    "Materials 2021 Supplementary Information www.mdpi.com/journal/materials\nIn-silico",
    # RSC: only a footer says so, after the figure's axis labels
    "25 50 75\n(d\n" + FILLER + "Supplementary Information (SI) for Nanoscale.\n"
    "This journal is \u00a9 The Royal Society of Chemistry 2026",
    "Title\n" + FILLER + "Electronic Supplementary Material (ESI) for Physical Chemistry "
    "Chemical Physics. This journal is \u00a9 the Owner Societies 2015",
    "Supporting Information for Adv. Mater., DOI: 10.1002/adma.201601234",
    # no heading at all, but captions numbered with S
    "S1. Model\nWe use it.\nFIG. S1. The phase diagram\n0.5 1.0\nFIG. S2: Spectra of",
    "Supplementary Figure 1 | Sample\nSupplementary Figure 2 | Data",
])
def test_supplement_texts(text):
    assert looks_like_supplement(text)


@pytest.mark.parametrize("text", [
    "Quantum dynamics of spin chains\nA. Smith\n" + "line\n" * 10 + "see the Supplemental Material",
    "Supplementary motor area activity in sleep",  # a title, not a supplement
    "Quantum dynamics\nAbstract. We study it; details are given in the\nSupplemental Material.",
    "Quantum dynamics\nDetails are in the Supplemental Material [12]",  # not at the start
    "Quantum dynamics\nSupplemental Material, Sec. S2, gives the proof",
    # Springer's box on a paper's first page, on one line or two
    "Title\nElectronic supplementary material\nThe online version of this article contains",
    "Title\nElectronic supplementary material The online version of this article (doi:x)",
    "Title\nSupplementary Information is linked to the online version of the paper",
    "Title\nSupplementary information accompanies this paper",
    "Title\nSupplementary Figure 3 shows the full data set",
    "Title\nas shown in\nFig. S1. The gap closes",  # one cited figure is not a caption list
    # ACS papers' banner; Wiley/Angewandte footnotes on the paper itself
    "Title\nA. Smith\nACCESS | Metrics & More | Article Recommendations | *s\u0131 Supporting Information\n"
    "ABSTRACT: We study",
    "Title\nSupporting information and the ORCID identification number(s) for the author(s)",
    "Title\nSupporting information for this article is given via a link at the end of the "
    "document https://doi.org/10.1002/anie.2020 DOI",
    # the ACS banner split into lines by the text extractor
    "Title\nA. Smith\nB. Jones\nUniversity\nArticle Recommendations\nSupporting Information\nABSTRACT: We",
    # figures of the supplement cited at the start of wrapped lines
    "Title\nthe gap closes, as shown in\nFig. S1. The transition is sharp and as we see in\nFig. S3. We find",
    "",
])
def test_paper_texts(text):
    assert not looks_like_supplement(text)


@pytest.mark.parametrize("name", [
    "41567_2022_1844_MOESM1_ESM.pdf", "1-s2.0-S0012345678-mmc1.pdf", "nl1c01234_si_001.pdf",
    "adma201601234-sup-0001-SuppMat.pdf", "pnas.2309387120.sapp.pdf", "science.abc1234_sm.pdf",
    "njpaac1234supp1.pdf", "SM.pdf", "supplement.pdf", "Supplementary_Material.pdf",
    "suppl_info.pdf", "Smith2020_Quantum_SI.pdf", "Smith2020_Quantum_SI2.pdf",
])
def test_supplement_names(name):
    assert supplement_name(name)


@pytest.mark.parametrize("name", [
    "doped_Si.pdf", "Si_nanowires.pdf", "Physics beyond the SM.pdf", "SM_Higgs_search.pdf",
    "PhysRevB.102.014303.pdf", "s41567-022-01844-0.pdf", "support_vector.pdf",
    "Superconductivity.pdf", "2003.02806v2.pdf", "Smith2020_Quantum.pdf",
    "Epitaxial_graphene_on_Si_111.pdf", "MoS2-SUP-1.pdf",
])
def test_paper_names(name):
    assert not supplement_name(name)


@pytest.fixture
def meta(fake_meta):
    fake_meta.papers.update(PAPERS)
    return fake_meta


def test_supplement_found_by_title_goes_with_its_paper(library, meta, scan):
    main_pdf(library / "papers" / "paper.pdf")
    scan()
    si_pdf(library / "papers" / "supp.pdf")  # no DOI: matched by the title on its first page
    lib = scan()
    assert len(lib.records) == 1
    assert files(lib) == [("Smith2020_Quantum_Dynamics_Spin_Chains.pdf", ""),
                          ("Smith2020_Quantum_Dynamics_Spin_Chains_SI.pdf", "si")]
    r = row(lib)
    assert r["duplicate"] is False, "a supplement is not a duplicate"
    assert [f["role"] for f in r["files"]] == ["main", "si"], "the paper's own PDF first"


def test_supplement_carrying_the_papers_doi(library, meta, scan):
    main_pdf(library / "papers" / "paper.pdf")
    si_pdf(library / "papers" / "a_supp.pdf", doi="10.1/a")  # found first, same DOI
    lib = scan()
    assert len(lib.records) == 1
    assert [role for _, role in files(lib)] == ["", "si"]
    assert row(lib)["files"][0]["name"].endswith("Spin_Chains.pdf")


def test_supplement_found_before_its_paper_in_one_scan(library, meta, scan):
    si_pdf(library / "papers" / "a_supp.pdf")  # sorted first, no DOI, paper not known yet
    main_pdf(library / "papers" / "paper.pdf")
    lib = scan()
    assert len(lib.records) == 1, "it waits for the paper found later in the same scan"
    assert [role for _, role in files(lib)] == ["", "si"]


def test_supplement_known_by_its_file_name_only(library, meta, scan):
    """Nature's download: no heading on the page, only "MOESM1_ESM" in the name."""
    main_pdf(library / "papers" / "paper.pdf")
    scan()
    text_pdf(library / "papers" / "41567_2020_1_MOESM1_ESM.pdf",
             [[TITLE, "A. Smith", "Contents", "1. Sample growth"]])
    lib = scan()
    assert len(lib.records) == 1
    assert [role for _, role in files(lib)] == ["", "si"]


def test_supplement_known_by_publisher_footer(library, meta, scan):
    main_pdf(library / "papers" / "paper.pdf")
    scan()
    text_pdf(library / "papers" / "c5cp00323g1.pdf",
             [["Figure 1", TITLE, "A. Smith"] + ["data"] * 20
              + ["Electronic Supplementary Material (ESI) for Physical Chemistry Chemical "
                 "Physics. This journal is (c) the Owner Societies 2015"]])
    lib = scan()
    assert [role for _, role in files(lib)] == ["", "si"]


def test_supplement_before_its_paper_in_later_scans(library, meta, scan):
    """The SI (with the paper's DOI) comes first; the paper is downloaded a day later."""
    si_pdf(library / "papers" / "SM.pdf", doi="10.1/a")
    lib = scan()
    assert len(lib.records) == 1 and [role for _, role in files(lib)] == ["si"]
    assert row(lib)["duplicate"] is False
    main_pdf(library / "papers" / "paper.pdf")
    lib = scan()
    assert len(lib.records) == 1
    assert files(lib) == [("Smith2020_Quantum_Dynamics_Spin_Chains.pdf", ""),
                          ("Smith2020_Quantum_Dynamics_Spin_Chains_SI.pdf", "si")]


def test_supplement_citing_another_paper_in_the_library(library, meta, scan):
    """APS supplements carry no DOI of their own, but their references have DOIs: the one
    found must not file the supplement under the paper it cites."""
    main_pdf(library / "papers" / "paper.pdf")
    text_pdf(library / "papers" / "other.pdf", [["Classical limits", "B. Jones"]], subject="10.1/z")
    scan()
    text_pdf(library / "papers" / "SM.pdf",
             [["Supplemental Material for", TITLE, "A. Smith", "S1. Derivation"],
              ["References", "[1] B. Jones, Classical limits, doi:10.1/z"]])
    lib = scan()
    assert len(lib.records) == 2
    assert [role for _, role in files(lib)] == ["", "si"]
    assert [role for _, role in files(lib, "Jones2019")] == [""]


def test_supplement_never_takes_a_cited_papers_doi(library, meta, scan):
    """Its paper is not in the library yet: the supplement waits unidentified, without the
    DOI of a paper in its references (which would identify it as that paper later)."""
    text_pdf(library / "papers" / "other.pdf", [["Classical limits", "B. Jones"]], subject="10.1/z")
    scan()
    text_pdf(library / "papers" / "SM.pdf",
             [["Supplemental Material for", "Some other paper entirely here", "S1. Derivation"],
              ["References", "[1] B. Jones, Classical limits, doi:10.1/z"]])
    lib = scan()
    lib = scan()
    assert len(lib.records) == 2
    si = next(r for r in lib.records if r.get("key") != "Jones2019")
    assert si["state"] == "unidentified" and not si.get("doi")
    assert [role for _, role in files(lib, "Jones2019")] == [""]


def test_search_reads_the_papers_own_text(library, meta, scan):
    si_pdf(library / "papers" / "SM.pdf", doi="10.1/a")
    scan()
    text_pdf(library / "papers" / "paper.pdf", [[TITLE, "A. Smith", "zebrafinchword"]], subject="10.1/a")
    lib = scan()
    lib.records[0]["files"].reverse()  # however the list came to be in this order
    lib._fulltext = None
    assert list(lib.search_fulltext("zebrafinchword")) == [lib.records[0]["id"]]


def test_short_title_inside_a_longer_one_is_not_a_match(library, meta, scan):
    meta.papers["10.1/s"] = ("Short", 2018, "Topological insulators and superconductors")
    text_pdf(library / "papers" / "ti.pdf", [["Topological insulators and superconductors"]],
             subject="10.1/s")
    scan()
    text_pdf(library / "papers" / "SM.pdf",
             [["Supplemental Material for", "Topological insulators and superconductors in",
               "twisted bilayers", "C. Lee"]])
    lib = scan()
    assert len(lib.records) == 2, "not filed under the paper with the shorter title"


def test_paper_found_after_its_supplement_comes_first(library, meta, scan):
    """Preview, summary text and the reader use a paper's first file: its own PDF."""
    si_pdf(library / "papers" / "SM.pdf", doi="10.1/a")
    scan()
    main_pdf(library / "papers" / "paper.pdf")
    lib = scan()
    assert [f.get("role", "") for f in lib.records[0]["files"]] == ["", "si"]


def test_springer_paper_is_not_a_supplement(library, meta, scan):
    text_pdf(library / "papers" / "paper.pdf",
             [[TITLE, "A. Smith", "Electronic supplementary material",
               "The online version of this article contains supplementary material."]],
             subject="10.1/a")
    lib = scan()
    assert [role for _, role in files(lib)] == [""]


def test_two_supplements_numbered(library, meta, scan):
    main_pdf(library / "papers" / "paper.pdf")
    si_pdf(library / "papers" / "s1.pdf")
    si_pdf(library / "papers" / "s2.pdf", heading="Supplementary Information")
    lib = scan()
    names = [n for n, _ in files(lib)]
    assert names == ["Smith2020_Quantum_Dynamics_Spin_Chains.pdf",
                     "Smith2020_Quantum_Dynamics_Spin_Chains_SI.pdf",
                     "Smith2020_Quantum_Dynamics_Spin_Chains_SI2.pdf"]


def test_real_duplicates_still_shown(library, meta, scan):
    main_pdf(library / "papers" / "paper.pdf")
    (library / "papers" / "other").mkdir()
    main_pdf(library / "papers" / "other" / "copy.pdf")
    text_pdf(library / "papers" / "v2.pdf", [[TITLE, "version 2"]], subject="10.1/a")
    lib = scan()
    assert row(lib)["duplicate"] is True


def test_old_duplicate_supplement_is_recognised(library, meta, scan):
    """Libraries from before: an SI attached as a second PDF (a "duplicate") is fixed."""
    main_pdf(library / "papers" / "paper.pdf")
    si_pdf(library / "papers" / "supp.pdf", doi="10.1/a")
    lib = scan()
    db = json.loads(lib.db_path.read_text(encoding="utf-8"))
    for f in db["papers"][0]["files"]:
        f.pop("role", None)
    lib.db_path.write_text(json.dumps(db), encoding="utf-8")
    assert b.Library(library, library / "library_tools").rows()["papers"][0]["duplicate"] is True
    lib = scan()
    assert row(lib)["duplicate"] is False
    assert [role for _, role in files(lib)] == ["", "si"]


def test_old_duplicate_found_from_search_text(library, meta, scan):
    """Older libraries kept only the search text (no line breaks) of their PDFs."""
    main_pdf(library / "papers" / "paper.pdf")
    si_pdf(library / "papers" / "x2.pdf", doi="10.1/a")  # a name that says nothing
    lib = scan()
    db = json.loads(lib.db_path.read_text(encoding="utf-8"))
    for f in db["papers"][0]["files"]:
        f.pop("role", None)
    lib.db_path.write_text(json.dumps(db), encoding="utf-8")
    for p in (lib.tools / "cache" / "first-pages").iterdir():
        p.unlink()
    text = next((lib.tools / "cache" / "text").iterdir()).read_text(encoding="utf-8")
    assert "\n" not in text
    lib = scan()
    assert [role for _, role in files(lib)] == ["", "si"]


@pytest.mark.parametrize("text", [
    "Supplemental Material for Quantum dynamics of spin chains A. Smith " + "word " * 80,
    "Materials 2021 Supplementary Information www.mdpi.com In-silico " + "word " * 80,
])
def test_supplement_search_texts(text):
    assert looks_like_supplement(text)


@pytest.mark.parametrize("text", [
    "Quantum dynamics of spin chains A. Smith Abstract. We study " + "word " * 80
    + "Supplemental Material for details.",
    "Quantum dynamics A. Smith Electronic supplementary material The online version " + "w " * 200,
])
def test_paper_search_texts(text):
    assert not looks_like_supplement(text)


def test_role_set_by_hand_sticks(library, meta, scan):
    main_pdf(library / "papers" / "paper.pdf")
    si_pdf(library / "papers" / "supp.pdf", doi="10.1/a")
    lib = scan()
    rec = lib.records[0]
    si = next(f for f in rec["files"] if f.get("role") == "si")
    lib.set_file_role(rec["id"], si["sha1"], si["folder"], "main")
    assert row(lib)["duplicate"] is True
    lib = scan()
    assert [f.get("role") for f in sorted(lib.records[0]["files"], key=lambda f: f["name"])] \
        == [None, "main"], "not changed back automatically"
    rec = lib.records[0]
    f = next(f for f in rec["files"] if f.get("role") == "main")
    lib.set_file_role(rec["id"], f["sha1"], f["folder"], "si")
    assert any(n.endswith("_SI.pdf") for n, _ in files(lib)), "renamed at once"


def test_role_refusals(library, meta, scan):
    main_pdf(library / "papers" / "paper.pdf")
    lib = scan()
    rec = lib.records[0]
    f = rec["files"][0]
    with pytest.raises(ValueError, match="needs one PDF"):
        lib.set_file_role(rec["id"], f["sha1"], f["folder"], "si")
    with pytest.raises(ValueError, match="unknown role"):
        lib.set_file_role(rec["id"], f["sha1"], f["folder"], "poster")
    with pytest.raises(ValueError, match="changed since"):
        lib.set_file_role(rec["id"], "0" * 40, "", "main")


def test_separate_refuses_the_papers_own_pdf(library, meta, scan):
    main_pdf(library / "papers" / "paper.pdf")
    si_pdf(library / "papers" / "supp.pdf", doi="10.1/a")
    lib = scan()
    rec = lib.records[0]
    main = next(f for f in rec["files"] if f.get("role") != "si")
    with pytest.raises(ValueError, match="own PDF"):
        lib.separate_file(rec["id"], main["sha1"], main["folder"])
    si = next(f for f in rec["files"] if f.get("role") == "si")
    lib.separate_file(rec["id"], si["sha1"], si["folder"])  # the supplement can go
    assert len(lib.records) == 2


def test_separate_refuses_one_of_two_identical_copies(library, meta, scan):
    """The copy would join its paper again at the next scan (files are known by content)."""
    main_pdf(library / "papers" / "paper.pdf")
    (library / "papers" / "b").mkdir()
    main_pdf(library / "papers" / "b" / "copy.pdf")
    lib = scan()
    rec = lib.records[0]
    f = next(f for f in rec["files"] if f["folder"] == "b")
    with pytest.raises(ValueError, match="identical copy"):
        lib.separate_file(rec["id"], f["sha1"], f["folder"])


def test_separate_file(library, meta, scan):
    main_pdf(library / "papers" / "paper.pdf")
    text_pdf(library / "papers" / "other.pdf", [["Unrelated notes"]], subject="10.1/a")
    lib = scan()
    rec = lib.records[0]
    assert len(rec["files"]) == 2
    other = next(f for f in rec["files"] if "_2" in f["name"])
    out = lib.separate_file(rec["id"], other["sha1"], other["folder"])
    assert len(lib.records) == 2 and len(rec["files"]) == 1
    new = lib.find(out["id"])
    assert new["state"] == "unidentified" and new["files"][0]["sha1"] == other["sha1"]
    lib = scan()
    assert len(lib.records) == 2, "the file stays with its own paper after a rescan"
    with pytest.raises(ValueError, match="only PDF"):
        lib.separate_file(out["id"], other["sha1"], new["files"][0]["folder"])


def test_orphan_supplement_joins_its_paper_later(library, meta, scan):
    """An APS supplement with no DOI, downloaded before its paper, waits as an
    unidentified entry; when the paper arrives in a later scan, it moves there with
    the notes written on it meanwhile."""
    si_pdf(library / "papers" / "SM.pdf")
    lib = scan()
    assert len(lib.records) == 1 and lib.records[0]["state"] == "unidentified"
    lib.update_many([lib.records[0]["id"]], {"add_tags": ["spin"]})
    main_pdf(library / "papers" / "paper.pdf")
    lib = scan()
    assert len(lib.records) == 1
    assert files(lib) == [("Smith2020_Quantum_Dynamics_Spin_Chains.pdf", ""),
                          ("Smith2020_Quantum_Dynamics_Spin_Chains_SI.pdf", "si")]
    assert "spin" in lib.records[0]["tags"]
