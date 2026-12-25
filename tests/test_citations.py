"""Reference lists: fetched once from the service with the best one, and what the library cites."""
import json
from urllib.parse import unquote_plus

import build_library as b
import pytest

from litlib import citations
from litlib.library import citing
from litlib.settings import NetworkError, ServiceBusyError, State


class Services:
    """Semantic Scholar, Crossref and INSPIRE with made-up lists; ``down`` do not answer."""

    def __init__(self):
        self.semantic, self.crossref, self.inspire, self.about, self.down, self.asked = {}, {}, {}, {}, set(), []

    def get(self, url, data=None, **_):
        name = "semantic" if "semanticscholar" in url else "crossref" if "crossref" in url else "inspire"
        self.asked.append("titles" if "fields=title" in url else name)
        if name in self.down:
            raise ServiceBusyError(name)
        if name == "semantic":
            return json.dumps([self.semantic.get(i.split(":", 1)[1].lower()) for i in data["ids"]])
        url = unquote_plus(url)
        if name == "crossref":
            return json.dumps({"message": {"items": [{"DOI": d.upper(), **w} for d, w in self.crossref.items() if "doi:" + d in url]}})
        if "fields=titles" in url:
            return json.dumps({"hits": {"hits": [{"metadata": {"dois": [{"value": d.upper()}], **w}} for d, w in self.about.items() if d in url]}})
        return json.dumps({"hits": {"hits": [{"metadata": {"arxiv_eprints": [{"value": a}], "references": [{"reference": r} for r in refs]}}
                                             for a, refs in self.inspire.items() if "arxiv:" + a in url]}})


@pytest.fixture
def services(monkeypatch):
    fake = Services()
    monkeypatch.setattr(citations, "http_get", fake.get)
    return fake


@pytest.fixture
def lib(library):
    """Four papers: A and B with a DOI, P with an arXiv number, N with neither."""
    lib = b.Library(library, library / "library_tools")
    for rid, doi, arxiv in (("a", "10.1103/PhysRevB.1.1", ""), ("b", "10.1016/B", "0801.0002"), ("p", "", "0801.0001"), ("n", "", "")):
        lib.records.append({"id": rid, "key": rid.upper(), "state": "ok", "title": f"Paper {rid} about something", "doi": doi, "arxiv": arxiv,
                            "authors": [{"given": "X.", "family": "Author" + rid}], "year": "2008", "journal": "", "files": [],
                            "link_only": True, "added": "2026-01-01"})
    return lib


def s2(*dois, **more):
    return {"references": [{"externalIds": {"DOI": d}, **more} for d in dois]}


def kept(lib, rid):
    return json.loads((lib.reference_dir / f"{rid}.json").read_text(encoding="utf-8"))


def test_the_better_list_is_kept_and_asked_for_once(lib, services):
    services.semantic = {"10.1103/physrevb.1.1": s2("10.1/x"), "0801.0002": s2("10.1103/PHYSREVB.1.1", "10.1/x")}
    services.crossref = {"10.1103/physrevb.1.1": {"reference": [{"DOI": "10.1/x"}, {"DOI": "10.1/y", "author": "Z. Old", "year": "1960"}]}}
    services.inspire = {"0801.0001": [{"arxiv_eprint": "0801.0002v3"}]}
    assert lib.fetch_references() == 3
    assert [r["doi"] for r in kept(lib, "a")["refs"]] == ["10.1/x", "10.1/y"], "Semantic Scholar's list was cut short"
    assert lib.citations()["cites"] == {"b": ["a"], "p": ["b"]}
    assert {p["id"]: p["cites"] for p in lib.rows()["papers"]} == {"a": [], "b": ["a"], "p": ["b"], "n": []}
    assert lib.map()["due"] == 0 and lib.map()["unlisted"] == ["n"]
    services.asked.clear()
    lib.fetch_references()
    assert services.asked == []


def test_a_new_start_reads_the_files(lib, services):
    services.semantic = {"0801.0002": s2("10.1103/PhysRevB.1.1")}
    lib.fetch_references()
    (lib.reference_dir / "a.json").write_text("{half", encoding="utf-8")   # not synchronised completely
    services.asked.clear()
    again = b.Library(lib.root, lib.tools)
    assert again.citations()["cites"] == {"b": ["a"]}
    assert again.map()["due"] == 1


def test_busy_services_are_asked_again_later(lib, services):
    services.down = {"semantic"}
    services.crossref = {"10.1016/b": {"reference": [{"DOI": "10.1/x"}]}}
    lib.fetch_references()
    assert lib.map()["due"] == 2, "the two without any list, not the one Crossref has"
    kept_b = lib._reference_files()["b"]
    assert kept_b["sure"] is False
    kept_b["asked"] = "2020-01-01"
    assert lib.map()["due"] == 3, "a better list is looked for on another day"
    services.down, services.crossref = set(), {}
    services.semantic = {"0801.0002": s2("10.1103/PhysRevB.1.1", "10.1/x")}
    lib.fetch_references()
    assert lib.citations()["cites"] == {"b": ["a"]} and lib.map()["due"] == 0
    lib._reference_files()["b"].update(sure=False, asked="2020-01-01")
    services.semantic = {}
    lib.fetch_references()
    assert len(kept(lib, "b")["refs"]) == 2, "a worse list does not replace a better one"
    lib._reference_files()["b"].update(sure=False, asked="2020-01-01")
    services.down = {"semantic", "crossref", "inspire"}
    with pytest.raises(NetworkError, match="could not be reached"):
        lib.fetch_references()
    assert lib.citations()["cites"] == {"b": ["a"]} and kept(lib, "b")["refs"], "what was there stays"


def test_a_corrected_doi_drops_the_list(lib, services):
    services.semantic = {"10.1103/physrevb.1.1": s2("10.1016/b")}
    lib.fetch_references()
    assert lib.citations()["cites"] == {"a": ["b"]}
    lib.find("a")["doi"] = "10.1103/PhysRevB.2.2"
    assert lib.citations()["cites"] == {} and lib.map()["due"] == 1


def test_a_deleted_paper_takes_its_list_along(lib, services):
    services.semantic = {"10.1103/physrevb.1.1": s2("10.1016/b")}
    lib.fetch_references()
    lib.forget("a")
    lib.fetch_references()
    assert not (lib.reference_dir / "a.json").exists() and (lib.reference_dir / "b.json").exists()


def cite_classics(services, *dois):
    services.semantic = {n: s2(*dois, year=1999, title="") for n in ("10.1103/physrevb.1.1", "0801.0002", "0801.0001")}


def test_what_many_cite_gets_title_and_abstract(lib, services):
    """From INSPIRE; Crossref is asked for what it lacks, and nothing is asked twice."""
    cite_classics(services, "10.1000/CLASSIC1", "10.1000/maths1", "10.1146/conmatphys")   # the last is a journal
    services.about = {"10.1000/classic1": {"titles": [{"title": "The <i>classic</i>"}], "authors": [{"full_name": "Old, A."}],
                                          "publication_info": [{}, {"year": 1961}],
                                          "abstracts": [{"source": "APS", "value": "Theirs"}, {"source": "arXiv", "value": "<p>Abstract We find $x$.</p>"}]}}
    services.crossref = {"10.1000/maths1": {"title": ["Sheaves"], "author": [{"family": "Lemma"}], "issued": {"date-parts": [[1950, 2]]}}}
    lib.fetch_references()
    found = {e["doi"]: [e.get(k) for k in ("title", "author", "year", "abstract", "by")] for e in lib.map()["outside"]}
    assert found == {"10.1000/classic1": ["The classic", "Old", "1961", "We find $x$.", ["a", "b", "p"]],
                     "10.1000/maths1": ["Sheaves", "Lemma", "1950", None, ["a", "b", "p"]]}
    services.asked.clear()
    assert lib.map()["untitled"] == 0 and lib.fetch_references() == 0 and services.asked == []
    assert len(lib.records) == 4, "only suggestions"


def test_a_title_is_looked_up_again_if_a_service_was_down(lib, services, monkeypatch):
    cite_classics(services, "10.1000/classic1")
    lib.fetch_references()   # nobody knows it
    assert lib.map()["untitled"] == 0
    titles = kept(lib, "titles")
    lib._keep_references("titles", {"10.1000/classic1": {"title": "Old title", "asked": "2020-01-01", "sure": True}})
    assert lib.map()["untitled"] == 1, "no abstract yet: asked again after some months"
    services.down = {"inspire", "semantic", "crossref"}
    lib.fetch_references()
    assert lib.map()["untitled"] == 0 and lib.map()["outside"][0]["title"] == "Old title", "tomorrow again, and nothing is lost"
    assert titles["10.1000/classic1"]["sure"] and not kept(lib, "titles")["10.1000/classic1"]["sure"]


def test_offline_nothing_is_asked(lib, monkeypatch):
    monkeypatch.setattr(State, "offline", True)
    assert lib.map()["offline"] is True
    with pytest.raises(NetworkError):
        lib.fetch_references()


# --- which references are the same paper ---
def names(**ref):
    return citations.names_of(citations._reference(**ref))


@pytest.mark.parametrize("ref", [
    {"doi": "https://doi.org/10.1103/PhysRevB.4.3174"},
    {"doi": "10.48550/arXiv.cond-mat/7101001"},
    {"title": "Renormalization Group and Critical Phenomena. I", "author": "K. G. Wilson"},
    {"venue": "Phys.Rev.B", "volume": "4", "page": "3174-3183"},
])
def test_a_paper_is_recognised_by(ref):
    own = names(doi="10.1103/physrevb.4.3174", arxiv="cond-mat/7101001v2", title="Renormalization group and critical phenomena. I.",
                author="Wilson", venue="Phys. Rev. B", volume="4", page="3174")
    out = citations.network({"w": own}, {"x": [citations._reference(**ref)]})
    assert out["cites"] == {"x": ["w"]}


@pytest.mark.parametrize("ref", [
    {"title": "Renormalization group and critical phenomena. I", "author": "Fisher"},   # another author
    {"title": "Renormalization group and critical phenomena. I"},                       # no author to compare
    {"title": "Anyons", "author": "Wilson"},                                            # says too little
    {"venue": "Phys. Rev. B", "volume": "4"}, {}])
def test_no_doubtful_link(ref):
    own = names(doi="10.1/w", title="Renormalization group and critical phenomena. I", author="Wilson", venue="Phys. Rev. B", volume="4", page="3174")
    own += names(title="Anyons", author="Wilson")
    assert citations.network({"w": own}, {"x": [citations._reference(**ref)]})["cites"] == {}


def test_two_numbers_of_one_paper_are_joined():
    """One list has the DOI, another the arXiv number, a third both: one paper, cited three times."""
    lists = {"a": [{"doi": "10.1/x"}], "b": [{"arxiv": "0801.1"}], "c": [{"doi": "10.1/x", "arxiv": "0801.1", "title": "T"}]}
    [one] = citations.network({}, lists)["outside"]
    assert one["by"] == ["a", "b", "c"] and one["doi"] == "10.1/x" and one["arxiv"] == "0801.1"


def test_closeness_is_the_share_in_common():
    refs = lambda *numbers: [{"doi": f"10.1/{n}"} for n in numbers]  # noqa: E731
    near = citations.network({}, {"a": refs(1, 2, 3, 4), "b": refs(1, 2, 3, 9), "c": refs(4, 7, 8)})["near"]
    assert near == [["a", "b", 0.75, 3]], "3 of 4 and 4; one shared reference is too few"


@pytest.mark.parametrize("name, family", [("A. Yu. Kitaev", "Kitaev"), ("Kitaev, A.", "Kitaev"), ("D. Poulin et al.", "Poulin"), ("", ""), (None, "")])
def test_family_name_of_a_reference(name, family):
    assert citations._family(name) == family


def test_an_answer_that_is_no_list(services, monkeypatch):
    monkeypatch.setattr(citations, "http_get", lambda *a, **k: "<html>maintenance</html>")
    with pytest.raises(NetworkError):
        citations.semantic_references([{"doi": "10.1/x", "arxiv": ""}])


def test_a_doi_crossref_refuses_leaves_the_others(monkeypatch):
    def get(url, **_):
        url = unquote_plus(url)
        if "bad" in url:
            raise NetworkError("api.crossref.org: HTTP 400")
        return json.dumps({"message": {"items": [{"DOI": "10.1234/good", "reference": [{"DOI": "10.1/x"}]}] if "good" in url else []}})
    monkeypatch.setattr(citations, "http_get", get)
    papers = [{"doi": "10.1234/bad"}, {"doi": "10.1234/good"}, {"doi": "", "arxiv": "0801.1"}]
    assert citations.crossref_references(papers) == [[], [{"doi": "10.1/x"}], []]


def test_batches(lib, services, monkeypatch):
    monkeypatch.setattr(citing, "BATCH", 2)
    services.semantic = {n: s2("10.1/x") for n in ("10.1103/physrevb.1.1", "0801.0002", "0801.0001")}
    assert lib.fetch_references() == 3
    assert services.asked.count("semantic") == 2
