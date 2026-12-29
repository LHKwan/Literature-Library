"""What was improved before round 18: searches beside a long task, papers from before arXiv."""
import threading
import time

import pytest

from litlib import metadata
from litlib.server import Jobs


def test_a_search_does_not_wait_for_a_long_task():
    jobs, go = Jobs(), threading.Event()
    long = jobs.enqueue("download", go.wait)
    after = jobs.enqueue("add", lambda: "added")
    quick = jobs.beside("find", lambda: "found")
    for _ in range(100):
        if jobs.jobs[quick]["state"] == "done":
            break
        time.sleep(0.01)
    assert jobs.jobs[quick]["result"] == "found" and jobs.jobs[after]["state"] == "waiting" and jobs.busy() == "download"
    go.set()
    for _ in range(100):
        if jobs.jobs[after]["state"] == "done":
            break
        time.sleep(0.01)
    assert jobs.jobs[long]["state"] == jobs.jobs[after]["state"] == "done" and not jobs.busy() and not jobs.calls


def test_a_paper_from_before_arxiv_is_not_searched_there(monkeypatch):
    monkeypatch.setattr(metadata, "arxiv_entries", lambda *a, **k: pytest.fail("searched"))
    assert metadata.arxiv_search({"title": "Theory of superconductivity", "authors": [{"given": "J.", "family": "Bardeen"}], "year": 1957, "doi": "10.1/a"}) is None
