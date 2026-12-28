---
name: test-users
description: Plan and carry out a run of simulated test users (PhD students who use the literature library for a week) and report what they found. Use when asked for test users, a usability run or a trial by users. Always needs the owner's go for each run before it starts.
---

# Test-user run

Simulated users find what tests cannot: unclear words, wrong citations of real papers, and
features that fail together. They are the most expensive check there is, so they come last.

## Rules of the owner

1. **Ask before every run**, and start only after a clear yes to this run. A yes to an earlier
   run, or to a plan that mentions one, does not count. If the owner asks for a run themself,
   that is the yes. Correcting faults does not include a new run.
2. **Run at night**, in the owner's time zone, unless the owner says now.
3. **Small by default:** one user, about 30 calls, aimed at what changed since the last run.
   Three users with a week each only when the owner wants a full run.
4. **Save tokens:** at most 3 pictures per user in the whole run; papers are read as text
   (`pdftotext`), never as pictures; the page is read with `look()`; areas do not overlap.
5. The repository is public. Reports, pictures, downloaded papers and folders never go into it.
6. Users never get round a bot check or a blocked site.
7. **Improve first.** Before each run, work through what the last one left open, starting with what cost the most points
   (see the rubric), so that a higher score is more likely than not. A run on an unchanged program says nothing new.
8. **Points by category**, always with [rubric.md](rubric.md), so that runs can be compared. The report to the owner has a table
   with the points of each category, now and in the last run.
9. A run that sets a new baseline tries every feature in [features.md](features.md), and says which could not be tried.

The question to the owner names: what is tested and why now, how many users, when, and the
expected cost. A full run (3 users, 5 days, about 45 calls each) took about 580,000 tokens.

## Before the run

1. Do what costs nothing first: the steps of the `verify-change` skill, with new seeds. Correct
   what they find. Users should not spend their time on faults a script can see.
2. Read the reports of earlier runs (project notes), above all what was left open on purpose.
3. Choose the users from [areas.md](areas.md): areas without overlap, and what changed gets the
   most time. For a check of corrections, use the *re-check* form there.
4. Make the folders, outside the repository:
   - copy `people.example.json`, change names, fields, papers and awkward files; take papers that
     earlier runs did not use;
   - `python .claude/skills/test-users/scripts/folders.py PEOPLE.json BASE`
5. Fill in [brief.md](brief.md) once: replace every `{...}`. Write one short file per user with
   their area. Try `scripts/browser.py` yourself once, so that no user loses calls on it.

## During the run

Start one agent per user, side by side, with a cheaper model that is good enough (Sonnet did
well). Give each only: the brief, their own file, their inventory. Do not tell them about known
faults, or what you expect. Do not correct the program while they work.

## After the run

1. **Repeat every blocker and major yourself** before you believe it; also anything that sounds
   like the user's own snippet. Find the cause in the code. Drop what does not repeat, and say so.
2. For each loss of data, add the case to `soak.py` of the `verify-change` skill.
3. Compute the points of each category and the total as in the rubric. If a finding was not true, correct the points of that
   category and say so. Report to the owner, short: the scores and "would you trust it with your papers"; blockers and
   majors with their cause; what was tried and is fine in one paragraph; the corrections you
   propose, grouped into few pull requests; what you would leave as it is, and why.
4. Wait for the owner's go before starting the corrections, unless it was given with the run.
5. Save in the project notes: version tested, users, scores, where the reports are, what stays
   open on purpose, and the tokens used.
6. Stop the apps and browsers that the run started, by their process number.
