# Literature library

**Your research papers in one folder on your own computer: read, annotate, connect and cite them in your browser.**
Made for physics and mathematics. No account, no cloud service, free and open source.

![The library: papers with status, project, topics, summary and BibTeX button](docs/screenshots/library.png)

> **Status: beta.** The app is new (December 2026). It is tested automatically on Windows, macOS and Linux, but so far
> one person uses it for real work, on Windows. You are welcome to try it or fork it: keep a separate copy of
> your PDFs, and check citations before you publish.

## What it does

### Highlight in the PDF, and the quote is in your notes

Notes are Markdown with LaTeX. Double-click a quote to go to its place in the PDF, or a highlight to go to its quote.

![The reader: a highlight in the PDF and its quote in the notes beside it](docs/screenshots/reader.png)

<table>
<tr>
<td width="50%" valign="top"><b>See a figure, equation or reference without leaving the page</b><br>Hold the mouse over its number, even in PDFs without links.<br><br><img src="docs/screenshots/link-preview.png" alt="A figure shown in a small window over the page"></td>
<td width="50%" valign="top"><b>Ask the paper a question</b><br>Gemini (free key) or Claude answers, with typeset maths. Optional, off by default.<br><br><img src="docs/screenshots/ask.png" alt="A question about the paper and its answer with formulas"></td>
</tr>
<tr>
<td valign="top"><b>See how your papers cite each other</b><br>And which papers many of yours cite, but you do not have.<br><br><img src="docs/screenshots/map.png" alt="Map of papers as coloured dots joined by citations"></td>
<td valign="top"><b>Know when a paper has changed</b><br>Labels for retractions, errata, newer arXiv versions and published versions.<br><br><img src="docs/screenshots/labels.png" alt="Papers labelled erratum, arXiv PDF, newer arXiv v3 and retracted"></td>
</tr>
<tr>
<td valign="top"><b>Hear of new papers on arXiv</b><br>Once a day, for your keywords and authors. Off by default.<br><br><img src="docs/screenshots/arxiv-watch.png" alt="New arXiv papers to add or dismiss"></td>
<td valign="top"><b>Turn papers into a bibliography</b><br>Copy BibTeX, or export summaries and notes as Markdown or LaTeX.<br><br><img src="docs/screenshots/bibliography.png" alt="An annotated bibliography ready to copy or download"></td>
</tr>
</table>

Also:

- **Identifies and names your PDFs** from their arXiv number or DOI, and cites the published version when there is one.
- **Imports from Zotero, Mendeley or a `.bib` file**, with PDFs, notes and keywords.
- **Searches everything**: titles, notes, comments and the full text of the PDFs.
- **Keeps plain files**: PDFs, Markdown notes and a `library.bib`, which OneDrive or Dropbox can back up.

The papers in the pictures are invented.

## Get started

You need Python 3.10 or newer and Chrome, Edge or Firefox.

1. **Download** with `git clone https://github.com/LHKwan/Literature-Library.git`, or *Code → Download ZIP* above.
2. **Install** in the downloaded folder, with conda (Anaconda, Miniconda or Miniforge):
   `conda env create -f library_tools/environment.yml`
3. **Open** it: double-click `Open library.bat` (Windows), or run `./open-library.sh` (macOS, Linux).
4. **Add papers**: put PDFs into `papers/` and press *Rescan folder*, or press *+ Add paper* and paste a DOI or arXiv link.

**Without conda:** install with `python -m pip install pypdf pypdfium2`. On Windows, then open the library with
`python library_tools/build_library.py --serve`, because `Open library.bat` needs conda.

**Just looking?** `python library_tools/build_library.py examples/demo --serve` opens six invented papers.

**You already have a folder of papers?** Drag it onto `Open library.bat` once, or run
`./open-library.sh ~/Papers --remember`. The app shows what it will move and rename, and asks first
([details](library_tools/README.md#starting-the-app)).

## Planned

- **Use on two computers**: notice changes that OneDrive or Dropbox brings from the other computer while the app is open.
  Until then, close the app on one computer before you open it on the other.

## More

- [User guide](library_tools/README.md): how to do each task, step by step
- [Questions and answers](docs/faq.md): free Gemini key, privacy, backups, updating
- [Technical reference](docs/technical.md): how it works, network access, [known issues](docs/technical.md#known-issues), tests

Found a problem? [Open an issue](https://github.com/LHKwan/Literature-Library/issues).

Written by Claude (Anthropic) for [LHKwan](https://github.com/LHKwan), who designed, tested and maintains it.
[MIT License](LICENSE); the PDF viewer, pdf.js, has the Apache License 2.0
([third-party software](docs/technical.md#third-party-software)).
