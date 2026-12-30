# Literature library

A local library for research papers. Keep your PDFs in ordinary folders; a browser app finds
them, names them, and lets you read, annotate, search, summarise and cite them. Papers are
identified from their arXiv ID or DOI and cited in their published version when there is one.
Everything is plain files in one folder, so it syncs with OneDrive or Dropbox.

![The library page](docs/screenshots/library.png)

## What it does

- **Drop in PDFs, get a tidy library.** Papers are identified, renamed (`Family2024_Short_Title.pdf`)
  and filled in from arXiv and Crossref (books also by their ISBN). Preprints are matched to their published version, and
  arXiv PDFs with a newer version on arXiv are flagged.
- **Read and annotate.** A built-in PDF reader with highlights, comments and drawings saved
  into the PDF, your notes beside it, and clickable equation and reference numbers, even
  in PDFs that have none.
- **Ask about the paper.** Ask questions about the open PDF and get answers with the maths
  typeset, by Gemini (free key) or Claude (API key). Or copy a ready-made prompt for any AI chat.
- **Notes and summaries.** Markdown notes with LaTeX and images (paste
  a screenshot), one file per paper, linked to each other with `[[Key]]`. Two- or three-sentence
  summaries written by Gemini (free) or Claude.
- **Cite.** Copy BibTeX for one paper or for every paper you tick. Keys are stable (`Family2024`).
- **Organise.** Folders are projects, topics are tags; filter by reading status, stars and what you read recently;
  search titles, notes, the comments in your PDFs and their full text. New papers wait in a *New* tab.
  Statuses, projects and topics each have their own shape, and any of them can have a colour
  of your choice.
- **Up to date.** The version printed on an arXiv PDF is read and checked against arXiv, so
  you see when a newer version (or a published one) exists. Papers that were retracted or have
  an erratum are flagged, with a link to the notice.
- **Safe with your files.** Nothing is deleted silently, the database is backed up hourly, and
  the app runs only on your own computer.

| | |
|---|---|
| ![Reader with notes and a comment](docs/screenshots/reader.png) | ![Ask tab](docs/screenshots/ask.png) |
| **Reader:** highlights and comments, beside your notes. | **Ask:** questions about the open paper. |
| ![Details of a paper](docs/screenshots/details.png) | ![Settings](docs/screenshots/settings.png) |
| **Details:** notes, status, topics, files, summary. | **Settings:** library name, colours, a few switches, which AI to use. |

The papers shown are fictional (from [`examples/demo`](examples/demo)).

## Getting started

You need Python 3.10 or newer and a current browser (Chrome, Edge or Firefox), on Windows,
macOS or Linux.

1. **Get the code:** `git clone https://github.com/LHKwan/Literature-Library.git`, or download
   the ZIP from the green *Code* button and unpack it.
2. **Install the two packages it needs.** With conda (Anaconda, Miniconda or Miniforge):

   ```
   conda env create -f library_tools/environment.yml
   ```

   or without conda: `python -m pip install pypdf pypdfium2`.
3. **Start it:** double-click `Open library.bat` (Windows) or run `./open-library.sh`
   (macOS, Linux). The library opens in your browser. Closing the page stops the app.

The repository folder is itself an empty library: put PDFs into `papers/` and press
*Rescan folder*. To try it first with six fictional papers:
`python library_tools/build_library.py examples/demo --serve`.

### I already have a folder of papers

Keep the program where you cloned it, and point it at your folder once:

- **Windows:** drag your folder (e.g. `Documents\Papers`) onto `Open library.bat`.
- **macOS, Linux:** `./open-library.sh ~/Documents/Papers --remember`.

A library keeps its PDFs in a sub-folder called `papers/`, and each folder inside
`papers/` is a project. If your folder has no `papers/` yet, the app lists what it will do,
then asks *Make Papers a library? [y/N]* in the black window (terminal):

- your loose PDFs move into `papers/`;
- each sub-folder that holds PDFs moves into `papers/` whole, and becomes a project;
- sub-folders without PDFs stay where they are;
- the app adds `library.bib`, `library.html`, `notes/` and `library_tools/` (its data)
  next to `papers/`.

Files are moved, never changed or deleted. The first scan looks every paper up online
(about 5 seconds per paper). Before it renames them to `Author2024_Short_Title.pdf`, it
shows the new names and asks once; *Settings → File names* changes this later. From then
on, double-clicking `Open library.bat` (or `./open-library.sh` without a folder) opens your
library.

If the folder itself is already called `papers`, the app takes it for the papers folder of a library and asks
for the folder around it. Put it into a folder of its own first (e.g. `Library/papers`), and give the app that one.

The app uses the same address each day (`http://127.0.0.1:8765/`, or the next free
port if that one is busy), so a bookmark keeps working in the browser that the app opened.

## Everyday use

| To… | Do this |
|---|---|
| Add a paper | Put the PDF in `papers/` (a sub-folder is a project) and press *Rescan folder*, or use *+ Add paper* with an arXiv link, a DOI, an ISBN, or a title and author. |
| Add a thesis, talk, lecture notes, data set | *+ Add paper → Enter it by hand…*: choose the kind, and the form asks for what its citation needs. |
| Add a paper that another one cites | In the reader, hold the mouse over the reference and press *Add to library…*. |
| Get the PDF of a paper without one | Its *Details*: *Download PDF from arXiv* or, for a paper that is not there, *Find a free PDF* (open-access copies only). |
| Add many papers at once | *Import list*: paste links, DOIs, arXiv IDs or titles, one per line; headings become topics (format in the [user guide](library_tools/README.md#adding-papers)). |
| Move from Zotero or Mendeley | *Import list → Choose the exported folder…*: papers, PDFs, notes and keywords ([how to export](library_tools/README.md#from-zotero-mendeley-or-a-bib-file)). |
| Read and annotate | Click a title. Highlight, comment or draw: each is saved into the PDF automatically (or press Ctrl+S). |
| Copy a highlight into your notes | Select it and press *To notes*; or use the list *Highlights and comments* above the notes, one at a time or all new ones. |
| Go from a quote to its highlight, or back | Double-click the quote in the notes, or the highlight in the PDF. |
| Link one paper to another | Type `[[` in the notes and pick the paper. Its *Details* then say *Mentioned in*. |
| Go back to the list | *← Library*, or the browser's Back button. F5 keeps the paper open at its page, and you can bookmark it. |
| See where a link in a PDF leads | Hold the mouse over it for a preview: the reference, the equation, or the whole figure or table with its caption. Click to go there, *↩* to come back. |
| Ask a question | In the reader, open the *Ask* tab (first choose an AI in *Settings*, e.g. Gemini with a free key; see the FAQ). |
| Write a summary | *Details → Summarize with Gemini* (or *with Claude*, or *with claude.ai* by copy and paste: whichever you chose in *Settings*), or *Write a summary* yourself. |
| Get the newest version | A paper labelled *newer arXiv v3* has a newer version on arXiv: *Details → Get v3* downloads it next to yours; tick the box beside it to put the old version in the trash. |
| See errata and retractions | A paper labelled *retracted* or *erratum* has a notice: *Details* links to it, and *Attach its PDF…* keeps the notice with the paper. Search for `retracted` or `erratum` to list them. |
| Hear of new papers on arXiv | *Settings → arXiv watch*: type keywords and authors. Once a day the app looks for new papers and lists them in an *arXiv* tab, to add or dismiss. Off by default. |
| See how papers are connected | The *Map* tab draws which of your papers cite each other, and lists papers that several of yours cite but you do not have. *Details* names the papers a paper cites and is cited by. |
| Sort out copies | The *Duplicates* tab shows each copy's version, size and date, and which one has your annotations. Move the ones you don't need to the trash. |
| Rename a project | Choose it in the *All projects* menu and press *Rename project…*; its folder is renamed too. |
| Rename the library, colour labels | *Settings → Library name*, and *Settings → Colours of reading statuses, projects and topics*. |
| Cite | Press *BibTeX* on a row, or tick several papers and copy all their entries. *Settings* chooses full or short journal names, arXiv numbers for published papers, and accents as LaTeX commands. |
| Write an annotated bibliography | Tick papers and press *Bibliography…*, or choose a project and press *Annotated bibliography…*: the papers with their summaries and notes, as Markdown or LaTeX. |
| Correct an entry | *Details → Correct details…*: title, authors, journal, DOI, key and so on. Rescans keep what you type. |
| Find a paper | Type in the search box, with quotes for an exact phrase (`"skin effect"`); choose *Inside the PDFs* to search their full text. |

The [user guide](library_tools/README.md) explains every feature step by step.

## FAQ

**The browser did not open.** Copy the whole address the black window (terminal) shows, e.g.
`http://127.0.0.1:8765/?key=...`, into your browser. Without the key the library stays closed.

**What are `library.bib`, `library.html`, `notes/` and `library_tools/` in my folder?**
The app's outputs and data: every BibTeX entry, a read-only copy of the page, your notes
(one Markdown file per paper), and the database with previews and backups. Keep them with
your papers (so a cloud folder syncs them too); the program itself stays in its own folder.

**A paper's authors, journal or title are wrong in its BibTeX. Can I fix them?**
Yes: open its Details and press *Correct details…* next to the BibTeX key. Rescans then
leave it as you typed it. The app already repairs the usual Crossref mistakes by itself
(conference editors listed as authors, "A J Daley" for A. J. Daley, missing accents,
"Commun.Math. Phys."). *Settings → Journal names* switches between abbreviated and full names.

**What does "check details" on a paper mean?**
Its sources (Crossref, INSPIRE, arXiv, the PDF or your `.bib` file) disagree, for example about the year, or something in the
entry looks wrong, such as a lost letter. *Details* says what: compare with the paper, then press *It is right* or *Correct details…*.

**Does the app tell me when something goes wrong?**
Yes, also if it cannot put it right. Warnings stay on the card of the task and under *Messages*, a button that appears at the top of
the page while there are new ones. The list also shows what the app changed by itself, such as file names.

**One of my PDFs is my own notes, not a paper.**
Open its Details and choose *Describe it by hand* (it then gets a key and a BibTeX entry) or
*mark it as not a paper* (it stays in the library, no longer labelled unidentified).

**How do I get a free Gemini key for the Ask tab and summaries?**
Open [aistudio.google.com/apikey](https://aistudio.google.com/apikey), sign in with a Google
account, press *Create API key* and copy it. Paste it into the Ask tab or *Settings*. No payment
is needed.

**Where is my key kept? Is it safe?**
On your computer only, in your own user settings: encrypted for your Windows account on Windows,
a file only you can read on macOS and Linux. It is never put in the library folder (so it is not
synced to OneDrive or shared with the library), never kept in the browser, and never shown again:
*Settings* only shows its last four characters.

**Is it really free? How many questions can I ask?**
Yes. Google's free tier allows a few hundred requests a day on the "flash-lite" models the app
uses first, plus a small number on "flash". The count resets at midnight Pacific time. On a long
paper you may also reach the per-minute limit; wait a minute. Your current limits are shown at
[aistudio.google.com/rate-limit](https://aistudio.google.com/rate-limit).

**What does Google see?**
Your question, the paper's text and your earlier questions about it. With a free key, Google may
keep these to improve its products, so don't ask about confidential drafts. *Generate prompt*
copies the same text for a chat on ChatGPT, Gemini or Claude instead.

**Can Claude answer questions and write summaries instead?**
Yes. Choose *Claude* in *Settings* and paste an Anthropic API key from the
[Claude Console](https://platform.claude.com/keys/api-keys) (paid per use, well under a cent per
question or summary with the default model; a claude.ai subscription does not include API use).
Without any key, choose *claude.ai, by copy and paste* in *Settings*: *Summarize with claude.ai*
then copies a prompt to paste into a claude.ai chat; paste the reply back.

**How do I turn the AI features off?**
They are off until you choose an AI in *Settings*; *None* turns them off again. Nothing is then
sent to any AI and no button offers one; the Ask tab's *Generate prompt*
still copies your question with the paper for a chat of your choice.

**How does it know whether I have the newest version?**
arXiv prints the version in the margin of a PDF's first page ("arXiv:1801.00862v3 [quant-ph]
31 Jul 2018"). The app reads it and, about once a month, asks arXiv for the newest version
(many papers in one request). A paper is labelled *newer arXiv v3* when arXiv has a newer
version, and *arXiv PDF* when it has been published but your only PDF is the arXiv one;
*Details* then links to the journal version (journals' PDFs must be downloaded by hand).

**I have two PDFs of one paper. Which one opens?**
The copy with your annotations; if none has any, the journal version, then the newest arXiv
version. That copy also gets the plain file name; the others are named for what they are
(`..._v1.pdf`, `..._arXiv.pdf`, `..._Journal.pdf`). Names you gave files yourself are kept.

**Can I choose the colours of the labels?**
Yes, in *Settings → Colours of reading statuses, projects and topics*: click a colour for any
status, project or topic (*Default* goes back). The text on a label turns white or black,
whichever reads better on that colour. Without a choice, the original colours stay.

**Can I keep my papers in OneDrive and the program somewhere else?**
Yes. Drag your library folder onto `Open library.bat` once (macOS, Linux:
`./open-library.sh ~/OneDrive/Papers --remember`). From then on the launcher opens that folder,
and updating the program never touches your papers.

**Can I use the library on two computers?**
Yes, one after the other, with the folder in OneDrive or Dropbox. The app may stay open on both: it
shows what you changed on the other computer once that has arrived, and says what it was. Changes made
on both at the same time are not merged: both versions are kept, and the app asks
([more](library_tools/README.md#onedrive-dropbox-and-other-cloud-folders)).

**A paper says *unidentified*. What now?**
Open its *Details* and enter its DOI or arXiv ID. Scanned papers without one can't be
identified automatically.

**A paper says *damaged PDF*.** The file is not a whole PDF: usually a download that was cut off,
or a web page (a publisher's "are you human?" check) saved with a `.pdf` name. Download it again
and put it in place of the damaged one; the next *Rescan folder* identifies it and removes the label.
(*password* is no damage: the reader asks for the PDF's password.)

**A LaTeX command in my notes shows in red.** The app does not know it. The usual commands and
those of the `physics` package (`\ket`, `\Tr`, `\expval`, ...) work, also without internet; add your
own `\newcommand`s in *Settings → My LaTeX macros*. For a dollar sign, type `\$`.

**Can other people open my library?**
No. It cannot be reached from another computer, and on a computer that several people use at the
same time (a shared workstation or server) only the person who started the app gets in: each start
makes a new secret key, which your browser receives when the app opens it. Others see a page that
says so. This protects the running app; who can read the *files* depends on where you keep them (see
the [user guide](library_tools/README.md#on-a-shared-computer)).

**Where is my data, and how do I back it up?**
In `papers/` (the PDFs), `notes/` (your notes) and `library_tools/library.json` (everything
else). Back up those three (the last page and zoom of each PDF are in
`library_tools/places.json`); the app also keeps hourly copies of `library.json` in
`library_tools/backups/`. *Settings → Backups of the library* goes back to one of them.

**Are there keyboard shortcuts?**
Press `?` for the list.

**It says "This paper is now open in another tab".**
A paper is open in one tab at a time, so that two tabs cannot save over each other. What you
did in the first tab is saved; *Read it here instead* brings the paper back there.

**How do I update the program?**
`git pull` in the program's folder (or download the ZIP again), then restart the app.

**Equation or reference links don't work in a PDF.**
Some PDFs have no internal links. The reader then guesses them from the text; it only links
numbers it is sure of. In a long PDF they appear after a few seconds. *Settings → Guess links in PDFs that have none* turns this off.

## Known issues

- **A journal's own misspelling of an author's name can stay in the citation.** The app takes the names from
  Crossref, where the publishers register them. It corrects a misspelled surname only if the paper is also on arXiv
  with another spelling, and the first page of your PDF has arXiv's spelling. If INSPIRE has another spelling, the paper
  is marked *check details* when you add it. The app does not look at the journal's
  website: many journals refuse programs, and Crossref's record comes from the publisher anyway. If a name looks
  wrong, compare it with your PDF or the journal's page, and correct it with *Details → Correct details…*.

The other [known issues](docs/technical.md#known-issues) are in the technical notes.

## Documentation

- [User guide](library_tools/README.md): every feature, step by step.
- [Technical reference](docs/technical.md): folder layout, keys, command line, settings,
  network access and privacy, how it works, tests, history.
- [Tests](tests/README.md): what each test file covers.

## Credits and license

Written by Claude (Anthropic) for [LHKwan](https://github.com/LHKwan), who set out what it
should do, tested it on a real library and maintains this repository. Released under the
[MIT License](LICENSE); pdf.js keeps its Apache License 2.0
(see [third-party software](docs/technical.md#third-party-software)).
