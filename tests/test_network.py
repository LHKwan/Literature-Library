"""Busy services: one "too many requests" answer must not switch the whole scan offline.

Found by the simulated test users: arXiv answered HTTP 429 once during the first scan, the app
went offline for the rest of it, and 16 of 18 papers stayed unidentified.
"""
import io
import urllib.error

import pytest

import build_library as b
from helpers import blank_pdf
from litlib import metadata
from litlib.settings import NetworkError, ServiceBusyError


class FakeUrlopen:
    """``urlopen`` that answers with the given HTTP codes in turn, then with ``body``."""

    def __init__(self, codes, body=b"<ok/>", retry_after=None):
        self.codes, self.body, self.retry_after, self.calls = list(codes), body, retry_after, 0

    def __call__(self, request, timeout=None):
        self.calls += 1
        if self.codes:
            code = self.codes.pop(0)
            headers = {"Retry-After": self.retry_after} if self.retry_after else {}
            raise urllib.error.HTTPError(request.full_url, code, "busy", headers, io.BytesIO())
        response = io.BytesIO(self.body)
        response.geturl = lambda: request.full_url
        response.__enter__ = lambda *a: response
        return response


@pytest.fixture
def net(monkeypatch):
    """Patch the network and the clock's sleep; returns (install, sleeps)."""
    sleeps = []
    monkeypatch.setattr(metadata.time, "sleep", lambda s: sleeps.append(s))
    monkeypatch.setattr(metadata, "_busy_until", {})
    monkeypatch.setattr(metadata, "_last_call", {})
    monkeypatch.setattr(metadata, "_refusals", {})

    def install(fake):
        monkeypatch.setattr(metadata.urllib.request, "urlopen", fake)
        return fake
    return install, sleeps


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_429_then_success_waits_and_returns(net):
    install, sleeps = net
    fake = FakeUrlopen([429, 429])
    install(lambda r, timeout=None: fake(r, timeout) if fake.codes else _respond(r))
    assert metadata.http_get("https://export.arxiv.org/api/query?x") == "<ok/>"
    assert sleeps[:2] == list(metadata.BUSY_WAITS[:2])


def _respond(request):
    r = _Resp(b"<ok/>")
    r.geturl = lambda: request.full_url
    return r


def test_retry_after_is_followed(net):
    install, sleeps = net
    fake = FakeUrlopen([429], retry_after="7")
    install(lambda r, timeout=None: fake(r, timeout) if fake.codes else _respond(r))
    metadata.http_get("https://export.arxiv.org/api/query?x")
    assert sleeps[0] == 7


def test_always_busy_raises_busy_not_offline(net):
    install, _ = net
    fake = install(FakeUrlopen([429] * 20))
    with pytest.raises(ServiceBusyError) as err:
        metadata.http_get("https://export.arxiv.org/api/query?x")
    assert isinstance(err.value, NetworkError)
    assert "busy" in str(err.value)
    assert fake.calls == len(metadata.BUSY_WAITS) + 1
    assert not b.State.offline
    # the host is then left alone for a while: no new request
    with pytest.raises(ServiceBusyError):
        metadata.http_get("https://export.arxiv.org/api/query?y")
    assert fake.calls == len(metadata.BUSY_WAITS) + 1


def test_server_errors_still_give_up(net):
    install, _ = net
    fake = install(FakeUrlopen([500] * 20))
    with pytest.raises(NetworkError) as err:
        metadata.http_get("https://api.crossref.org/works/x")
    assert not isinstance(err.value, ServiceBusyError)
    assert fake.calls == 3


def test_scan_goes_on_when_one_paper_meets_a_busy_service(library, fake_meta, scan, monkeypatch):
    fake_meta.papers.update({"10.1/a": ("Smith", 2020, "Spin chains"),
                             "10.1/b": ("Jones", 2019, "Lindblad dynamics")})
    real = fake_meta.fetch

    def fetch(ids, info):
        if ids.get("doi") == "10.1/a":
            raise ServiceBusyError("export.arxiv.org")
        return real(ids, info)
    for name in ("litlib.library.scanning",):
        monkeypatch.setattr(name + ".fetch_metadata", fetch)
    blank_pdf(library / "papers" / "a.pdf", "10.1/a")
    blank_pdf(library / "papers" / "b.pdf", "10.1/b")
    lib = scan()
    states = {r.get("doi"): r["state"] for r in lib.records}
    assert states["10.1/b"] == "ok", "the next paper was still looked up"
    assert not b.State.offline


def _download(request, body, length):
    r = _respond(request)
    r.__init__(body)
    r.headers = {"Content-Length": str(length)}
    r.geturl = lambda: request.full_url
    return r


def test_large_download_says_how_far_it_is(net, monkeypatch):
    install, _ = net
    said, steps = [], []
    monkeypatch.setattr(metadata, "say", said.append)
    monkeypatch.setattr(metadata, "progress", lambda *a: steps.append(a))
    body = b"%PDF" + b"x" * 24_999_996
    install(lambda r, timeout=None: _download(r, body, len(body)))
    assert metadata.http_get("https://arxiv.org/pdf/2004.09812", binary=True) == body
    assert "25 MB" in said[0] and "few minutes" in said[0]
    assert (12, 25, "MB downloaded") in steps and steps[-1] == (0, 0, "")
    said.clear()
    install(lambda r, timeout=None: _download(r, b"%PDF small", 10))
    metadata.http_get("https://arxiv.org/pdf/2004.09812", binary=True)
    assert not said, "nothing to say about an ordinary PDF"


def test_download_cut_off_is_tried_again(net):
    install, _ = net
    answers = [(b"%PDF ha", 10), (b"%PDF whole", 10)]
    install(lambda r, timeout=None: _download(r, *answers.pop(0)))
    assert metadata.http_get("https://arxiv.org/pdf/2004.09812", binary=True) == b"%PDF whole"
    with pytest.raises(NetworkError, match="larger than"):
        answers.append((b"x" * 3_000_000, 3_000_000))
        metadata.http_get("https://arxiv.org/pdf/2004.09812", binary=True, max_bytes=2_000_000)


def test_a_question_that_does_not_wait_asks_a_busy_service_again_soon(net):
    install, sleeps = net
    fake = FakeUrlopen([429, 429])
    install(lambda r, timeout=None: fake(r, timeout) if fake.codes else _respond(r))
    assert metadata.http_get("https://api.crossref.org/works/x", patient=False) == "<ok/>"
    fake = install(FakeUrlopen([429] * 20))
    with pytest.raises(ServiceBusyError):
        metadata.http_get("https://api.crossref.org/works/x", patient=False)
    assert fake.calls == metadata.HASTY_WAITS + 1 and max(sleeps) < 5
