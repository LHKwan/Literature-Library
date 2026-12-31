# Tests

Automatic tests of `library_tools/build_library.py`. They never touch a real library:
each test builds its own small library in a temporary folder (synthetic PDFs, or a copy
of `examples/demo`) and replaces arXiv, Crossref, Gemini and the Anthropic API by local
stand-ins, so they run offline. AI keys and settings go to a temporary folder
(`LITLIB_CONFIG_DIR`), never to your own.

## Running them

From the repository folder, in the `literature` environment:

```
python -m pip install pytest pytest-xdist playwright      # once
python -m playwright install chromium        # once (or use your installed Chrome or Edge)
python -m pytest -n auto              # everything except the slow tests, several at a time (a few minutes)
python -m pytest                      # the same one after another (over 10 minutes)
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
(`.github/workflows/tests.yml`), or only `test_docs.py` when nothing but documents changed.

## What is covered

| File | Covers |
|---|---|
| `test_docs.py` | the documents: links to files, pictures and headings lead somewhere |
| `test_keys.py` | citation keys: clashes, accents and case, retired keys, notes files as taken, corrections, merges |
| `test_scanning.py` | rescans that rename: two byte-identical copies in one folder (at once or later) both kept, no `.renaming` files left, a second rescan changes nothing; *Look it up* with both boxes empty refused; *+ Add paper* of a paper you have downloads nothing |
| `test_cleanup.py` | metadata repairs on the real Crossref and arXiv records of five papers (`data/problem_papers.json`): Kitaev's editors, "A J Daley", Navascués's accents from the PDF, "Commun.Math. Phys." and DOI capitals, "Colloquium :"; TeX in abstracts; journals without volumes; Quantum PDFs; full journal names |
| `test_bibtex.py` | names, abbreviations and DOIs of the second study's papers (real records); look-alikes left alone; arXiv number and LaTeX accents as settings; DOI by hand; the PDF's name follows a new key; older entries repaired once |
| `test_handedits.py` | *Correct details…*: locked against rescans and re-fetches, bad values refused (nothing changed), a new key moves the notes and reserves the old one; a notes PDF given a title; *not a paper* |
| `test_ui_editmeta.py` | in the browser: correcting details and the key, *Unlock*, a taken key refused with the form kept, *Describe it by hand* and *not a paper* for an unidentified PDF, *Settings → Journal names* |
| `test_ui_notes_tab.py` | in the browser: hiding the typing box, its size and place, nested lists, tables, links, captions, labelled equations while typing, a reply pasted from a chat |
| `test_ui_maths.py` | in the browser: maths drawn without internet, commands of the physics package, the same note in *Details* and the reader, own macros and the message for a broken one, dollar signs that are no maths, the notice when MathJax is missing |
| `test_firststart.py` | file names: the first scan of a new library asks once (no keeps names), an existing library is not asked, a name you give a PDF is kept, *all* and *off*; progress reported to the task; PDFs outside `papers/` listed; what making a plain folder a library moves |
| `test_messages.py` | messages in plain words: busy and unreachable services named, moved files, files in use, unexpected errors; damaged PDFs (cut off, web pages) found and marked by a scan; junk PDF titles; *+ Add paper* notices (no arXiv version, failed download, paper kept); a new version saved under the old name not reported missing |
| `test_ui_messages.py` | in the browser: the *damaged PDF* badge, a failed *+ Add paper* reopening the dialog with what was typed, the *Removed* count after trashing a paper's only PDF, the note when maths cannot be drawn offline |
| `test_copies.py` | several PDFs of one paper: annotations counted, best copy first with the plain name (annotated, journal, newest arXiv), names of the others, your own names kept; *Get v3* in place of an old version, never of an annotated one; *damaged* label gone after replacement; a PDF moved and renamed outside the app found again; in the browser, what *Duplicates* shows and the trash warning |
| `test_places.py`, `test_ui_recent.py` | the last page and zoom of each PDF: kept, read back, dropped with the paper, damaged file, nonsense refused; when a paper was read last, and *Recently read* in the browser |
| `test_openaccess.py`, `test_ui_openaccess.py` | free PDFs of papers that are not on arXiv: the journal's version first, only with an open licence, the PDF of another paper or a web page refused, busy and closed services told apart, only websites visited; the button in Details |
| `test_adding.py` | collaborations and braces in BibTeX, subscripts in titles; one of arXiv and Crossref busy; arXiv versions found by title alone or kept with a typed DOI; a title alone is confirmed; failed look-ups in an import; tasks waiting in line; the library usable while a scan asks online |
| `test_ui_adding.py` | in the browser: the pasted list and the choices survive *Try again* and *Back to the list*, two additions one after the other, a refused task gives the text back, *Which one is it?*, the page opening during the first scan |
| `test_reading_lists.py` | pasted lists: what counts as a paper (DOIs, old and new arXiv IDs, journal pages) and what does not, headings, nested bullets, where *Now* ends, a reason for each unused line, papers already here |
| `test_search.py` | search inside PDFs: phrases, apostrophes, accents beside their letters, comments (read once per file), the snippet around the match |
| `test_projects.py` | project names with spaces; renaming: folder, sub-folders, tags, colour, *keep both*; refused names change nothing |
| `test_ui_small_points.py` | in the browser: search by number and formula, Esc and the keyboard in the PDF, *Remove my annotations* at once, pencil strokes saved after a pause, what a rescan found, long topics, a key in the *Model* box, a file dropped in the wrong place |
| `test_ui_search.py` | in the browser: LaTeX, phrases and apostrophes in notes, comments in PDFs, marked snippets, *Clear filters*, *Rename project…*, the import preview |
| `test_network.py` | progress of a large download, a download cut off; busy services: waits on HTTP 429 (and `Retry-After`), a busy host left alone for a while, server errors still give up, a scan goes on online when one paper meets a busy service |
| `test_edits.py` | saving annotations, *Remove my annotations*, identical copies, PDFs changed by other programs, hand-entered DOIs, saving after the PDF was renamed or moved outside the app (or deleted) |
| `test_pdf_safety.py` | `check_pdf` (web pages, truncated files, JavaScript, attachments, launch actions), redirects, download size, arXiv ID checks |
| `test_summaries.py` | summaries by the AI chosen in Settings: Anthropic API and Gemini (fake servers; waiting out the free limit per minute), errors, claude.ai prompts and pasted replies, *volume pending* checks |
| `test_bulk.py` | changing several papers at once (topics, status, star): validation, nothing changed on a bad request, one save, the API; which papers go into and out of the *New* tab |
| `test_supplements.py` | supplementary material: first-page headings (and look-alikes), matched by DOI or title, SI before its paper, `_SI`/`_SI2` names, real duplicates still listed, roles set by hand, *Separate* |
| `test_run7_points.py`, `test_ui_run7_points.py` | what the simulated users found after the streamlining: highlights lost under a known copy, keys of entries typed by hand, Back after a new file name, summaries left with Esc, the prompt pasted as a reply, choices in the import preview |
| `test_run8_citations.py` | what the simulated users found in citations after Tier 3: JHEP and JCAP, article numbers, names in capitals or Chinese characters, formulas in titles, a preprint made an article by hand |
| `test_shared_helpers.py` | helpers used in many places: a free file name, waiting for a file in use, text outside formulas; surnames listed one by one; every address the page calls is known to the server |
| `test_server.py` | the app's web server: token and host checks, which files are served, the API, background tasks, quitting, the library name, AI settings (token needed, key never returned), many connections at once; app lifetime (slow) |
| `test_launcher.py` | which library opens: a folder given, the remembered one (`--remember`) or the program's own; a missing remembered folder, an old program copy in the library; a plain folder of PDFs: left alone without a terminal (saying what would move, and `--yes`), dry run, made a library with `--yes` (sub-folders moved whole, folders without PDFs stay); PDFs outside `papers/` reported |
| `test_open_library_bat.py` | which Python `Open library.bat` uses (Windows only): conda's `literature` first, else one on the `PATH` or `py -3` that has the packages; what it says if there is none; folders with `%`, `&` and accents |
| `test_aiconfig.py` | the choice of AI and its keys: None wins, a saved key makes its AI active, bad values refused, the file private and outside the library, default places per system |
| `test_versions.py` | newest versions: the arXiv version printed on a PDF (real stamp formats), arXiv's newest version, many papers per request, no check offline or for a journal PDF, the badges and notes in the page |
| `test_attachments.py` | attachments set by hand: kinds and their names, attaching from the computer, moving a stray entry or a wrongly filed SI, refusals, the notice for the same attachment twice (also found by a scan) |
| `test_ui_files.py` | the *Files* section: *+ SI* badge, no false duplicate, what each file is (drop-down), *Separate*, *Attach a PDF…* (with the *same as* notice), *Attach to another paper…*, the list and Settings still working after a reload with a *My notes* or *Other* attachment |
| `test_ui_inbox.py` | the *New* tab: Done per paper, for ticked papers and for all shown, a topic takes a paper out, filters, empty tab, read-only page |
| `test_ui_library.py` | the page: star, status, topics, notes (also edited outside), filters, search, *Removed* tab, tick all + *Copy BibTeX*, read-only `library.html`, hover previews, long summaries folded, details opening in place, the library name, the tab icon, notes typed while the app is busy kept through the redraw and saved, Esc in *Write a summary* keeping the text without saving it |
| `test_ui_colours.py` | label colours: default look and shapes, colours chosen in Settings with readable text, kept in `library.json`, bad colours refused |
| `test_ui_picker.py` | the topic/project picker (keyboard and mouse) and the *Add paper* dialog |
| `test_ui_polish.py` | the page: no AI until one is chosen, a choice kept when the page closes at once, the topic menu and a dialog's buttons, reading status in the reader, shortcuts, *Empty trash*, filing a PDF under its project, details scrolled into view, going back to a backup, long papers by pages, named colours |
| `test_backups.py` | backups listed and restored (damaged ones refused), moving a PDF into a project, projects kept without a PDF, the trash, terminal messages for damaged PDFs, pages of a long paper, the version; going back never renames a PDF, a read-only PDF is left alone, a saved one keeps its permissions |
| `test_ui_reader_nav.py` | the reader: folding the side panel, Back after a link in the PDF (button, left and right Alt+Left, Backspace; not with Shift, in the notes or with a drawing tool on), reopening at the last place or not (Settings), the reader in its own tab (and saving there) |
| `test_ui_reader_page.py` | the reader as a page: Back, Forward, F5 and a bookmark, no extra steps left in the history, a double click on *← Library*, page and zoom kept with the library (another browser), the same paper in a second tab and *Read it here instead*, *Save* visible and nothing moving in five window sizes, Esc closing the find bar and a tool before the reader |
| `test_ui_reader_marks.py` | comments made in other programs listed, with no wrong date; a highlight started beside the letters follows the line, freehand away from text; Ctrl+S switches the tool off; a citation link one point high can be clicked; previews of the PDF's own and of guessed links |
| `test_ask.py` | the reader's Ask tab with a stand-in Gemini: picking the newest free model, moving on when one is overloaded, Gemini summaries, earlier questions sent along, another model when one is used up or not free, a key no longer accepted, no connection; in the reader: key setup, answers, Add to notes, Generate prompt when Gemini fails, Settings: *None* keeps *Generate prompt*, Claude chosen and its key saved, the key kept by the app and never by the page; Claude's answers and its errors explained |
| `test_reader_links.py` | links guessed in PDFs without their own: equations (numbers on the right or left), references, figures, tables, sections, appendices, theorems and lemmas; running heads, contents and numbered lists that are not headings; look-alikes that must stay plain (list items, small numbers in figures, codes, intervals, another paper's equations, "Fig. 2." opening a sentence); in the reader: jump, Back, after zooming, PDFs with own links left alone, the Settings switch |
| `test_ui_reader.py` | the reader: highlight, comment, Ctrl+S, comments sidebar, unsaved drawing warning (automatic saving off), *Remove my annotations*, automatic saving (also before closing at once, and of a comment added to, or the deletion of, a highlight already saved), a failed save shown and retried, Esc closing a tool menu |
| `test_ui_select.py` | ticking papers: Shift+click ranges, tick all with filters, ticks kept across filters and tabs, Esc, bulk Copy BibTeX, topics, status, star, read-only page |
| `test_ui_summaries.py` | summaries in the page: claude.ai copy/paste (one, all, from the reader), API summaries, Gemini summaries with a free key, *volume pending* badge |
| `test_note_images.py` | images in notes: file types told by content, one file per image, only images inside `notes/` served; in the browser: Ctrl+V at the cursor, text wins over a picture, undo, dropping with the editor closed, *Add image…*, links that are not shown as images, the read-only page |
| `test_wrong_paper.py` | *Wrong paper?*: a wrong number or no internet changes nothing (library.bib included), a key of your own stays, merging asks first, whole names from Crossref split; also in the browser |
| `test_last_points.py` | The final test run's points: the page while papers are looked up, a moved library folder, identical copies, damaged files, project names, journals known by their letters, titles with formulas or in capitals, notes that follow a new key or a backup |
| `test_access.py`, `test_ui_access.py` | Only the person who started the app gets in: the link, the cookie, the private file for the browser, a second start |
| `test_marks.py`, `test_ui_marks.py` | Highlights and comments copied into the notes: one at a time, only the new ones, a later comment alone, at the cursor, notes changed elsewhere meanwhile, page links, words inside a form, what is remembered through merging and backups |
| `test_ui_jumps.py` | From a quote to its highlight and back: edited quotes, quotes with only a page, copied twice, over a page break, a deleted highlight, one made just now, from the list, a folded panel, the typing box, two PDFs with one name, automatic saving off |
| `test_links.py`, `test_ui_links.py` | Links between papers in the notes: drawn, opened, Back, picked while typing, Mentioned in, old keys, merged and removed papers |
| `test_notices.py` | Errata and retractions: Crossref's records, the titles of Physical Review's errata, asked once a month, quiet when busy or offline, labels and links on the page |
| `test_watch.py`, `test_ui_watch.py` | arXiv watch: off by default, what arXiv is asked, authors with the same initial, days already covered, dismissed papers, a damaged file, arXiv down; its dialog and tab |
| `test_run9_citations.py`, `test_ui_run9_citations.py` | what the second round of 25 December found in citations: HTML in names, "and others" and collaborations of a `.bib` file, dS/CFT, 't Hooft, loose accents, an article made a preprint or a chapter in the form |
| `test_run9_files.py`, `test_ui_run9_reader.py` | what they found in the reader and in projects: PDFs with a password, highlights over a page break, a refused project name, the offer to move a PDF, `--add --to` for a known paper, the Ask tab with copy and paste |
| `test_general_rules.py` | rules in place of lists of single cases: surnames of two words, given names, journal abbreviations, papers without a volume |
| `test_registered_details.py` | what publishers register, in the forms seen in 625 real papers: MathML and doubled formulas, PoS, exchanged or missing authors, page numbers, years, and which old entries are looked up again |
| `test_run10_citations.py`, `test_run10_files.py`, `test_ui_run10.py` | what the second round of the loop found: surnames as INSPIRE has them, editors in proceedings, signs in titles, keys of ADS and DBLP, names of notes files, Greek letters in search, references without a number in a list |
| `test_run11_citations.py`, `test_run11_files.py`, `test_ui_run11.py` | what the third round and the review after it found: tags and formulas in registered titles, names with Jr. or particles, fields of `.bib` files, LaTeX signs in names and journals, faults named in a notice; header lines of notes, files that cannot be read, the trash, papers replaced from outside; the form for software and reports |
| `test_run12.py`, `test_ui_run12.py` | what the fourth round found: second halves of titles, very long author lists, reprints, signs that stop LaTeX, French journals; read-only notes, Windows line ends, Obsidian's images and links, formulas with a missing brace |
| `test_run13.py`, `test_ui_run13.py` | what the fifth round found: reprints and your own DOI, imported editors, order and kinds, names with Jr., a database from another computer, a notes file renamed while you type, formulas that stop LaTeX, macros in Markdown |
| `test_crosscheck.py`, `test_ui_crosscheck.py` | sources that disagree about a paper: volume, page, year, authors, the wrong PDF, a `.bib` file; what confirms a detail, papers taken as right, offline; the badge and its buttons |
| `test_review.py`, `test_ui_review.py` | what the review of all code found: forms of DOIs and arXiv addresses, tags and "<" in titles, letters such as ð, removed papers added again, preprints in a reading list, moves into the same folder, search after files changed hands, images in the bibliography's ZIP, a refused import |
| `test_run14.py`, `test_ui_run14.py` | what the sixth round found: names of swapped PDFs, folders renamed outside, titles changed for the journal, typing mistakes and other printings in a `.bib` file, entries that wait for a service, *Try again* |
| `test_run15.py` | what the seventh round found: spaces left out at a tag, authors that were not registered, journals and authors compared with a `.bib` file |
| `test_run16.py`, `test_ui_run16.py` | what the eighth round found: supplements on arXiv, DOIs that do not exist, a refused question, names like al-Rashid, joined letters, web links in a PDF, a reply that was cut off |
| `test_warnings.py`, `test_ui_warnings.py` | nothing in silence: entries that look wrong by themselves, are saved or printed otherwise than registered, or spelled otherwise in the PDF; PDFs without text; the list of messages, warnings on a task's card, mistakes of the page; an outside change of `library.bib` |
| `test_run17.py`, `test_ui_run17.py` | what the ninth round found: papers added since a backup, conference papers, books, titles of proceedings, a DOI of another paper, initials of journals, keys after *Wrong paper?*, a tall highlight, corrections and Esc |
| `test_run18.py`, `test_ui_run18.py` | what the tenth round found: a missing or damaged library.json, what going back to a backup keeps and tells, half an answer of the services, books from a catalogue, a `.bib` imported again, notes typed in a second tab |
| `test_two_computers.py` (with `two_computers.py`) | a library made under one operating system and opened under another: accents in file names written in another way, other file times; backups, trash, notes and projects; the progress bar of the first scan. GitHub runs `two_computers.py` on real Windows, macOS and Linux machines, each opening the libraries of all |
| `test_run19.py`, `test_ui_run19.py` | what rounds 9 and 10 left open: papers that wait for a busy service, the conference of a preprint filled in, books by title, titles in a pasted list, a reference of a PDF added, the list by keyboard, search by ISBN, quotes with joined letters |
| `test_run20.py`, `test_ui_run20.py` | what round 11 found: names and the newest backup after going back, letters that a service has lost, PDFs without a number, a paper entered by hand and imported again, cards of papers that wait, equation numbers in narrow notes, quotes without the numbers of references |
| `test_run21.py`, `test_ui_run21.py` | what round 12 found: nothing undoes a correction by hand without asking (rescan, import, adding again, *Wrong paper?*), groups among the authors, missing volumes, authors of books by ISBN, PDFs with a drawing made of signs, preprints by hand, what differs in a backup |
| `test_run22.py`, `test_ui_run22.py` | what round 13 found: another paper over a PDF with highlights, parts of names in the wrong place, editors and reprints of books, a misprint in a title, the map, databases of two computers, links of old PDFs that aim beside their target |
| `test_run23.py`, `test_ui_run23.py` | what round 14 found: publishers, editors, "Jr." and collaborations, PDFs of other works with the same title, long questions to Crossref, a drag over the highlighter's colours, footnotes at a page break, tools in a narrow window |
| `test_run24.py`, `test_ui_run24.py` | what round 15 found: titles in capitals, chapters without a kind, journal commands, series, errata from INSPIRE, references without a title, maths before a digit, a second import during the first; a drawing on another page, footnotes and captions in a highlight, a reference that is here already |
| `test_run25.py`, `test_ui_run25.py` | what round 16 found: the arXiv number that INSPIRE knows, a `library.json` that cannot be written, papers being added at Quit, a PDF replaced by another paper, united reference lists, an erratum of another paper, letters from catalogues, journal commands; a pencil line that ends outside its page, a reference list numbered "10.", a sentence over a page break as one quote |
| `test_run26.py`, `test_ui_run26.py` | what round 17 found: a wrong PDF in the trash, the year of the printed book, initials without a dot, a chapter without a year, names and folders changed while a paper is not identified yet, links of the Royal Society of Chemistry; two marks on two pages as two quotes, captions without a full stop, notes that cannot be written |
| `test_run27.py`, `test_ui_run27.py` | a search beside a long task, papers from before arXiv; what round 18 found: signs and formulas in LaTeX, a short or unreadable erratum, a chapter typed twice, a second copy of the notes, a library in a new folder; hits that wait while a form is open, footnote numbers and quotes over two columns |
| `test_run28.py` | a talk with the title of the paper, chapters without pages or year, a paper here by another DOI, footnote marks in names |
| `test_run30.py`, `test_ui_run30.py` | what the full round after #90 found: quotes word for word at the ends of lines and with brackets, editions of a review, names with umlauts and particles, collaborations, a notes file renamed while its paper is open, the list of backups |
| `test_run31.py`, `test_ui_run31.py` | what the second full round found: one title by other people, titles without their formulas or subtitle, an entry completed by its DOI, separating and attaching PDFs with highlights, a PDF changed by another program while highlights are unsaved |
| `test_run32.py`, `test_ui_run32.py` | what the third full round found: a quote of a supplement renamed outside, sister papers in *Wrong paper?*, chapters and ISBNs of a `.bib` file, links to INSPIRE, projects that differ in capitals |
| `test_same_moment.py` | a note or a PDF that another program saves at the very moment the app writes it |
| `test_run8_import.py` | what they found in importing: keys of papers known already, `crossref`, subtitles, letters such as å or ł in paths, a backup before each import, a removed paper that gets its PDF back |
| `test_run8_page.py`, `test_ui_run8_page.py` | what they found on the page: a locked `library.html`, automatic summaries in the bibliography, reference lists not fetched or uncertain, the first PDF of a paper, ISBNs in a reading list, task cards that fold, labelled formulas |
| `test_bibimport.py`, `test_ui_bibimport.py` | `.bib` files of Zotero, Mendeley and JabRef: accents, names, paths of PDFs, broken entries; import with notes, topics, keys and PDF names, importing again, papers known already, services that do not answer; in the browser, an exported folder, a file alone, pasted entries |
| `test_annotated.py`, `test_ui_annotated.py` | Annotated bibliography: notes as LaTeX (compiled, where pdfLaTeX is installed) and Markdown, images in a ZIP file, notes that cannot be read; the dialog for ticked papers and for a project |
| `test_citations.py`, `test_ui_citations.py` | Reference lists: the better one kept, fetched once, busy services asked later, a corrected DOI; which references are the same paper, and which are not; the map with its lines, filters, drag and zoom, suggestions with title and abstract, *Cites* and *Cited by* |
| `test_entries.py`, `test_ui_entries.py` | Entries typed by hand: every kind with its fields, list line and BibTeX, refusals, a change of kind; the form, what was found, unidentified PDFs |
| `test_finding.py` | Search by title and author, ISBN, DataCite; books by their printed ISBN and INSPIRE-only papers among new PDFs; services that do not answer |
| `test_ui_reader_previews.py` | what a preview of a link shows: the whole figure or table with its caption (above or below it), the one reference, an equation in the right of two columns; a section's link leads to the heading, not to the contents |
| `test_tier2_points.py`, `test_ui_tier2_points.py` | The points of the test run after Tier 2: a cited arXiv number, services that do not answer, mistyped ISBNs, names and titles, highlights lost outside the app, renamed PDFs, going back to a backup, retracted papers in BibTeX, references in old PDFs |
| `test_check_run.py` | The check run's points: PDFs that swap names, the named one of identical copies, the trash and your names after going back to a backup, notes in other encodings, a mistyped number of a real paper, braces, links with brackets, chapters and their series |
| `test_ui_check_run.py` | The same in the browser: the question before a number changes a paper, a swap while one PDF is open, captions with brackets, prices, one question at Quit, notes typed while the app is stopped |
| `test_outside_rules.py` | The rules for changes made outside the app: what is followed, and the questions about another paper under an old name, older and damaged versions, renamed, deleted and doubled notes files |
| `test_ui_outside_rules.py` | The same on the page: the yellow line, the questions, the message in the reader, the changes found at the start |
| `test_ui_last_points.py` | The same in the browser: names with initials, years, cards of finished tasks below the header, chatter around a pasted summary, hiding the typing box during a conflict |
| `test_elsewhere.py` | `library.json` changed on another computer while the app is open: taking turns, changes on both sides, an older or half-written version, changes not written yet, tasks that run |
| `test_ui_elsewhere.py` | The same on the page: the yellow line, a click that would replace what came in, an open form, a half-written summary, a topic being typed |
| `test_outside.py` | PDFs changed by another program: never written over, both versions kept each time, half-written files left alone, *Remove my annotations* spares other programs' comments |
| `test_ui_outside.py` | in the browser: a note or PDF changed outside is shown by itself, changes in different lines are joined, *Keep both*, highlights made meanwhile go into a second PDF, an old tab works with an app started again |
| `test_ui_keeptext.py` | typed text is never lost: a conflict outlives hidden details and a closed reader, *Quit* saves first and names what it cannot save, typing goes on while a rescan finishes, a half-written summary survives a redraw |
| `test_ui_lifetime.py` | notes saved when the page closes, the "app has stopped" banner; closing stops the app and 3000-paper speed (slow) |

`helpers.py` makes synthetic PDFs (with real text, without extra packages) and holds the
fake metadata service; `conftest.py` holds the shared fixtures, including `start_app`,
which runs the app on a test library.

## Scripts

`scripts/` holds two maintenance tools (they need `playwright`, and `md2pdf.py` also
`markdown`):

- `python scripts/md2pdf.py README.md README.pdf` renders a README to PDF;
- `python scripts/shots.py` regenerates `docs/screenshots` from an invented library (`scripts/_showcase.py`).

Longer checks before a pull request (comparing the behaviour with an earlier version, random use
with `kill -9`, pressing every button) are in
[`.claude/skills/verify-change`](../.claude/skills/verify-change/SKILL.md). They use `helpers.py`
and the `App` class of `conftest.py`, so run them after changing either.
