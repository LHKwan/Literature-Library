"""What the seventh round found: words run together where a tag stood, authors that the journal did not register, and
everything that a ``.bib`` file says otherwise."""
import pytest

from litlib import citations
from litlib.cleanup import better_title, tidy_title
from litlib.library import checking
from litlib.library.bibimport import _changed
from litlib.text import strip_tags
from test_check_run import of, two  # noqa: F401
from test_run13 import AGAIN, FIRST, FOUND, import_bib

TWO = [{"given": "Ada", "family": "Byron"}, {"given": "Kenneth", "family": "Wilson"}]


# --- titles ------------------------------------------------------------------------------------
@pytest.mark.parametrize("registered, title", [
    ("Dimensions in 4<i>D</i>CFT", "Dimensions in 4D CFT"), ("A<i>c</i>-theorem for entropy", "A c-theorem for entropy"),
    ("The 3<i>D</i> model", "The 3D model"), ("A<i>dS</i> space", "AdS space")])
def test_spaces_that_were_left_out_at_a_tag(registered, title):
    assert strip_tags(registered) == title


@pytest.mark.parametrize("title, arxiv, better", [
    ("Ac-theorem for entropy", "A c-theorem for the entropy", "A c-theorem for entropy"), ("Bounds in 4DCFT", "Bounds in 4D CFT", "Bounds in 4D CFT"),
    ("On AdS3 blackholes", "On AdS 3 black holes, again", "On AdS3 blackholes"), ("The SU2 model", "The SU 2 model of us", "The SU2 model")])
def test_words_that_arxiv_writes_apart(title, arxiv, better):
    assert better_title(title, arxiv) == better


def test_double_quotes_made_of_single_ones():
    assert tidy_title("Noninteger \u2018\u2018degeneracy\u2019\u2019 of \u2018one\u2019") == "Noninteger \u201cdegeneracy\u201d of \u2018one\u2019"


# --- authors -------------------------------------------------------------------------------------
@pytest.mark.parametrize("registered, inspire, kept", [
    ([TWO[0]], TWO, ["Byron", "Wilson"]), ([TWO[0]], [{"given": "X", "family": "Other"}, TWO[1]], ["Byron"]),
    ([{"given": "", "family": "ATLAS Collaboration"}], TWO, ["ATLAS Collaboration"])])
def test_only_the_first_author_was_registered(two, monkeypatch, registered, inspire, kept):  # noqa: F811
    rec = of(two, "Alpha")
    rec["authors"] = registered
    rec.pop("sources_for", None)
    monkeypatch.setattr(checking, "inspire_records", lambda papers, patient=True: [{"authors": inspire, "prints": []} for _ in papers])
    two._check_sources([rec])
    assert [a["family"] for a in rec["authors"]] == kept and rec["sources_for"] == checking._about(rec)
    assert citations.BATCH


def test_the_file_has_the_authors_that_the_journal_left_out(two, monkeypatch):  # noqa: F811
    text = "@article{Mine, author={Byron, A. and Wilson, K.}, title={The limit}, journal={Adv. Phys.}, volume=2, pages={231--252}, year=1998, doi={10.1000/first}}"
    rec, _ = import_bib(two, text, monkeypatch, {**FOUND, **FIRST})
    assert [a["family"] for a in rec["authors"]] == ["Byron", "Wilson"] and not rec["file_says"]


# --- what the file says otherwise --------------------------------------------------------------------
@pytest.mark.parametrize("journal, same", [
    ("Physical Review Letters", True), ("Phys.Rev.Lett.", True), ("PRL", True), ("Phys. Rev. D", False), ("Physical Review", False), ("", True)])
def test_the_journal(journal, same):
    here = {**FIRST, "journal": "Physical Review Letters", "journal_abbr": "Phys. Rev. Lett."}
    said = _changed({**here, "journal": journal, "journal_abbr": ""}, here)
    assert said == ([] if same else [f"journal Phys. Rev. Lett. (your .bib file: {journal})"])


def test_the_other_authors():
    here = {**FIRST, "authors": TWO}
    typo = [TWO[0], {"given": "K.", "family": "Wilsen"}]
    assert _changed({**here, "authors": typo}, here) == ["author Wilson (your .bib file: Wilsen)"]
    assert _changed({**here, "authors": TWO[:1]}, here) == ["2 authors (your .bib file: 1)"]
    assert _changed({**here, "authors": [*TWO[:1], {"given": "", "family": "others"}]}, here) == []
    assert _changed({**here, "authors": TWO[::-1]}, {**here, "authors": TWO})[:1] == ["first author Byron (your .bib file: Wilson)"]


def test_a_volume_with_the_month():
    here = {**FIRST, "journal": "J. Stat. Mech.", "volume": "2004", "year": 2004}
    assert _changed({**here, "volume": "0406"}, here) == [] and _changed({**here, "volume": "2005"}, here)


def test_a_file_that_knows_where_a_preprint_was_printed():
    assert "cited as a preprint (your .bib file: Adv. Phys., 1998)" in _changed(FIRST, {**FIRST, "published": False, "doi": "", "journal": ""})


def test_an_entry_without_a_number_imported_again(two, monkeypatch):  # noqa: F811
    text = "@article{Mine, author={Byron, Ada}, title={The limit of the old series}, journal={Adv. Phys.}, volume=2, pages={%s}, year=1986}"
    rec, _ = import_bib(two, text % "730", monkeypatch, {})
    done = two.bib_import(text % "565", {"own_keys": True})
    assert done["differ"] == ["Mine: pages 730 (your .bib file: 565)"] and two.doubts(rec) == ["pages 730 (your .bib file: 565)"]
    two.edit_meta(rec["id"], {"pages": "565"})
    assert not two.doubts(rec) and not two.bib_import(text % "565", {"own_keys": True})["differ"]


def test_an_erratum_is_no_other_printing(two, monkeypatch):  # noqa: F811
    of(two, "Alpha").update({k: FIRST[k] for k in ("doi", "title", "volume", "pages", "year", "authors")}, arxiv="9711200")
    text = "@article{Mine, author={Byron, Ada}, title={Erratum: The limit}, journal={Int. J. Phys.}, volume=38, pages={1113}, year=1999, doi={10.1000/again}}"
    _, said = import_bib(two, text, monkeypatch, {**FOUND, **AGAIN, "title": "Erratum: The limit", "arxiv": "9711200"})
    assert any("is a correction of" in s for s in said)
