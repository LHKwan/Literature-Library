"""Moving a library between Windows, macOS and Linux, and the progress bar of the first scan."""
import io
import os
import unicodedata

import pytest

import two_computers
from litlib import terminal
from litlib.files import usual_name


def respell(folder, form):
    """Write all names below ``folder`` the way another system does."""
    for dirpath, dirs, files in os.walk(folder, topdown=False):
        for name in dirs + files:
            new = unicodedata.normalize(form, name)
            if new != name:
                os.rename(os.path.join(dirpath, name), os.path.join(dirpath, new))


@pytest.mark.parametrize("made, opened", [("NFC", "NFD"), ("NFD", "NFC"), ("NFD", "NFD"), ("NFC", "NFC")])
@pytest.mark.parametrize("times_kept", [True, False])
def test_from_one_system_to_another(tmp_path, made, opened, times_kept):
    two_computers.make(tmp_path, made)
    respell(tmp_path / "Library", opened)
    if not times_kept:
        for path in (tmp_path / "Library").rglob("*"):
            os.utime(path, (1_700_000_000, 1_700_000_000))
    two_computers.check_open(tmp_path)


def test_two_files_that_differ_only_in_the_spelling_both_stay(tmp_path):
    one, two = (unicodedata.normalize(form, "é.pdf") for form in ("NFC", "NFD"))
    (tmp_path / one).write_bytes(b"1")
    (tmp_path / two).write_bytes(b"2")
    if len(list(tmp_path.iterdir())) == 1:
        pytest.skip("this disk takes the two names for one")
    assert usual_name(tmp_path, two, rename=True) == two
    assert (tmp_path / one).read_bytes() == b"1" and (tmp_path / two).read_bytes() == b"2"


def test_a_new_spelling_is_said(tmp_path, capsys):
    usual, two = (unicodedata.normalize(form, "é.pdf") for form in ("NFC", "NFD"))
    (tmp_path / two).write_bytes(b"2")
    if (tmp_path / usual).exists():
        pytest.skip("this disk takes the two names for one")
    assert usual_name(tmp_path, two, rename=True) == usual
    assert usual in capsys.readouterr().out


class Terminal(io.StringIO):
    def isatty(self):
        return True

    def line(self):
        """What stands on the last line, as a terminal shows it."""
        line = ""
        for part in self.getvalue().split("\n")[-1].split("\r"):
            line = part + line[len(part):]
        return line.rstrip()


def test_the_bar_of_the_first_scan(monkeypatch):
    from litlib import settings
    out = Terminal()
    monkeypatch.setattr("sys.stdout", out)
    monkeypatch.setattr(terminal, "BEAT", 60)
    settings.progress(1, 4, "before")
    assert out.getvalue() == "", "nothing is drawn outside the first scan"
    with terminal.bar.shown():
        settings.progress(3, 4, "identifying new PDFs")
        assert out.line().endswith("[############------------] 3 of 4, identifying new PDFs")
        settings.say("  + a.pdf")
        assert "\n" in out.getvalue() and out.line().endswith("3 of 4, identifying new PDFs")
        with terminal.bar.hidden():
            assert out.line() == "", "a question has the line for itself"
    assert out.line() == ""


def test_no_bar_in_a_file(monkeypatch):
    out = io.StringIO()
    monkeypatch.setattr("sys.stdout", out)
    with terminal.bar.shown():
        terminal.bar.at(1, 2, "papers")
    assert out.getvalue() == ""


def test_the_sign_turns_while_a_service_is_waited_for(monkeypatch):
    import time
    out = Terminal()
    monkeypatch.setattr("sys.stdout", out)
    monkeypatch.setattr(terminal, "BEAT", 0.01)
    with terminal.bar.shown():
        terminal.bar.at(1, 2, "papers")
        end = time.time() + 5
        while time.time() < end and not all(f"{s} [" in out.getvalue() for s in "|/-\\"):
            time.sleep(0.01)
    assert all(f"{s} [" in out.getvalue() for s in "|/-\\")
