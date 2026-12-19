# Tests

Automatic tests of `library_tools/build_library.py`. They never touch a real library:
each test builds its own small library in a temporary folder (synthetic PDFs, or a copy
of `examples/demo`) and replaces arXiv, Crossref and the Anthropic API by local stand-ins,
so they run offline.

## Running them

From the repository folder, in the `literature` environment:

```
python -m pip install pytest          # once
python -m pytest                      # the fast tests (about half a minute)
python -m pytest -m slow              # only the slow ones (app lifetime, ~2 minutes)
python -m pytest -m "slow or not slow"   # everything
python -m pytest tests/test_keys.py   # one file
```

`pytest` prints a dot per passing test and explains any failure. GitHub runs the same
tests on Windows, macOS and Linux for every push and pull request
(`.github/workflows/tests.yml`).

## What is covered

| File | Covers |
|---|---|
| `test_keys.py` | citation keys: clashes, accents and case, retired keys, notes files as taken, corrections, merges |
| `test_edits.py` | saving annotations, *Remove my annotations*, identical copies, PDFs changed by other programs, hand-entered DOIs |
| `test_pdf_safety.py` | `check_pdf` (web pages, truncated files, JavaScript, attachments, launch actions), redirects, download size, arXiv ID checks |
| `test_summaries.py` | Anthropic API summaries (fake server), errors, claude.ai prompts and pasted replies, *volume pending* checks |
| `test_server.py` | the app's web server: token and host checks, which files are served, the API, background tasks, quitting; app lifetime (slow) |

`helpers.py` makes synthetic PDFs (with real text, without extra packages) and holds the
fake metadata service; `conftest.py` holds the shared fixtures, including `start_app`,
which runs the app on a test library.
