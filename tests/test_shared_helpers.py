"""The small helpers that many modules share, and the lists of special cases."""
import re
from pathlib import Path

import pytest

from litlib import files, names, server
from litlib.text import outside_math


def test_free_path_never_names_an_existing_file(tmp_path):
    assert files.free_path(tmp_path, "Haah2011.pdf").name == "Haah2011.pdf"
    (tmp_path / "Haah2011.pdf").write_bytes(b"x")
    assert files.free_path(tmp_path, "Haah2011.pdf").name == "Haah2011_2.pdf"
    (tmp_path / "Haah2011_2.pdf").write_bytes(b"x")
    assert files.free_path(tmp_path, "Haah2011.pdf").name == "Haah2011_3.pdf"


def test_patiently_waits_for_a_file_in_use(monkeypatch):
    monkeypatch.setattr(files.time, "sleep", lambda s: None)
    calls = []

    def busy(needed):
        calls.append(1)
        if len(calls) < needed:
            raise PermissionError("in use")
        return "done"

    assert files.patiently(busy, 3) == "done"
    calls.clear()
    with pytest.raises(PermissionError):
        files.patiently(busy, 99, tries=4)
    assert len(calls) == 4


def test_outside_math_leaves_formulas_alone():
    assert outside_math("a $a$ a", str.upper) == "A $a$ A"
    assert outside_math("a $a$ a", str.upper, lambda s: "[" + s + "]") == "A [$a$] A"


def test_cut_surnames_are_the_only_named_people():
    """Two-word surnames that Crossref cuts in two are listed one by one: no rule can tell
    "S. Das" + "Sarma" from a middle name."""
    assert names.tidy_name({"given": "S. Das", "family": "Sarma"}) == {"given": "S.", "family": "Das Sarma"}
    assert names.tidy_name({"given": "S. Das", "family": "Gupta"}) == {"given": "S. Das", "family": "Gupta"}


def test_every_address_of_the_page_is_known_to_the_server():
    """Each ``/api/...`` in the page's scripts is in the server's tables or handled by name."""
    ui = Path(server.__file__).parents[1] / "ui"
    code = Path(server.__file__).read_text(encoding="utf-8")
    called = {address for f in ui.rglob("*.js")
              for address in re.findall(r"/api/[a-z_]+", f.read_text(encoding="utf-8"))}
    assert len(called) > 30
    assert not {a for a in called if f'"{a}' not in code}
