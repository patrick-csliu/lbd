# Large files

Read part of a file that is larger than your computer's memory, or change it in place, with
`open`; and how LBD Viewer shows such files. `load` reads every value whole, so a long time
trace, a fine map or many repetitions may not fit. `open` reads only what you ask for, in every
language. The file itself is the same: any `.lbd` file can be opened either way.

## Reading part of a file: `open`

`open` reads the file's structure at once (axes, metadata, the saved view, each value's shape)
and leaves the value data in the file. Each value's `data` is an *on-disk array*: its size and
type are known without reading, and indexing it reads only that part.

=== "Python"

    ```python
    import numpy as np
    import lbd

    with lbd.open("big.lbd") as d:
        signal = d.values["signal"]
        print(signal.data.shape)             # nothing read yet
        row = signal.data[3]                 # voltage number 3, every frequency: one read
        part = signal.data[:, 100:200]       # a block
        print(np.abs(row).max(), part.shape)
    # the file is closed here; `row` and `part` are ordinary numpy arrays
    ```

    Reading it all: `np.asarray(signal.data)`.

=== "MATLAB"

    ```matlab
    d = lbd.open("big.lbd");
    signal = d.Values.signal.Data;           % an lbd.OnDisk: nothing read yet
    disp(size(signal))
    row = signal(4, :);                      % voltage number 4, every frequency
    part = signal(:, 101:200);               % a block
    d.close();
    disp(max(abs(row)))
    ```

    Reading it all: `signal.read()` or `signal(:, :)`.

=== "Julia"

    ```julia
    using LBD

    LBD.open("big.lbd") do d
        signal = d["signal"].data            # an LBD.OnDisk (an AbstractArray): nothing read yet
        println(size(signal))
        row = signal[4, :]                   # voltage number 4, every frequency
        part = signal[:, 101:200]            # a block
        println(maximum(abs.(row)))
    end
    ```

    Reading it all: `collect(signal)`. Without the do-block, `close(d)` closes the file.

- Read what you need in one piece (a row, a block) rather than point by point: each indexing is
  one read from the file.
- `rows`, `coords` and `to_dense` of [variable sweeps](concepts.md#variable-sweeps-axis-groups)
  work the same on an opened file and read only what they need (`rows` one row at a time).
- After closing, what you read stays usable; reading more says the file is closed.
- A file *being written* (`.lbd.writing`, see [Writing while measuring](writing-while-measuring.md))
  can be opened too, read only: you see it as it was when you opened it, and the measurement goes
  on.

## Changing an opened file: `mode="r+"`

By default an opened file is read only: `write` and `save` are refused. With `mode="r+"`
(MATLAB: `Mode="r+"`; read and write, r+ as for any file) you can change it without loading it:

- `write` puts new numbers at points that exist (the file doesn't grow: no new points or axes;
  for those, `load` it, or write it with a Writer). Points never measured (`NaN`, or not in the
  measured mask) can be filled in; writing over measured points needs `overwrite=True` (MATLAB
  `Overwrite=true`, Julia `overwrite=true`) when opening, and the file notes the edit ([the
  rules](../programs/reading-writing-safely.md));
- `save()` with no file name writes the title, description, metadata and saved view into the
  file itself (the data is already there);
- `save("other.lbd")` copies the file piece by piece, never holding a whole value.

=== "Python"

    ```python
    import numpy as np
    import lbd

    f = lbd.info("big.lbd").axes["freq"].data
    with lbd.open("big.lbd", mode="r+", overwrite=True) as d:
        d.write(voltage=0, signal=np.zeros(len(f)))   # the first trace (position 0) set to zero, in place (over measured points: overwrite)
        d.meta["checked_by"] = "Ana"
        d.save()                                   # metadata written into big.lbd
        d.save("big_copy.lbd")                     # a copy, piece by piece
    ```

=== "MATLAB"

    ```matlab
    d = lbd.open("big.lbd", Mode="r+", Overwrite=true);
    d.write(voltage=1, signal=zeros(1, numel(d.Axes.freq.Data)));   % the first trace (position 1) set to zero, in place (over measured points: Overwrite)
    d.Meta.checked_by = "Ana";
    d.save();                                      % metadata written into big.lbd
    d.save("big_copy.lbd");                        % a copy, piece by piece
    d.close();
    ```

=== "Julia"

    ```julia
    using LBD

    LBD.open("big.lbd"; mode="r+", overwrite=true) do d
        write!(d; voltage=1, signal=zeros(length(d.axes["freq"].data)))   # the first trace (position 1) set to zero, in place (over measured points: overwrite)
        d.meta["checked_by"] = "Ana"
        LBD.save(d)                                # metadata written into big.lbd
        LBD.save("big_copy.lbd", d)                # a copy, piece by piece
    end
    ```

A program killed while it changes an opened file can leave HDF5's "open for writing" mark in
it, and a power cut then can damage it (there is no undo for a file opened this way): see [repairing it](writing-while-measuring.md#a-finished-file-that-hdf5-still-marks-as-open).

## Large files in LBD Viewer

The viewer decides by itself, by the memory the computer has free *now*:

- *A value that fits* is read whole, as for any file. A value of less than 64 MB is always
  read whole, however little memory is free, so ordinary files open on a busy computer too.
- *A bigger value* is read by part: only the map or the curves on screen. Parts already read
  are kept while memory is free (moving a slider back is instant) and the next slider positions
  are read ahead; when other programs need the memory, the oldest parts are dropped.
- *A single map or set of curves that doesn't fit at all* is *summarised* when it is opened:
  the viewer reads the file part by part and writes, for blocks of cells or points, their
  highest, lowest and mean value into a temporary file in LBD's data folder (it can't stay in
  memory: the data is larger than memory). Zooming in reads only the part of the file in view,
  so you always see the stored numbers when you are close enough.

### Prepared each time it opens; nothing is kept

Reading a whole large file takes a while (about
as long as copying it), so while it is prepared the plot says why, how far it is and the time
left, e.g. *"This file is larger than the memory LBD may use (12 GB, 8 GB free): preparing it for
drawing … 45 % · about 1 min left"*, with **Cancel** (the plot then says it was not drawn, with
**Try again**). Several tabs or panels showing the same plot share one summary; it is deleted when
the last of them closes (or shows another plot), and all of them when the viewer stops; any left
after a crash are deleted when it starts. If the temporary file can't be written (a full disk), a
message says so and how much is free there.

What works on summarised data:

| What | On summarised data |
|---|---|
| Zoom, pan, max / min / mean per pixel | as usual, the same picture |
| Clicks, cursors, cuts, max / min / peak | read the exact stored numbers from the file |
| A map's contrast histogram | from the summary: approximate (it says so); lowest and highest exact |
| Operations, choosing a map's rows | read all the data (asked first, see below); the result is drawn from memory |
| Curves of several values, an unwrapped phase | read whole (asked first, see below) and drawn from memory |
| Library previews | not drawn: open the file in Explore |
| A long thin map (two rows of millions of cells) | summarised as any other (read in strips of columns); seen whole, its rows may share a pixel. Only a map whose rows *and* columns are both too long to read two of is refused, with what to do |
| A variable sweep as curves with one step far longer than the others | refused before reading (the curves would be a grid of every step × the longest, mostly empty): shown as a Heat map instead |
| Anything that runs out of memory | a message with how much is free and what to do, never a crash |

### Reading something whole that may not fit

Axes are always read whole, and so is a
summarised value for the cases above. Before reading, the viewer works out how much memory it
needs (the number of stored numbers × their size) and:

| When the read | The viewer |
|---|---|
| it fits in the free memory | it is done, as for any file |
| it needs more than is free, and no maximum is set | it asks first: *"This needs about 12 GB; 8 GB is free. Your computer may slow down, and a measurement running on it may be disturbed."* **Try anyway** reads it; **Cancel** leaves it undone |
| it needs more than the maximum set (**Use at most**, below) | refused, with a message naming the setting |
| it runs out of memory anyway | a message saying so and what to do |

The Figure page follows the same rule for the data a figure draws (its picture, Export and the
check when a view is saved): data that fits is read whole; else it is read by part, and a part
it needs (one slice of a cube, or a whole map for a heat map) is asked about as above. A figure
is never drawn from a summary, since it shows the stored numbers. Parts of other files kept in
memory are dropped first, so they never block a read.

It asks because running out of memory often gives no error: the computer moves programs to disk
and slows down (a measurement running on it too), or the system stops the viewer.

**⚙ Settings → Memory** sets:

- **Leave free**: memory never used by LBD (empty: 0; the viewer uses what the computer reports
  as available, and the system makes room by moving idle programs to disk);
- **Use at most**: an optional limit for LBD's data (with it, reading more than it is refused;
  without, more than the free memory asks first).

When a plot is summarised only because little memory is free now (it would fit in the
computer's memory), the viewer says so once, with how much is free: close other programs and
open the file again to see every cell.

A data file is never changed by viewing it, summarised or not.

## Next

[Data types](../programs/data-types.md): which types each language stores, and how they come back.
