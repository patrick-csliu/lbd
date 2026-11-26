# Julia API reference — `LBD`

```julia
using LBD
```

Exported names are `Dataset`, `Axis`, `Value`, `add_axis!`, `add_value!`, `write!`,
`LBDError` and `LBDVersionError`, and for writing while measuring `Writer`, `writing_status`
and `recover` (see [Writing while measuring](getting-started/writing-while-measuring.md); the
Writer also keeps the heartbeat file `name.lbd.live`). Use the Writer as a do-block,
`LBD.Writer(path; title=...) do w … end`, like `open(path) do f`: it is closed at the end of the
block, and an error in the block leaves what was measured in the `.writing` file. (Before 2.1
this was `lbd_writer(path) do w … end`; that name now gives an error naming the new form.)

The file functions are called with the module prefix (`LBD.save`,
`LBD.load`, `LBD.info`, `LBD.version`), so they don't clash with other packages.

Requires Julia 1.9 or newer; it installs HDF5.jl, JSON3.jl and OrderedCollections.jl. To
install, see [Install → Julia](getting-started/install.md#julia).

## Quick example

```julia
using LBD

f = collect(range(4e9, 8e9, 401))
p = collect(-40.0:4:0)
s21 = exp.(1im .* (p * f') .* 1e-10)               # size (11, 401) = (power, freq)

d = LBD.Dataset("Resonator power sweep")
add_axis!(d, "power", p; unit="dBm", label="Power")
add_axis!(d, "freq", f; unit="Hz", label="Frequency")
add_value!(d, "S21", s21, ["power", "freq"])
d.meta["T_mK"] = 12
d.meta["vna"] = Dict("ifbw_Hz" => 1000.0, "averages" => 4)
LBD.save("sweep.lbd", d)

d = LBD.load("sweep.lbd")
size(d["S21"].data)     # (11, 401)
d["S21"].axes           # ["power", "freq"]
```

---

## `Dataset`

```julia
Dataset(title::AbstractString=""; description::AbstractString="", created=nothing)
```

A mutable struct with these fields:

| Field | Type | Meaning |
|---|---|---|
| `title` | `String` | Short title. Editable. |
| `description` | `String` | Free text. Editable. |
| `axes` | `OrderedDict{String,Axis}` | Axes by name. |
| `values` | `OrderedDict{String,Value}` | Values by name. |
| `meta` | `OrderedDict{String,Any}` | Free metadata. Nested dicts become groups. See [meta types](#meta-values). |
| `plot` | `Dict{String,Any}` or `nothing` | Default plot for the viewer: a [plot spec](styles/plot-settings.md). Read from a file it is an `OrderedDict{String,Any}`: saving writes it back with the same keys, in the same order, and every setting kept, also those this LBD doesn't know. |
| `style` | `Dict{String,Any}` or `nothing` | Per-file [style](styles/index.md) changes (read from a file: an `OrderedDict`, as `plot`). |
| `style_name` | `String` or `nothing` | Name of the style the view was made with (a viewer style preset or a style file). |
| `style_base` | `Dict{String,Any}` or `nothing` | The complete style the file is drawn with: every setting, LBD's built-in defaults included. Set by [`set_style!`](#set_style-the-style-saved-with-the-data) (read from a file: an `OrderedDict`, as `plot`). |
| `matplotlib` | `String` or `nothing` | matplotlib version that last wrote the saved view (set by Python and the viewer). Julia keeps it when saving. |
| `id` | `String` or `nothing` | The measurement's identity (a UUID, made at the first save; see `LBD.save`). Don't set it by hand; `new_id!(d)` makes a new one. |
| `parent_id` | `String` or `nothing` | The `id` of the file this one was made from. |
| `labels` | `Labels` | The file's [labels](#labels): `star`, `project` (or `nothing`), `users`, `tags`, `comment`; `written` says when they were last set. Checked when set. |
| `created` | `String`, `DateTime` or `nothing` | When the data was created, ISO-8601 with a UTC offset (`"2026-10-13T16:09:00+08:00"`). Editable: give it as such a text or a `DateTime` (taken in this computer's time zone); a text without an offset gets this computer's offset. `nothing`: `save` fills in the time of the first save. A loaded file keeps its `created`, and saving again keeps it. |
| `writer` | `String` or `nothing` | Program that wrote the file, e.g. `"julia LBD 2.0.0"`. |
| `lbd_version` | `String` | Format version of the file. |
| `path` | `String` or `nothing` | Last loaded or saved path. |

Indexing:

```julia
d["S21"]           # the Value named S21, or else the Axis with that name (KeyError if neither)
haskey(d, "S21")   # true if an axis or value has that name
```

## `add_axis!`

```julia
add_axis!(d, name, data=nothing; unit="", label=name, elements=nothing) -> Axis
```

Adds a 1-D axis.

| Argument | Meaning |
|---|---|
| `name` | Axis name ([naming rules](getting-started/concepts.md#names)). |
| `data` | A 1-D collection of real numbers. Ranges work and are `collect`ed. `Bool` is not allowed. |
| `unit` | Unit string. Prefer plain SI units. |
| `label` | Display text. |
| `elements` | A text for each position (format 1.2), e.g. `["ground", "excited"]`; `data` may then be left out (positions 0, 1, 2 …). |

**Throws** `LBDError` if the name is invalid or used, `data` isn't 1-D, `data` isn't real, or
`elements` don't fit the positions.

## `add_value!`

```julia
add_value!(d, name, data, axes=String[]; unit="", label=name, dtype=:auto, shape=(), elements=nothing) -> Value
```

Adds an N-D value.

| Argument | Meaning |
|---|---|
| `name` | Value name. |
| `data` | A numeric or `Bool` array, or a single number for a scalar value. |
| `axes` | One axis name per dimension: a vector (`["power", "freq"]`), a single name (`"freq"`), or a comma-separated string. Omit it for scalars. The axes must already exist. |
| `unit` | Unit string. |
| `label` | Display text. |
| `dtype` | `:auto` keeps the element type, or pass a type to force it: `Float32`, `Float64`, `Int8`…`Int64`, `UInt8`…`UInt64`, `ComplexF32`, `ComplexF64`, `Bool`. |
| `shape` | The shape of one data point (format 3.0): `(3,)` for a vector, `(2, 2)` for a matrix; `()`: one number. `data`'s dimensions are the value's axes first, then the data point's. |
| `elements` | A data point's position texts: one vector for a vector (`["x", "y", "z"]`), one per dimension for a matrix (`[["I", "Q"], nothing]`). |
| `point_labels` | A name for each dimension of a data point (`["row", "column"]`; `nothing` leaves one unnamed): the viewer says "Covariance row". |
| `categories` | What the value's numbers stand for: number k is `categories[k+1]` (`["ground", "excited"]`: 0 ground, 1 excited). The data must be whole numbers `0 … n−1` (`NaN`: not measured); plots, read-outs and tables show the names. Format 1.4 / 2.2. |

`size(data)` must equal the axis lengths in order.

**Throws** `LBDError` if:
- the name is invalid or used,
- the number of axes or a size doesn't match,
- an axis doesn't exist,
- the element type is unsupported,
- the dtype would drop the imaginary part of complex data.

```julia
add_value!(d, "S21", s21, ["power", "freq"])
add_value!(d, "trace", v, "t"; unit="V")
add_value!(d, "mask", v .> 0.5, "t")            # Bool
add_value!(d, "raw", counts, "t"; dtype=Float32)
add_value!(d, "fit_Q", 12345.6)                 # scalar
add_axis!(d, "state"; elements=["ground", "excited"])                      # positions 0, 1
add_value!(d, "bloch", zeros(length(v), 3), "t"; shape=(3,), elements=["x", "y", "z"])
```

A value's `axes` are what was swept (`["t"]`); its data point is described by `v.point_shape`
(`(3,)`), `v.elements` and `v.point_labels`, and `v.shape` is the data's size (the sweep, then
the data point). The file stores it the same way (format 3.0: only swept axes are axes); files
written by LBD 2.0, which stored each dimension as an axis (`bloch_dim1`, `role="point"`), are
read the same.

## `write!`

Fills a value made with `add_value!(d, name; axes=..., dtype=...)` (every point `NaN`, or 0 with
`measured` false for integers and `Bool`): a point, a trace, a map, or several values at once.
Indices count from 1; a position can also be one of an axis's elements.

```julia
using LBD

d = LBD.Dataset("Power sweep")
add_axis!(d, "power", collect(range(-60.0, 0, 7)); unit="dBm")
add_axis!(d, "freq", collect(range(6.99e9, 7.01e9, 201)); unit="Hz")
add_value!(d, "S21"; axes=["power", "freq"], dtype=ComplexF64)
add_value!(d, "n"; axes="power", dtype=Int32)
for i in 1:3
    write!(d; power=i, S21=ones(201), n=10i)          # a trace, and n at power i
end
println(d["n"].measured)                              # Bool[1, 1, 1, 0, 0, 0, 0]
LBD.save("sweep.lbd", d)
```

`add_axis!(d, "time"; grows=true)` makes an axis whose points `write!` adds
(`write!(d; time=t, T=x)`). Names that can't be keywords go in a `Dict`:
`write!(d, Dict("if" => 3); S21=z)`.

## Variable sweeps: `add_group!`

When the inner points depend on the outer one (B chosen per A), put the axes in an axis group
(format 2.0): only measured points are stored. See [Grid or group?](getting-started/concepts.md#grid-or-group).

```julia
using LBD

d = LBD.Dataset("Variable sweep")
add_group!(d, "AB")                                 # its axes follow, outer to inner
add_axis!(d, "A"; group="AB", unit="V")
add_axis!(d, "B"; group="AB", unit="Hz")
add_value!(d, "f"; axes=["A", "B"])                 # one entry per (A, B) point
add_value!(d, "q"; axes="A")                        # one per A
for (a, bs) in (1 => [10], 2 => [10, 20], 3 => [15, 25, 35])
    write!(d; A=a, B=bs, f=100a .+ bs)              # coordinates, not indices
    write!(d; A=a, q=1.5a)
end
println(d.axes["B"].data)      # [10, 10, 20, 15, 25, 35]: each (A, B) point's B
println(d.axes["B"].parent)    # [1, 2, 2, 3, 3, 3]: the A it belongs to (from 1)
println(d["f"].dims)           # [("A", "B")]: stored as the (A, B) points
i = write!(d; A=4)                                  # write! returns the point's index ...
write!(d; parent=i, B=[5, 6], f=[45.0, 46.0])       # ... to write under it without a lookup
m = to_dense(d, "f")                                # the full rectangle: gaps NaN
println(size(m["f"].data))                          # (4, 7)
for (a, row) in rows(d, "f"; by="A")                # key => dataset
    println(a, " ", row.axes["B"].data)
end
c = coords(d, "f")                                  # each point's coordinates
println(c["A"], c["B"])
LBD.save("variable.lbd", d)                         # format 2.0
```

- A group's axis takes a **coordinate**, outer axes first; the same coordinates are the same
  point. `parent=` takes the index an earlier `write!` returned (from 1; the file stores them
  from 0).
- A value lies on an outer part of a group (`"A"`, `["A", "B"]`, or the group's name), never on
  `"B"` alone.
- `to_dense(d, name; round=9)` or `rtol=1e-9` merges coordinates that differ only by rounding
  (`write!` warns about them); `limit=nothing` lifts the size limit (10^8 cells).
- `LBD.Writer` takes the same calls (`add_group!(w, ...)`, `add_axis!(w, ...; group=)`, `write!`).

## `LBD.save`

```julia
LBD.save(path, d; compression=false) -> path
```

Writes the dataset. It also sets `d.writer` and `d.path`, and `d.created` if it was `nothing`
(the time of this first save); a `created` that is set is written unchanged.

It also sets the file's **id**: the measurement's identity, which LBD Viewer's Library uses to recognise
the same measurement in two places (a copy, a backup, a synced folder). It is made at the first
save (a UUID, from the time and random bits of the operating system: no setup, nothing to
coordinate between computers) and is read-only. Saving again to the same file keeps it;
saving to **another file** gives that file a new id, and the old one becomes its **parent
id** (a new measurement made from this one). A file copied by the file system keeps its id. `new_id!(d)` makes a loaded dataset a new
measurement on purpose.

- `compression=true` gzip-compresses arrays of 1024 elements or more. This is lossless.
- A path not ending in `.lbd` logs a warning.
- An existing file is replaced. The file is written under a temporary name and renamed, so a
  failed save leaves an existing file untouched.
- Saving a loaded dataset back to its file when another program (or LBD Viewer: a saved view,
  a label) changed that file since it was loaded or last saved keeps both: `save` writes
  `name (2).lbd` (the next free number) instead, with a warning, and returns that path; later
  saves of the dataset to the name go there. Compare the two, then delete the one you don't
  need. A file whose time alone was touched is not a change, and the dataset's own repeated
  saves never are.
- When the file can't be written, the `LBDError` says why in plain words: the file (or its
  folder) is read-only ("couldn't write sweep.lbd: it is read-only. Nothing was replaced."), the
  disk is full (with how much is free and needed), or another program has it open (Windows:
  `save` waits a moment first, then names the program). A read-only file is refused before
  anything is written.

**Throws** `LBDError` if:
- meta contains something that can't be stored,
- a value was loaded without its data.

## `set_style!`: the style saved with the data

```julia
set_style!(d, "thesis.lbd.json")
LBD.save("sweep.lbd", d)
```

Saves the style of a [style file](styles/files-and-export.md) (`.lbd.json`, made on LBD Viewer's
Styles page or with Python's `lbd.plot`) **whole** in the data file: `d.style_name` gets the
style's name (its `"name"`, else the file name without `.lbd.json`) and `d.style_base` every
setting, the file's settings over LBD's built-in defaults. The file then draws the same figure in
LBD Viewer and in Python on every computer, also where that style is missing or has other
settings. `d.style` (this file's own changes) stays as it is and is drawn on top. An
`LBD.Writer` takes `set_style!(w, ...)` too. Presets are kept by LBD Viewer and Python; Julia
takes style files.

**Throws** `LBDError` if the file doesn't exist, isn't JSON or isn't a JSON object. The
settings themselves are checked when the file is drawn.

## `LBD.load`

```julia
LBD.load(path; values=nothing) -> Dataset
```

Reads a file.

- `values`: a collection of value names whose data to read. The default `nothing` reads all.
- Values that aren't read keep `data == nothing`, but their `shape`, `dtype` and `axes` are
  filled in.

**Throws**:
- `LBDError` if the file isn't LBD or breaks the rules.
- `LBDVersionError` if the major format version is newer.
- `KeyError` if `values` names a missing value.

It logs a warning (`@warn`) if the minor format version is newer or the stored plot JSON is
invalid.

## `LBD.open`

```julia
LBD.open(path; mode="r") -> Dataset
LBD.open(f, path; mode="r")          # do-block: closed at its end
```

Reads the file's structure and leaves the value data in the file: each value's `data` is an
`LBD.OnDisk{T,N} <: AbstractArray{T,N}`. `size` reads nothing; `x[4, :]` reads row 4 only,
`collect(x)` everything. `close(d)` (or the end of the do-block) closes the file; what was read
stays usable. `mode="r+"`: `write!` puts data into the file at points that exist,
`LBD.save(d)` writes the title, description, metadata and saved view into it,
`LBD.save(other, d)` copies it piece by piece.

```julia
LBD.open("sweep.lbd") do d
    row = d["S21"].data[4, :]
end
```

See [Large files](getting-started/large-files.md).

## `LBD.info`

```julia
LBD.info(path) -> Dataset
```

Reads everything except value data. It is the same as `LBD.load(path; values=String[])`.

## Writing while measuring: replacing a file, recovering

`LBD.Writer` refuses a name that exists, as `open(path, "x")` would: `name.lbd`, or a
`name.lbd.writing` left by an earlier measurement. `mode="w"` replaces them instead: a stopped
`.writing` file with its heartbeat `name.lbd.live` is removed when the new file is created (at
the first `write!`); the finished `name.lbd` stays as it was until the new measurement finishes and
replaces it, so a crash or a kill before that leaves the old file whole. Even with `mode="w"` a file that may be measured
now is refused, with an `LBDError` saying so: its writer holds it on this computer, or its
heartbeat names another computer, or none ("… may be measured now on LAB-PC; it is never
replaced from here").

`recover(path)` makes a stopped `.writing` file into `name.lbd` and removes the `.writing` file
and its heartbeat. With `keep=true` it makes a copy, `name (recovered).lbd`, and leaves both as
they are. It keeps them by itself, with a warning saying why, when the heartbeat names another
computer, or none: the file may still be measured there (it was synced here), and removing it
would travel back through the sync. Only the computer that measured removes it. LBD never judges
this by the heartbeat file's time (a sync tool may deliver it late, and clocks differ), so remove
such a file by hand once you know its measurement stopped.

`recover` checks first that the disk has room for a whole copy, and says so when it hasn't.
The Writer warns when its folder is on a network share (on every system): measure into a local
folder and copy it afterwards.

A program stopped while its Writer was finishing the file leaves it marked "open for writing",
which HDF5 refuses to read. `LBD.load` then says so, and `recover` clears that mark first (as
HDF5's `h5clear -s` does; on a copy when the file is kept), with a warning: the data in it is
recovered too. When the data still can't be read after that, the mark is put back and `recover`
says what happened.

**Repairing a finished file.** A program stopped while it changed a finished `name.lbd` in place
(a label, the saved view, `LBD.open(...; mode="r+")`) leaves the same mark, and every reader
refuses the file with an `LBDError`: "… was being changed when its program stopped, so HDF5
still marks it as open for writing. Its data is most likely intact: LBD.recover(…) (or Repair in
LBD Viewer) repairs it." `recover("name.lbd")` copies it beside it, clears the mark on the copy,
checks that the copy reads and puts it in the file's place, forced to the disk. It refuses while
a program has the file open and when the file changed meanwhile (nothing is replaced); with
`keep=true` the repaired copy is `name (repaired).lbd`. A file made by `save` never has the mark.

**The finish, and `finish_on_copy`.** What you give before the first `write!` (title,
description, `meta`, the saved view, labels) goes into the file at the start; the finish then
only renames it, and nothing at the finish can break the file. What you set after the first
`write!` is written when the Writer finishes, outside SWMR: HDF5 has no journal, so a kill in
that moment (about 0.2 s) can leave the file unreadable. `LBD.Writer(path; finish_on_copy=true)`
does that step on a copy (`name.lbd.finishing`), checked and forced to the disk before it becomes
`name.lbd`, so a kill at any moment leaves a readable file. It costs one copy of the file and the
room for it (refused, with the numbers, when the disk has too little; the `.writing` file keeps
the measurement).

The Writer's description is set like a dataset's, with the same checks: `w.meta = Dict(...)`,
`w.plot = ...`, `w.style_name = ...`.

<!-- no-check -->
```julia
LBD.Writer("sweep.lbd"; mode="w") do w        # replace an earlier sweep.lbd
    # ... add_axis!, add_value!, write! ...
end
recover("sweep.lbd.writing"; keep=true)        # sweep (recovered).lbd; the .writing file stays
```

## If a save goes wrong

A save never loses the measurement:

- `d.meta = ...`, `d.plot = ...`, `d.style = ...`, `d.created = ...` are checked when they are
  set, so a mistake shows before the measurement starts.
- Metadata or a saved view that still can't be stored (changed by hand, such as
  `d.meta["x"] = nothing`) is left out: everything else is saved, a warning names it, and its
  text is kept in the file's `/extra/not_saved`. `LBD.save(path, d; report=true)` returns
  `(path, left_out, problems)`.
- Data that can't make a valid file (a value whose data no longer fits its axes, a fixed axis with
  NaN or Inf) is written as
  it is to `name.lbd.rescue`, and an `LBDError` names that file; `LBD.recover` reads it back as
  a Dict, to fix and save.

`LBD.check(d)` lists what a save would refuse or leave out, and
`LBD.save(path, d; dry_run=true)` also checks the folder and the room on the disk; neither
writes anything:

```julia
d = LBD.load("sweep.lbd")
isempty(LBD.check(d))                            # true: a save would go through
LBD.save("sweep.lbd", d; dry_run=true).problems  # nothing written
```

## Labels

A file can carry its labels: a star, a project, users, tags and a comment, as LBD Viewer's
Library shows them. They are stored in the file (format 1.3), so they go wherever the file goes.

```julia
d = LBD.load("sweep.lbd")
d.labels.star = true
d.labels.project = "Chip 3/Cooldown 7"           # a nested label: parts separated by /
add_tags!(d, "calibration", "first try")
d.labels = (project="Chip 3/Cooldown 7", users=["Ana"])   # or all at once
LBD.save("sweep.lbd", d)
```

Each label is checked when it is set, so a mistake shows before measuring. The labels of an
existing file change without rewriting its data; tags and users are added (`replace=true`
replaces them):

```julia
LBD.set_labels("sweep.lbd"; tags=["checked"], star=true)
LBD.remove_labels("sweep.lbd"; tags=["checked"])
LBD.labels("sweep.lbd")                          # read them; nothing if it has none
```

An `LBD.Writer` has `w.labels` and `add_tags!` too: labels set before the first write are in
the file from the start, labels set while measuring are written when it finishes.

## `LBD.version`

```julia
LBD.version()    # (package = "X.Y.Z", lbd_version = "3.0"): the module and the newest format it writes
```

## `Axis` and `Value`

```julia
mutable struct Axis
    name::String; data::Vector; unit::String; label::String
end                                   # length(axis) = number of points

mutable struct Value
    name::String
    data::Any            # Array; a Number for scalars; `nothing` if not loaded
    axes::Vector{String}
    unit::String
    label::String
    shape::Tuple         # logical shape, also when not loaded
    dtype::String        # LBD type name, e.g. "complex128"
end
```

## Errors

| Exception | When |
|---|---|
| `LBDError` | Invalid names, shapes or types; not an LBD file; data that can't be stored. |
| `LBDVersionError` | The file's major format version is newer than supported. |

## Type conversion

### Values

| Julia | Stored as | Read back as |
|---|---|---|
| `Float64`, `Float32` | same | same |
| `Int8`…`Int64`, `UInt8`…`UInt64` | same | same |
| `ComplexF64`, `ComplexF32` | complex compound | same |
| `Bool` | bool | `Bool` |
| `Float16` | float32 | `Float32` |
| a single number (no axes) | scalar | the number itself (not a 0-d array) |

Arrays keep their shape across languages (see
[dimension order](getting-started/concepts.md#dimension-order-is-the-same-in-every-language)). You never need
to `permutedims` yourself.

### Meta values

| You put in `meta` | Stored as | Read back as |
|---|---|---|
| `String`, `Symbol` | UTF-8 text | `String` |
| `Int`, `Float64`, other reals | same type | same type |
| `Complex` | complex | `Complex` |
| `Bool` | Int64 0/1 | `Int64` |
| arrays of numbers (any dimensions) | array | `Array` of the same size |
| `Vector{String}` | text array | `Vector{String}` |
| `Tuple` | array | `Vector` |
| `AbstractDict`, `NamedTuple` | sub-group | `OrderedDict{String,Any}` |
| `BigFloat` | Float64 | `Float64` |
| `BigInt`, `Rational`, `Irrational` (`π`) | refused ("can't store value of type BigInt in meta"): convert it first, e.g. `Float64(x)` or `string(x)` | — |
| `nothing`, `missing` | refused when set | — |

**Metadata that can't be stored is refused when it is set** (`d.meta = Dict("x" => nothing)`
throws `LBDError` at once). What got in by hand afterwards (`d.meta["x"] = nothing`, into the
Dict itself) is left out at the save with a warning, and its text is kept in the file's
`/extra/not_saved` ([If a save goes wrong](#if-a-save-goes-wrong)).

**One entry holds at most 64 KB** (about 8 000 numbers; [spec §1.4](format.md#14-meta-meta)): a
larger one is refused by `d.meta = ...` and `w.meta = ...`, with "metadata 'big_array' is 800 KB;
metadata holds at most 64 KB: store it as a value" (one put into the Dict by hand,
`d.meta["big_array"] = ...`, is left out at the save, as below, its whole text in
`/extra/not_saved`). Store a long array as a value (`add_value!`); a value has no such limit. A
file an older LBD wrote with such an entry is read whole, and a save keeps the entry as it was
while you don't change it.

## Recipes

### Add metadata to an existing file

```julia
d = LBD.load("sweep.lbd")
d.meta["note"] = "checked 2026-10-14"
LBD.save("sweep.lbd", d)
```

### Save the default plot and style

```julia
d.plot = Dict{String,Any}("kind" => "curve", "values" => ["trace"], "y_label" => "Signal")
set_style!(d, "thesis.lbd.json")                  # the style, saved whole with the data
d.style = Dict{String,Any}("figure" => Dict{String,Any}("height_mm" => 70))   # this file's own changes on top
LBD.save("run.lbd", d)
```

### Loop over measurements

```julia
for (k, T) in enumerate(temperatures)
    d = LBD.Dataset("Sweep at $T mK")
    add_axis!(d, "freq", f; unit="Hz", label="Frequency")
    add_value!(d, "S21", measure(T), "freq")
    d.meta["T_mK"] = T
    LBD.save(joinpath(out, "sweep_$(lpad(k, 3, '0')).lbd"), d; compression=true)
end
```
