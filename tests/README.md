# Tests

Automatic tests of `library_tools/build_library.py`. They never touch a real library:
each test builds its own small library in a temporary folder (synthetic PDFs, or a copy
of `examples/demo`) and replaces arXiv, Crossref and the Anthropic API by local stand-ins,
so they run offline.

## Running them

From the repository folder, in the `literature` environment:

```
python -m pip install pytest playwright      # once
python -m playwright install chromium        # once (or use your installed Chrome or Edge)
python -m pytest                      # everything except the slow tests (about a minute)
python -m pytest -m slow              # only the slow ones (app lifetime, 3000 papers; ~3 minutes)
python -m pytest -m "slow or not slow"   # everything
python -m pytest tests/test_keys.py   # one file
```

`pytest` prints a dot per passing test, `s` for a skipped one, and explains any failure.
Set `LIBRARY_TEST_BROWSER=msedge` (or `chrome`) to run the browser tests in that installed
browser; the Windows CI job does this for Edge.

The browser tests (`test_ui_*.py`) drive the real page in a headless browser with
Playwright; without Playwright they are skipped, and the other tests still run. GitHub runs the same
tests on Windows, macOS and Linux for every push and pull request
(`.github/workflows/tests.yml`).

## What is covered

| File | Covers |
|---|---|
| `test_keys.py` | citation keys: clashes, accents and case, retired keys, notes files as taken, corrections, merges |
| `test_edits.py` | saving annotations, *Remove my annotations*, identical copies, PDFs changed by other programs, hand-entered DOIs |
| `test_pdf_safety.py` | `check_pdf` (web pages, truncated files, JavaScript, attachments, launch actions), redirects, download size, arXiv ID checks |
| `test_summaries.py` | Anthropic API and Gemini summaries (fake servers; waiting out the free limit per minute), errors, claude.ai prompts and pasted replies, *volume pending* checks |
| `test_bulk.py` | changing several papers at once (topics, status, star): validation, nothing changed on a bad request, one save, the API; which papers go into and out of the *New* tab |
| `test_supplements.py` | supplementary material: first-page headings (and look-alikes), matched by DOI or title, SI before its paper, `_SI`/`_SI2` names, real duplicates still listed, roles set by hand, *Separate* |
| `test_server.py` | the app's web server: token and host checks, which files are served, the API, background tasks, quitting; app lifetime (slow) |
| `test_attachments.py` | attachments set by hand: kinds and their names, attaching from the computer, moving a stray entry or a wrongly filed SI, refusals, the notice for the same attachment twice (also found by a scan) |
| `test_ui_files.py` | the *Files* section: *+ SI* badge, no false duplicate, what each file is (drop-down), *Separate*, *Attach a PDF…* (with the *same as* notice), *Attach to another paper…* |
| `test_ui_inbox.py` | the *New* tab: Done per paper, for ticked papers and for all shown, a topic takes a paper out, filters, empty tab, read-only page |
| `test_ui_library.py` | the page: star, status, topics, notes (also edited outside), filters, search, *Removed* tab, tick all + *Copy BibTeX*, read-only `library.html`, hover previews |
| `test_ui_picker.py` | the topic/project picker (keyboard and mouse) and the *Add paper* dialog |
| `test_ui_reader_nav.py` | the reader: folding the side panel, Back after a link in the PDF (button, left and right Alt+Left, Backspace; not with Shift, in the notes or with a drawing tool on), reopening at the last place or not (Settings), the reader in its own tab (and saving there) |
| `test_ask.py` | the reader's Ask tab with a stand-in Gemini: picking the newest free model, moving on when one is overloaded, Gemini summaries, earlier questions sent along, another model when one is used up or not free, a key no longer accepted, no connection; in the reader: key setup, answers, Add to notes, Generate prompt when Gemini fails, the Settings switch that hides the tab |
| `test_reader_links.py` | links guessed in PDFs without their own: equations (numbers on the right or left), references, figures, tables, sections, appendices, theorems and lemmas; running heads, contents and numbered lists that are not headings; look-alikes that must stay plain (list items, small numbers in figures, codes, intervals, another paper's equations, "Fig. 2." opening a sentence); in the reader: jump, Back, after zooming, PDFs with own links left alone, the Settings switch |
| `test_ui_reader.py` | the reader: highlight, comment, Ctrl+S, comments sidebar, unsaved drawing warning, *Remove my annotations* |
| `test_ui_select.py` | ticking papers: Shift+click ranges, tick all with filters, ticks kept across filters and tabs, Esc, bulk Copy BibTeX, topics, status, star, read-only page |
| `test_ui_summaries.py` | summaries in the page: claude.ai copy/paste (one, all, from the reader), API summaries, Gemini summaries with a free key, *volume pending* badge |
| `test_ui_lifetime.py` | notes saved when the page closes, the "app has stopped" banner; closing stops the app and 3000-paper speed (slow) |

`helpers.py` makes synthetic PDFs (with real text, without extra packages) and holds the
fake metadata service; `conftest.py` holds the shared fixtures, including `start_app`,
which runs the app on a test library.

## Scripts

`scripts/` holds two maintenance tools (they need `playwright`, and `md2pdf.py` also
`markdown`):

- `python scripts/md2pdf.py README.md README.pdf` renders a README to PDF;
- `python scripts/shots.py` regenerates `docs/screenshots` from the demo library (run it
  online, so that MathJax typesets the maths).
