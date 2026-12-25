"""Images in the notes: kept as files beside them, pasted, dropped or picked in the page."""
import base64
import re
import struct
import zlib

import build_library as b
import pytest

KEY = "Instance2021"


@pytest.fixture
def ui(demo_library, start_app, open_page):
    return open_page(start_app(demo_library))


def picture(color=(200, 30, 30), size=(60, 40)):
    """A PNG of one colour."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = (b"\0" + bytes(color) * size[0]) * size[1]
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", *size, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def open_library(root):
    return b.Library(root, root / "library_tools")


def record(lib, key=KEY):
    return next(r for r in lib.records if r.get("key") == key)


# --- the files ------------------------------------------------------------------------
@pytest.mark.parametrize("data, suffix", [(picture(), ".png"), (b"\xff\xd8\xff\xe0 jpeg", ".jpg"),
                                          (b"GIF89a gif", ".gif"), (b"RIFF0000WEBPVP8 ", ".webp")])
def test_an_image_is_kept_once_beside_the_notes(demo_library, data, suffix):
    lib = open_library(demo_library)
    rid = record(lib)["id"]
    rel = lib.save_note_image(rid, data)
    assert re.fullmatch(rf"images/{KEY}-[0-9a-f]{{10}}\{suffix}", rel)
    assert (demo_library / "notes" / rel).read_bytes() == data
    assert lib.save_note_image(rid, data) == rel
    assert lib.save_note_image(rid, data + b"2") != rel
    assert len(list((demo_library / "notes" / "images").iterdir())) == 2


@pytest.mark.parametrize("data", [b"", b"%PDF-1.7", b"<svg xmlns='http://www.w3.org/2000/svg'/>", b"RIFF0000WAVE"])
def test_other_files_are_refused(demo_library, data):
    lib = open_library(demo_library)
    with pytest.raises(ValueError, match="not an image"):
        lib.save_note_image(record(lib)["id"], data)
    assert not (demo_library / "notes" / "images").exists()


def test_only_images_inside_the_notes_are_served(demo_library):
    lib = open_library(demo_library)
    rel = lib.save_note_image(record(lib)["id"], picture())
    (demo_library / "library_tools" / "secret.png").write_bytes(picture())
    assert lib.note_image("notes/" + rel)[1] == "image/png"
    for bad in ("notes/Example2024.md", "notes/images/none.png", "notes/../library_tools/secret.png",
                "library_tools/secret.png", "notes/images", "notes/\0.png"):
        assert lib.note_image(bad) is None, bad


# --- the page -------------------------------------------------------------------------
def open_details(ui, edit=True):
    page = ui.page
    page.locator("tr.paper", has_text="Gentle Model").locator("text=Details, notes & tags").click()
    if edit:
        page.locator("tr.details button", has_text="Add notes").click()
    return page


def copy_image(page, data, text=None):
    """Put an image (and a text) on the clipboard, as the screenshot tool or Excel does."""
    page.evaluate("""async ([b64, text]) => {
        const blob = await (await fetch('data:image/png;base64,' + b64)).blob();
        const what = {'image/png': blob};
        if (text) what['text/plain'] = new Blob([text], {type: 'text/plain'});
        await navigator.clipboard.write([new ClipboardItem(what)]);
    }""", [base64.b64encode(data).decode(), text])


def drop(page, selector, data, name="fig.png", kind="image/png"):
    page.evaluate("""([sel, b64, name, kind]) => {
        const bytes = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
        const dt = new DataTransfer(); dt.items.add(new File([bytes], name, {type: kind}));
        for (const type of ['dragover', 'drop'])
            document.querySelector(sel).dispatchEvent(new DragEvent(type, {dataTransfer: dt, bubbles: true, cancelable: true}));
    }""", [selector, base64.b64encode(data).decode(), name, kind])


def shown(page, n=1):
    page.wait_for_function("""n => { const i = document.querySelectorAll('tr.details .noteimg img');
        return i.length === n && [...i].every(x => x.complete && x.naturalWidth > 0); }""", arg=n)


def note(ui):
    return (ui.app.root / "notes" / f"{KEY}.md").read_text(encoding="utf-8")


def test_paste_at_the_cursor(ui):
    page = open_details(ui)
    box = page.locator("tr.details .notes textarea")
    box.fill("Before.\n\nAfter.")
    box.evaluate("t => t.setSelectionRange(7, 7)")
    copy_image(page, picture())
    box.press("ControlOrMeta+v")
    shown(page)
    assert re.fullmatch(r"Before\.\n\n!\[\]\(images/Instance2021-\w{10}\.png\)\n\nAfter\.", box.input_value())
    page.wait_for_function("() => document.querySelector('tr.details .notes .hint').textContent.includes('Saved')")
    assert "![](images/" in note(ui)
    assert not page.locator("#mbox:visible").count(), "no attach dialog"
    box.press("ControlOrMeta+z")
    assert box.input_value() == "Before.\n\nAfter."
    assert not ui.errors


def test_copied_text_is_pasted_as_text(ui):
    page = open_details(ui)
    box = page.locator("tr.details .notes textarea")
    copy_image(page, picture(), "12\t34")
    box.press("ControlOrMeta+v")
    assert box.input_value() == "12\t34"


def test_drop_with_the_editor_closed(ui):
    page = open_details(ui, edit=False)
    assert not page.locator("tr.details button", has_text="Add image").is_visible()
    drop(page, "tr.details .notes .rendered", picture())
    shown(page)
    assert "![](images/" in note(ui)
    drop(page, "tr.details .notes .rendered", b"<svg/>", "x.svg", "image/svg+xml")
    page.locator("#toast", has_text="not an image the notes can show").wait_for()
    shown(page, 1)


def test_add_image_button_and_the_read_only_page(ui):
    page = open_details(ui)
    with page.expect_file_chooser() as chooser:
        page.locator("tr.details button", has_text="Add image").click()
    chooser.value.set_files([{"name": "a.png", "mimeType": "image/png", "buffer": picture()},
                             {"name": "b.png", "mimeType": "image/png", "buffer": picture((0, 90, 0))}])
    shown(page, 2)
    page.locator("tr.details button", has_text="Hide typing box").click()
    shown(page, 2)
    assert note(ui).count("![](images/") == 2
    ui.settle()   # the note is saved before library.html, which must not be cut off
    ui.app.stop()
    page.goto((ui.app.root / "library.html").as_uri())
    page.locator("tr.paper", has_text="Gentle Model").locator("text=Details").click()
    shown(page, 2)
    assert not ui.errors


def test_links_that_are_not_images_beside_the_notes(ui):
    page = open_details(ui)
    page.locator("tr.details .notes textarea").fill(
        '![a $x$ "b"](images/x_y_z.png) and ![r](https://e.org/a.png) ![u](../a.png) ![s](a.svg)')
    images = page.locator("tr.details .rendered img")
    images.first.wait_for(state="attached")
    assert images.count() == 1
    assert images.get_attribute("src") == "notes/images/x_y_z.png"
    assert page.locator("tr.details .rendered a[href='https://e.org/a.png']").count() == 1
    assert not ui.errors
