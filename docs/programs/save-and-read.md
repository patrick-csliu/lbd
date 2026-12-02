# Save and read a file

Build a measurement in your program, save it as an `.lbd` file, and read it back. Pick your
language in any tab: the tabs on every page switch together. What a file holds and why is in
[Concepts](../getting-started/concepts.md); every call and argument is in the Reference of your
language.

LBD has rules that keep your data safe while you do this: a save never leaves half a file, never
replaces a version another program wrote meanwhile, and never loses data, and measured data
changes only when you ask for it with `overwrite=True`. All of them, and every way a program reads
and writes a file, are in [Reading, writing and keeping data safe](reading-writing-safely.md).

## Quick example

=== "Python"

    ```python
    import numpy as np
    import lbd

    freq = np.linspace(4e9, 8e9, 401)
    voltage = np.linspace(-1, 1, 11)
    signal = np.exp(1j * np.outer(voltage, freq) * 1e-9)   # shape (11, 401) = (voltage, freq)

    d = lbd.Dataset(title="Voltage sweep")
    d.add_axis("voltage", voltage, unit="V", label="Voltage")
    d.add_axis("freq", freq, unit="Hz", label="Frequency")
    d.add_value("signal", signal, axes=["voltage", "freq"])
    d.meta["operator"] = "Ana"
    d.meta["instrument"] = {"bandwidth_Hz": 1000.0, "averages": 4}
    d.save("signal.lbd")

    d = lbd.load("signal.lbd")
    print(d["signal"].data.shape)                # (11, 401)
    print(d["signal"].axes)                      # ['voltage', 'freq']
    print(d.meta["instrument"]["averages"])      # 4
    ```

=== "MATLAB"

    ```matlab
    freq = linspace(4e9, 8e9, 401);
    voltage = linspace(-1, 1, 11);
    signal = exp(1i * (voltage' * freq) * 1e-9);        % 11 x 401 = (voltage, freq)

    d = lbd.Dataset("Voltage sweep");
    d.addAxis("voltage", voltage, Unit="V", Label="Voltage");
    d.addAxis("freq", freq, Unit="Hz", Label="Frequency");
    d.addValue("signal", signal, ["voltage" "freq"]);
    d.Meta.operator = "Ana";
    d.Meta.instrument = struct("bandwidth_Hz", 1000, "averages", 4);
    d.save("signal.lbd");

    d = lbd.load("signal.lbd");
    disp(size(d.Values.signal.Data))             % 11 401
    disp(d.Values.signal.Axes)                   % "voltage"    "freq"
    disp(d.Meta.instrument.averages)             % 4
    ```

    `lbd.Dataset` is a handle object: its methods change it in place (no `d = d.addAxis(...)`).

=== "Julia"

    ```julia
    using LBD

    freq = collect(range(4e9, 8e9, 401))
    voltage = collect(range(-1.0, 1, 11))
    signal = exp.(1im .* (voltage * freq') .* 1e-9)    # size (11, 401) = (voltage, freq)

    d = Dataset("Voltage sweep")
    add_axis!(d, "voltage", voltage; unit="V", label="Voltage")
    add_axis!(d, "freq", freq; unit="Hz", label="Frequency")
    add_value!(d, "signal", signal, ["voltage", "freq"])
    d.meta["operator"] = "Ana"
    d.meta["instrument"] = Dict("bandwidth_Hz" => 1000.0, "averages" => 4)
    LBD.save("signal.lbd", d)

    d = LBD.load("signal.lbd")
    println(size(d["signal"].data))              # (11, 401)
    println(d["signal"].axes)                    # ["voltage", "freq"]
    println(d.meta["instrument"]["averages"])    # 4
    ```

    The file functions are called with the module's name (`LBD.save`, `LBD.load`, `LBD.info`,
    `LBD.open`), so they don't clash with other packages.

## Saving once, or writing while measuring

There are two ways to get a measurement into a file:

- **Save once**: your program builds the dataset in memory and calls `save` at the end. This page
  is about this way.
- **Write while measuring**: a *Writer* puts each point into the file as it is measured. While
  it measures, the file is `name.lbd.writing`, which LBD Viewer shows as it grows; when the
  measurement finishes, it becomes `name.lbd`. If the program stops before that, the `.writing`
  file keeps what was measured, and `recover` makes it into a finished file.

```
measuring:   sweep.lbd.writing   (+ sweep.lbd.live, how far it is)
finished:    sweep.lbd
```

Use the Writer when a crash would cost hours, or when you want to watch the data come in: how,
and every rule, in [Writing while measuring](../getting-started/writing-while-measuring.md).

## Building a dataset

A dataset is the content of one file in memory. Add the *axes* first, then the *values* measured
on them.

=== "Python"

    ```python
    import numpy as np
    import lbd

    t = np.linspace(0, 1e-6, 201)
    v = np.sin(2e7 * t)

    d = lbd.Dataset(title="Step response", description="Input 0.3 V")
    d.add_axis("t", t, unit="s", label="Time")
    d.add_value("trace", v, axes="t", unit="V")
    d.add_value("mask", v > 0.5, axes="t")                         # stored as bool
    d.add_value("raw", np.arange(201), axes="t", dtype="float32")  # force a type
    d.add_value("fit", 12345.6)                                    # scalar, no axes
    print(d)                                                       # one line per axis and value
    print(d["trace"].unit, "trace" in d)                           # V True
    ```

    `d["trace"]` is the value (or else the axis) with that name.

=== "MATLAB"

    ```matlab
    t = linspace(0, 1e-6, 201);
    v = sin(2e7 * t);

    d = lbd.Dataset("Step response", "Input 0.3 V");
    d.addAxis("t", t, Unit="s", Label="Time");
    d.addValue("trace", v, "t", Unit="V");
    d.addValue("mask", v > 0.5, "t");                    % logical: stored as bool
    d.addValue("raw", 1:201, "t", Dtype="float32");      % force a type
    d.addValue("fit", 12345.6);                          % scalar, no axes
    disp(d)                                              % one line per axis and value
    disp(d.get("trace").Unit)                            % V
    ```

    Data is in `d.Values.trace.Data` and `d.Axes.t.Data`; `d.get("trace")` gives the value (or
    else the axis) with that name. A value on one axis takes a row or a column vector and stores
    it as a column; MATLAB's dropped trailing dimensions of length 1 are handled.

=== "Julia"

    ```julia
    using LBD

    t = collect(range(0, 1e-6, 201))
    v = sin.(2e7 .* t)

    d = Dataset("Step response"; description="Input 0.3 V")
    add_axis!(d, "t", t; unit="s", label="Time")
    add_value!(d, "trace", v, "t"; unit="V")
    add_value!(d, "mask", v .> 0.5, "t")                 # Bool
    add_value!(d, "raw", collect(1:201), "t"; dtype=Float32)   # force a type
    add_value!(d, "fit", 12345.6)                        # scalar, no axes
    display(d)                                           # one line per axis and value
    println(d["trace"].unit, " ", haskey(d, "trace"))    # V true
    ```

    `d["trace"]` is the value (or else the axis) with that name. Ranges are `collect`ed.

- *Axes* are 1-D and real. Give the unit in plain SI ([Units](../getting-started/concepts.md#units)).
- *Values* name one axis per dimension, in the order of the array's dimensions: a list, one name,
  or `"voltage,freq"`. Each dimension's size must match its axis.
- *Names* follow the [naming rules](../getting-started/concepts.md#names), and an axis and a
  value can't share a name.
- A value keeps the type of its data unless you force one; the types are in
  [Data types](data-types.md).

### Elements and data points

An axis can name its positions (*elements*), and a value's data point can be a vector or a matrix
(its *shape*), or stand for names (*categories*). What they mean is in
[Concepts](../getting-started/concepts.md#what-a-file-contains).

=== "Python"

    ```python
    import numpy as np
    import lbd

    times = np.linspace(0, 2, 21)
    d = lbd.Dataset(title="States and vectors")
    d.add_axis("state", elements=["A", "B"])                       # numbered 0, 1 by itself
    d.add_axis("time", times, unit="s", label="Time")
    d.add_value("P", np.zeros((2, 21)), axes=["state", "time"])

    pos = np.stack([np.sin(times), np.zeros(21), np.cos(times)], axis=1)   # (21, 3): time first
    d.add_value("pos", pos, axes="time", shape=(3,), elements=["x", "y", "z"])
    d.add_value("cov", np.zeros((21, 2, 2)), axes="time", shape=(2, 2),
                elements=[["a", "b"], ["a", "b"]], point_labels=["row", "column"])
    d.add_value("level", np.arange(21) % 2, axes="time", categories=["low", "high"])   # 0 low, 1 high

    print(d.axes["state"].elements)          # ['A', 'B']
    print(d.values["pos"].axes)              # ['time']: what was swept
    print(d.values["pos"].point_shape)       # (3,): one data point
    print(d.values["pos"].data.shape)        # (21, 3): the sweep, then the data point
    print(d.values["cov"].data[4])           # the 2 × 2 matrix at the 5th time
    d.write(time=4, cov=[[1, 0.1], [0.1, 2]])  # a data point is written whole
    ```

    `np.array([u, v, w])` (3 × N) needs `.T` to put the axis first, and LBD says so.

=== "MATLAB"

    ```matlab
    times = linspace(0, 2, 21);
    d = lbd.Dataset("States and vectors");
    d.addAxis("state", [], Elements=["A" "B"]);                    % numbered 0, 1
    d.addAxis("time", times, Unit="s", Label="Time");
    d.addValue("P", zeros(2, 21), ["state" "time"]);

    pos = [sin(times') zeros(21, 1) cos(times')];                   % 21 x 3: time first
    d.addValue("pos", pos, "time", Shape=3, Elements=["x" "y" "z"]);
    d.addValue("cov", zeros(21, 2, 2), "time", Shape=[2 2], Elements={["a" "b"], ["a" "b"]}, ...
        PointLabels=["row" "column"]);
    d.addValue("level", mod(0:20, 2), "time", Categories=["low" "high"]);   % 0 low, 1 high

    disp(d.Axes.state.Elements)       % "A"    "B"
    disp(d.Values.pos.Axes)           % "time": what was swept
    disp(d.Values.pos.PointShape)     % 3: one data point
    disp(d.Values.pos.Shape)          % 21 3: the sweep, then the data point
    ```

=== "Julia"

    ```julia
    using LBD

    times = collect(range(0.0, 2, 21))
    d = Dataset("States and vectors")
    add_axis!(d, "state"; elements=["A", "B"])                     # numbered 0, 1
    add_axis!(d, "time", times; unit="s", label="Time")
    add_value!(d, "P", zeros(2, 21), ["state", "time"])

    pos = hcat(sin.(times), zeros(21), cos.(times))                 # 21 × 3: time first
    add_value!(d, "pos", pos, "time"; shape=(3,), elements=["x", "y", "z"])
    add_value!(d, "cov", zeros(21, 2, 2), "time"; shape=(2, 2), elements=[["a", "b"], ["a", "b"]],
               point_labels=["row", "column"])
    add_value!(d, "level", collect(0:20) .% 2, "time"; categories=["low", "high"])   # 0 low, 1 high

    println(d.axes["state"].elements)    # ["A", "B"]
    println(d["pos"].axes)               # ["time"]: what was swept
    println(d["pos"].point_shape)        # (3,): one data point
    println(d["pos"].shape)              # (21, 3): the sweep, then the data point
    ```

- `elements` on an axis: one text per position, in order (repeats allowed). Give the coordinates
  too if they mean something (an axis `device` at `[1, 2, 5]` with elements).
- `shape`: the shape of one data point. The data's dimensions are the value's axes *first*, then
  the data point's. Data with more dimensions than axes needs `shape`: LBD doesn't guess.
- `elements` on a value names a data point's positions: one list for a vector, one list per
  dimension for a matrix (`None`, `[]` or `nothing` leaves a dimension numbered). `point_labels` names its
  dimensions; plots then say "Covariance row".
- `categories`: number k stands for the k-th name (from 0). The data must be whole numbers
  `0 … n−1` (`NaN`: not measured). Plots name the ticks (curves' vertical axis, a map's colour
  bar); read-outs and CSV comments name the numbers. A reader before format 1.4 (2.2 with an axis
  group) shows the numbers.
- Files written by LBD 2.0, which stored each dimension of a data point as a small axis
  (`pos_dim1`, `role="point"`), are read the same way. The viewer draws a vector as one curve per
  element.

### Filling values piece by piece

A value can be made before its data is measured, and filled point by point, trace by trace:

=== "Python"

    ```python
    import numpy as np
    import lbd

    d = lbd.Dataset(title="Voltage sweep")
    d.add_axis("voltage", np.linspace(-1, 1, 7), unit="V")
    d.add_axis("freq", np.linspace(4e9, 8e9, 201), unit="Hz")
    d.add_value("signal", axes=["voltage", "freq"], dtype="complex128")   # every point NaN: not measured yet
    d.add_value("n", axes="voltage", dtype="int32")                       # integers: a `measured` mask
    for i in range(3):
        d.write(voltage=i, signal=np.ones(201), n=10 * i)                 # a trace, and n at voltage i
    print(d.values["n"].measured)            # [ True  True  True False False False False]
    d.save("partial.lbd")                    # /measured/n records the points never measured
    ```

=== "MATLAB"

    ```matlab
    d = lbd.Dataset("Voltage sweep");
    d.addAxis("voltage", linspace(-1, 1, 7), Unit="V");
    d.addAxis("freq", linspace(4e9, 8e9, 201), Unit="Hz");
    d.addValue("signal", [], ["voltage" "freq"], Dtype="complex128");   % every point NaN
    d.addValue("n", [], "voltage", Dtype="int32");                      % integers: a Measured mask
    for i = 1:3
        d.write(voltage=i, signal=ones(1, 201), n=10 * i);   % a trace, and n at voltage i
    end
    disp(d.Values.n.Measured')                                % 1 1 1 0 0 0 0
    d.save("partial.lbd");
    ```

=== "Julia"

    ```julia
    using LBD

    d = Dataset("Voltage sweep")
    add_axis!(d, "voltage", collect(range(-1.0, 1, 7)); unit="V")
    add_axis!(d, "freq", collect(range(4e9, 8e9, 201)); unit="Hz")
    add_value!(d, "signal"; axes=["voltage", "freq"], dtype=ComplexF64)   # every point NaN
    add_value!(d, "n"; axes="voltage", dtype=Int32)                      # integers: a measured mask
    for i in 1:3
        write!(d; voltage=i, signal=ones(201), n=10i)        # a trace, and n at voltage i
    end
    println(d["n"].measured)                                 # Bool[1, 1, 1, 0, 0, 0, 0]
    LBD.save("partial.lbd", d)
    ```

What `write` takes (an index or an element per fixed axis, the data of the axes not given, a
growing axis) is in [Writing while measuring](../getting-started/writing-while-measuring.md#what-write-takes):
the Writer takes the same calls, to write the file *while* measuring.

### Variable sweeps (axis groups)

When the inner points depend on the outer one, put the axes in an
[axis group](../getting-started/concepts.md#variable-sweeps-axis-groups): only the measured
points are stored. Read [Grid or group?](../getting-started/concepts.md#grid-or-group) first: a
grid is simpler whenever it fits.

=== "Python"

    ```python
    import lbd

    d = lbd.Dataset(title="Variable sweep")
    d.add_group("AB")                          # a group; its axes follow, outer to inner
    d.add_axis("A", group="AB", unit="V")
    d.add_axis("B", group="AB", unit="Hz")
    d.add_axis("C", [0.1, 0.2, 0.3])           # a fixed axis, as always
    d.add_value("f", axes=["A", "B"])          # one entry per (A, B) point
    d.add_value("q", axes="A")                 # one per A
    d.add_value("h", axes=["A", "B", "C"])     # per (A, B) point × C
    for a, bs in [(1, [10]), (2, [10, 20]), (3, [15, 25, 35])]:   # B chosen per A
        d.write(A=a, B=bs, f=[100 * a + b for b in bs])          # coordinates, not indices
        d.write(A=a, q=1.5 * a)
    i = d.write(A=4)                           # write returns the point's index …
    d.write(parent=i, B=[5, 6], f=[45, 46], h=[[1, 2, 3], [4, 5, 6]])   # … to write under it
    print(d.axes["B"].data)          # [10 10 20 15 25 35  5  6]: each (A, B) point's B
    print(d.axes["B"].parent)        # [0 1 1 2 2 2 3 3]: the A it belongs to (from 0)
    print(d.values["h"].dims)        # [('A', 'B'), ('C',)]: the points × C
    d.save("variable.lbd")           # format 2.0
    ```

=== "MATLAB"

    ```matlab
    d = lbd.Dataset("Variable sweep");
    d.addGroup("AB");                                  % its axes follow, outer to inner
    d.addAxis("A", [], Group="AB", Unit="V");
    d.addAxis("B", [], Group="AB", Unit="Hz");
    d.addAxis("C", [0.1 0.2 0.3]);                     % a fixed axis, as always
    d.addValue("f", [], ["A" "B"]);                    % one entry per (A, B) point
    d.addValue("q", [], "A");                          % one per A
    d.addValue("h", [], ["A" "B" "C"]);                % per (A, B) point x C
    bs = {10, [10 20], [15 25 35]};                    % B chosen per A
    for a = 1:3
        d.write(A=a, B=bs{a}, f=100 * a + bs{a});      % coordinates, not indices
        d.write(A=a, q=1.5 * a);
    end
    i = d.write(A=4);                                  % write returns the point's index ...
    d.write(Parent=i, B=[5 6], f=[45 46], h=[1 2 3; 4 5 6]);   % ... to write under it
    disp(d.Axes.B.Data')       % 10 10 20 15 25 35 5 6: each (A, B) point's B
    disp(d.Axes.B.Parent')     % 1 2 2 3 3 3 4 4: the A it belongs to (from 1)
    d.save("variable.lbd");                            % format 2.0
    ```

=== "Julia"

    ```julia
    using LBD

    d = Dataset("Variable sweep")
    add_group!(d, "AB")                                 # its axes follow, outer to inner
    add_axis!(d, "A"; group="AB", unit="V")
    add_axis!(d, "B"; group="AB", unit="Hz")
    add_axis!(d, "C", [0.1, 0.2, 0.3])                  # a fixed axis, as always
    add_value!(d, "f"; axes=["A", "B"])                 # one entry per (A, B) point
    add_value!(d, "q"; axes="A")                        # one per A
    add_value!(d, "h"; axes=["A", "B", "C"])            # per (A, B) point × C
    for (a, bs) in (1 => [10], 2 => [10, 20], 3 => [15, 25, 35])   # B chosen per A
        write!(d; A=a, B=bs, f=100a .+ bs)              # coordinates, not indices
        write!(d; A=a, q=1.5a)
    end
    i = write!(d; A=4)                                  # write! returns the point's index …
    write!(d; parent=i, B=[5, 6], f=[45.0, 46.0], h=[1 2 3; 4 5 6])   # … to write under it
    println(d.axes["B"].data)      # [10, 10, 20, 15, 25, 35, 5, 6]: each (A, B) point's B
    println(d.axes["B"].parent)    # [1, 2, 2, 3, 3, 3, 4, 4]: the A it belongs to (from 1)
    LBD.save("variable.lbd", d)                         # format 2.0
    ```

- A group's axis takes a *coordinate* (not an index), outer axes first; the same coordinates are
  the same point, found or added. An array writes several points. A fixed axis still takes an
  index.
- `write` returns the index of the point it wrote; give it as `parent` to write under that point
  without a lookup (exact, even when coordinates are computed). Indices count as the language
  does; the file stores them from 0.
- A value lies on an outer part of a group: `A`, `A, B` or the whole group (its name), never `B`
  alone (a B means something only under its A).

Reading such a value back, three ways:

=== "Python"

    ```python
    import lbd

    d = lbd.load("variable.lbd")
    m = d.to_dense("f")                    # the full rectangle: an lbd.Dataset with fixed axes
    print(m.axes["B"].data)                # [ 5  6 10 15 20 25 35]: the distinct B
    print(m.values["f"].data.shape)        # (4, 7): NaN where nothing was measured
    for a, row in d.rows("f", by="A"):     # row by row: each row an lbd.Dataset
        print(a, row.axes["B"].data, row.values["f"].data)
    c = d.coords("f")                      # each point's coordinates
    print(c["A"], c["B"])                  # [1 2 2 3 3 3 4 4] [10 10 20 15 25 35  5  6]
    ```

    The same three are methods of the value too (`d.values["f"].to_dense()`).

=== "MATLAB"

    ```matlab
    d = lbd.load("variable.lbd");
    m = d.toDense("f");                    % the full rectangle: gaps NaN
    disp(size(m.Values.f.Data))            % 4 7
    r = d.rows("f", By="A");               % {key, dataset; ...}
    disp(r{3, 2}.Axes.B.Data')             % 15 25 35
    c = d.coords("f");                     % each point's coordinates
    disp([c.A c.B]')
    ```

=== "Julia"

    ```julia
    using LBD

    d = LBD.load("variable.lbd")
    m = to_dense(d, "f")                   # the full rectangle: gaps NaN
    println(size(m["f"].data))             # (4, 7)
    for (a, row) in rows(d, "f"; by="A")   # key => dataset
        println(a, " ", row.axes["B"].data)
    end
    c = coords(d, "f")                     # each point's coordinates
    println(c["A"], " ", c["B"])
    ```

- `to_dense` places the measured points in a rectangle: each axis's ticks are the sorted distinct
  coordinates, gaps are `NaN` (0 / false with `measured` for integers and booleans). It doesn't
  interpolate, and it is a copy, refused above 10⁸ cells unless you lift the limit. Saving the
  result writes an ordinary format 1.2 file.
- `rows(by=…)` gives one row per point of `by`'s level, the key being the coordinate (or the
  coordinates down to `by`). Rows of a group of three keep the rest as a group.
- `coords` gives one array per axis, along its dimension: what a scatter plot, a table or a fit
  needs. Underneath it follows `parent`: `A.data[B.parent]` is each (A, B) point's A.
- *Near-equal coordinates.* Coordinates are compared exactly, so `A=0.1 + 0.2` and `A=0.3` are
  two points. `write` warns when a new point differs from one already there only by rounding;
  round the coordinate or write with `parent`. For a file that has such points, `to_dense` with
  `round=9` or `rtol=1e-9` (as `isclose`; MATLAB `Round=`, `RelTol=`) merges them; merging two
  measured points into one cell is refused, so no result is ever dropped.

### Metadata

`meta` holds everything else about the measurement. Nested groups become groups in the file.

=== "Python"

    ```python
    import lbd

    d = lbd.Dataset(title="Voltage sweep")
    d.meta["operator"] = "Ana"
    d.meta["instrument"] = {"bandwidth_Hz": 1000.0, "averages": 4}
    d.meta["note"] = "after a restart"
    ```

=== "MATLAB"

    ```matlab
    d = lbd.Dataset("Voltage sweep");
    d.Meta.operator = "Ana";
    d.Meta.instrument = struct("bandwidth_Hz", 1000, "averages", 4);
    d.Meta.note = "after a restart";
    ```

=== "Julia"

    ```julia
    using LBD

    d = Dataset("Voltage sweep")
    d.meta["operator"] = "Ana"
    d.meta["instrument"] = Dict("bandwidth_Hz" => 1000.0, "averages" => 4)
    d.meta["note"] = "after a restart"
    ```

What can't be stored is refused when it is set, and one entry holds at most 64 KB: see
[Metadata](../getting-started/concepts.md#metadata). The types each language stores are in
[Data types](data-types.md#metadata).

## Saving

`save` writes the file and returns its path; it also sets the dataset's writer and path.

=== "Python"

    ```python
    import numpy as np
    import lbd

    d = lbd.Dataset(title="Step response", created="2026-10-13T16:09:00+08:00")
    d.add_axis("t", np.linspace(0, 1, 2048), unit="s")
    d.add_value("trace", np.zeros(2048), axes="t")
    path = d.save("step.lbd", compression="gzip")   # arrays of 1024 elements or more
    print(path, d.id, d.created)
    ```

=== "MATLAB"

    ```matlab
    d = lbd.Dataset("Step response", Created="2026-10-13T16:09:00+08:00");
    d.addAxis("t", linspace(0, 1, 2048), Unit="s");
    d.addValue("trace", zeros(1, 2048), "t");
    path = d.save("step.lbd", Compression=true);    % arrays of 1024 elements or more
    disp(d.Id)
    ```

=== "Julia"

    ```julia
    using LBD

    d = Dataset("Step response"; created="2026-10-13T16:09:00+08:00")
    add_axis!(d, "t", collect(range(0.0, 1, 2048)); unit="s")
    add_value!(d, "trace", zeros(2048), "t")
    path = LBD.save("step.lbd", d; compression=true)   # arrays of 1024 elements or more
    println(path, " ", d.id)
    ```

- *Created* is when the data was created (the date LBD Viewer's Library sorts and filters by).
  Give it when you know it, as a date and time or ISO-8601 text; a time without an offset is
  taken in this computer's time zone. Not given: the first save fills in the time of that save. A
  loaded file keeps its created time, and saving it again keeps it: only a new value changes it.
  A created time in a file that isn't a date and time is kept as that text (with a warning when
  it is read).
- The first save gives the file its [id](../getting-started/concepts.md#the-id).
- *Saving over an existing file keeps its measured data.* A save may change the title,
  description, metadata, saved view and labels of an existing file, add values, and add points to
  an axis written one position at a time. If it would change measured data (a number, an axis,
  a unit, a value removed), it is refused, saying what would change; save to a new name, or give
  `overwrite=True` (MATLAB `Overwrite=true`, Julia `overwrite=true`) to replace the data on
  purpose: the file then notes the edit. The rules, with examples, are in [Reading, writing and
  keeping data safe](reading-writing-safely.md#changing-measured-data-on-purpose).
- *A file changed since it was loaded is never replaced.* When another program or
  LBD Viewer changed the file a dataset was loaded from (or last saved to), a save back to it
  keeps both: the dataset is saved as `name (2).lbd` (the next free number), with a warning
  (*"signal.lbd changed since it was loaded (by another program, or LBD Viewer), so this was saved
  as signal (2).lbd. Both are kept; compare them, then delete the one you don't need."*), and
  `save` returns that path; later saves to the name go there. "Changed" is its size, or its time
  and its content: a program that only touched its time changed nothing, and the dataset's own
  saves are no change.
- The file is written under a temporary name, forced to the disk and renamed at the end, so the
  viewer or another program never sees a half-written file, a failed save leaves the old file
  untouched, and a crash or a power cut leaves the old file or the new one. A file another
  program keeps open (Windows) is waited for 3 s, then the error names that program; a read-only
  file or folder is said at once.
- Compression is lossless, and every language reads it transparently.
- *What LBD doesn't know is kept.* A file read and saved again (to the same file or another, also
  one opened with `open(..., mode="r+")`) keeps its `/extra`, groups and datasets other programs
  put in it, attributes LBD doesn't use, and every saved-view setting. They are copied from the
  file the dataset was read from; if that file is gone or changed by then, the save says what it
  left out.
- Use the `.lbd` extension: another one gives a warning. A `.writing` name is refused (only a
  Writer writes one). A dataset read with only some values (`values=`) can't be saved until it is
  read whole.

### If a save goes wrong

A save never loses the measurement:

- *Settings are checked when they are set*: metadata that can't be stored, a saved view with an
  unknown setting, a created time that isn't a date each raise at once, before the measurement
  starts.
- *A setting that still can't be stored* (changed by hand afterwards) is left out: everything
  else is saved, a warning names it, and its text is kept in the file's `/extra/not_saved`.
- *Data that can't make a valid file* (a value whose data no longer fits its axes, a fixed axis
  with `NaN` or `Inf`) is written as it is to `name.lbd.rescue`, and the error names that file.
  `recover("name.lbd.rescue")` reads it back (a dict, a struct or a `Dict`: title, metadata,
  axes, values, the error), to fix and save.
- A missing folder (*"couldn't write signal.lbd: the folder … doesn't exist; make it first, or
  save elsewhere."*), a full disk or a folder that can't be written raises an error saying so;
  the old file is untouched.

Before a long measurement, `check` lists what a save would refuse or leave out, and a dry run
also checks the folder and the room on the disk; neither writes anything:

=== "Python"

    ```python
    import lbd

    d = lbd.load("signal.lbd")
    for problem in d.check():
        print(problem)                  # where: what (how to fix it)
    report = d.save("signal.lbd", dry_run=True)
    print(report.problems)              # [] when the save would go through
    print(report.left_out)              # a real save: the settings it left out
    ```

=== "MATLAB"

    ```matlab
    d = lbd.load("signal.lbd");
    problems = d.check();                             % struct array Where, What, Fix; empty: fine
    [~, report] = d.save("signal.lbd", DryRun=true);  % nothing written
    disp(isempty(report.Problems))
    ```

    MATLAB checks every change to `Meta`, also to one field, so nothing that can't be stored
    gets in by hand.

=== "Julia"

    ```julia
    using LBD

    d = LBD.load("signal.lbd")
    println(isempty(LBD.check(d)))                    # true: a save would go through
    println(LBD.save("signal.lbd", d; dry_run=true).problems)   # nothing written
    ```

    `LBD.save(path, d; report=true)` returns `(path, left_out, problems)`.

## Reading

=== "Python"

    ```python
    from pathlib import Path
    import lbd

    d = lbd.load("signal.lbd")                       # everything
    d = lbd.load("signal.lbd", values=["signal"])    # only these values' data
    i = lbd.info("signal.lbd")                       # everything except value data: fast
    for p in sorted(Path(".").glob("*.lbd")):        # list many files
        i = lbd.info(p)
        print(p.name, i.title, {n: v.shape for n, v in i.values.items()})
    ```

=== "MATLAB"

    ```matlab
    d = lbd.load("signal.lbd");                      % everything
    d = lbd.load("signal.lbd", Values="signal");     % only these values' data
    i = lbd.info("signal.lbd");                      % everything except value data: fast
    files = dir("*.lbd");                            % list many files
    for k = 1:numel(files)
        i = lbd.info(fullfile(files(k).folder, files(k).name));
        fprintf("%s: %s\n", files(k).name, i.Title);
    end
    ```

=== "Julia"

    ```julia
    using LBD

    d = LBD.load("signal.lbd")                       # everything
    d = LBD.load("signal.lbd"; values=["signal"])    # only these values' data
    i = LBD.info("signal.lbd")                       # everything except value data: fast
    for p in filter(endswith(".lbd"), readdir())     # list many files
        i = LBD.info(p)
        println(p, ": ", i.title)
    end
    ```

- `load` reads a file. With `values`, only those values' data is read; the others are still
  described (shape, type, axes, unit), with no data.
- `info` reads no value data at all. Use it to list or check many files.
- `open` reads the structure and leaves the data in the file, for files larger than memory; it
  can also change a file in place. See [Large files](../getting-started/large-files.md).
- A file being written (`.lbd.writing`) reads as it is now, with a warning:
  [Writing while measuring](../getting-started/writing-while-measuring.md#while-it-is-written).

## Draw it

=== "Python"

    ```python
    import lbd.plot as lp

    fig = lp.plot("signal.lbd", "heatmap", "signal", complex="abs")   # as LBD Viewer draws it
    ```

    More in [Plotting from your code (Python)](../python/plotting.md).

=== "MATLAB"

    Open the file in LBD Viewer, or draw it from Python with
    [`lbd.plot`](../python/plotting.md): it looks the same.

=== "Julia"

    Open the file in LBD Viewer, or draw it from Python with
    [`lbd.plot`](../python/plotting.md): it looks the same.

## Errors and versions

Everything LBD refuses raises an error saying what is wrong and what to do: invalid names, shapes
or types, a file that isn't LBD, data that can't be stored. The error names are in the Reference
of your language.

- A file written by a newer, incompatible LBD is refused with its own error, asking you to update
  ([Versions and compatibility](../getting-started/concepts.md#versions-and-compatibility)).
  `version()` tells the module's version and the newest format it writes.
- A *damaged* file says so: *"x.lbd is damaged or incomplete: it ends early … A copy or backup of
  it may be whole"*, or that HDF5 can't read a part of it.
- A file whose program *stopped while it changed the file in place* keeps HDF5's "open for
  writing" mark and is refused, naming the repair:
  [A finished file that HDF5 still marks as open](../getting-started/writing-while-measuring.md#a-finished-file-that-hdf5-still-marks-as-open).
- A file that breaks the format is refused with what is wrong and where (a missing `/values`, an
  axis that isn't 1-D real numbers, a boolean flag on a value not stored as `uint8`, …). What can still be read correctly is read with a warning
  instead: an axis with `NaN` (it can't be saved until the numbers are replaced), a measured mask
  of another shape (ignored), a created time that isn't a date and time (kept as that text, also
  by a save).

=== "Python"

    `LBDError` for what LBD refuses; its subclass `LBDVersionError` for a newer file;
    `LBDFileError` (both an `LBDError` and an `OSError`) for a damaged, marked or unwritable file (a missing folder is also a `FileNotFoundError`);
    the usual `OSError` for other file-system problems. See the
    [errors and warnings](../reference/python/lbd.md#errors-and-warnings).

=== "MATLAB"

    Errors and warnings have identifiers (`lbd:invalid`, `lbd:version`, `lbd:damaged`, …), to
    tell them apart in a `catch`: see the [table](../reference/matlab.md#errors-and-warnings).

=== "Julia"

    `LBDError` for what LBD refuses, `LBDVersionError` for a newer file; warnings are logged
    (`@warn`). See [Errors](../reference/julia.md#errors).

## Next

[Change a file](change-a-file.md): its metadata, saved view and style, or data in place.
