---
# Help search (plan 25, decision d): reference pages rank below the guides that explain the same words.
search:
  boost: 0.3
---
# MATLAB reference

Every public function of the MATLAB module `+lbd`, with its arguments, errors and warnings. It
needs MATLAB R2021b or newer and no extra toolboxes ([Language modules](../getting-started/language-modules.md)).
How to use them, task by task: [Save and read a file](../programs/save-and-read.md) and the pages
after it.

All functions live in the package `lbd`. Arguments after the first ones are name-value pairs
(`Unit="V"`, or `"Unit", "V"`). Indices count from 1.

## `lbd.Dataset`

<!-- no-check -->
```matlab
d = lbd.Dataset(title, description, Created=when)
```

The content of one file in memory. All arguments are optional: `title` and `description` are
strings (default `""`); `Created` is when the data was created (see the `Created` property). It
is a handle object, so methods change it in place: no `d = d.addAxis(...)`.

### Properties

These can be set; each is checked when it is set:

| Property | Type | Meaning |
|---|---|---|
| `Title` | string | Short title. |
| `Description` | string | Free text. |
| `Meta` | struct | Free metadata; nested structs become groups. Every change, also to one field, is checked ([types](../programs/data-types.md#metadata)). |
| `Plot` | struct, JSON text, or `[]` | The saved view's [plot settings](../styles/plot-settings.md), e.g. `struct("kind", "heatmap", "complex", "db")`. Set, it gets `"lbd_view": 2` first when it has none. |
| `Style` | struct, JSON text, or `[]` | This file's own style changes, drawn on top, e.g. `'{"rcparams": {"font.size": 9}}'` (matplotlib's setting names have dots, so give them as JSON text). Set, it gets `"lbd_style": 4` first when it has none. |
| `StyleName` | string or empty | The name of the style the view was made with (a preset or a style file). |
| `StyleBase` | struct, JSON text, or `[]` | The complete style the file is drawn with: every setting, LBD's built-in defaults included. Set by [`setStyle`](#setstyle). |
| `Matplotlib` | string or empty | The matplotlib version that last wrote the saved view (set by Python and LBD Viewer); kept when saving. |
| `PlotOlder`, `StyleOlder`, `StyleBaseOlder` | logical, read only | The file holds a saved view, own style changes or a complete style made by an older LBD (without `"lbd_view": 2` / `"lbd_style": 4`): it isn't read (`Plot`, `Style` or `StyleBase` is empty; `lbd.load` warns `lbd:olderView` / `lbd:olderStyle` once) and stays in the file until that property is set. |
| `Labels` | struct | The file's [labels](../programs/labels.md): `Star` (true/false), `Project` (text, `""` for none), `Users` and `Tags` (texts), `Comment` (text); `Written` says when they were last set (UTC). |
| `Created` | string, datetime or empty | When the data was created, ISO-8601 with a UTC offset (`"2026-10-13T16:09:00+08:00"`); a datetime without a time zone, or a text without an offset, is taken in this computer's time zone. Empty: `save` fills in the time of the first save. |

These are read-only; the methods and `lbd.load` set them:

| Property | Type | Meaning |
|---|---|---|
| `Axes` | struct | `Axes.<name>`: `Name`, `Data` (column vector), `Unit`, `Label`, `Elements` (a text per position, or empty), `Grows` (true for an axis `write` adds points to), `Group` (its axis group, `""` for a fixed axis), `Parent` (for a group's axis below its first: each point's index, from 1, in the level above). |
| `Groups` | struct | `Groups.<name>`: `Name`, `Order` (its axes, outer to inner). |
| `Values` | struct | `Values.<name>`: `Name`, `Data`, `Axes` (the sweep axes), `Dims` (a cell: the axis names of each dimension), `Unit`, `Label`, `Shape` (the data's size), `Dtype` (the LBD type), `PointShape` (one data point's size; `[]` for a number), `Elements` (a cell: each data-point dimension's texts), `PointLabels`, `Categories`, `Measured` (for an integer or logical value filled by `write`: true where something was written; `[]` otherwise). |
| `Writer` | string | The program that wrote the file, e.g. `"matlab lbd 2.0.0"`. |
| `Id` | string | The measurement's [id](../getting-started/concepts.md#the-id); empty until saved. |
| `ParentId` | string | The `Id` of the file this one was made from. |
| `LbdVersion` | string | The file's format version. |
| `Path` | string | Where it was last loaded from or saved to. |
| `Edited` | cell | Each change of measured data made on request ([the rules](../programs/reading-writing-safely.md#changing-measured-data-on-purpose)), oldest first: a struct with `When`, `By` and `Changed` (e.g. `"values/S21"`), or with `More` (how many were left out of a long list). Empty for data as measured. A save writes it with the data, also to another name. |

### `addAxis`

<!-- no-check -->
```matlab
axis = d.addAxis(name, data, Unit="", Label=name, Elements=[], Grows=false, Group="")
```

| Argument | Meaning |
|---|---|
| `name` | Axis name ([naming rules](../getting-started/concepts.md#names)). |
| `data` | A real numeric vector, row or column; stored as a column. May be `[]` when `Elements` is given (positions 0, 1, 2 …), for a growing axis, and for an axis of a group. |
| `Unit` | Unit text, plain SI (`"Hz"`, not `"GHz"`). |
| `Label` | Display text. |
| `Elements` | A text for each position, e.g. `["A" "B"]`: shown instead of the numbers. |
| `Grows` | `true`: an axis of unknown length; `write` adds its points (`d.write(time=t, T=x)`). |
| `Group` | The [axis group](#addgroup) it belongs to; its axes are added outer to inner, without data. |

Returns the axis struct. Errors with `lbd:invalid` if the name is invalid or used, `data` isn't a
real numeric vector, `Elements` don't fit the positions, or a group's axis is given data.

### `addValue`

<!-- no-check -->
```matlab
value = d.addValue(name, data, axes, Unit="", Label=name, Dtype="auto", Shape=[], Elements=[], ...
    PointLabels=[], Categories=[])
```

| Argument | Meaning |
|---|---|
| `name` | Value name. |
| `data` | Numeric or logical array; a single number with no `axes` makes a scalar. `[]`: every point starts as `NaN` (not measured yet), or for integers and logicals as 0 with `Measured` false; `write` fills it. |
| `axes` | The axes it depends on, outer to inner: a string array (`["voltage" "freq"]`), one name, or `"voltage,freq"`. A fixed axis is one dimension; the axes of a group are one dimension together (the group's name: all of them). The axes must exist. |
| `Unit`, `Label` | As for an axis. |
| `Dtype` | `"auto"` keeps the class of `data`; or force one of `"float64"`, `"float32"`, `"complex128"`, `"complex64"`, `"bool"`, `"int8"` … `"int64"`, `"uint8"` … `"uint64"`. |
| `Shape` | The size of one data point (format 3.0): `3` for a vector of 3, `[2 2]` for a matrix. `data`'s dimensions are the value's axes first, then the data point's. |
| `Elements` | A data point's position texts: a string array for a vector (`["x" "y" "z"]`), a cell with one string array per dimension for a matrix (`{["a" "b"], ["a" "b"]}`; `[]` leaves a dimension numbered). |
| `PointLabels` | A name for each dimension of a data point (`["row" "column"]`; `""` leaves one unnamed). |
| `Categories` | What the value's numbers stand for: number k is `Categories(k+1)`. The data must be whole numbers `0 … n−1` (`NaN`: not measured). |

`size(data)` must equal the axis lengths in order (then the data point's). A value on one axis
takes a row or a column vector; MATLAB's dropped trailing dimensions of length 1 are handled (a
5×1 value on axes `["a" "b"]` with `b` of length 1 is accepted).

Returns the value struct. Errors with `lbd:invalid` if the name is invalid or used, the number of
axes doesn't fit the data, an axis doesn't exist, a size doesn't match its axis length, the data
isn't numeric or logical, `Dtype` is unknown or would drop the imaginary part of complex data,
`Shape` isn't whole numbers of at least 1, or the categories don't fit the data.

### `addGroup`

<!-- no-check -->
```matlab
group = d.addGroup(name)
```

Adds an [axis group](../getting-started/concepts.md#variable-sweeps-axis-groups) (format 2.0),
for a sweep whose inner points depend on the outer ones. Add its axes next, outer to inner, with
`d.addAxis(name, [], Group=...)`; `write` adds their points by coordinate. Errors with
`lbd:invalid` if the name is invalid or used.

### `write`

<!-- no-check -->
```matlab
index = d.write(axis=position, ..., value=data, ..., Parent=index)
d.write("if", 3, "signal", z)          % a name that isn't a valid MATLAB name, as text
```

Puts data into values made with `addValue(name, [], ...)`: a point, a trace, a whole map, or
several values at once. A fixed axis takes an index (from 1) or one of its elements; a growing
axis its new coordinate(s); a group's axis a coordinate (the same coordinates are the same
point). A value takes data sized as its axes that weren't given (and its data point, always
whole), in order. Writing again replaces. The rules are in
[What `write` takes](../getting-started/writing-while-measuring.md#what-write-takes).

Returns the index (from 1) of the group's point at the deepest level given (a column for several
points), to pass as `Parent=` and write under that point without a lookup; a struct by group name
for several groups; `[]` without a group. Errors with `lbd:invalid` for a position out of range,
data of the wrong size, complex data for a real value, `1.5` for an integer value, and, in a file
opened with `lbd.open`, a point that doesn't exist yet. Warns `lbd:nearEqual` when a new
coordinate differs from one already there only by rounding.

### `coords`, `rows`, `toDense`

<!-- no-check -->
```matlab
c = d.coords(name)                     % struct: one array per axis, along its dimension
r = d.rows(name, By=axis)              % cell {key, dataset; ...}: one row per point of By's level
m = d.toDense(name, Round=[], RelTol=[], AbsTol=[], Limit=1e8)
```

Reading a value of a [variable sweep](../programs/save-and-read.md#variable-sweeps-axis-groups).

- `coords`: a fixed axis gives its coordinates; the points of a group's level, every point's
  coordinate on each axis down to it (`scatter(c.A, c.B, [], d.Values.f.Data)`).
- `rows`: the key is the coordinate(s) down to `By`; the dataset (an `lbd.Dataset`, a copy) holds
  what lies inside. Errors with `lbd:invalid` if the value doesn't lie on `By`.
- `toDense`: the value as a full rectangle, an `lbd.Dataset` with fixed axes only. Each axis's
  ticks are the sorted distinct coordinates; cells not measured are `NaN` (0 / false with
  `Measured` for integers and logicals). It doesn't interpolate; always a copy. `Round=9`, or
  `RelTol=` / `AbsTol=` (as `isclose`: `|a - b| <= AbsTol + RelTol*|b|`), merge coordinates that
  differ only by rounding (warning `lbd:nearEqual` names them otherwise); giving both is an
  error. Errors with `lbd:invalid` above `Limit` cells (`Limit=Inf`: no limit) and when two
  measured points would fall into one cell. Before LBD 3.0 the tolerances were `RTol` / `ATol`:
  those names are now an error naming the new one.

### `get`

<!-- no-check -->
```matlab
item = d.get(name)
```

Returns the value struct called `name`, or else the axis struct with that name. Errors with
`lbd:notFound` if neither exists.

### `check`

<!-- no-check -->
```matlab
problems = d.check()
```

What a save would refuse, without writing anything: a struct array with `Where`, `What` and
`Fix`, empty if everything can be saved. Never throws. See
[If a save goes wrong](../programs/save-and-read.md#if-a-save-goes-wrong).

### `save`

<!-- no-check -->
```matlab
path = d.save(path, Compression=false)
path = d.save(path, Overwrite=true)    % change measured data of an existing file on purpose
[path, report] = d.save(path, DryRun=true)
d.save()                               % a dataset opened with lbd.open(..., Mode="r+")
```

Writes the dataset and returns the path; sets `Writer`, `Path`, `Id` and, when empty, `Created`.
The rules (replacing, the `(2)` copy when the file changed, the temporary file, what is kept) are
in [Saving](../programs/save-and-read.md#saving).

| Argument | Meaning |
|---|---|
| `path` | File path. Use `.lbd`; another extension gives the warning `lbd:extension`; a `.writing` name is refused. |
| `Compression` | `true` gzip-compresses arrays of 1024 elements or more (lossless). |
| `DryRun` | `true`: write nothing; `report.Problems` lists what `check` finds, a folder that doesn't exist, and a change of an existing file's measured data that shows without reading the data (its axes, units, values removed). |
| `Overwrite` | `true`: the save may change an existing file's measured data, and the file notes the edit in `Edited`. Without it such a save is refused with `lbd:dataProtected`; the title, description, metadata, saved view and labels, new values and new points save without it ([the rules](../programs/reading-writing-safely.md)). |

For a dataset opened with `lbd.open(..., Mode="r+")`, `d.save()` writes its title, description,
metadata and saved view into the file, and `d.save(other)` copies it piece by piece.

Errors with `lbd:invalid` if a value was loaded without its data, or the data can't make a valid
file (a fixed axis with `NaN` or `Inf`): then everything is written as it is to
`name.lbd.rescue`, the error names that file, and `lbd.recover` reads it back. Errors
`lbd:noFolder`, `lbd:readOnly`, `lbd:diskFull` or `lbd:held` when the file can't be written
(nothing is replaced). Errors with `lbd:dataProtected` when the save would change measured data
of an existing file and `Overwrite` isn't `true`, or the existing file can't be read as an LBD
file; `lbd:marked` when it has HDF5's "open for writing" mark (`lbd.recover` repairs it). Warns
`lbd:changed` when it kept both files.

### `setStyle`

<!-- no-check -->
```matlab
d.setStyle(file)
```

Saves the style of a style file (`.lbd.json`, made on LBD Viewer's Styles page or with Python's
`lbd.plot`) whole with the data ([The style inside a data file](../styles/files-and-export.md#the-style-inside-a-data-file)):
`StyleName` gets the style's name (its `"name"`, else the file name without `.lbd.json`) and
`StyleBase` every setting, the file's settings over LBD's built-in defaults. `Style` stays as it
is and is drawn on top. Errors with `lbd:notFound` if the file doesn't exist, and `lbd:invalid`
if it isn't a JSON object. The settings themselves are checked when the file is drawn.

### `addTags`

<!-- no-check -->
```matlab
d.addTags(tags)
```

Adds tags (a string array) to `Labels.Tags`. Errors with `lbd:labels` for a tag that isn't valid
text.

### `newId`

<!-- no-check -->
```matlab
d.newId()
```

Makes the dataset a measurement of its own: a new `Id`, the old one becomes `ParentId`. Takes
effect when it is saved.

### `close`

<!-- no-check -->
```matlab
d.close()
```

Closes the file of a dataset opened with `lbd.open`; what was read stays usable, reading more
errors with `lbd:closed`. Nothing to do for a loaded dataset.

### `disp`

Typing `d` (or `disp(d)`) prints the title and one line per axis and value.

## `lbd.load`

<!-- no-check -->
```matlab
d = lbd.load(path)
d = lbd.load(path, Values=names)
```

Reads an `.lbd` file and returns an `lbd.Dataset`. `Values`: the values whose data to read; the
others are still described (`Shape`, `Dtype`, `Axes`, `Unit`) with `Data` `[]`. Axes and
metadata are always read. A file being written (`.lbd.writing`) is read as it is now, with the
warning `lbd:writing`.

Errors: `lbd:notFound` (no such file, or `Values` names a missing value), `lbd:invalid` (not LBD,
or it breaks the format), `lbd:version` (a newer major format version), `lbd:damaged`,
`lbd:marked`, `lbd:stoppedWhileFinished`, `lbd:hdf5Version` (see [the table](#errors-and-warnings)).
Warnings: `lbd:newerVersion`, `lbd:metaKey`, `lbd:json`, `lbd:created`, and those for a part of
the file that breaks the format.

## `lbd.info`

<!-- no-check -->
```matlab
d = lbd.info(path)
```

Reads everything except value data: fast, even for very large files. Errors as `lbd.load`.

## `lbd.open`

<!-- no-check -->
```matlab
d = lbd.open(path)
d = lbd.open(path, Mode="r+")
d = lbd.open(path, Mode="r+", Overwrite=true)
```

Reads the file's structure and leaves the value data in the file: each value's `Data` is an
[`lbd.OnDisk`](#lbdondisk). `coords`, `rows` and `toDense` read only what they need; `d.close()`
closes the file. How to use it: [Large files](../getting-started/large-files.md).

| `Mode` | Meaning |
|---|---|
| `"r"` (default) | Read only: `write` and `save` are refused (`lbd:readOnly`). A file being written opens only so, as it was at that moment. |
| `"r+"` | `write` puts data into the file at points that exist (no new points or axes), `d.save()` writes the title, description, metadata and saved view into it, `d.save(other)` copies it piece by piece. |

With `"r+"`, writing into points never measured (`NaN`, or not in the measured mask) is allowed;
writing over measured points is refused with `lbd:dataProtected` unless `Overwrite=true`, and then
the first such write notes the edit in the file (`Edited`).

Errors with `lbd:invalid` for another mode, `Overwrite` with `Mode="r"`, or `"r+"` on a
`.writing` file; otherwise as `lbd.load`.

## `lbd.OnDisk`

A value's data in a file opened with `lbd.open`.

<!-- no-check -->
```matlab
x = d.Values.signal.Data      % an lbd.OnDisk
size(x), numel(x), isempty(x) % nothing read
row = x(4, :)                 % reads row 4 only
all = x.read()                % reads it all (or x(:, :))
x(1, :) = zeros(1, 401)       % Mode="r+": writes into the file
```

| Property | Meaning |
|---|---|
| `Where` | The dataset in the file, e.g. `"/values/signal"`. |
| `Shape` | Its size (the spec's order). |
| `Dtype` | Its LBD type. |

Each indexing is one read from the file: read a row or a block, not point by point. Writing
takes indices and ranges of consecutive points. It can't be joined (`[x y]`: read the parts
first) or have parts deleted (`lbd:invalid`), and only `lbd.open` makes one.
(`lbd.LazySource`, the opened file behind it, is internal.)

## `lbd.Writer`

<!-- no-check -->
```matlab
w = lbd.Writer(path, Title="", Description="", Created=[], FlushEvery=0.5, ForceEvery=2, ...
    Mode="x", FinishOnCopy=false)
```

Writes a file while measuring: `name.lbd.writing` while it runs, `name.lbd` when it is closed.
How it works, and every rule (refusals, the finish, Recover):
[Writing while measuring](../getting-started/writing-while-measuring.md). Needs HDF5 1.10 or
newer in MATLAB (`lbd:hdf5` otherwise).

| Argument | Meaning |
|---|---|
| `path` | The finished file; must end in `.lbd`. |
| `Title`, `Description`, `Created` | As for `lbd.Dataset`. |
| `FlushEvery` | Seconds between writes to the file (readers see the data). |
| `ForceEvery` | Seconds between forcing the data to the disk. |
| `Mode` | `"x"`: refuse a name that exists (`lbd:exists`); `"w"`: replace it, never a file that may be measured now (`lbd:held`). |
| `FinishOnCopy` | `true`: finish on a copy, `name.lbd.finishing`, so a kill at any moment leaves a readable file. |

Warns `lbd:networkShare` when the folder is on a network share.

Like a dataset it has `Title`, `Description`, `Meta`, `Plot`, `Style`, `StyleName`, `StyleBase`
and `Labels` (set them as on a dataset, with the same checks), `setStyle` and `addTags`, and
`w.axes()`, `w.groups()`, `w.values()`, `w.id()`. Read-only: `Path` (the finished file),
`WritingPath`, `FlushEvery`, `ForceEvery`, `Mode`, `FinishOnCopy`, and `State` (`"new"`,
`"writing"`, `"finished"`, `"stopped"`).

### `w.addAxis`, `w.addValue`, `w.addGroup`

As `lbd.Dataset`'s, before the first `write` (`lbd:invalid` after it). A value without data
(`[]`) is filled by `write`; one with data is written whole at the start.

### `w.start`

<!-- no-check -->
```matlab
w.start()
```

Creates the `.writing` file now (the first `write` does it otherwise). Errors with `lbd:invalid`
when there is no value yet, `lbd:exists` / `lbd:held` as `Mode` says, and `lbd:noFolder`,
`lbd:readOnly`, `lbd:diskFull` when the file can't be made.

### `w.write`

<!-- no-check -->
```matlab
index = w.write(axis=position, ..., value=data, ..., Parent=index)
```

As [`d.write`](#write), with the same return value. It returns at once; the data reaches the
file within `FlushEvery` seconds (or at `flush` / `close`). Errors with `lbd:closed` after the
Writer is closed.

### `w.flush`

<!-- no-check -->
```matlab
w.flush()
```

Writes everything collected so far to the file now (readers see it).

### `w.close`

<!-- no-check -->
```matlab
path = w.close(Stopped=false)
```

Finishes: writes what is left, closes the file and renames it to `Path`; returns the finished
file (`name (2).lbd` if `Path` was made meanwhile, warning `lbd:exists`). `Stopped=true`: the
measurement was stopped on purpose, so the points not measured stay `NaN` (or masked) without the
warning `lbd:notMeasured`. Errors with `lbd:held` when another program keeps the file open for
10 s (the complete measurement stays as `.writing`), and `lbd:diskFull` when the finish has no
room.

### `w.abort`

<!-- no-check -->
```matlab
w.abort()
```

Stops without finishing: what was written stays in the `.writing` file ("stopped before
finishing"; `lbd.recover` makes it an `.lbd` file). Call it in your `catch`. A Writer cleared
without `close` does the same (its `delete`, which MATLAB calls), with the warning
`lbd:notClosed`. `lbd.Dataset`'s `delete` only frees its copy of the file's unknown parts.

## `lbd.writingStatus`

<!-- no-check -->
```matlab
status = lbd.writingStatus(path)
```

`"measuring"` when the writer of a file being written holds it, `"stopped"` when it doesn't (it
crashed, or the program ended before finishing). `path` is `name.lbd.writing` (or `name.lbd`,
meaning its `.writing` file). Only programs on this computer are seen: a file measured on another
computer and synced here is always `"stopped"`. Errors with `lbd:notFound` when there is no such
file.

## `lbd.recover`

<!-- no-check -->
```matlab
path = lbd.recover(path, Keep=false)
s = lbd.recover("name.lbd.rescue")
```

| Given | What it does |
|---|---|
| a stopped `name.lbd.writing` (or `name.lbd` whose `.writing` exists) | Copies what was written into `name.lbd` (or `name (2).lbd` …), checks the copy, removes the `.writing` file and its heartbeat; returns the new file. `Keep=true`: a copy `name (recovered).lbd`, both files left. Kept by itself, with the warning `lbd:elsewhere`, when the heartbeat names another computer or none. A file stopped while it was finished is cleared of HDF5's mark first (warning `lbd:repaired`). |
| a finished `name.lbd` with HDF5's "open for writing" mark | Repairs it: a copy beside it, cleared, checked, put in its place. `Keep=true`: as `name (repaired).lbd`. |
| `name.lbd.rescue` | Returns what a failed save kept, as a struct (`error`, `title`, `description`, `created`, `meta`, `plot`, `style`, and `axes` and `values` as name → struct(`data`, `unit`, `axes`)), to fix and save. |

Errors with `lbd:held` (still measuring, or a program has the file open), `lbd:changed` (the file
changed during a repair: nothing is replaced), `lbd:diskFull` (no room for a whole copy, said
before it starts), and `lbd:invalid` for a file with nothing to recover or repair. The rules:
[When it stops before finishing](../getting-started/writing-while-measuring.md#when-it-stops-before-finishing).

## `lbd.labels`, `lbd.setLabels`, `lbd.removeLabels`

<!-- no-check -->
```matlab
L = lbd.labels(path)
L = lbd.setLabels(path, Star=, Project=, Users=, Tags=, Comment=, Replace=false)
L = lbd.removeLabels(path, Tags=[], Users=[])
```

Read or change an existing file's [labels](../programs/labels.md) without touching its data; each
returns the file's labels now, a struct with `Star`, `Project`, `Users`, `Tags`, `Comment` and
`Written` (every field empty, `Written` `""`, if it has none). `setLabels` changes only what is
given; `Tags` and `Users` are added, or with `Replace=true` replace the file's. `removeLabels`
ignores a label the file doesn't have. Errors with `lbd:labels` for an invalid label or no label
given (checked before the file is opened), `lbd:writing` for a file being written,
`lbd:notFound`, `lbd:invalid`, `lbd:marked` as `lbd.load`.

## `lbd.pluginData`

<!-- no-check -->
```matlab
r = lbd.pluginData(path, pluginId)
```

The results a plugin of LBD Viewer saved in the file, in its group `/plugins/<pluginId>`
([the format](../format.md#110-plugins-pluginsplugin-id-optional)), or `[]` if the file has none
from that plugin. A struct of everything in the group: `plugin`, `version`, `written` (texts) and
`from` (what made the results, as a struct), then the results: attributes as metadata are read,
datasets as arrays (in MATLAB's order, as values are), groups as structs of the same. A name that
isn't a valid MATLAB field name gets one of its own, with the warning `lbd:metaKey`. Reads only
that group. Errors with `lbd:invalid` for a `pluginId` with `/` (or empty) and for a
`/plugins/<pluginId>` that is a dataset; `lbd:notFound`, `lbd:marked` as `lbd.load`. A `from` that
isn't valid JSON is given as its text, with the warning `lbd:pluginFrom`.

## `lbd.version`

```matlab
v = lbd.version()      % struct: package = "X.Y.Z" (the module), lbd_version = "3.0" (the newest format it writes)
```

## Errors and warnings

Every error and warning has an identifier, to tell them apart in a `catch` (`err.identifier ==
"lbd:version"`) or to turn one warning off on purpose (`warning("off", "lbd:extension")`).

| Identifier | Kind | When |
|---|---|---|
| `lbd:invalid` | error | Invalid name, shape, type or metadata; a file that isn't LBD or breaks the rules; a call that doesn't fit (a mode, a `.writing` name). |
| `lbd:notFound` | error | File missing; no value or axis with that name. |
| `lbd:version` | error | The file's major format version is newer than supported. |
| `lbd:labels` | error | A label that isn't valid; `setLabels` with no label given. |
| `lbd:metaCollision` | error | Two `Meta` fields would be saved under one key. |
| `lbd:damaged` | error | The file is damaged or incomplete (cut short, overwritten in part); a copy or backup may be whole. |
| `lbd:hdf5Version` | error | The file uses a newer HDF5 format than this MATLAB's HDF5 reads; save it again with LBD from Python or Julia. |
| `lbd:hdf5` | error | Writing while measuring needs HDF5 1.10 or newer in MATLAB. |
| `lbd:marked` | error | A finished file still has HDF5's "open for writing" mark (its program stopped while it changed the file): `lbd.recover(path)` repairs it. |
| `lbd:stoppedWhileFinished` | error | A file being written was stopped while its writer finished it; `lbd.recover` repairs it. |
| `lbd:writing` | error | A label change on a file being written. |
| `lbd:closed` | error | Reading from a closed `lbd.open` dataset; writing to a closed Writer. |
| `lbd:exists` | error | The Writer's file exists and `Mode` is `"x"`. |
| `lbd:held` | error | Another program has the file open, so it can't be replaced (Windows: `save` and the Writer's finish wait a moment first, then name the program); a `.writing` file that may still be measured; `recover` of a file still being measured. |
| `lbd:dataProtected` | error | A save or an `r+` write would change measured data of an existing file without `Overwrite=true`; the message names what would change and the two ways out. Also an existing file that can't be read as an LBD file. |
| `lbd:badEdited` | warning | A file's `edited` note can't be read; it is kept unchanged. |
| `lbd:changed` | error | `lbd.recover` refused a repair: the file changed meanwhile; nothing was replaced. |
| `lbd:readOnly` | error | The file (or its folder) is read-only: refused before anything is written ("couldn't write signal.lbd: it is read-only. Nothing was replaced."); also a change to a file opened with `Mode="r"`. |
| `lbd:noFolder` | error | The folder to save into doesn't exist ("couldn't write signal.lbd: the folder … doesn't exist; make it first, or save elsewhere."). |
| `lbd:diskFull` | error | The disk is full: `save` and the Writer say how much is free and needed; `lbd.recover` says it needs room for a whole copy, before it starts. Nothing was replaced. |
| `lbd:write`, `lbd:live` | error | Another failure writing the file or its heartbeat, in the words of the system. |
| `lbd:newerVersion` | warning | The file's minor format version is newer; some content may be ignored. |
| `lbd:extension` | warning | Saving to a name that doesn't end in `.lbd`. |
| `lbd:metaKey` | warning | A metadata key isn't a valid MATLAB field name: read under a field name of its own, saved back under its key. |
| `lbd:json` | warning | Stored plot or style JSON can't be parsed; it is ignored. |
| `lbd:pluginFrom`, `lbd:pluginName` | warning | `lbd.pluginData`: a plugin's `from` isn't valid JSON (given as its text); an attribute and a dataset or group with the same name (the dataset or group is given). |
| `lbd:created` | warning | The file's `created` isn't a date and time; it is kept as that text. |
| `lbd:changed` | warning | `save` kept both: the file changed since the dataset was loaded, so it was saved as `name (2).lbd`. |
| `lbd:writing` | warning | Reading a file that is still being written, or whose writer stopped before finishing. |
| `lbd:nearEqual` | warning | A coordinate differs from one already there only by rounding. |
| `lbd:notMeasured` | warning | The Writer finished with integer or logical points not measured (`close(Stopped=true)` says it was on purpose). |
| `lbd:notClosed` | warning | A Writer was cleared without `close`; what was measured is in the `.writing` file. |
| `lbd:exists` | warning | The Writer's file was made by someone else while measuring; saved as `name (2).lbd`. |
| `lbd:networkShare` | warning | The Writer's folder is on a network share: measure into a local folder and copy it afterwards. |
| `lbd:elsewhere` | warning | `lbd.recover` kept the `.writing` file: its heartbeat names another computer, or none. |
| `lbd:repaired` | warning | `lbd.recover` cleared a file's "open for writing" mark to read it. |
| `lbd:held` | warning | A Writer finished on a copy, but another program keeps the `.writing` file open: the finished file is complete; remove that one by hand. |
| `lbd:badId`, `lbd:badLabel`, `lbd:badLabels`, `lbd:badMask`, `lbd:badPoint`, `lbd:badRole`, `lbd:badCategories`, `lbd:badElements`, `lbd:axisNotFinite`, `lbd:duplicatePoint`, `lbd:noMeta`, `lbd:metaDataset`, `lbd:metaUnreadable`, `lbd:extraLost` | warning | Reading a file with a part that breaks the format: the message names it and says how it is read (ignored, read as a sweep axis, read without it, …). |
