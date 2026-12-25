"""What publishers register with Crossref, in the forms seen in 625 real papers: formulas, series, names, pages, years."""
import pytest

from litlib.cleanup import abbreviate, merge_authors, title_with_spaces
from litlib.formulas import mathml_to_tex, single_formulas
from litlib.library.repairs import repair_record
from litlib.metadata import _merged, from_crossref


def registered(**fields):
    """Our details of a Crossref record."""
    return from_crossref({"DOI": "10.1/x", "type": "journal-article", "title": ["A title"], "container-title": ["Journal of Physics"],
                          "author": [{"given": "Ada", "family": "Byron"}], "issued": {"date-parts": [[2010]]}, **fields})


def arxiv(**fields):
    """An arXiv entry of the same paper."""
    return {"arxiv": "1001.0001", "arxiv_version": "1", "title": "A title", "abstract": "", "year": 2010, "doi": "", "journal_ref": "",
            "arxiv_category": "hep-lat", "authors": [{"given": "Ada", "family": "Byron"}], **fields}


@pytest.mark.parametrize("title, kept", [
    ('Mode in<mml:math xmlns:mml="http://www.w3.org/1998/Math/MathML"><mml:msub><mml:mi>CuO</mml:mi><mml:mn>4</mml:mn></mml:msub></mml:math>and',
     r"Mode in $\mathrm{CuO}_4$ and"),
    ("Decay <mml:math><mml:msup><mml:mi>B</mml:mi><mml:mn>0</mml:mn></mml:msup><mml:mo>→</mml:mo><mml:mi>π</mml:mi></mml:math>-like",
     r"Decay $B^0\to\pi$-like"),
    ("Spin of <mml:math><mml:mfrac><mml:mn>1</mml:mn><mml:mn>2</mml:mn></mml:mfrac></mml:math>, again", r"Spin of $\frac{1}{2}$, again"),
    ("Broken <mml:math><mml:mi></mml:math> one", "Broken <mml:math><mml:mi></mml:math> one"), ("No formula", "No formula")])
def test_mathml(title, kept):
    assert mathml_to_tex(title) == kept


@pytest.mark.parametrize("title, kept", [
    (r"Impact of $$Z^\prime $$ Z ′ boson", r"Impact of $Z^\prime$ boson"), (r"The $$\pi ^+$$ π + mass", r"The $\pi ^+$ mass"),
    ("A $$x$$ y", "A $x$ y"), ("An $x$ alone", "An $x$ alone"), ("", "")])
def test_formulas_registered_twice(title, kept):
    assert single_formulas(title) == kept


def test_a_series_named_at_the_end_of_the_book_title():
    rec = registered(**{"type": "proceedings-article", "page": "12", "container-title": [
        "Proceedings of The XXVIII International Symposium on Lattice Field Theory — PoS(Lattice 2010)"]})
    assert (rec["journal"], rec["volume"], rec["pages"]) == ("PoS", "Lattice 2010", "012")


@pytest.mark.parametrize("fields, kept", [
    ({"page": "1-8", "DOI": "10.1155/2020/3967605"}, "3967605"), ({"page": "100_60008", "volume": "100"}, "60008"),
    ({"page": "P06013-P06013"}, "P06013"), ({"page": "1-8"}, "1-8"), ({"page": "1-8", "article-number": "17"}, "17"), ({"page": "22-30"}, "22-30")])
def test_pages(fields, kept):
    assert registered(**fields)["pages"] == kept


@pytest.mark.parametrize("dates, issue, year", [
    ({"published-online": [2001, 12, 20]}, "2", 2002), ({"published-online": [2001, 12, 20]}, "24", 2001), ({"published-online": [2001, 3]}, "1", 2001),
    ({"published-online": [2001, 12, 20], "published-print": [2001, 12]}, "1", 2001)])
def test_a_paper_online_before_the_volume_of_the_next_year(dates, issue, year):
    assert registered(issue=issue, **{k: {"date-parts": [v]} for k, v in dates.items()})["year"] == year


def test_volume_without_leading_zeros():
    assert registered(volume="08")["volume"] == "8"


def test_a_volume_that_only_arxiv_has():
    cr = registered(DOI="10.3842/SIGMA.2012.082")
    assert [_merged({}, {}, arxiv(journal_ref=ref), dict(cr), False)[k] for ref in ("SIGMA 8 (2012), 082, 10 pages", "SIGMA 8 (2012), 083")
            for k in ("volume", "pages")] == ["8", "082", "", ""]


def test_authors_against_arxiv():
    three = [{"given": "Ke-Xia", "family": "Jiang"}, {"given": "San-Min", "family": "Ke"}, {"given": "Ada", "family": "Byron"}]
    assert merge_authors([{"given": "Jiang", "family": "Ke-Xia"}, *three[1:]], three) == three     # parts exchanged
    assert merge_authors(three[1:2], three) == three                                               # only one registered
    assert merge_authors([{"given": "Bo", "family": "Li"}], three) == [{"given": "Bo", "family": "Li"}]


def test_marks_in_names_and_titles():
    rec = registered(author=[{"given": "V. I.", "family": "Man$apos$ko"}], title=["Bell$apos$s theorem"])
    assert rec["authors"][0]["family"] == "Man'ko" and rec["title"] == "Bell's theorem"


def test_words_run_together():
    assert title_with_spaces("QED2without instantons", "QED_2 without Instantons") == "QED_2 without Instantons"
    assert title_with_spaces("McMillan's rule", "McMillans rule") == "McMillan's rule"


def test_sections_of_a_journal():
    assert abbreviate("Nuclear Instruments and Methods in Physics Research Section A: Accelerators, Spectrometers", "") == "Nucl. Instrum. Methods Phys. Res. A"
    assert abbreviate("Quantum Information Processing", "") == "Quantum Inf. Process."


@pytest.mark.parametrize("fields, again", [
    ({}, False), ({"journal": "Proceedings of X — PoS(Lattice 2010)"}, True), ({"issue": "1"}, True), ({"title": "QED2without instantons"}, True),
    ({"issue": "1", "published": False}, False)])
def test_entries_that_need_a_new_look_up(fields, again):
    rec = {"published": True, "doi": "10.1/x", "title": "A title", "journal": "J", "year": 2001, "issue": "5",
           "authors": [{"given": "A.", "family": "Kitaev"}], **fields}
    repair_record(rec)
    assert (rec["meta_v"] == 1) is again
