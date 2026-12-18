"""Build the demo library (examples/demo): fictional papers as PDFs, plus their metadata.

Usage (from the repository folder; needs reportlab)::

    python examples/make_demo.py

Everything in the demo is invented: authors, journals, results. DOIs use 10.5555, the
prefix Crossref reserves for examples. Delete examples/demo first to rebuild it.
"""
import json
import random
import subprocess
import sys
from pathlib import Path

from reportlab.graphics.charts.lineplots import LinePlot
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (BaseDocTemplate, Frame, FrameBreak, KeepTogether, NextPageTemplate,
                                PageTemplate, Paragraph, Spacer)

REPO = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
DEMO = REPO / "examples" / "demo"
random.seed(7)

S = {
    "head": ParagraphStyle("head", fontName="Times-Roman", fontSize=9, alignment=TA_CENTER),
    "title": ParagraphStyle("title", fontName="Times-Bold", fontSize=14, leading=17, alignment=TA_CENTER,
                            spaceBefore=10, spaceAfter=8),
    "auth": ParagraphStyle("auth", fontName="Times-Roman", fontSize=10.5, leading=13, alignment=TA_CENTER),
    "aff": ParagraphStyle("aff", fontName="Times-Italic", fontSize=8.5, leading=10.5, alignment=TA_CENTER),
    "date": ParagraphStyle("date", fontName="Times-Roman", fontSize=8.5, alignment=TA_CENTER, spaceBefore=4),
    "abs": ParagraphStyle("abs", fontName="Times-Roman", fontSize=9.2, leading=11.5, alignment=TA_JUSTIFY,
                          leftIndent=36, rightIndent=36, spaceBefore=10, firstLineIndent=12),
    "doi": ParagraphStyle("doi", fontName="Times-Roman", fontSize=8.5, leftIndent=36, spaceBefore=6),
    "sec": ParagraphStyle("sec", fontName="Times-Bold", fontSize=9.5, alignment=TA_CENTER, spaceBefore=8,
                          spaceAfter=4),
    "body": ParagraphStyle("body", fontName="Times-Roman", fontSize=9.5, leading=11.6, alignment=TA_JUSTIFY,
                           firstLineIndent=10),
    "eq": ParagraphStyle("eq", fontName="Times-Italic", fontSize=9.5, leading=13, alignment=TA_CENTER,
                         spaceBefore=4, spaceAfter=4),
    "cap": ParagraphStyle("cap", fontName="Times-Roman", fontSize=8, leading=9.6, alignment=TA_JUSTIFY,
                          spaceBefore=3, spaceAfter=6),
    "ref": ParagraphStyle("ref", fontName="Times-Roman", fontSize=8, leading=9.6, leftIndent=12,
                          firstLineIndent=-12),
}
GREEK = {"D": "\u0394", "S": "\u03a3", "a": "\u03b1", "c": "\u03c7", "w": "\u03c9"}
G = lambda c: f'<font name="Symbol">{GREEK[c]}</font>'  # noqa: E731  Greek letters

PAPERS = [
    dict(file="spin-dynamics/draft_v3_final.pdf", key="Example2024",
         title="Diffusive relaxation in a toy spin chain",
         authors=[("Ada", "Example", 1), ("Ben", "Sample", 2)], year=2024,
         journal="Journal of Illustrative Physics", abbr="J. Illus. Phys.", volume="12", pages="034501",
         doi="10.5555/jip.2024.034501",
         abstract=(f"We study the late-time dynamics of a one-dimensional spin-1/2 chain with "
                   f"anisotropy {G('D')} and show that local magnetization relaxes diffusively, "
                   f"with a diffusion constant <i>D</i> that depends smoothly on {G('D')}. "
                   "Using a semiclassical phase-space method we reach chains of 400 sites and times "
                   "a hundred times longer than exact numerics allow. The method fails only near "
                   f"the isotropic point {G('D')} = 1, where we find superdiffusive transport."),
         summary=(r"Shows with a semiclassical phase-space method that magnetization in an "
                  r"anisotropic spin-$\tfrac12$ chain relaxes diffusively, $D(\Delta)$ smooth, "
                  r"except near $\Delta = 1$ where transport is superdiffusive."),
         projects=[], tags=["spin-dynamics", "phase-space-methods"], status="read", starred=True,
         notes=("Key result: diffusion constant $D(\\Delta)$ from the spin structure factor,\n"
                "$$S(k,\\omega) \\simeq \\frac{2 D k^2}{\\omega^2 + (D k^2)^2}.$$\n\n"
                "- Method breaks down at $\\Delta = 1$: worth checking against the KPZ scaling.\n"
                "- Fig. 1 is the one to reproduce.")),
    dict(file="spin-dynamics/sampling.pdf", key="Placeholder2023",
         title="Sampling quantum fluctuations with classical trajectories",
         authors=[("Cleo", "Placeholder", 1), ("Ada", "Example", 1)], year=2023,
         journal="Journal of Illustrative Physics", abbr="J. Illus. Phys.", volume="11", pages="021203",
         doi="10.5555/jip.2023.021203",
         abstract=("Classical trajectories with randomly sampled initial conditions can reproduce "
                   "quantum expectation values at short times. We give a simple derivation of this "
                   "fact for spin systems, identify the time at which it breaks down, and propose a "
                   "correction that extends its validity by an order of magnitude for the models "
                   "we consider."),
         summary=("Derives when classically sampled trajectories reproduce quantum spin dynamics, "
                  "finds the breakdown time and a correction that extends it about tenfold."),
         projects=[], tags=["phase-space-methods"], status="reading", starred=False, notes=""),
    dict(file="spin-dynamics/second_look.pdf", key="Example2024b",
         title="A second look at classical trajectories for spin models",
         authors=[("Ada", "Example", 1)], year=2024,
         journal="Example Letters", abbr="Ex. Lett.", volume="7", pages="L118",
         doi="10.5555/exlett.2024.L118",
         abstract=("We revisit the sampling of classical trajectories for spin models and show that "
                   "the choice of phase space matters more than previously thought. For the transverse "
                   "Ising chain, a discrete phase space with four points per spin gives errors three "
                   "times smaller than the continuous one."),
         summary="", projects=[], tags=["phase-space-methods"], status="next", starred=False, notes=""),
    dict(file="to-learn/discrete.pdf", key="Mock2022",
         title="Notes on discrete phase spaces",
         authors=[("Dora", "Mock", 1)], year=2022,
         journal="Example Letters", abbr="Ex. Lett.", volume="5", pages="L101",
         doi="10.5555/exlett.2022.L101",
         abstract=("These notes introduce Wigner functions on discrete phase spaces for systems of "
                   "dimension <i>N</i>, with an emphasis on the case of qubits. We collect the "
                   "constructions in a common notation and work through three examples in detail."),
         summary="", projects=[], tags=["phase-space-methods", "reviews"], status="someday",
         starred=False, notes=""),
    dict(file="to-learn/tensor_networks.pdf", key="Dummy2025",
         title="Tensor networks for pedagogical lattices",
         authors=[("Eli", "Dummy", 1), ("Fay", "Specimen", 2)], year=2025,
         journal="Journal of Illustrative Physics", abbr="J. Illus. Phys.", volume="13", pages="050302",
         doi="10.5555/jip.2025.050302",
         abstract=("We present a gentle introduction to tensor-network states on small two-dimensional "
                   "lattices, with worked examples of contraction order, bond dimension and "
                   "truncation error. All examples run on a laptop in seconds."),
         summary=("Introduces tensor-network states on small 2D lattices with worked examples of "
                  "contraction order, bond dimension $\\chi$ and truncation error."),
         projects=[], tags=["tensor-networks", "reviews"], status="next", starred=True, notes=""),
    dict(file="open_systems.pdf", key="Instance2021",
         title="Open quantum systems: a gentle model",
         authors=[("Gus", "Instance", 1)], year=2021,
         journal="Journal of Illustrative Physics", abbr="J. Illus. Phys.", volume="9", pages="012004",
         doi="10.5555/jip.2021.012004",
         abstract=("A single spin coupled to a bath of oscillators is solved exactly in the "
                   "weak-coupling limit. We compare the Lindblad description with the exact "
                   "dynamics and show where the Markov approximation fails."),
         summary="", projects=["to-learn"], tags=["open-systems"], status="", starred=False, notes=""),
]
AFFIL = {1: "Department of Examples, Sample University, Exampletown 01234",
         2: "Institute for Illustration, Placeholder College, Mocksville 56789"}
PROSE = [
    "Understanding how isolated quantum many-body systems relax towards equilibrium remains a central "
    "question of nonequilibrium physics. Even for one-dimensional models, exact numerical methods are "
    "limited to short times or small systems, because entanglement grows quickly after a quench.",
    "Semiclassical approaches offer a complementary route. They replace the quantum dynamics by an "
    "ensemble of classical trajectories whose initial conditions are sampled from a quasiprobability "
    "distribution, and they scale linearly with the number of sites.",
    "In this work we focus on the simplest setting in which these questions can be posed sharply: a "
    "nearest-neighbour spin chain prepared in a product state and evolved with the Hamiltonian of Eq. (1).",
    "The method is summarized as follows. Each spin is represented by a classical vector on the sphere; "
    "its initial direction is drawn at random so that the first and second moments of the ensemble "
    "match those of the quantum state. The vectors are then evolved with the classical equations of "
    "motion, and observables are averaged over the ensemble.",
    "Figure 1 shows the local magnetization as a function of time. After a short transient, the decay "
    "follows a power law rather than an exponential, which is the signature of diffusive transport of "
    "the conserved magnetization.",
    "We extract the diffusion constant from the spreading of a localized perturbation and find good "
    "agreement with exact numerics up to the longest times those can reach. Beyond that, the "
    "semiclassical results remain stable when the number of trajectories is increased.",
    "Several limitations should be noted. Near the isotropic point the classical description misses "
    "corrections that grow with time, and the agreement deteriorates. Including two-site correlations "
    "in the sampling removes most of this discrepancy at a moderate cost.",
    "We have shown that a simple semiclassical method captures the late-time transport of a toy spin "
    "chain. The approach extends directly to higher dimensions and to long-range interactions, which "
    "we leave for future work.",
]


def para(i):
    """Paragraph ``i`` of the stock text (cycled)."""
    return PROSE[i % len(PROSE)]


def sentence():
    """First sentence of a random stock paragraph."""
    return random.choice(PROSE).split(". ")[0] + "."


def figure(seed):
    """A small line plot: a power-law relaxation and an exponential, for Fig. 1."""
    random.seed(seed)
    d = Drawing(230, 140)
    lp = LinePlot()
    lp.x, lp.y, lp.width, lp.height = 30, 25, 185, 100
    xs = [i * 0.25 for i in range(41)]
    rate = random.uniform(0.3, 0.8)
    lp.data = [[(x, 1 / (1 + rate * x) ** 0.5) for x in xs], [(x, 2.718 ** (-rate * x)) for x in xs]]
    lp.lines[0].strokeColor, lp.lines[1].strokeColor = colors.HexColor("#1f4e79"), colors.HexColor("#c0504d")
    lp.lines[1].strokeDashArray = [3, 2]
    lp.xValueAxis.valueMin, lp.xValueAxis.valueMax = 0, 10
    lp.yValueAxis.valueMin, lp.yValueAxis.valueMax = 0, 1
    lp.xValueAxis.labels.fontName = lp.yValueAxis.labels.fontName = "Times-Roman"
    lp.xValueAxis.labels.fontSize = lp.yValueAxis.labels.fontSize = 7
    d.add(lp)
    d.add(String(122, 6, "time  Jt", fontName="Times-Italic", fontSize=8, textAnchor="middle"))
    return d


def make_pdf(p, path):
    """A two-page, two-column article for paper ``p`` (title, abstract, text, a figure)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = BaseDocTemplate(str(path), pagesize=letter, leftMargin=54, rightMargin=54, topMargin=54,
                          bottomMargin=54, title=p["title"],
                          author=", ".join(f"{g} {f}" for g, f, _ in p["authors"]),
                          subject=f"doi:{p['doi']}")
    W, H = letter
    cw = (W - 108 - 18) / 2
    TOP = 212
    first = [Frame(54, H - 54 - TOP, W - 108, TOP, id="top"),
             Frame(54, 54, cw, H - 108 - TOP - 6, id="c1"), Frame(54 + cw + 18, 54, cw, H - 108 - TOP - 6, id="c2")]
    later = [Frame(54, 54, cw, H - 108, id="l1"), Frame(54 + cw + 18, 54, cw, H - 108, id="l2")]
    doc.addPageTemplates([PageTemplate("first", first), PageTemplate("later", later)])
    names = ", ".join(f"{g} {f}<super>{a}</super>" for g, f, a in p["authors"][:-1])
    g, f, a = p["authors"][-1]
    names = (names + " and " if names else "") + f"{g} {f}<super>{a}</super>"
    used = sorted({a for _, _, a in p["authors"]})
    story = [
        Paragraph(f"{p['journal'].upper()} <b>{p['volume']}</b>, {p['pages']} ({p['year']})", S["head"]),
        Spacer(1, 6), Paragraph(p["title"], S["title"]), Paragraph(names, S["auth"]), Spacer(1, 4),
        *[Paragraph(f"<super>{a}</super>{AFFIL[a]}", S["aff"]) for a in used],
        Paragraph(f"(Received 3 March {p['year']}; published 12 June {p['year']})", S["date"]),
        Paragraph(p["abstract"], S["abs"]),
        Paragraph(f"DOI: {p['doi']}", S["doi"]),
        NextPageTemplate("later"), FrameBreak(),
        Paragraph("I. INTRODUCTION", S["sec"]), Paragraph(para(0), S["body"]), Paragraph(para(1), S["body"]),
        Paragraph(f"H = J {G('S')}<sub>i</sub> (S<sup>x</sup><sub>i</sub>S<sup>x</sup><sub>i+1</sub> + "
                  f"S<sup>y</sup><sub>i</sub>S<sup>y</sup><sub>i+1</sub> + {G('D')} "
                  f"S<sup>z</sup><sub>i</sub>S<sup>z</sup><sub>i+1</sub>)      (1)", S["eq"]),
        Paragraph(para(2), S["body"]), Paragraph("II. METHOD", S["sec"]), Paragraph(para(3), S["body"]),
        KeepTogether([figure(sum(map(ord, p["key"]))),
                      Paragraph("FIG. 1. Relaxation of the local magnetization (solid) compared with an "
                                "exponential decay (dashed), for the parameters of Sec. II.", S["cap"])]),
        Paragraph("III. RESULTS", S["sec"]),
        *[Paragraph(para(k), S["body"]) for k in (4, 5, 6, 1, 3, 5)],
        Paragraph("IV. CONCLUSIONS", S["sec"]), Paragraph(para(7), S["body"]),
        Paragraph("REFERENCES", S["sec"]),
        *[Paragraph(f"[{i}] {random.choice(['A. Example', 'B. Sample', 'C. Placeholder', 'D. Mock'])}, "
                    f"J. Illus. Phys. <b>{random.randint(1, 12)}</b>, {random.randint(10000, 99999)} "
                    f"({random.randint(2010, 2024)}).", S["ref"]) for i in range(1, 9)],
    ]
    doc.build(story)


def main():
    """Write the PDFs, identify them from the metadata above, add a note."""
    if DEMO.exists():
        raise SystemExit(f"{DEMO} exists; delete it first")
    (DEMO / "library_tools").mkdir(parents=True)
    for p in PAPERS:
        make_pdf(p, DEMO / "papers" / p["file"])
    tool = REPO / "library_tools" / "build_library.py"
    run = lambda: subprocess.run([sys.executable, str(tool), str(DEMO), "--offline", "--no-rename"],  # noqa: E731
                                 check=True, capture_output=True, text=True)
    run()  # records for the PDFs (not identified: the demo works offline)
    db_path = DEMO / "library_tools" / "library.json"
    db = json.loads(db_path.read_text())
    by_file = {r["files"][0]["folder"] + "/" + r["files"][0]["name"]: r for r in db["papers"]}
    for p in PAPERS:
        folder, _, name = p["file"].rpartition("/")
        rec = by_file[f"{folder}/{name}"]
        rec.update(state="ok", title=p["title"], year=p["year"], journal=p["journal"],
                   journal_abbr=p["abbr"], volume=p["volume"], pages=p["pages"], doi=p["doi"], arxiv="",
                   type="journal-article", published=True, abstract=p["abstract"].replace("<i>", "").replace("</i>", ""),
                   authors=[{"given": gv, "family": fm} for gv, fm, _ in p["authors"]],
                   tags=p["tags"], projects=p["projects"], reading_status=p["status"], starred=p["starred"],
                   locked=True, added="2026-12-01")
        if p["summary"]:
            rec["summary"], rec["summary_source"] = p["summary"], "manual"
        rec["key"] = p["key"]
    db_path.write_text(json.dumps(db, indent=2, ensure_ascii=False))
    subprocess.run([sys.executable, str(tool), str(DEMO), "--offline"], check=True, capture_output=True)
    db = json.loads(db_path.read_text())
    keys = {r["title"]: r["key"] for r in db["papers"]}
    sys.path.insert(0, str(REPO / "library_tools"))
    import build_library as b
    lib = b.Library(DEMO, DEMO / "library_tools")
    for p in PAPERS:
        assert keys[p["title"]] == p["key"], (keys[p["title"]], p["key"])
        if p["notes"]:
            lib.update(next(r["id"] for r in lib.records if r["key"] == p["key"]), {"notes": p["notes"]})
    print("demo library:", sorted(keys.values()))


if __name__ == "__main__":
    main()
