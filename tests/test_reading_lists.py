"""Pasted reading lists: what counts as a paper, a heading and a reading status."""
import pytest

import build_library as b
from helpers import blank_pdf
from litlib.pdfs import ids_from_text
from litlib.reading_lists import papers_in_line, parse_reading_list


def urls(line):
    return [url.split("://")[1] for _, url in papers_in_line(line)]


@pytest.mark.parametrize("line, expected", [
    ("10.1063/1.522979", ["doi.org/10.1063/1.522979"]),
    ("- doi:10.1103/PhysRevB.102.014303.", ["doi.org/10.1103/PhysRevB.102.014303"]),
    ("arXiv:1405.6694", ["arxiv.org/abs/1405.6694"]),
    ("arXiv:cond-mat/0407066v2", ["arxiv.org/abs/cond-mat/0407066"]),
    ("* cond-mat/0403310", ["arxiv.org/abs/cond-mat/0403310"]),
    ("2004.09812v3, quant-ph/0310089", ["arxiv.org/abs/2004.09812", "arxiv.org/abs/quant-ph/0310089"]),
    ("PhysRevLett.69.2863", ["doi.org/10.1103/PhysRevLett.69.2863"]),
    ("[a](https://arxiv.org/abs/2004.09812) and https://x.org/y.", ["arxiv.org/abs/2004.09812", "x.org/y"]),
    ("https://arxiv.org/abs/cond-mat/0403310", ["arxiv.org/abs/cond-mat/0403310"]),
    ("Phys. Rev. 45, 1330 (1934), pages 1234.5678", []),
    ("version 10.1063 of and/1234567", []),
])
def test_what_names_a_paper(line, expected):
    assert urls(line) == expected


def test_words_beside_a_single_id_name_it():
    assert papers_in_line("- [ ] Lindblad's paper (10.1007/BF01608499)")[0][0] == "Lindblad's paper"
    assert papers_in_line("* https://arxiv.org/abs/2004.09812")[0][0] == ""


def shape(text):
    items, unused = parse_reading_list(text)
    return ([(it["url"][-1], it["section"], it["headings"]) for it in items],
            [u["text"] for u in unused])


def test_status_ends_with_its_topic():
    text = """# Quantum jumps
Now
- 2004.00001
Someday
- 2004.00002
# Non-Hermitian
- 2004.00003"""
    expected = [("1", "Now", ["Quantum jumps"]), ("2", "Someday", ["Quantum jumps"]),
                ("3", "", ["Non-Hermitian"])]
    assert shape(text) == (expected, [])
    assert shape(text.replace("# ", "")) == (expected, []), "the same without Markdown"


def test_status_first_holds_topics():
    text = "Now\nA\n2004.00001\nB\n2004.00002\nSomeday\nC\n2004.00003"
    assert shape(text)[0] == [("1", "Now", ["A"]), ("2", "Now", ["B"]), ("3", "Someday", ["C"])]
    text = "# Now\n2004.00001\n## B\n2004.00002\n# C\n2004.00003"
    assert shape(text)[0] == [("1", "Now", []), ("2", "Now", ["B"]), ("3", "", ["C"])]


def test_nested_bullets_are_topics():
    text = "Now\n* Topic\n   * [P](https://arxiv.org/abs/2004.00001)\nSomeday\n* 2004.00002"
    assert shape(text)[0] == [("1", "Now", ["Topic"]), ("2", "Someday", [])]


def test_every_unused_line_has_a_reason():
    items, unused = parse_reading_list("# Empty\n# Used\n2004.00001\n- Zurek's review\n---\n\n"
                                       "Ask about this one next week.\n2004.00002")
    assert {u["text"]: u["reason"] for u in unused} == {
        "Empty": "a heading with no paper under it",
        "Zurek's review": "no link, DOI or arXiv ID found in it",
        "Ask about this one next week.": "no link, DOI or arXiv ID found in it"}
    assert items[1]["headings"] == ["Used"], "a remark is not a heading"


@pytest.mark.parametrize("url, doi", [
    ("https://quantum-journal.org/papers/q-2017-09-19-29/", "10.22331/q-2017-09-19-29"),
    ("https://quantum-journal.org/papers/q-2017-09-19-29/pdf/", "10.22331/q-2017-09-19-29"),
    ("https://scipost.org/SciPostPhys.7.2.024", "10.21468/SciPostPhys.7.2.024"),
    ("https://scipost.org/SciPostPhysLectNotes.5/pdf", "10.21468/SciPostPhysLectNotes.5"),
])
def test_journal_pages_give_the_doi(url, doi):
    assert ids_from_text(url)["doi"] == doi


def test_preview_marks_papers_already_here(library, fake_meta):
    fake_meta.papers["10.22331/q-2017-09-19-29"] = ("Suzuki", 2017, "A paper in Quantum")
    fake_meta.papers["10.1063/1.522979"] = ("Gorini", 1976, "Semigroups")
    blank_pdf(library / "papers" / "a.pdf", doi="10.22331/q-2017-09-19-29")
    lib = b.Library(library, library / "library_tools")
    lib.scan()
    fake_meta.calls.clear()
    out = lib.import_preview("# Open systems\nhttps://quantum-journal.org/papers/q-2017-09-19-29/\n"
                             "10.1063/1.522979\n10.1063/1.522979\nnothing here")
    first, second = out["items"]
    assert first["existing"]["key"] == lib.records[0]["key"] and first["meta"]["title"] == "A paper in Quantum"
    assert second["existing"] is None and len(second["urls"]) == 2
    assert "10.22331/q-2017-09-19-29" not in fake_meta.calls, "known: not looked up again"
    assert out["headings"] == [{"name": "Open systems", "tag": "open-systems", "slug": "open-systems",
                                "kind": "topic"}]
    assert [u["text"] for u in out["unused"]] == ["nothing here"]
    for item in out["items"]:
        item.update(tags=["open-systems"], projects=["open systems"])
    assert lib.import_commit(out["items"]) == {"added": 1, "updated": 1}
    assert all(r["projects"] == ["open systems"] and r["tags"] == ["open-systems"] for r in lib.records)
