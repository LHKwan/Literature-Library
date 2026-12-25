"""Rules in place of lists of single cases: surnames of two words, given names, journals' abbreviations, volumes."""
import datetime

import pytest

from litlib import nametable
from litlib.cleanup import abbreviate
from litlib.journals import abbreviate_words
from litlib.library.handedits import parse_authors
from litlib.names import tidy_name
from litlib.records import volume_pending
from litlib.text import split_name


def shown(person):
    return f"{person['family']}, {person['given']}"


@pytest.mark.parametrize("name, kept", [
    ("S. Das Sarma", "Das Sarma, S."), ("Juan Calderón Bustillo", "Calderón Bustillo, Juan"), ("M. García Pérez", "García Pérez, M."),
    ("Juan José García-Ripoll", "García-Ripoll, Juan José"), ("Antonio de la Cruz Ruiz", "de la Cruz Ruiz, Antonio"),
    ("Steven R. White", "White, Steven R."), ("John Michael Kosterlitz", "Kosterlitz, John Michael"), ("Frank Wilczek", "Wilczek, Frank"),
    ("Abhishek Kumar Singh", "Singh, Abhishek Kumar"), ("Garcia Ripoll", "Ripoll, Garcia"), ("Johannes Diderik van der Waals", "van der Waals, Johannes Diderik")])
def test_names_written_in_one_piece(name, kept):
    assert shown(split_name(name)) == kept


@pytest.mark.parametrize("given, family, kept", [
    ("S. Das", "Sarma", "Das Sarma, S."), ("S.", "Das Sarma", "Das Sarma, S."), ("J.", "Ignacio Cirac", "Cirac, J. Ignacio"),
    ("J.", "García Ripoll", "García Ripoll, J."), ("P.", "Alberto Ruiz", "Ruiz, P. Alberto"), ("N.", "V. Antonov", "Antonov, N. V."),
    ("Juan", "M. Maldacena", "Maldacena, Juan M."), ("Carsten van de", "Bruck", "van de Bruck, Carsten"),
    ("A. H. Castro", "Neto", "Castro Neto, A. H."), ("Robert Martin", "Lopez", "Lopez, Robert Martin"),
    ("S. Das", "Das Sarma", "Das Sarma, S. Das"), ("S. Das", "", ", S. Das"), ("J.", "A Yu Kitaev", "Kitaev, J. A. Yu.")])
def test_names_a_journal_has_split(given, family, kept):
    assert shown(tidy_name({"given": given, "family": family})) == kept


def test_a_name_typed_by_hand_stays_as_typed():
    assert shown(parse_authors("Sarma, S. Das")[0]) == "Sarma, S. Das"
    assert shown(parse_authors("S. Das Sarma")[0]) == "Das Sarma, S."


def test_without_the_table_of_names(monkeypatch, tmp_path):
    monkeypatch.setattr(nametable, "NAMES_FILE", tmp_path / "none.txt")
    nametable._table.cache_clear()
    try:
        assert shown(split_name("S. Das Sarma")) == "Sarma, S. Das"
    finally:
        monkeypatch.undo()
        nametable._table.cache_clear()


@pytest.mark.parametrize("journal, short", [
    ("Journal of Modern Optics", "J. Mod. Opt."), ("Physical Review E", "Phys. Rev. E"), ("Physica A", ""), ("Nature Physics", "Nat. Phys."),
    ("npj Quantum Information", "npj Quantum Inf."), ("SciPost Physics Lecture Notes", "SciPost Phys. Lect. Notes"), ("Nonlinearity", ""),
    ("Journal of the American Chemical Society", "J. Am. Chem. Soc."), ("Zeitschrift für Physik", "Z. Phys."), ("PRX Quantum", ""),
    ("Classical and Quantum Gravity", "Class. Quantum Grav."), ("Annales Henri Poincaré", "Ann. Henri Poincaré"), ("J. Mod. Opt.", ""), ("", "")])
def test_journals_by_rule(journal, short):
    assert abbreviate_words(journal) == short


def test_only_journals_are_shortened_by_rule():
    assert abbreviate("Proceedings of the Workshop", kind="proceedings-article") == "" != abbreviate("Proceedings of the Workshop")
    assert abbreviate("AIP Conference Proceedings", kind="proceedings-article") == "AIP Conf. Proc."
    assert abbreviate("International Journal of Applied Mathematics", "ijam") == "Int. J. Appl. Math."
    assert abbreviate("Journal of Superconductivity", "J Supercond.") == "J. Supercond."   # Crossref's own first


@pytest.mark.parametrize("ago, volume, pages, pending", [(0, "", "12", True), (3, "", "12", False), (3, "", "", True), (0, "5", "12", False)])
def test_a_series_without_volumes_is_complete(ago, volume, pages, pending):
    rec = {"published": True, "type": "journal-article", "doi": "10.1/x", "year": datetime.date.today().year - ago, "volume": volume, "pages": pages}
    assert volume_pending(rec) is pending
