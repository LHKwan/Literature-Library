---
name: verify-change
description: Check a change to the literature library program before it goes into a pull request - run the tests, compare the behaviour with the version before, and stress the app with random use. Use after changing anything in library_tools/, when asked to verify, test or compare versions, and before merging.
---

# Verify a change

Everything here runs offline on temporary folders and costs only computer time. Never point a
script at a real library. Run commands from the repository folder.

## Setup, once per machine

```
python -m pip install pypdf pypdfium2 pytest pytest-xdist playwright
python -m playwright install chromium
```

In a cloud container Chromium may be installed already (`ls /opt/pw-browsers`). Then do not
download another one: install the `playwright` package of the same version instead
(`npm ls -g playwright` shows it, e.g. `pip install playwright==1.63.0`).

## Steps

Choose by what changed. Say in the report which steps were run and which were not.

| Changed | 1 tests | 2 compare | 3 soak | 4 sweep, monkey | 5 by hand |
|---|---|---|---|---|---|
| Docs only | no | no | no | no | read the page once |
| Python code | yes | yes | if it touches files, notes, records or scans | no | if visible |
| Page (`ui/`) | yes | yes | no | yes | yes |
| Restructuring without new behaviour | yes | yes, must be the same everywhere | yes | yes | no |

**1. Tests.** While working, run only the files that concern the change. Before the pull request:

```
python -m pytest -n auto                 # about 4 minutes with 4 processors, over 10 without -n
python -m pytest -m slow                 # after a change to starting, stopping, or long lists
```

After a failure re-run only what failed (`--lf`). Never skip or weaken a test to get it to pass.
A new feature or a corrected fault needs a test that fails without the change: check that it does.

**2. Compare with the version before.** Takes under a minute:

```
git fetch origin main
python .claude/skills/verify-change/scripts/compare.py --old origin/main
```

It runs both versions with the same made-up papers and the same random steps, and compares
every answer, file, stored record and view of the page.

- *Same everywhere* is the proof wanted for a restructuring.
- For a new feature, differences are expected. Explain each kind of difference by the change;
  what you cannot explain is a fault. Then hide the intended ones with `--ignore 'REGEX'` and run
  again, because only the first differences are shown and later ones depend on them.
- Short runs miss rare cases: keep at least the default 16 users of 120 steps.
- What the change touches must occur in the comparison. If it does not, add it: a line in
  `functions.py`, an `@action` in `random_use.py`, or a step in `walk()` of `pages.py`.

**3. Soak.** Random use of the running app with changes outside and `kill -9`; checks that no
PDF, note, entry or link is ever lost:

```
python .claude/skills/verify-change/scripts/soak.py --seeds 4 --seconds 50
```

Use other seeds each time (`--first 100`). When a user finds a loss that this missed, add it as
an action first, see it fail, then correct the program.

**4. The page.**

```
python .claude/skills/verify-change/scripts/sweep.py                 # every button once, about a minute
python .claude/skills/verify-change/scripts/monkey.py --width 900    # random clicks, keys, typing
```

`asks: ...` lines of the sweep are questions the page asked; read whether each is right.

**5. By hand.** Start the app on a copy of `examples/demo` and use the change as the reader of
the user guide would, including one odd input. `scripts/_browser.py` has `demo_app()`. Test
keyboard shortcuts with the left and the right modifier key separately.

## Is the check itself any good?

If all is green after a large change, put a fault in on purpose in a temporary copy of the
repository and see that the step meant to catch it does. A check that never failed proves little.

## Report

Lead with the verdict in one sentence. Then one line for each step: what ran, the numbers
(tests passed, users and steps compared, actions and kills), what differed and why. Name what
was not checked. Real papers, notes, paths and keys never go into the repository, which is public.
