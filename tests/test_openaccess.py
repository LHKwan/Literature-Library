"""Free PDFs of papers that are not on arXiv: where they are looked for, and what is not taken."""
import datetime
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import build_library as b
import pytest

from helpers import text_pdf
from litlib import citations, openaccess
from litlib.library import adding
from litlib.settings import NetworkError, ServiceBusyError, State

DOI = "10.1234/Abc.5"
TITLE = "Quantum dynamics of long spin chains"
CC = {"URL": "https://creativecommons.org/licenses/by/4.0/", "content-version": "vor", "start": {"date-time": "2020-01-01T00:00:00Z"}}
LINK = {"URL": "http://journal.org/5.pdf", "content-type": "application/pdf", "content-version": "vor"}


class Web:
    """Crossref's and Semantic Scholar's records of the paper, and websites: address -> content or error."""

    def __init__(self):
        self.crossref, self.semantic, self.pages, self.asked = {}, {}, {}, []

    def service(self, url, data=None, **_):
        found = self.semantic if data else self.crossref
        if isinstance(found, Exception):
            raise found
        return json.dumps([found] if data else {"message": {"items": [{"DOI": DOI.lower(), **found}]}})

    def get(self, url, **_):
        self.asked.append(url)
        found = self.pages.get(url)
        if isinstance(found, Exception):
            raise found
        return found


@pytest.fixture
def web(monkeypatch):
    fake = Web()
    monkeypatch.setattr(citations, "http_get", fake.service)
    monkeypatch.setattr(openaccess, "http_get", fake.get)
    return fake


@pytest.fixture
def pdf(tmp_path):
    """Bytes of a PDF with the given lines."""
    return lambda *lines: text_pdf(tmp_path / "made.pdf", [list(lines)]).read_bytes()


@pytest.fixture
def lib(library, monkeypatch):
    monkeypatch.setattr(adding, "free_pdf", openaccess.free_pdf)
    lib = b.Library(library, library / "library_tools")
    lib.records.append({**adding.new_record(link_only=True), "id": "a", "key": "Smith2020", "state": "ok", "title": TITLE, "doi": DOI,
                        "authors": [{"given": "Anna", "family": "Smith"}], "year": 2020, "published": True})
    return lib


def test_from_the_journal(lib, web, pdf):
    web.crossref = {"license": [CC], "link": [{**LINK, "URL": "http://journal.org/draft.pdf", "content-version": "am"}, LINK]}
    web.pages["https://journal.org/5.pdf"] = pdf(TITLE, "A. Smith", "doi:" + DOI)
    lib.get_free_pdf("a", "Spin chains")
    f = lib.find("a")["files"][0]
    assert f["folder"] == "Spin chains" and f["version"] == "published" and not lib.find("a")["link_only"]
    assert lib.pdf_path(f).read_bytes() == web.pages["https://journal.org/5.pdf"]
    assert web.asked == ["https://journal.org/5.pdf"], "the journal's version first, over https, and nothing else asked"
    lib2 = b.Library(lib.root, lib.tools)
    assert lib2.find("a")["files"][0]["sha1"] == f["sha1"], "saved"


def test_the_papers_page_says_where_its_pdf_is(lib, web, pdf):
    web.crossref = {"license": [CC]}
    web.pages["https://doi.org/" + DOI] = "<head><META content='https://journal.org/get?a=1&amp;b=2' name=\"citation_pdf_url\"/></head>"
    web.pages["https://journal.org/get?a=1&b=2"] = pdf(TITLE)
    lib.get_free_pdf("a")
    assert len(lib.find("a")["files"]) == 1


def test_no_licence_no_visit(lib, web):
    """The journal is not visited for a paper that nobody calls free."""
    web.crossref = {"license": [{**CC, "URL": "https://journal.org/licence"}, {**CC, "content-version": "tdm"}], "link": [LINK]}
    with pytest.raises(ValueError, match="No free PDF of this paper is known"):
        lib.get_free_pdf("a")
    assert not web.asked and not lib.find("a")["files"] and not list(lib.papers.rglob("*"))


def test_licence_that_starts_later():
    work = {"license": [CC]}
    assert not openaccess.is_open(work, datetime.date(2019, 12, 31)) and openaccess.is_open(work, datetime.date(2020, 1, 1))


def test_from_arxiv(lib, web, pdf):
    """Semantic Scholar knows an arXiv number that arXiv and Crossref do not link to the paper."""
    web.semantic = {"externalIds": {"ArXiv": "2001.00001"}, "openAccessPdf": {"url": ""}}
    web.pages["https://arxiv.org/pdf/2001.00001"] = pdf(TITLE, "arXiv:2001.00001v2 [quant-ph] 3 Jan 2020")
    lib.get_free_pdf("a")
    rec = lib.find("a")
    assert rec["arxiv"] == "2001.00001" and rec["files"][0]["version"] == "arxiv" and rec["files"][0]["arxiv_v"] == 2


def test_another_paper_is_not_taken(lib, web, pdf):
    web.semantic = {"openAccessPdf": {"url": "https://archive.edu/9.pdf"}}
    web.pages["https://archive.edu/9.pdf"] = pdf("Cooking with gas", "B. Jones")
    with pytest.raises(ValueError, match="free to read, but its PDF was not found"):
        lib.get_free_pdf("a")
    assert not lib.find("a")["files"] and not list(lib.papers.rglob("*.pdf"))


@pytest.mark.parametrize("answer", [b"<html>Are you a robot?</html>", NetworkError("journal.org: HTTP 403"), None])
def test_a_journal_that_lets_no_program_in(lib, web, answer):
    web.crossref, web.pages["https://journal.org/5.pdf"] = {"license": [CC], "link": [LINK]}, answer
    with pytest.raises(ValueError, match="free to read, but journal.org did not give its PDF.*DOI link"):
        lib.get_free_pdf("a")


def test_busy_service(lib, web):
    web.semantic = ServiceBusyError("api.semanticscholar.org")
    with pytest.raises(ValueError, match="so far: Semantic Scholar is busy"):
        lib.get_free_pdf("a")


def test_offline(lib, web):
    State.offline_requested = True
    web.crossref = NetworkError("offline")
    with pytest.raises(NetworkError, match="offline"):
        lib.get_free_pdf("a")


def test_no_doi(lib):
    lib.find("a")["doi"] = ""
    with pytest.raises(ValueError, match="no DOI"):
        lib.get_free_pdf("a")


def test_add_takes_the_free_pdf(library, fake_meta, scan, monkeypatch, pdf):
    fake_meta.papers["10.1234/abc"] = ("Smith", 2020, TITLE)
    data = pdf(TITLE)
    monkeypatch.setattr(adding, "free_pdf", lambda rec: (data, ""))
    lib = scan()
    lib.add("10.1234/abc", folder="proj", pdf=True)
    assert [f["folder"] for f in lib.records[0]["files"]] == ["proj"]


@pytest.mark.parametrize("url, https", [
    ("http://journal.org/a b.pdf?x=1#p", "https://journal.org/a%20b.pdf?x=1"), ("https://journal.org/a%20b", "https://journal.org/a%20b"),
    ("https://127.0.0.1/x", ""), ("http://localhost:8765/", ""), ("https://[::1]/x", ""), ("https://me@journal.org/", ""),
    ("file:///etc/passwd", ""), ("https://printer.local/", ""), ("", ""), (None, "")])
def test_only_websites(url, https):
    assert openaccess.web_address(url) == https


@pytest.mark.parametrize("title, text, same", [
    (TITLE, "QUANTUM DYNAMICS OF LONG SPIN CHAINS", True), (TITLE, "see 10.1234/abc.5", True), (TITLE, "", True),
    (TITLE, "A. Smith, Dynamics of long quantum chains", True), (TITLE, "B. Jones, Dynamics of long quantum chains", False),
    ("Anyons", "Smith: Anyons", True), ("Anyons", "Smith: Bosons", False)])
def test_whose_pdf_it_is(title, text, same):
    assert openaccess.shows({"title": title, "doi": DOI, "authors": [{"family": "Smith"}]}, text) == same


@pytest.fixture
def site():
    """A website that sends every visitor around by a page that sets a cookie, as nature.com does."""
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):  # noqa: N802
            known = "seen=1" in (self.headers.get("Cookie") or "")
            self.send_response(200 if known else 302)
            if not known:
                self.send_header("Set-Cookie", "seen=1; Path=/")
                self.send_header("Location", self.path)
            self.end_headers()
            self.wfile.write(b"here it is" if known else b"")

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}/5"
    srv.shutdown()


def test_cookies_are_kept_on_the_way(site, monkeypatch):
    with pytest.raises(NetworkError, match="not a website"):   # this computer is no place to be sent to
        openaccess._get(site)
    monkeypatch.setattr(openaccess, "web_address", lambda url: url)
    assert openaccess._get(site) == "here it is"
