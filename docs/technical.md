# Technical reference

The details behind the [README](../README.md): how a library is laid out on disk, how papers
get their keys, the command line and settings, what goes over the network, how the program
works inside, and how it is tested. For step-by-step use of every feature, see the
[user guide](../library_tools/README.md).

## Contents

- [How a library is organised](#how-a-library-is-organised)
- [Citations and keys](#citations-and-keys)
- [Command line](#command-line)
- [Settings and configuration](#settings-and-configuration)
- [Data, network access and privacy](#data-network-access-and-privacy)
- [How it works](#how-it-works)
- [Development and tests](#development-and-tests)
- [History](#history)
- [Known issues](#known-issues)
- [Limitations](#limitations)
- [Third-party software](#third-party-software)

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
│   └── images/                 images in the notes: Key-<piece of the content's hash>.png
└── library_tools/
    ├── build_library.py        starts the program
    ├── litlib/                 the program's code, one module per job (see litlib/__init__.py;
    │                           ask.py: the reader's Ask tab, Gemini and Claude;
    │                           aiconfig.py: which AI, keys kept safely)
    ├── ui/                     the page: page.html, style.css, js/ (one file per area);
    │                           reader/: the reader's own scripts (links.js guesses links in
    │                           PDFs that have none, preview.js shows where a link leads,
    │                           oldnotes.js lists other programs' comments, marks.js reads the
    │                           highlights to copy into the notes, highlighter.js,
    │                           place.js: last page and zoom)
    ├── library_reader.html     additions to the PDF viewer (comments, saving)
    ├── pdfjs/                  Mozilla pdf.js 6.5 (the PDF viewer)
    ├── mathjax/                MathJax 3.2.2 (maths): tex-chtml-full.js and its fonts
    ├── data/                   which Physical Review papers have an erratum; words of authors' names
    ├── environment.yml         the conda environment
    ├── README.md               the user manual
    ├── library.json            the database: entries, tags, summaries, dates, the
    │                           library's name (title) and label colours (colors)
    ├── places.json             last page and zoom of each PDF, and when it was open
    ├── messages.json           what the app warned about or changed by itself (the last 300 of each)
    ├── cache/                  previews, search text and the comments in PDFs
    │                           (rebuilt if deleted)
    ├── backups/                copies of library.json, hourly and before an import from .bib (the newest 30, and daily and monthly ones)
    └── trash/                  removed PDFs, until you delete them for good
```

Your data are `papers/`, `notes/` and `library_tools/library.json`; everything else can be
recreated. They are listed in [`.gitignore`](../.gitignore), so a clone of this repository that
you use as your library does not commit your papers.

## Citations and keys

- Keys are `FamilyYear` (accents removed, e.g. `Muller2021`); a second paper by the same first
  author in the same year gets `FamilyYearb`, then `c`. Keys are compared ignoring case, since
  the notes files share a folder on case-insensitive file systems.
- A key never changes and is never given to a different paper: the key of a deleted entry
  stays reserved, and adding the same paper again gives it back. The one exception is a
  correction (*Wrong paper?*), after which the paper gets a key for its real author and year,
  unless you chose its key yourself or the authors are the same (the journal's version of a preprint).
- Published papers give `@article` (author, title, journal, volume, pages, year, DOI); books
  `@book`; preprints arXiv's `@misc` with `eprint`.
- Journals often register a DOI before the paper is in an issue; such papers are labelled
  *volume pending* and checked weekly until the volume and page appear. A paper of an earlier year
  that has pages but no volume (SciPost Lecture Notes) is complete.
- `litlib/cleanup.py` repairs fetched metadata (`clean_meta`, called at the end of
  `fetch_metadata`): authors appended after arXiv's authors are dropped (proceedings that
  deposit their editors as authors), initials are split from surnames, accents are taken
  from arXiv or the PDF's first page, spacing in titles and journal abbreviations is
  tidied, journals without a Crossref abbreviation get one word by word after ISO 4 (`litlib/journals.py`;
  `JOURNAL_ABBREVIATIONS` holds only the journals that go by another short name, such as JHEP and EPL),
  TeX in abstracts becomes text outside `$...$`, a missing volume is read from AIP's URL or
  arXiv's journal reference, and the DOI keeps the capitals of the PDF or arXiv. Names are
  repaired in `litlib/names.py`: a given name is moved out of the surname only if it is hardly ever
  a surname ("J." + "García Ripoll" stays), a surname cut in two ("S. Das" + "Sarma") is put together, and "Yu" counts
  as an initial only among undotted single letters. Which words are given names, and which begin a surname of
  two words, is counted, not listed by hand: `scripts/author_names.py` writes `data/author-names.txt` from INSPIRE's
  list of authors (`litlib/nametable.py` reads it). Names that you typed as "Family, Given" are left as typed.
  Where a word may be a middle name or the start of the surname (`names.is_doubtful`), and for proceedings that arXiv
  does not have (some list the volume's editors as authors), INSPIRE is asked for the paper's authors (`_with_whole_names`).
  Formulas in titles come as MathML or as Springer's doubled TeX (`litlib/formulas.py`). JHEP and
  JCAP papers get volume (the month), page and year from their DOI (`monthly_numbers`), and a title keeps the
  formulas that arXiv or an imported `.bib` file has when it otherwise reads the same (`title_with_maths`). A name in braces, or one that ends with
  "Collaboration", "Consortium", "Group" or "Team", is one family name (`text.is_group`). Records carry `meta_v`; those below
  `CLEANUP_VERSION` (unlocked) are repaired once by the next scan (`library/repairs.py`,
  asking arXiv for 50 author lists at a time), and those below `REFETCH_VERSION` are fetched
  once more (`_retry`), whether or not that succeeds. A repair that only the journal's record can make
  (`_look_again` in `library/repairs.py`) sends the entry the second way.
- What a publisher registers may hold tags of letters' style, also escaped ones: `text.strip_tags` takes them out
  without parting the word, and `metadata.scripts_to_tex` makes formulas of raised and lowered signs. A title whose
  formula is gone gets it from arXiv (`cleanup.title_with_lost_formulas`). A fault that nothing could mend is named
  in a notice after the scan (`faults` in `library/repairs.py`).
- The DOI that you gave comes before arXiv's. If the DOI that arXiv names is not that of its journal reference (volume and
  first page, `_in_reference`), the printing of the reference is searched for and cited.
- A paper found by its title only, printed more than `REPRINT_YEARS` after its last version on arXiv, is a reprint: the
  arXiv entry is cited (`_find_published`). An imported `.bib` entry keeps a longer title or the last page where the
  journal's record has only their beginning (`_fuller` in `library/bibimport.py`).
- **INSPIRE completes the people** (`litlib/people.py`): editors, "Jr." and collaborations that Crossref does not have. Names that
  differ are not exchanged but marked, see the next point.
- **Sources are compared when a paper is new** (`litlib/crosscheck.py`, `library/checking.py`): the entry as Crossref and
  arXiv gave it, INSPIRE's record (`citations.inspire_records`, 50 papers per request), arXiv's journal reference and the first
  pages of the PDF. A volume, page or year that any second source confirms is taken as right; otherwise it is named in
  `doubts` with what the other source says. The number of authors and surnames spelled a little differently are compared
  with INSPIRE, unless the PDF has the entry's spelling. Nothing is changed by itself: on 625 papers INSPIRE differed in about 2 %, and each side
  was wrong about as often. `sources_for` keeps what was compared, so only new or changed details are compared again, and `agreed` what you
  took as right. An imported `.bib` file is one more source (`file_says`). Locked and hand-made entries are left alone.
- **What looks wrong by itself** is named in the same place (`Library.doubts`), since the app must not pass over it in silence:
  `suspicions.py` looks at the title, names and year alone; `selfcheck.altered` compares what is saved with the raw records of
  Crossref and arXiv, and `selfcheck.misprinted` reads the BibTeX entry back as BibTeX prints it. These two find mistakes of this
  program, not of the sources. Measured for false warnings: 0 of 625 papers for `altered`, 1 of 1084 entries for `misprinted` (a real
  leftover), 3 of 461 for `suspicions`; the spelling on the first pages of 204 PDFs gave none, and it finds about 9 of 10
  one-letter mistakes that were put in on purpose.
- **A missing library.json** is not a new library if there are backups: `_load` goes on from the newest one that can be read (`newest_backup`)
  and `rescued` is told at the first scan. A damaged one is only replaced after a question in the terminal (`offer_backup`).
- **Accents in names**: "é" is one letter, or "e" and an accent; Macs write many file names the second way and find a file by both. `usual_name`
  brings names in `papers/`, `notes/` and `trash/` to the first way as they are read, and renames them on disks that tell the two apart; `spell_names`
  does the same for `library.json` and its backups.
- **Going back to a backup**: a PDF that goes to another entry because of it is noted in `lent`, and notes that two
  papers then share in `notes_joined`, so that going forward again gives each its own back. `_added_since` sorts the papers of now into those that stay, those that the backup has under another entry
  (their notes are copied there) and those that leave the list. A PDF whose `doubt` was answered since stays with the paper you named.
  `named_for` keeps the PDFs' names while the key is the one of then.
- **Conference papers** often have no DOI, so Crossref does not know them. Semantic Scholar is asked for all preprints of the
  library, up to 100 per request and again after 90 days; a venue or DOI that is not arXiv's is named in `venue_says`. It does not
  say volume, the full title of the proceedings or, often, the pages, so nothing is changed by itself: `venue_entry` fills in the form for you to compare.
- **Papers that wait** (`library/waiting.py`): if a service does not answer when you add a paper by its number, the paper and your choices
  are kept in `library.json` (`waiting`). The open page asks again (`catch_up`) after one minute, then after twice as long each time, up to half an hour,
  also for papers that are only half looked up, or not yet checked for errata or a conference (`unfinished`).
- **Titles in a pasted list** (`finding.named_in`): a line counts as a paper only if a title is the same, or if the line has the first author with
  the title, or with volume and year. If Crossref or arXiv did not answer and only a preprint fits, the line is not decided. Two records with one title and author more than
  three years apart are shown as two: old preprints are sometimes registered again by others.
- **Books by ISBN or title** that neither Crossref nor INSPIRE has come from Open Library, which mixes editions and roles (a series editor among the
  authors; the authors of the edition itself are taken if it has them); they are marked *check details* until you say that they are right.
- **Titles of proceedings and books** are written in full: the journal style applies to series with a volume number only.
- **A preprint that may be printed under another title** is named, not replaced: if Crossref has a paper by the same three or more
  authors, with all the words of one title in the other, the preprint is marked *check details* with that paper's DOI.
- **Messages** (`library/telling.py`): every line said with "!" or "Note:" is a warning, with "~" or "-" something done by itself.
  `settings.say` passes them on, so a new failure needs only such a line to reach the page. An answer that cannot be read counts as
  a busy service, not as "no such paper". Mistakes of the page's own code are reported there too (`38-messages.js`).
- **library.bib** is written by the app. If another program changed it (`cache/library.bib.sha1` has what was written last), its
  version is kept as `library-changed-<date>.bib` and a message says so.
- **A title changed for the journal** is no obstacle: a hit of the search that has the volume (or year), the page and all authors of
  arXiv's journal reference is the paper (`crossref_search`). If nothing is found although arXiv names volume and page, the
  entry is marked *check details*.
- **One author registered** although arXiv, INSPIRE or the imported file name more, and that one among them: their list is used.
- **The year** is that of the journal's issue. If the registry has no printed date, the issue's online date comes before the paper's.
- **DOIs** are read in all their forms by `text.bare_doi` and `pdfs.find_ids`: in a publisher's address (without its ending, such
  as `/full` or `.pdf`), with percent codes, arXiv's own DOIs, and those of 1995 to 2005 with `<...>` in them (SICI).
- **No fix for a single case.** A fault in a citation is corrected by a rule that holds for all papers, or not at
  all: lists of signs, accents or abbreviated words are fine, a list of titles or of people is not. What no rule can
  correct is under [Known issues](#known-issues).
- Notes files have the name of the key, with `-` for characters that Windows does not allow (`Perez:2020fqn` is in
  `notes/Perez-2020fqn.md`; `notes.note_name`). Files of earlier versions are renamed when the app starts. Lines that
  another program added to the header of a notes file are kept (`notes.header_lines`), and a notes file or PDF that
  cannot be read at the moment (locked, or no permission) counts as unchanged, never as empty or gone; a PDF that
  was renamed as well is known by its size and time. A read-only notes file is never written (`_read_only`), and Windows line ends stay.
  Images and links as Obsidian writes them (`![[a b.png]]`, `[words](Key.md)`) are read by `tex.standard_links` and by
  `standardLinks` on the page, which must agree.
- `litlib/bibtex.py` writes the entries. Greek letters and maths signs outside `$...$` always become commands, since
  LaTeX stops at them. With `latex` on, letters and dashes outside `$...$`
  become commands, except in `doi`, `url` and `eprint`.
- arXiv overlay journals (`OVERLAY_DOI_PREFIXES`, e.g. Quantum): a PDF marked "Accepted in
  Quantum" is the published version, and an arXiv PDF of the newest version is not labelled
  *arXiv PDF*.
- Hand corrections (`litlib/library/handedits.py`, `/api/edit_meta`) set `locked`, which
  every automatic update respects. A new key retires the old one for this paper
  (`retired_keys`), moves the notes file and marks the entry `own_key`: its PDFs are then
  named after the key instead of `FamilyYear`. `not_paper` marks an unidentified PDF that
  needs no identification; an unidentified PDF given a title becomes `ok` with a key.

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
| `--add ID` | Add a paper by link, arXiv ID or DOI; `--to FOLDER` puts it in a project, `--pdf` downloads its PDF, from arXiv or an open-access journal. |
| `--refresh` | Fetch the metadata of every paper again (except those marked `locked`). |
| `--forget KEY` | Delete the entry of a removed paper for good. |
| `--dry-run` | Show what would happen; change nothing. |
| `--no-rename` | Keep file names as they are. |
| `--offline` | Use no network. |
| `--summarize` | Summarise every placeholder with the AI chosen in Settings (or the one whose key is set; `GEMINI_API_KEY` and `ANTHROPIC_API_KEY` work too). |

## Settings and configuration

**In the app**, the *Settings* button holds, each kept where it belongs:

| Setting | Kept in |
|---|---|
| Library name (heading and browser tab) | `library.json` (`title`) |
| Journal names: abbreviated (default) or full, in BibTeX, `library.bib` and the list | `library.json` (`journal_names`: `"full"`) |
| BibTeX: arXiv number for published papers (on), accents as LaTeX commands (off) | `library.json` (`bibtex`: `{"eprint": true, "latex": false}`) |
| My LaTeX macros, for maths in notes and summaries | `library.json` (`macros`: the text as typed) |
| File names: `keep_mine` (default), `all` or `off` | `library.json` (`renaming`; a new library's first scan asks in the terminal) |
| *Open each PDF where I last left it* (on by default) | this browser |
| *Guess links in PDFs that have none* (on) | this browser |
| arXiv watch (off): keywords, authors and categories | `library.json` (`arxiv_watch`); papers found and dismissed are in `cache/arxiv-watch.json` |
| Colours of reading statuses, projects and topics | `library.json` (`colors`, e.g. `"topic:quantum": "#2e7d32"`) |
| AI for the Ask tab and summaries: None (default), claude.ai by copy and paste (`"chat"`), Gemini (free key) or Claude (Anthropic API key), its key and optionally a model | `ai.json` per user, by `litlib/aiconfig.py`, outside the library and the browser (see below) |

**In the program**, settings are constants in `library_tools/litlib/settings.py`, for example
`LIBRARY_TITLE` (page heading when none is set under Settings → Library name; default: the folder name), `PORT`, `STATUSES` (reading
statuses), `RECHECK_DAYS` (how often preprints are checked for a published version, and arXiv PDFs for a newer one), `KEEP_BACKUPS`, `KEEP_DAILY` and `KEEP_MONTHLY` (0 and 0: only the newest 30),
`CONTACT_EMAIL` (empty by default; an address sent with metadata requests, which
Crossref asks for and rewards with faster service), `THUMB_WIDTH`
(preview resolution) and `ANTHROPIC_MODEL`.

**Environment variables** (optional): `GEMINI_API_KEY` and `ANTHROPIC_API_KEY` are used as keys when none is saved in Settings; `LITLIB_CONFIG_DIR` moves the folder of the AI settings (the tests use it); `LITLIB_START_WAIT` is how many seconds the page waits for the scan of the start (5).

## Data, network access and privacy

- **Local only.** The app is a small web server bound to `127.0.0.1`, reachable only from
  your computer. Requests naming another host are refused, and every request that reads or
  changes the library needs a random token issued when the app starts.
- **Only for you** (`litlib/access.py`). Other accounts of the same computer can reach
  `127.0.0.1` too, so everything but `/ping` needs a second secret, made at each start. The
  link the app opens (`/?key=...`) turns it into a cookie (`HttpOnly`, `SameSite=Lax`, named after the
  port) and leads to the plain address. On Linux and macOS, where other accounts can read command
  lines, the browser is given `library_tools/.open-library.html` (readable only by you) instead of
  the link. While the app runs, the secret is also in `running/` in the settings folder, for a second
  start; both files go when the app stops. `/ping` answers a hash of the library's folder.
- **Plain files.** `library.json` is readable JSON; notes are Markdown. The browser keeps
  only the Settings switches.
- **API keys** are kept per user in `ai.json` in `%APPDATA%\LiteratureLibrary` (Windows;
  keys encrypted with Windows' data protection, DPAPI, for your account), `~/Library/Application
  Support/LiteratureLibrary` (macOS) or `~/.config/literature-library` (Linux), created
  readable only by you. Never in the library folder or the browser; the page only learns
  whether a key is set and its last four characters, and the app adds the key itself when it
  calls the AI. A key kept in the browser by an earlier version is moved there once and
  removed from the browser.
- **Network access** happens only when the program contacts:
  - `export.arxiv.org` and `api.crossref.org`, to identify papers and check for published or newer versions, errata and retractions (with `--offline`, never);
  - `export.arxiv.org`, once a day with the keywords and authors of the arXiv watch, only if you turned it on;
  - `inspirehep.net`, `openlibrary.org` and `api.datacite.org`, when you search by title or ISBN, paste a list with titles, and for a new PDF or DOI that arXiv and Crossref do not know;
  - `doi.org`, for the DOI of an imported paper that none of them knows, to see whether it exists;
  - `inspirehep.net`, to compare the details of each new paper, and for its authors if a name can be split in two ways: only its DOI or arXiv number is sent;
  - `api.semanticscholar.org`, to find out whether a preprint appeared at a conference, when it is added and every 90 days: only arXiv numbers are sent;
  - `api.semanticscholar.org`, `api.crossref.org` and `inspirehep.net`, for reference lists, titles and abstracts, when you open the *Map* tab: only DOIs and arXiv numbers are sent;
  - `arxiv.org`, to download a PDF you asked for;
  - `api.crossref.org`, `api.semanticscholar.org`, `doi.org` and the journal or archive that has the PDF, when you press *Find a free PDF* or add a paper with its PDF that is not on arXiv: only the DOI is sent;
  - `cdn.jsdelivr.net`, for MathJax, only from `library.html`, the read-only page (the app has its own copy);
  - `api.anthropic.com`, only with Claude chosen, when you ask a question or for a summary;
  - `generativelanguage.googleapis.com` (Gemini), only with Gemini chosen, when you ask a
    question in the Ask tab or for a summary. The question and the paper's text are sent; with a free key,
    Google may keep them to improve its products, so don't use it for confidential drafts.

  Links you click (DOI, arXiv, claude.ai) open in your browser as usual.
- **Downloaded PDFs are checked** before they are saved: they must come from arXiv itself, be
  complete PDFs under 200 MB that open, and contain no JavaScript, launch actions, attached
  files, rich media or form submission. The reader runs no scripts inside PDFs.

## How it works

`build_library.py` starts the program, whose code is the package `litlib/` (standard library
plus `pypdf` and `pypdfium2`, one module per job: settings, text, files, PDFs, metadata, records,
the `Library` class split by area in `litlib/library/`, the web server, the command line).
It is both a command-line tool and, with `--serve`, a local web server for the page kept in
`ui/` (`page.html`, `style.css` and one script per area in `ui/js/`; joined into one
self-contained page when served or written as `library.html`). The scripts are joined in
name order and `99-start.js`, which draws the page, comes last, so that every other script
has run first; a paper whose row cannot be drawn shows a one-line error in its place instead
of blanking the list.

Small things that several modules need are written once: `text.py` (`squash`, `outside_math`,
`bare_doi`), `files.py` (`free_path`, `patiently`, `save_text`), `own_files`, `pdf_path` and
`_known` of the library, and `ui/js/01-helpers.js` for the page. Short requests of the page are
two tables in `server.py`, `ACTIONS` (answered with *ok*) and
`ANSWERS` (*ok* and some fields): a new one is one line there.

- **Scanning.** Files are identified by SHA-1 hash, with a cache of sizes and modification
  times so that unchanged files are never read again. New files are identified, renamed in
  two phases (no clashes, even when names swap or two copies are byte-identical; a rename that
  fails gives the file its old name back), and get a preview and search text once.
  A file that changes in place keeps its paper even if the new content cannot be identified.
- **Identification.** arXiv IDs and DOIs are found in the file name, metadata and first pages.
  An arXiv number counts as the PDF's own only from the stamp in the margin (with its date), the
  metadata or the file name. One only mentioned on the page may be that of a cited paper: it is
  accepted if arXiv's title for it is on the page too (a paper added offline keeps such numbers in
  `guessed` until they can be checked).
  arXiv's Atom API and Crossref's REST API supply metadata; a published version is accepted
  if its title matches the preprint's closely (or less closely when the author lists agree).
  A service that answers "too many requests" (HTTP 429 or 503) is asked again after the wait
  it names (`Retry-After`, else 5, 20 and 45 s), then left alone for five minutes: the papers
  that needed it stay unidentified until the next *Rescan folder*, and the scan goes on
  online. Only a network that cannot be reached at all switches a scan to offline. When one of
  the two services answers and the other does not, the record gets what is known and `partial`,
  and the next scan asks again; it never replaces details the library already has.
- **Finding without a number** (`litlib/finding.py`). A title, words with an author's name, or an
  ISBN (its check digit is tested) is looked up at Crossref, arXiv and INSPIRE, books also at Open
  Library. Hits are ranked by how many of the typed words they hold and by the likeness of the
  title; one paper from two services is one hit. A DOI that Crossref does not know is asked of
  DataCite (`metadata.datacite_work`). Among new PDFs, one of 60 pages or more is identified by the
  ISBN printed on its first ten pages if the book's title is there too, and others by INSPIRE if
  the title and the first author are on the first pages (`identify_more`). NASA ADS is not asked:
  it needs an account of your own.
- **Kinds of entries** (`litlib/itemtypes.py`). `type` is Crossref's word (`journal-article`,
  `dissertation`), or our own for what it does not know (`lecture-notes`, `talk`, `document`).
  Fields that only some kinds have (`editors`, `edition`, `isbn`, `institution`, `degree`, `event`,
  `version`) are stored only where they are filled in.
- **Tasks** (`server.Jobs`) run one at a time, except searches by title or ISBN (`Jobs.beside`); additions, downloads and imports wait in line, a
  second rescan is refused. A scan hands over the library's lock while it waits for a service
  (`ScanMixin.unlocked`), so the page can be used; entries changed meanwhile are left alone.
- **arXiv versions** of a published paper are searched by title and first author, then by the
  first two authors, then by title alone, where the DOI, or a shared author or a collaboration
  with the same title, must confirm the hit.
- **Versions** (`litlib/library/versions.py`). Each arXiv PDF keeps the version stamped on
  its first page (`arxiv_v` in its file entry, read from the cached text); each paper keeps
  the newest version on arXiv (`arxiv_latest`). Preprints get it when they are checked for a
  published version; published papers whose PDF is an arXiv version are checked every
  `RECHECK_DAYS` in batches of 50 IDs per arXiv request (`versions_checked`).
- **Errata and retractions** (`litlib/updates.py`, `litlib/library/notices.py`). Crossref's
  record of a paper lists its notices (`updated-by`, with Retraction Watch's retractions); 40
  papers are asked for per request, every `RECHECK_DAYS` (`notices`, `notices_on`, and
  `notices_for`, the DOI they belong to). If one notice is listed twice, the graver type counts.
  The American Physical Society does not register its errata that way, but their titles name the
  paper ("Erratum: ... [Phys. Rev. B 86, 054504 (2012)]") or, before about 1993, repeat its title,
  which must then be in the same journal and at most six years older. That list comes with the
  program (`data/aps-errata.tsv`, made by `scripts/aps_errata.py`); once it is `RECHECK_DAYS` old,
  newer ones are asked for in one request and kept in `cache/aps-errata.json`.
- **Citations** (`litlib/citations.py`, `litlib/library/citing.py`). Semantic Scholar and Crossref are
  asked for the reference lists of 25 papers per request, and INSPIRE for papers that neither has.
  Of two lists the one with more DOIs and arXiv numbers is kept, because Semantic Scholar's is cut short for some
  publishers. Each is a file `cache/references/<id>.json`, asked for again only if
  it is empty (after `RECHECK_DAYS`), if a service was down (`sure`; the next day), or at once if the paper's
  numbers were corrected. A worse list never replaces a better one. `reference_state` tells the page which lists are
  not fetched, uncertain or missing. A DOI without a digit is a journal's and never suggested.
  References are the same paper if they share a DOI, an arXiv number, a title with its first author, or a journal
  with volume and page; what one list says of a paper (DOI and arXiv number) joins the others. A
  short title, or one without an author, is not enough: a wrong link is worse than none.
  Title and abstract of the papers often cited are looked up by DOI or arXiv number and kept in `cache/references/titles.json`:
  INSPIRE is asked first, then Semantic Scholar and Crossref for what it lacks.
- **The map** (`ui/js/33-map.js`). Two papers with the sets of references $A$ and $B$ share $|A \cap B|$ of them.
  That number alone would put a review with 400 references close to everything, so it is divided by the
  geometric mean of the lengths of the two lists:

  $$s(A, B) = \frac{|A \cap B|}{\sqrt{|A|\,|B|}}$$

  This is the cosine of the angle between two vectors with a 1 for each paper cited: their product is
  $|A \cap B|$ and their lengths are $\sqrt{|A|}$ and $\sqrt{|B|}$. So $s = 1$ for the same list and 0 for nothing
  in common. The five closest papers of each paper (with at least two shared references) pull it with a spring
  of strength $0.4 + 4s$, a citation with one of strength 0.5, each divided by the square root of the number of springs at
  the less connected end; all papers push each other away as $1/r$, and a weak pull to the middle keeps separate groups in view.
  Papers drawn before start from where they were, so the map changes little when a paper is added.
  A filter draws only the papers it finds, starting from their places on the whole map; without it, the whole map is as before.
- **The page** is a single HTML file with plain JavaScript and no build step. Lists of
  thousands of papers stay fast: the page draws 150 rows at a time and searches prepared keys
  in the browser (about 0.1 s per keystroke with 3,000 papers); full-text search uses an
  index held by the server.
- **Search** (`litlib/library/search.py`, `ui/js/25-search.js`). Both sides fold text the same
  way: lower case, no accents, plain apostrophes, quotes and dashes. TeX prints an accent as a
  character beside its letter, so PDFs give "Di´osi" or "Schr ̈odinger"; `text.join_accents`
  puts it back for the search and for AI prompts, and leaves operators' hats alone. The page
  keeps text with LaTeX twice, with and without its commands. Comments in PDFs are read once
  per content of a file into `cache/comments/` (`litlib/library/comments.py`); files that are
  only online (OneDrive) are not downloaded for this.
- **arXiv watch** (`litlib/watch.py`, `litlib/library/watching.py`, `ui/js/34-watch.js`). The page starts the search when
  it opens and arXiv was not asked today, or in the first hour of a new day. Keywords are searched as phrases in titles and abstracts
  (arXiv itself allows for plurals and hyphens), 15 to a request. Authors are asked for by surname with the first name or
  its initial, since arXiv has both "A. Kitaev" and "Alexei Kitaev"; papers by others that arXiv finds with these words are left out afterwards. The search goes back to 7 days
  before the last one, because papers can appear some days after they were submitted, and at most 60 days; known papers are not
  listed twice. Other keywords start a new list, but what was dismissed stays so for 90 days. `library.html` holds nothing of it.
- **Annotated bibliography** (`litlib/annotated.py`, `litlib/tex.py`, `litlib/library/annotating.py`, `ui/js/35-annotated.js`).
  `tex.py` reads notes by the same rules as `renderNotes` of the page (`ui/js/02-mathjax.js`): change both together. Finished
  LaTeX is put aside behind a mark, so that the rules for text never touch it. Maths with an open brace, `\left` or
  environment, or an `&` outside one, would break everything after it, so it is printed as typed (`_sound`, `_nested`). Packages are loaded only for commands that occur
  (`_PACKAGES`); your macros replace commands of the same name, as MathJax does. Letters unknown to pdfLaTeX print their number.
- **Import of a `.bib` file** (`litlib/bibfile.py`, `litlib/library/bibimport.py`, `ui/js/36-bibimport.js`). `read_bib` finds the
  entries (after a broken one it goes on with the next line that starts an entry), `describe` turns one into fields of a record. The
  `file` field is written in several ways, so each PDF has a list of `paths` it may mean. The page sends the PDFs beside the file one by one
  (`/api/attach_imported`); those with a full path are read by the app itself, and only if they are PDFs. Papers are recognised by DOI, arXiv
  number, or the same title and first author with years at most two apart and no other DOI. A new paper is marked `imported` until
  `_look_up_imported` has asked about it, right after the import or in the next rescan. If the paper found has quite another title, or
  the service does not know the number, the file's data stay; so they do for another DOI and for a book in place of a chapter
  (`_another_work`). Other differences are named in a notice (`_changed`). `own_key` is `"imported"` for a key of the file: it is kept like one typed by hand, but PDFs
  are still named after author and year. `bib_notes` remembers which notes were taken over, so that they never come twice.
- **Free PDFs** (`litlib/openaccess.py`, `get_free_pdf` in `litlib/library/adding.py`). A journal is
  visited only if Crossref has a Creative Commons licence for the paper that already holds. Its PDF is
  the one Crossref links to, or the `citation_pdf_url` of the paper's page (the tag for Google Scholar).
  Then come the arXiv number and the open-access copy that Semantic Scholar knows. A PDF counts only if
  its first pages have the DOI, the title, or the first author and most words of the title. Unpaywall
  and OpenAlex are not asked, as they want your e-mail address or a key.
- **Reading lists** (`litlib/reading_lists.py`). A bare old arXiv ID must start with a real
  archive's name and a new one have a possible month, so that page and phone numbers are not
  taken for papers. Papers already in the library are recognised by DOI or arXiv ID without
  asking online. Pages of Quantum and SciPost give the DOI by their address.
- **Renaming a project** (`litlib/library/projects.py`) renames the folder first; only if that
  works do the file entries, trash, *keep both* choices, tags and colour change.
- **The reader** is the pdf.js viewer with a small addition (`library_reader.html`) that
  enables comments and replaces *Download* by *Save to library*. With automatic saving on
  (Settings, `library:autoSave` in the browser), a change that pdf.js holds as finished is
  saved about 1 s after it stops changing, and again when the tab is hidden or the reader closes;
  a failed save stays counted as unsaved (pdf.js itself forgets that once it has produced
  the bytes) and is retried after 15 s. A save whose file was renamed or moved outside the
  app finds it by size and hash. pdf.js saves incrementally,
  which is what makes *Remove my annotations* exact. The paper, file and page are in the
  address (`#read=ID&file=1&page=5`, `ui/js/11-reader.js`): opening a paper adds one step to
  the browser's history, *← Library* takes that step back, and the page number replaces the
  address as you scroll. The last place is stored per record and PDF (by the PDF's own ID,
  which saving annotations does not change) in `places.json`, 2.5 s after you stop scrolling
  and when the reader closes; it is a file of its own so that reading does not rewrite
  `library.json`. `last_read` takes from it when each paper was open, for *Recently read* (`ui/js/37-recent.js`);
  a reader left open without scrolling keeps the time of its opening. The scripts in `ui/reader/` are served as `/reader-NAME.js`. For PDFs without links to their own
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
- **Ask and AI summaries** (`litlib/ask.py`) send the paper's text (from the search cache)
  with the question and earlier questions to the Gemini API or the Anthropic Messages API
  (`ANTHROPIC_MODEL`, Claude Haiku 5.5 by default). With "auto", the app lists the
  free models and uses the newest "flash-lite", moving on to the next when one's free limit
  is used up, it is no longer free, or Google is overloaded. When Gemini can't answer,
  *Generate prompt* copies the same question and text for any AI chat; of a text longer than
  `MAX_COPY_CHARS` it copies as many whole pages as fit, from the page you choose.
- **Colours** (`ui/js/23-colours.js`). A label's text is white or near-black, whichever has
  the higher WCAG contrast with its colour. The kind of label is shown by its shape (status:
  solid pill; project: square corners; topic: outlined pill), so colours stay free to choose.
- **Lifetime.** Open pages report every 10 seconds; the server stops 20 seconds after the
  last page has closed (a reload keeps it running).

The demo library is built by [`examples/make_demo.py`](../examples/make_demo.py) (needs
`reportlab`).

## Development and tests

Changes are made on a branch and merged through a pull request once the tests pass.

```
python -m pip install pypdf pypdfium2 pytest pytest-xdist playwright
python -m playwright install chromium
python -m pytest -n auto    # fast and browser tests, several at a time (a few minutes)
python -m pytest -m slow    # a few slower end-to-end tests
```

The tests ([`tests/`](../tests), described in [`tests/README.md`](../tests/README.md)) build
libraries in temporary folders and never touch a real one; network services (arXiv,
Crossref, Anthropic, Gemini) are replaced by local stand-ins. Browser tests drive the page
with Playwright. GitHub Actions ([`.github/workflows/tests.yml`](../.github/workflows/tests.yml))
runs them on Windows, macOS and Linux, with Python 3.10 and 3.12, and once more in Edge, several
tests at a time. Two more steps make a library on each system and open it on every other one
(`tests/two_computers.py`). When a change touches only documents, the same five jobs check just their links.
A new push to a pull request stops the run of the push before it.

Two skills for Claude Code are kept in [`.claude/skills`](../.claude/skills): saved instructions,
with their scripts, that Claude follows when the job comes up or when asked with `/name`.

- [`verify-change`](../.claude/skills/verify-change/SKILL.md): the tests, a comparison of the
  behaviour with an earlier version, and random use that looks for lost files, notes and page
  errors. Its scripts also run without Claude, for example
  `python .claude/skills/verify-change/scripts/compare.py --old origin/main`.
- [`test-users`](../.claude/skills/test-users/SKILL.md): how a run of simulated test users is
  planned, asked for, carried out and reported.

The screenshots in `docs/screenshots` are taken by `python scripts/shots.py` from the demo
library, filled in with more invented papers by `scripts/_showcase.py` (it shows the Ask tab with a stand-in for Gemini, so no key is needed).

## History

Built in December 2026, one pull request per feature:

| PR | What it added |
|---|---|
| [#1](https://github.com/LHKwan/Literature-Library/pull/1) | Automatic tests and CI on three systems |
| [#2](https://github.com/LHKwan/Literature-Library/pull/2) | Launchers remember a library kept elsewhere (drag its folder on once) |
| [#3](https://github.com/LHKwan/Literature-Library/pull/3) | Tick several papers: copy all their BibTeX, set topics and status at once |
| [#4](https://github.com/LHKwan/Literature-Library/pull/4) | *New* tab: an inbox for papers just added |
| [#5](https://github.com/LHKwan/Literature-Library/pull/5) | Code split into modules and one script per page area |
| [#6](https://github.com/LHKwan/Literature-Library/pull/6) | Reader: fold the notes away, *Back* after links, reader in its own tab |
| [#7](https://github.com/LHKwan/Literature-Library/pull/7) | Supplementary material recognised and kept with its paper |
| [#8](https://github.com/LHKwan/Literature-Library/pull/8) | Backspace as *Back*, the Settings page (reopen where you left off), tests in Edge |
| [#9](https://github.com/LHKwan/Literature-Library/pull/9) | Attach SI, corrections, notes or other files by hand |
| [#10](https://github.com/LHKwan/Literature-Library/pull/10) | Guessed equation, reference and figure links in PDFs without links |
| [#11](https://github.com/LHKwan/Literature-Library/pull/11) | More guessed links: "expression", tables, sections, appendices, theorems |
| [#12](https://github.com/LHKwan/Literature-Library/pull/12) | The reader's *Ask* tab (Gemini, free key) and *Generate prompt* |
| [#13](https://github.com/LHKwan/Literature-Library/pull/13) | Fix: Ask tab on papers with authors |
| [#14](https://github.com/LHKwan/Literature-Library/pull/14) | Summaries by Gemini; moving on when Gemini is overloaded |
| [#15](https://github.com/LHKwan/Literature-Library/pull/15) | README brought up to date |
| [#16](https://github.com/LHKwan/Literature-Library/pull/16) | Shorter summaries; three lines per row with *more* |
| [#17](https://github.com/LHKwan/Literature-Library/pull/17) | A short README; this technical reference; new screenshots |
| [#18](https://github.com/LHKwan/Literature-Library/pull/18) | Details open without jumping to the top; library name in Settings; tab icon; smaller previews; *Copy BibTeX of shown* gives way to the tick boxes |
| [#19](https://github.com/LHKwan/Literature-Library/pull/19) | Settings: choose the AI (None, Gemini or Claude); keys kept per user outside the library and the browser (encrypted on Windows); Claude for questions |
| [#20](https://github.com/LHKwan/Literature-Library/pull/20) | Is the PDF the newest version: arXiv version shown per file, newer arXiv versions found (*Get v3*), published papers kept as arXiv PDFs labelled |
| [#21](https://github.com/LHKwan/Literature-Library/pull/21) | Colours of your choice for reading statuses, projects and topics; the three kinds differ in shape |
| [#22](https://github.com/LHKwan/Literature-Library/pull/22) | Documentation brought up to date with #18 to #21 |
| [#23](https://github.com/LHKwan/Literature-Library/pull/23) | Fixes from the test-user study: the list no longer goes blank with a *My notes* or *Other* attachment; rescans never lose one of two identical copies; a busy arXiv or Crossref no longer turns a scan offline; notes typed during a rescan are kept; *+ Add paper* doesn't download a paper you already have; *Look it up* with both boxes empty is refused |
| [#24](https://github.com/LHKwan/Literature-Library/pull/24) | Highlights never lost: saved automatically (Settings switch), saved before the reader closes, found again after the PDF was renamed outside the app; a failed save says so; Esc keeps a typed summary and closes tool menus |
| [#25](https://github.com/LHKwan/Literature-Library/pull/25) | Correct BibTeX: Crossref's mistakes repaired (editors as authors, "A J Daley", lost accents, spacing, TeX in abstracts, AIP volumes, DOI capitals); Quantum PDFs count as published; no *volume pending* for SciPost Lecture Notes; *Correct details…* by hand (locks the entry, key included); titles or *not a paper* for your own PDFs; Settings: full or abbreviated journal names |
| [#26](https://github.com/LHKwan/Literature-Library/pull/26) | First start with a folder you have: a plain folder of PDFs becomes a library after saying what moves (sub-folders included) and asking; the first scan shows new file names and asks before renaming; names you give PDFs are kept (Settings → File names); PDFs outside `papers/` are reported; progress "12 of 40"; the browser opens on Linux (or the terminal says so); the same port each day; start instructions per system |
| [#27](https://github.com/LHKwan/Literature-Library/pull/27) | Messages in plain words (`litlib/messages.py`: busy or unreachable services by name, moved files, files in use; never a Python error alone); *+ Add paper* says when there was no PDF to download, or the download failed, and keeps the paper (`settings.notice`, shown until closed); a failed add reopens the dialog with what was typed; damaged PDFs (cut off, web pages) marked in the list, Details and the reader; junk PDF titles ("Microsoft Word - ...") ignored; a quiet note when MathJax cannot load; *VS Code is not installed* offers the default editor; the *Removed* count matches its list; a replaced version is no longer reported missing |
| [#28](https://github.com/LHKwan/Literature-Library/pull/28) | A comment added to a highlight that was already saved automatically is now saved too, and a highlight deleted after its save stays deleted (the reader relied on pdf.js's *modified* flag, which stays off in both cases) |
| [#29](https://github.com/LHKwan/Literature-Library/pull/29) | Copies and versions made clear (`litlib/library/copies.py`): the annotated copy, else the journal's, else the newest arXiv version opens first and has the plain name; `_v1`, `_arXiv`, `_Journal` for the others; *Duplicates* shows version, size, date and annotations (also from other programs); a warning before an annotated copy goes to the trash; *Get v3* can replace the old version; *damaged PDF* goes once the file is replaced; notice about shared computers |
| [#30](https://github.com/LHKwan/Literature-Library/pull/30) | The reader is a page of its own: paper and page in the address (Back, F5, bookmarks); a second tab takes a paper over and the first says so; last page and zoom kept with the library (`places.json`); *Save* always visible and nothing in the toolbar moves; Esc closes the find bar or tool first; other programs' comments listed, without "January 1, 1970"; the highlighter follows the lines; previews of links; small citation numbers can be clicked |
| [#31](https://github.com/LHKwan/Literature-Library/pull/31) | *Import list* takes bare DOIs and arXiv IDs, names every unused line with the reason, offers every heading as a topic, ends *Now*/*Someday* at the next heading and knows Quantum and SciPost pages; search: "exact phrases", either apostrophe, accents in LaTeX PDFs, LaTeX in notes, comments in PDFs; *Clear filters* resets the field menu; projects keep the spaces in their names and can be renamed; large downloads show their progress |
| [#32](https://github.com/LHKwan/Literature-Library/pull/32) | BibTeX details: abbreviations without dots or in full repaired, initials dotted ("A. Yu."), given names moved out of surnames ("J. Ignacio" "Cirac"), middle initials from arXiv, SciPost DOI capitals, older entries repaired in batches; arXiv number for published papers and accents as LaTeX commands (Settings); *Correct details…* names the paper and has a DOI field; the PDF's name follows a changed key |
| [#33](https://github.com/LHKwan/Literature-Library/pull/33) | Maths in notes: MathJax ships with the app (`library_tools/mathjax/`) and needs no internet; commands of the physics package, which never replace a usual one; own macros in *Settings*, kept with the library; the same drawing in *Details* and the reader; `\$` and prices are no maths |
| [#34](https://github.com/LHKwan/Literature-Library/pull/34) | Small polish: AI is *None* until chosen, and then no button offers one; the claude.ai copy-and-paste summaries are a choice of their own; suggestion menus close after a choice and never cover a dialog's buttons; Esc in *Write a summary* keeps the text without saving; keyboard shortcuts (`?`); *Empty trash*; a project can file the PDF (`library/filing.py`) and stays with an entry kept without PDF; the list goes to a paper just added; *Settings* shows the version (`litlib/version.py`) and goes back to a backup (`library/backups.py`); long papers copied by pages; named colours; clearer terminal messages |
| [#35](https://github.com/LHKwan/Literature-Library/pull/35) | Images in notes: pasted, dropped or picked, kept in `notes/images/` (`library/noteimages.py`, `ui/js/28-noteimages.js`) and linked in the Markdown, so other editors show them too; only image files inside `notes/` are served |
| [#36](https://github.com/LHKwan/Literature-Library/pull/36) | Typed text is never lost (`ui/js/29-keeptext.js`): notes in conflict with another program's version survive hidden details and a closed reader; *Quit* and going back to a backup save first and name what cannot be saved; the editor and the cursor stay when a rescan redraws the page; half-written summaries too |
| [#37](https://github.com/LHKwan/Literature-Library/pull/37) | Files stay as you left them: going back to a backup keeps every PDF's name (also at later scans), shows the entries of then at once and says that settings go back too; read-only PDFs are never rewritten, and a saved PDF keeps its permissions; restoring from the trash tells a new name |
| [#38](https://github.com/LHKwan/Literature-Library/pull/38) | BibTeX and importing: collaborations are one author in braces, and braces always match; `<sub>` in titles becomes LaTeX; a busy Crossref or arXiv no longer hides what the other knows (`partial`); the import preview names failed look-ups with *Try again* and keeps the pasted list; additions wait in line; a title alone asks first; more arXiv versions found; the page opens while the first scan still asks online |
| [#39](https://github.com/LHKwan/Literature-Library/pull/39) | A better Notes tab: *Hide typing box* leaves the formatted notes, the box grows and sits beside them where there is room (a container query); nested lists, tables, bare web addresses, struck text, captions, rules (`renderNotes` in `ui/js/02-mathjax.js`); equation numbers and labels start afresh for each text; a reply pasted into a summary window survives Esc and loses its "Here is the summary:" |
| [#40](https://github.com/LHKwan/Literature-Library/pull/40) | Search by arXiv number, DOI, `PRB 37` and formulas (`ui/js/25-search.js`); in the reader, Esc works after a click in the PDF, the PDF takes the keyboard, *Remove my annotations* shows at once and pencil strokes are saved after a pause of 5 s; a rescan says what changed; long topics wrap; a second download such as `1208.0928v2 (1).pdf` is recognised; dropped files never replace the page |
| [#41](https://github.com/LHKwan/Literature-Library/pull/41) | PDFs and notes changed by other programs: every 4 s the page asks for the open note and for `/api/pdf_state` (size and date, then the hash) and shows a new version; `save_pdf` writes only over the version the reader opened, else beside it (`_save_beside`); notes are merged line by line against the last common text (`mergeNotes`), or *Keep both*; a page left open gets the token of an app started again for the same library (`renewToken`) |
| [#42](https://github.com/LHKwan/Literature-Library/pull/42) | *Wrong paper?* looks the number up first (`reidentify` in `litlib/library/adding.py`) and changes the entry only when it is found; asks before merging with another paper; a key chosen by hand stays; names registered whole at Crossref are split (`split_whole`); a page range from a number to itself is one number |
| [#43](https://github.com/LHKwan/Literature-Library/pull/43) | The final test run's other points: the page opens while papers are looked up (a paper has no BibTeX entry until it has its key), and a page that cannot be made says why; task cards stay below the header and can be closed together (`fitCards`); search by initials (`holdsAll`), open year ranges (`yearRange`), oe for ö; identical copies in one folder count as duplicates; the scan names every damaged PDF; nothing is written once the library folder is gone (`check_there`); project names are checked everywhere (`check_projects`); chatter after a pasted summary is dropped; notes follow a key typed for a paper that had none, and their papers back to a backup, and the old note file goes only after `library.json` is saved (`_old_notes`); *Remove my annotations* survives going back to a backup; QIC and ApJ in full abbreviations, titles in capitals taken from arXiv |
| [#44](https://github.com/LHKwan/Literature-Library/pull/44) | The check run's points: a PDF whose new content is another known PDF was renamed, not edited (`_known_elsewhere`), and the reader follows it; notes are read in UTF-16 and Windows encodings and never written over when unreadable (`decode_note`); *Wrong paper?* asks when the PDF does not name the paper found (`_looks_right`); trash list and own file names survive going back to a backup (`known_names`); unbalanced braces refused; links with brackets; a chapter's book instead of its series; no ChemInform abstracts; the check for newer arXiv versions gives up after 20 s (`patient`) |
| [#45](https://github.com/LHKwan/Literature-Library/pull/45) | Rules for changes made outside the app (`library/outside.py`, `ui/js/18-outside.js`): what could mean two things is asked instead of guessed. A changed PDF is compared with its paper (title, number, or 30 % of the old opening text in common) and else marked `doubt`; `past` holds the hashes of a file's earlier contents, so an older version is known; `note_seen` tells that a notes file is gone; `notes_left` lists second notes files to leave alone. Files with `doubt` are neither renamed nor looked up. Each scan counts what changed. A PDF you named keeps its name when you type its title by hand |
| [#46](https://github.com/LHKwan/Literature-Library/pull/46) | Safe on a shared computer (`litlib/access.py`): only the person who started the app can open the running library, through a secret in the link and then a cookie; a second start opens the running library; `/ping` no longer tells the folder |
| [#47](https://github.com/LHKwan/Literature-Library/pull/47) | Highlights and comments into the notes, one at a time or only the new ones (`ui/reader/marks.js`, `ui/js/30-marks.js`, `library/marks.py`): a quote with a link to its page (`#page=5`, or `#page=5&file=…` for a PDF other than the first). What was copied is kept in the record as `noted` (page, rectangle, hash of the comment), matched within 2 points. The words come from pdf.js, or from the page's text where a PDF keeps it inside a form |
| [#48](https://github.com/LHKwan/Literature-Library/pull/48) | Links between papers in the notes (`ui/js/31-links.js`, `library/links.py`): `[[Key]]` as in Obsidian, a list to pick from while typing, *Mentioned in* in the details. Keys no longer in use lead to their paper through `retired_keys`, which now also keep the id of the entry; notes are never rewritten. A paper opened by a link is a step in the browser's history |
| [#49](https://github.com/LHKwan/Literature-Library/pull/49) | Errata and retractions (`litlib/updates.py`, `library/notices.py`, `ui/js/32-notices.js`): papers with a notice are labelled, Details links to it and its PDF can be attached. From Crossref, and for the American Physical Society from the titles of its errata (`data/aps-errata.tsv`, `scripts/aps_errata.py`) |
| [#50](https://github.com/LHKwan/Literature-Library/pull/50) | Entries typed by hand with a form for each kind (`litlib/itemtypes.py`, `ui/js/24-editmeta.js`), and papers found by title and author, books by ISBN, DOIs of DataCite (`litlib/finding.py`) |
| [#51](https://github.com/LHKwan/Literature-Library/pull/51) | Previews of links show the whole target: a figure or table with its caption, the full width of an equation, one reference (`region` in `ui/reader/preview.js`, from the lines and columns of the page's text); guessed links to sections no longer lead to the table of contents |
| [#52](https://github.com/LHKwan/Literature-Library/pull/52) | The test run after Tier 2: a cited arXiv number is no longer taken for the PDF's own; busy services are named on the page; mistyped ISBNs; a warning when the BibTeX of a retracted paper is copied; entries without a PDF can be deleted; PDFs renamed outside open at once (`moved_pdf`); lost highlights are noticed by counting them (`_marks_lost` in `library/outside.py`; `marks` is now counted for every PDF); going back to a backup leaves each PDF with its entry; references in old PDFs; attachments in the full-text search; a PDF moved and edited at once is followed (`_continues`); names typed as "Daley AJ"; Greek letters and `_` in titles |
| [#53](https://github.com/LHKwan/Literature-Library/pull/53) | The code streamlined, with the same behaviour: helpers that existed several times are written once (`litlib/files.py`, `text.py`, `ui/js/01-helpers.js`), short requests are tables in `server.py`, and names handled one by one are lists of their own (`_CUT_SURNAMES`). Compared with the version before on random use, on the functions one by one and in the browser |
| [#54](https://github.com/LHKwan/Literature-Library/pull/54) | Two skills for Claude Code in `.claude/skills`: `verify-change` (compares two versions, random use with outside changes and kills, every button of the page) and `test-users` (simulated users). The program itself is unchanged |
| [#55](https://github.com/LHKwan/Literature-Library/pull/55) | The test run after the streamlining: a question also when highlights are lost under a copy of another PDF of the paper; a deleted entry typed again by hand gets its key back (`work` in `retired_keys`); *Remove my annotations* spares a comment of another program that the app had not seen yet; the browser's Back after a PDF got a new name, or just after a page was turned (the reader could open again); Esc shows the saved summary again; a prompt pasted in place of Claude's reply is refused; choices in the import preview kept one by one; `^` in titles, DOIs typed in capitals, an arXiv number typed as a DOI |
| [#56](https://github.com/LHKwan/Literature-Library/pull/56) | Faster tests on GitHub: several at a time, no needless browser downloads on Windows, and only a check of the links (`tests/test_docs.py`) when nothing but documents changed. The app lets more connections wait (`request_queue_size`), as a busy computer could refuse one while the reader loads |
| [#57](https://github.com/LHKwan/Literature-Library/pull/57) | The *Map* tab: which papers cite each other (`citations.py`, `citing.py`, `33-map.js`), papers that share many references close together, and a list of papers that several of yours cite but you do not have, with title and abstract (suggestions only). The filters choose the papers drawn. *Cites* and *Cited by* in *Details* |
| [#58](https://github.com/LHKwan/Literature-Library/pull/58) | arXiv watch, off by default: once a day, new papers with your keywords or authors wait in an *arXiv* tab, to add or dismiss (`watch.py`, `watching.py`, `34-watch.js`) |
| [#59](https://github.com/LHKwan/Literature-Library/pull/59) | Annotated bibliography of ticked papers or a whole project, as Markdown or as LaTeX that compiles by itself (`annotated.py`, `tex.py`, `annotating.py`, `35-annotated.js`) |
| [#60](https://github.com/LHKwan/Literature-Library/pull/60) | Import from Zotero, Mendeley or a `.bib` file: papers, PDFs (renamed or not), notes, keywords as topics, groups as projects, citation keys kept or new (`bibfile.py`, `bibimport.py`, `36-bibimport.js`) |
| [#61](https://github.com/LHKwan/Literature-Library/pull/61) | *Recently read* in the reading status menu: papers opened in the last 30 days, the latest first, with the time and page (`last_read` in `places.py`, `37-recent.js`); a refused request is read to its end first, so that Windows does not cut off the answer |
| [#62](https://github.com/LHKwan/Literature-Library/pull/62) | *Find a free PDF* for a published paper that is not on arXiv: from an open-access journal, arXiv or another archive (`openaccess.py`, `get_free_pdf` in `adding.py`) |
| [#63](https://github.com/LHKwan/Literature-Library/pull/63) | Citations after the test users of 25 December: JHEP and JCAP, article numbers, a preprint made an article by hand, names with Chinese characters or in capitals, formulas in titles (`cleanup.py`) |
| [#64](https://github.com/LHKwan/Literature-Library/pull/64) | Import after the test users of 25 December: the file's keys also for papers already here (`known_keys`), or a list of the keys that differ; `crossref` (`inherit` in `bibfile.py`) and `subtitle`; letters such as å or ł in Mendeley's paths; a backup before each import; an entry in *Removed* is in `library.bib` again as soon as it has its PDF (`_has_pdf_again`) |
| [#65](https://github.com/LHKwan/Literature-Library/pull/65) | Page and messages after the test users of 25 December: a locked `library.html` or `library.bib` no longer turns a saved change into an error (`_write_copy`, `unwritten`); summaries from the abstract are marked in the bibliography; the map draws what you chose and says which reference lists are not fetched or uncertain (`reference_state`); *Paper* suggested for the first PDF; ISBNs in reading lists; task cards fold; labels in `$$...$$`; sentences with initials; MNRAS |
| [#66](https://github.com/LHKwan/Literature-Library/pull/66) | Citations after the second round of test users of 25 December: HTML in names (`without_marks`), "and others" and `collaboration` of a `.bib` file (`_with_group`, `is_others`; `apply_meta` keeps a short list), capitals inside words of a title (`title_with_capitals`), 't Hooft, loose accents, an article made a preprint or a chapter in the form; entries already in a library are repaired once (`CLEANUP_VERSION` 9); a note or PDF that another program saves at the moment the app writes it is not written over (`put_in_place`) |
| [#67](https://github.com/LHKwan/Literature-Library/pull/67) | Reader and projects after the same test users: PDFs with a password are not called damaged and their highlights are saved (`needs_password`, `can_open`, `note_condition`; `password` in a file entry); a highlight over a page break (`overPages` in `ui/reader/highlighter.js`); a refused project or topic goes away again; the offer to move a PDF into its project stays; `--add --to` for a paper that is there already; the *Ask* tab with claude.ai by copy and paste |
| [#68](https://github.com/LHKwan/Literature-Library/pull/68) | General rules instead of lists of single cases, checked on 625 papers of 16 fields against INSPIRE: names by a table counted from INSPIRE's authors (`litlib/nametable.py`, `scripts/author_names.py`), journal abbreviations word by word (`litlib/journals.py`), no list of publishers without volumes; formulas in registered titles (`litlib/formulas.py`), proceedings in PoS, only one author registered, exchanged names, page numbers from the DOI, the year of a volume's first issues; [known issues](#known-issues) |
| [#69](https://github.com/LHKwan/Literature-Library/pull/69) | After the second round of test users: INSPIRE is asked for authors in doubt (`_with_whole_names`), proceedings with their editors as authors, a preprint added again by the DOI of its publication, "Family, Given M." typed by hand, every title of 625 real papers compiles in plain LaTeX, keys of ADS and DBLP, notes files with names that Windows allows, search for a single Greek letter, the two copies of a database told apart |
| [#70](https://github.com/LHKwan/Literature-Library/pull/70) | After the third round and a review of all code for citations and files: tags and formulas in registered titles, names cut by a comma or with Jr. and III, a name in doubt decided by the first page of the PDF, more kinds and fields of a `.bib` file (software, reports, notes), names of publishers and journals escaped for LaTeX, a notice for records with a visible fault, header lines and unreadable notes files kept, a known PDF that is locked is not taken for gone |
| [#71](https://github.com/LHKwan/Literature-Library/pull/71) | After the fourth round: second halves of titles, long author lists end with "others", reprints, issue numbers where there is no volume, signs that only MathJax or only Unicode knows, French journals, imported data that says more than the journal's; read-only and Windows notes, Obsidian's images and links, formulas with a missing brace, topics with accents |
| [#72](https://github.com/LHKwan/Literature-Library/pull/72) | After the fifth round: your DOI before arXiv's, the original printing where arXiv names a reprint, collaborations in long author lists, editors, kinds and order of names of a `.bib` file kept, a notice for what the look-up changed and for entries that wait for a service; a `library.json` changed from outside is kept, notes whose file is renamed while you type; formulas with `&` outside a matrix, macros in the Markdown bibliography |
| [#73](https://github.com/LHKwan/Literature-Library/pull/73) | The sources of a paper are compared when it is added or imported, and an entry on which they disagree is marked *check details*, with what each says (`litlib/crosscheck.py`, `library/checking.py`). A review of all code: DOIs in publishers' addresses, arXiv's own DOIs and old DOIs with `<...>`, titles with a real "<" kept, letters such as ð and ħ in keys and search, a removed paper that is added again comes back, a reading list brings a preprint up to its published version, PDFs in their folder already are not moved, search after files changed hands, images with two names in the bibliography's ZIP |
| [#74](https://github.com/LHKwan/Literature-Library/pull/74) | After the sixth round: a paper whose title was changed for the journal is found by arXiv's journal reference and its authors, swapped PDFs get the names of their papers, a project follows a folder renamed outside also in its tags, every differing word of a title and first author in a `.bib` file is named, the key of another printing stays, the mark *not complete*, *Try again*, a rescan waits its turn, formulas with bars in Markdown tables |
| [#75](https://github.com/LHKwan/Literature-Library/pull/75) | After the seventh round: spaces that a publisher left out at a tag of style (`4<i>D</i>CFT`), all authors where the journal registered the first one only, and everything a `.bib` file says otherwise is named: journal, other authors and their number, a printing of what is here as a preprint, also for entries without a DOI |
| [#76](https://github.com/LHKwan/Literature-Library/pull/76) | After the eighth round: a supplement on arXiv is not taken for the paper's own version, a number that leads nowhere is marked *check details* (doi.org says whether a DOI exists), one refused question does not stop the others, `al-Rashid` keeps its hyphen in BibTeX, joined letters of old TeX fonts are whole in quotes and handouts, web links in a PDF open in a new tab |
| [#77](https://github.com/LHKwan/Literature-Library/pull/77) | Nothing in silence: warnings stay on a task's card and in a list of *Messages* with what the app changed by itself (`library/telling.py`); an entry that looks wrong by itself, was saved otherwise than registered, is printed otherwise by BibTeX or is spelled otherwise on the PDF's first page is marked *check details* (`suspicions.py`, `selfcheck.py`, `crosscheck.py`); PDFs without readable text are marked; an outside change of `library.bib` is kept as a copy; an answer that cannot be read is no longer taken for "no such paper"; mistakes of the page are said |
| [#78](https://github.com/LHKwan/Literature-Library/pull/78) | After the ninth round: papers added since a backup keep key, notes and topics when you go back to it; preprints that appeared at a conference are marked (`_check_venues`), and so are books from Open Library and `.bib` entries whose number belongs to another paper; proceedings and books are cited with their full title; *Wrong paper?* keeps the key if the authors are the same; `ApJL`, `A&A` and other initials are understood; straight quotation marks in titles; a tall highlight quotes only its own line; typed corrections are not dropped by Esc, and Enter saves them |
| [#79](https://github.com/LHKwan/Literature-Library/pull/79) | After the tenth round, mostly backups: a missing `library.json` goes on from the newest backup, a damaged one after a question; the list of backups says what differs; papers that leave the list, or whose PDF is in the trash, are named; PDFs keep their names also at the next start; notes typed in a second tab for a paper that left are shown to be copied; *Wrong paper?* changes nothing on half an answer; books from Open Library are marked also when added from the form; a `.bib` imported again keeps its marks; capitals and accents that a register lost (`better_spelled`) |
| [#80](https://github.com/LHKwan/Literature-Library/pull/80) | Backups are kept for longer (`too_old`): besides the newest 30, the last one of each day for a month and of each month for a year |
| [#81](https://github.com/LHKwan/Literature-Library/pull/81) | What rounds 9 and 10 of the test users left open: papers wait for a busy service and are added later (`waiting.py`); *Fill in the conference…*; books by title; titles without a number in a pasted list; *Add to library…* on a reference in the reader; ↑ ↓ through the list; search by ISBN; formulas in *Messages* and *Removed*; quotes of highlights no longer lose lines with joined letters (ﬁ, ﬂ); a progress bar, also in the terminal at the first scan (`terminal.py`); a library that changes between Windows, macOS and Linux keeps its projects, trash and backups together when accents in file names are written in another way (`usual_name`), checked by opening the libraries of each system on every other one. A rubric with a score per category for the test users |
| [#82](https://github.com/LHKwan/Literature-Library/pull/82) | What round 11 of the test users found (the first with scores per category: 8.0 of 10): PDFs that exchange their names outside the app get them back also after going back to a backup, whose name is now remembered together with the key (`named_for`), and the newest backup is then what you went back to; a PDF without a number is identified by the title and first author at the top of its first page (`finding._by_opening`), later if no service answers; letters that Crossref has lost are taken from INSPIRE or from the line you typed (`cleanup.with_lost_letters`); a paper entered by hand is known again by title, year, volume and first page; quotes without the numbers of references; a copy of `library.json` that OneDrive or Dropbox left is told in *Messages*; cards that say when a paper only waits |
| [#83](https://github.com/LHKwan/Literature-Library/pull/83) | What round 12 of the test users found (7.6 of 10, for one serious fault): *Wrong paper?* on an entry corrected by hand shows what would change and asks, instead of replacing the corrections (`records.differences`; a test tries every way in which details are fetched again); projects, surveys and other groups are no persons (`text.is_group`); a journal article that went online before its volume, and one whose volume only INSPIRE has, are marked; all authors of a book by ISBN, or a word about those that other editions name; one page with a drawing made of signs no longer makes a PDF *unreadable*; an arXiv number for a preprint typed by hand; backups and a second `library.json` say which papers differ; a separated PDF gets its own name back |
| [#84](https://github.com/LHKwan/Literature-Library/pull/84) | What round 13 of the test users found (7.1 of 10): another paper saved over a PDF with highlights is asked about as such; the previews of old PDFs, whose links aim up to a page beside the thing, are corrected by what the text calls it (`nameAt` and `placeOf` in `ui/reader/links.js`; tried on 43 papers); "Jr." among the given names, a line end registered in a title, German and Latin journal names; editors of a book are not the authors of its chapters, a book by ISBN is looked up at INSPIRE before Open Library, and a reprint's year is marked; a title's misprint is marked if INSPIRE spells the word otherwise; on the map a reprint of a paper of the library is that paper; two databases are compared by DOI, and the state left by going back is marked |
| [#85](https://github.com/LHKwan/Literature-Library/pull/85) | What round 14 of the test users found (8.2 of 10): questions about more than about 15 DOIs, which Crossref now refuses (HTTP 403), are split, so errata, retractions and reference lists are looked for again (`updates.asks_too_much`); INSPIRE adds what Crossref leaves out about people, never exchanging a name: editors of a book, "Jr.", the collaboration of a long list (`people.py`); editors of a chapter's book and authors of a book by its ISBN (`finding.people_of_book`); a book does not take the PDF of another work with its title; `high-p T`, `gadget-2`, publishers in capitals or with their legal form; a highlight over a page break leaves out footnotes and running heads; the year of a journal, not arXiv's, for papers suggested on the map |
| [#86](https://github.com/LHKwan/Literature-Library/pull/86) | What round 15 of the test users found (6.9 of 10): a drawing on a page that pdf.js does not count as the current one is finished and saved too (before, Ctrl+S lost it); a highlight leaves out a footnote also when it is most of the selection, and the caption of a figure between two columns (`highlighter.js`); an imported entry keeps its journal, volume and pages where Crossref calls a chapter "other"; all journal commands of `aas_macros.sty`, and a mark for an unknown one; a raised footnote mark at the end of a title; the volume of a series of proceedings; at most three collaborations in BibTeX; titles in capitals get small letters, keeping their own words (`cleanup.recased`); errata that only INSPIRE knows; "Phys. Rev. Lett. 89, 050601 (2002)" without a title is found by its DOI, and never another paper of that volume; `$-$` before a digit; authors registered as editors are marked |
| [#87](https://github.com/LHKwan/Literature-Library/pull/87) | What round 16 of the test users found (7.5 of 10): a change that cannot be written to `library.json` stays in the app, is named in the yellow line and at Quit, and is tried again (`DatabaseMixin.save_again`, `unsaved`); a backup that cannot be made is told and does not stop saving; papers being added by number at Quit wait for the next start (`keep_unfinished`); the arXiv number printed on a PDF counts more than a title inside its title, a question about a PDF stays when the file was away for a while, and *It is another paper* is always offered; the reference lists of all three services are put together (`citing._united`; what only one names is marked `more` and not suggested); the number in the text finds its entry in lists numbered "10." (`preview.js`); a pencil line that ends outside its page is saved; a sentence over a page break is copied as one quote; an erratum that does not name the paper is told; "ȩ" in a name is the Polish "ę", ties and soft signs of library catalogues are left out (`names._NO_LETTERS`); letters above U+017F as LaTeX commands in library.bib; more journal commands; article numbers in titles until 1925; spaces after indices |
| [#88](https://github.com/LHKwan/Literature-Library/pull/88) | Adding a paper no longer waits for minutes: INSPIRE names the arXiv number of a DOI, so that arXiv is searched by title only for papers INSPIRE does not know (`metadata._numbered_by_inspire`); a question that does not wait asks a busy service twice more, soon (`HASTY_WAITS`). What round 17 of the test users found (8.1 of 10): a paper that had no PDF stays in the list when a PDF attached to it goes to the trash (`was_link`, `EditMixin.stays_without`), and the question before says what becomes of the paper; two highlights on two pages are one quote only if no words of the page stand between them (`reaches` in `reader/marks.js`); the year of a book is compared with the printed edition of its ISBN (`finding.printed_year`), and the ISBN is that of the printed book; notes that cannot be written stay marked and are tried again; a name given to a PDF before it is identified stays; captions as "FIG. 1 The circuit"; initials as "J.C"; a chapter without a year no longer gets that of its preprint |
| [#89](https://github.com/LHKwan/Literature-Library/pull/89) | A search by title or ISBN runs beside a long task instead of after it (`Jobs.beside`); each question to a service takes its own turn (`_turns`); a paper from before arXiv is searched there only through INSPIRE (`ARXIV_FROM`). After round 18 of the test users: a finished search waits in its card while another window is open (`askWhenFree`); about 600 more signs print in LaTeX, by command or by the sign they look like (`bibtex._stand_in`), and the rest get *check details* (`unprintable`); formulas in pieces without gaps; an erratum with little or no text is checked too; footnote numbers between two columns are not highlighted; quotes in the order they begin (`startsAt`); a chapter typed by hand is known when its DOI comes; the PDF is compared again when a newer one is fetched; a library can be started in a folder that does not exist yet |
| [#90](https://github.com/LHKwan/Literature-Library/pull/90) | Double-click a quote in the notes to see its highlight in the PDF, and a highlight to see its quote. The link of a copied quote holds the place of the highlight (`#page=5&at=x0,y0,x1,y1`, `&then=` for its part on the next page; `markText`, `pageOf`), so its words can be edited; links without a place are matched by pairs of neighbouring words (`likeness`, `marksOf` in `ui/js/30-marks.js`). After a small round of test users: text that runs another way than the page, such as arXiv's stamp, is not highlighted (`stamps` in `highlighter.js`); the number of a footnote behind "[252]" is left out; a PDF without a number whose title is also that of a talk is cited as the paper that arXiv names; a chapter typed without its pages, or registered without its year, is known when its DOI comes; a paper added by another DOI than it has: the app says so; marks of footnotes in names, a colon at the end of a title and "χ²" with accents as LaTeX. After a second one: the link names the folder too where two PDFs of a paper have one name (`fileRef`), and a quote whose highlight is in another PDF of the paper opens that one; *To notes* no longer saves the PDF when automatic saving is off (`readerMarks` reads the unsaved bytes); "black-/hole" over two lines keeps its hyphen if the page writes it so (`compound`) |
| [#91](https://github.com/LHKwan/Literature-Library/pull/91) | What a full round of test users after #90 found. Quotes: the last letter of a line that a mark misses by a hair is put back with its line break (`mended` in `marks.js`), "Bose-" over "Einstein" is one word, and words with a "[" before a link do not spoil it. Editions: an arXiv text printed in another volume years apart is not taken for a review found by its title (`_another_edition`), INSPIRE's number counts even if the title was changed there, and a paper added from a reference that names another volume and year is pointed out (`other_printing`). Names: "G.'t" + "Hooft", "Luescher" with arXiv's "Lüscher", groups such as "(FLAG)" do not count as an author when lists are compared, "Abbott et al. (LIGO Scientific, Virgo)" in the list. A paper typed by hand and added again by its number is pointed out; an arXiv number that is cut off is refused; the reader says when the file of the notes was renamed or deleted; backups say which details differ, and those that differ in nothing are one line; the buttons beside a highlight stay inside the window |
| [#92](https://github.com/LHKwan/Literature-Library/pull/92) | What the second full round found. Citations: an arXiv paper of the same title is another paper when most of its authors are missing in a published list that has several (`_other_people`); a title in which Crossref lost its formulas ("of ?4-theory") comes from arXiv or is marked; a subtitle that only INSPIRE has is pointed out; a DOI with two slashes is mended; an `@inbook` whose title is the book is a book, with "Chapter 13" as its note. Adding: an entry without a DOI is completed when its paper is added by the DOI; a title of common words is asked for as a phrase on arXiv; a heading of a reading list that is a paper leaves the reading status in force. PDFs: *Separate* keeps a name you gave and says when quotes in the notes lose their highlights; an attached copy with highlights opens first at once; the reader says when another program changed a PDF with unsaved highlights. *Look it up* ends with what was found; names on the map can be clicked; *Mentioned in* shows maths |
| [#93](https://github.com/LHKwan/Literature-Library/pull/93) | What the third full round found. PDFs: an entry remembers the names its PDF had (`names`, `renamed` in `copies.py`), so that a quote still finds its supplement after that was renamed outside the app. Citations: *Wrong paper?* asks when the PDF has the title it is filed under, also if the paper found shares its authors and words (`_looks_right`); a chapter in your `.bib` file stays one where the publisher registers it as a conference paper, and your ISBN stays; `@inproceedings` in a book of its own has its publisher; pages typed "101 - 120" print as a range. Books are recognised by their ISBN whatever their subtitle. Adding: links to INSPIRE (`numbers_of_inspire`). A project that was only a name takes the spelling of a folder made for it ("islands" for "Islands"). A service that keeps the app waiting is named in the terminal |
| [#94](https://github.com/LHKwan/Literature-Library/pull/94) | Safer on two computers (`litlib/library/elsewhere.py`): when `library.json` is changed outside the app while it is open, the app goes on with the new version and the page names what is different (`follow`, `arrived`). `saves` in `library.json` tells whether that version was made from the app's own; if not, the app's is kept beside it and asked about. A change on the page that would replace one it did not show yet is refused with the reason (`clash`, `TOUCHED` in `server.py`). `soak.py` plays the other computer too |
| [#95](https://github.com/LHKwan/Literature-Library/pull/95) | A README that shows the main features in pictures and says that the app is a beta; its table of tasks moved to the user guide, its questions to `docs/faq.md`; the pictures show an invented library (`scripts/_showcase.py`) |
| [#96](https://github.com/LHKwan/Literature-Library/pull/96) | `Open library.bat` works without conda: after the `literature` environment it tries each Python on the `PATH` and `py -3`, and takes the first that is 3.10 or newer and has pypdf; if only the packages are missing, it shows the line that installs them (`tests/test_open_library_bat.py`) |

## Known issues

Citations that no general rule can correct, because neither Crossref nor arXiv has the right data. Correct them by
hand in *Details*, which locks the entry. Each could only be corrected by naming the paper or the person in the
program, which is not done without the owner's decision.

- **Spelling mistakes in the journal's record** stay (one Nucl. Phys. B paper lists "Gaberdie" for Gaberdiel), unless
  arXiv has another spelling and the first page of the PDF has that one and not the journal's (`names.settled`).
  INSPIRE does not decide it, since it often copies arXiv's spelling, with its mistakes; but where it differs, the entry is
  marked *check details* when it is added (#73). The journal's website is not
  asked: many refuse programs, and Crossref's record comes from the publisher. The owner decided to leave the rest (26 December).
- **Given name and surname exchanged** by the journal, mostly in Chinese and Vietnamese names, are put right only with
  the arXiv entry ("Jiang" + "Ke-Xia").
- **Surnames of several words** cut by the journal or by arXiv's plain list of names ("Bhaskar Sen" + "Gupta") are put
  together if the first word is often the start of a surname, or if INSPIRE has the paper with the whole surname. A
  paper that INSPIRE does not have, mostly outside high-energy physics and astronomy, keeps the name as registered.
- **Titles and names in Russian, or with a lost letter** ("Ra�ada") are replaced by arXiv's; without an arXiv entry they
  stay, unless INSPIRE or the line you typed has the same words with the letter (#82), and LaTeX needs a Cyrillic font for them.
- **PDFs without a number** are identified by the first lines of page 1 only if one paper fits exactly, title and first
  author; where a journal's name or a collaboration stands above the title in the same letters, or two printings have one
  title, they stay *unidentified* and *Find it* offers what is found.
- **A formula that the publisher lost** stays lost if arXiv's title differs in another word as well ("representation of
  and quantization").
- **The year** of a paper that went online in November or December for the next year's volume is right only if it is in
  one of the first two issues; print and online years can differ by one from INSPIRE's (then marked *check details*).
- **Words that the publisher ran together** next to a formula ("p-adicL-functions andp-adic"), and titles registered
  all in capitals, stay without an arXiv entry: where the words part, or which are names, cannot be told.
- **Particles** that Crossref has put with the given name of a Portuguese or Spanish author stay a guess where INSPIRE
  does not have the paper ("Maria de Fátima Silva" may be sorted under "de Fátima Silva").
- **The year of a book** can be that of its e-book, which is what the publisher registered: it is marked *check details* where INSPIRE or Open Library
  has another year for the printed edition, else nothing says so.
- **J. Stat. Mech.** is cited with the year as its volume, as the journal does; INSPIRE writes year and month ("1706").
- **Titles that lost their second half** before #71 ("Planck 2018 results", without "VI. Cosmological parameters") get it
  back when the entry is fetched again (`--refresh`); the program cannot see that something is missing.
- **PDFs whose letters have no meaning** ("critical" without its "c", or signs instead of words) are searched, quoted and
  summarised as they are, and marked *no readable text* or *text has gaps* if it is bad enough to be seen by counting letters: joined letters (ff, fi) are put right, since their places in TeX's fonts are known, other letters are not.
- **A thesis that is only on arXiv** is cited as a preprint, since arXiv does not say what it is: choose *Thesis* in *Correct details…*.
  It is marked *check details* if Semantic Scholar knows a DOI for it.
- **A conference paper without a DOI** (NeurIPS, ICLR, ICML) stays a preprint, marked *check details*, until you press *Fill in the conference…*
  and save: Semantic Scholar has the name and year, but often no pages, and no free source has the full titles of the proceedings.
- **A title pasted in a reading list** above lines with papers is read as their heading; the preview lets you say that it is a paper.

## Limitations

- One user at a time. The app may be open on two computers with the same synced folder, and follows what arrives, but changes made on both before
  they are exchanged are not merged: both databases are kept, and the app asks.
- Identification needs an arXiv ID or DOI somewhere in the PDF; scanned papers without one
  must be identified by hand.
- Only PDFs on arXiv and open-access ones can be downloaded, and some journals (those of the American
  Physical Society, for example) refuse programs even for these: save such PDFs by hand.
- Previews are grayscale, of the top of the first page.
- Ask and AI summaries need an internet connection. Gemini is bound by Google's free limits
  (a few hundred requests a day); Claude uses your Anthropic API credit. Answers can be
  wrong, so check them against the paper.
- The version check knows arXiv versions only; a newer journal version (an erratum, say) is
  not detected.

## Third-party software

- [pdf.js](https://github.com/mozilla/pdf.js) 6.5.438 by Mozilla, Apache License 2.0
  (included in `library_tools/pdfjs/`, with its license).
- [MathJax](https://www.mathjax.org/) 3.2.2, Apache License 2.0 (included in
  `library_tools/mathjax/`, with its license; unchanged files of the npm package's `es5/`).
- [pypdf](https://github.com/py-pdf/pypdf) (BSD) and
  [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) (Apache 2.0 / BSD, with PDFium).
