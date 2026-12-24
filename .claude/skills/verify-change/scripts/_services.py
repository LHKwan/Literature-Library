"""Made-up papers, and stand-ins for Crossref, arXiv and DataCite that answer about them.

Everything follows from a seed, so two versions of the program get the same answers.
"""
from __future__ import annotations

import hashlib
import json
import random
import re
import tempfile
import urllib.parse
from pathlib import Path

from _shared import TESTS
from helpers import text_pdf

WORDS = ("spin lattice gauge vortex magnon phonon photon cavity qubit tensor network entropy quench "
         "disorder localization transport topology boson fermion soliton plasma kinetic diffusion "
         "chaos scattering resonance").split()
AUTHORS = [("S. Das", "Sarma"), ("J.", "Ignacio Cirac"), ("", "A J Daley"), ("A Yu", "Kitaev"),
           ("Steven R", "White"), ("AJ", "Wakefield"), ("Jean-Pierre", "García Ripoll"),
           ("", "LIGO Scientific Collaboration"), ("Chia-Min", "O'Brien"), ("U", "Schollwöck")]
DOI_FORMS = ["10.1103/PhysRevB.%d.%d", "10.22331/q-%d-%d", "10.1038/s%d-%d",
             "10.21468/SciPostPhys.%d.%d", "10.1063/1.%d%d", "10.1007/%d-%d"]
FEED = ('<?xml version="1.0" encoding="UTF-8"?><feed xmlns="http://www.w3.org/2005/Atom" '
        'xmlns:arxiv="http://arxiv.org/schemas/atom">%s</feed>')
ENTRY = ("<entry><id>http://arxiv.org/abs/%sv%d</id><title>%s</title><summary>We study %s.</summary>"
         "<published>%d-01-01T00:00:00Z</published>%s%s"
         '<arxiv:primary_category term="quant-ph"/></entry>')
DATACITE = {"data": {"attributes": {
    "titles": [{"title": "A data set"}], "publisher": "Zenodo", "publicationYear": 2020,
    "types": {"resourceTypeGeneral": "Dataset"}, "creators": [{"name": "Das Sarma, S."}]}}}


def plain(title):
    """Title without HTML tags."""
    return re.sub("<[^>]+>", "", title)


def _words(text):
    return set(re.findall("[a-z]{4,}", text.lower()))


class Services:
    """The three services for one seed.

    Parameters
    ----------
    seed : int
        Chooses the papers, and which requests fail.
    any_pdf : bytes
        What every PDF download returns.

    Attributes
    ----------
    papers : list of tuple
        (title, DOI or "", arXiv number or "") of the papers that exist.
    asked : list of str
        Addresses asked for since the list was last emptied.
    """

    def __init__(self, seed, any_pdf):
        self.seed, self.any_pdf = seed, any_pdf
        self.papers, self.asked, self._count = [], [], {}
        real = json.loads((TESTS / "data" / "problem_papers.json").read_text(encoding="utf-8"))
        self.crossref = {doi.lower(): m for doi, m in real["crossref"].items()}
        self.arxiv = dict(real["arxiv"])
        rnd = random.Random(seed * 13)
        for number in range(16):
            self._invent(rnd, number)
        self.papers += [(plain(m["title"][0]), m["DOI"], "") for m in real["crossref"].values()][:10]
        self.papers += [(re.search("<title>(.*?)</title>", entry, re.S).group(1), "", number)
                        for number, entry in real["arxiv"].items()]

    def _invent(self, rnd, number):
        """Add one made-up paper, with the oddities real records have."""
        title = " ".join(rnd.sample(WORDS, 5)).capitalize() + rnd.choice(
            ["", " in CuO<sub>2</sub>", " and $T_c$", " & 50% more", ": a review"])
        doi = rnd.choice(DOI_FORMS) % (100 + number, 14303 + number)
        arxiv = ""
        if rnd.random() < .7:
            arxiv = "%02d%02d.%05d" % (rnd.randrange(8, 24), rnd.randrange(1, 13), rnd.randrange(10**4))
        authors = rnd.sample(AUTHORS, rnd.randrange(1, 5))
        kind = rnd.choice(["journal-article"] * 5
                          + ["book", "book-chapter", "proceedings-article", "dissertation"])
        record = {
            "DOI": doi, "type": kind, "title": [title], "publisher": "Pub",
            "container-title": [rnd.choice(["Physical Review B", "Quantum", "Nature Communications",
                                            "Annals of Physics"])],
            "short-container-title": rnd.choice([[], ["Phys. Rev. B"]]),
            "issued": {"date-parts": [[2008 + number]]},
            "page": rnd.choice(["", "1-10", "014303"]), "volume": rnd.choice(["", "12", "102"]),
            "author": [{"given": g, "family": f} if g else {"name": f} if "LIGO" in f else {"family": f}
                       for g, f in authors]}
        if kind == "book-chapter":
            record["editor"] = [{"given": "A", "family": "Editor"}, {"name": "Group"}]
        if rnd.random() < .2:
            record["editor"] = record.pop("author")
        if rnd.random() < .85:
            self.crossref[doi.lower()] = record
        else:
            doi = ""
        if arxiv:
            names = "".join("<author><name>%s</name></author>" % f"{g} {f}".strip() for g, f in authors)
            link = f"<arxiv:doi>{doi}</arxiv:doi>" if doi and rnd.random() < .5 else ""
            self.arxiv[arxiv] = ENTRY % (arxiv, rnd.randrange(1, 5), plain(title).replace("&", "&amp;"),
                                         title.split()[0], 2007 + number, names, link)
        self.papers.append((plain(title), doi, arxiv))

    def install(self):
        """Put `get` in the place of ``http_get`` in every module of the program."""
        import sys

        from litlib import settings
        self._settings = settings
        for name, module in list(sys.modules.items()):
            if name.startswith("litlib") and hasattr(module, "http_get"):
                module.http_get = self.get

    def get(self, url, host_gap=0., retries=3, binary=False, max_bytes=None, hosts=None, patient=True, data=None, opener=None):
        """Answer as the real ``http_get`` would; one request in twenty fails."""
        s = self._settings
        if s.State.offline:
            raise s.NetworkError("offline")
        self.asked.append("GET " + url)
        self._count[url] = self._count.get(url, 0) + 1
        host = urllib.parse.urlparse(url).netloc
        luck = int(hashlib.md5(f"{self.seed}{url}{self._count[url]}".encode()).hexdigest(), 16) % 40
        if luck == 0:
            raise s.ServiceBusyError(host)
        if luck == 1:
            raise s.NetworkError(f"{host}: timed out")
        if binary:
            return self._free(urllib.parse.unquote(url.split("/free/")[1])) if "/free/" in url else self.any_pdf
        if data is not None:   # Semantic Scholar: the reference lists of these papers
            return json.dumps([self._cited(number.split(":", 1)[1]) for number in data["ids"]])
        query = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(url).query).items()}
        if url.startswith(s.CROSSREF_API + "/"):
            record = self.crossref.get(urllib.parse.unquote(url[len(s.CROSSREF_API) + 1:]).lower())
            return json.dumps({"message": record}) if record else None
        if url.startswith(s.CROSSREF_API):
            items = self._notices(query) if "updated-by" in query.get("select", "") else self._find(query)
            return json.dumps({"message": {"items": items, "total-results": len(items)}})
        if url.startswith(s.ARXIV_API):
            if "id_list" in query:
                return FEED % "".join(self.arxiv.get(i, "") for i in query["id_list"].split(","))
            wanted = _words(query["search_query"])
            return FEED % "".join(e for e in self.arxiv.values() if len(_words(e) & wanted) >= 3)
        if "datacite" in url:
            return json.dumps(DATACITE) if "zenodo" in url else None
        return "{}"

    @staticmethod
    def _free(doi):
        """The free PDF of a paper: one that names it."""
        with tempfile.TemporaryDirectory() as tmp:
            return text_pdf(Path(tmp) / "free.pdf", [["A free paper", "doi:" + doi]]).read_bytes()

    def _cited(self, number):
        """What a paper cites: a few of the made-up papers, and some that are not in any library."""
        rnd = random.Random(number)
        if rnd.random() < .2:
            return None
        known = [{"externalIds": {k: v for k, v in (("DOI", doi), ("ArXiv", arxiv)) if v}, "title": title}
                 for title, doi, arxiv in rnd.sample(self.papers, min(4, len(self.papers)))]
        free = {"openAccessPdf": {"url": "https://archive.example.org/free/" + number}} if rnd.random() < .5 else {}
        return {**free, "title": f"Title of {number}", "abstract": "We study it.", "references": known + [{"externalIds": {"DOI": f"10.5555/old{i}"}, "title": f"An old classic, number {i}",
                                        "year": 1970 + i, "authors": [{"name": "A. Elder"}]} for i in rnd.sample(range(8), 5)]}

    def _find(self, query):
        wanted = _words(query.get("query.bibliographic", query.get("query.title", "")))
        return [m for m in self.crossref.values() if len(_words(m["title"][0]) & wanted) >= 2][:10]

    @staticmethod
    def _notices(query):
        """Errata and retractions for about a third of the DOIs asked for."""
        kinds = ["erratum", "retraction", "correction", "new_version"]
        dois = [part[4:] for part in query["filter"].split(",") if len(part) % 3 == 0]
        return [{"DOI": doi, "updated-by": [{"type": random.Random(doi).choice(kinds), "DOI": doi + "e",
                                             "updated": {"date-parts": [[2020, 2, 3]]}}]} for doi in dois]
