"""What was found before and in round 14 of the test users: how publishers are written, and a preprint with the title of an older article."""
import pytest

from litlib.cleanup import tidy_publisher
from litlib.library import checking
from litlib.records import new_record


@pytest.mark.parametrize("name, tidy", [
    ("WORLD SCIENTIFIC", "World Scientific"), ("CRC PRESS", "CRC Press"), ("IEEE", "IEEE"), ("Cambridge University Press (CUP)", "Cambridge University Press"),
    ("Elsevier BV", "Elsevier"), ("Springer Science and Business Media LLC", "Springer Science and Business Media"), ("John Wiley & Sons, Inc.", "John Wiley & Sons"),
    ("World Scientific Publishing Co. Pte. Ltd.", "World Scientific Publishing"), ("Springer Berlin Heidelberg", "Springer Berlin Heidelberg"), ("", "")])
def test_publishers(name, tidy):
    assert tidy_publisher(name) == tidy


@pytest.mark.parametrize("doubts, year, says", [
    ([], 1987, "cited as a preprint (Semantic Scholar: Physics Now, of 1987: perhaps another paper of the same title)"),
    ([], 2005, "cited as a preprint (Semantic Scholar: Physics Now)"),
    (["cited as a preprint (INSPIRE: Contemp. Phys. 5, 1 (1990))"], 1987, None)])
def test_an_older_article_of_the_same_title(library, scan, monkeypatch, doubts, year, says):
    lib = scan()
    lib.records.append(new_record(id="a", state="ok", key="Byron2005", title="A method", authors=[{"given": "Ada", "family": "Byron"}], year=2005,
                                  arxiv="hep-th/0500001", type="preprint", published=False, doubts=list(doubts)))
    monkeypatch.setattr(checking, "semantic_fields", lambda papers, fields, patient=True: [{"venue": "Physics Now", "year": year}])
    lib._check_venues()
    assert lib.doubts(lib.records[0]) == (doubts or [says])
