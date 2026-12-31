"""The library that the screenshots show: examples/demo with everything filled in that the app would fetch.

All of it is invented, like the demo itself: papers, people and journals. DOIs use 10.5555, the prefix
Crossref reserves for examples, and arXiv numbers have a month that does not exist.
"""
from __future__ import annotations

import datetime as dt
import json
import random

COLOURS = {"spin-dynamics": "#2b5f8e", "to-learn": "#b45309", "tensor-networks": "#7c3aed", "cold-atoms": "#0f8a8a",
           "topological-order": "#c0265f", "open-systems": "#2f8f46", "integrability": "#a08a00", "random-matrices": "#dc2626"}
NAMES = ["Arden", "Birch", "Corwin", "Dale", "Ember", "Finch", "Garrow", "Hale", "Ives", "Juno", "Keller", "Lorne",
         "Marsh", "Nolan", "Orrin", "Perry", "Quill", "Rowan", "Sorrel", "Thorne", "Umber", "Vance", "Wilder"]
SUMMARIES = {"Example2024b": "Shows that a discrete phase space with four points per spin gives errors three times smaller than the continuous one.",
             "Mock2022": "Introduces Wigner functions on discrete phase spaces of dimension $N$, with three worked examples.",
             "Instance2021": "Solves a spin in a bath of oscillators at weak coupling and shows where the Markov approximation fails."}
PER_PROJECT = 17   # papers without a PDF, cited by each other, for the map
WISH = {"categories": ["quant-ph", "cond-mat.str-el"], "words": ["spin liquid", "tensor network"], "authors": ["Ada Example"]}
FOUND = [("Tensor networks for a made-up spin liquid", "B. Sample, C. Placeholder", "cond-mat.str-el", ["spin liquid", "tensor network"],
          "We introduce a tensor-network ansatz with bond dimension $\\chi$ for a gapless spin liquid and show that the energy "
          "per site converges as $e(\\chi) = e_\\infty + a\\,\\chi^{-\\kappa}$ on cylinders of circumference $L \\leq 12$."),
         ("Slow relaxation in an invented spin ladder", "A. Example, D. Mock", "quant-ph", ["Ada Example"],
          "Two coupled chains relax with a diffusion constant $D(J_\\perp)$ that vanishes as $J_\\perp^2$ for weak coupling."),
         ("Contracting example networks faster", "E. Dummy et al.", "quant-ph", ["tensor network"],
          "An order of contraction that lowers the cost from $O(\\chi^6)$ to $O(\\chi^5)$ on the square lattice.")]


def fill(root):
    """Fill in a copy of the demo library.

    Parameters
    ----------
    root : pathlib.Path
        The copy; its ``library.json``, note and cache are changed.
    """
    rng = random.Random(4)
    path = root / "library_tools" / "library.json"
    cache = root / "library_tools" / "cache"
    (cache / "references").mkdir(parents=True, exist_ok=True)
    db = json.loads(path.read_text(encoding="utf-8"))
    demo = {r["key"]: r for r in db["papers"]}
    today = dt.date.today().isoformat()

    # what the monthly checks can find
    for rec in demo.values():
        rec.update(notices_for=rec["doi"].lower(), notices_on=today)
    demo["Example2024b"]["notices"] = [{"type": "erratum", "doi": "10.5555/exlett.2024.E118", "date": "2025-02-01"}]
    demo["Instance2021"]["notices"] = [{"type": "retraction", "doi": "10.5555/jip.2022.R12004", "date": "2022-05-01"}]
    for key, number, latest in (("Placeholder2023", "2300.00123", 1), ("Mock2022", "2200.00456", 3)):
        demo[key].update(arxiv=number, arxiv_latest=latest, versions_checked=today)
        demo[key]["files"][0].update(version="arxiv", arxiv_v=1)
    for key, text in SUMMARIES.items():
        demo[key].update(summary=text, summary_source="manual")
    note = root / "notes" / "Example2024.md"
    note.write_text(note.read_text(encoding="utf-8").rstrip() + "\n- Same sampling as in [[Placeholder2023]].\n", encoding="utf-8")

    # papers for the map: each cites earlier ones, mostly of its own project
    groups = {}
    for topic in COLOURS:
        years = sorted(rng.choices(range(1988, 2020), k=PER_PROJECT))
        groups[topic] = [{**demo["Dummy2025"], "id": f"{rng.getrandbits(32):08x}", "key": "", "files": [], "link_only": True, "starred": False,
                          "title": f"{topic.replace('-', ' ').capitalize()}: invented paper {n + 1}", "year": year, "projects": [topic],
                          "authors": [{"given": "A.", "family": rng.choice(NAMES)}], "tags": [topic], "reading_status": "",
                          "abstract": "", "summary": "", "summary_source": "", "volume": str(year - 1980), "pages": f"{rng.randrange(1000, 9999)}",
                          "doi": f"10.5555/{topic}.{n + 1}", "added": "2026-11-20"} for n, year in enumerate(years)]
    for rec in demo.values():
        groups[(rec["projects"] or [rec["files"][0]["folder"]])[0]].append(rec)
    everyone = [r for group in groups.values() for r in group]
    keys = set(demo)
    for rec in everyone:
        base, letters = f"{rec['authors'][0]['family']}{rec['year']}", iter(["", *"bcdefghijk"])
        rec["key"] = rec["key"] or next(k for k in (base + c for c in letters) if k not in keys)
        keys.add(rec["key"])
    for topic, group in groups.items():
        classics = [{"doi": f"10.5555/classic.{topic}.{n}", "title": f"{topic.replace('-', ' ').capitalize()}: an invented classic",
                     "author": rng.choice(NAMES), "year": str(1950 + rng.randrange(30))} for n in range(1)]
        for rec in group:
            earlier = [r for r in group if r["year"] < rec["year"]]
            others = [r for r in everyone if r["year"] < rec["year"] and r not in group]
            cites = {r["doi"].lower() for r in earlier[:3] + rng.sample(earlier, min(3, len(earlier)))}
            if others and rng.random() < .35:
                cites.add(rng.choice(others)["doi"].lower())
            refs = [{"doi": d} for d in sorted(cites)] + [c for c in classics if rng.random() < .7]
            (cache / "references" / f"{rec['id']}.json").write_text(json.dumps(
                {"doi": rec["doi"].lower(), "arxiv": rec["arxiv"], "asked": today, "sure": True, "united": True, "refs": refs}), encoding="utf-8")
    db["papers"] = everyone
    db["title"] = "My library"
    db["colors"] = {f"project:{name}": colour for name, colour in COLOURS.items()}

    # what the daily look at arXiv can find
    db["arxiv_watch"] = {"on": True, **WISH}
    papers = {f"2600.0000{n}": {"title": title, "authors": who, "authors_full": who, "abstract": text, "category": category,
                                "submitted": (dt.date.today() - dt.timedelta(days=n)).isoformat(), "why": why}
              for n, (title, who, category, why, text) in enumerate(FOUND, 1)}
    (cache / "arxiv-watch.json").write_text(json.dumps({"asked": today, "for": WISH, "more": False, "papers": papers}), encoding="utf-8")
    path.write_text(json.dumps(db, ensure_ascii=False), encoding="utf-8")
