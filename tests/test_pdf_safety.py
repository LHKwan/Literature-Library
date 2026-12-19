"""Download safety: check_pdf, redirects, size limits and arXiv ID validation."""
import io
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.annotations import Highlight
from pypdf.generic import ArrayObject, DictionaryObject, FloatObject, NameObject, TextStringObject

import build_library as b
from conftest import DEMO
from helpers import text_pdf

DEMO_PDFS = sorted(DEMO.glob("papers/**/*.pdf"))


def problem(data):
    """None if check_pdf accepts ``data``, else its message."""
    try:
        b.check_pdf(data)
        return None
    except b.UnsafePDF as err:
        return str(err)


@pytest.fixture
def clean(tmp_path):
    """Bytes of a small, clean PDF with text."""
    return text_pdf(tmp_path / "clean.pdf", [["A clean paper"] * 20, ["Page two"]]).read_bytes()


def variant(src, change):
    """Bytes of ``src`` rewritten by pypdf after ``change(writer)``."""
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(src)))
    change(writer)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def test_demo_papers_pass():
    assert DEMO_PDFS
    assert [p.name for p in DEMO_PDFS if problem(p.read_bytes())] == []


def test_clean_and_rewritten_pdfs_pass(clean):
    assert problem(clean) is None
    assert problem(variant(clean, lambda w: None)) is None


def test_pdf_with_incremental_annotation_passes(clean):
    """What the reader saves: the original plus an appended highlight."""
    writer = PdfWriter(io.BytesIO(clean), incremental=True)
    rect = (50, 770, 200, 790)
    quad = ArrayObject([FloatObject(v) for v in (50, 790, 200, 790, 50, 770, 200, 770)])
    writer.add_annotation(0, Highlight(rect=rect, quad_points=quad))
    out = io.BytesIO()
    writer.write(out)
    data = out.getvalue()
    assert data.startswith(clean), "saved incrementally"
    assert problem(data) is None


def test_web_page_refused():
    assert "not a PDF" in problem(b"<!DOCTYPE html><html>Captcha</html>")


def test_truncated_pdf_refused(clean):
    assert "incomplete" in problem(clean[: len(clean) // 2])


def test_javascript_refused(clean):
    def javascript(w):  # written by hand: pypdf 7 removed add_js
        w._root_object[NameObject("/OpenAction")] = DictionaryObject({
            NameObject("/S"): NameObject("/JavaScript"),
            NameObject("/JS"): TextStringObject("app.alert('hi');")})
    assert "JavaScript" in problem(variant(clean, javascript))


def test_attached_file_refused(clean):
    assert "attached file" in problem(variant(clean, lambda w: w.add_attachment("x.exe", b"MZ")))


def test_launch_action_refused(clean):
    def launch(w):
        w._root_object[NameObject("/OpenAction")] = DictionaryObject({
            NameObject("/S"): NameObject("/Launch"),
            NameObject("/F"): TextStringObject("calc.exe")})
    assert "Launch" in problem(variant(clean, launch))


@pytest.fixture
def web():
    """Tiny local web server: /redir redirects to another host name, /file is 5 kB."""
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):  # noqa: N802
            if self.path == "/redir":
                self.send_response(302)
                self.send_header("Location", f"http://localhost:{self.server.server_port}/file")
                self.end_headers()
            else:
                body = b"%PDF-1.4\n" + b"x" * 5000
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def test_redirect_to_other_host_refused(web):
    with pytest.raises(b.NetworkError, match="not trusted"):
        b.http_get(web + "/redir", binary=True, hosts=("127.0.0.1",))


def test_oversized_download_refused(web):
    with pytest.raises(b.NetworkError, match="larger than"):
        b.http_get(web + "/file", binary=True, max_bytes=1000)


@pytest.mark.parametrize("bad_id", ["../../etc", "2004.09812/../x", "javascript:1"])
def test_malformed_arxiv_ids_refused_before_download(bad_id, tmp_path):
    dest = tmp_path / "x.pdf"
    with pytest.raises(ValueError):
        b.download_arxiv_pdf(bad_id, dest)
    assert not dest.exists()
