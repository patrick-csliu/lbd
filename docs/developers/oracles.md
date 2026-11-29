---
# Help search (plan 25, decision d): developer pages rank below the user pages for a user's words.
search:
  boost: 0.3
---
# Oracles and random runs

For working on LBD itself: the tests that check LBD's rules over many files and in random browser
sessions. How to run all the tests is on [Testing](testing.md).

LBD's second whole-project check (`planning/project-check/`, not in the repository) wrote its
rules as *oracles*: small functions that look at what LBD did and say whether a rule held, each
first shown to catch a known problem ("calibrated"). The most useful part of it runs as tests, in
two layers:

| Layer | Where | What | When |
|---|---|---|---|
| Fast oracles | `tests/oracles/` [`oracles`] | 30 oracles over 37 files the tests write themselves (`fixtures.py`: the check's shapes: saved views (`"lbd_view": 2`) with every key and matplotlib calls, curve looks (`lines`), a view and styles an older LBD wrote (R18), ticks in both forms, newer-LBD keys, odd units, metadata groups, "loud" views), with a viewer in the same process and `lp.plot`. About 2–3 minutes in `test_all.py` (2 processes). | every run, also `--fast` |
| Random browser runs | `viewer/tests/e2e/test_random_*_e2e.py`, `random_walk.py` [`random`] | Library, Explore, Figure, Styles and two pages at once: 5 fixed seeds × 20 random steps each, in Chromium, and after every step the shared browser oracles. About 2–5 minutes with five browsers side by side, about 10 one by one. | `--perf` (before a release), `--only random`, or when their files changed |

```bash
uv run pytest tests/oracles                               # the fast oracles
uv run python scripts/test_all.py --only random           # the random runs (or --perf with everything)
uv run pytest -m slow viewer/tests/e2e                    # the same with plain pytest
uv run pytest viewer/tests/e2e/test_random_figure_e2e.py  # one page's runs (naming the file runs them)
```

A plain `uv run pytest viewer/tests/e2e` leaves the random runs out (they are marked `slow`;
pytest counts them as deselected).

## What the fast oracles check

One test module per group; each test's docstring names its rule, its class of the check, and the
finding that showed it was needed.

| Module | Oracles (check-2 class) |
|---|---|
| `test_outputs.py` | the page's picture = its SVG export (C11.2); the export = `lp.plot` + `lp.save`, SVG and PNG (C12.2, C11.2); the same tick labels in SVG, PNG and PDF (C11.2); each legend entry looks like the curve it names (C11) |
| `test_saved_view.py` | Save view keeps every `/plot` setting and attribute it didn't change, newer-LBD ones included (C12.3); metadata is kept or refused when set, never lost at save (rule 4) |
| `test_previews_and_leaks.py` | every file gets a Library picture (C12.1); the automatic and the chosen preview draw the first view only, as Explore does (C6.1); Explore takes only its first view from the saved one (C6.1, C6.2) |
| `test_messages.py` | no page action on a valid file gives a server error (C12.1); no programmer's text reaches the user (C9.3); Explore opens every saved view (C12.1); a script and the Figure page say each note once (C9.4); the annotations' prefix warning shows where it helps and only there (C9.6) |
| `test_units_and_facts.py` | one prefix rule for names and axes (C10.3, C11.3); a saved cut is named by where it was cut (C10.1, C10.4); the pages show the file's facts (C11.1); the search finds a file by them (C11.1) |
| `test_saved_settings_rule.py` | two spellings of one choice draw one figure, on the Figure page and in Explore (C2.2); another complex mode or another horizontal axis leaves out what was made for the saved one (C1); annotations stay on their data when the prefix changes (C10.5) |
| `test_automatic_choices.py` | histogram bins cover every number (also with outliers), give whole numbers a bin each, show a constant at its size; a scatter's side histograms have alike bins (C7.1, C7.2) |

One exception to [the rules the Python tests follow](testing.md#rules-the-python-tests-follow): in
`tests/oracles/` an LBD warning is not turned into an error. The oracles run the viewer as a user
meets it, where a warning is a note in the answer; the server's threads share pytest's warning
filter, so the rule would turn every note into a server error. The oracles about notes read them
from the answers instead.

## What every random run checks

After each step (`random_walk.page_problems`, `Watch`): no error in the page and no server error
(C12.1); no programmer's text in a visible message (C9.3); no note shown twice (C9.4); the page
fits its window, and the Explore and Figure pages never scroll (C13.3, C4.1); no doubled unit
prefix (C10.4). The two-pages run also checks that each file is open in at most one page, as the
viewer says (C17).

## Replaying a random run

A run's steps come from its seed alone, so the same seed takes the same steps. A failure prints
the seed, the step that broke which oracle, every step before it in words, and the command that
runs it again, e.g.
`uv run pytest -m slow "viewer/tests/e2e/test_random_figure_e2e.py::test_figure[3]"`. To try other
seeds once: `LBD_RANDOM_SEEDS=6,7,8` (and `LBD_RANDOM_STEPS=40` for longer runs).

## Known problems

A case that fails today because of a known finding is marked
`xfail(strict=True, reason="F-xxxx, plan 26")` (`helpers.known`, `helpers.cases`), and only that
case. Strict: the moment the fix lands the case passes, the run fails ("XPASS(strict)"), and the
mark is removed in that commit. A problem the oracles found that isn't filed yet has the reason
"new, not yet filed". Nothing is skipped.

In the random runs a seed's mark would only be right if the seed always reached the problem, and
timing can change that. So a file that meets a known problem is left out of that page's runs, and
the case runs on its own as a strict xfail. When it passes, the file goes back into the runs
(`seeds(…, failing={seed: "F-xxxx"})` marks a seed that always fails).

## Adding an oracle

1. Name the rule it guards (the docs, rule 1–6 of the project, or a check-2 class).
2. Calibrate it: it must fail on a known case before its passing counts, on the code before a
   fix, or on a file made to break the rule. Note the case in its docstring.
3. If it needs a shape of file the set lacks, add one to `tests/oracles/fixtures.py` with its tags
   (`saved_view`, `calls`, `older`, …); `fixtures.ids(*tags)` picks files by them.
4. Write it in the module of its group: a test with a docstring that says the rule, the class and
   the finding, using the helpers in `helpers.py` (comparing figures and pictures, a file's data
   twin, `programmer_text`).
5. A browser oracle is a function of the page in `random_walk.page_problems` (all pages), or an
   `extra_checks` function of one page's run (`walk -> list of problems`).

Next: [Mock data](mock-data.md), the files the viewer's other tests use.
