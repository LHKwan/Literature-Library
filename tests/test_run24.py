"""What was found before and in round 15 of the test users."""
import pytest

from litlib.crosscheck import disagreements
from litlib.pdfs import pretty_doi
from litlib.names import tidy_name
from litlib.people import complete_people
from litlib.suspicions import in_capitals


@pytest.mark.parametrize("doi, right", [("10.1103/physreva.46.r6797", "10.1103/PhysRevA.46.R6797"),
                                        ("10.1103/physrevb.103.l161101", "10.1103/PhysRevB.103.L161101"),
                                        ("10.1103/PhysRevLett.95.040602", "10.1103/PhysRevLett.95.040602")])
def test_letters_of_a_rapid_communication_are_capitals(doi, right):
    assert pretty_doi(doi) == right


def test_a_title_in_capitals_gets_the_small_letters_of_inspire():
    rec = {"type": "journal-article", "title": "A SURVEY OF PULSARS IN THE NORTH: TIMING", "authors": [{"given": "R.", "family": "Lynch"}]}
    theirs = {"titles": ["A Survey of Pulsars in the North: Timing"], "authors": []}
    assert "small letters" in complete_people(rec, theirs)
    assert rec["title"] == "A Survey of Pulsars in the North: Timing"


@pytest.mark.parametrize("titles", [["Another Survey of Pulsars"], ["A SURVEY OF PULSARS IN THE NORTH"], []])
def test_a_title_in_capitals_stays_without_the_same_title_elsewhere(titles):
    rec = {"type": "journal-article", "title": "A SURVEY OF PULSARS IN THE NORTH", "authors": []}
    assert complete_people(rec, {"titles": titles}) == ""
    assert rec["title"] == "A SURVEY OF PULSARS IN THE NORTH"


def test_authors_registered_as_editors_are_doubted():
    people = [{"given": "P.", "family": "Haensel"}, {"given": "A. Y.", "family": "Potekhin"}]
    rec = {"type": "book", "title": "Neutron Stars 1", "authors": people, "editors_only": True, "year": 2007}
    theirs = {"titles": ["Neutron Stars 1"], "writers": people, "editors": [], "authors": []}
    assert disagreements(rec, theirs) == ["cited as editors (INSPIRE: they are the authors)"]
    assert not disagreements(rec, {**theirs, "editors": people})
    assert not disagreements(rec, {**theirs, "writers": people + [{"given": "X.", "family": "Other"}]})


@pytest.mark.parametrize("title, said", [("A 350 MHz SURVEY OF PULSARS IN THE NORTH", True), ("GW170817: Measurements of Neutron Star Radii", False),
                                         ("QCD and the LHC: a review for ATLAS", False), ("DS/CFT", False)])
def test_a_unit_does_not_hide_a_title_in_capitals(title, said):
    assert in_capitals(title) is said


def test_a_collaboration_has_one_form():
    assert tidy_name({"given": "", "family": "The LIGO Scientific Collaboration"})["family"] == "LIGO Scientific Collaboration"
