# Literature library

A local, single-user library for research papers: keep the PDFs in ordinary folders, and get
a browser app to find, read, annotate, tag, summarise and cite them. Papers are identified
from their arXiv ID or DOI, renamed consistently, and cited in their *published* version
whenever one exists. Everything lives in one folder, as plain files you can read without the
app, sync with OneDrive or Dropbox, and keep under version control.

This program was created by Claude, Anthropic's AI model, in conversation with
[LHKwan](https://github.com/LHKwan), who set out what it should do, tested it on a real
library and maintains this repository.

![The library page](docs/screenshots/library.png)

## Contents

- [Features](#features)
- [Screenshots](#screenshots)
- [Installation](#installation)
- [Quick start](#quick-start)
- [How a library is organised](#how-a-library-is-organised)
- [Working with the library](#working-with-the-library)
- [Citations and keys](#citations-and-keys)
- [Command line](#command-line)
- [Configuration](#configuration)
- [Data, network access and privacy](#data-network-access-and-privacy)
- [How it works](#how-it-works)
- [Limitations](#limitations)
- [Third-party software](#third-party-software)
- [Credits and license](#credits-and-license)

## Features

- **Automatic identification.** Drop a PDF into `papers/`. Its arXiv ID or DOI is read from
  the file name, the PDF's metadata or its first pages, and the metadata is fetched from
  arXiv and Crossref. A preprint is matched to its published version, and checked again
  about once a month until it is published.
- **Consistent file names.** PDFs are renamed to `FamilyYear_Short_Title.pdf`. Files are
  recognised by content, so you can rename or move them freely.
- **Projects and topics.** A sub-folder of `papers/` is a *project*; *topics* are tags.
  Filter, sort and search by year, author, journal, title, notes or the full text of every PDF.
- **A reader with annotations.** Papers open in Mozilla's pdf.js viewer beside your notes
  (fold the notes away for full width, or open the reader in its own tab; *Back* after links).
  In PDFs without clickable equation, reference, section or theorem numbers, the reader finds them in the text.
  Highlight, comment, add text and draw; annotations are saved into the PDF as standard
  annotations that other readers show, and can be removed again exactly.
- **Ask about the paper.** The reader's *Ask* tab answers questions about the open PDF with
  Google's Gemini (free key from AI Studio); *Generate prompt* copies the question and the
  paper's text to paste into ChatGPT, Gemini or Claude. Settings can turn the tab off.
- **Notes as Markdown files.** One `notes/Key.md` per paper, with LaTeX maths, editable in
  the app or in any editor (an *Open in VS Code* button is built in).
- **Summaries by Gemini or Claude.** With the free Gemini key, one click writes a paper's
  summary (or every placeholder). Or copy a prepared prompt into a claude.ai chat and paste
  the reply back; or, with an Anthropic API key, let Claude do it in one click.
- **BibTeX.** One click copies a paper's entry, or tick several papers and copy all their
  entries at once; keys are stable (`FamilyYear`, `b`, `c` on clashes) and are never reused
  for a different paper. `library.bib` holds every entry.
- **New-papers inbox.** Papers you add wait in a *New* tab until you give them a topic or
  press *Done*, so they don't sink into the list untagged.
- **Bulk edits.** Ticked papers can get a topic, lose one, or get a reading status or star
  in one step.
- **Nothing lost silently.** A PDF that disappears waits in a *Removed* tab with its notes
  and tags; duplicates are listed; the database is backed up hourly.
- **Supplementary material and attachments.** SI files are recognised, kept with their
  paper and named `..._SI.pdf`; corrections, your notes or other PDFs can be attached by
  hand. None of them count as duplicates.
- **Reading lists.** Paste a list of links (e.g. from Obsidian); headings become tags.
- **Built for cloud folders.** It never reads a PDF it has seen before, so online-only files
  stay online; previews and search text are cached.
- **Small and local.** One Python file using only the standard library plus `pypdf` and
  `pypdfium2`; the app runs on `127.0.0.1` and stops by itself when you close its page.

## Screenshots

| | |
|---|---|
| ![Reader with notes and a comment](docs/screenshots/reader.png) | ![Hover preview](docs/screenshots/preview.png) |
| **Reader:** the PDF with highlights and comments, beside the paper's notes. | **Preview:** hovering over a title shows the top of the first page. |
| ![Details of a paper](docs/screenshots/details.png) | ![Summary from claude.ai](docs/screenshots/summary.png) |
| **Details:** notes with LaTeX, reading status, projects, topics, files. | **Summaries:** a prompt for claude.ai, and the reply pasted back. |
| ![Choosing topics](docs/screenshots/tag-picker.png) | ![Dark mode](docs/screenshots/library-dark.png) |
| **Topics:** existing tags with how many papers use each. | **Dark mode** follows the system setting. |

All papers in the screenshots are fictional (see [`examples/demo`](examples/demo)).

## Installation

Requirements: Python 3.8 or newer (tested with 3.10, 3.12 and 3.13), the packages `pypdf`
and `pypdfium2`, and a current browser (Chrome, Edge or Firefox). It runs on Windows, macOS
and Linux.

1. **Get the code.** `git clone` this repository, or download it as a ZIP and unpack it.
2. **Create the Python environment.** With conda (Anaconda, Miniconda or Miniforge):

   ```
   conda env create -f library_tools/environment.yml
   ```

   This creates an environment called `literature`, which the launchers find by
   themselves. Without conda: `python -m pip install pypdf pypdfium2`.

## Quick start

- **Try the demo** (six fictional papers, works offline):

  ```
  python library_tools/build_library.py examples/demo --serve
  ```

  (Opening it records the PDFs' file dates in `examples/demo/library_tools/library.json`;
  `git checkout examples` undoes that.)

- **Start your own library:** the repository folder is itself an empty library.
  Put PDFs into `papers/` (in sub-folders for projects) and start the app:
  - Windows: double-click `Open library.bat`;
  - macOS and Linux: run `./open-library.sh` in a terminal.

  The library opens in your browser. The window that the launcher opens is the app; it
  stops by itself about 20 seconds after you close the page.

To keep the library elsewhere (e.g. in OneDrive) and the program here, drag the library
folder onto `Open library.bat` once (macOS, Linux: `./open-library.sh ~/OneDrive/Papers --remember`).
The folder is remembered, and later starts open it; updating the program (`git pull`) then
never touches your papers.

## How a library is organised

```
Literature/                     (any name)
├── Open library.bat            starts the app (Windows)
├── open-library.sh             starts the app (macOS, Linux)
├── library.html                read-only copy of the library page
├── library.bib                 every BibTeX entry
├── papers/                     the PDFs
│   ├── my-project/             a project: one folder per piece of your work
│   ├── to-learn/               e.g. reading that belongs to no project yet
│   └── ...
├── notes/                      one Markdown file per paper: Key.md
└── library_tools/
    ├── build_library.py        starts the program
    ├── litlib/                 the program's code, one module per job (see litlib/__init__.py;
    │                           ask.py: the reader's Ask tab and Gemini)
    ├── ui/                     the page: page.html, style.css, js/ (one file per area);
    │                           reader/links.js guesses links in PDFs that have none
    ├── library_reader.html     additions to the PDF viewer (comments, saving)
    ├── pdfjs/                  Mozilla pdf.js 6.5 (the PDF viewer)
    ├── environment.yml         the conda environment
    ├── README.md               the user manual
    ├── library.json            the database: entries, tags, summaries, dates
    ├── cache/                  previews and search text (rebuilt if deleted)
    ├── backups/                hourly copies of library.json (up to 30)
    └── trash/                  removed PDFs, until you delete them for good
```

Your data are `papers/`, `notes/` and `library_tools/library.json`; everything else can be
recreated. They are listed in [`.gitignore`](.gitignore), so a clone of this repository that
you use as your library does not commit your papers.

## Working with the library

The user manual, [`library_tools/README.md`](library_tools/README.md), describes every
feature step by step. In short:

**Adding papers.** Put PDFs into `papers/` (or straight into the library folder) and press
*Rescan folder*, or use *+ Add paper* with an arXiv link, arXiv ID or DOI (the arXiv PDF can
be downloaded for you). A paper that cannot be identified is labelled *unidentified*; enter
its DOI or arXiv ID in *Details*. *Import list* adds every link of a pasted reading list,
after a preview.

**Projects, topics, status, stars.** A PDF in `papers/my-project/` belongs to project
`my-project`; you can also add a project by hand, e.g. for a paper without a PDF. Topics are
free tags. Each paper can have a reading status (*someday*, *next*, *reading*, *read*) and a
star. All of these are filters.

**Reading.** Click a title: the PDF opens on the left (pdf.js, with search, thumbnails and
the outline) and the paper's notes on the right. Highlight text, add text boxes, draw or add
images; to comment, highlight text and press the speech-bubble button. *Save to library*
(Ctrl+S) writes the annotations into the PDF. Saving appends them to the end of the file, so
the original stays inside it untouched: *Details → Remove my annotations* restores it byte for
byte, and no extra copy is kept. In a PDF without links of its own, numbers of equations,
references, figures, tables, sections, appendices and theorems, lemmas and the like are found
in the text and made clickable (Settings can turn it off).

**Notes and summaries.** Notes are `notes/Key.md` files with Markdown and LaTeX (`$...$`,
`$$...$$`), saved as you type; a change made in another editor appears when you return to
the page, and if both changed, you choose. Every paper starts with the first sentences of its
abstract as a placeholder summary. *Summarize with claude.ai* copies a prompt with the paper's
details and text; paste it into a chat on claude.ai and paste the reply back. *Summarize all …
in one claude.ai chat* does every placeholder in a single prompt, and the reply is split back
into papers by their keys. With a Gemini key set (Settings), the button asks Gemini (free); with an
`ANTHROPIC_API_KEY` set, it calls the Anthropic API directly (Claude Haiku 5.5; well under one
US cent per paper).

**Search.** The search box looks in titles, authors, journals, summaries, notes and
abstracts; *Inside the PDFs* searches the text of every PDF (from a cache, so it never opens
the PDFs themselves).

**Removed papers and duplicates.** If a PDF disappears from `papers/`, its entry waits in the
*Removed* tab: restore it, keep the entry without a PDF, or delete it. PDFs removed in the app
go to `library_tools/trash/` first. A paper with several PDFs (identical copies, or the arXiv
and journal versions) appears in the *Duplicates* tab until you keep or remove them.

## Citations and keys

- Keys are `FamilyYear` (accents removed, e.g. `Muller2021`); a second paper by the same first
  author in the same year gets `FamilyYearb`, then `c`. Keys are compared ignoring case, since
  the notes files share a folder on case-insensitive file systems.
- A key never changes and is never given to a different paper: the key of a deleted entry
  stays reserved, and adding the same paper again gives it back. The one exception is a
  correction (*Wrong paper?*), after which the paper gets a key for its real author and year.
- Published papers give `@article` (author, title, journal, volume, pages, year, DOI); books
  `@book`; preprints arXiv's `@misc` with `eprint`.
- Journals often register a DOI before the paper is in an issue; such papers are labelled
  *volume pending* and checked weekly until the volume and page appear.

## Command line

```
python library_tools/build_library.py [FOLDER] [options]
```

| Option | Effect |
|---|---|
| *(none)* | Rescan `papers/`, rename files, rewrite `library.html` and `library.bib`. |
| `FOLDER` | Work on the library in `FOLDER` (default: the one saved with `--remember`, else the folder around `library_tools`). |
| `--remember` | With `FOLDER`: open it from now on when no folder is given. |
| `--serve` | Start the app and open it in the browser. |
| `--port N` | First port to try for `--serve` (default 8765). |
| `--no-browser` | With `--serve`: do not open a browser. |
| `--add ID` | Add a paper by link, arXiv ID or DOI; `--to FOLDER` puts it in a project, `--pdf` downloads its arXiv PDF. |
| `--refresh` | Fetch the metadata of every paper again (except those marked `locked`). |
| `--forget KEY` | Delete the entry of a removed paper for good. |
| `--dry-run` | Show what would happen; change nothing. |
| `--no-rename` | Keep file names as they are. |
| `--offline` | Use no network. |
| `--summarize` | Summarise every placeholder with the Anthropic API (needs `ANTHROPIC_API_KEY`). |

## Configuration

Settings are constants near the top of `library_tools/build_library.py`, for example
`LIBRARY_TITLE` (page heading; default: the folder name), `PORT`, `STATUSES` (reading
statuses), `RECHECK_DAYS` (how often preprints are checked), `KEEP_BACKUPS`,
`CONTACT_EMAIL` (empty by default; an address sent with metadata requests, which
Crossref asks for and rewards with faster service), `THUMB_WIDTH`
(preview resolution) and `ANTHROPIC_MODEL`. Environment variables: `ANTHROPIC_API_KEY`
(optional; enables one-click summaries).

## Data, network access and privacy

- **Local only.** The app is a small web server bound to `127.0.0.1`, reachable only from
  your computer. Requests naming another host are refused, and every request that reads or
  changes the library needs a random token issued when the app starts.
- **Plain files.** `library.json` is readable JSON; notes are Markdown; nothing is stored in
  the browser except display settings.
- **Network access** happens only when the program contacts:
  - `export.arxiv.org` and `api.crossref.org`, to identify papers (with `--offline`, never);
  - `arxiv.org`, to download a PDF you asked for;
  - `cdn.jsdelivr.net`, for MathJax, which draws maths in notes (offline, maths shows as LaTeX);
  - `api.anthropic.com`, only if `ANTHROPIC_API_KEY` is set and you ask for a summary.

  Links you click (DOI, arXiv, claude.ai) open in your browser as usual.
- **Downloaded PDFs are checked** before they are saved: they must come from arXiv itself, be
  complete PDFs under 200 MB that open, and contain no JavaScript, launch actions, attached
  files, rich media or form submission. The reader runs no scripts inside PDFs.

## How it works

`build_library.py` starts the program, whose code is the package `litlib/` (standard library
plus `pypdf` and `pypdfium2`, one module per job: settings, text, PDFs, metadata, records,
the `Library` class split by area in `litlib/library/`, the web server, the command line).
It is both a command-line tool and, with `--serve`, a local web server for the page kept in
`ui/` (`page.html`, `style.css` and one script per area in `ui/js/`; joined into one
self-contained page when served or written as `library.html`).

- **Scanning.** Files are identified by SHA-1 hash, with a cache of sizes and modification
  times so that unchanged files are never read again. New files are identified, renamed in
  two phases (no clashes, even when names swap), and get a preview and search text once.
  A file that changes in place keeps its paper even if the new content cannot be identified.
- **Identification.** arXiv IDs and DOIs are found in the file name, metadata and first pages.
  arXiv's Atom API and Crossref's REST API supply metadata; a published version is accepted
  if its title matches the preprint's closely (or less closely when the author lists agree).
- **The page** is a single HTML file with plain JavaScript and no build step. Lists of
  thousands of papers stay fast: the page draws 150 rows at a time and searches prepared keys
  in the browser (about 0.1 s per keystroke with 3,000 papers); full-text search uses an
  index held by the server.
- **The reader** is the pdf.js viewer with a small addition (`library_reader.html`) that
  enables comments and replaces *Download* by *Save to library*. pdf.js saves incrementally,
  which is what makes *Remove my annotations* exact. For PDFs without links to their own
  pages, `ui/reader/links.js` finds equation numbers (set apart at the right of a line), the
  numbered reference list (a run of consecutive "[n]" opening lines), captions, headings (short
  lines in capitals or their own font, with space above, not in the margins or the contents)
  and theorems where they are stated (in their own font), and links "Eq. (3)", "expression
  (2.1)", "[4, 7-9]", "[12, Lemma 3]", "Fig. 2", "Sec. II A", "Appendix B" and "Lemma 3.1"
  to them, skipping look-alikes in formulas ("[3, 2, 2] code", "x in [1, 2]") and "Eq. (4) of
  Ref. [22]". On 44 recent arXiv papers in physics and mathematics that do have links, it
  reproduced about 8,000 of them; those that differ go to the same page, a page next to it
  (where hyperref puts its mark before a page break), or a section rather than its subsection.
- **Notes** are versioned by modification time and size, so edits made in two places are
  detected instead of overwritten.
- **Lifetime.** Open pages report every 10 seconds; the server stops 20 seconds after the
  last page has closed (a reload keeps it running).

The demo library is built by [`examples/make_demo.py`](examples/make_demo.py) (needs
`reportlab`).

## Limitations

- One user at a time: do not run the app on two computers on the same synced folder at once.
- Identification needs an arXiv ID or DOI somewhere in the PDF; scanned papers without one
  must be identified by hand.
- Only arXiv PDFs can be downloaded automatically; journals' PDFs must be saved by hand.
- Previews are grayscale, of the top of the first page.

## Third-party software

- [pdf.js](https://github.com/mozilla/pdf.js) 6.5.438 by Mozilla, Apache License 2.0
  (included in `library_tools/pdfjs/`, with its license).
- [MathJax](https://www.mathjax.org/) 3, Apache License 2.0 (loaded from a CDN).
- [pypdf](https://github.com/py-pdf/pypdf) (BSD) and
  [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) (Apache 2.0 / BSD, with PDFium).

## Credits and license

Written by Claude (Anthropic) for [LHKwan](https://github.com/LHKwan). Released under the
[MIT License](LICENSE), copyright (c) 2026 LHKwan; pdf.js keeps its Apache License 2.0.
