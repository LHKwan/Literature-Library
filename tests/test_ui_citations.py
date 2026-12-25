"""Browser tests of the Map tab, and of Cites / Cited by in Details."""
import json

import pytest

pytestmark = pytest.mark.browser

IDS = {"Dummy2025": "615e7b92", "Example2024": "6840b9de", "Example2024b": "c0c2a3fc", "Instance2021": "acb66f5a",
       "Mock2022": "621d8957", "Placeholder2023": "85c3c060"}
CITES = {"Dummy2025": ["Example2024", "Mock2022"], "Example2024": ["Mock2022"], "Example2024b": ["Example2024", "Mock2022"]}


@pytest.fixture
def cited(demo_library):
    """The demo library with reference lists: three papers cite others and an outside classic."""
    papers = {r["key"]: r for r in json.loads((demo_library / "library_tools" / "library.json").read_text(encoding="utf-8"))["papers"]}
    folder = demo_library / "library_tools" / "cache" / "references"
    folder.mkdir(parents=True, exist_ok=True)
    classic = {"doi": "10.5555/classic1", "title": "A classic on $x$ <b>chains</b>", "author": "Elder", "year": "1961"}
    for key, rid in IDS.items():
        refs = [{"doi": papers[k]["doi"].lower()} for k in CITES.get(key, [])] + ([classic, {"doi": "10.5555/other1"}] if key in CITES else [])
        if key != "Placeholder2023":   # its list was not fetched
            (folder / f"{rid}.json").write_text(json.dumps({"doi": papers[key]["doi"].lower(), "arxiv": "", "asked": "2026-12-24",
                                                            "sure": True, "refs": refs}), encoding="utf-8")
    return demo_library


@pytest.fixture
def ui(cited, start_app, open_page):
    return open_page(start_app(cited))


def open_map(ui):
    ui.page.locator("#tabs button", has_text="Map").click()
    ui.page.locator(".map circle").first.wait_for()
    return ui.page


def dot(ui, key):
    return ui.page.locator(f".map circle[data-id='{IDS[key]}']")


def test_the_map_draws_papers_and_citations(ui):
    page = open_map(ui)
    assert page.locator(".map circle").count() == 4 and page.locator(".map line").count() == 5
    radius = {k: float(dot(ui, k).get_attribute("r")) for k in ("Mock2022", "Example2024", "Dummy2025")}
    assert radius["Mock2022"] > radius["Example2024"] > radius["Dummy2025"], "larger the more cite it"
    side = page.locator(".mapside")
    assert "No reference list for 2 papers" in side.inner_text() and "1 reference list not fetched yet" in side.inner_text()
    assert ui.errors == []


def test_a_click_shows_what_a_paper_cites(ui):
    page = open_map(ui)
    dot(ui, "Example2024").click()
    side = page.locator(".mapside")
    text = side.inner_text().lower()
    assert "cites (1)" in text and "cited by (2)" in text and "closest by shared references" in text
    assert page.locator(".map line.to").count() == 1 and page.locator(".map line.from").count() == 2
    assert "dim" not in (dot(ui, "Mock2022").get_attribute("class") or "")
    side.locator("button", has_text="Mock2022").click()
    assert "on" in dot(ui, "Mock2022").get_attribute("class")
    page.locator(".mapside button.primary", has_text="Open").click()
    page.locator("#reader .rtitle").wait_for()
    page.locator("#reader button", has_text="← Library").click()
    page.locator(".mapside button", has_text="Back").click()
    assert "often cited" in side.inner_text().lower()
    assert ui.errors == []


def test_often_cited_papers_are_only_suggested(ui):
    page = open_map(ui)
    classic = page.locator(".classic")
    assert classic.count() == 2 and "10.5555/other1" in classic.first.inner_text() and "cited by 3 of yours" in classic.first.inner_text()
    named = classic.filter(has_text="Elder")
    assert "chains" in named.inner_text() and "<b>" not in named.inner_text()
    assert named.locator("a").get_attribute("href") == "https://doi.org/10.5555/classic1"
    named.locator("button", has_text="Add").click()
    assert page.locator("#mbox input[type=text]").first.input_value() == "10.5555/classic1"
    page.keyboard.press("Escape")
    assert len(ui.db()) == 6


def test_pointing_at_a_suggestion_shows_its_abstract(cited, start_app, open_page):
    (cited / "library_tools" / "cache" / "references" / "titles.json").write_text(json.dumps({
        "10.5555/other1": {"title": "The other classic", "author": "Senior", "year": "1955", "abstract": "We solve it.", "asked": "2026-12-24", "sure": True},
        "10.5555/classic1": {"asked": "2026-12-24", "sure": True}}), encoding="utf-8")
    ui = open_page(start_app(cited))
    page = open_map(ui)
    row = page.locator(".classic", has_text="The other classic")
    row.hover()
    pop = page.locator("#pop")
    pop.locator("text=We solve it.").wait_for()
    assert "Senior · 1955" in pop.inner_text()
    assert pop.bounding_box()["x"] + pop.bounding_box()["width"] <= page.locator(".mapside").bounding_box()["x"], "beside the list"
    page.locator(".classic", has_text="Elder").hover()
    pop.locator("text=No abstract found.").wait_for()
    page.mouse.move(5, 5)
    pop.wait_for(state="hidden")
    assert ui.errors == []


def test_the_filters_leave_papers_out_of_the_map(ui):
    page = open_map(ui)
    before = dot(ui, "Mock2022").get_attribute("cx")
    dot(ui, "Mock2022").click()
    page.fill("#q", "spin chain")
    page.wait_for_function("() => document.querySelector('#count').innerText.includes(' of 6')")
    shown = page.locator(".map circle").evaluate_all("cs => cs.map(c => c.dataset.id)")
    assert IDS["Mock2022"] not in shown and IDS["Example2024"] in shown
    assert page.locator(".classic").count() == 0, "fewer than 3 of the papers shown cite it"
    assert "often cited" in page.locator(".mapside").inner_text().lower(), "the paper picked is left out too"
    page.fill("#q", "no such words")
    page.locator(".mapview", has_text="No paper matches").wait_for()
    page.fill("#q", "")
    dot(ui, "Mock2022").wait_for()
    assert dot(ui, "Mock2022").get_attribute("cx") == before, "the whole map looks as before"


def test_pointing_at_a_paper_marks_its_lines(ui):
    page = open_map(ui)
    dot(ui, "Example2024").hover()
    assert page.locator(".map line.to").count() == 1 and page.locator(".map line.from").count() == 2
    page.mouse.move(5, 5)
    assert page.locator(".map line.to, .map line.from").count() == 0


def test_the_map_fits_the_window_below_two_lines_of_filters(ui):
    ui.page.set_viewport_size({"width": 1000, "height": 700})
    page = open_map(ui)
    page.fill("#q", "a")
    page.wait_for_timeout(300)
    box = page.locator(".map").bounding_box()
    assert 660 < box["y"] + box["height"] <= 700


def test_drag_wheel_and_fit(ui):
    page = open_map(ui)
    at = lambda: float(dot(ui, "Mock2022").get_attribute("cx"))  # noqa: E731
    start, box = at(), page.locator(".mapview svg").bounding_box()
    page.mouse.move(box["x"] + 15, box["y"] + 15)
    page.mouse.down()
    page.mouse.move(box["x"] + 75, box["y"] + 15, steps=4)
    page.mouse.up()
    assert at() == pytest.approx(start + 60, abs=1)
    gap = lambda: abs(at() - float(dot(ui, "Example2024").get_attribute("cx")))  # noqa: E731
    near = gap()
    page.mouse.wheel(0, -400)
    page.wait_for_timeout(100)
    assert gap() > near
    page.locator(".mapzoom button", has_text="Fit").click()
    assert at() == pytest.approx(start, abs=1)


def test_details_name_the_papers(ui):
    page = ui.page
    page.locator("tr.paper", has_text="Diffusive relaxation").locator("div.more button", has_text="Details").click()
    fields = page.locator("tr.details .field", has=page.locator(".lbl", has_text="Cite"))
    assert [f.split("\n")[0].lower() for f in fields.all_inner_texts()] == ["cites", "cited by"]
    assert fields.nth(1).locator("a.paperlink").all_inner_texts() == ["Dummy2025", "Example2024b"]
    fields.nth(0).locator("a.paperlink").click()
    page.locator("#reader .rtitle", has_text="Notes on discrete phase spaces").wait_for()


def test_offline_the_empty_map_says_so(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library))
    ui.page.locator("#tabs button", has_text="Map").click()
    ui.page.locator(".mapview", has_text="needs the internet").wait_for()
    assert ui.page.locator(".jobcard").count() == 0 and ui.errors == []


def test_the_static_page_has_the_links_but_no_map(cited, start_app, open_page):
    ui = open_page(start_app(cited))
    ui.app.call("/api/update", {"id": IDS["Mock2022"], "fields": {"starred": True}})   # writes library.html
    page = ui.context.new_page()
    page.goto((cited / "library.html").as_uri())
    assert page.locator("#tabs button", has_text="Map").count() == 0
    page.locator("tr.paper", has_text="Diffusive relaxation").locator("div.more button", has_text="Details").click()
    assert "Mock2022" in page.locator("tr.details").inner_text()
