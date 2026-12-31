# Questions and answers

The [README](../README.md) shows what the app does; the [user guide](../library_tools/README.md) explains every feature.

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
([more](../library_tools/README.md#onedrive-dropbox-and-other-cloud-folders)).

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
the [user guide](../library_tools/README.md#on-a-shared-computer)).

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
