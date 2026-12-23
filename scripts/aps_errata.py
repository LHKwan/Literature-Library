"""Make ``library_tools/data/aps-errata.tsv``: which papers of the American Physical Society have an
erratum, read from the titles of its errata in Crossref (about ten requests, a minute or two).

Run it now and then from the repository: ``python scripts/aps_errata.py``. The app asks for newer
errata itself, so an old list only means a longer answer.
"""
import datetime
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "library_tools"))
from litlib.settings import ServiceBusyError  # noqa: E402
from litlib.updates import APS_FILE, APS_PREFIX, _ask, aps_rows  # noqa: E402


def ask(params, tries=15):
    """One request, again after a pause while Crossref is busy."""
    for n in range(tries):
        time.sleep(5 + 30 * min(n, 2))
        try:
            return _ask(params)
        except ServiceBusyError:
            print("Crossref is busy: waiting a little ...")
    sys.exit("Crossref stays busy: try again later. Nothing was written.")


def main():
    """Ask for all errata, page by page, and write the list."""
    today, items, cursor = datetime.date.today().isoformat(), [], "*"
    while True:
        page = ask({"query.title": "erratum", "filter": f"prefix:{APS_PREFIX[:-1]}", "rows": 1000,
                    "select": "DOI,title,published", "cursor": cursor})
        if not page.get("items"):
            break
        items += page["items"]
        print(f"{len(items)} of {page['total-results']}")
        cursor = page["next-cursor"]
    if len(items) < 9000:
        sys.exit("Too few: Crossref did not answer in full. Nothing was written.")
    rows = sorted(set(aps_rows(items)))
    APS_FILE.parent.mkdir(exist_ok=True)
    APS_FILE.write_text(f"# Errata of the American Physical Society, from Crossref's public metadata on {today}: "
                        "the paper, the erratum's DOI, its date\n"
                        + "".join("\t".join(row) + "\n" for row in rows), encoding="utf-8", newline="\n")
    print(f"{len(rows)} written to {APS_FILE}")


if __name__ == "__main__":
    main()
