---
# Help search (plan 25, decision d): developer pages rank below the user pages for a user's words.
search:
  boost: 0.3
---
# Testing

```bash
uv run python scripts/test_all.py                  # everything; prints a passed / skipped / failed table
uv run python scripts/test_all.py --fast           # without the cross-language matrix and the browser tests
uv run python scripts/test_all.py --changed        # only what the changes since the last commit can affect
uv run python scripts/test_all.py --changed main   # ... since main
uv run python scripts/test_all.py --only matlab crosslang   # these suites
uv run python scripts/test_all.py --only e2e --shard 2/3    # one third of the browser tests (as a CI job does)
uv run python scripts/test_all.py --workers 1      # the viewer's tests one by one (no parallel processes)
```

`test_all.py` has these suites (their names for `--only` in brackets):
1. each language's unit tests, as given by `[test]` in its `language.toml` [`python`, `matlab`,
   `julia`, …];
2. the viewer tests [`viewer`];
3. the check-2 oracles over generated files, without a browser [`oracles`] (see
   [Check-2 oracles](#check-2-oracles));
4. the tests of `scripts/`, `packaging/` and `examples/` (`tests/scripts`, `tests/packaging`) [`tools`];
5. the web UI type check [`web`];
6. the documentation: a strict site build (broken links, missing anchors or bad API
   references fail it) [`docs`] and every code example in the docs [`examples`];
7. the cross-language matrix [`crosslang`] and file safety in every language [`safety`];
8. the viewer in a real browser [`e2e`] (see [Several viewer pages](#several-viewer-pages));
9. the seeded random browser runs [`random`], only with `--perf`, `--only random` or when their
   own files changed (see [Check-2 oracles](#check-2-oracles));
10. the Explore benchmark [`benchmark`], only when the drawing code changed (see
    [Performance](#performance)).

The suites run side by side, four at a time (`--jobs N`; `--jobs 1` runs them one after the
other), the longest first, so a whole run takes about as long as the browser tests. The
benchmark runs alone afterwards, since it measures time. The viewer's tests and the browser
tests depend on timing: a test of theirs that fails while the other suites load the computer
runs again alone at the end, and the summary names it ("failed side by side, passed alone"); a
test that fails alone too fails the run.

**Nothing hangs the run.** A browser test still running after 5 minutes (15 for a seeded random
run) prints where every thread is and ends its process. pytest-xdist reports that test as crashed and goes on with a new worker.
The limit is in seconds in `LBD_E2E_TEST_LIMIT`; `0` turns it off, for a debugger. A suite's command
still running after 90 minutes is stopped with everything it started (`--suite-limit MIN`), and the
summary shows what it printed until then.

**Inside a suite, tests run in parallel too** ([pytest-xdist](https://pytest-xdist.readthedocs.io/)):
- The browser tests run in several processes, each taking whole test files (`--dist loadfile`):
  by default one per core but one, and no more than the memory holds (about 2 GB each, for a
  Chromium, a viewer and its preview workers).
- The viewer's other tests use 2 processes.
- `--workers N` sets the number for the browser tests; `--workers 1` runs everything one by one,
  as before.
- Each test has its own viewer server (on a port already bound for it), settings folder, data
  folder and browser window, so tests don't see each other.
- A test that needs the computer to itself gets `@pytest.mark.serial`: it runs after the
  parallel part, one by one.

The same with plain pytest:

```bash
uv run pytest -n 3 --dist loadfile -m "not serial" viewer/tests/e2e
uv run pytest -m serial viewer/tests/e2e
```

**Shards** split the browser tests between machines:
- `--shard I/N` (or `LBD_SHARD=I/N` for plain pytest) runs part I of N.
- Whole files are dealt out by their time in `viewer/tests/e2e/durations.json`, the longest
  first, so the parts take about as long each (`viewer/tests/e2e/shards.py`).
- A new test file counts as the median until the times are recorded again with `uv run python
  scripts/test_all.py --only e2e --record-durations` (after adding or slowing down tests;
  commit `durations.json`).

`--changed` picks the suites from the files changed (committed since the given commit, or not
committed yet): a language's folder runs its tests, the cross-language matrix and the doc
examples; the Python module also runs everything built on it (viewer, browser tests, oracles,
tools); `viewer/src/` runs the viewer and browser tests and the oracles; `viewer/web/` the type
check and the browser tests; `tests/oracles/` the oracles; the random runs' own files
(`viewer/tests/e2e/random_walk.py`, `test_random_*`) the random runs; `docs/` the docs build and
examples; `scripts/`, `packaging/` and `tests/` the tools; `planning/` nothing; a file it doesn't
know runs everything. It prints which suites it chose and why. Run everything before a release
(with `--perf`), and when a change is wide.

A suite whose program (e.g. `matlab`, or Playwright's Chromium) is missing is reported as
skipped, not failed.

**On GitHub** (`.github/workflows/tests.yml`), every push to `main` and every pull request runs
`test_all.py` on Linux, Windows and macOS, the browser tests included. It is split into jobs
that run side by side, so the result comes in about the time of the slowest one:
- **Web UI:** built and type-checked once; the other jobs download it.
- **Suites** (per system): `--fast`.
- **Browser tests:** in shards (3 on Linux and Windows, 2 on macOS), each in parallel inside.
- **Cross-language** (per system).
- **MATLAB.**

Chromium and, on Linux, Arial are cached between runs. A failed suite shows on
the run's page with pytest's list of failed tests, readable without signing in. MATLAB runs as a separate job with MathWorks' GitHub actions,
because MATLAB isn't on `PATH` there; the cross-language matrix and the documentation's MATLAB
examples run without MATLAB on GitHub, so run them locally before a release. The Linux machine
gets Arial (the default style's font) from Microsoft's core fonts package.

A failed suite's last 40 lines of output show as an annotation on the run's page, which can be
read without signing in (`test_all.py` prints them as GitHub `::error` lines).

To run single suites:

| Suite | Command |
|---|---|
| Python `lbd` | `uv run pytest languages/python/tests` |
| Viewer | `uv run pytest viewer/tests --ignore=viewer/tests/e2e` |
| Viewer in a browser | `uv run pytest viewer/tests/e2e` (once: `uv run playwright install chromium`) |
| Scripts and packaging | `uv run pytest tests/scripts tests/packaging` |
| All Python suites | `uv run pytest` (the root `pyproject.toml` lists every test folder) |
| MATLAB | `cd languages/matlab && matlab -batch "r = runtests('tests'); assert(~any([r.Failed]))"` |
| Julia | `cd languages/julia && julia --project=. -e 'using Pkg; Pkg.test()'` |
| Cross-language | `uv run python tests/crosslang/run_all.py [--only python julia] [--keep DIR]` |
| Web UI types | `cd viewer/web && npm run typecheck` |
| Web UI logic (plain Node, `viewer/web/tests`) | `cd viewer/web && npm test` |
| Docs build | `uv run mkdocs build --strict` |
| Doc examples | `uv run python scripts/check_doc_examples.py [--lang python matlab julia] [-v]` |

The fixture content is defined in [the cross-language fixture](#cross-language-fixture).
Run the cross-language matrix after any change to a module or the spec.

## Performance

The Explore view must stay fast on large data. That is checked in two ways:

| What | How | When |
|---|---|---|
| **Why it is fast**: each view is drawn once (no second layout, also deep in and with an axis offset), drafts reduce half the pixels with the same axes, maps and many curves are read from their pyramids, many curves are one picture with one axis | ordinary tests in `viewer/tests/test_explore.py`: exact, and the same on every computer | every test run |
| **The Library's search is fast**: 20 000 indexed files, a search with 6 parts and a `meta.` comparison with a unit (aim: under ~100 ms; the test allows 0.5 s on a busy computer), its facets and suggestions; the times are printed (`pytest -s`) | `viewer/tests/test_search_speed.py` (serial: run alone) | every test run |
| **How fast it is**: times of opening, the full view, zooming and panning (drafts), the sharp picture, picking, moving a cursor and applying operations, on 1000 traces × 10 000 points, a 4001 × 4001 map and a curve of 1 000 000 points | `scripts/benchmark_explore.py`: prints a table and compares it with earlier runs **on the same computer** | when the drawing code changed since the last run on this computer, before a release, or when asked |

```bash
uv run python scripts/test_all.py --perf               # everything, the random runs, and the benchmark whatever changed
uv run python scripts/benchmark_explore.py             # the benchmark alone
uv run python scripts/benchmark_explore.py --history   # earlier runs on this computer
```

`test_all.py` runs the benchmark by itself when a file of the drawing code
(`lbd/plot/`, the viewer's `explore.py`, `uv.lock`) changed since the benchmark's last run on this
computer; otherwise it reports "not needed". `--fast` skips it, and GitHub never runs it: shared
machines vary too much for times to mean anything there.

Each time is the fastest of three repeats (a busy computer only adds time, so the fastest is the
steadiest). The baseline is the median of this computer's last five
passed runs, kept in `.benchmarks/explore.jsonl` (not committed; one line per run, with its
commit). A time more than 30 % **and** 10 ms slower than the baseline, also when its file is measured
once more (single frames jump now and then), fails the run, and a failed
run doesn't become part of the baseline. When a run fails:

- the table's note says whether the reference work (numpy and matplotlib doing what a frame does,
  without LBD's code) was slower too: then the computer was busy or slowed, so run it again;
- if the slowdown is the price of a wanted change, `--accept` makes this run the new baseline;
- otherwise `--history` lists the runs and their commits, to find the change.

## Mock data in the tests

The viewer's tests write their files with the mock-data modules (`viewer/tests/mock_*.py`), through
the fixtures `library_files` (the mock Library) and `values_files` (the panels' files, small).
Every generator, and how to add a case, is described in [Mock data](mock-data.md).

## Rules the Python tests follow

- **No test asks GitHub for a new version.** `viewer/tests/conftest.py` replaces
  `updates.ask_github` with one that fails as if offline (`test_updates.py` gives fake answers),
  and a test that starts a real viewer process sets `LBD_NO_UPDATE_CHECK=1`
  (`smoke_test_app.py` does).
- **No test touches your real settings.** The root `conftest.py` points `LBD_CONFIG_DIR` and
  `LBD_RUNTIME_DIR` (the "running viewer" record) at fresh temporary folders for every test and closes all matplotlib figures afterwards.
- **An unexpected LBD warning fails the test.** `pyproject.toml` turns `lbd.LBDWarning` (and
  its subclasses) into errors; a test that expects one uses `pytest.warns(...)`. Because nothing
  in LBD may change or drop input silently, every such case is either an error or a warning, and
  both are tested.
- Scripts are imported by path with the `load_module` fixture (`load_module("scripts/languages.py")`).

## Several viewer pages

The viewer can be open in several browser tabs (pages) at once. They must never lose unsaved
work or hold one file twice. The rules live in one module, `viewer/src/lbd_viewer/pages.py`,
and are tested in three layers:

| Layer | File | What it checks |
|---|---|---|
| Rules | `viewer/tests/test_pages.py`, `test_pages_http.py` | Each rule alone, with a fake clock: one page per file, delivery and its timeout, moving tabs (done, cancelled, timed out, completed twice), locks, sleeping and closed pages, dropped connections, commands sent again until confirmed, the page list sent to every page, events; and the endpoints. |
| Random sequences | `viewer/tests/test_pages_random.py` | 300 seeded random runs of 1–4 simulated pages that open, close, move, sleep, wake, close, lose their connection or an answer, rename and trash. After every step it checks that a file is usable in at most one page, that each page shows exactly what it owns, and that each page knows the live pages. A failure names its seed, so it can be replayed. |
| Real browser | `viewer/tests/e2e/` | A viewer server with short timeouts and headless Chromium (Playwright), used like a person would: delivery to the page used last, moving tabs with unsaved changes, a move whose target closes, rename and trash seen in another page, the overwrite question. `test_pages_robust_e2e.py` does it in unusual ways: pages closed without goodbye or while a menu is open, numbers reused, a new browser tab closed at once, ping-pong, crossing moves, reloads mid-move, a lost answer; and a seeded random *chaos* run that checks after every step that the pages agree with each other and with the viewer. About 1–2 min. |

When a rule changes, change `pages.py` and its rule test first; the random runs then show
whether the change breaks a combination nobody thought of. To try more seeds once, widen the
`range(300)` in `test_pages_random.py`.

## The Library's search

The search syntax (`viewer/src/lbd_viewer/search.py`) is read in one place and turned into SQL in
`library.py`. Its tests: `test_search.py` (every rule and field, GitHub's examples translated, the
mistakes with their places, text → tree → text), `test_library_search.py` (the index tables and
each field over a small library, numbers with units, the time limit of patterns, facet counts),
`test_search_http.py` (the endpoints), and `test_search_differential.py`: a plain Python
reference matcher of the same rules against the SQL answer, for random searches over the mock
library (seeded; a failure names the seed and the search text). A change to a rule changes both
`library.py` and the reference, or the differential test fails.

## Check-2 oracles

LBD's second whole-project check (`planning/project-check/`, not in the repository) wrote its
rules as *oracles*: small functions that look at what LBD did and say whether a rule held, each
first shown to catch a known problem ("calibrated"). The most useful part of it runs as tests, in
two layers:

| Layer | Where | What | When |
|---|---|---|---|
| **Fast oracles** | `tests/oracles/` [`oracles`] | 30 oracles over 36 files the tests write themselves (`fixtures.py`: the check's shapes: saved views with every key, marks and matplotlib calls, curve looks, ticks in both forms, newer-LBD keys, odd units, metadata groups, "loud" views), with a viewer in the same process and `lp.plot`. About 2–3 minutes in `test_all.py` (2 processes). | every run, also `--fast` |
| **Random browser runs** | `viewer/tests/e2e/test_random_*_e2e.py`, `random_walk.py` [`random`] | Library, Explore, Figure, Styles and two pages at once: 5 fixed seeds × 20 random steps each, in Chromium, and after every step the shared browser oracles. About 2–5 minutes with five browsers side by side, about 10 one by one. | `--perf` (before a release), `--only random`, or when their files changed |

**What the fast oracles check** (one test module per group; each test's docstring names its rule,
its class of the check, and the finding that showed it was needed):

| Module | Oracles (check-2 class) |
|---|---|
| `test_outputs.py` | the page's picture = its SVG export (C11.2); the export = `lp.plot` + `lp.save`, SVG and PNG (C12.2, C11.2); the same tick labels in SVG, PNG and PDF (C11.2); each legend entry looks like the curve it names (C11) |
| `test_saved_view.py` | Save view keeps every `/plot` setting and attribute it didn't change, newer-LBD ones included (C12.3); metadata is kept or refused when set, never lost at save (rule 4) |
| `test_previews_and_leaks.py` | every file gets a Library picture (C12.1); the automatic and the chosen preview draw the first view only, as Explore does (C6.1); Explore takes only its first view from the saved one (C6.1, C6.2) |
| `test_messages.py` | no page action on a valid file gives a server error (C12.1); no programmer's text reaches the user (C9.3); Explore opens every saved view (C12.1); a script and the Figure page say each note once (C9.4); the annotations' prefix warning shows where it helps and only there (C9.6) |
| `test_units_and_facts.py` | one prefix rule for names and axes (C10.3, C11.3); a saved cut is named by where it was cut (C10.1, C10.4); the pages show the file's facts (C11.1); the search finds a file by them (C11.1) |
| `test_saved_settings_rule.py` | two spellings of one choice draw one figure, on the Figure page and in Explore (C2.2); another complex mode or another horizontal axis leaves out what was made for the saved one (C1); annotations stay on their data when the prefix changes (C10.5) |
| `test_automatic_choices.py` | histogram bins resolve a cluster with outliers, give whole numbers a bin each, show a constant at its size; a scatter's side histograms have alike bins (C7.1, C7.2) |

One exception to [the rules below](#rules-the-python-tests-follow): in `tests/oracles/` an LBD
warning is not turned into an error. The oracles run the viewer as a user meets it, where a warning
is a note in the answer; the server's threads share pytest's warning filter, so the rule would turn
every note into a server error. The oracles about notes read them from the answers instead.

**What every random run checks after each step** (`random_walk.page_problems`, `Watch`): no
error in the page and no server error (C12.1); no programmer's text in a visible message (C9.3);
no note shown twice (C9.4); the page fits its window, and the Explore and Figure pages never
scroll (C13.3, C4.1); no doubled unit prefix (C10.4). The two-pages run also checks that each file
is open in at most one page, as the viewer says (C17).

```bash
uv run pytest tests/oracles                               # the fast oracles
uv run python scripts/test_all.py --only random           # the random runs (or --perf with everything)
uv run pytest -m slow viewer/tests/e2e                    # the same with plain pytest
uv run pytest viewer/tests/e2e/test_random_figure_e2e.py  # one page's runs (naming the file runs them)
```

A plain `uv run pytest viewer/tests/e2e` leaves the random runs out (they are marked `slow`;
pytest counts them as deselected).

**Replaying a random run.** A run's steps come from its seed alone, so the same seed takes the
same steps. A failure prints the seed, the step that broke which oracle, every step before it in
words, and the command that runs it again, e.g.
`uv run pytest -m slow "viewer/tests/e2e/test_random_figure_e2e.py::test_figure[3]"`. To try other
seeds once: `LBD_RANDOM_SEEDS=6,7,8` (and `LBD_RANDOM_STEPS=40` for longer runs).

**Known problems.** A case that fails today because of a known finding is marked
`xfail(strict=True, reason="F-xxxx, plan 26")` (`helpers.known`, `helpers.cases`), and only that
case. Strict: the moment the fix lands the case passes, the run fails ("XPASS(strict)"), and the
mark is removed in that commit. A problem the oracles found that isn't filed yet has the reason
"new, not yet filed". Nothing is skipped. In the random runs a seed's mark would only be right if
the seed always reached the problem, and timing can change that. So a file that meets a known
problem is left out of that page's runs, and the case runs on its own as a strict xfail
(as `test_library_with_R22` and `test_figure_changes_a_file_with_ticks_in_the_list_form` did
until plan 26 fixed F-1302 and F-1406; both still run, as plain tests). When it passes, the file
goes back into the runs (`seeds(…, failing={seed: "F-xxxx"})` marks a seed that always fails).

**Adding an oracle:**
1. Name the rule it guards (the docs, rule 1–6 of the project, or a check-2 class).
2. Calibrate it: it must fail on a known case before its passing counts, on the code before a
   fix, or on a file made to break the rule. Note the case in its docstring.
3. If it needs a shape of file the set lacks, add one to `tests/oracles/fixtures.py` with its tags
   (`saved_view`, `marks`, `calls`, …); `fixtures.ids(*tags)` picks files by them.
4. Write it in the module of its group: a test with a docstring that says the rule, the class and
   the finding, using the helpers in `helpers.py` (comparing figures and pictures, a file's data
   twin, `programmer_text`).
5. A browser oracle is a function of the page in `random_walk.page_problems` (all pages), or an
   `extra_checks` function of one page's run (`walk -> list of problems`).

## Coverage

```bash
uv run coverage run --source=lbd,lbd_viewer -m pytest
uv run coverage report -m
```

(`coverage run` rather than `pytest --cov`, because pytest imports `lbd` while reading the
warning filter, before `--cov` starts measuring.) The Python modules are covered to about 96 %;
what is left is mostly platform-specific branches (frozen app, missing optional packages).

## Examples in the docs

The Examples section is made from the scripts in `examples/python/`. After changing one, run
`uv run python scripts/make_gallery.py`: it runs every script in an empty folder and writes the
figures, the printed output and the pages (`docs/examples/`), and the Examples entries of the
nav in `mkdocs.yml`. The code on a page is included from the script itself, so it is never out
of date. A new example `<name>.py` also needs:

- its name in `ORDER` in `make_gallery.py`;
- a docstring with a title line, a paragraph, and `Figure:`, `Code:`, `Tasks:` and `Uses:`
  lines. `Tasks:` uses the task names of `TASKS` in `make_gallery.py`, which make the "Find an
  example by task" table;
- `<name>.md` next to it: the "How it works" explanation shown on its page, with the
  functions linked to the reference (`[lp.plot][lbd.plot.plot]`).

`tests/scripts/test_examples.py` runs every example (LBD warnings count as errors) and checks
that the pages match the scripts (`make_gallery.py --check`).

## Documentation examples

`scripts/check_doc_examples.py` runs every code block of each language (`python`, `matlab`,
`julia`) in `README.md`,
`languages/*/README.md` and `docs/`, including the ones inside content tabs. Each block runs in
a fresh temporary folder after a short prelude (`scripts/doc_examples/`) that defines the sample
data examples may use: `f`, `p`, `s21`, `t`, `v`, a dataset `d`, files such as `sweep.lbd`,
and the presets `thesis` and `paper`.

Signature blocks (`name(args) -> T`) are skipped automatically. To skip another block, for
example one with placeholder paths, put `<!-- no-check -->` on the line before its fence.

## The docs check

`scripts/check_docs.py` (suite [`docs-check`], also with `--fast`) compares the docs with the
code. Only pages in the nav count. It fails when:

| Check | Fails when |
|---|---|
| Coverage | a style field, plot setting, public name of a language, `lbd-view` flag, setting, `LBD_*` variable or HTTP route is on no page (each failure says where to document it); or an HTTP API page names a route `server.py` doesn't have. A language's pages are its manifest's `[docs] pages`; a language without an extractor in the script fails |
| Help targets | an address the viewer's **?** buttons open (`docsUrl`, `HelpLink` in `viewer/web/src`) isn't a page and anchor of the site, and `scripts/redirects/*.yml` doesn't send it on |
| UI names | a bold text on a user page isn't a text of the UI (`viewer/web/src`). Keys and mouse actions are allowed when written as key names joined by `+` (`Ctrl+S`, `Shift+click`) |
| Language tabs | a page with code under `examples/` or `programs/` lacks a tab for a language that has a manifest, and its first line doesn't say "Python only" |
| Pictures | a picture a page names doesn't exist |

```bash
uv run python scripts/check_docs.py              # the checks
uv run python scripts/check_docs.py -v           # also every coverage gap, stale screenshots, lengths, repeats
uv run python scripts/check_docs.py -v --search --site DIR   # also the search top 3 (built site, Playwright)
```

Something left out on purpose goes into `scripts/check_docs.toml`, under `[allow.<kind>]`, with
its reason; an entry that matches nothing any more fails. The same file holds the pages' length
targets. The search tasks are in `scripts/docs_tasks.json`.

## Cross-language fixture

Every language's `crosslang/` scripts write and check this fixture. It is defined in
`tests/crosslang/README.md`, shown here:

--8<-- "tests/crosslang/README.md:fixture"
