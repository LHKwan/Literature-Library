"""Which Python ``Open library.bat`` starts the app with (Windows only)."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(os.name != "nt", reason="for Windows")

BAT = Path(__file__).parents[1] / "Open library.bat"
STARTED = "import sys\nprint('PYTHON', ascii(sys.executable))\nprint('ARGS', ascii(sys.argv[1:]))\n"


def environment(folder, packages):
    """A Python in ``folder`` (its python.exe in ``Scripts``), with a pypdf to import if ``packages``."""
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(folder)], check=True)
    if packages:
        (folder / "Lib" / "site-packages" / "pypdf.py").write_text("")
    return folder


def conda_environment(folder):
    """The same with python.exe in the folder itself, as conda has it."""
    environment(folder, packages=True)
    shutil.copy(folder / "Scripts" / "python.exe", folder)
    return folder


@pytest.fixture
def start(tmp_path):
    """Start a copy of the launcher, whose app only says which Python runs it and with what."""
    program, home = tmp_path / "my program (new)", tmp_path / "home"
    (program / "library_tools").mkdir(parents=True)
    home.mkdir()
    shutil.copy(BAT, program)
    (program / "library_tools" / "build_library.py").write_text(STARTED)
    system = Path(os.environ["SystemRoot"]) / "System32"

    def run(*args, path=()):
        env = {**os.environ, "PATH": os.pathsep.join(map(str, [*path, system])),
               **dict.fromkeys(("USERPROFILE", "LOCALAPPDATA", "PROGRAMDATA"), str(home))}
        line = " ".join(f'"{a}"' for a in (program / BAT.name, *args))
        done = subprocess.run(f'cmd /d /s /c "{line}"', env=env, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, errors="replace", timeout=120)
        said = dict(li.split(" ", 1) for li in done.stdout.splitlines() if li.startswith(("PYTHON ", "ARGS ")))
        return done, said
    run.home = home
    return run


def same(said, folder):
    """Whether the Python that ran is the python.exe in this folder."""
    return os.path.samefile(eval(said["PYTHON"]), folder / "python.exe")


def test_conda_comes_first(start, tmp_path):
    """The conda environment is used even if another Python with the packages is on the PATH."""
    mine = conda_environment(tmp_path / "somewhere else" / "literature")
    other = environment(tmp_path / "other", packages=True)
    (start.home / ".conda").mkdir()
    (start.home / ".conda" / "environments.txt").write_text(f"{tmp_path}\\gone\\literature\n{mine}\n")
    done, said = start(path=[other / "Scripts"])
    assert same(said, mine), done.stdout
    papers = tmp_path / "OneDrive - Uni" / "100% papers & notes"
    papers.mkdir(parents=True)
    done, said = start(papers)
    assert same(said, mine) and eval(said["ARGS"]) == [str(papers), "--remember", "--serve"], done.stdout


def test_conda_in_a_usual_folder(start):
    mine = conda_environment(start.home / "miniconda3" / "envs" / "literature")
    done, said = start()
    assert same(said, mine) and eval(said["ARGS"]) == ["--serve"], done.stdout


def test_without_conda(start, tmp_path):
    """The first Python on the PATH that has the packages; one that cannot run is passed over."""
    store = tmp_path / "store"   # like the python.exe of Windows that only points to the Store
    store.mkdir()
    shutil.copy(Path(os.environ["SystemRoot"]) / "System32" / "where.exe", store / "python.exe")
    bare = environment(tmp_path / "bare", packages=False)
    ready = environment(tmp_path / "Jérôme (R & D)", packages=True)
    path = [store, bare / "Scripts", ready / "Scripts"]
    done, said = start(path=path)
    assert same(said, ready / "Scripts") and eval(said["ARGS"]) == ["--serve"], done.stdout + done.stderr
    papers = tmp_path / "100% papers & notes"
    papers.mkdir()
    done, said = start(papers, path=path)
    assert same(said, ready / "Scripts") and eval(said["ARGS"]) == [str(papers), "--remember", "--serve"], done.stdout


def test_a_python_without_the_packages(start, tmp_path):
    """The line to install them names the very Python that is tried next time."""
    bare = environment(tmp_path / "bare", packages=False)
    done, said = start(path=[bare / "Scripts"])
    assert done.returncode == 1 and not said
    assert f'"{bare}\\Scripts\\python.exe" -m pip install pypdf pypdfium2' in done.stdout


def test_no_python(start):
    done, said = start()
    assert done.returncode == 1 and not said and "Could not find Python 3.10 or newer" in done.stdout


@pytest.fixture
def only_py(tmp_path, monkeypatch):
    """A folder with nothing but "py", which starts the Python of these tests for ``-3``.

    python.org's installer leaves python.exe off the PATH unless asked, but adds "py".
    """
    py = shutil.which("py")
    if not py:
        pytest.skip("no py.exe here")
    monkeypatch.setenv("PY_PYTHON3", "%d.%d" % sys.version_info[:2])
    found = subprocess.run([py, "-3", "-c", "import sys; print(ascii(sys.executable))"], capture_output=True, text=True)
    if found.returncode or not os.path.samefile(eval(found.stdout), sys.executable):
        pytest.skip("py.exe does not know the Python of these tests")
    (tmp_path / "py").mkdir()
    shutil.copy(py, tmp_path / "py" / "py.exe")
    return tmp_path / "py"


def test_only_py(start, only_py):
    pytest.importorskip("pypdf")
    done, said = start(path=[only_py])
    assert same(said, Path(sys.executable).parent) and eval(said["ARGS"]) == ["--serve"], done.stdout


def test_only_py_without_the_packages(start, only_py, monkeypatch):
    monkeypatch.setenv("PYTHONPATH", str(only_py))
    (only_py / "pypdf.py").write_text("raise ImportError")
    done, said = start(path=[only_py])
    assert done.returncode == 1 and not said
    assert f'"{only_py}\\py.exe" -3 -m pip install pypdf pypdfium2' in done.stdout
