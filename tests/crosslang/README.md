# Cross-language round-trip tests

Every language writes the same logical content to `<root>/<language id>/fixture.lbd`. Then
every language reads **every** fixture and checks it against the definition below. With N
languages, that is N × N checks.

```bash
uv run python tests/crosslang/run_all.py               # all languages
uv run python tests/crosslang/run_all.py --only python julia
uv run python tests/crosslang/run_all.py --keep out/   # keep the fixture files
```

Languages are discovered from `languages/*/language.toml`. The `[crosslang]` section gives
each language's `write` and `check` commands, and their scripts live in
`languages/<id>/crosslang/`. A language whose `requires` program is not on `PATH` is skipped
with a notice. See [languages/README.md](../../languages/README.md) for adding one.

<!-- --8<-- [start:fixture] -->
## What the scripts must do

- **write** creates `<out>/fixture.lbd` with exactly the content below, `<out>/live.lbd`
  with the language's Writer (the live fixture), `<out>/groups.lbd` (the groups fixture),
  `<out>/rplus.lbd` (changed in place with the language's `open` in mode r+, with overwrite),
  `<out>/rfill.lbd` (points never measured filled in with `open` in mode r+, without
  overwrite) and `<out>/labels.lbd` (the labels fixture).
  `<out>` is given as `{out}` / `LBD_OUT`.
- **check** finds every `<root>/*/fixture.lbd`, `<root>/*/live.lbd`, `<root>/*/groups.lbd`,
  `<root>/*/rplus.lbd`, `<root>/*/rfill.lbd` and `<root>/*/labels.lbd`, also opens every fixture and groups file with the language's `open` (read
  lazily: the same values as a full load, read whole and by part) (`{root}` /
  `LBD_ROOT`), compares each with its definition, resaves every file (see "Resaving every
  file" below), prints one line per file (`<language> reads
  <writer> OK` or `FAILED: <reason>`), and exits non-zero if any check failed.
- **read_live** (optional) reads a measurement while Python writes it: see "Reading while
  measuring" below.

## Fixture definition (0-based indices i, j, k)

| Item | Definition |
|---|---|
| title | `Fixture – ünïcode` |
| created | `2025-03-01T23:30:00+08:00` (given by the writer, not the time of saving); **check** also loads each fixture, saves it to a scratch file and reads it again: `created` is unchanged |
| id | made by the writer: a valid UUID version 7 (lower case; version 7, variant 10). **check** also: a copy of the fixture (copied as a file), loaded and saved to the *same* place, keeps the `id`; the fixture loaded and saved to *another* file gets a new `id` with `parent_id` = the fixture's `id` |
| axis `x` | float64 `0..9`, unit `s` |
| axis `a` | float64 `[1, 2, 3]`, unit `V` |
| axis `b` | float64 `[1, 2, 3, 4]`, unit `A` |
| axis `c` | float64 `[1, 2]`, unit `Hz` |
| value `y(x)` | float64 `x²`, unit `s^2` |
| value `k(x)` | int32 `(i+1)·(-1)^i` → `1, -2, 3, …, -10` |
| value `mask(x)` | bool `i even` |
| value `M(a,b)` | float64 `10·i + j` |
| value `Z(a,b)` | complex128 `(i+1) + (j+1)·1j` |
| value `T(a,b,c)` | float64 `100·i + 10·j + k` |
| value `q` | scalar float64 `42.5` |
| axis `state` | positions `0, 1, 2` with elements `["ground", "état 1", "量子"]` (format 1.2), made from the elements alone |
| value `S(state)` | float64 `[0.5, 1.5, 2.5]` |
| value `K(state)` | `[1, 0, 1]` (integers), categories `["off", "on"]` (what its numbers stand for); **check**: the categories and the numbers |
| value `C(a)` | each data point a 2×2 matrix (shape `(2, 2)`, format 3.0): `C[i, r, c] = 100·i + 10·r + c`; elements `["I", "Q"]` for the first dimension, the second numbered; **check**: its axes are `a` only, its point shape (2, 2), no axis `C_dim1`; in the file (Python's check) `lbd_version="3.0"`, `axes="a"`, `point_shape=[2, 2]` |
| meta | `sample="chip – é"`, `T_mK=12` (int), `names=["a","b"]`, `vec=[1,2,3]`, `mat=[[0,1,2],[3,4,5]]` (2×3), `vna.ifbw_Hz=1000.0`, `vna.averages=4` (int) |
| plot (kept) | **check**'s load-and-save-again step: the saved file's `/plot` attributes equal the fixture's (JSON compared as data; `matplotlib` left out). `run_all.py` also writes two copies of one fixture, which every check reads as fixtures: `plotkeep/fixture.lbd`, whose `/plot` holds what an older reader could lose: settings it doesn't know (`zzz`, and `title`, `y_label`, `annotations` at the top as a program could write them; **check** also checks the reader's warning, the same words in every language, with its "did you mean"), keys that aren't names in every language (`S21.db`, `xtick.major.pad`), one-item lists and an attribute it doesn't know (`zzz_attr`) (plan 20.17); and `plotolder/fixture.lbd`, whose `spec`, `style` and `style_base` an older LBD wrote (no `lbd_view` 2, no `lbd_style` 4): **check** reads no view and no style from it, and each is flagged as older (spec §1.5), and saving it again keeps them as written |
| plot | `spec={"kind":"heatmap","values":["M"],"steps":[{"op":"subtract_mean","along":"x"}],"plugins":{"lbd-demo":"1.2.0"}}` (`plugins`: a plugin's id isn't a MATLAB name, so MATLAB sets the view as JSON text) and `style={"rcparams":{"font.size":9}}`, each set without its version, so the file holds `"lbd_view": 2` and `"lbd_style": 4` first (spec §1.5); **check** reads both with their versions, and Python's also draws the file with `lbd.plot` (the built-in style chosen) without a warning. `style_name="thesis"`, `matplotlib` a non-empty version text (Python writes the installed matplotlib version; the other languages write `"3.9.0"`) |

## Plugins fixture definition (spec §1.10)

`run_all.py` copies one language's `fixture.lbd` to `plugins/fixture.lbd` and adds a plugin's
results, as LBD Viewer writes them, in `/plugins/lbd-demo`. Every **check** reads it as a fixture
and also reads the group with its plugin-data function (the same in its load-and-save-again
step: every writer keeps the group); every other `fixture.lbd` has none (Python `None`, MATLAB
`[]`, Julia `nothing`).

| Item | Definition |
|---|---|
| attributes | `plugin="lbd-demo"`, `version="1.2.0"`, `written="2026-12-04T09:30:00.125Z"`, `from` the JSON text of `{"contribution": "find-peaks", "parameters": {"height": 0.5}}` (read as an object); `count=2` (int64) |
| datasets | `positions` float64 `[1, 3]`; `table` float64 2 × 3, `10·i + j` (`[[0, 1, 2], [10, 11, 12]]`); `names` texts `["first", "zweite – ü"]` |
| group `details` | attribute `method="local maxima"`, dataset `widths` float64 `[0.1, 0.2]` |

## Derived result fixture definition (plan 30, 3a)

`run_all.py` writes `derived/derived.lbd` as LBD Viewer's Explore saves a plugin's analysis
(**Save as .lbd**), with its own code (`plugin_explore.results_dataset`) from fixed rows: the demo's
peak fit on two traces, the second failed. Every **check** reads it.

| Item | Definition |
|---|---|
| title | `Sweep – Demo peak fit`; `parent_id` `01936d2a-7e10-7000-8000-00000000c0de` (the source's id) |
| axes | `f` `[4e9, 5e9, 6e9]` Hz; `power` `[-30, -20]` dBm; `curve_x` `[4e9, 5e9, 6e9]` Hz |
| value `data(power, f)` | float64 `[[1, 5, 2], [11, 15, 12]]`, dB: the data analysed |
| values `centre(power)`, `width(power)` | float64, Hz: `[5e9, NaN]` and `[2e8, NaN]` (the second row failed) |
| values `centre_error(power)`, `width_error(power)` | float64, Hz: `[1e8, NaN]` and `[2e6, NaN]` |
| value `curve(power, curve_x)` | float64 `[[0.5, 5, 0.5], [NaN, NaN, NaN]]` |
| meta `derived_from` | (the one layout of every file LBD writes for a plugin, `lbd.plugins.derived`) `layout` 1, `plugin` `lbd-demo`, `plugin_version` `0.1.0`, `contribution` `analyses/peak_fit`, `parameters` the JSON text of `{"background": "constant"}`, `files` `["sweep.lbd"]`, `ids` `[the source's id]`, `made` a UTC time (`…T…Z`), `lbd` starting `python lbd `, `seed` 2^53 − 1 = 9007199254740991 (an integer, exact), `errors` `{centre: centre_error, width: width_error}`, `steps` the JSON text of 3 steps: the value shown (`{"value": "S21", "form": null}`), the plugin operation (`op` `lbd-demo:add_offset`, `params.offset` 2) and the analysis (`analysis` `lbd-demo:peak_fit`, `version` `0.1.0`, one entry in `failed`, `stopped` false, `seed` as above) |
| meta `source_meta` | `{sample: "chip – é"}` (the source file's metadata) |

## Converted file definition (plan 30e)

`run_all.py` writes `converted/converted.demo.txt` (the text below, `\n` line ends) and converts it
with LBD's test plugin (`tests/plugins/lbd-demo`, its converter `demo_table`) as `lbd convert`
does: the plugin hands a dataset, LBD writes `converted/converted.lbd`. Every **check** reads it.

```text
# demo-table 1
# created 2026-01-02T03:04:05+00:00
0 1.5
1 2.5
2 4.0
```

| Item | Definition |
|---|---|
| title, created | `Demo table`; `2026-01-02T03:04:05+00:00` |
| axis `time` | float64 `[0, 1, 2]`, unit `s`, label `Time` |
| value `signal(time)` | float64 `[1.5, 2.5, 4]`, unit `V`, label `Signal` |
| metadata | `rows = 3` (an integer); the group `derived_from` (the same layout as the derived result's): `layout = 1`, `plugin = "lbd-demo"`, `plugin_version = "0.1.0"`, `contribution = "converters/demo_table"`, `parameters = "{}"`, and one entry per source in lists: `files = ["converted.demo.txt"]`, `ids = [""]`, `size = [69]` (bytes), `sha256` (64 hexadecimal digits), `modified` (a time); `made` (a time), `lbd` (starts with `python lbd`) |
| ids | an `id`, no `parent_id` |

## Live fixture definition (written with the Writer; 0-based indices)

| Item | Definition |
|---|---|
| file | `<out>/live.lbd`, finished: no `live.lbd.writing` is left |
| title | `Live – ü` |
| axes | `power` `[1, 2, 3]` dBm; `freq` `[0, 0.5, 1]` Hz; `state` elements `["ground", "excited"]`; `time` growing, s |
| value `S21(power, freq)` | complex128, written a trace at a time for powers 0 and 1: `S21[i, j] = (i+1) + (j+1)·1j`; power 2 never measured (`NaN`); no mask |
| value `T(time)` | float64; written as `time=0, T=0`, then `time=[1, 2], T=[10, 20]`, then `time=3, T=30`: `time = [0, 1, 2, 3]`, `T = [0, 10, 20, 30]`; no mask |
| value `n(state, power)` | int32, written at `state="excited", power 0` (7) and `state="ground", power 1` (3): data `[[0, 3, 0], [7, 0, 0]]`, mask `/measured/n` `[[0, 1, 0], [1, 0, 0]]` |
| labels | tag `live` set before the first write, star set while measuring: the file has both, `lbd_version` `"1.3"` |
| finish | closed as stopped on purpose (`close(stopped=True)` and its equivalents) |

## Groups fixture definition (format 3.0; indices from 0 as in the file)

| Item | Definition |
|---|---|
| file | `<out>/groups.lbd`, title `Groups`, `lbd_version` `"3.0"` (an axis group, labels, and `cov`'s data point) |
| labels | tag `groups` |
| group `AB` | order `A, B`; `A` unit V, `B` unit Hz; written by coordinates: A=1: B=10; A=2: B=10, 20; A=3: B=15, 25, 35. Levels: `A = [1, 2, 3]`, `B = [10, 10, 20, 15, 25, 35]`, `B._parent = [0, 1, 1, 2, 2, 2]` |
| axis `C` | fixed, `[0.1, 0.2, 0.3]` |
| value `f(A, B)` | float64, `100·A + B` per (A, B) point: `[110, 210, 220, 315, 325, 335]` |
| value `q(A)` | float64, `1.5·A`: `[1.5, 3, 4.5]` |
| value `h(A, B, C)` | float64, per (A, B) point the row `[A, B, A+B]`: shape (6, 3) |
| value `cov(A, B)` | float64, a 2 × 2 matrix per point `[[A, B], [B, −A]]`: shape (6, 2, 2) |
| value `n(A, B)` | int16, written only at (1, 10) = 1 and (3, 25) = 2: data `[1, 0, 0, 0, 2, 0]`, mask `[1, 0, 0, 0, 1, 0]` |
| group `PQR` | order `P, Q, R`, written with `parent=`: for P in 1…3 a point, under it Q in 0…P−1, under each R in 0…Q−1. `Q = [0, 0, 1, 0, 1, 2]`, `R = [0, 0, 0, 1]`, `R._parent = [2, 4, 5, 5]` |
| values `u(P, Q)`, `w(P, Q, R)` | `u = 10·P + Q`: `[10, 20, 21, 30, 31, 32]`; `w = 100·P + 10·Q + R`: `[210, 310, 320, 321]` |
| check also | `to_dense(f)`: B ticks `[10, 15, 20, 25, 35]`, NaN where not measured |


**Files of the old form** (`oldform/`): before the checks the runner copies the first language's
`fixture.lbd` and `groups.lbd` and rewrites them as LBD 1.2 – 2.1 stored a data point
(`old_form.py`: an axis `<value>_dim<k>` with `role="point"` per dimension, listed last in the
value's `axes`, `lbd_version="2.1"`). Every language's check reads them like the others: the same
values, axes and data points (format 3.0 readers turn the old form into the new one).

## R+ fixture definition (plan 6d)

| Item | Definition |
|---|---|
| file | `<out>/rplus.lbd`, title `R plus` |
| written | axis `x` `[0, 1, 2, 3, 4]`, value `y(x)` float64 zeros, saved; then opened with mode r+ **and overwrite** (`y` is measured, plan 31): `y` at x index 2 (from 0) set to 7, meta `edit_count = 1`, saved in place |
| labels | tag `kept`, given before the first save |
| check | `y = [0, 0, 7, 0, 0]`, `meta.edit_count = 1`, title `R plus`, tags `["kept"]` (kept by the save in place); the file's `edited` note has one entry, its `changed` `["values/y"]`, with a `when` and a `by` |

## R fill fixture definition (plan 31)

| Item | Definition |
|---|---|
| file | `<out>/rfill.lbd`, title `R fill` |
| written | axis `x` `[0, 1, 2, 3, 4]`, value `y(x)` float64 `[1, NaN, 3, NaN, 5]`, saved; then opened with mode r+ **without** overwrite: `y` at x indices 1 and 3 (from 0) set to 2 and 4 (points never measured: allowed), closed |
| check | `y = [1, 2, 3, 4, 5]`, title `R fill`, and no `edited` note (empty): filling points never measured is not an edit of measured data |

## Resaving every file (plan 31: measured data is write-once)

Every **check** also takes every `.lbd` file in each folder that holds a `fixture.lbd` (every
language's files — fixture, live, groups, r+, r fill, labels, not-saved — and `oldform/`,
`plotkeep/`, `plotolder/` and `plugins/`), so each language resaves every other language's files and its
own. It works on a copy in a scratch folder, never on the fixtures the other checks read:

1. the copy is loaded, given the title `resaved by <language id>` and saved back over itself
   **without** overwrite: the save must succeed (nothing measured changed), and the file read
   again has that title, the same data in every value (NaN equal to NaN) and the same `edited`
   note;
2. a fresh copy is loaded, one measured number (the first measured point of the first real
   floating-point value; MATLAB changes it with `write`) is increased by 1, and the copy is
   saved over itself without overwrite: the save must be refused (Python, Julia: `LBDError`;
   MATLAB: `lbd:dataProtected`) with words that say the file `already holds measured data` and
   name `values/<name>`; the copy must be **byte-identical** to before, and nothing (no
   temporary file) left beside it.

## Labels fixture definition (format 1.3, spec §1.9)

| Item | Definition |
|---|---|
| file | `<out>/labels.lbd`, title `Labels`: axis `x` `[0, 1, 2]`, value `y(x)` zeros |
| written | labels given before the save: star, project `Chip – é / Run 1` (spaces around `/` are removed), users `["Ana"]`, tags `["calibration"]`, comment `ü – note`; then the file changed with the language's set-labels function (tags `["checked"]`, users `["Bo"]`, added) and remove-labels function (tag `calibration`) |
| check | `lbd_version` `"1.3"`; star; project `Chip – é/Run 1`; users `["Ana", "Bo"]`; tags `["checked"]`; comment `ü – note`; `written` like `2026-11-11T09:30:00.125Z`; saved to another file, the labels and `written` are the same |

## Not-saved fixture definition (plan 17; languages whose settings can be changed past their checks)

| Item | Definition |
|---|---|
| file | `<out>/notsaved.lbd`, title `Not saved`: axis `x` `[0, 1]`, value `y(x)` `[1, 2]`, meta `ok = 1` and one meta item changed by hand so it can't be stored (Python: a list given `None`; Julia: `nothing`) |
| check | `y = [1, 2]`, meta exactly `{ok: 1}`: the save left the bad item out (kept in `/extra/not_saved`), and every reader reads the file |

## Reading while measuring

`run_all.py` then starts every language's `read_live` command (`{file}` / `LBD_FILE`: a
`measuring.lbd` path) and a Python Writer that writes `measuring.lbd.writing` slowly: 200 rows,
row `i` (0-based) of `S21(power, freq)` (5 frequencies) all `(i+1)·(1+1j)`, a growing `time`
with `T = 10·time`, and a group `G` (`gi → gj`): at row `i` the points `gi = i`,
`gj = 0 … i mod 3`, with `gv = 10·gi + gj`. A reader:

1. creates `ready-<language id>` next to the file once it is running (the writer waits for all);
2. reads the `.writing` file again and again until it is renamed: every read must show the
   measured rows as a run from the first, each one right, `T = 10·time`, and every point of
   `gv` right or not measured yet (`NaN`);
3. reads the finished `measuring.lbd` (every row measured), and fails unless at least two reads
   saw the measurement part-way.

## The heartbeat (plan 9)

Every language with a `write_heartbeat` command writes, in its folder `{out}`, with its Writer:
`stopped.lbd` — `S21(power, freq)` with 4 powers (0 … 3 dBm) and 7 frequencies, rows 0, 1, 2
written, then about 11 s waited (the heartbeat is rewritten) and stopped without finishing (as a
crash) — and `finished.lbd`, the same with all 4 rows, finished. `run_all.py` then reads
`stopped.lbd.live` with Python's `lbd.writing_progress`: `points` 21 of `total` 28, `per_write`
7, the axis `power` at `index` 2 of `length` 4, this computer's name, `program` naming the
language; and there must be no `finished.lbd.live`.

## The style saved with the data (spec §1.5)

`run_all.py` writes one partial style file (`STYLE_FILE`: a name with non-ASCII letters, a
setting whose key has dots, a one-item list, nested settings). Every language with a
`write_style` command saves it whole, with its style-file call, into `{out}/styled.lbd` (a
dataset, `x` = `[0, 1, 2]`, `y(x)`) and `{out}/styled-live.lbd` (the same with its Writer); the
style file is `{file}`. `run_all.py` then reads `/plot` of each: `style_name` is the style's
name and `style_base`, parsed, equals what Python's `lbd.plot` makes of the file (the built-in
defaults with the file's settings merged in, each of its `quantities` over a quantity's
defaults, `name` left out). Numbers compare by value
(`120 == 120.0`); key order doesn't matter.

## Metadata over 64 KB (spec §1.4)

`run_all.py` makes `bigmeta/old.lbd`: one language's fixture with a metadata array of 100 000
numbers `0 … 99999` (`/meta` `big_array`, stored densely, as an older Julia wrote it). Every
language with a `big_meta` command (`{file}` the old file, `{out}` its folder):

1. sets a 100 000-number `big_array` in a new dataset's metadata, then in its Writer's, and
   prints each refusal's message after `refused: `; both must be
   `metadata 'big_array' is 800 KB; metadata holds at most 64 KB: store it as a value`, and no
   file is left;
2. loads `{file}`, sets the title `edited by <language id>` and saves it as `{out}/bigmeta.lbd`:
   `run_all.py` checks that the title changed, `big_array` is there whole, and nothing was left
   out (no `/extra/not_saved`).

When the format gains a feature, extend these tables and every language's `write`/`check`
script together.

<!-- --8<-- [end:fixture] -->

## Broken files (L2)

`broken.py` makes valid files broken one way at a time (and damaged files, and a file being
written whose writer stopped while finishing it), with a table of what every language's reader
must do with each: read, read with a warning, or refuse, and the words its message names.
`python tests/crosslang/broken.py OUTDIR` writes the files and `OUTDIR/cases.json`; each
language's tests run the table (see the module's docstring).

## File safety: the same words in every language (plan 24, spec §7, §7.1)

Every language module and the viewer say these cases with the same words (`<…>` filled in), so
a test can look for the phrase in bold. Each message goes on with what to do.

| Case | Words |
|---|---|
| A finished file with HDF5's mark | `<name> was being changed when its program stopped, so HDF5 still marks it as open for writing. Its data is most likely intact:` **`lbd.recover`**`(…) (or Repair in LBD Viewer) repairs it.` |
| Repair refused: held | `<name> is open in <program>; close it there, then repair it.` |
| Repair refused: changed | `<name> changed while it was repaired; nothing was replaced. Try again.` |
| Missing folder | `couldn't write <name>: the folder <folder>` **`doesn't exist`**`; make it first, or save elsewhere.` (said before anything is written; Python: also a `FileNotFoundError`; MATLAB `lbd:noFolder`) |
| Disk full | `couldn't write <name>:` **`the disk is full`** `(<free> free; <needed> needed). Nothing was replaced.` |
| Read-only | `couldn't write <name>: it is` **`read-only`**`. Nothing was replaced.` (a read-only folder: `the folder <folder> is read-only`) |
| Held | `couldn't write <name>: it is` **`open in`** `<program or "another program">; close it there and save again.` |
| Save over a changed file | `<name>` **`changed since it was loaded`** `(by another program, or LBD Viewer), so this was saved as <name> (2).lbd. Both are kept; compare them, then delete the one you don't need.` (a warning; `save` returns the new path) |
| Changed during copy and swap | `<name> was changed by another program while this was saved;` **`nothing was written`**`. Try again.` |
| Finish on a copy without room | `<name> couldn't be finished on a copy: it needs <needed>, the disk has <free> free. Free some room, or finish without finish_on_copy.` (the `.writing` file keeps the measurement) |
| Replace refused (heartbeat) | `<name>.writing` **`may be measured now on`** `<computer, or "another computer">; it is never replaced from here. Remove it on <computer>, or by hand once you know it stopped.` |
| Recover from another computer | as today: a copy `<name> (recovered).lbd`, and a warning naming the computer (or "another computer") |
| Recover without room | `recovering <name> needs room for a whole copy (<needed>); the disk has <free> free.` |
| A network share (Writer) | `<folder> is on a network share: measuring there is not tested and a dropped connection can damage the file; measure into a local folder and copy it afterwards.` (a warning) |

MATLAB error identifiers keep their family (`lbd:held`, `lbd:write`, …); new ones: `lbd:marked`,
`lbd:diskFull`, `lbd:readOnly`, `lbd:changed`, `lbd:noFolder`. Julia raises `LBDError` (and `LBDFileError` where
Python does, when it has one) with these words.

Crash points (plan 24, A0/B3): with the environment variable `LBD_CRASH_AT=<name>` a module
ends its process (exit code 3) when it reaches the step of that name, and does nothing otherwise.
The names, the same in every language: `writer.started`, `writer.finish.reopened`,
`writer.finish.rewritten`, `writer.finish.copied`, `writer.finish.renamed`, `save.tmp_written`,
`save.renamed`, `edit.opened`, `edit.noted`, `edit.changed`, `recover.copied`, `recover.saved`,
`repair.copied`, `repair.cleared`. Python and LBD Viewer also have the steps of a change in place: `edit.undo_note`,
`edit.longer`, `edit.part`, `edit.written`, `edit.note_removed` (spec §7.1). `LBD_WAIT_AT=<name>` makes a module wait at a step
instead (it makes the file `waiting` in the folder `LBD_WAIT_DIR`, and goes on when `go` is there), so a test can let another
program act just then.
