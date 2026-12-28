"""Finding papers without a number (title and author, ISBN), DOIs of DataCite, and books and
INSPIRE-only papers among new PDFs. The answers are cut from real ones or follow the services' documentation."""
import json
import urllib.parse

import pytest

from litlib import finding, metadata
from litlib.library import scanning
from litlib.settings import NetworkError, ServiceBusyError
from helpers import text_pdf

BOOK = {"DOI": "10.1007/978-3-642-32858-9", "type": "book", "title": ["Topological Insulators"], "publisher": "Springer Berlin Heidelberg",
        "subtitle": ["Dirac Equation in Condensed Matters"], "ISBN": ["9783642328572", "9783642328589"],
        "author": [{"given": "Shun-Qing", "family": "Shen"}], "published-print": {"date-parts": [[2012]]}}
WEYL = {"DOI": "10.1103/physrevb.86.054504", "type": "journal-article", "title": ["Weyl superconductors"], "volume": "86",
        "author": [{"given": "Tobias", "family": "Meng"}, {"given": "Leon", "family": "Balents"}], "issue": "5",
        "container-title": ["Physical Review B"], "article-number": "054504", "published-print": {"date-parts": [[2012, 8]]}}
ERRATUM = {**WEYL, "DOI": "10.1103/physrevb.96.019901", "title": ["Erratum: Weyl superconductors [Phys. Rev. B 86, 054504 (2012)]"]}
MALDACENA = {"titles": [{"title": "The Large $N$ limit of superconformal field theories and supergravity"}],
             "authors": [{"full_name": "Maldacena, Juan Martin"}], "document_type": ["article"], "dois": [{"value": "10.4310/ATMP.1998.v2.n2.a1"}],
             "publication_info": [{"journal_title": "Adv.Theor.Math.Phys.", "journal_volume": "2", "page_start": "231", "page_end": "252", "year": 1998},
                                  {"journal_title": "Int.J.Theor.Phys.", "journal_volume": "38", "year": 1999}],
             "arxiv_eprints": [{"value": "hep-th/9711200"}], "earliest_date": "1997-11-27"}
THESIS = {"titles": [{"title": "Anyons in an exactly solved lattice"}], "authors": [{"full_name": "Doe, Jane"}],
          "document_type": ["thesis"], "thesis_info": {"degree_type": "master", "institutions": [{"name": "Caltech"}], "date": "2006-05"}}


@pytest.fixture
def web(monkeypatch):
    """Answers by host; an exception is raised instead."""
    class Web(dict):
        asked = []
    web = Web({"api.crossref.org": {"message": {"items": []}}, "inspirehep.net": {"hits": {"hits": []}},
               "openlibrary.org": {}, "export.arxiv.org": "<feed xmlns='http://www.w3.org/2005/Atom'/>"})
    web.asked = []

    def get(url, **options):
        host = urllib.parse.urlparse(url).netloc
        web.asked.append(urllib.parse.unquote_plus(url))
        out = web.get(host)
        if isinstance(out, Exception):
            raise out
        return out if out is None or isinstance(out, str) else json.dumps(out)
    monkeypatch.setattr(finding, "http_get", get)
    monkeypatch.setattr(metadata, "http_get", get)
    return web


def test_isbn():
    assert finding.isbn_of("978-3-642-32858-9") == "9783642328589"
    assert finding.isbn_of("ISBN 0-521-63503-9") == "0521635039"
    assert finding.isbn_of("0-8044-2957-X") == "080442957X"
    assert not finding.isbn_of("978-3-642-32858-8"), "a mistyped one"
    assert not finding.isbn_of("Phone 9783642328589", marked=True) and finding.isbn_of("ISBN (eBook): 978-3-642-32858-9", marked=True)
    assert finding.isbn13("0521635039") == "9780521635035" and finding.isbn13("9783642328589") == "9783642328589"


def test_a_title_with_an_author(web):
    web["api.crossref.org"] = {"message": {"items": [ERRATUM, WEYL, BOOK]}}
    web["inspirehep.net"] = {"hits": {"hits": [{"metadata": THESIS}]}}
    hits = finding.find_papers("Weyl superconductors Meng")
    assert [h["doi"] for h in hits] == ["10.1103/PhysRevB.86.054504"], "neither the erratum nor what does not fit"
    assert finding.find_papers("Erratum Weyl superconductors")[0]["doi"].endswith("96.019901")
    hit = finding.find_papers("anyons lattice Doe")[0]
    assert (hit["type"], hit["degree"], hit["institution"], hit["year"]) == ("dissertation", "master", "Caltech", 2006)
    assert finding.find_papers("the of") == []


def test_one_paper_of_two_services_is_one_hit(web):
    web["inspirehep.net"] = {"hits": {"hits": [{"metadata": MALDACENA}]}}
    web["api.crossref.org"] = {"message": {"items": [{**WEYL, "DOI": "10.4310/atmp.1998.v2.n2.a1", "title": ["The large N limit of superconformal field theories and supergravity"],
                                                      "author": [{"given": "Juan", "family": "Maldacena"}]}]}}
    hits = finding.find_papers("large N limit of superconformal field theories Maldacena")
    assert len(hits) == 1
    rec = finding.from_inspire(MALDACENA)
    assert (rec["journal"], rec["volume"], rec["pages"], rec["year"], rec["arxiv"]) == ("Adv. Theor. Math. Phys.", "2", "231-252", 1998, "hep-th/9711200")


def test_a_service_that_does_not_answer(web):
    web["api.crossref.org"] = ServiceBusyError("api.crossref.org")
    web["inspirehep.net"] = {"hits": {"hits": [{"metadata": MALDACENA}]}}
    assert len(finding.find_papers("large N limit superconformal")) == 1
    web["inspirehep.net"] = web["export.arxiv.org"] = NetworkError("inspirehep.net: no route")
    with pytest.raises(NetworkError):
        finding.find_papers("large N limit superconformal")


def test_a_book_by_isbn(web):
    web["api.crossref.org"] = {"message": {"items": [BOOK]}}
    book = finding.find_papers("978-3-642-32858-9")[0]
    assert book["title"] == "Topological Insulators: Dirac Equation in Condensed Matters" and book["isbn"] == "9783642328589"
    web["api.crossref.org"] = {"message": {"items": []}}
    web["openlibrary.org"] = {"ISBN:0521635039": {"title": "Quantum computation and quantum information", "authors": [{"name": "Michael A. Nielsen"}, {"name": "Isaac L. Chuang"}],
                                                  "publishers": [{"name": "Cambridge University Press"}], "publish_date": "December 2000"}}
    book = finding.find_papers("0-521-63503-9")[0]
    assert (book["authors"][0]["family"], book["year"], book["publisher"], book["doi"]) == ("Nielsen", 2000, "Cambridge University Press", "")
    assert any("filter=isbn:9780521635035" in url for url in web.asked[-4:])
    assert finding.find_papers("978-3-642-32858-9") == []


def test_a_doi_of_datacite(web):
    web["api.crossref.org"] = None   # 404
    web["api.datacite.org"] = {"data": {"attributes": {
        "doi": "10.5281/zenodo.1", "titles": [{"title": "Data for: spin chains"}], "publisher": "Zenodo", "publicationYear": 2023, "version": "v1.2",
        "creators": [{"name": "Doe, Jane", "givenName": "Jane", "familyName": "Doe"}, {"name": "Some Lab", "nameType": "Organizational"}],
        "types": {"resourceTypeGeneral": "Dataset"}, "url": "https://zenodo.org/record/1"}}}
    meta = metadata.fetch_metadata({"doi": "10.5281/zenodo.1", "arxiv": "", "doi_trusted": True}, {})
    assert (meta["type"], meta["publisher"], meta["version"], meta["published"]) == ("dataset", "Zenodo", "v1.2", True)
    assert [a["family"] for a in meta["authors"]] == ["Doe", "Some Lab"]
    web["api.datacite.org"]["data"]["attributes"].update(types={"resourceTypeGeneral": "Text", "resourceType": "Master's thesis"}, publisher={"name": "ETH Zurich"})
    meta = metadata.fetch_metadata({"doi": "10.5281/zenodo.1", "arxiv": "", "doi_trusted": True}, {})
    assert (meta["type"], meta["degree"], meta["institution"]) == ("dissertation", "master", "ETH Zurich")
    web["api.datacite.org"]["data"]["attributes"].update(publisher="Zenodo")
    web["api.datacite.org"]["data"]["attributes"]["creators"][0]["affiliation"] = [{"name": "HKU"}]
    assert metadata.datacite_work("10.5281/zenodo.1")["institution"] == "HKU"
    web["api.datacite.org"] = {"errors": []}
    assert metadata.fetch_metadata({"doi": "10.5281/zenodo.1", "arxiv": "", "doi_trusted": True}, {}) is None


def test_a_book_among_new_pdfs(library, fake_meta, scan, web, monkeypatch):
    monkeypatch.setattr(scanning, "identify_more", finding.identify_more)
    web["api.crossref.org"] = {"message": {"items": [BOOK]}}
    filler = ["Some words of the opening pages, long enough to be read as text of the book itself."] * 3
    fake_meta.papers["10.1007/978-3-642-32858-9"] = ("Shen", 2012, "Topological Insulators")
    text_pdf(library / "papers" / "scan0001.pdf", [["Topological Insulators", *filler], ["ISBN 978-3-642-32858-9"], *[["x"]] * 60])
    # the ISBN of the volume a paper is in, and a book that names another one
    text_pdf(library / "papers" / "short.pdf", [["A paper in a volume", *filler], ["ISBN 978-3-642-32858-9"]])
    text_pdf(library / "papers" / "other.pdf", [["Quite another book", *filler], ["ISBN 978-3-642-32858-9"], *[["x"]] * 60])
    lib = scan()
    assert sorted(r.get("key") or r["state"] for r in lib.records) == ["Shen2012", "unidentified", "unidentified"]


def test_a_paper_that_only_inspire_knows(library, fake_meta, scan, web, monkeypatch):
    monkeypatch.setattr(scanning, "identify_more", finding.identify_more)
    monkeypatch.setattr(scanning, "find_ids", lambda name, info: {"arxiv": "", "doi": "", "doi_trusted": True, "version": "unknown",
                                                                  "titles": ["Anyons in an exactly solved lattice"]})
    web["inspirehep.net"] = {"hits": {"hits": [{"metadata": THESIS}]}}
    filler = ["Some words of the opening pages, long enough to be read as text of the thesis itself."] * 3
    text_pdf(library / "papers" / "a.pdf", [["Anyons in an exactly solved lattice", "Jane Doe", *filler]])
    text_pdf(library / "papers" / "b.pdf", [["Anyons in an exactly solved lattice", "Somebody Else", *filler]])
    lib = scan()
    assert sorted(r.get("key") or r["state"] for r in lib.records) == ["Doe2006", "unidentified"]
    rec = next(r for r in lib.records if r.get("key"))
    assert "@mastersthesis{Doe2006" in lib.bibtex(rec) and "school = {Caltech}" in lib.bibtex(rec)
