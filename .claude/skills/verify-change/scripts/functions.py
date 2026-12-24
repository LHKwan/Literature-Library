"""Call the program's text functions on many odd inputs and write down every result.

    python functions.py LIBRARY_TOOLS OUT

``compare.py`` runs this for two versions. To check another function, add a line to `calls`:
it must exist in both versions and depend on nothing but its arguments.
"""
from __future__ import annotations

import json
import os
import random
import re
import sys
import tempfile
from itertools import product
from pathlib import Path

import _services
from _shared import TESTS

GIVEN = ["", "S.", "S", "Das", "S. Das", "Sankar Das", "das", "J.", "J. I.", "A Yu", "A. Yu.", "Yu",
         "Steven R", "AJ", "Jean-Pierre", "J-P", "J.-P.", "José", "Juan Ignacio", "{LIGO", "A.Yu.",
         " S.  Das ", "Sarma"]
FAMILY = ["", "Sarma", "Das Sarma", "SARMA", "Ignacio Cirac", "García Ripoll", "A J Daley", "A Yu Kitaev",
          "José María Luis", "Collaboration}", "{LIGO Collaboration}", "LIGO Scientific Collaboration",
          "van der Waals", "Ignacio", "O'Brien", "Schollwöck", "Yu", "A", "WAKEFIELD", "Sarma, S."]
PIECES = ["$", "$$", "\\$", "x_1", "$T_c$", "$$a^2$$", " : ", " ,", "é", "ö", "α", "–", "—", "&", "%", "#",
          "{", "}", "\\", "_", "^", "La$_2$CuO$_4$", "<sub>2</sub>", "<mml:mi>k</mml:mi>", "Quantum", "the",
          " ", "\n", "$\\alpha$", "\\alpha", '"', "~", "10%", "$5", "ß", "Ł", "\u2009", "\ufb01", "'"]
TYPES = ["book", "book-chapter", "dissertation", "proceedings-article", "journal-article"]


def changed(record, rnd):
    """A Crossref record with fields missing or replaced."""
    record = {k: v for k, v in record.items() if rnd.random() > .2}
    if rnd.random() < .5:
        record["type"] = rnd.choice(TYPES)
    if rnd.random() < .4:
        record["editor"] = rnd.choice([[{"given": "A", "family": "Bé"}, {"name": "Group"}], [{}]])
    if rnd.random() < .3 and record.get("author"):
        record["author"] = record["author"] + [{"name": "CMS Collaboration"}, {"given": "Only"}]
    return record


def calls():
    """Yield (name, function, arguments) for everything to compare."""
    from litlib import bibtex, cleanup, metadata, names, supplements, text
    from litlib.library import attaching
    rnd = random.Random(5)
    for given, family in product(GIVEN, FAMILY):
        yield "tidy_name", names.tidy_name, ({"given": given, "family": family},)
    for one, two in product(GIVEN, GIVEN):
        yield "fuller_given", names.fuller_given, (one, two)
    for _ in range(4000):
        title = "".join(rnd.choice(PIECES) for _ in range(rnd.randrange(1, 9)))
        yield "to_latex", bibtex.to_latex, (title,)
        yield "tidy_title", cleanup.tidy_title, (title,)
        yield "latex_to_plain", text.latex_to_plain, (title,)
    texts = [" ".join(rnd.choice(_services.WORDS + ["Supplementary Material for", "Erratum:", "$T_c$", "é"])
                      for _ in range(rnd.choice([1, 3, 6, 10, 60]))) for _ in range(800)]
    for one in texts:
        two = rnd.choice([one, one.replace("spin", "spins"), rnd.choice(texts)])
        yield "title_in_text", text.title_in_text, (one, two)
        yield "title_fit", supplements.title_fit, (one, two)
        yield "looks_like_supplement", supplements.looks_like_supplement, (one, "a_SI.pdf", two)
        yield "same_text", attaching.same_text, (one, two)
    real = json.loads((TESTS / "data" / "problem_papers.json").read_text(encoding="utf-8"))["crossref"]
    for record in real.values():
        for i in range(60):
            yield "from_crossref", metadata.from_crossref, (changed(record, rnd) if i else record,)


def main(tools, out):
    """Write one line for each call; an exception is a result like any other."""
    os.environ["LITLIB_CONFIG_DIR"] = tempfile.mkdtemp()
    sys.path.insert(0, str(Path(tools).resolve()))
    lines = []
    for name, func, args in calls():
        try:
            result = func(*args)
        except Exception as err:
            result = f"{type(err).__name__}: {err}"
        lines.append(re.sub(r" at 0x[0-9a-f]+", "", f"{name} {args!r:.300} -> {result!r}"))
    Path(out).write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
