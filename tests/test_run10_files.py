"""What the test users of the second round found in search, notes, lists and copies of the database."""
import json

import pytest

from litlib.library.search import search_terms
from litlib.reading_lists import NO_PAPER, parse_reading_list
from litlib.text import fast_fold


@pytest.fixture
def lib(library, fake_meta, scan):
    return scan()


@pytest.mark.parametrize("typed, text, found", [
    ("ρ", "the density ρ(x)", True), ("ρ", "the density 𝜌(x)", True), ("θ", "an angle ϑ", True), ("σ", "Σ", True), ("ρ", "rho", False),
    ("Volkov Волков", "volkov, ВОЛКОВ", True), ("schrodinger", "Schrödinger", True)])
def test_a_single_greek_letter(typed, text, found):
    assert all(term in fast_fold(text) for term in search_terms(typed)) is found


@pytest.mark.parametrize("line", ["1. Wilczek, Quantum time crystals, PRL 109 160401", '"Boundary time crystals", Iemini et al. 2018',
                                  "- Khemani, Moessner, Sondhi, A brief history, 2019"])
def test_a_reference_without_a_number_is_no_heading(line):
    items, unused = parse_reading_list(f"# Heat\n{line}\n- 10.1000/a")
    assert [i["headings"] for i in items] == [["Heat"]] and [u["reason"] for u in unused] == [NO_PAPER]


@pytest.mark.parametrize("line", ["Time crystals", "Spins, chains and ladders", "Week 3", "2024"])
def test_headings_stay_headings(line):
    assert [i["headings"] for i in parse_reading_list(f"{line}\n10.1000/a")[0]] == [[line]]


def test_notes_of_an_earlier_version_get_a_name_windows_allows(lib, library, scan):
    lib.new_entry({"title": "A paper", "key": "Perez:2020fqn"})
    rec = next(r for r in lib.records if r.get("key") == "Perez:2020fqn")
    lib.write_note(rec, "my notes")
    path = lib.note_path(rec)
    old = path.with_name("Perez:2020fqn.md")
    try:
        path.rename(old)
    except OSError:
        pytest.skip("Windows does not have such names")
    rec["note_seen"]["file"] = old.name
    lib.save()
    again = scan()
    rec = next(r for r in again.records if r.get("key") == "Perez:2020fqn")
    assert again.read_note(rec)[0] == "my notes" and not old.exists() and not again.questions()


def test_two_copies_of_the_database_are_told_apart(lib):
    lib.save()
    copy = lib.db_path.with_name("library-LAPTOP.json")
    copy.write_text(json.dumps({"papers": [{}, {}]}), encoding="utf-8")
    question = next(q for q in lib.questions() if q["kind"] == "database")
    assert question["other"].startswith("2 papers, saved ") and question["now"].startswith(f"{len(lib.records)} paper")
    copy.write_text("{", encoding="utf-8")
    assert next(q for q in lib.questions() if q["kind"] == "database")["other"] == "cannot be read"
