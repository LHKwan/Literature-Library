"""Opening the library in the browser with its secret."""
import pytest

from litlib import access

pytestmark = pytest.mark.browser


def test_the_file_opens_the_library_and_others_are_told(demo_library, start_app, chrome, tmp_path):
    app = start_app(demo_library)
    context = chrome.new_context()
    page = context.new_page()
    path = tmp_path / "open.html"
    access.write_private(path, f'<meta http-equiv="refresh" content="0; url={app.link}">')
    page.goto(path.as_uri())
    page.wait_for_selector("tr.paper", timeout=15000)
    assert page.url == app.base + "/", "the secret is not in the address"
    assert "key=" not in page.evaluate("document.cookie") and app.link[-20:] not in page.evaluate("document.cookie")
    page.reload()
    page.wait_for_selector("tr.paper")
    tab = context.new_page()   # a bookmark
    tab.goto(app.base + "/")
    tab.wait_for_selector("tr.paper")
    stranger = chrome.new_context()
    other = stranger.new_page()
    other.goto(app.base + "/")
    assert "only to the person who started it" in other.inner_text("h1")
    context.close()
    stranger.close()
