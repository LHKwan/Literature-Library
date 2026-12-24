"""The arXiv watch: what is asked, which papers are kept, and what is remembered."""
import datetime as dt
import json
import re
from urllib.parse import parse_qs, urlparse

import build_library as b
import pytest

from litlib import metadata, watch
from litlib.settings import NetworkError, State, today

ENTRY = """<entry><id>http://arxiv.org/abs/{0}v1</id><title>{1}</title><summary>{2}</summary><published>{3}T10:00:00Z</published>
<author><name>{4}</name></author><arxiv:primary_category term="quant-ph"/></entry>"""


def day(ago):
    return (dt.date.today() - dt.timedelta(days=ago)).isoformat()


class Arxiv:
    """Answers every question with the same papers; ``asked`` keeps the questions."""

    def __init__(self):
        self.papers, self.asked, self.down = [], [], False

    def get(self, url, **_):
        if self.down:
            raise NetworkError("arXiv: timed out")
        q = {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}
        self.asked.append(q["search_query"])
        first = int(q["start"])
        part = self.papers[first:first + int(q["max_results"])]
        return ('<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">'
                + "".join(ENTRY.format(*p) for p in part) + "</feed>")


@pytest.fixture
def arxiv(monkeypatch):
    fake = Arxiv()
    fake.papers = [("2612.00002", "Tensor-network states", "We compute.", day(1), "Ann Other"),
                   ("2612.00001", "Toric codes", "Anyons again.", day(2), "A. Kitaev")]
    monkeypatch.setattr(metadata, "http_get", fake.get)
    monkeypatch.setattr(State, "offline_requested", False)
    return fake


@pytest.fixture
def lib(library):
    return b.Library(library, library / "library_tools")


def turn_on(lib, words="tensor network", authors="Alexei Kitaev", categories="quant-ph, cond-mat"):
    return lib.set_watch(True, {"words": words, "authors": authors, "categories": categories})


def new(lib):
    return [e["arxiv"] for e in lib.watch()["new"]]


def test_off_until_set_up(lib, arxiv):
    assert lib.watch()["on"] is False and "due" not in lib.watch() and arxiv.asked == []
    with pytest.raises(ValueError, match="at least one keyword or author"):
        turn_on(lib, words=" \n", authors="")
    assert turn_on(lib)["due"] is True
    kept = lib.set_watch(False, {"words": "tensor network"})
    assert kept["on"] is False and kept["words"] == ["tensor network"], "kept for another time"


def test_what_arxiv_is_asked(lib, arxiv):
    turn_on(lib)
    assert lib.look_for_new_papers() == 2
    words, authors = arxiv.asked
    assert words.startswith("(cat:quant-ph OR cat:cond-mat.dis-nn OR cat:cond-mat.mes-hall OR ")
    assert words.partition(") AND ")[2].startswith('(ti:"tensor network" OR abs:"tensor network") AND submittedDate:[')
    assert '((au:"kitaev") AND (au:"alexei" OR au:"a"))' in authors
    first, last = re.search(r"\[(\d{8})0000 TO (\d{8})2359\]", words).groups()
    assert (first, last) == (day(14).replace("-", ""), day(-1).replace("-", ""))
    found = lib.watch()
    assert [(e["arxiv"], e["why"]) for e in found["new"]] == [("2612.00002", ["tensor network"]), ("2612.00001", ["Alexei Kitaev"])]
    assert not found["due"] and found["asked"] == today() and lib.records == [], "nothing is added by itself"


def test_the_next_day_only_later_papers(lib, arxiv):
    turn_on(lib)
    lib.look_for_new_papers()
    lib.dismiss(["2612.00001"])
    lib._watched()["asked"] = day(3)
    assert lib.watch()["due"]
    arxiv.papers.insert(0, ("2612.00003", "Tensor networks again", "", day(0), "Ann Other"))
    assert lib.look_for_new_papers() == 1
    assert day(10).replace("-", "") in arxiv.asked[-1], "some days before the last time: papers can appear late"
    assert new(lib) == ["2612.00003", "2612.00002"], "a dismissed paper does not come back"
    again = b.Library(lib.root, lib.tools)
    assert new(again) == new(lib) and [e["arxiv"] for e in again.watch()["dismissed"]] == ["2612.00001"]
    assert again.dismiss(["2612.00001"], back=True)["dismissed"] == [] and len(new(again)) == 3


def test_papers_of_the_library_are_left_out(lib, arxiv):
    lib.records.append({"id": "x", "arxiv": "2612.00002", "state": "ok", "files": []})
    turn_on(lib)
    assert lib.look_for_new_papers() == 1 and new(lib) == ["2612.00001"]


def test_other_keywords_start_afresh(lib, arxiv):
    turn_on(lib)
    lib.look_for_new_papers()
    lib.dismiss(["2612.00002"])
    assert turn_on(lib, words="quasicrystal", authors="")["new"] == []
    arxiv.papers = [("2612.00009", "Quasicrystals", "", day(4), "Ann Other"), ("2612.00002", "Tensor-network states", "", day(1), "Ann Other")]
    lib.look_for_new_papers()
    assert new(lib) == ["2612.00009"]


def test_another_person_with_the_initial_is_left_out(lib, arxiv):
    turn_on(lib, words="", authors="Boris Kitaev\nOther")
    lib.look_for_new_papers()
    assert new(lib) == ["2612.00002"]


def test_too_many_papers_are_said_to_be(lib, arxiv):
    arxiv.papers = [(f"2612.{i:05}", "Tensor networks", "", day(1), "Ann Other") for i in range(450)]
    turn_on(lib, authors="")
    lib.look_for_new_papers()
    assert len(arxiv.asked) == 3 and len(new(lib)) == 300 and lib.watch()["more"]


def test_without_arxiv_nothing_is_lost(lib, arxiv):
    turn_on(lib)
    lib.look_for_new_papers()
    lib._watched()["asked"] = day(1)
    arxiv.down = True
    with pytest.raises(NetworkError):
        lib.look_for_new_papers()
    assert len(new(lib)) == 2 and lib.watch()["due"]


@pytest.mark.parametrize("content", ["", "[]", '{"papers": []}', '{"papers": {"1": 2}}'])
def test_a_damaged_file_is_made_anew(lib, arxiv, content):
    turn_on(lib)
    lib.watch_path.parent.mkdir(parents=True, exist_ok=True)
    lib.watch_path.write_text(content, encoding="utf-8")
    assert lib.watch()["new"] == [] and lib.look_for_new_papers() == 2


def test_the_shared_page_does_not_tell_what_you_look_for(lib, arxiv):
    turn_on(lib, words="secret idea")
    assert "secret idea" in lib.page("app") and "secret idea" not in lib.page("static")
    assert json.loads(lib.db_path.read_text(encoding="utf-8"))["arxiv_watch"]["words"] == ["secret idea"]


@pytest.mark.parametrize("typed, known", [
    ("quant-ph, COND-MAT.str-el", ["quant-ph", "cond-mat.str-el"]), ("math.* hep-th;hep-th", ["math", "hep-th"]), ("", [])])
def test_categories(typed, known):
    assert watch.categories(typed) == known


@pytest.mark.parametrize("typed, hint", [("quantph", "as arXiv does"), ("cond-mat.foo", "str-el")])
def test_a_category_that_does_not_exist(typed, hint):
    with pytest.raises(ValueError, match=hint):
        watch.categories(typed)


def test_lines():
    assert watch.lines('"spin liquid"\n\nSpin Liquid; $T_c$ (high)', "keywords") == ["spin liquid", "$T_c$ high"]
    for bad in ("x" * 101, "2020", "\n".join(f"word{i}" for i in range(61))):
        with pytest.raises(ValueError):
            watch.lines(bad, "keywords")


@pytest.mark.parametrize("typed, asked", [
    ("Kitaev", '(au:"kitaev")'), ("Schollwöck, U.", '(au:"schollwock")'), ("Pan, J.-W.", '(au:"pan")'),
    ("Juan José García-Ripoll", '((au:"garcia-ripoll" OR au:"garcia ripoll") AND (au:"juan" OR au:"j"))'),
    ("Jian-Wei Pan", '((au:"pan") AND (au:"jian-wei" OR au:"jian" OR au:"j"))'),
    ("Anders S. Sørensen", '((au:"sorensen") AND (au:"anders" OR au:"a"))'),
    ("Jeremy L. O\u2019Brien", '((au:"o\'brien") AND (au:"jeremy" OR au:"j"))'),
    ("Wouter van der Berg", '((au:"van-der-berg" OR au:"van der berg") AND (au:"wouter" OR au:"w"))')])
def test_authors_as_arxiv_writes_them(typed, asked):
    assert watch._author(typed) == asked
