"""Compare this checkout with an earlier version of the program: do both behave the same?

    python compare.py                       against origin/main
    python compare.py --old 1a2b3c4         against another commit or branch
    python compare.py --only use --seeds 40 --steps 200     longer random use
    python compare.py --ignore '"eprint": [^,]*, '          leave out an intended change

Three comparisons, each on temporary folders and without internet:

- ``functions``: the text functions, one by one, on odd inputs (``functions.py``);
- ``use``: random use over HTTP, with all answers, files and stored records (``random_use.py``);
- ``pages``: the page after every click of a tour (``pages.py``).

Prints the first differences and ends with status 1 if there are any. The logs stay in the
folder named at the end.
"""
from __future__ import annotations

import argparse
import difflib
import io
import os
import re
import subprocess
import sys
import tarfile
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from _shared import REPO

HERE = Path(__file__).resolve().parent


def unpack(version, folder):
    """Write ``library_tools`` as it was in ``version`` into ``folder``; returns its path."""
    done = subprocess.run(["git", "-C", str(REPO), "archive", version, "library_tools"], capture_output=True)
    if done.returncode:
        sys.exit(f"No version {version!r}: {done.stderr.decode().strip()}  (git fetch it first?)")
    with tarfile.open(fileobj=io.BytesIO(done.stdout)) as archive:
        archive.extractall(folder, filter="data")
    return Path(folder) / "library_tools"


def run(script, tools, out, *args):
    """Run one script on one version; returns what it printed, and whether it failed."""
    done = subprocess.run([sys.executable, str(HERE / script), str(tools), str(out), *map(str, args)],
                          env={**os.environ, "PYTHONHASHSEED": "0", "PYTHONIOENCODING": "utf-8"},
                          capture_output=True, text=True, encoding="utf-8", timeout=900)
    return (done.stdout + done.stderr[-1500:]).strip(), done.returncode != 0


def differences(old, new, ignore, limit):
    """The first differing lines of two logs, each cut to the part that differs.

    Parameters
    ----------
    old, new : Path
        The logs.
    ignore : list of str
        Regular expressions taken out of both before comparing.
    limit : int
        Most differences to return.

    Returns
    -------
    list of str
        Empty if the logs are the same.
    """
    texts = [path.read_text(encoding="utf-8") for path in (old, new)]
    for pattern in ignore:
        texts = [re.sub(pattern, "", text) for text in texts]
    if texts[0] == texts[1]:
        return []
    a, b = (text.split("\n") for text in texts)
    start = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    # a full diff of megabytes is slow: look at the lines around the first difference only
    found, matcher = [], difflib.SequenceMatcher(None, a[start:start + 400], b[start:start + 400], False)
    for what, i, i2, j, j2 in matcher.get_opcodes():
        if what != "equal" and len(found) < limit:
            x, y = "\n".join(a[start + i:start + i2]), "\n".join(b[start + j:start + j2])
            at = max(len(os.path.commonprefix([x, y])) - 100, 0)
            step = next((line for line in reversed(a[:start + i]) if line.startswith(("--- ", "#####"))), "")
            found.append(f"line {start + i + 1}  {step}\n    old: {x[at:at + 300]}\n    new: {y[at:at + 300]}")
    return found


def main():
    """Run the comparisons asked for; the exit status says whether anything differs."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--old", default="origin/main", help="commit or branch to compare with")
    parser.add_argument("--only", choices=["functions", "use", "pages"], action="append")
    parser.add_argument("--seeds", type=int, default=16, help="number of random users")
    parser.add_argument("--steps", type=int, default=120, help="steps of each random user")
    parser.add_argument("--ignore", action="append", default=[], help="regular expression to leave out")
    parser.add_argument("--show", type=int, default=3, help="differences to print for each log")
    options = parser.parse_args()
    out = Path(tempfile.mkdtemp(prefix="litlib-compare-"))
    tools = {"old": unpack(options.old, out / "version"), "new": REPO / "library_tools"}
    wanted = options.only or ["functions", "use", "pages"]
    jobs = []
    if "functions" in wanted:
        jobs.append(("functions", "functions.py", ()))
    if "pages" in wanted:
        jobs.append(("pages", "pages.py", ()))
    if "use" in wanted:
        jobs += [(f"use-{seed}", "random_use.py", (seed, options.steps)) for seed in range(1, options.seeds + 1)]
    with ThreadPoolExecutor(os.cpu_count() or 2) as pool:
        running = {(name, which): pool.submit(run, script, tools[which], out / f"{name}.{which}", *args)
                   for name, script, args in jobs for which in tools}
    bad = 0
    for name, _, _ in jobs:
        results = {which: running[name, which].result() for which in tools}
        if any(failed for _, failed in results.values()):
            bad += 1
            print(f"{name}: STOPPED", *(f"  {w}: {text}" for w, (text, failed) in results.items() if failed), sep="\n")
            continue
        found = differences(out / f"{name}.old", out / f"{name}.new", options.ignore, options.show)
        bad += bool(found)
        lines = (out / f"{name}.new").read_text(encoding="utf-8").count("\n") + 1
        print(f"{name}: {'DIFFERENT' if found else 'same'} ({lines} lines)", *found, sep="\n  ")
        if name == "pages":
            print("  new version:", results["new"][0])
    print(f"\n{len(jobs) - bad} of {len(jobs)} the same. Logs: {out}")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
