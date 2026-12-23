"""Links between papers in the notes: keys no longer in use still lead to their paper."""
import build_library as b
import pytest

from helpers import blank_pdf

PAPERS = {"10.1/a": ("Smith", 2020, "Quantum dynamics of spin chains"),
          "10.1/b": ("Jones", 2018, "Phase space approaches to open systems"),
          "10.1/c": ("Brown", 2017, "Dissipative phase transitions")}


@pytest.fixture
def lib(library, fake_meta, scan):
    fake_meta.papers.update(PAPERS)
    for doi in PAPERS:
        blank_pdf(library / "papers" / f"{doi[-1]}.pdf", doi)
    return scan()


def rec(lib, key):
    return next(r for r in lib.records if r.get("key") == key)


def test_a_key_changed_by_hand_still_leads_to_the_paper(lib):
    smith = rec(lib, "Smith2020")
    assert lib.old_keys() == {}
    lib.edit_meta(smith["id"], {"key": "Chains"})
    lib.edit_meta(smith["id"], {"key": "Chains2"})
    assert lib.old_keys() == {"Smith2020": smith["id"], "Chains": smith["id"]}
    assert lib.rows()["old_keys"] == lib.old_keys()
    smith["doi"] = ""                                    # known by its entry, not only by its number
    assert lib.old_keys()["Smith2020"] == smith["id"]


def test_merged_and_removed_papers(lib):
    smith, jones, brown = (rec(lib, k) for k in ("Smith2020", "Jones2018", "Brown2017"))
    lib._absorb(smith, jones)
    assert lib.old_keys() == {"Jones2018": smith["id"]}
    lib._retire_key("Brown2017", brown)
    lib.records.remove(brown)
    assert "Brown2017" not in lib.old_keys(), "its paper is gone"


def test_the_key_of_a_wrong_paper_does_not_lead_to_the_right_one(lib):
    smith = rec(lib, "Smith2020")
    smith["rekey"] = {"doi": "10.1/wrong", "arxiv": ""}   # as "Wrong paper?" leaves it
    smith["authors"] = [{"given": "Ada", "family": "Grey"}]
    lib._finalise()
    assert smith["key"] == "Grey2020" and "Smith2020" in lib.db["retired_keys"]
    assert "Smith2020" not in lib.old_keys()
    assert b.Library(lib.root, lib.tools).old_keys() == {}
