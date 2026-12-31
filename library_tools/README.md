# Literature library: user guide

A folder of paper PDFs with an app to browse, read, annotate, tag and cite them. Papers
are identified automatically (arXiv and Crossref), renamed consistently, and cited in their
published version whenever one exists. This guide explains every feature step by step; the
[README](../README.md) shows the main features in pictures, the [questions and answers](../docs/faq.md)
cover what people ask first, and the [technical reference](../docs/technical.md) has the details behind it.

| | |
|---|---|
| ![Hover preview](../docs/screenshots/preview.png) | ![Choosing topics](../docs/screenshots/tag-picker.png) |
| Hovering over a title shows the top of the first page. | Topics: existing tags with how many papers use each. |
| ![Summary from claude.ai](../docs/screenshots/summary.png) | ![Dark mode](../docs/screenshots/library-dark.png) |
| A summary from claude.ai, pasted back. | Dark mode follows the system setting. |
| ![Details of a paper](../docs/screenshots/details.png) | ![Settings](../docs/screenshots/settings.png) |
| *Details*: notes, status, topics, files, summary, and what the paper cites. | *Settings*: library name, journal names, file names, colours, AI. |

## Everyday use

| To… | Do this |
|---|---|
| Add a paper | Put the PDF in `papers/` (a sub-folder is a project) and press *Rescan folder*, or use *+ Add paper* with an arXiv link, a DOI, an ISBN, or a title and author. |
| Add a thesis, talk, lecture notes, data set | *+ Add paper → Enter it by hand…*: choose the kind, and the form asks for what its citation needs. |
| Add a paper that another one cites | In the reader, hold the mouse over the reference and press *Add to library…*. |
| Get the PDF of a paper without one | Its *Details*: *Download PDF from arXiv* or, for a paper that is not there, *Find a free PDF* (open-access copies only). |
| Add many papers at once | *Import list*: paste links, DOIs, arXiv IDs or titles, one per line; headings become topics (format under [Adding papers](#adding-papers)). |
| Move from Zotero or Mendeley | *Import list → Choose the exported folder…*: papers, PDFs, notes and keywords ([how to export](#from-zotero-mendeley-or-a-bib-file)). |
| Read and annotate | Click a title. Highlight, comment or draw: each is saved into the PDF automatically (or press Ctrl+S). |
| Copy a highlight into your notes | Select it and press *To notes*; or use the list *Highlights and comments* above the notes, one at a time or all new ones. |
| Go from a quote to its highlight, or back | Double-click the quote in the notes, or the highlight in the PDF. |
| Link one paper to another | Type `[[` in the notes and pick the paper. Its *Details* then say *Mentioned in*. |
| Go back to the list | *← Library*, or the browser's Back button. F5 keeps the paper open at its page, and you can bookmark it. |
| See where a link in a PDF leads | Hold the mouse over it for a preview: the reference, the equation, or the whole figure or table with its caption. Click to go there, *↩* to come back. |
| Ask a question | In the reader, open the *Ask* tab (first choose an AI in *Settings*, e.g. Gemini with a free key; see the [questions and answers](../docs/faq.md)). |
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

## Starting the app

Double-click **`Open library.bat`** (on macOS or Linux, run `./open-library.sh` in a
terminal). The library opens in your browser. The black window (terminal) that appears
*is* the app. When you are done, just close the library's browser tab: the app
stops by itself about 20 seconds later and the black window closes (reloading the page, or
having a second library tab open, keeps it running). *Quit* stops it at once; a paper that it is just adding by its
number is added at the next start. Everything
you change is saved immediately, including a note you were still typing when you closed
the tab.

`library.html` is a read-only copy of the same page that opens without the app, e.g. to
look something up quickly.

The app tries the same address every day (`http://127.0.0.1:8765/`, or the port it used
last time when 8765 is taken), so a bookmark keeps working in the browser that the app
opened. If no browser window opens, copy the whole address shown in the black window, with its
`?key=...`, into your browser (see [On a shared computer](#on-a-shared-computer)).

**First start with a folder you already have.** Give the app your folder once (drag it onto
`Open library.bat`, or `./open-library.sh ~/Papers --remember`). If it has no `papers/`
folder yet, the app lists what it will move (loose PDFs, and sub-folders that hold PDFs,
which become projects) and what stays (sub-folders without PDFs), and asks before moving
anything. Its first scan shows how far it is, then the new file names and asks once before renaming. PDFs in
other folders beside `papers/` are not part of the library: the page and the terminal say
which, so you can move them into `papers/`. While a scan runs, the page shows how far it
is ("12 of 40"). A scan looks every paper up online, about 5 seconds each. Files are moved, never changed or deleted.
If the folder itself is already called `papers`, the app takes it for the papers folder of a library: put it into a
folder of its own first (e.g. `Library/papers`), and give the app that one.

**Settings** (the button next to *Quit*) holds, in this order:

- **Library name**: the heading of the page and the name on the browser tab (the folder's
  name when empty). Kept in `library.json`, so every computer and browser shows it.
- **Journal names**: abbreviated (*Phys. Rev. B*) or full, in BibTeX and the list.
- **BibTeX: add the arXiv number to published papers** (on) and **BibTeX: write accents as
  LaTeX commands** (off; see *Citations*). Both are kept in `library.json`.
- **File names**: how rescans name the PDFs of identified papers: *Author2024_Title.pdf,
  but keep names I give a PDF myself* (the default: rename a PDF in your file manager and
  the app leaves that name alone), *for every PDF*, or *Keep all file names as they are*.
- **My LaTeX macros**: your own `\newcommand`s for maths in notes and summaries.
- **arXiv watch**: which subjects, words and authors to look for once a day (see *New papers on arXiv*).
- **Save highlights, comments and drawings automatically**, **Open each PDF where I last
  left it** and **Guess links in PDFs that have none** (all on; kept in this browser; see
  *Reading a paper*).
- **Colours of reading statuses, projects and topics** (see *Shapes and colours*).
- **Backups of the library**: goes back to an earlier copy of `library.json` (see *Backups*).
- **AI for the reader's Ask tab and for summaries**: *None* (the default), *claude.ai, by copy
  and paste*, Gemini or Claude, with its key (see *Ask about the paper*). Kept by the app on
  this computer, not in the browser.
- At the bottom, the list of **keyboard shortcuts** (also: press `?`) and the program's
  **version**, to name when you report a problem.

Every change takes effect at once.

## Reading a paper

Click a paper's title. The PDF opens on the left and its notes on the right (the *Details*
tab there has its tags, status and files); drag the bar between them to resize, and press
*← Library* to go back. The **›** button folds the notes panel away to a thin strip so the
PDF takes the full width (click the strip to bring it back; the choice is remembered).

The reader is a page of its own, with the paper and the page number in the address:

- the browser's **Back** button returns to the list, and Forward to the paper;
- **F5** keeps the paper open at the same page;
- a **bookmark** opens the paper at the page you were on.

Ctrl-click the title, or use *Open in new tab*, to open the reader in a browser tab of its
own, full width; highlights, notes and *Save to library* work there as well. (*Open* under
*PDF* in *Details* shows the file in the browser's own viewer, which does not save into the
library.)

After clicking a link in a PDF (to an equation, figure or reference), **↩ Back** in the
toolbar, Alt+←, Backspace or (in Edge and Chrome) the mouse's back button returns to where
you were. (Backspace is there for keyboards where Alt+← is remapped; it does nothing while
you type, or while a highlight or drawing tool is on.)

**Hold the mouse over a link** to an equation, reference or figure to see the place it leads
to in a small window, without leaving your page.

A PDF opens at the page and zoom where you last left it, also in another browser or on another
computer with the same library. To have every PDF open at its first page instead, switch this
off in **Settings** (this switch is kept in the browser).

A paper is open in one tab at a time, so that two tabs cannot save over each other. If you
open it in a second tab, the first saves its work and says *This paper is now open in another
tab*; **Read it here instead** brings it back.

**Esc** closes what is open in the PDF first (a menu, the preview of a link, the find bar, a highlight or drawing
tool, marked text), and then the reader. The PDF takes the keyboard when it opens: arrows, Page
Down and Ctrl+F work at once.

The reader is Firefox's PDF viewer (pdf.js), with its search, page thumbnails and outline
(left button). Its toolbar can **highlight** text, add **text** boxes, **draw** and add
images. To **comment**, highlight some text (or select a drawing or text box) and press
the speech-bubble button that appears next to it; the speech-bubble button in the toolbar
lists all comments of the paper, also those made in other PDF programs. With the highlighter
on, drag along a line of text; you may start just beside it, and go on over a page break (each
page then gets its own highlight, without footnotes, running heads and arXiv's stamp in the margin; a caption between two columns is
left out too). In a narrow window,
*Text box* and *Image* are in the » menu. (Away from text, as on a figure,
it draws a freehand band.)

Each finished highlight, comment or drawing is written into the PDF file itself about a second
later ("Saved automatically ✓"), as standard PDF annotations, so Acrobat, Foxit and other
readers show them too. *Save to library* (or Ctrl+S) saves at once and switches the highlighter
or drawing tool off; an automatic save leaves it on, so you can go on highlighting. Pencil strokes form one
drawing until you pause for five seconds; then it is saved. What is
safe when you leave:

| When you… | What happens |
|---|---|
| go back to the list (*← Library*, Back, Esc) | Everything is saved first, also a drawing you have just made. |
| see "Saved automatically ✓", then close or reload the tab | Nothing is lost. |
| close or reload the tab within about a second of a change | The browser asks whether to leave. Stay for a moment and it is saved; leave, and that last change may be lost. |
| close the tab with a comment box still open | The text in the box is lost: press *Add* first. |

In a small window the button is called *Save*, and it is blue while something is not saved yet.
If a save fails, the toolbar says "Not saved" with the reason and keeps *Save to library* active. The
PDF may be renamed or moved in your file manager while it is open: the app finds it again.
With **Settings → Save highlights… automatically** off, only *Save to library* saves the PDF (*To notes*
writes your notes, not the PDF), and the app asks before you leave with unsaved annotations. If another
program changes the PDF meanwhile, the reader says so; saving then keeps both versions.

**Copy highlights and comments into your notes.** Select a highlight and press *To notes*
beside it, or open *Highlights and comments* above the notes: it lists all of them in this PDF, also
those made in other programs, each with its own *To notes*. *Add 3 new to notes* copies the ones
not copied before. Each becomes a quote with your comment below it and a link to its place in the PDF:

```markdown
> “The gap closes at the transition.” ([p. 5](#page=5&at=54,431,292,467))

Compare with the numerics in Fig. 3.
```

- What you wrote in the notes is never changed. The copy goes to the cursor if the typing box is
  open, else to the end; it is ordinary text that you can edit or delete.
- A copied highlight is remembered, so it is not offered as new again, even if you deleted the
  copy. *In notes ✓* copies it once more if you want. A comment you add or change later is offered
  by itself (*Add comment*).
- The link works here in the app; in other Markdown editors it does nothing.
- Words are copied as they are stored in the PDF: formulas usually come out garbled, and a scanned page
  has no words to copy (a comment on it can be copied).

**Jump between a quote and its highlight.** Where you jump to lights up for a moment.

| Double-click… | What happens |
|---|---|
| a quote in the notes (or click its *p. 5*) | The PDF goes to the highlight. **↩ Back** returns to where you were. It also works from the notes in the list of papers, which opens the PDF. |
| a highlight in the PDF | The notes scroll to its quote, also in the open typing box, whose cursor stays where it was. If you copied it more than once, each double-click goes to the next copy. |
| a highlight that is not in your notes | The app says so, with *To notes* beside the highlight. |

You can edit a quote as you like: the numbers after `at=` in its link are the place in the PDF, so keep the link. Quotes
copied before December 30, 2026, have only the page; they are found by their words, and if no highlight clearly
matches, you get the page. If you deleted the highlight, you get the place where it was, with a message. To
change the colour of a highlight or delete it, turn the highlighter on and click it. In the typing box, a
double-click selects a word, as usual.

**Ask about the paper.** The reader's *Ask* tab (next to Notes and Details) answers
questions about the open PDF. Choose who answers under **Settings → AI for the reader's Ask
tab and for summaries**:

- **Gemini (Google): free.** Open [aistudio.google.com/apikey](https://aistudio.google.com/apikey),
  sign in with a Google account, press **Create API key** and copy it (no payment needed).
  Paste it into Settings, or into the Ask tab once Gemini is chosen.
- **Claude (Anthropic): paid per use.** Create a key in the
  [Claude Console](https://platform.claude.com/keys/api-keys) (an API account with credit,
  separate from a claude.ai subscription) and paste it into Settings. With the default
  model (Claude Haiku 5.5) a question about a paper costs well under one US cent.
- **None** (until you choose another). No AI is asked and no button offers one; the tab still
  makes a prompt (below) for any AI chat.
- **claude.ai, by copy and paste.** The same, and *Details* offers *Summarize with claude.ai*
  (see *Notes and summaries*).

**Your key is kept safe.** The app stores it on this computer in your own user settings
(`%APPDATA%\LiteratureLibrary` on Windows, where it is also encrypted for your Windows
account; `~/Library/Application Support/LiteratureLibrary` on macOS;
`~/.config/literature-library` on Linux), never in the library folder (so it is not synced
or shared with the library) and never in the browser. Settings only shows its last four
characters; *Replace* and *Remove* are next to it.

Type a question and press *Ask* (or Ctrl+Enter). The paper's text goes along with it, and so
do your earlier questions about the same paper, so follow-up questions work. Answers show
Markdown and LaTeX; *Add to notes* copies a question and its answer to the end of your notes.
The conversation lasts while the reader is open.

The free Gemini key has a daily limit (a few hundred questions with the light "flash-lite"
model, which the app uses first, then "flash"). With a free key Google may keep your
questions and the paper's text to improve its products, so don't use it for confidential
drafts. Anthropic does not train on what is sent through its API.

If the AI cannot answer (a key no longer accepted, the free limit or the credit used up, no
free model left), the tab says why. Press **Generate prompt** (always under the question
box): it copies your question with the paper's text, ready to paste (Ctrl+V) into ChatGPT,
Gemini, Claude or any other AI chat, whose free plans need no key. A paper too long for these
(more than about 120 000 characters) goes in parts: the tab says which pages the prompt holds,
and *Start from page … Copy again* copies later ones. **Settings** can also
name a particular model (for Gemini instead of "auto").

Some PDFs have no clickable equation, reference or figure numbers (the authors did not
use LaTeX's `hyperref` package; arXiv prints what they upload). For those, the reader
finds them in the text itself: "Eq. (3)", "expression (2.1)", "[4, 7-9]", "Fig. 2(b)",
"Table II", "Sec. III", "Appendix B" and "Lemma 3.1" (also Theorem, Proposition, Corollary,
Definition, Remark...) become links to the equation, the entry in the reference list, the
caption, the heading or the statement, and *Back* returns. Hovering shows a picture of the target, as for any link: the one reference, the whole width of an equation, or a figure or table with its caption. They appear a moment after the PDF opens
(in a long PDF, some seconds). Only places it is sure of are linked,
so a few numbers stay plain (citations as superscripts or as "Author (2020)" are not
recognised). PDFs with links of their own are left as they are. To turn this off:
**Settings → Guess links in PDFs that have none**.

Saving only *adds* your annotations to the end of the file (a few KB); the original stays
inside it untouched. So no extra copy is kept: *Details → Remove my annotations* gives back
the original file exactly. (In the rare case a PDF cannot be saved that way, the previous
version goes to the *Removed* tab instead.)

If a paper has PDFs in several folders, only the one open in the reader changes; the menu
at the top of the reader shows which one it is and switches to another. Edited copies stay
one entry with shared notes, also when edited in another program.

**Names swapped outside the app.** PDFs are known by their content: if two files swap names, each
stays with its paper. (Only if they were also edited meanwhile, the app goes by the names.)

**The PDF changes while you read it** (you annotate it in another program, or OneDrive brings
the version from your other computer): within a few seconds the reader shows the new version.
If you have highlights here that are not saved yet, both versions are kept: the other
program's stays as it is, and yours becomes a second PDF, `… (your highlights).pdf`, which the
reader goes on with. The *Duplicates* tab lists the two. *Remove my annotations* is not offered
for a PDF that another program changed, as it would take away that program's annotations too; *Details* says so.

**The file of the notes is renamed or deleted while you read:** the reader says so, and *Find it…* offers to use the renamed file again.

## Adding papers

**+ Add paper** takes a link (arXiv, a journal, INSPIRE), an arXiv ID or a DOI, and downloads the PDF if arXiv or an open-access journal has one.
DOIs of data sets, software and theses (Zenodo, universities) work as well. A large PDF shows how much has arrived. Papers you download by hand go into `papers/` (a
sub-folder is a project); then press *Rescan folder*. You can add the next paper while the last one is
still being fetched; they wait in line.

If arXiv or Crossref does not answer, a paper with a number is not lost: a line at the top of the page says *Waiting to be
added*, and the app tries again by itself (also the next time you open it) until it has an answer. *Try now* asks at once, × takes
the paper off that line.

**From the references of a paper you read.** Hold the mouse over a reference number and press *Add to library…* in the small
window: the paper is looked up by its number or, if the reference has none, by its words.

**A paper without a PDF.** Its *Details* offer *Download PDF from arXiv* or, for a paper that is not
there, *Find a free PDF*. The app then asks Crossref whether the journal published it under an open
licence, and Semantic Scholar for copies in archives, checks that the PDF is that paper, and saves it.
Some journals (those of the American Physical Society, for example) do not give even their free PDFs to
a program: the app says so, and you open the paper's DOI link, save the PDF and drop it on its *Details*.

**Without a number.** Type a title, some of its words with an author's name
(`Kitaev anyons 2006`), or a book's ISBN. The app asks Crossref, arXiv and INSPIRE (which also
knows theses, old preprints and books of physics), and for other books Open Library, and lists what fits; click the
right one. A hit without a DOI or arXiv number opens the form below, filled in, for you to
check. Open Library is a catalogue that anyone can edit, and the year it gives for a title is that of the first edition: compare
such a book with its title page. If one of them does not answer, the list says so: try again a minute later. An ISBN whose
last digit does not fit the others is refused, since it has a typing mistake.

**By hand.** *Enter it by hand…* (in *+ Add paper*, or under the list of hits) opens a form for
what no service knows. Choose the kind first; the form then asks for what its citation needs:

| Kind | Asks for | BibTeX |
|---|---|---|
| Journal article | journal, volume, issue, pages | `@article` |
| Preprint | its arXiv number | `@misc` |
| Book | publisher, edition, ISBN; the names can be its editors | `@book` |
| Book chapter | the book, its editors, publisher, pages, ISBN | `@incollection` |
| Conference paper | the proceedings, volume, pages | `@inproceedings` |
| Thesis | degree, university | `@phdthesis`, `@mastersthesis` |
| Lecture notes | course or school | `@misc` |
| Talk | conference or seminar, place | `@misc` |
| Data set | where it is kept, version | `@misc` |
| Software | where it is kept, version | `@misc` |
| Other, such as a report | published as (*Technical report CERN-95-01*), institution, note | `@misc` |

To take an entry without a PDF out again, press *Delete entry…* in its Details (its notes go to
`library_tools/trash/`). A paper that waits in *Removed* comes back, with its notes and tags, when you add or import it again.

Only the title is needed. To add its PDF, open its Details, press *Attach a PDF…* and choose
*Paper*. *Correct details…* opens the same form later, so you can also change the kind.

**Import list** adds many papers at once from a list you paste, such as a note in Obsidian or
an e-mail:

```
# Quantum jumps
Now
- [Quantum trajectories](https://arxiv.org/abs/1405.6694)
- 10.1063/1.522979
Someday
- arXiv:cond-mat/0407066, 10.1103/PhysRevLett.69.2863

# Non-Hermitian
- https://quantum-journal.org/papers/q-2017-09-19-29/
```

- **Papers.** Links (arXiv, doi.org, INSPIRE, journal pages), DOIs with or without `doi:`, and arXiv
  IDs with or without `arXiv:`, old ones such as `cond-mat/0403310` included. A line can name
  several.
- **Titles.** A line of three words or more without a number, and without papers under it, may be the title of a paper, or a
  reference such as *Wilczek, Phys. Rev. Lett. 109, 160401 (2012)*. It is looked up, and shown as *found by its title* if
  a paper fits surely; if several have that title, you choose which one. Compare these before you import.
- **Headings** become topics of the papers under them. A heading is a line starting with `#`,
  a short line without a paper, or a bullet point with papers indented under it.
- **Reading status.** A line *Now* (or *Next*, *Soon*) gives the status *next*; *Someday* (or
  *Later*, *Maybe*), *Reading* and *Read* (or *Done*) work the same way. It holds up to the
  next heading, unless that is a sub-heading (`##` under `# Now`). A list that starts with
  *Now* and has its topics straight under it also works.

A preview opens before anything is added. There you can untick papers, rename a topic, turn
it into a project or drop it, say that it is the title of a paper after all, and see which papers you already have (these only get the
topics and status). *Lines not used* lists every line that gave nothing, with the reason. No
PDFs are downloaded. Books are not looked up from a list: add them with *+ Add paper*, by ISBN or title. If arXiv or Crossref does not answer, the preview says how many papers
could not be looked up; *Try again* asks for those only and keeps your choices. *Back to the
list* returns to what you pasted, which stays until its papers are imported.

### From Zotero, Mendeley or a .bib file

The same *Import list* dialog takes over a whole library of another program, with its PDFs, notes and keywords.

- **Zotero**: *File → Export Library…* (or right-click a collection → *Export Collection…*), format *BibTeX*, tick
  *Export Files* (and *Export Notes* if you have notes). Zotero makes a folder with a `.bib` file and the PDFs. In the app,
  press *Choose the exported folder…*. The browser may ask whether to "upload" the files: they only go to the app on
  your computer.
- **Mendeley Desktop**: select the papers, *File → Export…*, type BibTeX, then *Choose a .bib file…* in the app. It copies the
  PDFs from where Mendeley keeps them. Newer versions (Mendeley Reference Manager) write no PDFs into the file: attach those by hand.
- **JabRef** and other programs: *Choose a .bib file…*, or the folder that has it if the PDFs are beside it. You can also
  paste BibTeX entries into the box.

A preview shows the papers, whether their PDFs were found and which papers you have already. You choose:

- **PDF names**: *Rename* gives them the library's names (`Kitaev2003_Fault-Tolerant_….pdf`), *Keep their names* leaves
  them as they are, also at later rescans. If *Settings → File names* renames all PDFs or none, that holds here too.
- **Citation keys**: keep those of the file, so that your LaTeX documents still compile, or get new ones such as `Kitaev2003`.
  Papers already in the library keep the key they have, unless you tick *also for … already here*. At the end the app
  lists every paper whose key differs from the file's, with both keys.
- **Project** for all the papers; the PDFs go into its folder. *Groups* of Mendeley or JabRef can become projects.
  Zotero does not write its collections into a `.bib` file: export one collection at a time and give each its project.
- **Topics**: click the keywords that you want as topics. Only tags you gave yourself in Mendeley are chosen beforehand.

The papers appear at once with what the file says. Then arXiv and Crossref are asked about those with a DOI or an arXiv number, a few
seconds each; you can go on working. The others stay as in the file, like entries typed by hand. Papers you have already keep
their data and only get the topics, projects, notes and PDF that they lack, so importing the same file again does no harm.
If the record of the DOI has other authors, another word in the title, another journal, year, volume or page than the file, the record is taken and the paper is marked
*check details*, with what the file says. The same goes for papers you have already. An entry that is another printing of a paper
you have stays beside it, so that its key works in your LaTeX documents. If the number leads to another printing, or to the book instead of your chapter, the file's data stay.
If it leads nowhere, mostly because of a typing mistake, the paper is marked *check details* too.
An author list that ends with "and others" stays that short, with the collaboration that the file names; a full list would be up to
a thousand names for a paper of LIGO or CERN.
Your files in Zotero or Mendeley are only read. The `note` field and links to web pages saved by Zotero are not taken over.

### New papers on arXiv

The app can look for new papers for you. This is off until you set it up: *Settings → arXiv watch →
Set up…*, where you type

- **Keywords**, one per line. A paper is found if one of them is in its title or abstract. Several words on a line
  are a phrase: `spin liquid` finds "spin liquids" and "spin-liquid" too, but not "liquid with spin".
  arXiv is searched in Latin letters only.
- **Authors**, one per line, such as `Alexei Kitaev`. Papers signed "A. Kitaev" are found too.
- **Only in**: arXiv categories, such as `quant-ph, cond-mat.str-el`. `cond-mat` means all its parts; empty
  means all of arXiv. The app suggests those of the papers you have.

From then on the app asks arXiv once a day, when its page is open. The first time it goes back two weeks. The papers
wait in the *arXiv* tab, each with its abstract (click it to read all) and what it was found by:

- *Add…* opens the usual dialog, to choose the folder and topics.
- *Dismiss* takes a paper off the list. *Dismissed*, at the end of the list, has it for 90 days; *Put back* returns it.

*Change…* edits what you look for, or turns the watch off. Your keywords are sent to arXiv, and to nobody else.

## Finding papers

Type in the search box (`/` jumps to it). All the words must appear, in any order;
`"skin effect"` in quotes finds that exact phrase. Accents, capitals and the kind of
apostrophe make no difference: `Diosi` finds *Diósi*, and `Schollwoeck` *Schollwöck*. Initials work
as in a reference list: `White, S. R.` or `S. White` finds *Steven R. White*. LaTeX in notes and abstracts can be
typed as it is written (`\chi`, `W^{II}`) or without its commands (`WII`); `CuO2` finds
CuO₂ however the abstract writes it.

Numbers work too: an arXiv number (`1505.02290`), a DOI or part of it (`PhysRevB.37`), their
web addresses, and for the journals of the American Physical Society the short form
(`PRB 37, 3759`).

The menu beside the box says where to look. For *Year*, `2015-2018`, `2015-` and `>2015` work. *All fields* covers everything but the text of
the PDFs, and includes the comments, sticky notes and text boxes in them. *Inside the PDFs*
searches their text and those comments, also the text of supplementary material and other attachments, and shows the place it found. *Clear filters* resets
the box and all the menus.

## Folder layout

```
Literature/                  (any name)
├── Open library.bat         <- double-click to start (Windows)
├── open-library.sh          <- the same for macOS and Linux
├── library.html             <- read-only copy of the page
├── library.bib              <- every BibTeX entry
├── papers/                  <- the PDFs
│   ├── my-project/          <- one folder per project
│   ├── to-learn/            <- reading that belongs to no project yet
│   └── ...
├── notes/                   <- one Markdown file of notes per paper (Key.md); images/: their images
└── library_tools/
    ├── build_library.py     <- starts the program
    ├── litlib/              <- the program's code
    ├── ui/                  <- the library page (HTML, style, scripts) and reader/links.js
    ├── library_reader.html  <- the library's additions to the PDF viewer
    ├── pdfjs/               <- the PDF viewer (Mozilla pdf.js 6.5)
    ├── mathjax/             <- draws the maths in notes (MathJax 3.2)
    ├── library.json         <- the database: entries, tags, summaries
    ├── environment.yml      <- the Python environment
    ├── cache/               <- page previews and search text (rebuilt if deleted)
    ├── backups/             <- earlier copies of library.json
    ├── trash/               <- PDFs you removed in the app, until you confirm
    └── README.md            <- this guide
```

## Setting up (once per computer)

The app needs Python with the packages listed in `library_tools/environment.yml`. With
Anaconda, Miniconda or Miniforge, open a terminal in `library_tools` and run

```
conda env create -f environment.yml
```

This creates an environment called `literature`, which `Open library.bat` finds by
itself. After switching to Miniconda (or onto a new computer) run the same command again.
To update the environment after `environment.yml` changes:
`conda env update -f environment.yml --prune`.

Without conda, install [Python](https://www.python.org/downloads/) 3.10 or newer, then the packages:

```
python -m pip install pypdf pypdfium2
```

(on Windows, `py -3 -m pip install pypdf pypdfium2` if `python` is not known). If there is no `literature`
environment, `Open library.bat` takes the first Python on your `PATH` that has pypdf, or else the one that `py -3`
starts. Its window says which one it uses.

The packages: **pypdf** reads PDFs; **pypdfium2** draws the hover previews (the top of
page 1, margins trimmed, about 80 KB each) and extracts text for full-text search. Nothing
else is needed. Without pypdfium2 everything except
previews and full-text search still works.

## Ideas behind the app

**Projects and topics.** Every paper can have two kinds of tag. A *project* says which
piece of your work it belongs to: a PDF in `papers/my-project/` belongs to project `my-project`
automatically, and you can add a project by hand (for a paper stored elsewhere, or with no
PDF at all). A *topic* says what it is about (`thermalization`, `tensor-networks`, ...).
To file a paper under two projects, add a project tag rather than a second copy. To add a
tag, click the field in *Details* (or in *Add paper*): it lists the existing ones with how
many papers use each; type to narrow the list, Enter or a click to pick, or type a new name
to create one. Backspace in the empty field removes the last tag. When a paper has a
project and its PDF is in no project folder, *Move it into papers/…/* files the PDF there.
To rename a project, choose it in the *All projects* menu above the list and press *Rename
project…*: its folder, the papers tagged with it and its colour follow. (A project has its
folder's name, spaces included; a topic is one word, so spaces in it become hyphens.)
A convenient habit: put papers you want to read that belong to no project yet in a
project called `to-learn` (their PDFs in `papers/to-learn/`).

**Reading status.** `someday` → `next` → `reading` → `read`, or none for papers that are
not on your reading list. Stars mark papers you find useful.

**Recently read.** The app remembers when you last had each paper open, and at which page. Choose *Recently read* at the end
of the *Any reading status* menu to see the papers of the last 30 days, the latest first, each with the time and page. It appears
once you have opened a paper, and can be combined with the other filters. A paper opens again at the page where you left it.
Nothing of this is in the read-only `library.html`.

**Shapes and colours.** The three kinds of label differ in shape: a reading status is a
solid pill, a project a square-cornered tag, a topic an outlined pill. To give any of them
a colour of its own, open **Settings → Colours of reading statuses, projects and topics**
and click a colour (or the last box for any colour; *Default* goes back). The word on a
coloured label is made white or black, whichever reads better. Colours are kept in
`library.json`, so every computer shows them, the read-only `library.html` too.

**New papers.** A paper that *Rescan folder*, *+ Add paper* or *Import list* finds waits
in a *New* tab (and carries a small *new* badge in the Library list) until you give it a
topic or press its *Done* button; *Done with all shown* clears the tab, or the part of it
your filters show. Setting a status or a star keeps it there. The tab appears only while
it has papers. Papers found by the very first scan of a library do not count as new.

**Several papers at once.** Tick the box at the left of a row to select it; Shift+click a
second box to tick (or untick) every row between them, and the box in the header ticks all
papers shown. A bar then offers *Copy BibTeX*, *Topics…* (add topics to all of them, or
remove one from all), *Set status…*, *Star*, *Bibliography…* (see *Citations*) and, in the *New* tab, *Done*. Ticks stay while you change the filters, so
you can collect papers from several searches; the bar says how many are hidden by the
current filters. *Clear* or Esc unticks all. The read-only `library.html` can tick and copy
BibTeX too.

**Papers without a PDF.** An entry can exist without a PDF (it is labelled *no PDF* and
its title opens the online version). Drop its PDF into a `papers/` folder later and it
attaches to the entry automatically.

**Nothing is deleted behind your back.** If a PDF disappears from `papers/`, its entry
(with notes, tags and summary) waits in the *Removed* tab until you choose: put the PDF back into `papers/`
(under any name), keep the entry without a PDF (it keeps its project), or delete it. A paper that was in the library before it had
a PDF stays in the list, also when that PDF goes. PDFs you remove in the app
go to `library_tools/trash/` first; *Empty trash* deletes all those listed for good. Papers with more than one PDF (identical copies, or arXiv
and journal versions) are listed in the *Duplicates* tab.

**Which copy is which.** For each copy, *Duplicates* shows its version (*arXiv v2*, *journal
version*), size, date, whether it is identical to another copy, and *has annotations* with their
number, including those made in other PDF programs. The first copy is the one that opens when
you click the paper, and it has the plain file name: the copy with annotations, else the journal
version, else the newest arXiv version. The others are named `..._v1.pdf` (an older arXiv
version), `..._arXiv.pdf` or `..._Journal.pdf`, or are numbered. The order is worked out again
at each *Rescan folder*. Names you gave files yourself are kept. Before a copy with annotations
goes to the trash, the app tells you so.

**Supplementary material stays with its paper.** A PDF is taken as supplementary
material (SI) when its first pages say so (a heading such as "Supplemental Material for
...", "Supplementary Information" or "Supporting Information", a publisher line such as
RSC's "Electronic Supplementary Material (ESI) for ...", or figures numbered *FIG. S1*,
*Supplementary Figure 1*), or when its downloaded name is a publisher's SI name
(Nature `..._MOESM1_ESM.pdf`, Science `..._sm.pdf`, Elsevier `mmc1.pdf`, ACS
`..._si_001.pdf`, Wiley `...-sup-0001-...pdf`, `SM.pdf`, `supplement.pdf`, ...). It is kept
with its paper (found by the DOI it carries, or by the paper's title on its first page,
also when the SI was downloaded first) and renamed `Key_Short_Title_SI.pdf` (`_SI2`, ...
for more). It is not counted as a duplicate; the paper's row shows *+ SI*. Open *Details*
to see the paper's *Files*: each file can be marked *supplementary* or *main PDF* by hand
(your choice is kept), and *Separate* turns a file that does not belong into its own entry.
Your notes stay with the paper: quotes copied from that file then no longer lead to its highlights.

**Other files of a paper.** Besides supplementary material, a paper can keep corrections,
your own notes (say, a scan of handwritten pages) or any other PDF. In the paper's
*Details*, press **Attach a PDF…** (or drop PDFs onto its *Files*) and choose what it is:
*Paper* (suggested if the entry has no PDF yet), *Supplementary*, *Correction*, *My notes* or *Other*. The app keeps a copy in the paper's
folder named `Key_Short_Title_Correction.pdf`, `..._Notes.pdf`, `..._Attachment.pdf` (`2`,
`3`, ... for more). A PDF you put into `papers/` that became an entry of its own can join
its paper with **Attach to another paper…** in its *Details* (its notes and topics come
along). The drop-down beside each file changes what it is. The app tells you when a paper
already has the file, or one that reads the same (a supplement downloaded twice); such a
file is marked *same as …* in *Details*.

**Files are recognised by content**, not by name. You can rename or move PDFs freely: the
app follows, and keeps the names you give (unless *Settings → File names* says otherwise).
What else you can do outside the app is in the table of the next section.

## Changes outside the app

Your PDFs and notes are ordinary files, so you, another program or OneDrive can change them
without the app. It cannot prevent that. It looks at each start, at *Rescan folder*, and every
few seconds at the PDF and notes you have open. The usual changes it follows; when a change
could mean two things, it asks and leaves the files concerned as they are until you answer: a
yellow line above the list says so, and **Look…** shows the questions.

| Outside the app | What the app does |
|---|---|
| **PDFs: go ahead** | |
| Put a PDF into `papers/` or a sub-folder | Adds and identifies it, and renames it `Author2024_Short_Title.pdf`. |
| Put a PDF beside `papers/` | A loose PDF is moved into `papers/`; for a folder of PDFs a line above the list says that it is not in the library. |
| Rename or move a PDF, also both at once or while you read it; swap two names | Follows. Notes, topics and highlights stay with the paper, and your name for the file is kept. |
| Rename, move or make a folder in `papers/` | The project gets the new name, also in papers that have it as a tag only. |
| Swap the names of two PDFs, or save one over another | Each paper keeps its PDF, and names that the app had given follow at the next rescan. |
| Highlight, comment, or flatten a PDF in another program | Shows the new version. If the reader had highlights not saved yet, both versions are kept. |
| Move or rename a PDF **and** highlight it before the next rescan | Follows it, and keeps the name you gave it. |
| Replace a PDF with another version of the same paper | Shows the new version. |
| Copy a PDF | Both are listed under *Duplicates*. |
| Delete a PDF or a folder of them | The entries wait in *Removed*, with their notes; put a PDF back and its paper returns. |
| Mark a PDF or a notes file read-only | Leaves it as it is, and says so when you highlight or type. |
| **PDFs: the app asks** | |
| Save **another paper** under the name of a PDF | *It is still …* or *It is another paper*, or the paper of your library that it looks like (also if the old PDF had highlights, which it says). *It is another paper* gives the file an entry of its own; the old paper waits in *Removed*. |
| Swap names **and** edit the files | The same question, naming the paper it looks like. |
| Put a PDF **without your highlights** in place of the one that has them (an older version from OneDrive, a new download) | Warns that highlights or comments are missing now, and where to look for them. |
| Replace a PDF with a cut-off or damaged one | Warns; put a good copy in its place. |
| **Notes: go ahead** | |
| Edit, empty or replace the text of `notes/<Key>.md`, in any editor | Shows the new text. If you typed in the app too, you choose what to keep. |
| Add lines of your own to the header of a notes file (`tags:` in Obsidian) | Keeps them. The lines that the app writes there (title, authors, …) are renewed. |
| **Notes: the app asks** | |
| **Rename** or **delete** a notes file | *Use it as the notes again*, *Leave it alone*, or *I deleted it*. |
| A **second** notes file of a paper (OneDrive's `…-LAPTOP.md`, your own copy) | *Add its text to the notes* or *Leave it alone*. |
| **Better not** | |
| Edit `library_tools/library.json` or rename `library_tools/` | Everything the app knows is there: use the app instead (*Correct details…*). A damaged file is refused with advice; see [Backups](#backups). |
| Use the library on two computers at once | Changes that arrive from the other computer are shown and named, but two changes made at the same time are not merged; see [OneDrive](#onedrive-dropbox-and-other-cloud-folders). |
| Move the library folder while the app runs | Nothing is saved until you close the app and open the folder at its new place. |

A PDF without text (a scanned article) cannot be compared, so another paper saved over it, or
a scan saved over a PDF, is taken for a new version. Every start and every *Rescan folder* also says how
many PDFs were new, moved, changed or gone.

## Notes and summaries

Each paper's notes are a Markdown file, `notes/<Key>.md` (e.g. `notes/Wurtz2020.md`; a key such as `Perez:2020fqn`
is in `notes/Perez-2020fqn.md`, since Windows allows no colon),
created when you first write a note. Write them in the app (they save as you type), or
press *Open in VS Code* and edit the file there: the app shows the new text within a few
seconds. The first time, the browser asks whether to open VS Code; allow it. The few
lines between `---` at the top say which paper the file belongs to; the app rewrites them,
so write below them.

A paper has one notes file however many PDFs it has: an arXiv and a journal copy, or the
same PDF in two project folders, share their notes. If the file changes in VS Code while
you are typing in the app, changes in different lines are joined. If both changed the same
lines, you choose: *Keep both* (one after the other), *Load that version* or *Keep mine*;
nothing is overwritten silently. Until you choose, your text waits in the app, also
when you hide the details or close the reader, and *Quit* tells you about it. Otherwise *Quit* saves
what you just typed, and you can keep typing while *Rescan folder* runs. Notes are searchable (*Summary, notes &
comments*).

**Images.** While you write notes, paste an image with Ctrl+V, for example a figure cut out of
the PDF with the screenshot tool (Windows key+Shift+S), or press *Add image…*. You can also drop
an image file on the notes at any time. It appears under the text; click it to see it in full
size. PNG, JPEG, GIF and WebP images up to 30 MB work. In the text an image is a line like
`![](images/Wurtz2020-1a2b3c4d5e.png)`: write a caption between the square brackets if you
like (maths works), move the line to move the image, or delete it to take the image out. The files are in
`notes/images/` and stay there when you delete the line; delete the file yourself if you no
longer want it. Images also show in VS Code's Markdown preview.

**Links between papers.** Type `[[` in the notes and a list of your papers opens. Go on typing a
key, or words from the title or authors; each paper shows its key, title and the start of its
summary. Pick one with the arrow keys and Enter (or Tab), or with a click; Esc closes the list. The text
gets a link such as `[[Wurtz2020]]`.

- A click on the link opens that paper; the browser's Back returns to the one you came from.
- The linked paper shows **Mentioned in** in its *Details*: the papers whose notes link to it, each
  with the line of the link.
- `[[Wurtz2020|their earlier work]]` shows words of your own, and `[[Wurtz2020#page=5]]` opens page 5.
- If you change a paper's key, or two entries are merged, links with the old key still work here. Your
  notes are not rewritten, so in other programs such a link leads nowhere until you edit it. In your `.tex` files,
  change `\cite{old key}` yourself: `library.bib` has only the new one.
- A link to a key that no paper has is underlined with dashes. Codes such as `[[7,1,3]]` stay plain text.
- These are Obsidian's links too: open the `notes` folder in Obsidian and they lead from note to
  note (a paper without notes has no file there yet).

**The typing box.** *Edit notes* opens it, beside the formatted notes where there is room and
above them otherwise; it grows with the text. *Hide typing box* (or Esc) leaves only the
formatted notes.

**Formatting.** Notes and summaries accept LaTeX: `$...$` inline and `$$...$$` displayed.
An equation with a `\label` gets a number and can be cited with `\eqref`; every note has its own
numbers. A blank line starts a new paragraph, and this Markdown works:

| You type | You get |
|---|---|
| `# Heading`, `## Smaller` | headings |
| `**bold**`, `*italic*`, `~~struck~~`, `` `code` `` | styles |
| `- item` or `1. item`; indent by two or more spaces for a list inside a list | lists |
| `- [ ] to do`, `- [x] done` | tick boxes (change them in the text) |
| a line of cells with a bar between them, then a line of dashes and bars, then more cells | a table |
| `https://...` or `[words](https://...)` | links |
| `[[Wurtz2020]]` | a link to another paper (see above) |
| `![caption](images/x.png)`, or Obsidian's `![[x.png]]` | an image with its caption |
| `> quote`, `---` | a quotation, a line across |

A table looks like this:

```
| Model | $T_c / J$ |
|---|---|
| Ising, square | 2.269 |
```

For a dollar sign type `\$`; prices such as "$5 and $6" stay as they are.

Maths is drawn with MathJax, which comes with the app and needs no internet. Besides the usual
commands it knows those of the `physics` package (`\ket`, `\braket`, `\Tr`, `\expval`, `\comm`,
`\dv`, ...) and `\bm`; where the two differ (`\div`, `\Re`), the usual meaning stays. A command it
does not know is shown in red: define it in *Settings → My LaTeX macros*, as in a preamble
(`\newcommand{\Hil}{\mathcal{H}}`, `\DeclareMathOperator`, `\def`). The macros are kept with the
library and work in notes, summaries and answers. A macro you delete is forgotten when the page
is reloaded. Only `library.html`, the read-only page, loads MathJax from the internet.

New papers get the first sentences of their abstract as a placeholder summary (labelled
*from abstract*). To replace it, write your own in *Details*, or let Gemini or Claude write
it (labelled *by Gemini* or *by Claude*):

- **With the AI chosen in Settings** (one click). With Gemini (free) or Claude (paid, well
  under one US cent per summary) chosen and its key saved (see *Ask about the paper*), the
  button reads *Summarize with Gemini* or *Summarize with Claude* and the app asks it
  itself. *Summarize all ...* does every placeholder in turn; when the limit per minute is
  reached it waits a minute and goes on. Gemini's free limit per day is a few hundred papers.
- **With claude.ai** (no extra cost: it uses your plan). Choose *claude.ai, by copy and
  paste* in Settings, then press *Summarize with claude.ai* in *Details*. The app copies a prompt with
  the paper's details and text to the clipboard; paste it into a new chat on claude.ai, then
  copy Claude's reply and paste it back into the app. *Summarize all ... in one claude.ai
  chat* (under a placeholder) puts every paper that still has a placeholder into a single
  prompt; Claude's reply has a line `=== Key` before each summary, and the app files each
  one under its paper.

In *Write a summary*, Ctrl+Enter saves. Esc closes without saving, but keeps what you typed:
opening the editor again brings it back (until the page is reloaded).

The environment variables `GEMINI_API_KEY` and `ANTHROPIC_API_KEY` still work as keys when
none is saved in Settings.

Claude Code (started in this folder) can also write all summaries at once:

> In library_tools/library.json, replace every summary whose summary_source is "auto"
> with two or three sentences on what the paper does and its key finding, written from
> its PDF in papers/ (or its abstract if it has no PDF); set summary_source to "claude";
> then run python library_tools/build_library.py.

## Citations

*BibTeX* copies a paper's entry and shows it. To copy several, tick the boxes at the left
of the rows and press *Copy BibTeX* in the bar that appears (see *Several papers at once*
above). The box in the header ticks every paper listed, so you can filter first (e.g. a
project) and copy them all.
`library.bib` holds every entry.

**Annotated bibliography.** Tick papers and press *Bibliography…*, or choose a project in the
*All projects* menu and press *Annotated bibliography…* for all its papers. You get one file with
each paper's reference, key, summary and notes, in the order of the list; abstracts can be added. A
summary that you did not write is marked *from the abstract*, whose first sentences it is. A
preview shows the text, then *Copy* or *Download* it:

- **Markdown** for Obsidian, VS Code or GitHub. Headings of your notes go below the paper's title,
  and links that work only in the app (`[[Key]]`, `[p. 5](#page=5)`) become plain words. Your macros from *Settings*
  that the notes use stand in a formula at the top, so that other programs know them too.
- **LaTeX**, a document that compiles by itself, also on Overleaf. It has your macros from
  *Settings* and loads the packages that your formulas need. A formula that is not complete (say, a
  missing brace or an `&` outside a matrix) is printed as you typed it. GIF and WebP images are only named, since LaTeX cannot show them.

If the notes have images, *Download* gives a ZIP file with the text and the images, which Overleaf
takes as it is (*New project → Upload project*). Nothing in the library changes.

- Keys are `FamilyYear`; a second paper by the same first author in the same year gets
  `FamilyYearb`, then `c`, ... (its notes file is `notes/FamilyYearb.md`).
- A key always means the same paper, so citations in your old `.tex` files stay right:
  keys never change, and a deleted paper's key is never given to another paper (adding
  that paper again gives it back; one typed by hand is known by its title, first author and year). The one exception: if you correct a wrong match
  (*Wrong paper?*), the paper gets a key for its real first author and year (it stays if the authors are the same), and the app
  tells you. A key you chose yourself stays.
- Of more than 50 authors, the entry names the collaboration and the first author, then `and others`,
  which prints as *et al.*; Details has them all. An issue number is given only where there is no volume.
- Published papers give `@article` (author, title, journal, volume, pages, year, DOI),
  books `@book`, preprints arXiv's `@misc` with `eprint`. Theses, chapters, talks and data
  sets: see the table in *Adding papers*.
- Published papers that are also on arXiv carry their arXiv number too (`eprint`,
  `archivePrefix`, `primaryClass`). Styles such as REVTeX's and biblatex print it, others
  leave it out. *Settings → BibTeX: add the arXiv number…* switches it off.
- Accents are written as they are (`Schollwöck`), which biblatex/biber and current LaTeX
  read. For an older BibTeX setup, or a style that shortens names itself (`alpha`), *Settings → BibTeX: write accents as LaTeX commands*
  gives `Schollw{\"o}ck`, and `--` for a dash. A few letters (ą, đ, þ) then need
  `\usepackage[T1]{fontenc}` in your document.
- *Check before you cite* names papers whose record at the journal has a visible fault, such as a lost letter
  or a missing formula. Compare them with the PDF, and put them right with *Correct details…*.
- Preprints get published over time. Each preprint is checked for a published version
  about once a month, when the app starts or you press *Rescan folder*; it then switches to
  the journal citation, keeping its key, tags and notes.
- **Is your PDF the newest version?** arXiv prints the version in the margin of a PDF's
  first page ("arXiv:2004.09812v2"); the app reads it, and Details shows it next to the
  file (*arXiv v2*). About once a month it asks arXiv for the newest version (many papers
  in one request). When arXiv has a newer one, the paper is labelled *newer arXiv v3* and
  Details offers *Get v3*: the new PDF is saved next to yours, which stays, with any
  highlights and notes, until you move it to the trash. Tick *and move v2 to the trash* to
  do both at once (a PDF with annotations always stays). A published paper whose only PDF is
  the arXiv version is labelled *arXiv PDF*, and Details links to the published version
  (journals' PDFs must be downloaded by hand).
- **Was the paper corrected or retracted?** The app looks for notices when you add a paper and
  about once a month after that, at a rescan. The list shows the gravest one (*retracted*,
  *partly retracted*, *expression of concern*, *erratum*, *correction* or *addendum*), and
  Details lists them all, with the date and *Open the notice*. Copying the BibTeX of a paper that was
  retracted, or has an expression of concern, says so. If Crossref did not answer, Details says that the
  paper is *not checked yet*. To keep an erratum with the
  paper, save its PDF from the journal and press *Attach its PDF…*; the label then becomes
  *+ correction* (*correction only* if you have no PDF of the paper itself). The app says so if the PDF does not name the paper. Search for `retracted` or `erratum` to list these papers. "The journal
  corrected this paper online" means there is no separate notice: a PDF downloaded before that
  date has the old text. Your PDFs are not touched, and nothing about a notice is written into
  the BibTeX. No label means that no notice was found, not that there is none: a few publishers
  do not register theirs.
- Journals often register a paper (its DOI) as soon as it is online, before it is in an
  issue; until then it has no volume or page (article) number, and its citation has only
  the journal and DOI. Such papers are labelled *volume pending* and checked again every
  week until the numbers appear. (SciPost Lecture Notes and Codebases have no volumes and
  are never labelled.)
- Journal names are abbreviated (*Phys. Rev. B*); *Settings → Journal names → Full* writes
  *Physical Review B* instead, in BibTeX, `library.bib` and the Journal column.
- PDFs from Quantum, which publishes the arXiv version itself, count as the published paper.

### The map of citations

The *Map* tab shows how your papers hang together.

- **A line** joins two papers when one cites the other. Papers that share many references lie close
  together, also without a line. **The larger a dot**, the more of your papers cite it. A dot has
  the colour of its project, if you gave it one in *Settings*.
- **Click a dot** to see what it cites (blue) and what cites it (orange), and its closest papers by
  shared references. *Open* opens it. Click it again, or *← Back*, to see the whole map.
- Drag to move the map, turn the mouse wheel to look closer: more names appear. *Fit* shows all of it.
- **The search box and the menus above choose the papers**: pick a project or a topic to see only its papers, drawn anew. If none of them has a link, they are drawn as dots.
- A map with many lines draws them faint. Point at a dot to see its own.
- **Often cited, not in your library** lists papers that at least 3 of yours cite (or 3 of the papers shown,
  when you choose a project). Point at one to read its abstract. They are suggestions: nothing is added unless you press *Add…*.

When you open the tab, the app fetches the reference lists it does not have yet, 25 papers at a time; a
list is fetched only once. They come from Semantic Scholar, Crossref and INSPIRE together, which are asked by DOI or arXiv
number. A free service can be busy: the app then uses the others, and asks it again when you open the map on another day.
The tab says which lists are not fetched yet, which may be incomplete because a service did not answer, and which
papers have no list anywhere. Lists can also miss a reference, so a missing line
does not prove that a paper is not cited.

*Details* of a paper has the same papers, under *Cites* and *Cited by* (in `library.html` as names, not links).

### When the sources disagree

Crossref, which has what the publishers register, is not always right. So each paper that you add or import is
compared at once with INSPIRE, with the journal reference on arXiv and with the first pages of its PDF. If none of them
confirms a volume, page, year or list of authors, and one says something else, the entry gets the badge **check
details**, and *Details* names both: "year 2015 (INSPIRE: 2014)", for a book also when its DOI is that of a later reprint. The app does not choose for you, since the others are
wrong about as often. Compare with the paper, then press *It is right*, or *Correct details…* to change it. To see all
such papers, search for `check details`. The first pages of the PDF are also compared with the spelling of
the names and of the title, and they show when the PDF is only the paper's supplement. Papers that INSPIRE does not have, mostly outside high-energy physics,
astronomy and their neighbours, are compared with arXiv and the PDF only.

The same badge names what looks wrong by itself, even if the app has nothing to correct it with: a letter lost by the
publisher ("Schr?dinger"), a formula without its end, a title in capitals, an author listed twice, and a name, title or number
that the app saved or wrote into `library.bib` otherwise than it was registered. A preprint is marked too if the same
authors have a journal paper with nearly the same title: press *Wrong paper?* and give its DOI if it is the one.

Many conferences (NeurIPS, ICLR, ICML…) give their papers no DOI, so the app finds only the preprint. It asks Semantic Scholar
where a preprint appeared and marks it, for example "cited as a preprint (Semantic Scholar: International Conference on Machine
Learning)". To cite the conference, press *Fill in the conference…* in *Details*: the form opens as a conference paper with the name, year
and pages that Semantic Scholar has (often without pages). Compare it with the conference's page and save. Books found in Open Library are marked as well, since anyone can edit that catalogue: compare them with the title page.

With a natbib style, load the package `url` or `hyperref`: without it, LaTeX stops at a DOI that has an underscore.

An entry marked **not complete** was added while Crossref or arXiv did not answer, so it may still lack its journal. The app asks
again by itself while it is open, and at once when you press *Rescan folder*; the mark goes when both have answered. The same goes for
errata and for conferences that could not be looked for.

### Messages: what the app could not do, or did by itself

If something goes wrong, or the app is not sure, it says so. The card of a finished task then stays open with its warnings, and
the button **Messages** appears beside *Settings* until you have looked at them. *Settings → Messages* opens the list at any
time. Tick *Also what it changed by itself* to see renamed files, joined entries and other changes too. The last 300 of each
are kept, in `library_tools/messages.json`.

A PDF whose text cannot be relied on is marked at the file in *Details*: **no readable text** (a scan, or signs instead of
letters) or **text has gaps** (a letter is missing throughout). A search *Inside the PDFs* names the papers that it could not search.

### When the details are wrong

The details come from Crossref (the publishers' registry) and arXiv, and some publishers
register wrong data. The app repairs the usual mistakes by itself: a conference's editors
listed as authors (it keeps arXiv's authors), initials stuck to the surname ("A J Daley"),
names without their accents (taken from arXiv or the PDF's first page), "Commun.Math.
Phys.", "Colloquium : ...", TeX such as `{\it ...}` in abstracts, a missing volume for AIP
Conference Proceedings, DOIs in lower case, initials without dots ("A Yu"), a given name
filed under the surname ("Ignacio Cirac, J."), a middle initial that only arXiv has, and
abbreviations such as "Nat Commun", web links that a journal registered in a name, capitals inside a word of the title (dS/CFT, which only
arXiv has right), names in capitals or with a second spelling in Chinese
characters (which LaTeX cannot print), and JHEP and JCAP papers registered with the year as the
volume (they are cited as JHEP **05** (2011) 036), formulas in titles registered as code or twice,
proceedings in PoS, papers for which the journal registered one author only, and surnames of two words cut in
half ("S. Das" "Sarma"). What it cannot repair is listed under *Known issues* in `docs/technical.md`. Papers already in your library are repaired once, at
the next start or rescan, except those you corrected by hand.

Anything else you correct by hand: Details → *Correct details…* (next to the BibTeX key)
lets you change what kind of entry it is, the title, authors (one per line, `Alexei Kitaev` or `Daley, A. J.`; a
collaboration in braces, `{LIGO Scientific Collaboration}`; `others` in the last line gives "et al."), year,
journal and its abbreviation, volume, pages, DOI, link and key (each kind has its own
fields, see *By hand* in *Adding papers*). A DOI typed here is only stored;
to look the paper up by another DOI, use *Wrong paper?*. That one changes the entry only
once the paper is found: with a mistyped number everything stays as it was, and if the number
belongs to another paper in your library, the app asks before it merges the two. The entry is then **locked**: rescans
and checks for a published version leave it as you typed it. *Unlock* (in Details) lets
them update it again. If the paper found is not named on
the first pages of the PDF, the app shows it and asks before anything changes. For a locked
entry, it shows what differs from your details and asks whether to keep them.

A new key moves the paper's notes file with it, and the PDF's name then starts with the new
key (unless you named the PDF yourself, or *Settings → File names* keeps all names). The old key stays reserved for this paper,
so it never names another one (your `.tex` files may cite it); a key that another paper has
or had is refused.

**PDFs that could not be identified.** Their Details take a DOI or arXiv ID, or search by title
and author or ISBN (*Find it*). For your own notes, a thesis or slides, *Describe it by hand*
opens the form: the PDF then gets a key and a BibTeX entry of its kind. Or *mark it as not a paper*: it stays in the library and can be
read and tagged, but has no BibTeX entry and is no longer labelled *unidentified*.

## OneDrive, Dropbox and other cloud folders

The library can live in a synced folder, which keeps it on several computers.

**Program in one place, library in the cloud.** The program can stay in its own folder
(e.g. a clone of the GitHub repository, which you update with *Pull*) while the papers,
notes and `library.json` live in OneDrive. Drag the library folder onto `Open library.bat`
once (or run `build_library.py "PATH\TO\LIBRARY" --remember`): it is remembered in
`library_tools/library_location.txt` next to the program, and every later double-click
opens it. Your data stay in the library folder (`library_tools/library.json`, the cache, the
backups and the trash are kept there); only the program comes from the program folder. If
the remembered folder is missing (OneDrive not running), the app says so instead of
opening an empty library. The app also warns if an older copy of the program is still in
the library folder; delete it, so that you do not start it by mistake.

- PDFs can be "online-only": the app never reads a PDF it has seen before, so it does not
  make the cloud service download them. Opening a paper downloads it, as usual.
- **Two computers, one after the other.** You can leave the app open on both. When the service brings
  what you did on the other computer, the app shows it within about ten seconds, and at once when you come back to
  its page. A yellow line says what is different, e.g. *Changed: Bloch2008 (topics); new: Wurtz2020*; *OK* closes it.
  Let the service finish before you change computers: the app can only show what has arrived.
- If you change something that was changed on the other computer and that your page did not show yet, the app does
  not replace it: it says so, shows the new state, and you decide again. An open *Correct details…* keeps
  what you typed.
- **Both at the same time.** Changes made on both computers before the service has exchanged them are not merged.
  The app goes on with the `library.json` that the service chose and keeps this computer's version beside it as
  `library-from-this-computer-….json`; the service may keep one too (e.g. `library-LAPTOP.json`). The yellow line then
  asks, and **Look…** shows which papers differ. Make the few missing changes again and delete the second file; or
  close the app on both computers, and give the other file the name `library.json`.
- While a long task runs (a rescan, an import), the app cannot take over another version. The one that arrives
  then is kept as `library-from-elsewhere-….json`, with a notice.

## Safety of downloads

Every PDF the app downloads is checked before it is saved: one from arXiv must come from
arXiv itself (not a redirect elsewhere), a free one from a website over https and name the paper on its
first pages; it must be under 200 MB, be a complete PDF that opens
and has pages, and contain no JavaScript, launch actions, attached files, rich media or
form submission (a paper needs none of these, and some PDF readers would run them). A
download that fails a check is not saved, and the app says why. PDFs saved from the
reader are checked to be complete PDFs. The reader itself runs no scripts in PDFs.

## Backups

`library.json` (tags, summaries, dates) and `notes/` hold everything that cannot be
recreated. A cloud folder keeps the version history of both; the app also keeps the newest 30
copies of `library.json` in `library_tools/backups/`, the last one of each day for a month and of each month for a year. It makes at most one an hour (so the changes of the last hour
may be missing in the newest) and always one just before an import from a `.bib` file; and a private Git repository
can hold the database and the notes (not the PDFs, which can be downloaded again).

To go back, open *Settings → Backups of the library* and choose a date. Topics, summaries,
corrections and identifications made since then are undone, and so are this library's settings (name, colours, LaTeX
macros, citations). *Remove my annotations* still works afterwards. PDFs, their names and the text of your notes are not touched. Papers added since then stay as they are, with key and notes, if they have a PDF; those without a PDF leave the list, and the app names them. A paper that has your highlights or a new file name since then keeps its PDF and notes. The present state is kept as a backup, so you can return to it.
The list says how each backup differs from now (topics, status, details…); of several that differ in nothing, one line stands for all. The state you left is kept as a backup too, to go forward again; the one
marked *as it is now* is what you went back to, and *before you went back* marks the state you left.

The library folder, with its backups, can be moved between Windows, macOS and Linux: copy the whole folder and open it there with the
program. Avoid `: * ? " < > |` in names you give to files and folders yourself: Windows does not allow them.

If `library.json` is missing at the start, the app goes on from the newest backup and tells you. (To begin anew, remove
`library_tools/backups/` as well.) If it is damaged, see [Troubleshooting](#troubleshooting).

A PDF marked read-only in its file properties is never changed: the reader opens it, and says so
when you try to save highlights in it.

Deleting a paper's entry moves its notes file to
`library_tools/trash/`.

## Command line (optional)

From the library folder, `python library_tools/build_library.py` with:

| Option | Effect |
|---|---|
| *(none)* | Rescan `papers/`, rename, and rewrite `library.html`, `library.bib`. |
| `--serve` | Start the app (what `Open library.bat` does). |
| `FOLDER` | Work on the library in `FOLDER` instead of the one around the script, e.g. `build_library.py ~/Papers --serve`. |
| `FOLDER --remember` | Also open `FOLDER` from now on when no folder is given (giving the program's own folder forgets it). |
| `--refresh` | Fetch metadata again for every paper not marked `locked` (finds new publications). |
| `--add ID --to FOLDER --pdf` | Add a paper by link, arXiv ID or DOI; download its PDF, from arXiv or an open-access journal, into `papers/FOLDER`. A paper that is in the library already gets the folder as a project; its PDF stays where it is. |
| `--dry-run` | Show what would happen; change nothing. |
| `--offline` | Use no network. |
| `--summarize` | Write summaries with the AI chosen in Settings (or the one whose key is set). |

## On a shared computer

The app can only be reached from the computer it runs on, and only by the person who started it.
Each start makes a new secret key. Your browser gets it when the app opens the page, and keeps it as
a cookie until the browser is closed; after that the plain address and your bookmarks work in that browser.
Anyone else who types the address sees *This library is open only to the person who started it*.

- **You see that page yourself?** You are in another browser, or the browser was closed in
  between. Start *Open library* once more: it opens the library that is running. Or copy the whole
  address, with its `?key=...`, from the app's window.
- **Don't pass the address with the key on** while the app runs. After *Quit* it is worthless.
- **Your files are protected by the computer, not by the app.** On a shared computer keep the
  library in your own home or OneDrive folder. On Linux, `chmod 700` on the library folder shuts others out.
- Someone who knows your password, or an administrator, can still see everything.

## Troubleshooting

- **“library.html could not be written”** (or `library.bib`) in the yellow line: another program holds the file, or it
  is read-only. Your change is saved; the file is written again at the next change once it is free.
- **“Your last changes are not saved yet”** in the yellow line: `library.json` itself is held by another program, or is
  read-only. Leave the app open and free the file: it is tried again every few seconds, and the line goes when all is saved.
- **LaTeX says “Command \k unavailable in encoding OT1”**: a Polish letter such as "ę" in a name. Add
  `\usepackage[T1]{fontenc}` to your document.
- **"unidentified"**: the PDF has no arXiv ID or DOI the app can read, and no paper has the title and first author at the top
  of its first page (a scan, a thesis).
  Open *Details*, enter its DOI or arXiv ID, and press *Look it up*.
- **"could not rename ... (open elsewhere?)"**: Windows does not rename a file that is open.
  Close the PDF and press *Rescan folder*.
- **"Could not reach arXiv (or Crossref)"**: no internet. The scan goes on; new papers
  are looked up again at the next *Rescan folder* with internet access.
- **"arXiv is busy just now (too many requests)"**: arXiv or Crossref asked the app to
  slow down, which happens when many papers are looked up at once. The app waits and tries
  again; papers still unidentified afterwards are looked up when you press *Rescan folder*
  a few minutes later. If only one of the two is busy, the app uses what the other one knows
  and completes the entry at a later scan.
- **The page opens while the app is still looking for new papers**: looking papers up online
  can take minutes, so the page opens after a few seconds and a card at the bottom right shows
  how far it is. You can read and take notes meanwhile.
- **"damaged PDF"**: the file is cut off or is a web page saved as `.pdf`. Download it
  again, put it in place of this one and press *Rescan folder*: the label goes. The reader says the same if it cannot open a PDF.
- **"password"** beside a PDF: it opens only with its password, for which the reader asks. You can
  highlight and comment in it as usual (it stays encrypted); search (also for your comments in it), the preview and
  the AI cannot read it. Add its DOI or arXiv ID in *Details*, since the app cannot find them inside.
- **"... is no longer where the app expected it"**: a file was moved or renamed outside
  the app while the page was open. Press *Rescan folder*, then try again.
- **"+ Add paper" says that no free PDF could be downloaded**: only papers on arXiv and
  open-access ones can be. The entry is added; save the journal's PDF into the folder it names and press
  *Rescan folder*. If adding fails (offline, a mistyped ID), the dialog comes back with what
  you typed.
- **A wrong match**: correct its DOI in *Details* (*Look it up* re-identifies it). To stop
  `--refresh` from changing an entry, set `"locked": true` for it in `library.json`.
- **"library.json is damaged"**: usually a hand edit gone wrong. The app does not
  overwrite it: in its window it offers to go on from the newest good backup and keeps the damaged file as
  `damaged-library.json`. You can also answer no and correct the file.
- **"The library app has stopped"** at the top of the page: the page was left open after
  the app stopped (e.g. the tab had been closed and restored). Start the app again.
- **The black window stays open after closing the tab**: harmless; close it yourself (the
  browser did not say goodbye, e.g. because it was closed abruptly).
- **"VS Code is not installed"**: the message names the notes file (`notes/<Key>.md` in the
  library folder) and offers to open it with your default editor instead. If VS Code is
  installed and the link still does nothing, the browser blocked it; open the file by hand.
- **The PDF does not show in the reader**: the file may be damaged or online-only with no
  connection. *Open* under *PDF* in *Details* tries the browser's own viewer.
- **`Open library.bat` cannot find Python, or its packages**: follow what its window says, or see
  *Setting up*. The packages may be in another Python than the one it found: the line it shows
  installs them in the right one. A conda environment is found through conda's own list, wherever
  conda is installed. If it still is not found, `conda env list` (in Anaconda Prompt) shows where the
  `literature` environment is; add that folder's parent to the list in the `.bat` file.

## Starting another library

Either run the program on another folder (`python library_tools/build_library.py
~/Other-library --serve`: it asks, creates the folder with `papers/`, and keeps that library's data in its own
`library_tools/`), or copy `Open library.bat`, `open-library.sh` and, from
`library_tools`, the files `build_library.py`, `library_reader.html`, the folders `litlib/` and `ui/`,
`environment.yml`, this README and the folders `pdfjs/`, `mathjax/` and `data/` into a new folder with the same
layout. Do not copy `notes/`, `library.json`, `cache/`, `backups/` or `trash/`: they belong
to the old library.
