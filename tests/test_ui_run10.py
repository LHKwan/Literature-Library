"""Browser test of keys as ADS and DBLP write them, in links between notes."""
import json

import pytest

pytestmark = pytest.mark.browser


def test_links_to_keys_with_odd_characters(demo_library, start_app, open_page):
    path = demo_library / "library_tools" / "library.json"
    db = json.loads(path.read_text(encoding="utf-8"))
    papers = {p.get("key"): p for p in db["papers"]}
    papers["Example2024"]["key"], papers["Instance2021"]["key"] = "2003A&A...400..1X", "DBLP:journals/x/Y20"
    db["old_keys"] = {}
    db.setdefault("retired_keys", {})["Example2024"] = {"doi": "", "arxiv": "", "id": papers["Example2024"]["id"]}
    path.write_text(json.dumps(db), encoding="utf-8")
    (demo_library / "notes" / "Mock2022.md").write_text(
        "- [x] read [[Example2024]] and [[2003A&A...400..1X|this]], [[DBLP:journals/x/Y20]], [[DBLP-journals-x-Y20]]\n", encoding="utf-8")
    ui = open_page(start_app(demo_library), viewport=(1400, 900))
    page = ui.page
    page.locator("tr.paper a.title", has_text=papers["Mock2022"]["title"]).first.click()
    links = page.locator("#reader .rendered a.paperlink")
    links.first.wait_for()
    assert links.all_inner_texts() == ["2003A&A...400..1X", "this", "DBLP:journals/x/Y20", "DBLP:journals/x/Y20"]
    links.nth(1).click()
    page.locator("#reader .rtitle", has_text=papers["Example2024"]["title"][:20]).wait_for()
    page.locator("#reader .rtabs button", has_text="Details").click()
    assert "read 2003A&A...400..1X and this" in page.locator("#reader .mention").inner_text()
    assert not ui.errors
