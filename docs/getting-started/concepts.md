# Concepts

What is inside an `.lbd` file, and the rules every language follows when it writes or reads one.
The formal definition is the [file format](../format.md); this page says it in plain words.

## What a file contains

An `.lbd` file holds one *dataset*:

| Part | What it is | Example |
|---|---|---|
| Title, description | Short text describing the dataset. | `"Voltage sweep"` |
| Axes | 1-D arrays of coordinates, each with a unit and a label. | `freq` (401 points, Hz), `voltage` (11 points, V) |
| Values | N-D arrays of measured or computed data, real or complex (I/Q), of the [types](../programs/data-types.md) each language has. Each dimension is tied to one axis. | `signal` on `(voltage, freq)` → shape 13 × 401 |
| [Metadata](#metadata) | Free key/value information about how the data was taken, which can be nested. | `operator = "Ana"`, `instrument.averages = 4` |
| Saved view (optional) | How the file is plotted by default, and its [style](../styles/files-and-export.md#the-style-inside-a-data-file). | a heat map of `signal`, 120 mm wide |
| [Labels](../programs/labels.md) (optional) | A star, a project, users, tags and a comment, as the Library shows them. | ★, project `Project A`, tag `checked` |
| [Id](#the-id) | Written automatically: the measurement's identity. | `0192d4e2-7b3a-7c1e-9f2a-1c2b3d4e5f60` |
| Created, writer | Written automatically: when, and by which program and version. | `2026-10-13T16:09:00+08:00`, `python lbd 3.0.0` |

A value with no axes is a single number (a *scalar*), for example a fitted constant. It is not
plotted: the viewer lists it with its value, e.g. *Q = 12346*.

Several values can share axes: one file can hold `signal`, `noise` and a fitted `peak(voltage)`,
all on the same `voltage` axis.

*Elements* (format 1.2): an axis's positions can have names, e.g. states `A` and `B`, or devices
`D1`, `D2`, `D3`. The axis still holds numbers (0, 1, 2 …); plots, cursors and sliders show the
names.

*Categories* (format 1.4): a value's numbers can stand for names, e.g. a state read out per
shot: 0 is `A`, 1 is `B`. Plots, read-outs and tables show the names.

*Data points with a shape* (format 3.0): each data point of a value is one number, unless you say
otherwise. A position measured at each time step is a value whose data points have shape `(3,)`
(elements `x`, `y`, `z`); a covariance is a `(2, 2)` matrix per point. The value's array is then
*its axes first, then the data point*: 21 time steps × 3 → shape 21 × 3. The value's axes are
only what was swept (`time`); the data point is described by the value itself (its shape, the
names of its positions, and optionally of its dimensions: a covariance's `row` and `column`). LBD
before 3.0 can't open such a file (files written with data points by LBD 2.0 are still read).

## Dimension order is the same in every language

Some languages store arrays row by row (Python/NumPy, C), others column by column (MATLAB,
Julia, Fortran, R). LBD hides this difference: *the same file gives the same array shape and the
same indexing in every language*. For a value saved with `axes = ["voltage", "freq"]`, 11
voltages and 401 frequencies:

=== "Python"

    `signal.shape == (11, 401)`; voltage *i*, frequency *j* is `signal[i, j]` (from 0).

=== "MATLAB"

    `size(signal) == [11 401]`; voltage *i*, frequency *j* is `signal(i, j)` (from 1). 1-D data
    always arrives as a column vector.

=== "Julia"

    `size(signal) == (11, 401)`; voltage *i*, frequency *j* is `signal[i, j]` (from 1).

The order of `axes` is the order of the array's dimensions. You never transpose anything
yourself. The same rule applies to matrices stored in metadata.

## Names

Axis and value names must:

- start with a letter,
- contain only letters, digits and `_`,
- be at most 63 characters long.

These rules make every name a valid identifier in common programming languages, for example
`d.Values.signal` in MATLAB. Names are case-sensitive, and an axis and a value cannot share a
name. The display text belongs in the *label* (`"Frequency"`, `"|signal|"`, `"P(1), step 0.2"`),
which can contain any characters.

## Units

Every axis and value has a unit string, which is `""` for dimensionless data. Use plain SI units
without prefixes where you can (`Hz`, `s`, `V`, `K`; not `GHz`). The viewer and `lbd.plot` then
pick a readable prefix on each plot, such as GHz or µs, so the same quantity from different files
can be compared. See [unit prefixes](../styles/scales-and-units.md#unit-prefixes).

## Metadata

`meta` holds everything else about the measurement: settings, conditions, notes. Its entries are
text, numbers, arrays and nested groups; the types each language stores are listed in
[Data types](../programs/data-types.md#metadata).

- *Metadata that can't be stored is refused when it is set*, at once, before a measurement
  starts: an empty or missing value (`None`, `nothing`, `[]`) is refused; leave the key out
  instead.
- What still gets in by hand afterwards (an empty value put into a list or dictionary inside
  `meta`) is left out at the save with a warning; everything else is saved, and the text of what
  was left out is kept in the file's `/extra/not_saved`.
- *One entry holds at most 64 KB* (about 8 000 numbers; [spec §1.4](../format.md#14-meta-meta)).
  From LBD 3.0, a larger one is refused when it is set (2.0 accepted it, then left it out when
  saving, with a warning): "metadata 'big_array' is 800 KB; metadata holds at most
  64 KB: store it as a value". Store a long array as a value; a value has no such limit. A file
  an older LBD wrote with such an entry is read whole, and a save keeps the entry as it was while
  you don't change it.
- Keys can be any text except an empty one, `"."`, or text with `/`. Keys that aren't
  identifiers (letters, digits, `_`) work everywhere but are renamed in MATLAB's struct, and
  saved back under their own key.

## The id

Every file has an *id*: the measurement's identity, which LBD Viewer's Library uses to recognise
the same measurement in two places (a copy, a backup, a synced folder).

- It is made at the first save, or when a Writer starts: a UUID from the time and random bits of
  the operating system, so there is no setup and nothing to coordinate between computers. It is
  read-only.
- Saving again to the same file keeps it. A file copied by the file system keeps it, and so does
  a measurement made into a file by Recover.
- Saving to *another file* gives that file a new id, and the old one becomes its *parent id*: a
  new measurement made from this one.
- `new_id` makes a loaded dataset a new measurement on purpose, for example to save it over the
  same file as something new.

## Order of axes and values

HDF5 lists the members of a group alphabetically. When a file is read, the axes and values come
back in alphabetical order, not in the order they were added. This never affects the data: the
dimension order of each value is stored explicitly in its `axes` list. The viewer shows axes in
the order the values use them.

## Variable sweeps (axis groups)

The axes above make a *grid*: every combination of their points is a place in each value (11
voltages × 401 frequencies). Some measurements aren't a grid: the frequencies are chosen around a
peak that moves with the voltage, each row has a different number of points, points are placed
adaptively, or there are several such levels. For these, axes go in an *axis group* (format
2.0): the group lists only the measured points, level by level.

For example, B chosen per A: A=1 → B=10; A=2 → B=10, 20; A=3 → B=15, 25, 35. The group stores
each level once:

| Level | Holds | Here |
|---|---|---|
| `A` | each A once | `[1, 2, 3]` |
| `B` | each (A, B) point's B | `[10, 10, 20, 15, 25, 35]` |
| `B`'s parent | the A it belongs to (an index into `A`) | `[0, 1, 1, 2, 2, 2]` |

A value measured once per (A, B) point has 6 entries; one measured once per A has 3. A value
can also lie on a group's points and on fixed axes together (a spectrum over a fixed frequency
axis at each (A, B) point: 6 × 401).

Three words keep this clear, in every language:

- *Sweep axes* (`axes`): what was swept, fixed axes or the axes of a group. A value's `axes`
  lists the ones it depends on, e.g. `A, B`.
- *Dimensions* (`dims`): how the sweep part is stored, one per array dimension: `A` for a fixed
  axis, `(A, B)` for the points of a group's level.
- *Data point* (`point_shape`): one measured result: one number (`point_shape` `()`, as in numpy), or a vector or matrix.

A value's array is always its dimensions' lengths, then its data point: `(6, 2, 2)` for a 2 × 2
matrix per (A, B) point. To get a rectangle back, `to_dense` places the points in the full A × B
grid (gaps are `NaN`); `rows` gives the value row by row; `coords` gives each point's
coordinates. The calls are in [Save and read a file](../programs/save-and-read.md#variable-sweeps-axis-groups).

### Grid or group?

*Use fixed axes (a grid)* when every combination of the axes is planned, even if the measurement
may stop early (the points not measured stay `NaN`) or a few points are skipped. *Use a group*
when the inner points depend on the outer one.

| | Grid (fixed axes) | Group |
|---|---|---|
| Storage | the full rectangle: wasteful when most of it is never measured | only the measured points |
| Inner points | the same for every outer point | chosen per outer point, any number (0 too) |
| Reading | `data[i, j]` is A index i, B index j: plain array indexing | `data[k]` is the k-th point: by axis needs `rows`, `coords` or `to_dense` |
| A rectangle for plots and arrays | it already is one | `to_dense`: a copy, gaps `NaN`; can be large |
| Writing | an index per axis | coordinates (looked up) or `parent=`; float coordinates that differ only by rounding make two points (with a warning) |
| File format | 1.2: read by every LBD since 1.2 | file format 2.0: *LBD older than 2.0 can't open it* |
| Other HDF5 tools (h5py, HDFView, `h5read`) | the arrays are the data, as they look | flat arrays plus `._parent` indices: readable, but you follow the parents yourself |
| LBD Viewer | every plot, Explore, cursors | maps and curves on the real coordinates (two levels); deeper groups against the point number |
| Speed | direct | `write` looks coordinates up (in memory, fast); `to_dense` and `coords` copy |

*A grid if you can; a group when a grid would be mostly empty or can't describe the sweep.* A
triangle (A = 1 … 50, B = 1 … A) leaves half of a 50 × 50 grid empty; 50 rows of 0 to 1 million
points each are 12 MB as a group and 400 MB as a grid.

## Versions and compatibility

Each file records the format version it was written with: the lowest version that holds its
content. Most files are `1.2`; a file with [labels](../programs/labels.md) is `1.3`, a file with
an axis group `2.0`, with both `2.1`; a file with categories (with or without labels) `1.4`,
`2.2` with an axis group; a file with a data point of a shape (a vector or a matrix per point)
`3.0`.

So three numbers meet: the *file's format* (`1.2`), the *newest format* a program reads and
writes (`3.0`, `lbd_version` in `version()` and Settings → About → File format), and the
*program's own version* (`2.0.0`, shared by the viewer and every language module). File contents
says them in one sentence: *file format 1.2, read by LBD Viewer 2.0.0 (it reads file formats up to 3.0)*.

- A *newer minor version* (for example a `1.3` file read by a reader for `1.2`) can be read. The
  reader warns that some new content may be ignored (here: the labels).
- A *newer major version* (`2.0` for a reader of `1.x`, `3.0` for one of `2.x`) is refused with a
  clear message asking you to update. Every reader reads all older versions.
- A save that needs a newer major version than the file had (an old file whose data point now
  has a shape becomes 3.0) says so with a warning: programs that read only the old one can no
  longer open the file.

The modules and the viewer of one release always share one version number, and the viewer's
[Language modules](../viewer/language-modules.md) page shows which one.

Readers ignore anything they don't know, and a save keeps it: other programs may add data under
`/extra` (or other groups and attributes) without breaking LBD readers.

## Measured data is kept as measured

LBD's modules change a finished file's measured data (its numbers, axes and units) only when your
program asks for it explicitly (`overwrite=True`; MATLAB `Overwrite=true`, Julia
`overwrite=true`), and the file then notes the edit. Its description, metadata, saved view and
labels change freely. See [Reading, writing and keeping data
safe](../programs/reading-writing-safely.md).

## Where an .lbd file can be opened

An `.lbd` file is plain HDF5 inside, so you can also inspect it with HDFView, `h5dump`, h5py,
MATLAB's `h5info`/`h5read`, or HDF5.jl. Write files with the LBD modules, though, so the
conventions above are followed.

To make your own figures match the viewer's, see
[Consistent figures in your own code](../styles/consistent-figures.md).

## Next

[Save and read a file](../programs/save-and-read.md): the calls, in your language.
