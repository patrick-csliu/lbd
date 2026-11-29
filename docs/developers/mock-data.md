---
# Help search (plan 25, decision d): developer pages rank below the user pages for a user's words.
search:
  boost: 0.3
---
# Mock data

For working on LBD itself: made-up `.lbd` files to try LBD Viewer with, and to test it: a Library of hundreds of files with
labels, files for Explore's panels, large files, a measurement being written. Every generator uses a fixed
random seed, so it makes the same files every time.

## One command

```bash
uv run python scripts/make_mock_data.py FOLDER
```

FOLDER (empty or new) then holds everything below. Add it to a viewer as one folder, or open a
test viewer on it at once with [`scripts/dev_viewer.py`](index.md#quick-start-for-developers).

| Folder | What is in it | Made by |
|---|---|---|
| `Lab library/` | about 300 measurements (`--files N` for more or fewer): `Lab data/` sorted by date (`YYYY/MM/DD/`) and `Shared/` sorted by project | `viewer/tests/mock_library.py` |
| `Panels/` | files for Explore's panels: several values on one axis, 3-D maps with a slider, values over different axes, many values, I/Q readout, data points with a shape, variable sweeps (format 2.0), uneven grids | `viewer/tests/mock_values.py` |
| `Large/` (not with `--small`) | the four engine tests, about 214 MB: a curve of 1 000 000 points, 1000 traces × 10 000 points, a 4001 × 4001 map, and a small map with uneven x ([below](#large-files-and-uneven-grids)) | `viewer/tests/mock_large.py` |
| `Examples/` | the example files: a Rabi curve, a temperature map, a resonator power sweep, an I/Q readout, a style file and a figure | `examples/make_examples.py` |
| `Live/` (with `--live`) | a measurement being written slowly (it runs on in the background; the script prints its process), and one that stopped before finishing | `viewer/tests/mock_live.py` |
| `Broken/` (not with `--healthy`) | every kind of failed or odd file LBD knows, in four folders ([below](#failed-and-odd-files)) | `viewer/tests/mock_broken.py` |
| `_config/` | the presets the mock files name (`--config DIR` puts them elsewhere; [below](#looks-and-styles)) | `viewer/tests/mock_styles.py` |
| `MOCK-INDEX.md` | every special file: its case, what it tests and what LBD should do ([below](#what-a-file-tests)) | `viewer/tests/mock_index.py` |

Options:
- `--files N` (the Library's size), `--no-labels`, `--many-labels` (long lists, below);
- `--small`: the panel files with few points, and no `Large/` (quick); `Broken/` stays, as it is small;
- `--live` and `--live-seconds S`;
- `--healthy` (below);
- `--broken-only`: only `Broken/` and `MOCK-INDEX.md`, in seconds, to try failed files;
- `--config DIR`: where the presets the mock files name are written (default `FOLDER/_config`),
  never your own settings folder.

### Healthy data to play around with

The mock data is made for testing, so it holds files and labels
that are broken or in conflict on purpose (listed below). `--healthy` leaves all of them out: no
`Broken/`, no damaged file, no copies or copies in conflict, no files without an id, no missing file, no
sync conflict copy of a labels file, no style combination that warns (S11, S16–S19), and with `--live`
no measurement that stopped before finishing. The looks and the other style combinations stay. The labels, the examples,
the panel files and (without `--small`) the large files stay:

```bash
uv run python scripts/make_mock_data.py FOLDER --healthy --small
```

## Failed and odd files

`Broken/` holds a file for every kind of failed or odd file LBD knows. Each folder has a
`README.txt`, one line per file: its case, what is wrong, and what LBD should do (read, warn, refuse,
Repair or Recover, with the words its message must hold). The files are named by their case in
words.

| Folder | What it holds | Made from |
|---|---|---|
| `Broken/format/` | files broken one way at a time: the format and version, the required groups, axes, values, categories and data points, variable sweeps, labels, the saved view, damaged files | `tests/crosslang/broken.py` (the table every language's tests use) |
| `Broken/saved-views/` | saved views (`"lbd_view": 2`) with every key and matplotlib calls, keys only a newer LBD writes, odd units, views that draw loudly, and a view and styles an older LBD wrote (R18: not read) | `tests/oracles/fixtures.py` (the check-2 files) |
| `Broken/while-measuring/` | W1–W10, what a stopped or killed writer leaves. To recover: a stopped `.writing` file, one killed while it was finished, a variable sweep stopped in a row, another computer's with an old heartbeat. To repair: a finished file killed while it was changed. Also a rescue file, a save that kept both copies (`name (2).lbd`), a read-only file, an empty `.writing` | `viewer/tests/mock_broken_live.py` (with the file-safety tests' writer) |
| `Broken/limits/` | L1–L5, files at the edge of the format: metadata entries just under and over 64 KB, a recovered file, a valid file with every format 3.0 feature, what a save left out | `viewer/tests/mock_broken_live.py` |

The READMEs and `MOCK-INDEX.md` list every file; the sources above hold the cases themselves.

## Looks and styles

Some files of `Lab library/` and `Panels/` get a saved view and a style of their own
(`viewer/tests/mock_looks.py`), so the Figure page has something to show:
- every plot type has a file with its saved view;
- styles are set in each of three ways: the Figure page's Style section, **All style settings…**,
  and JSON only. "JSON only" means view settings no Figure page field edits (an `axes` property
  such as `xmargin` or `facecolor`, `mappable.alpha`), set in **View as JSON…**; the same files
  have the view settings the page's fields edit too (`lines`, `axes.yticks`, limits);
- calls (`axvline`, `annotate` …, as the Annotations section writes them, and others), with and
  without labels, their numbers in the file's numbers.

`viewer/tests/mock_styles.py` writes `Styles/`: a file for each combination of a saved view's
`style_name`, `style_base` and `style` (S1–S19), at least two per preset name. They cover up to
date, a preset changed since, a deleted or renamed preset, a style file, a base without a name,
a base with unknown keys or bad values, and what an older LBD saved (S19: its own changes and
complete style of style version 3, never read). Beside them a preset of an older LBD,
`older-look`, is left in the settings folder: the Styles page lists it as made by an older LBD,
not used. The presets they name (`lab`, `talk`, and `group`,
renamed from `lab-2025`) are written into `_config/styles/`, and the style file is
`Styles/paper.lbd.json`. `dev_viewer.py` uses that folder as the viewer's settings, so they are on
the Styles page (**Files using it…**, **Update files saved with it**): for the mock data it makes,
and for a `FOLDER` that has a `_config` (`--keep-settings` uses another folder instead, without
them):

```bash
uv run python scripts/dev_viewer.py FOLDER
```

or set `LBD_CONFIG_DIR=FOLDER/_config` for `lbd-view --dev`.

## What a file tests

Every special file says what it is for, from one row per file (`viewer/tests/mock_cases.py`):
- a file LBD can read holds it itself: its **title** starts with the case ("S5 · …"), its
  **description** says what it tests and what to expect, and a metadata group `mock` holds `case`,
  `tests`, `expect` and, for a file with a look, `style` (`name`, `base`, `own`, `set_with`,
  `settings`) and `view`. Explore's File contents shows the group;
- a file LBD refuses is named by its case in words, and its folder's `README.txt` says the rest;
- `MOCK-INDEX.md`, at the top, lists every special file in one table per kind.

The Library's search finds them: `meta.mock.case:S5` lists the S5 files,
`meta.mock.expect:warn` the files that should warn.

`viewer/tests/test_mock_data.py` makes the mock data (small) and opens every special file through
the viewer's routes: the file summary, its Library row, Explore and the Figure page. It checks that
no answer is a server error and that each file is read, warned about, refused, or offered Repair or
Recover as its row says, and that the rows cover every plot type, the three ways to set a style,
S1–S19 and each `Broken/` folder.

## The Library and its labels

`mock_library.py` writes simulated measurements of five kinds: resonator sweeps, Rabi, qubit
spectroscopy, T1 and fridge logs. They were made over two years, in several time zones, with
titles, descriptions and nested metadata to search. Its special cases (`SPECIAL`) are the ones a
list must handle:
- a damaged file;
- a file without a title;
- the same file name in two folders;
- a file of single numbers only;
- a measurement just before midnight.

With labels (the default of `make_mock_data.py`; `mock_library.py FOLDER N --labels`), about
two thirds of the files get:

| Label | What the mock library gives |
|---|---|
| ★ Star | about 15 % of the files |
| Project | one of `LABEL_PROJECTS`, nested 1–3 levels (`Qubit A/Device 3/Cooldown 7`, `Resonator chip 3/Wafer 12/Die 4`), or none |
| Users | 0–3 of `LABEL_USERS`, in groups and sub-groups (`Lab A/Qubit team/Alice`, `Lab B/Bob`, `Guest`) |
| Tags | 0–4 of `LABEL_TAGS`: flat and nested (`flux/bias`, `quality/redo/more averages`), and one long tag to see how lists and chips cope |
| Comment | none, one line, several lines, or a long one |
| Kept without a file | `KEPT`: a project, a user and a tag no file has yet (as **+ New** makes them), in the open folder's labels file |

It also makes the cases labels must survive:
- an identical copy (sharing its labels);
- a copy changed after copying (a conflict);
- files written before format 1.1 (no id);
- a labelled file deleted outside LBD (listed as missing);
- a sync tool's conflict copy of a labels file.

The label vocabulary is at the top of `viewer/tests/mock_library.py`: change `LABEL_*` or `KEPT`
to try other names.

Long lists: `--many-labels` (`make_mock_data.py`, `dev_viewer.py`, `mock_library.py`) uses a
large vocabulary instead (`many_labels()`): 300 users in 4 labs and 20 teams, 800 tags (some
nested 4 deep), 60 projects, and a few names over 80 characters. Every label is kept in the open
folder, so the lists are long even where few files have them. The tests use it through the
`many_labels_files` fixture.

## Large files and uneven grids

`Large/` holds the engine tests the Explore view was measured with. They have the same numbers as
the Labber logs made from the same definitions, noise included (`mock_large.rng` is that test's
random generator), so LBD and Labber can be compared on identical data. Written in a few seconds;
`--small` leaves them out.

| File | What is in it | What to look for |
|---|---|---|
| `1 accuracy.lbd` | one curve of 1 000 000 points: a sine with noise | nothing is lost when the view is reduced to the screen's pixels: the one-point spike (5 at x ≈ 0.731), the three-point dip (−3 at x = 0.2) and the gap of 100 points (x = 0.5 to 0.5001, a break in the line when zoomed in) all show, zoomed out and in |
| `2 traces.lbd` | 1000 traces × 10 000 points, one dip per trace | the dip moves from 4.5 GHz (trace 0) to 5.5 GHz (trace 999); trace 437 alone has a spike (+3 dB at 5.4 GHz) |
| `3 map.lbd` | a 4001 × 4001 map with a resonance that bends with flux | one hot cell (+10 dB at 4.6 GHz, 0.4005 mA) still shows when the map is reduced; the 16 × 16 checkerboard of +5 and −15 dB in the top right corner (5.97–5.98 GHz) is seen as squares when zoomed in, not as stripes or a blur |
| `4 small map.lbd` | a 5 × 4 map, x = 1, 2, 4, 8, 16, value = column + 5 × row | cells get wider to the right, each edge halfway between two values (1.5, 3, 6, 12); a click reads the cell under it (its value says which column and row) |

The uneven grids are small, so they are in `Panels/` and in every test run:

| File | What to look for |
|---|---|
| `20 uneven map.lbd` | both axes' steps grow: cells get wider to the right and taller to the top, edges halfway between values; value = column + 10 × row, so a click shows whether the right cell was read |
| `21 log axis map.lbd` | a log-spaced axis, saved with a log x scale: there every cell has the same width; on a linear scale they grow |
| `22 uneven curve.lbd` | a curve with points dense near its peak (x = 0.5) and sparse away from it: cursors and the peak snap to the stored points |

## Each generator on its own

```bash
uv run python viewer/tests/mock_library.py FOLDER [N] [--labels] [--many-labels]   # the Library (N files, default 300)
uv run python viewer/tests/mock_values.py FOLDER [--small]          # the panels' files
uv run python viewer/tests/mock_large.py FOLDER                      # the large files (engine tests)
uv run python viewer/tests/mock_live.py FOLDER [--kind KIND] [--name NAME] [--seconds 120]   # a measurement being written
uv run python viewer/tests/mock_live.py FOLDER --stopped             # and one that stopped before finishing
uv run python viewer/tests/mock_live.py FOLDER --copy-to OTHER --as-computer LAB-PC
uv run python examples/make_examples.py [OUTDIR]                     # the examples (keeps saved views)
```

`mock_live.py` writes one measurement, a step a second, for `--seconds` (default 120). `--kind`
chooses what, and `--name` the file's name (without `.lbd`; the default is by the kind):

| `--kind` | Default name | What grows | Saved plot |
|---|---|---|---|
| `map` (default) | `live sweep` | a power sweep, one trace of S21 against frequency a step; and a temperature log | map |
| `curve` | `live fridge log` | a cool-down log: mixing chamber, still and 4 K plate, a point a step | curve (mixing chamber) |
| `scatter` | `live single shot` | single-shot readout: a shot a step, the I/Q point for ground and for excited | scatter in the I/Q plane, coloured by the state |
| `variable` | `live variable sweep` | a variable sweep (an axis group, format 2.0), one power a step, each with its own frequencies | as Explore chooses |

`--variable` is the same as `--kind variable`. Only the live measurement is written unless
`--stopped` asks for `stopped sweep.lbd.writing` too, a measurement that stopped before finishing
(to try Recover on). Stop the script with Ctrl+C to see a running one become "stopped".

`mock_live.py --copy-to OTHER --as-computer LAB-PC` also copies the file being written, and its
heartbeat, into OTHER every few steps, as a sync tool would bring them from another computer.
Open OTHER in the viewer to see "Measuring on LAB-PC", then "No sign …" once it stops.

## In the tests

The tests import the same modules:
- `viewer/tests/conftest.py`'s fixture `library_files` writes the mock Library (120 files);
- `values_files` writes the panels' files with `small=True`, the same structure with few points;
- the large files are not used by the test suites (they take seconds and 214 MB);
  `tests/scripts/test_mock_data.py` checks that `make_mock_data.py` writes them without `--small`;
- `test_mock_library.py` checks that the special cases and the labels are there;
- `scripts/make_screenshots.py` uses them for the documentation's pictures.

To add a case:
1. Add a maker to the module (e.g. a new entry in `mock_values.MAKERS`, or a file in
   `mock_library.SPECIAL`).
2. Check it in `test_mock_*.py`.
3. Use it from a test through the fixture.

Keep the arrays small, so the whole Library stays quick to write (10 000 files in about a minute).
