"""Annotated bibliography: Markdown and LaTeX made from summaries and notes."""
import base64
import io
import shutil
import subprocess
import zipfile

import build_library as b
import pytest
from litlib.annotated import annotated
from litlib.tex import NoteTex, document

from test_note_images import picture

NOTE = """# Main idea
See [[Dummy2025]] and [[Mock2022#page=3|there]], [p. 2](#page=2), `[[code]]`.

![A plot of $x^2$](images/plot 1.png)
![Drawn](images/plot_1.png)

$$
H = \\sum_i Z_i

\\label{h}
$$
"""


def open_library(root):
    return b.Library(root, root / "library_tools")


def ids(lib, *keys):
    return [next(r["id"] for r in lib.records if r["key"] == k) for k in keys]


@pytest.fixture
def lib(demo_library):
    lib = open_library(demo_library)
    (lib.notes_dir / "images").mkdir(parents=True, exist_ok=True)
    (lib.notes_dir / "images" / "plot_1.png").write_bytes(picture())
    lib.write_note(lib.find(ids(lib, "Example2024")[0]), NOTE)
    return lib


@pytest.mark.parametrize("note, tex", [
    ('50% of "x_1" & more', r"50\% of ``x\_1'' \& more"),
    (r"\$5, $6 today and $x^2$", r"\$5, \$6 today and $x^2$"),
    ("**bo_ld** *it* _it_ ~~no~~ `a_b`", r"\textbf{bo\_ld} \emph{it} \emph{it} \sout{no} \texttt{a\_b}"),
    ("one\n[two]\nthree", "one\\\\\n{}[two]\\\\\nthree"),
    ("[a](https://x.org/a_b%20c#d)", r"\href{https://x.org/a_b\%20c\#d}{a}"),
    ("see https://x.org/q_(z).", r"see \url{https://x.org/q_(z)}."),
    ("## Head $x$\n#### Small", "\\subsubsection*{Head $x$}\n\n\\paragraph*{Small}"),
    ("3. c\n4. d", "\\begin{enumerate}\n\\setcounter{enumi}{2}\n\\item c\n\\item d\n\\end{enumerate}"),
    ("- a\n  - b\n- [x] c", "\\begin{itemize}\n\\item a\n\\begin{itemize}\n\\item b\n\\end{itemize}\n\\item $\\boxtimes$ c\n\\end{itemize}"),
    ("|a|b|\n|--|:-:|\n|1|$x$|", "\\begin{center}\n\\begin{tabular}{lc}\n\\hline\na & b \\\\\n\\hline\n1 & $x$ \\\\\n\\hline\n\\end{tabular}\n\\end{center}"),
    ("```\n$x$ \\a\n```", "\\begin{verbatim}\n$x$ \\a\n\\end{verbatim}"),
    ("> one\n> two", "\\begin{quote}\none\\\\\ntwo\n\\end{quote}")])
def test_markdown_becomes_latex(note, tex):
    assert NoteTex()(note) == tex


def test_maths_that_would_stop_latex():
    tex = NoteTex("K")
    assert tex("$$\na\n\n= α_i\n$$") == "\\[\na\n= \\alpha_i\n\\]", "no empty line, Greek letters as commands"
    assert tex("$$\\begin{align} a &= b \\label{e} \\end{align}$$ \\eqref{e}").strip().startswith("\\begin{align}")
    assert "\\label{K:e}" in tex("$$x \\label{e}$$") and "\\eqref{K:e}" in tex("as in \\eqref{e}"), "two notes may use one label"
    assert tex("$x = \\begin{align} a \\end{align}$") == "$x = \\begin{aligned} a \\end{aligned}$"
    assert tex("$\\frac{a$ b") == r"\texttt{\$\textbackslash{}frac\{a\$} b", "an open brace would break all that follows"


def test_preamble_has_what_the_maths_uses():
    plain, more = document("T", "today", "$x$"), document("T", "today", r"$\ket{a} \Tr \rho \ce{H2O}$")
    assert "braket" not in plain and "physics" not in plain
    assert all(f"{{{name}}}" in more for name in ("braket", "physics", "mhchem"))
    own = document("T", "today", "x", "\\usepackage{foo}\n\\newcommand{\\ket}[1]{|#1)} % mine\n\\DeclareMathOperator{\\sgn}{sgn}\nhello")
    assert "\\let\\ket\\relax\n\\newcommand{\\ket}[1]{|#1)}" in own and "\\DeclareMathOperator{\\sgn}{sgn}" in own and "foo" not in own
    assert r"\DeclareUnicodeCharacter{4E2D}{[U+4E2D]}" in document("T", "today", "中")


def test_markdown_file(lib):
    out = lib.annotated(ids(lib, "Example2024", "Dummy2025"), "markdown", ["summary", "notes"], "My list")
    text = out["text"]
    assert text.startswith("# My list\n") and text.index("## Diffusive") < text.index("## Tensor networks")
    assert "*J. Illus. Phys.* **13**, 050302 (2025)" in text and "[doi:10.5555/jip.2025.050302](https://doi.org/10.5555/jip.2025.050302)" in text
    assert "Key: `Dummy2025`" in text and "**Summary.** Introduces" in text and "Abstract" not in text
    assert "### Main idea\nSee Dummy2025 and there, p. 2, `[[code]]`." in text, "headings go below the paper's, app links become words"
    assert out["images"] == 1 and out["name"] == "My list (Markdown).zip" and "data" not in out


def test_latex_file_with_images(lib):
    chosen = ids(lib, "Example2024", "Dummy2025")
    out = lib.annotated(chosen, "latex", ["notes"], "a/b", whole=True)
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(out["data"]))) as z:
        assert sorted(z.namelist()) == ["a b.tex", "images/plot_1.png"]
        text = z.read("a b.tex").decode("utf-8")
    assert text == out["text"]
    assert r"\hyperref[paper:Dummy2025]{Dummy2025}" in text and r"\label{paper:Dummy2025}" in text
    alone = lib.annotated(chosen[:1], "latex", ["notes"])["text"]
    assert "hyperref[" not in alone and "Dummy2025" in alone, "a paper that is not in the document is only named"


def test_abstract_and_automatic_summary(lib):
    rec = lib.find(ids(lib, "Dummy2025")[0])
    assert "Summary." in lib.annotated([rec["id"]], "markdown", ["summary", "abstract"])["text"]
    rec["summary_source"] = "auto"
    text = lib.annotated([rec["id"]], "markdown", ["summary", "abstract"])["text"]
    assert "Summary." not in text and "**Abstract.**" in text, "taken from the abstract, so it says nothing more"
    assert lib.annotated([rec["id"]], "markdown", [])["bare"] == 1


def test_notes_that_cannot_be_read_are_named(lib, monkeypatch):
    rid = ids(lib, "Example2024")
    lib._note_cache.clear()

    def refuse(self):
        raise OSError("not downloaded")
    monkeypatch.setattr(type(lib.notes_dir), "read_bytes", refuse)
    assert lib.annotated(rid)["unread"] == ["Example2024"]


def test_wrong_requests(lib):
    for args in (([], "markdown"), (ids(lib, "Dummy2025"), "word"), (ids(lib, "Dummy2025"), "latex", ["files"])):
        with pytest.raises(ValueError):
            lib.annotated(*args)


def test_retracted_paper_says_so():
    rec = {"id": "1", "key": "A2020", "title": "T *x* $a*b$", "authors": [{"given": "A", "family": "B"}] * 11, "year": 2020}
    entry = {"record": rec, "notices": [("This paper was retracted.", "https://doi.org/10.1/x")], "texts": [], "note": ""}
    for form in ("markdown", "latex"):
        text = annotated(form, "L", "today", [entry], lambda n: None, lambda p: None)
        assert "This paper was retracted." in text and "et al." in text
    assert "T \\*x\\* $a*b$" in annotated("markdown", "L", "today", [entry], lambda n: None, lambda p: None)


@pytest.mark.skipif(not shutil.which("pdflatex"), reason="needs pdfLaTeX")
def test_it_compiles(lib, tmp_path):
    out = lib.annotated([r["id"] for r in lib.records if r["state"] != "missing"], "latex", ["summary", "notes", "abstract"], whole=True)
    zipfile.ZipFile(io.BytesIO(base64.b64decode(out["data"]))).extractall(tmp_path)
    run = subprocess.run(["pdflatex", "-interaction=nonstopmode", next(tmp_path.glob("*.tex")).name], cwd=tmp_path, capture_output=True)
    assert run.returncode == 0, run.stdout.decode("utf-8", "replace")[-2000:]
