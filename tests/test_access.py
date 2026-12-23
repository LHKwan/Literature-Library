"""Only the person who started the app gets in: the secret in the link, the cookie, a second start."""
import os
import re
import stat
import subprocess
import sys
import urllib.error
import urllib.request

import pytest

from litlib import access

TOOLS = access.__file__.rsplit("litlib", 1)[0]


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("LITLIB_CONFIG_DIR", str(tmp_path / "config"))
    return dict(os.environ)


@pytest.fixture
def app(demo_library, start_app, env):
    return start_app(demo_library, {**env, "LITLIB_START_WAIT": "60"})


def ask(url, cookie=None):
    """(status, headers, body) without following a redirect."""
    class Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None
    req = urllib.request.Request(url, headers={"Cookie": cookie} if cookie else {})
    try:
        with urllib.request.build_opener(Stay).open(req, timeout=10) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as err:
        return err.code, err.headers, err.read()


@pytest.mark.parametrize("path", ["/", "/index.html", "/reader", "/api/library", "/pdfjs/build/pdf.mjs", "/library.json",
                                  "/papers/spin-dynamics/x.pdf", "/?key=wrong", "/?key="])
def test_nobody_else_gets_in(app, path):
    for cookie in (None, f"library_{app.port}=wrong", "library_1=" + app.link.partition("key=")[2]):
        status, headers, body = ask(app.base + path, cookie)
        assert status == 403 and "Set-Cookie" not in headers
        assert app.token.encode() not in body and b"only to the person who started it" in body


def test_even_the_token_is_not_enough(app):
    assert app.call("/api/library", cookie="")[0] == 403
    assert app.call("/api/update", {"id": "x", "fields": {}}, cookie="")[0] == 403
    assert app.call("/api/quit", {}, cookie="")[0] == 403 and app.up()


def test_the_link_gives_the_cookie_and_leaves_the_address(app):
    status, headers, _ = ask(app.link)
    cookie = headers["Set-Cookie"]
    assert status == 302 and headers["Location"] == "/"
    assert "HttpOnly" in cookie and "SameSite=Lax" in cookie
    assert ask(app.base + "/", "other=a[b]; " + cookie.partition(";")[0])[0] == 200


def test_ping_does_not_tell_where_the_library_is(app):
    body = ask(app.base + "/ping")[2]
    assert access.library_id(app.root).encode() in body and app.root.name.encode() not in body


def test_a_second_start_opens_the_running_library(app, env, tmp_path):
    def start(env):
        return subprocess.run([sys.executable, TOOLS + "build_library.py", str(app.root), "--serve", "--no-browser", "--offline"],
                              capture_output=True, text=True, timeout=60, env=env).stdout
    assert app.link in start(env)
    other = start({**env, "LITLIB_CONFIG_DIR": str(tmp_path / "someone else")})
    assert "not for you" in other and "key=" not in other


def test_the_secret_goes_when_the_app_stops(app, tmp_path):
    kept = list((tmp_path / "config" / "running").glob("*.json"))
    assert len(kept) == 1
    app.call("/api/quit", {})
    assert app.wait_exit(20) is not None and not kept[0].exists()


@pytest.mark.skipif(sys.platform == "win32", reason="Windows opens the link itself")
def test_the_browser_gets_a_private_file(tmp_path):
    gate = access.Access(8765)
    (tmp_path / access.LAUNCH_NAME).write_text("left by someone")
    os.chmod(tmp_path / access.LAUNCH_NAME, 0o666)
    target = access.launch_target(tmp_path, gate.link)
    path = tmp_path / access.LAUNCH_NAME
    assert target == path.resolve().as_uri() and gate.key not in target
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert re.search(r"url=([^\"]+)", path.read_text()).group(1) == gate.link


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_windows_opens_the_link_itself(tmp_path):
    gate = access.Access(8765)
    assert access.launch_target(tmp_path, gate.link) == gate.link
