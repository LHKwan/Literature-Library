"""What the test users of the third round found in citations: accents, names, years, books, broken letters, .bib files."""
import pytest

from litlib.bibfile import describe, plain, read_bib
from litlib.bibtex import bibtex, to_latex
from litlib.cleanup import CLEANUP_VERSION, abbreviate, better_title, clean_meta, keep_better_names
from litlib.finding import _persons, _without_edition
from litlib.itemtypes import STORED
from litlib.library.repairs import faults, repair_record
from litlib.metadata import _merged, datacite_work, from_crossref
from litlib.names import whole_surnames
from litlib.records import apply_meta, make_key, new_record
from litlib.text import name_token, split_name


def person(text):
    family, _, given = text.partition(", ")
    return {"given": given, "family": family}


def crossref(**fields):
    return from_crossref({"DOI": "10.1/x", "type": "journal-article", "title": ["A title"], "container-title": ["Journal of Physics"],
                          "author": [{"given": "Ada", "family": "Byron"}], "issued": {"date-parts": [[2010]]}, **fields})


def entry(kind, **fields):
    """The BibTeX that an imported entry gets."""
    text = f"@{kind}{{k,\n" + ",\n".join(f"{k} = {{{v}}}" for k, v in {"author": "Byron, Ada", "title": "A title", "year": "2010", **fields}.items()) + "}"
    paper = describe(read_bib(text)[0][0])
    return bibtex({**new_record(type=STORED[paper["kind"]]), **paper["meta"], "key": "k"})


# --- letters ---
def test_every_letter_with_known_accents_is_a_command_and_can_be_read_back():
    letters = [c for c in map(chr, [*range(0xc0, 0x180), *range(0x1ea0, 0x1efa)]) if c.isalpha()]
    odd = "ĦħĸĲĳĿŀŉŦŧſ"
    assert "".join(c for c in letters if not to_latex(c).isascii()) == "ĦĸŉŦŧ"
    assert [c for c in letters if c not in odd and plain(to_latex(c)) != c] == []


@pytest.mark.parametrize("tex, text", [(r"Nguy{\~{\^e}}n", "Nguyễn"), (r"Nguy\~{\^{e}}n", "Nguyễn"), (r"\'{\i}", "í"), (r"{\d{\^a}}", "ậ"),
                                       (r"Schr\"odinger", "Schrödinger"), (r"\v{S}", "Š"), (r"{\textcommabelow{s}}", "ș")])
def test_accents_of_tex(tex, text):
    assert plain(tex) == text


def test_letters_that_latex_does_not_know_are_commands_also_without_the_setting():
    rec = {"key": "k", "type": "journal-article", "published": True, "journal": "J", "authors": [person("Nguyễn, Thị"), person("Müller, A.")],
           "title": "The m⁻¹ of CO₂", "year": 2010}
    out = bibtex(rec)
    assert "ễ" not in out and r"\~{}" in out and r"Th{\d{i}}" in out and "Müller" in out
    assert "m$^{-1}$ of CO$_{2}$" in out


# --- names ---
@pytest.mark.parametrize("whole, family", [("Mark de Wild Propitius", "de Wild Propitius"), ("João da Silva Santos", "da Silva Santos"),
                                           ("Johannes D. van der Waals", "van der Waals"), ("Maria do Carmo Neves", "Neves"),
                                           ("Thomas H. Dunning Jr.", "Dunning Jr."), ("Ludwig van B. Beet", "Beet")])
def test_surnames_after_a_particle(whole, family):
    assert split_name(whole)["family"] == family


def test_a_surname_whose_words_were_mixed_up():
    assert whole_surnames([person("de Propitius, Mark Wild")], [person("de Wild Propitius, Mark")]) == [person("de Wild Propitius, Mark")]
    assert whole_surnames([person("Bais, F. Alexander")], [person("Bais, F. Alexander")]) == [person("Bais, F. Alexander")]


def test_jr_is_no_part_of_the_key():
    assert name_token("Dunning Jr.") == name_token("Dunning") and name_token("King III") == "King" and name_token("II") == "II"
    meta = crossref(author=[{"given": "Thomas H.", "family": "Dunning", "suffix": "Jr."}])
    assert meta["authors"] == [person("Dunning Jr., Thomas H.")] and make_key(meta, set()) == "Dunning2010"
    assert "{Dunning, Jr., Thomas H.}" in bibtex({**meta, "key": "k", "published": True})


# --- years, books, kinds ---
@pytest.mark.parametrize("fields, year", [
    ({"DOI": "10.1109/SFCS.1994.365700"}, 1994), ({"event": {"start": {"date-parts": [[1994, 11]]}}}, 1994),
    ({"container-title": ["Proceedings of the 1987 Meeting"]}, 1987), ({"DOI": "10.1016/0370-2693(82)91219-9"}, 0), ({"DOI": "10.1/a.2999.1"}, 0)])
def test_a_year_that_is_not_registered(fields, year):
    assert crossref(issued={"date-parts": [[None]]}, **fields)["year"] == year


@pytest.mark.parametrize("title, kept, edition", [
    ("Quantum computation - 10. ed.", "Quantum computation", "10"), ("Optics (7th ed.)", "Optics", "7th"), ("Optics, Third edition", "Optics", "Third"),
    ("Notes, critical edition", "Notes, critical edition", ""), ("Mechanik, 3. Aufl.", "Mechanik", "3")])
def test_the_edition_in_a_title(title, kept, edition):
    assert _without_edition(title) == (kept, edition)


def test_a_publisher_among_the_authors_of_a_catalogue():
    assert _persons(["Ann Lee", "CAMBRIDGE INDIA"], "Cambridge University Press") == ["Ann Lee"]
    assert _persons(["George Springer"], "Springer") == ["George Springer"] and _persons(["SPRINGER"], "Springer") == ["SPRINGER"]


@pytest.mark.parametrize("fields, start, line", [
    ({"type": "posted-content", "institution": [{"name": "bioRxiv"}], "container-title": []}, "@misc", "howpublished = {Preprint, bioRxiv}"),
    ({"type": "report", "institution": {"name": "CERN"}, "container-title": []}, "@misc", "howpublished = {Report, CERN}"),
    ({"type": "standard", "publisher": "IEEE", "container-title": []}, "@misc", "howpublished = {Standard, IEEE}"),
    ({"type": "reference-entry", "container-title": ["Encyclopedia of Physics"]}, "@incollection", "booktitle = {Encyclopedia of Physics}"),
    ({"type": "proceedings", "container-title": ["Lecture Notes in Physics"], "volume": "12"}, "@book", "volume = {12}"),
    ({"type": "book", "container-title": ["Lecture Notes in Physics"]}, "@book", "series = {Lecture Notes in Physics}")])
def test_every_kind_of_crossref(fields, start, line):
    out = bibtex({**crossref(**fields), "published": True, "key": "k"})
    assert out.startswith(start + "{") and line in " ".join(out.split())


def test_proceedings_at_datacite(monkeypatch):
    import json
    book = {"title": "LIPIcs, Volume 7, XYZ 2017", "volume": "7", "firstPage": "22:1", "lastPage": "22:67"}
    data = {"doi": "10.1/l", "titles": [{"title": "A title"}], "types": {"resourceTypeGeneral": "ConferencePaper"}, "container": book, "publicationYear": 2017,
            "creators": [{"familyName": "Byron", "givenName": "Ada"}],
            "relatedItems": [{"relationType": "IsPublishedIn", "titles": [{"title": book["title"]}, {"title": "7th Meeting (XYZ 2017)", "titleType": "Subtitle"}]}]}
    monkeypatch.setattr("litlib.metadata.http_get", lambda *a, **k: json.dumps({"data": {"attributes": data}}))
    out = " ".join(bibtex({**datacite_work("10.1/l"), "published": True, "key": "k"}).split())
    assert "@inproceedings" in out and "booktitle = {7th Meeting (XYZ 2017)}" in out and "pages = {22:1--22:67}" in out and "volume = {7}" in out


# --- what Crossref has lost ---
def test_better_names_are_kept():
    names = lambda *a: [person(x) for x in a]  # noqa: E731
    assert keep_better_names(names("Mitarai, K.", "Negoro, M."), names("Mitarai, Kosuke", "Negoro, Makoto")) == names("Mitarai, Kosuke", "Negoro, Makoto")
    assert keep_better_names(names("Ra\ufffdada, A."), names("Rañada, A.")) == names("Rañada, A.")
    assert keep_better_names(names("Muller, J"), names("Müller, J")) == names("Müller, J")
    for other in (names("Smith, Kosuke", "Negoro, Makoto"), names("Mitarai, Jan", "Negoro, N."), names("Mitarai, Kosuke")):
        assert keep_better_names(names("Mitarai, K.", "Negoro, M."), other) == names("Mitarai, K.", "Negoro, M.")


def test_a_broken_title_does_not_replace_yours():
    rec = new_record(state="ok", doi="10.1/x", title="Über den Inhalt", journal="Zeitschrift für Physik", year=1927, authors=[person("Heisenberg, Werner")])
    apply_meta(rec, {"doi": "10.1/X", "title": "\ufffdber den Inhalt", "journal": "Zeitschrift f\ufffdr Physik", "volume": "43", "year": 0, "authors": [person("Heisenberg, W.")]})
    assert (rec["title"], rec["journal"], rec["volume"], rec["year"]) == ("Über den Inhalt", "Zeitschrift für Physik", "43", 1927)
    assert rec["authors"] == [person("Heisenberg, Werner")] and rec["meta_v"] == CLEANUP_VERSION and not faults(rec)
    apply_meta(rec, {"doi": "10.1/other", "title": "\ufffdber", "authors": [person("Heisenberg, W.")], "year": 0})   # another paper
    assert rec["title"] == "\ufffdber" and faults(rec) == ["no year", "a letter of its title is lost (\ufffd)"]


# --- .bib files ---
@pytest.mark.parametrize("kind, fields, lines", [
    ("misc", {"howpublished": r"\url{https://qiskit.org}", "note": "Accessed 2024"}, ["note = {Accessed 2024}", "url = {https://qiskit.org}"]),
    ("misc", {"howpublished": r"Blog post, \url{https://a.org/b}"}, ["howpublished = {Blog post}", "url = {https://a.org/b}"]),
    ("online", {"url": "https://a.org", "urldate": "2024-05-01"}, ["note = {Accessed 2024-05-01}", "url = {https://a.org}"]),
    ("software", {"version": "0.27", "url": "https://a.org"}, ["howpublished = {Software, version 0.27}", "url = {https://a.org}"]),
    ("unpublished", {"note": "In preparation"}, ["@misc", "note = {In preparation}"]),
    ("article", {"journal": "Nat. commun.", "note": "in press"}, ["journal = {Nat. Commun.}", "note = {in press}"]),
    ("techreport", {"institution": "CERN", "number": "95-01"}, ["howpublished = {Technical report 95-01, CERN}"]),
    ("manual", {"organization": "NIST"}, ["howpublished = {Manual, NIST}"]),
    ("mastersthesis", {"school": "ETH"}, ["@mastersthesis"]), ("thesis", {"type": "Bachelor's thesis", "school": "ETH"}, ["type = {Bachelor's thesis}"]),
    ("book", {"series": "Graduate Texts", "number": "5", "publisher": "Springer"}, ["series = {Graduate Texts}", "volume = {5}"]),
    ("misc", {"note": "cited By 12"}, ["@misc"])])
def test_what_an_imported_entry_keeps(kind, fields, lines):
    out = " ".join(entry(kind, **fields).split())
    assert all(line in out for line in lines), out
    assert "cited" not in out.lower()


# --- the review of 26 December: records of other fields -----------------------------------------
@pytest.mark.parametrize("registered, title", [
    ("<i>p</i>\n   -adic\n   <i>L</i>\n   -functions", "p-adic L-functions"), ("SU(<i>N</i>) <b>k</b>·<b>p</b> theory", "SU(N) k·p theory"),
    ("The mass of the<i>M</i>matrix", "The mass of the M matrix"), ("an<i>Escherichia coli</i>Outbreak", "an Escherichia coli Outbreak"),
    ("the <i>n</i>th root, <i>m</i>RNA and 3<i>d</i> metals", "the nth root, mRNA and 3d metals"), ("H <scp>i</scp> gas", "H I gas"),
    ("<i>d</i><sub>x<sup>2</sup>-y<sup>2</sup></sub> state", "d$_{x^2-y^2}$ state"), ("x<sup>2</sup><sub>i</sub>", "x$^2_i$"),
    ("flux (<i>E</i><sub><i>n</i></sub>)", "flux (E$_n$)"), ("&amp;lt;i&amp;gt;In vitro&amp;lt;/i&amp;gt; CO&lt;sub&gt;2&lt;/sub&gt;", "In vitro CO$_2$"),
    ("Solid $$^3$$He–$$^4$$He Mixtures", "Solid $^3$He–$^4$He Mixtures"), ("{sup 3}He in {sub 2}", "$^3$He in $_2$"),
    ("solutions of<mml:math><mml:msup><mml:mrow/><mml:mn>3</mml:mn></mml:msup></mml:math>He", "solutions of $^3$He"),
    ("P -adic L -functions of curves", "P-adic L-functions of curves"), ("Z<sub>c</sub>(4600) *", "Z$_c$(4600)"),
    ("Mutations in interactions.", "Mutations in interactions"), ("A &lt; B", "A < B")])
def test_titles_with_letters_in_italics(registered, title):
    meta = _merged({}, {}, None, from_crossref({"title": [registered], "type": "journal-article"}), False)
    assert meta["title"] == title


def test_a_record_without_authors_or_with_empty_entries():
    cr = from_crossref({"title": ["T"], "author": None, "issued": {"date-parts": [[None]]}, "container-title": [None], "volume": None})
    meta = _merged({}, {}, None, cr, False)
    assert meta["authors"] == [] and meta["year"] == 0


@pytest.mark.parametrize("title, other, better", [
    ("The -adic -functions of curves", "The $p$-adic $L$-functions of curves", "The $p$-adic $L$-functions of curves"),
    ("The -adic -functions of curves", "Another paper", "The -adic -functions of curves"),
    ("CdCl$_2$Treatment", "CdCl$_2$ Treatment", "CdCl$_2$ Treatment"), ("Using$^{220}$Rn", "Using 220Rn", "Using $^{220}$Rn")])
def test_what_a_title_lost_comes_from_the_other_source(title, other, better):
    assert better_title(title, other) == better


@pytest.mark.parametrize("journal, registered, short", [
    ("Infection and Immunity", "", "Infect. Immun."), ("Annales de l'Institut Fourier", "", "Ann. Inst. Fourier"),
    ("Biotechnology and Bioengineering", "", "Biotechnol. Bioeng."), ("Physica D: Nonlinear Phenomena", "Physica D: Nonlinear Phenomena", "Physica D"),
    ("Philosophical Transactions of the Royal Society A: Mathematical", "Phil. Trans. R. Soc. A.", "Phil. Trans. R. Soc. A")])
def test_abbreviations_of_other_fields(journal, registered, short):
    assert abbreviate(journal, registered) == short


def test_names_in_capitals_and_misspelled_ones():
    meta = clean_meta({"title": "T", "authors": [{"given": "M.", "family": "MURAKAMI"}, {"given": "N.", "family": "MCDONALD"}]})
    assert [a["family"] for a in meta["authors"]] == ["Murakami", "McDonald"]
    journal, arxiv = ([{"given": "M. R.", "family": f}, {"given": "H.", "family": g}] for f, g in (("Gaberdie", "Römer"), ("Gaberdiel", "Roemer")))
    for text, family in (("Matthias R. Gaberdiel and H. Römer", "Gaberdiel"), ("", "Gaberdie"), ("M. R. Gaberdie", "Gaberdie")):
        assert [a["family"] for a in clean_meta({"title": "T", "type": "journal-article"}, journal, arxiv, text)["authors"]] == [family, "Römer"]


def test_signs_in_names_and_numbers():
    rec = {"key": "K", "type": "journal-article", "published": True, "title": "T", "year": 2001, "journal": "J", "volume": "1_2", "pages": "3", "doi": "10.1000/a{b",
           "authors": [{"given": "", "family": "AT&T Collaboration"}, {"given": "X.", "family": "and Y"}]}
    text = bibtex(rec)
    assert r"{AT\&T Collaboration} and {and Y}, X." in text and r"{1\_2}" in text and "10.1000/a%7Bb" in text
    back = describe(read_bib(text)[0][0])["meta"]
    assert back["authors"] == rec["authors"] and back["volume"] == "1_2"


def test_the_arxiv_category_of_a_bib_file():
    text = "@misc{K, title={T}, author={A. Doe}, year=2020, eprint={2001.00001}, archivePrefix={arXiv}, primaryClass={quant-ph}}"
    assert describe(read_bib(text)[0][0])["meta"]["arxiv_category"] == "quant-ph"


def test_faulty_entries_are_looked_up_again():
    rec = {"published": True, "doi": "10.1000/x", "journal": "J", "year": 2001, "issue": "5", "authors": [{"given": "A.", "family": "Doe"}]}
    for title, again in (("Study of E. coli -based sensors", True), ("Flux ( E $_n$)", True), ("Quantum spin chains", False)):
        old = {**rec, "title": title}
        repair_record(old)
        assert (old["meta_v"] == 1) is again
