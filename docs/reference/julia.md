---
# Help search (plan 25, decision d): reference pages rank below the guides that explain the same words.
search:
  boost: 0.3
---
# Julia reference

Every public function of the Julia package `LBD`, with its arguments and errors. It needs Julia
1.9 or newer and installs HDF5.jl, JSON3.jl and OrderedCollections.jl
([Language modules](../getting-started/language-modules.md)). How to use them, task by task:
[Save and read a file](../programs/save-and-read.md) and the pages after it.

```julia
using LBD
```

`using LBD` brings `Dataset`, `Axis`, `Value`, `Group`, `Labels`, `add_axis!`, `add_value!`,
`add_group!`, `write!`, `coords`, `rows`, `to_dense`, `new_id!`, `add_tags!`, `set_style!`,
`Writer`, `writing_status`, `recover`, `LBDError` and `LBDVersionError`. The file functions are
called with the module's name (`LBD.save`, `LBD.load`, `LBD.info`, `LBD.open`, `LBD.check`,
`LBD.labels`, `LBD.set_labels`, `LBD.remove_labels`, `LBD.plugin_data`, `LBD.version`), so they don't clash with
other packages. Indices count from 1.

## `Dataset`

```julia
Dataset(title::AbstractString=""; description::AbstractString="", created=nothing)
```

The content of one file in memory, a mutable struct:

| Field | Type | Meaning |
|---|---|---|
| `title`, `description` | `String` | Short title; free text. |
| `axes` | `OrderedDict{String,Axis}` | Axes by name. |
| `groups` | `OrderedDict{String,Group}` | Axis groups by name. |
| `values` | `OrderedDict{String,Value}` | Values by name. |
| `meta` | `OrderedDict{String,Any}` | Free metadata; nested dicts become groups ([types](../programs/data-types.md#metadata)). |
| `plot` | `Dict{String,Any}` or `nothing` | The saved view's [plot settings](../styles/plot-settings.md). Read from a file it is an `OrderedDict{String,Any}`: saving writes it back with the same keys, in the same order, every setting kept. |
| `style` | `Dict{String,Any}` or `nothing` | This file's own style changes, drawn on top (read from a file: an `OrderedDict`, as `plot`). |
| `style_name` | `String` or `nothing` | The name of the style the view was made with (a preset or a style file). |
| `style_base` | `Dict{String,Any}` or `nothing` | The complete style the file is drawn with: every setting, LBD's built-in defaults included. Set by [`set_style!`](#set_style). |
| `plot_older`, `style_older`, `style_base_older` | `Bool`, read only | The file holds a saved view, own style changes or a complete style made by an older LBD (without `"lbd_view": 2` / `"lbd_style": 4`): it isn't read (`plot`, `style` or `style_base` is `nothing`; `LBD.load` warns once) and stays in the file until that field is set. A `plot` or `style` you set gets `"lbd_view": 2` / `"lbd_style": 4` first when it has none. |
| `matplotlib` | `String` or `nothing` | The matplotlib version that last wrote the saved view (set by Python and LBD Viewer); kept when saving. |
| `labels` | [`Labels`](#labels) | The file's [labels](../programs/labels.md). |
| `created` | `String`, `DateTime` or `nothing` | When the data was created, ISO-8601 with a UTC offset (`"2026-10-13T16:09:00+08:00"`); a `DateTime`, or a text without an offset, is taken in this computer's time zone. `nothing`: `save` fills in the time of the first save. |
| `edited` | `Vector` (of `Dict`s), read only | Each change of measured data made on request ([the rules](../programs/reading-writing-safely.md#changing-measured-data-on-purpose)), oldest first: `"when"`, `"by"`, `"changed"` (e.g. `["values/S21"]`), or `"more"` (how many were left out of a long list). Empty for data as measured; `save` writes it with the data, also to another name. |
| `id`, `parent_id` | `String` or `nothing` | The measurement's [id](../getting-started/concepts.md#the-id) and the one it was made from; set by `save` and `new_id!`, not by hand. |
| `writer` | `String` or `nothing` | The program that wrote the file, e.g. `"julia lbd 2.0.0"`. |
| `lbd_version` | `String` | The file's format version. |
| `path` | `String` or `nothing` | Where it was last loaded from or saved to. |

`d.meta = ...`, `d.plot = ...`, `d.style = ...`, `d.style_base = ...`, `d.style_name = ...`,
`d.created = ...` and `d.labels = ...` are checked when they are set (`LBDError`).

<!-- no-check -->
```julia
d["signal"]          # the Value named signal, or else the Axis with that name (KeyError if neither)
haskey(d, "signal")  # true if an axis or value has that name
```

Displaying `d` prints the title and one line per axis and value.

## `Axis`, `Value`, `Group`

<!-- no-check -->
```julia
mutable struct Axis
    name::String; data::Vector; unit::String; label::String
    elements      # a text per position, or nothing: numbered
    grows::Bool   # write! adds its points
    group         # the axis group it is in, or nothing for a fixed axis
    parent        # a group's axis below its first: each point's index (from 1) in the level above
end                   # length(axis) = number of points

mutable struct Value
    name::String
    data::Any         # Array; a Number for scalars; nothing if not loaded; an OnDisk after LBD.open
    axes::Vector{String}   # the sweep axes it depends on, outer to inner
    dims::Vector{Tuple}    # how the sweep part is stored: ("A",) a fixed axis, ("A", "B") a group's level
    unit::String; label::String
    shape::Tuple      # the data's size: the dims' lengths, then point_shape (also when not loaded)
    dtype::String     # LBD type name, e.g. "complex128"
    point_shape::Tuple     # one data point: () a number, (3,) a vector
    elements::Vector{Any}  # per data-point dimension: its texts, or nothing
    point_labels::Vector{Any}
    measured::Any     # integer / Bool value filled by write!: true where written; else nothing
    categories        # what its numbers stand for, or nothing
end

mutable struct Group
    name::String; order::Vector{String}   # its axes, outer to inner
end
```

## `add_axis!`

```julia
add_axis!(d, name, data=nothing; unit="", label=name, elements=nothing, grows=false, group=nothing) -> Axis
```

| Argument | Meaning |
|---|---|
| `name` | Axis name ([naming rules](../getting-started/concepts.md#names)). |
| `data` | A 1-D collection of real numbers; ranges are `collect`ed; `Bool` is not allowed. Left out for `elements` (positions 0, 1, 2 …), a growing axis and a group's axis. |
| `unit` | Unit text, plain SI. |
| `label` | Display text. |
| `elements` | A text for each position, e.g. `["A", "B"]`: shown instead of the numbers. |
| `grows` | `true`: an axis of unknown length; `write!` adds its points. It must be the first axis of the values on it. |
| `group` | The [axis group](#add_group) it belongs to; its axes are added outer to inner, without data. |

Throws `LBDError` if the name is invalid or used, `data` isn't 1-D real numbers, `elements` don't
fit the positions, or a group's axis is given data.

## `add_value!`

```julia
add_value!(d, name, data, axes=String[]; unit="", label=name, dtype=:auto, shape=(), elements=nothing, point_labels=nothing, categories=nothing) -> Value
add_value!(d, name; axes=String[], dtype=Float64, ...) -> Value
```

| Argument | Meaning |
|---|---|
| `name` | Value name. |
| `data` | A numeric or `Bool` array, or a single number for a scalar. Left out: every point starts as `NaN` (not measured yet), or for integers and `Bool` as 0 with `measured` false; `write!` fills it. |
| `axes` | The axes it depends on, outer to inner: a vector (`["voltage", "freq"]`), one name, or `"voltage,freq"`. A fixed axis is one dimension; the axes of a group are one dimension together (the group's name: all of them). The axes must exist. |
| `unit`, `label` | As for an axis. |
| `dtype` | `:auto` keeps the element type, or a type to force: `Float32`, `Float64`, `Int8` … `Int64`, `UInt8` … `UInt64`, `ComplexF32`, `ComplexF64`, `Bool`. |
| `shape` | The shape of one data point (format 3.0): `(3,)` for a vector, `(2, 2)` for a matrix; `()`: one number. `data`'s dimensions are the value's axes first, then the data point's. |
| `elements` | A data point's position texts: one vector for a vector (`["x", "y", "z"]`), one per dimension for a matrix (`[["a", "b"], nothing]`). |
| `point_labels` | A name for each dimension of a data point (`["row", "column"]`; `nothing` leaves one unnamed). |
| `categories` | What the value's numbers stand for: number k is `categories[k+1]`. The data must be whole numbers `0 … n−1` (`NaN`: not measured). |

`size(data)` must equal the axis lengths in order (then the data point's). Throws `LBDError` if
the name is invalid or used, the number of axes or a size doesn't match, an axis doesn't exist,
the element type is unsupported, the dtype would drop the imaginary part of complex data, or the
categories don't fit the data.

## `add_group!`

```julia
add_group!(d, name) -> Group
```

Adds an [axis group](../getting-started/concepts.md#variable-sweeps-axis-groups); then
`add_axis!(d, name; group=name)` for each of its axes, outer to inner.

## `write!`

<!-- no-check -->
```julia
write!(d; axis=position, ..., value=data, ..., parent=index)
write!(d, Dict("if" => 3); signal=z)      # a name that can't be a keyword
```

Fills values made by `add_value!` without data, by keyword per axis and per value; what each
takes is in [What `write` takes](../getting-started/writing-while-measuring.md#what-write-takes).
Returns the index of the group's point it wrote, for `parent=`. Throws `LBDError` for
a write that doesn't fit (the message says why), also for a new point in a file opened with
`LBD.open`; warns about a coordinate that differs from another only by rounding.

## `coords`, `rows`, `to_dense`

<!-- no-check -->
```julia
coords(d, name) -> OrderedDict                # one vector per axis, along its dimension
rows(d, name; by) -> Vector{Pair}             # key => Dataset, one row per point of by's level
to_dense(d, name; round=nothing, rtol=nothing, atol=nothing, limit=10^8) -> Dataset
```

Reading a value of a [variable sweep](../programs/save-and-read.md#variable-sweeps-axis-groups).

- `coords`: a fixed axis gives its coordinates; the points of a group's level, every point's
  coordinate on each axis down to it (following `parent`). A copy.
- `rows`: the key is the coordinate, or a tuple of the coordinates down to `by`; the row is a
  `Dataset` (a copy) with what lies inside it. Throws if the value doesn't lie on `by`.
- `to_dense`: the value as a full rectangle, a `Dataset` with fixed axes only. Each axis's ticks
  are the sorted distinct coordinates; cells not measured are `NaN` (0 / false with `measured`
  for integers and `Bool`). It doesn't interpolate; always a copy. `round=9`, or `rtol=` /
  `atol=` (as `isapprox`), merge coordinates that differ only by rounding. Throws above `limit`
  cells (`limit=nothing`: no limit) and when two measured points would fall into one cell.

## `LBD.save`

<!-- no-check -->
```julia
LBD.save(path, d; compression=false, overwrite=false, dry_run=false, report=false) -> path
LBD.save(d)                       # a dataset opened with LBD.open(...; mode="r+")
```

Writes the dataset and returns the path; sets `d.writer`, `d.path`, `d.id` and, when it is
`nothing`, `d.created`. The rules (replacing, the `(2)` copy when the file changed, the temporary
file, what is kept) are in [Saving](../programs/save-and-read.md#saving).

| Argument | Meaning |
|---|---|
| `path` | File path. A path not ending in `.lbd` logs a warning; a `.writing` name is refused. |
| `compression` | `true` gzip-compresses arrays of 1024 elements or more (lossless). |
| `overwrite` | `true`: the save may change an existing file's measured data, and the file notes the edit in `edited`. Without it such a save is refused; the title, description, metadata, saved view and labels, new values and new points save without it ([the rules](../programs/reading-writing-safely.md)). |
| `dry_run` | `true`: write nothing; returns `(path, left_out, problems)` with what [`LBD.check`](#lbdcheck) finds, a folder that doesn't exist or a disk without room, and a change of an existing file's measured data that shows without reading the data (its axes, units, values removed). |
| `report` | `true`: returns `(path, left_out, problems)`, `left_out` being the settings it left out. |

For a dataset opened with `LBD.open(...; mode="r+")`, `LBD.save(d)` writes its title,
description, metadata and saved view into the file, and `LBD.save(other, d)` copies it piece by
piece.

Throws `LBDError` if a value was loaded without its data, a growing axis has no points, or the
file can't be written, in plain words: read-only ("couldn't write signal.lbd: it is read-only.
Nothing was replaced."), the folder doesn't exist, the disk is full (with how much is free and
needed), or another program has it open (Windows: `save` waits 3 s first, then names the
program). Data that can't make a valid file is written as it is to `name.lbd.rescue`, and the
`LBDError` names it; `recover` reads it back. Throws `LBDError` when the save would change
measured data of an existing file without `overwrite=true` (naming what would change and the two
ways out), or the existing file can't be read as an LBD file (marked "open for writing":
`recover` repairs it).

## `LBD.check`

```julia
LBD.check(d) -> Vector of (where, what, fix)
```

What a save would refuse or leave out, without writing anything; empty if everything can be
saved. Never throws. See [If a save goes wrong](../programs/save-and-read.md#if-a-save-goes-wrong).

## `set_style!`

<!-- no-check -->
```julia
set_style!(d, file) -> d
```

Saves the style of a style file (`.lbd.json`, made on LBD Viewer's Styles page or with Python's
`lbd.plot`) whole with the data ([The style inside a data file](../styles/files-and-export.md#the-style-inside-a-data-file)):
`d.style_name` gets the style's name (its `"name"`, else the file name without `.lbd.json`) and
`d.style_base` every setting, the file's settings over LBD's built-in defaults. `d.style` stays as
it is and is drawn on top. Throws `LBDError` if the file doesn't exist, isn't JSON or isn't a
JSON object; the settings themselves are checked when the file is drawn.

## `new_id!`

<!-- no-check -->
```julia
new_id!(d) -> d
```

Makes `d` a measurement of its own: a new `id`, the old one becomes `parent_id`. Use it before
saving a loaded file as something new at the same place; saving to another file does this by
itself.

## `Labels`

<!-- no-check -->
```julia
Labels(; star=false, project=nothing, users=String[], tags=String[], comment="")
add_tags!(d, tags...)
```

A file's [labels](../programs/labels.md), as LBD Viewer's Library shows them: `star`, `project`
(or `nothing`), `users`, `tags`, `comment`, and `written` (when they were last set, UTC). `d.labels`
of every `Dataset` and `Writer` is one; each change is checked at once (`LBDError`) and sets
`written`. `d.labels = (project=..., users=[...])` sets several at once; `add_tags!` adds tags.

## `LBD.load`

```julia
LBD.load(path; values=nothing) -> Dataset
```

Reads a file. `values`: the names of the values whose data to read (`nothing`: all); the others
keep `data == nothing`, with their `shape`, `dtype` and `axes` filled in. A file being written
(`.lbd.writing`) is read as it is now, with a warning.

Throws `LBDError` if the file isn't LBD, breaks the rules, is damaged or marked "open for
writing" (naming the repair); `LBDVersionError` if its major format version is newer; `KeyError`
if `values` names a missing value. Logs a warning (`@warn`) for a newer minor format version,
invalid stored plot JSON, and a part of the file that breaks the format (ignored or read as the
warning says).

## `LBD.info`

```julia
LBD.info(path) -> Dataset
```

Reads everything except value data: the same as `LBD.load(path; values=String[])`. Fast, even
for very large files.

## `LBD.open`

<!-- no-check -->
```julia
LBD.open(path; mode="r") -> Dataset
LBD.open(path; mode="r+", overwrite=true)     # may write over measured points
LBD.open(path; mode="r") do d … end           # closed at the end of the block
close(d)
```

Reads the file's structure and leaves the value data in the file: each value's `data` is an
[`LBD.OnDisk`](#lbdondisk). `coords`, `rows` and `to_dense` read only what they need. `close(d)`
(or the end of the do-block) closes the file; what was read stays usable. How to use it:
[Large files](../getting-started/large-files.md).

| `mode` | Meaning |
|---|---|
| `"r"` (default) | Read only: `write!` and `save` are refused. A file being written opens only so, as it was at that moment. |
| `"r+"` | `write!` puts data into the file at points that exist (no new points or axes), `LBD.save(d)` writes the title, description, metadata and saved view into it, `LBD.save(other, d)` copies it piece by piece. |

With `"r+"`, writing into points never measured (`NaN`, or not in the measured mask) is allowed;
writing over measured points throws `LBDError` unless `overwrite=true`, and then the first such
write notes the edit in the file (`edited`).

Throws `LBDError` for another mode, `overwrite=true` with `mode="r"`, or `"r+"` on a `.writing`
file; otherwise as `LBD.load`.

## `LBD.OnDisk`

<!-- no-check -->
```julia
OnDisk{T,N} <: AbstractArray{T,N}
```

A value's data in a file opened with `LBD.open`: its `size` and element type without reading;
indexing reads only that part (`x[4, :]`), `collect(x)` (or `Array(x)`) reads it all, and in
`mode="r+"` assigning (`x[1, :] = ...`) writes into the file, by indices and ranges of
consecutive points. Read the part first for anything elementwise: each element read alone is one
file read.

## `LBD.Writer`

<!-- no-check -->
```julia
LBD.Writer(path; title="", description="", created=nothing, flush_every=0.5, force_every=2.0, mode="x", finish_on_copy=false)
LBD.Writer(path; kw...) do w … end
```

Writes a file while measuring: `name.lbd.writing` while it runs, `name.lbd` when it is closed.
Use it as a do-block, like `open(path) do f`: it is closed at the end of the block, and an error
in the block leaves what was measured in the `.writing` file (the error goes on); the block
returns what `close` returns. How it works, and every rule (refusals, the finish, Recover):
[Writing while measuring](../getting-started/writing-while-measuring.md).

| Argument | Meaning |
|---|---|
| `path` | The finished file. |
| `title`, `description`, `created` | As for a `Dataset`. |
| `flush_every` | Seconds between writes to the file (readers see the data). |
| `force_every` | Seconds between forcing the data to the disk. |
| `mode` | `"x"`: refuse a name that exists; `"w"`: replace it, never a file that may be measured now. |
| `finish_on_copy` | `true`: finish on a copy, `name.lbd.finishing`, so a kill at any moment leaves a readable file. |

Like a dataset it has `w.title`, `w.description`, `w.meta`, `w.plot`, `w.style`, `w.style_name`,
`w.style_base` and `w.labels` (set them as on a dataset, with the same checks), `set_style!(w,
file)`, `add_tags!(w, ...)`, and `w.axes`, `w.groups`, `w.values`, `w.id`. Also `w.path`,
`w.writing_path`, `w.mode`, `w.finish_on_copy` and `w.state` (`:new`, `:writing`, `:finished`,
`:stopped`). It warns when its folder is on a network share.

Before LBD 3.0 the do-block was `lbd_writer(path) do w … end`; that name now throws an error
naming the new form.

### `add_axis!`, `add_value!`, `add_group!` on a Writer

As for a `Dataset`, before the first `write!`. A value without data is filled by `write!`; one
with data is written whole at the start.

### `start!`

<!-- no-check -->
```julia
start!(w) -> w
```

Creates the `.writing` file now (the first `write!` does it otherwise). Throws `LBDError` when
there is no value yet, when the name exists (`mode="x"`) or may be measured now, and when the
file can't be made.

### `write!` on a Writer

<!-- no-check -->
```julia
write!(w; names...)
```

As [`write!`](#write) for a `Dataset`. It returns at once; the data reaches the file within
`flush_every` seconds (or at `flush`, `close`). Throws after the Writer is closed.

### `flush`

<!-- no-check -->
```julia
flush(w) -> w
```

Writes everything collected so far to the file now (readers see it).

### `close`

<!-- no-check -->
```julia
close(w; stopped=false) -> path
```

Finishes: writes what is left, closes the file and renames it to `w.path` (or `name (2).lbd` if
that was made meanwhile, with a warning). `stopped=true`: the measurement was stopped on purpose,
so the points not measured stay `NaN` (or masked) without the warning about them. Throws when
another program keeps the file open for 10 s (the complete measurement stays as `.writing`), or
the finish has no room.

### `abort!`

<!-- no-check -->
```julia
abort!(w) -> w
```

Stops without finishing: what was written stays in the `.writing` file ("stopped before
finishing"; `recover` makes it an `.lbd` file). The do-block calls it when the block throws.

## `writing_status`

<!-- no-check -->
```julia
writing_status(path) -> String
```

Is the file being written (`name.lbd.writing`, or `name.lbd` for its `.writing` file) still
measured on this computer? See [While it is written](../getting-started/writing-while-measuring.md#while-it-is-written).
Throws `LBDError` when there is no such file.

## `recover`

<!-- no-check -->
```julia
recover(path; keep=false) -> String
recover("name.lbd.rescue") -> Dict
```

| Given | What it does |
|---|---|
| a stopped `name.lbd.writing` (or `name.lbd` whose `.writing` exists) | Copies what was written into `name.lbd` (or `name (2).lbd` …), checks the copy, removes the `.writing` file and its heartbeat; returns the new file's path. `keep=true`: a copy `name (recovered).lbd`, both files left; kept by itself, with a warning, when the heartbeat names another computer or none. A file stopped while it was finished is cleared of HDF5's mark first. |
| a finished `name.lbd` with HDF5's "open for writing" mark | Repairs it: a copy beside it, cleared, checked, put in its place. `keep=true`: as `name (repaired).lbd`. |
| `name.lbd.rescue` | Returns what a failed save kept, as a `Dict` (`title`, `meta`, `error`, and `axes` and `values` as name => `Dict("data", "unit", "axes")`), to fix and save. |

Throws `LBDError` while it is still measuring or a program has the file open, when the file
changed during a repair (nothing is replaced), when the disk has no room for a whole copy (said
before it starts), and for a file with nothing to recover or repair. The rules:
[When it stops before finishing](../getting-started/writing-while-measuring.md#when-it-stops-before-finishing).

## `LBD.labels`, `LBD.set_labels`, `LBD.remove_labels`

<!-- no-check -->
```julia
LBD.labels(path) -> Labels or nothing
LBD.set_labels(path; star=, project=, users=, tags=, comment=, replace=false) -> Labels
LBD.remove_labels(path; tags=String[], users=String[]) -> Labels
```

Read or change an existing file's [labels](../programs/labels.md) without touching its data;
`labels` reads only the file's description and gives `nothing` if it has none. `set_labels`
changes only what is given; `tags` and `users` are added, or with `replace=true` replace the
file's. `remove_labels` ignores a label the file doesn't have. Every label is checked before the
file is opened (`LBDError`).

## `LBD.plugin_data`

<!-- no-check -->
```julia
LBD.plugin_data(path, plugin_id) -> OrderedDict or nothing
```

The results a plugin of LBD Viewer saved in the file, in its group `/plugins/<plugin_id>`
([the format](../format.md#110-plugins-pluginsplugin-id-optional)), or `nothing` if the file has
none from that plugin. Everything in the group: `"plugin"`, `"version"`, `"written"` (texts) and
`"from"` (what made the results, as a Dict), then the results: attributes as metadata are read,
datasets as arrays (in Julia's order, as values are), groups as dicts of the same. Reads only
that group. `LBDError` for a `plugin_id` with `/` (or empty), and for a `/plugins/<plugin_id>`
that is a dataset.

## `LBD.version`

```julia
LBD.version()    # (package = "X.Y.Z", lbd_version = "3.0"): the module and the newest format it writes
```

## Errors

| Exception | When |
|---|---|
| `LBDError` | A save or an `r+` write that would change measured data without `overwrite=true`; invalid names, shapes or types; not an LBD file, or one that breaks the rules, is damaged or is marked "open for writing"; data or metadata that can't be stored; a file that can't be written (the message says why: read-only, no folder, a full disk, held by another program). |
| `LBDVersionError` | The file's major format version is newer than supported. |
| `KeyError` | `d["name"]` or `values=` names nothing in the file. |

Warnings are logged with `@warn`; nothing is dropped silently.

## Helpers

Not exported, for programs that work with files directly:

<!-- no-check -->
```julia
LBD.file_version(path)            # (size, mtime, hash): the version a save back to the file compares
LBD.changed_since(path, before)   # whether the file changed since `file_version` gave `before`
```

A file changed when its size differs, or its time differs and so does its content (a program
that only touched its time didn't change it). The other documented functions in the source are
internal and may change: `uuid7`, `created_text`, and the Writer's helpers `on_network_share`,
`cant_write`, `force_file`, `force_folder`, `measured_elsewhere`, `marked`, `marked_error`,
`held_by` and `crash_point` (for the tests).
