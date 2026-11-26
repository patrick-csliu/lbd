# MATLAB API reference — `lbd`

All functions live in the `lbd` package: `lbd.Dataset`, `lbd.load`, `lbd.info` and
`lbd.version`; to write a file while measuring, `lbd.Writer`, `lbd.writingStatus` and
`lbd.recover` (see [Writing while measuring](getting-started/writing-while-measuring.md); the Writer
also keeps the heartbeat file `name.lbd.live`). Requires MATLAB R2021b or newer; no extra toolboxes are needed. To install, see
[Install → MATLAB](getting-started/install.md#matlab).

## Quick example

```matlab
f = linspace(4e9, 8e9, 401);
p = -40:4:0;
s21 = exp(1i * (p' * f) * 1e-10);                 % 11 x 401 = (power, freq)

d = lbd.Dataset("Resonator power sweep");
d.addAxis("power", p, Unit="dBm", Label="Power");
d.addAxis("freq", f, Unit="Hz", Label="Frequency");
d.addValue("S21", s21, ["power" "freq"]);
d.Meta.T_mK = 12;
d.Meta.vna = struct("ifbw_Hz", 1000, "averages", 4);
d.save("sweep.lbd");

d = lbd.load("sweep.lbd");
size(d.Values.S21.Data)     % [11 401]
d.Values.S21.Axes           % ["power" "freq"]
```

`lbd.Dataset` is a handle object, so methods change the object in place. You don't need
`d = d.addAxis(...)`.

---

## `lbd.Dataset`

<!-- no-check -->
```matlab
d = lbd.Dataset(title, description, Created=when)
```

All arguments are optional: `title` and `description` are strings (default `""`); `Created` is
when the data was created (see the `Created` property).

### Properties

You can set these properties:

| Property | Type | Meaning |
|---|---|---|
| `Title` | string | Short title. |
| `Description` | string | Free text. |
| `Meta` | struct | Free metadata. Nested structs become groups. See [meta types](#meta-values). |
| `Plot` | struct, JSON text, or `[]` | Default plot for the viewer: a [plot spec](styles/plot-settings.md), e.g. `struct("kind","heatmap","complex","db")`. |
| `Style` | struct, JSON text, or `[]` | Per-file [style](styles/index.md) changes, e.g. `struct("figure", struct("width_mm", 120))`. |
| `StyleName` | string or empty | Name of the style the view was made with (a viewer style preset or a style file). |
| `StyleBase` | struct, JSON text, or `[]` | The complete style the file is drawn with: every setting, LBD's built-in defaults included. Set by [`setStyle`](#setstyle-the-style-saved-with-the-data). |
| `Matplotlib` | string or empty | matplotlib version that last wrote the saved view (set by Python and the viewer). MATLAB keeps it when saving. |
| `Labels` | struct | The file's [labels](#labels): `Star` (true/false), `Project` (text, `""` for none), `Users` and `Tags` (texts), `Comment` (text); `Written` says when they were last set. Checked when set. |
| `Created` | string, datetime or empty | When the data was created, ISO-8601 with a UTC offset (`"2026-10-13T16:09:00+08:00"`); a datetime without a time zone, or a text without an offset, is taken in this computer's time zone. Empty: `save` fills in the time of the first save. A loaded file keeps its `Created`, and saving again keeps it. |

These properties are read-only; they are set by the methods and by `lbd.load`:

| Property | Type | Meaning |
|---|---|---|
| `Axes` | struct | `Axes.<name>` is a struct with fields `Name`, `Data` (column vector), `Unit`, `Label`. |
| `Values` | struct | `Values.<name>` is a struct with fields `Name`, `Data`, `Axes` (string row), `Unit`, `Label`, `Shape` (row vector), `Dtype` (LBD type name). |
| `Writer` | string | Program that wrote the file, e.g. `"matlab lbd 2.0.0"`. |
| `Id` | string | The measurement's identity (a UUID, made at the first save; see `save`). `d.newId()` makes a new one. |
| `ParentId` | string | The `Id` of the file this one was made from. |
| `LbdVersion` | string | Format version of the file. |
| `Path` | string | Where it was last loaded from or saved to. |

Access data with `d.Values.S21.Data` and `d.Axes.freq.Data`, or with [`d.get("S21")`](#get).

### `addAxis`

<!-- no-check -->
```matlab
d.addAxis(name, data, Unit="", Label=name, Elements=[])
```

Adds a 1-D axis.

| Argument | Meaning |
|---|---|
| `name` | Axis name ([naming rules](getting-started/concepts.md#names)). |
| `data` | A real numeric vector, row or column. It is stored as a column. May be `[]` when `Elements` is given: the positions are then 0, 1, 2 … |
| `Unit` | Unit string. Prefer plain SI units (`"Hz"`, not `"GHz"`). |
| `Label` | Display text. Defaults to `name`. |
| `Elements` | A text for each position (format 1.2), e.g. `["ground" "excited"]`: the viewer shows them instead of the numbers. |

**Returns** the axis struct. **Errors** with `lbd:invalid` if the name is invalid or already
used, or if `data` is not a real numeric vector.

### `addValue`

<!-- no-check -->
```matlab
d.addValue(name, data, axes, Unit="", Label=name, Dtype="auto", Shape=[], Elements=[])
```

Adds an N-D value.

| Argument | Meaning |
|---|---|
| `name` | Value name. |
| `data` | Numeric or logical array. A single number with no `axes` makes a scalar value. |
| `axes` | One axis name per dimension, as a string array (`["power" "freq"]`), a single name (`"freq"`), or comma-separated text (`"power,freq"`). Leave it out for a scalar. The axes must already exist. |
| `Unit` | Unit string. |
| `Label` | Display text. Defaults to `name`. |
| `Dtype` | `"auto"` keeps the class of `data`. Or force one of `"float64"`, `"float32"`, `"complex128"`, `"complex64"`, `"bool"`, `"int8"`…`"int64"`, `"uint8"`…`"uint64"`. |
| `Shape` | The size of one data point (format 3.0): `3` for a vector of 3, `[2 2]` for a matrix. Empty: one number. `data`'s dimensions are the value's axes first, then the data point's. |
| `Elements` | A data point's position texts: a string array for a vector (`["x" "y" "z"]`), a cell with one string array per dimension for a matrix (`{["I" "Q"], ["I" "Q"]}`; `[]` leaves a dimension numbered). |
| `PointLabels` | A name for each dimension of a data point (`["row" "column"]`; `""` leaves one unnamed): the viewer says "Covariance row". |
| `Categories` | What the value's numbers stand for: number k is `Categories(k+1)` (`["ground" "excited"]`: 0 ground, 1 excited). The data must be whole numbers `0 … n−1` (`NaN`: not measured); plots, read-outs and tables show the names. Format 1.4 / 2.2. |

- **Vectors:** a value with one axis accepts a row or a column vector and stores it as a column.
- **Matrices:** `size(data)` must equal the axis lengths in order. MATLAB drops trailing
  dimensions of length 1, and that is handled: a 5×1 value on axes `["a" "b"]` with `b` of
  length 1 is accepted.

**Returns** the value struct. **Errors** with `lbd:invalid` if:
- the name is invalid or used,
- the number of axes doesn't fit the data,
- an axis doesn't exist,
- a size doesn't match its axis length,
- the data isn't numeric or logical,
- `Dtype` is unknown,
- `Dtype` would drop the imaginary part of complex data.

```matlab
d.addValue("S21", s21, ["power" "freq"]);
d.addValue("trace", v, "t", Unit="V");
d.addValue("mask", v > 0.5, "t");                  % logical -> bool
d.addValue("raw", counts, "t", Dtype="float32");   % force a type
d.addValue("fit_Q", 12345.6);                      % scalar
d.addAxis("state", [], Elements=["ground" "excited"]);                  % positions 0, 1
d.addValue("bloch", zeros(numel(v), 3), "t", Shape=3, Elements=["x" "y" "z"]);   % a vector per point
```

A value's `Axes` are what was swept (`"t"`); its data point is described by `PointShape` (`3`),
`Elements` and `PointLabels`, and `Shape` is the data's size (`[numel(v) 3]`: the sweep, then
the data point). The file stores it the same way (format 3.0: only swept axes are axes); files
written by LBD 2.0, which stored each dimension as an axis (`bloch_dim1`, `role="point"`), are
read the same.

### `write`

Fills a value made with `addValue(name, [], axes, Dtype=...)` (every point `NaN`, or 0 with a
false `Measured` mask for integers and logicals): a point, a trace, a map, or several values at
once. Indices count from 1; a position can also be one of an axis's elements.

```matlab
d = lbd.Dataset("Power sweep");
d.addAxis("power", linspace(-60, 0, 7), Unit="dBm");
d.addAxis("freq", linspace(6.99e9, 7.01e9, 201), Unit="Hz");
d.addValue("S21", [], ["power" "freq"], Dtype="complex128");
d.addValue("n", [], "power", Dtype="int32");
for i = 1:3
    d.write(power=i, S21=ones(1, 201), n=10 * i);    % a trace, and n at power i
end
disp(d.Values.n.Measured')                            % 1 1 1 0 0 0 0
d.save("sweep.lbd");
```

`d.addAxis("time", [], Grows=true)` makes an axis whose points `write` adds
(`d.write(time=t, T=x)`). A name that isn't a valid MATLAB name goes as text:
`d.write("if", 3, "S21", z)`.

### Variable sweeps: `addGroup`

When the inner points depend on the outer one (B chosen per A), put the axes in an axis group
(format 2.0): only measured points are stored. See [Grid or group?](getting-started/concepts.md#grid-or-group).

```matlab
d = lbd.Dataset("Variable sweep");
d.addGroup("AB");                                  % its axes follow, outer to inner
d.addAxis("A", [], Group="AB", Unit="V");
d.addAxis("B", [], Group="AB", Unit="Hz");
d.addValue("f", [], ["A" "B"]);                    % one entry per (A, B) point
d.addValue("q", [], "A");                          % one per A
bs = {10, [10 20], [15 25 35]};
for a = 1:3
    d.write(A=a, B=bs{a}, f=100 * a + bs{a});      % coordinates, not indices
    d.write(A=a, q=1.5 * a);
end
disp(d.Axes.B.Data')       % 10 10 20 15 25 35: each (A, B) point's B
disp(d.Axes.B.Parent')     % 1 2 2 3 3 3: the A it belongs to (from 1)
disp(d.Values.f.Dims)      % {["A" "B"]}: stored as the (A, B) points
i = d.write(A=4);                                  % write returns the point's index ...
d.write(Parent=i, B=[5 6], f=[45 46]);             % ... to write under it without a lookup
m = d.toDense("f");                                % the full rectangle: gaps NaN
disp(size(m.Values.f.Data))                        % 4 7
r = d.rows("f", By="A");                           % {key, dataset; ...}
disp(r{3, 2}.Axes.B.Data')                         % 15 25 35
c = d.coords("f");                                 % each point's coordinates
disp([c.A c.B]')
d.save("variable.lbd");                            % format 2.0
```

- A group's axis takes a **coordinate**, outer axes first; the same coordinates are the same
  point. `Parent=` takes the index an earlier `write` returned (indices from 1; the file stores
  them from 0).
- A value lies on an outer part of a group (`"A"`, `["A" "B"]`, or the group's name), never on
  `"B"` alone.
- `d.toDense(name, Round=9)` or `RelTol=1e-9` / `AbsTol=` (the names MATLAB's own functions
  use; before 2.1 they were `RTol` / `ATol`, now an error naming the new one) merges coordinates
  that differ only by rounding (`write` warns about them); `Limit=Inf` lifts the size limit (1e8
  cells).
- `lbd.Writer` takes the same calls (`w.addGroup`, `w.addAxis(..., Group=)`, `w.write`).

### `save`

<!-- no-check -->
```matlab
path = d.save(path, Compression=false)
```

Writes the dataset and returns the path. It also sets `Writer` and `Path`, and `Created` if it
was empty (the time of this first save); a `Created` that is set is written unchanged.

It also sets the file's **id**: the measurement's identity, which LBD Viewer's Library uses to recognise
the same measurement in two places (a copy, a backup, a synced folder). It is made at the first
save (a UUID, from the time and random bits of the operating system: no setup, nothing to
coordinate between computers) and is read-only. Saving again to the same file keeps it;
saving to **another file** gives that file a new id, and the old one becomes its **parent
id** (a new measurement made from this one). A file copied by the file system keeps its id. `d.newId()` makes a loaded dataset a new
measurement on purpose.

| Argument | Meaning |
|---|---|
| `path` | File path. Use `.lbd`; other extensions give the warning `lbd:extension`. An existing file is replaced. |
| `Compression` | `true` gzip-compresses arrays of 1024 elements or more. This is lossless and transparent to all readers. |

The file is written under a temporary name and then renamed, so other programs never see a
half-written file. If writing fails, an existing file at `path` is left untouched.

**Saving back to a file that changed meanwhile keeps both.** When you save a loaded dataset back
to its file and another program (or LBD Viewer: a saved view, a label) changed that file since
it was loaded or last saved, `save` writes `name (2).lbd` (the next free number) instead, with
the warning `lbd:changed`, and returns that path; later saves of the dataset to the name go
there. Compare the two, then delete the one you don't need. A file whose time alone was touched
is not a change, and the dataset's own repeated saves never are.

**Errors** with `lbd:invalid` if:
- meta contains something that can't be stored,
- a value was loaded without its data,
- the data can't make a valid file (a fixed axis with NaN or Inf: an axis must be finite).
  Nothing is lost: everything is written as it is to `name.lbd.rescue`, the error names that
  file, and `s = lbd.recover("name.lbd.rescue")` reads it back as a struct, to fix and save.

A `Created` read from a file that isn't an ISO time is kept as it is (with the warning
`lbd:created` when the file is read).

### `get`

<!-- no-check -->
```matlab
item = d.get(name)
```

Returns the value struct called `name`, or else the axis struct with that name. **Errors**
with `lbd:notFound` if neither exists.

### `disp`

Typing `d` (or calling `disp(d)`) prints the title and one line per axis and value.

### `setStyle`: the style saved with the data

```matlab
d.setStyle("thesis.lbd.json");
d.save("sweep.lbd");
```

Saves the style of a [style file](styles/files-and-export.md) (`.lbd.json`, made on LBD Viewer's
Styles page or with Python's `lbd.plot`) **whole** in the data file: `StyleName` gets the style's
name (its `"name"`, else the file name without `.lbd.json`) and `StyleBase` every setting, the
file's settings over LBD's built-in defaults. The file then draws the same figure in LBD Viewer
and in Python on every computer, also where that style is missing or has other settings.
`Style` (this file's own changes) stays as it is and is drawn on top. `lbd.Writer` has
`w.setStyle(...)` too. Presets are kept by LBD Viewer and Python; MATLAB takes style files.

**Errors** with `lbd:notFound` if the file doesn't exist, and `lbd:invalid` if it isn't JSON or
not a JSON object. The settings themselves are checked when the file is drawn.

---

## `lbd.load`

<!-- no-check -->
```matlab
d = lbd.load(path)
d = lbd.load(path, Values=names)
```

Reads an `.lbd` file and returns an `lbd.Dataset`.

| Argument | Meaning |
|---|---|
| `path` | File to read. |
| `Values` | String array of the values whose data to read. Values not listed are still described (`Shape`, `Dtype`, `Axes`, `Unit`), but their `Data` is `[]`. Axes and meta are always read. |

**Errors**:
- `lbd:notFound` if the file doesn't exist, or `Values` names a missing value.
- `lbd:invalid` if the file isn't LBD or breaks the format rules.
- `lbd:version` if the file's major format version is newer than supported.

**Warnings**:
- `lbd:newerVersion` if the minor format version is newer.
- `lbd:metaKey` if a meta key isn't a valid field name: it is read under a field name of its own
  (`matlab.lang.makeValidName`, made unique when two keys would give one), and a save writes it
  back under its own key.
- `lbd:json` if the stored plot JSON is invalid.

```matlab
d = lbd.load("sweep.lbd");
d = lbd.load("sweep.lbd", Values="S21");
```

## `lbd.open`

<!-- no-check -->
```matlab
d = lbd.open(path)
d = lbd.open(path, Mode="r+")
```

Reads the file's structure and leaves the value data in the file: each value's `Data` is an
`lbd.OnDisk`. `size` and `class` need no reading; `Data(4, :)` reads row 4 only, `Data.read()`
everything. `d.close()` closes the file; what was read stays usable.

| Argument | Meaning |
|---|---|
| `path` | File to read. A file being written (`.lbd.writing`) opens as it was at that moment. |
| `Mode` | `"r"` (default): read only; `write` and `save` are refused. `"r+"`: `write` puts data into the file at points that exist, `d.save()` writes the title, description, metadata and saved view into it, `d.save(other)` copies it piece by piece. |

```matlab
d = lbd.open("sweep.lbd");
row = d.Values.S21.Data(4, :);
d.close();
```

See [Large files](getting-started/large-files.md).

## `lbd.info`

<!-- no-check -->
```matlab
d = lbd.info(path)
```

Reads everything except value data. It is fast, even for very large files.

```matlab
files = dir("data/**/*.lbd");
for k = 1:numel(files)
    i = lbd.info(fullfile(files(k).folder, files(k).name));
    fprintf("%s: %s\n", files(k).name, i.Title);
end
```

## Writing while measuring: replacing a file, recovering

`lbd.Writer` refuses a name that exists, as `fopen(path, "x")` would: `name.lbd`, or a
`name.lbd.writing` left by an earlier measurement. `Mode="w"` replaces them instead: a stopped
`.writing` file with its heartbeat `name.lbd.live` is removed when the new file is created (at
the first `write`); the finished `name.lbd` stays as it was until the new measurement finishes and
replaces it, so a crash or a kill before that leaves the old file whole. Even with `Mode="w"` a file that may be measured
now is refused (`lbd:held`), with a message saying so: its writer holds it on this computer, or
its heartbeat names another computer, or none ("… may be measured now on LAB-PC; it is never
replaced from here").

`lbd.recover(path)` makes a stopped `.writing` file into `name.lbd` and removes the `.writing`
file and its heartbeat. With `Keep=true` it makes a copy, `name (recovered).lbd`, and leaves
both as they are. It keeps them by itself, with the warning `lbd:elsewhere` saying why, when the
heartbeat names another computer, or none: the file may still be measured there (it was synced
here), and removing it would travel back through the sync. Only the computer that measured
removes it. LBD never judges this by the heartbeat file's time (a sync tool may deliver it late,
and clocks differ), so remove such a file by hand once you know its measurement stopped.

A program stopped while its Writer was finishing the file leaves it marked "open for writing",
which HDF5 refuses to read. `lbd.load` then says so (`lbd:stoppedWhileFinished`), and
`lbd.recover` clears that mark first (as HDF5's `h5clear -s` does; on a copy when the file is
kept), with the warning `lbd:repaired`: the data in it is recovered too. When the data still
can't be read after that, the mark is put back and `recover` says what happened.

**Repairing a finished file.** A program stopped while it changed a finished `name.lbd` in place
(a label, the saved view, `lbd.open(..., Mode="r+")`) leaves the same mark, and every reader
refuses the file (`lbd:marked`): "… was being changed when its program stopped, so HDF5 still
marks it as open for writing. Its data is most likely intact: lbd.recover(…) (or Repair in LBD
Viewer) repairs it." `lbd.recover("name.lbd")` copies it beside it, clears the mark on the copy,
checks that the copy reads and puts it in the file's place, forced to the disk. It refuses while
a program has the file open (`lbd:held`) and when the file changed meanwhile (`lbd:changed`;
nothing is replaced); with `Keep=true` the repaired copy is `name (repaired).lbd`. A file made by
`save` never has the mark.

**The finish, and `FinishOnCopy`.** What you give before the first `write` (title, description,
`Meta`, the saved view, labels) goes into the file at the start; the finish then only renames
it, and nothing at the finish can break the file. What you set after the first `write` is
written when the Writer finishes, outside SWMR: HDF5 has no journal, so a kill in that moment
(about 0.2 s) can leave the file unreadable. `lbd.Writer(path, FinishOnCopy=true)` does that step
on a copy (`name.lbd.finishing`), checked and forced to the disk before it becomes `name.lbd`, so
a kill at any moment leaves a readable file. It costs one copy of the file and the room for it
(refused, with the numbers, when the disk has too little; the `.writing` file keeps the
measurement).

<!-- no-check -->
```matlab
w = lbd.Writer("sweep.lbd", "Mode", "w");      % replace an earlier sweep.lbd (or Mode="w")
lbd.recover("sweep.lbd.writing", Keep=true);    % sweep (recovered).lbd; the .writing file stays
```

## Checking before measuring

`Meta`, `Plot`, `Style`, `StyleName` and `Created` are checked when they are set, so a mistake
(metadata that can't be stored, a saved view that isn't a JSON object, a `Created` that isn't a
date) shows at once, before the measurement starts. `d.check()` lists what a save would refuse
(a struct array with `Where`, `What`, `Fix`; empty when it would go through), and
`[~, report] = d.save(path, DryRun=true)` also checks the folder; neither writes anything.

```matlab
d = lbd.load("sweep.lbd");
problems = d.check();                            % empty: a save would go through
[~, report] = d.save("sweep.lbd", DryRun=true);  % nothing written
```

## Labels

A file can carry its labels: a star, a project, users, tags and a comment, as LBD Viewer's
Library shows them. They are stored in the file (format 1.3), so they go wherever the file goes.

```matlab
d = lbd.load("sweep.lbd");
d.Labels.Star = true;
d.Labels.Project = "Chip 3/Cooldown 7";          % a nested label: parts separated by /
d.addTags(["calibration" "first try"]);
d.save("sweep.lbd");
```

Each label is checked when it is set, so a mistake shows before measuring. The labels of an
existing file change without rewriting its data; tags and users are added (`Replace=true`
replaces them):

```matlab
lbd.setLabels("sweep.lbd", Tags="checked", Star=true);
lbd.removeLabels("sweep.lbd", Tags="checked");
L = lbd.labels("sweep.lbd");                      % read them
```

An `lbd.Writer` has `Labels` and `addTags` too: labels set before the first write are in the
file from the start, labels set while measuring are written when it finishes.

## `lbd.version`

```matlab
v = lbd.version()      % struct: package = "X.Y.Z" (the module), lbd_version = "3.0" (the newest format it writes)
```

---

## Errors and warnings

| Identifier | Kind | When |
|---|---|---|
| `lbd:invalid` | error | Invalid name, shape, type or meta; file is not LBD or breaks the rules. |
| `lbd:notFound` | error | File missing; no value/axis with that name. |
| `lbd:version` | error | File's major format version is newer than supported. |
| `lbd:newerVersion` | warning | File's minor format version is newer; some content may be ignored. |
| `lbd:extension` | warning | Saving to a name that doesn't end in `.lbd`. |
| `lbd:metaKey` | warning | A meta key from another language isn't a valid MATLAB field name: read under a field name of its own, saved back under its key. |
| `lbd:metaCollision` | error | Two `Meta` fields would be saved under one key. |
| `lbd:damaged` | error | The file is damaged or incomplete (cut short, overwritten in part); a copy or backup may be whole. |
| `lbd:hdf5Version` | error | The file uses a newer HDF5 format than this MATLAB's HDF5 reads; save it again with LBD from Python or Julia. |
| `lbd:marked` | error | A finished file still has HDF5's "open for writing" mark (its program stopped while it changed the file): `lbd.recover(path)` repairs it. |
| `lbd:changed` | error | `lbd.recover` refused a repair: the file changed meanwhile; nothing was replaced. |
| `lbd:stoppedWhileFinished` | error | A file being written was stopped while its writer finished it; `lbd.recover` repairs it. |
| `lbd:readOnly` | error | The file (or its folder) is read-only: `save` refuses before anything is written ("couldn't write sweep.lbd: it is read-only. Nothing was replaced."); also a change to a file opened with `Mode="r"`. |
| `lbd:noFolder` | error | The folder to save into doesn't exist: `save` and the Writer say so before anything is written ("couldn't write sweep.lbd: the folder … doesn't exist; make it first, or save elsewhere."). |
| `lbd:diskFull` | error | The disk is full: `save` and the Writer say how much is free and needed; `lbd.recover` says it needs room for a whole copy, before it starts. Nothing was replaced. |
| `lbd:held` | error | Another program has the file open, so it can't be replaced (Windows: `save` and the Writer's finish wait a moment first, then name the program); or a `.writing` file that may still be measured is refused. |
| `lbd:networkShare` | warning | The Writer's folder is on a network share (any system): measure into a local folder and copy it afterwards. |
| `lbd:changed` | warning | `save` kept both: the file changed since the dataset was loaded, so it was saved as `name (2).lbd`. |
| `lbd:elsewhere` | warning | `lbd.recover` kept the `.writing` file: its heartbeat names another computer, or none. |
| `lbd:repaired` | warning | `lbd.recover` cleared a file's "open for writing" mark to read it. |
| `lbd:json` | warning | Stored plot/style JSON can't be parsed; it is ignored. |

```matlab
file = "sweep.lbd";
try
    d = lbd.load(file);
catch err
    if err.identifier == "lbd:version"
        disp("This file needs a newer LBD module.");
    else
        rethrow(err);
    end
end
```

## Type conversion

### Values

| MATLAB class | Stored as | Read back as |
|---|---|---|
| `double` / `single` | float64 / float32 | same |
| complex `double` / `single` | complex128 / complex64 | complex, even if every imaginary part is 0 |
| `int8` … `uint64` | same | same |
| `logical` | bool | `logical` |

Arrays from Python and Julia arrive in the same logical shape (see
[dimension order](getting-started/concepts.md#dimension-order-is-the-same-in-every-language)). 1-D data always
arrives as a column vector.

### Meta values

| You put in `Meta` | Stored as | Read back as |
|---|---|---|
| string, char row | UTF-8 text | string |
| string array, cellstr (1-D) | text array | string row |
| `double`, `single`, integers | same class | same class |
| `logical` | int64 0/1 | `int64` |
| complex numbers | complex | complex |
| vectors | 1-D array | column vector |
| matrices, N-D arrays | array (logical order kept) | same size |
| `datetime` | ISO-8601 text | string |
| nested struct | sub-group | struct |
| `[]`, struct arrays, cells, objects | refused when set | — |

**Metadata that can't be stored is refused when it is set** (`d.Meta.x = {1, "a"}`, a cell, errors with
`lbd:invalid` at once). Every change to `Meta`, also to one field, is checked, so nothing gets
in by hand; `d.check()` lists what a save would refuse.

**One entry holds at most 64 KB** (about 8 000 numbers; [spec §1.4](format.md#14-meta-meta)): a
larger one is refused when it is set, with "metadata 'big_array' is 800 KB; metadata holds at
most 64 KB: store it as a value". Store a long array as a value (`addValue`); a value has no
such limit. A file an older LBD wrote with such an entry is read whole, and a save keeps the
entry as it was while you don't change it.

**Saving a loaded file again keeps its metadata as stored**: each key (also one that isn't a
MATLAB name), and the shape of an entry whose class and size you didn't change (a list of one
number stays a list, a 1-by-3 matrix stays a matrix). What LBD doesn't read (`/extra`, other
groups, unknown attributes) is written back as it was.

**Integers from other languages:** Python and Julia write whole numbers as 64-bit integers, so
`averages = 4` written in Python is `int64(4)` in MATLAB. Arithmetic with `double` then gives
`int64` results; convert with `double(d.Meta.averages)` when you need a double.

**Plot, Style and StyleBase** are read back as structs, through `jsondecode`. Lists of text become cell
arrays; use `string(d.Plot.values)` to get a string array. Keys that aren't MATLAB names are
renamed in the struct (`"S21.db"` is `d.Style.quantities.S21_db`, `"xtick.major.pad"` is
`xtick_major_pad`), and a one-item list can show as a single value. The file still gets them
back exactly: LBD keeps the saved view's JSON text as it was read, writes it back unchanged when
you didn't change it, and when you did, changes only what you changed (keys keep their written
names, lists stay lists, settings this LBD doesn't know are kept).

## Recipes

### Add metadata to an existing file

```matlab
d = lbd.load("sweep.lbd");
d.Meta.note = "checked 2026-10-14";
d.save("sweep.lbd");
```

### Save the default plot and style

```matlab
d.Plot = struct("kind", "curve", "values", {{"trace"}}, "y_label", "Signal");
d.setStyle("thesis.lbd.json");                % the style, saved whole with the data
d.Style = struct("figure", struct("height_mm", 70));   % this file's own changes on top
d.save("run.lbd");
```

Note the double braces in `{{"trace"}}`: `struct` needs them to store a cell array in a field.

### Loop over measurements

```matlab
for k = 1:numel(T)
    d = lbd.Dataset(sprintf("Sweep at %g mK", T(k)));
    d.addAxis("freq", f, Unit="Hz", Label="Frequency");
    d.addValue("S21", measure(T(k)), "freq");
    d.Meta.T_mK = T(k);
    d.save(sprintf("out/sweep_%03d.lbd", k), Compression=true);
end
```
