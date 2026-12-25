"""Make ``library_tools/data/author-names.txt``: which words are given names, and which begin a
surname of two words ("García Ripoll", "Das Sarma").

Counted in INSPIRE's list of authors (https://inspirehep.net, open data, CC0), whose names have
surname and given names apart. Only words that many people share are kept, no person's name.

Run from the repository: ``python scripts/author_names.py NAMES.txt``. The names are fetched into
that file first (about an hour), unless it exists.
"""
import collections
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "library_tools"))
from litlib.nametable import NAMES_FILE  # noqa: E402
from litlib.settings import NAME_PARTICLES  # noqa: E402
from litlib.text import ascii_fold  # noqa: E402

FIRST, LAST, STEP = 980_000, 3_200_000, 8_000   # INSPIRE's numbers of authors


def ask(low, high, page):
    """One page of the authors with these numbers."""
    query = urllib.parse.urlencode({"q": f"control_number:[{low} TO {high}]", "size": 1000, "page": page,
                                    "fields": "name.value"})
    for wait in (5, 20, 60, 120, None):
        try:
            with urllib.request.urlopen(f"https://inspirehep.net/api/authors?{query}", timeout=90) as answer:
                return json.load(answer)["hits"]
        except (OSError, ValueError):
            if wait is None:
                raise
            time.sleep(wait)


def fetch(path):
    """Write all authors' names into a file, one a line."""
    with open(path, "w", encoding="utf-8") as out:
        for low in range(FIRST, LAST, STEP):
            page = 1
            while True:
                hits = ask(low, low + STEP - 1, page)
                for author in hits["hits"]:
                    out.write(" ".join(author["metadata"]["name"]["value"].split()) + "\n")
                if page * 1000 >= hits["total"]:
                    break
                page += 1
                time.sleep(0.4)
            print(f"{low} of {LAST}", flush=True)


def count(lines):
    """The words of each kind (see :mod:`litlib.nametable`), from names such as "Das Sarma, Sankar"."""
    given, surname, begins, middle = (collections.Counter() for _ in range(4))
    for line in set(lines):
        parts = [ascii_fold(p).lower().replace(".", " ").split() for p in line.split(",")]
        if len(parts) != 2 or not all(parts):   # no given names, or "Jr."
            continue
        family, names = parts
        surname[family[0]] += 1
        given[names[0]] += 1
        if len(family) > 1:
            begins[family[0]] += 1
        if len(names) > 1 and names[-2] not in NAME_PARTICLES:   # not "Rodríguez, J. de la Cruz"
            middle[names[-1]] += 1
    words = [w for w in given.keys() | begins.keys() if len(w) > 2 and w.isalpha() and w not in NAME_PARTICLES]
    sure = {w for w in words if begins[w] >= 5 and begins[w] > 5 * middle[w]}
    return {"given": {w for w in words if given[w] >= 5 and given[w] > 10 * surname[w]},
            "surname": sure,
            "often surname": {w for w in words if begins[w] >= 5 and begins[w] > 1.5 * middle[w]} - sure}


def main():
    """Fetch the names if need be, count, and write the table."""
    path = Path(sys.argv[1])
    if not path.exists():
        fetch(path)
    table = count(path.read_text(encoding="utf-8").splitlines())
    NAMES_FILE.write_text("# Made by scripts/author_names.py from INSPIRE's list of authors (CC0): see litlib/nametable.py\n"
                          + "".join(f"{kind}: {' '.join(sorted(words))}\n" for kind, words in table.items()),
                          encoding="utf-8", newline="\n")
    print({kind: len(words) for kind, words in table.items()}, "written to", NAMES_FILE)


if __name__ == "__main__":
    main()
