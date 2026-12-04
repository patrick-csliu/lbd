---
# Help search (plan 25, decision d): developer pages rank below the user pages for a user's words.
search:
  boost: 0.3
---
# Testing

For working on LBD itself: how to run LBD's tests, what each suite covers, and the rules the tests
follow.

```bash
uv run python scripts/test_all.py                  # everything; prints a passed / skipped / failed table
uv run python scripts/test_all.py --fast           # without the cross-language matrix and the browser tests
uv run python scripts/test_all.py --changed        # only what the changes since the last commit can affect
uv run python scripts/test_all.py --changed main   # ... since main
uv run python scripts/test_all.py --only matlab crosslang   # these suites
uv run python scripts/test_all.py --only e2e --shard 2/3    # one third of the browser tests (as a CI job does)
uv run python scripts/test_all.py --workers 1      # the viewer's tests one by one (no parallel processes)
```

## The suites

`test_all.py` has these suites (their names for `--only` in brackets):

1. each language's unit tests, as given by `[test]` in its `language.toml` [`python`, `matlab`,
   `julia`, …];
2. the viewer tests [`viewer`];
3. the check-2 oracles over generated files, without a browser [`oracles`] (see
   [Oracles and random runs](oracles.md));
4. the tests of `scripts/`, `packaging/` and `examples/` (`tests/scripts`, `tests/packaging`) [`tools`];
5. the web UI type check [`web`];
6. the documentation: a strict site build (broken links, missing anchors or bad API
   references fail it) [`docs`], every code example in the docs [`examples`], and the docs
   check [`docs-check`] (see [The docs check](#the-docs-check));
7. the cross-language matrix [`crosslang`] and file safety in every language [`safety`];
8. the viewer in a real browser [`e2e`] (see [Several viewer pages](#several-viewer-pages));
9. the seeded random browser runs [`random`], only with `--perf`, `--only random` or when their
   own files changed (see [Oracles and random runs](oracles.md));
10. the Explore benchmark [`benchmark`], only when the drawing code changed (see
    [Performance](#performance)).

A suite whose program (e.g. `matlab`, or Playwright's Chromium) is missing is reported as
skipped, not failed.

The suites run side by side, four at a time (`--jobs N`), the longest first; the benchmark runs
alone afterwards, since it measures time. A viewer or browser test that fails while the other
suites load the computer runs again alone at the end, and the summary names it ("failed side by
side, passed alone"); one that fails alone too fails the run.

Nothing hangs the run. A browser test still running after 5 minutes (15 for a seeded random run)
prints where every thread is and ends its process; pytest-xdist reports that test as crashed and
goes on with a new worker. The limit is in seconds in `LBD_E2E_TEST_LIMIT`; `0` turns it off, for
a debugger. A suite's command still running after 90 minutes is stopped with everything it
started (`--suite-limit MIN`; 30 minutes on GitHub, where each job also stops after 60), and the
summary shows what it printed until then.

### Inside a suite

Tests run in parallel too ([pytest-xdist](https://pytest-xdist.readthedocs.io/)):
- The browser tests run in several processes, each taking whole test files (`--dist loadfile`):
  by default one per core but one, and no more than the memory holds (about 2 GB each, for a
  Chromium, a viewer and its preview workers). `--workers N` sets the number.
- The viewer's other tests use 2 processes.
- Each test has its own viewer server (on a port already bound for it), settings folder, data
  folder and browser window, so tests don't see each other.
- A test that needs the computer to itself gets `@pytest.mark.serial`: it runs after the
  parallel part, one by one.

The same with plain pytest:

```bash
uv run pytest -n 3 --dist loadfile -m "not serial" viewer/tests/e2e
uv run pytest -m serial viewer/tests/e2e
```

### Shards

Shards split the browser tests between machines:
- `--shard I/N` (or `LBD_SHARD=I/N` for plain pytest) runs part I of N.
- Whole files are dealt out by their time in `viewer/tests/e2e/durations.json`, the longest
  first, so the parts take about as long each (`viewer/tests/e2e/shards.py`).
- A new test file counts as the median until the times are recorded again with `uv run python
  scripts/test_all.py --only e2e --record-durations` (after adding or slowing down tests;
  commit `durations.json`).

### What `--changed` runs

`--changed` picks the suites from the files changed since the given commit (or not committed
yet), and prints which it chose and why:

| Changed | Runs |
|---|---|
| a language's folder | its tests, the cross-language matrix, the doc examples; for the Python module also everything built on it |
| `viewer/src/` | the viewer and browser tests, the oracles |
| `viewer/web/` | the type check, the browser tests |
| `tests/oracles/`; `random_walk.py`, `test_random_*` | the oracles; the random runs |
| `docs/` | the docs build and examples |
| `scripts/`, `packaging/`, `tests/` | the tools |
| `planning/`; a file it doesn't know | nothing; everything |

Run everything before a release (with `--perf`), and when a change is wide.

### On GitHub

`.github/workflows/tests.yml` runs `test_all.py` on Linux, Windows and macOS for every push to
`main` and every pull request, the browser tests included, in jobs that run side by side:

| Job | What |
|---|---|
| Web UI | built and type-checked once; the other jobs download it |
| Suites (per system) | `--fast` |
| Browser tests | in shards (3 on Linux and Windows, 2 on macOS), each in parallel inside |
| Cross-language (per system) | the matrix, without MATLAB |
| File safety (per system) | `--only safety`, without MATLAB's part |
| Seeded random browser runs (Linux) | `--only random` |
| MATLAB | with MathWorks' GitHub actions, because MATLAB isn't on `PATH` there |

The documentation's MATLAB examples and the matrix's MATLAB part don't run on GitHub, so run them
locally before a release. Chromium and, on Linux, Arial (the default style's font, from
Microsoft's core fonts package) are cached between runs. A failed suite's last 40 lines show as
an annotation on the run's page, readable without signing in (`test_all.py` prints them as GitHub
`::error` lines).

### Single suites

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
| Doc examples | `uv run python scripts/check_doc_examples.py [--lang python matlab julia toml] [-v]` |
| Docs check | `uv run python scripts/check_docs.py [-v] [--site DIR] [--search]` |

Run the cross-language matrix after any change to a module or the spec; its fixture is
[below](#cross-language-fixture).

## Performance

The Explore view must stay fast on large data. That is checked in two ways:

| What | How | When |
|---|---|---|
| Why it is fast: each view is drawn once (no second layout, also deep in and with an axis offset), drafts reduce half the pixels with the same axes, maps and many curves are read from their pyramids, many curves are one picture with one axis | ordinary tests in `viewer/tests/test_explore.py`: exact, and the same on every computer | every test run |
| The Library's search is fast: 20 000 indexed files, a search with 6 parts and a `meta.` comparison with a unit (aim: under ~100 ms; the test allows 0.5 s on a busy computer), its facets and suggestions; the times are printed (`pytest -s`) | `viewer/tests/test_search_speed.py` (serial: run alone) | every test run |
| How fast it is: times of opening, the full view, zooming and panning (drafts), the sharp picture, picking, moving a cursor and applying operations, on 1000 traces × 10 000 points, a 4001 × 4001 map and a curve of 1 000 000 points | `scripts/benchmark_explore.py`: prints a table and compares it with earlier runs *on the same computer* | when the drawing code changed since the last run on this computer, before a release, or when asked |

```bash
uv run python scripts/test_all.py --perf               # everything, the random runs, and the benchmark whatever changed
uv run python scripts/benchmark_explore.py             # the benchmark alone
uv run python scripts/benchmark_explore.py --history   # earlier runs on this computer
```

`test_all.py` runs the benchmark when a file of the drawing code (`lbd/plot/`, the viewer's
`explore.py`, `uv.lock`) changed since its last run on this computer, else reports "not needed".
`--fast` skips it; GitHub never runs it, since shared machines vary too much.

Each time is the fastest of three repeats (a busy computer only adds time). The baseline is the
median of this computer's last five passed runs, in `.benchmarks/explore.jsonl` (not committed).
A time more than 30 % *and* 10 ms slower than the baseline, also when measured once more, fails
the run, and a failed run doesn't join the baseline. When a run fails:

- the table's note says whether the reference work (numpy and matplotlib doing what a frame does,
  without LBD's code) was slower too: then the computer was busy or slowed, so run it again;
- if the slowdown is the price of a wanted change, `--accept` makes this run the new baseline;
- otherwise `--history` lists the runs and their commits, to find the change.

## Mock data in the tests

The viewer's tests write their files with the mock-data modules (`viewer/tests/mock_*.py`), through
the fixtures `library_files` (the mock Library) and `values_files` (the panels' files, small).
Every generator, and how to add a case, is described in [Mock data](mock-data.md).

## Rules the Python tests follow

- No test asks GitHub for a new version: `viewer/tests/conftest.py` replaces
  `updates.ask_github` with one that fails as if offline (`test_updates.py` gives fake answers),
  and a test that starts a real viewer process sets `LBD_NO_UPDATE_CHECK=1`
  (`smoke_test_app.py` does).
- No test touches your real settings: the root `conftest.py` points `LBD_CONFIG_DIR` and
  `LBD_RUNTIME_DIR` (the "running viewer" record) at fresh temporary folders for every test, and
  closes all matplotlib figures afterwards.
- An unexpected LBD warning fails the test: `pyproject.toml` turns `lbd.LBDWarning` (and
  its subclasses) into errors; a test that expects one uses `pytest.warns(...)`. Nothing in LBD
  may change or drop input silently, so every such case is an error or a warning, and is tested.
- Scripts are imported by path with the `load_module` fixture (`load_module("scripts/languages.py")`).

Environment variables that change a test run (besides `LBD_E2E_TEST_LIMIT`, `LBD_SHARD` and the
random runs' `LBD_RANDOM_SEEDS` / `LBD_RANDOM_STEPS`):

| Variable | Does |
|---|---|
| `LBD_FINISH_SEEDS` | how many seeds `tests/file_safety/python/test_finish_seeds.py` tries per case (default 200) |
| `LBD_TOGETHER_ONLY` | `python,julia`: the file-safety tests of several languages at once (`tests/file_safety/together/`) use only these |
| `LBD_TOGETHER_KEEP` | a folder: those tests keep their scratch files there, to look at afterwards |
| `LBD_SHOTS` | a folder: `test_file_contents_panel_e2e.py` saves its screenshots there |

## Several viewer pages

The viewer can be open in several browser tabs (pages) at once. They must never lose unsaved
work or hold one file twice. The rules live in one module, `viewer/src/lbd_viewer/pages.py`,
and are tested in three layers:

| Layer | File | What it checks |
|---|---|---|
| Rules | `viewer/tests/test_pages.py`, `test_pages_http.py` | Each rule alone, with a fake clock: one page per file, delivery and its timeout, moving tabs (done, cancelled, timed out, completed twice), locks, sleeping and closed pages, dropped connections, commands sent again until confirmed, the page list sent to every page, events; and the endpoints. |
| Random sequences | `viewer/tests/test_pages_random.py` | 300 seeded random runs of 1–4 simulated pages that open, close, move, sleep, wake, close, lose their connection or an answer, rename and trash. After every step it checks that a file is usable in at most one page, that each page shows exactly what it owns, and that each page knows the live pages. A failure names its seed, so it can be replayed. |
| Real browser | `viewer/tests/e2e/` | A viewer with short timeouts in headless Chromium (Playwright), used like a person would: delivery to the page used last, moving tabs with unsaved changes, a move whose target closes, rename and trash seen in another page, the overwrite question. `test_pages_robust_e2e.py` does it in unusual ways (pages closed without goodbye, numbers reused, crossing moves, reloads mid-move, a lost answer), and a seeded random *chaos* run checks after every step that the pages agree with each other and with the viewer. |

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

## Coverage

```bash
uv run coverage run --source=lbd,lbd_viewer -m pytest
uv run coverage report -m
```

(`coverage run` rather than `pytest --cov`, because pytest imports `lbd` while reading the
warning filter, before `--cov` starts measuring.) The Python modules are covered to about 96 %;
what is left is mostly platform-specific branches (frozen app, missing optional packages).

## Examples in the docs

The Examples section is made from `examples/`:
- `examples/python/<name>.py`, its docstring with a `Section: tasks|gallery|styles` line, and its
  explanation `<name>.md` ("How it works", functions linked to the reference);
- the same example in another language as `examples/<language id>/<name>.<ext>`, its first line a
  comment `Uses: …`.

`uv run python scripts/make_gallery.py` runs them all (MATLAB and Julia where installed), writes
the pages, pictures and printed outputs (`docs/examples/`) and the gallery entries of the nav, and
checks that a gallery file written from another language draws like the Python picture. A new
example also needs its name in `ORDER`, and `Tasks:` lines that use the names in `TASKS`.

`--check`, run by `tests/scripts/test_examples.py`, fails on:
- a page, the index or the nav out of date;
- a missing output, or a changed Python task output;
- a picture that differs by more than 0.1 % of its pixels. Pictures are compared only on the
  system and matplotlib version recorded in `docs/examples/img/pictures.json`.

## Documentation examples

`scripts/check_doc_examples.py` runs every code block of each language (`python`, `matlab`,
`julia`) in `README.md`,
`languages/*/README.md` and `docs/`, including the ones inside content tabs. Each block runs in
a fresh temporary folder after a short prelude (`scripts/doc_examples/`) that defines the sample
data examples may use: `f`, `p`, `s21`, `t`, `v`, a dataset `d`, files such as `sweep.lbd`,
and the presets `thesis` and `paper`. A `toml` block is read as TOML, and one that is a plugin's
manifest or a part of one (`[[contributions.*]]`, `[settings.*]`) is checked as LBD reads a
plugin's manifest (`lbd.plugins.manifest`).

Signature blocks (`name(args) -> T`) are skipped automatically. To skip another block, for
example one with placeholder paths, put `<!-- no-check -->` on the line before its fence. A block
that only includes a file (`--8<-- "examples/…"`) runs that file, in an empty folder of its own.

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
