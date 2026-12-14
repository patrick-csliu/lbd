# Writing while measuring

Write a file point by point while you measure, so you can watch it in LBD Viewer and keep what
was measured when the program crashes. This page is the one place for the *Writer*'s rules: what
it refuses, how it finishes, and how a stopped or marked file is recovered or repaired.

## One save, or the Writer?

*One save* (one-time writing): the program fills a dataset in memory and calls `save` once at
the end. `save` writes a temporary file beside the real one and renames it into place only when
it is complete and on the disk, so a crash leaves the old file, or no file: never half a file.
*The Writer* (live writing) puts each point into the file as it is measured, with the same calls
you use to build a dataset.

| | One save | The Writer |
|---|---|---|
| Watch the data while measuring | no | yes, in LBD Viewer or a script |
| A crash halfway | everything measured is lost | all but the last ~0.5 s is kept (Recover) |
| Values known only at the end | easy: set them before `save` | written when the Writer finishes ([below](#values-known-only-at-the-end)) |
| Memory | the whole measurement | only what is being written |
| Simplest for | short measurements | long ones, or to watch them |

The rule: if a crash costs only a quick rerun, save once; if it costs hours, or you want to watch,
use the Writer.

## A measurement written as it goes

=== "Python"

    ```python
    import numpy as np
    import lbd

    voltages = np.linspace(-1, 1, 7)
    freqs = np.linspace(4e9, 8e9, 201)

    def measure(v):                                   # your instrument here
        return np.exp(1j * v * freqs * 1e-9)

    with lbd.Writer("sweep_live.lbd", title="Voltage sweep") as w:
        w.add_axis("voltage", voltages, unit="V")
        w.add_axis("freq", freqs, unit="Hz")
        w.add_value("signal", axes=["voltage", "freq"], dtype="complex128")   # no data yet
        w.meta["operator"] = "Ana"
        for i, v in enumerate(voltages):
            w.write(voltage=i, signal=measure(v))     # one trace: voltage i, every frequency
    print(lbd.load("sweep_live.lbd").values["signal"].data.shape)   # (7, 201)
    ```

=== "MATLAB"

    ```matlab
    voltages = linspace(-1, 1, 7);
    freqs = linspace(4e9, 8e9, 201);
    w = lbd.Writer("sweep_live.lbd", Title="Voltage sweep");
    w.addAxis("voltage", voltages, Unit="V");
    w.addAxis("freq", freqs, Unit="Hz");
    w.addValue("signal", [], ["voltage" "freq"], Dtype="complex128");   % no data yet
    w.Meta.operator = "Ana";
    try
        for i = 1:numel(voltages)
            trace = exp(1i * voltages(i) * freqs * 1e-9);   % your instrument here
            w.write(voltage=i, signal=trace);          % one trace: voltage i (from 1), every frequency
        end
        w.close();
    catch err
        w.abort();                                    % keep what was measured, as a .writing file
        rethrow(err);
    end
    disp(size(lbd.load("sweep_live.lbd").Values.signal.Data))   % 7 201
    ```

=== "Julia"

    ```julia
    using LBD

    voltages = collect(range(-1.0, 1, 7))
    freqs = collect(range(4e9, 8e9, 201))
    measure(v) = exp.(1im .* v .* freqs .* 1e-9)      # your instrument here

    LBD.Writer("sweep_live.lbd"; title="Voltage sweep") do w
        add_axis!(w, "voltage", voltages; unit="V")
        add_axis!(w, "freq", freqs; unit="Hz")
        add_value!(w, "signal"; axes=["voltage", "freq"], dtype=ComplexF64)   # no data yet
        w.meta["operator"] = "Ana"
        for (i, v) in enumerate(voltages)
            write!(w; voltage=i, signal=measure(v))   # one trace: voltage i (from 1), every frequency
        end
    end
    println(size(LBD.load("sweep_live.lbd")["signal"].data))   # (7, 201)
    ```

Give every axis and value first, then `write` the data as it is measured. While the program
runs, the file is called `sweep_live.lbd.writing`; when it ends, it becomes `sweep_live.lbd`.
The Writer's title, description, metadata, saved view and labels are set as a dataset's are, with
the same checks.

## Values known only at the end

While the Writer measures, HDF5 lets it only add data to the file (SWMR mode: that is how other
programs can read it at the same time). So:

- What you give *before the first `write`* (title, description, metadata, labels, the saved view
  and style) goes into the file at the start.
- What you set *after it* (an end temperature, how long it took, a note, a label added while
  measuring) is written when the Writer finishes, in a short step outside SWMR.

When you can, give everything at the start. Then the finish only renames the file, and nothing
in it can break:

=== "Python"

    ```python
    import numpy as np
    import lbd

    with lbd.Writer("at_start.lbd", title="Current ramp", description="Sample A") as w:
        w.add_axis("I", np.linspace(0, 1, 11), unit="A")
        w.add_value("V", axes="I", unit="V")
        w.meta["operator"] = "Ana"                   # before the first write: in the file at once
        for i in range(11):
            w.write(I=i, V=100 + i)
    print(lbd.load("at_start.lbd").meta["operator"])  # Ana
    ```

=== "MATLAB"

    ```matlab
    w = lbd.Writer("at_start.lbd", Title="Current ramp", Description="Sample A");
    w.addAxis("I", linspace(0, 1, 11), Unit="A");
    w.addValue("V", [], "I", Unit="V");
    w.Meta.operator = "Ana";                         % before the first write: in the file at once
    for i = 1:11
        w.write(I=i, V=100 + i);
    end
    w.close();
    disp(lbd.load("at_start.lbd").Meta.operator)     % Ana
    ```

=== "Julia"

    ```julia
    using LBD

    LBD.Writer("at_start.lbd"; title="Current ramp", description="Sample A") do w
        add_axis!(w, "I", collect(range(0.0, 1, 11)); unit="A")
        add_value!(w, "V"; axes="I", unit="V")
        w.meta["operator"] = "Ana"                   # before the first write: in the file at once
        for i in 1:11
            write!(w; I=i, V=100 + i)
        end
    end
    println(LBD.load("at_start.lbd").meta["operator"])   # Ana
    ```

A value known only at the end is set after the loop. To make the finish safe as well, give the
option `finish_on_copy` (MATLAB `FinishOnCopy`):

=== "Python"

    ```python
    import time
    import numpy as np
    import lbd

    with lbd.Writer("end_values.lbd", title="Current ramp", finish_on_copy=True) as w:
        w.add_axis("I", np.linspace(0, 1, 11), unit="A")
        w.add_value("V", axes="I", unit="V")
        start = time.time()
        for i in range(11):
            w.write(I=i, V=100 + i)
        w.meta["duration_s"] = time.time() - start   # known only now: written at the finish
        w.description = "Ramp ended normally."
    print(lbd.load("end_values.lbd").description)    # Ramp ended normally.
    ```

=== "MATLAB"

    ```matlab
    w = lbd.Writer("end_values.lbd", Title="Current ramp", FinishOnCopy=true);
    w.addAxis("I", linspace(0, 1, 11), Unit="A");
    w.addValue("V", [], "I", Unit="V");
    t = tic;
    for i = 1:11
        w.write(I=i, V=100 + i);
    end
    w.Meta.duration_s = toc(t);                      % known only now: written at the finish
    w.Description = "Ramp ended normally.";
    w.close();
    disp(lbd.load("end_values.lbd").Description)     % Ramp ended normally.
    ```

=== "Julia"

    ```julia
    using LBD

    LBD.Writer("end_values.lbd"; title="Current ramp", finish_on_copy=true) do w
        add_axis!(w, "I", collect(range(0.0, 1, 11)); unit="A")
        add_value!(w, "V"; axes="I", unit="V")
        start = time()
        for i in 1:11
            write!(w; I=i, V=100 + i)
        end
        w.meta["duration_s"] = time() - start        # known only now: written at the finish
        w.description = "Ramp ended normally."
    end
    println(LBD.load("end_values.lbd").description)  # Ramp ended normally.
    ```

Why the option exists: HDF5 keeps no journal, so a program killed (or a power cut) in the moment
the finish rewrites the file can leave a file no program reads. Without the option that moment
lasts about 0.2 s, at the very end. With `finish_on_copy`, the finish works on a copy,
`end_values.lbd.finishing`, checks that it reads and forces it to the disk, and only then puts it
in place: a kill at any moment leaves a readable file (the `.writing` file to Recover, or the
finished one). It costs one copy of the file (about 1 s per GB on a local disk, more on a network
drive) and room for that copy. Without the room, the finish says so with the numbers, and the
measurement stays whole in the `.writing` file (Recover makes it an `.lbd` file). It is off by
default: most measurements don't need it, and with everything given at the start there is
nothing to protect.

## What `write` takes

One call puts data where the axes say: a single point, a trace, a whole map, or several values
at once. The same `write` fills a dataset in memory (a value added without data), which you
`save` at the end.

- A *fixed axis* takes an *index* (from 0 in Python, from 1 in MATLAB and Julia), or one of its
  [elements](concepts.md#what-a-file-contains): `state="B"`.
- The *data* has the size of the axes you didn't give, in order: `write(voltage=i, signal=trace)`
  for `signal[voltage, freq]` takes one number per frequency; `write(voltage=i, freq=j,
  signal=z)` one number; `write(signal=map)` the whole map. A data point with a shape is always
  written whole.
- Several values in one call: `write(voltage=i, signal=trace, T=temperature)` (`T` lies on
  `voltage`).
- Writing again to the same place replaces what was there; the points can come in any order.
- An axis of a [group](concepts.md#variable-sweeps-axis-groups) takes a coordinate (see
  [below](#a-variable-sweep)); a growing axis, the new points' coordinates.

=== "Python"

    A name that can't be a keyword goes in a dict: `w.write({"if": 3}, signal=z)`.

=== "MATLAB"

    A name that isn't a valid MATLAB name goes as text: `w.write("if", 3, "signal", z)`.

=== "Julia"

    A name that can't be a keyword goes in a `Dict`: `write!(w, Dict("if" => 3); signal=z)`.

Mistakes are refused with the reason, before anything is written: a position out of range, data
of the wrong size (the message gives the size it needs), complex data for a real value, or `1.5`
for an integer value.

## An axis of unknown length

A log, or a measurement that runs until you stop it: make its axis *growing*, and give each
point's coordinate with its data. A value on a growing axis has it as its first axis.

=== "Python"

    ```python
    import time
    import lbd

    with lbd.Writer("log.lbd", title="Temperature log") as w:
        w.add_axis("time", unit="s", grows=True)
        w.add_value("T", axes="time", unit="K")
        start = time.time()
        for k in range(5):
            w.write(time=time.time() - start, T=300 - k)   # adds a point
    print(lbd.load("log.lbd").values["T"].data)            # [300. 299. 298. 297. 296.]
    ```

=== "MATLAB"

    ```matlab
    w = lbd.Writer("log.lbd", Title="Temperature log");
    w.addAxis("time", [], Unit="s", Grows=true);
    w.addValue("T", [], "time", Unit="K");
    for k = 0:4
        w.write(time=k, T=300 - k);                   % adds a point
    end
    w.close();
    ```

=== "Julia"

    ```julia
    using LBD

    LBD.Writer("log.lbd"; title="Temperature log") do w
        add_axis!(w, "time"; unit="s", grows=true)
        add_value!(w, "T"; axes="time", unit="K")
        for k in 0:4
            write!(w; time=k, T=300 - k)              # adds a point
        end
    end
    ```

A vector of coordinates adds as many points at once (`write(time=[1, 2], T=[10, 20])`).

## A variable sweep

When the inner points depend on the outer ones (here: frequencies chosen around a peak that moves
with the voltage), use an [axis group](concepts.md#variable-sweeps-axis-groups): `write` adds
each point by its coordinates, and the file holds only measured points, growing as they come.

=== "Python"

    ```python
    import numpy as np
    import lbd

    with lbd.Writer("tracking.lbd", title="Peak tracking") as w:
        w.add_group("scan")
        w.add_axis("voltage", group="scan", unit="V")
        w.add_axis("freq", group="scan", unit="Hz")
        w.add_value("signal", axes=["voltage", "freq"], dtype="complex128")
        for v in np.linspace(-1, 1, 7):
            f0 = 6e9 + 1e9 * v                           # where the peak is now
            freqs = np.linspace(f0 - 3e6, f0 + 3e6, 21)
            i = w.write(voltage=v)                       # the voltage point …
            w.write(parent=i, freq=freqs, signal=1 / (1 + 2j * (freqs - f0) / 6e5))
    print(lbd.load("tracking.lbd").values["signal"].shape)   # (147,): 7 voltages × 21 points each
    ```

=== "MATLAB"

    ```matlab
    w = lbd.Writer("tracking.lbd", Title="Peak tracking");
    w.addGroup("scan");
    w.addAxis("voltage", [], Group="scan", Unit="V");
    w.addAxis("freq", [], Group="scan", Unit="Hz");
    w.addValue("signal", [], ["voltage" "freq"], Dtype="complex128");
    for v = linspace(-1, 1, 7)
        f0 = 6e9 + 1e9 * v;                               % where the peak is now
        freqs = linspace(f0 - 3e6, f0 + 3e6, 21);
        i = w.write(voltage=v);                           % the voltage point ...
        w.write(Parent=i, freq=freqs, signal=1 ./ (1 + 2i * (freqs - f0) / 6e5));
    end
    w.close();
    disp(size(lbd.load("tracking.lbd").Values.signal.Data))   % 147 1
    ```

=== "Julia"

    ```julia
    using LBD

    LBD.Writer("tracking.lbd"; title="Peak tracking") do w
        add_group!(w, "scan")
        add_axis!(w, "voltage"; group="scan", unit="V")
        add_axis!(w, "freq"; group="scan", unit="Hz")
        add_value!(w, "signal"; axes=["voltage", "freq"], dtype=ComplexF64)
        for v in range(-1.0, 1, 7)
            f0 = 6e9 + 1e9 * v                           # where the peak is now
            freqs = collect(range(f0 - 3e6, f0 + 3e6, 21))
            i = write!(w; voltage=v)                     # the voltage point …
            write!(w; parent=i, freq=freqs, signal=1 ./ (1 .+ 2im .* (freqs .- f0) ./ 6e5))
        end
    end
    println(size(LBD.load("tracking.lbd")["signal"].data))   # (147,)
    ```

Readers see complete points only: a point whose outer point isn't in the file yet waits for the
next read.

## Points not measured

Before a point is written it holds `NaN`, LBD's "missing". If the measurement stops early, the
points never measured stay `NaN`, and plots leave them empty.

Integer and boolean values (counts, flags) have no `NaN`. For them LBD keeps a *measured mask*:
`d.values["counts"].measured` (`Measured` in MATLAB, `measured` in Julia) is true where something
was written, and `None` / empty / `nothing` when everything was measured. In the file it is
`/measured/counts`, stored only when something is missing.

A finished file's points never measured can still be filled in later, by opening it with
`mode="r+"` ([Large files](large-files.md#changing-an-opened-file-moder)); its measured points
are changed only on request ([the rules](../programs/reading-writing-safely.md)).

When you stop on purpose before the end, say so: `w.close(stopped=True)` (MATLAB
`w.close(Stopped=true)`, Julia `close(w; stopped=true)`). The file is finished the same way;
only the warning that an integer value wasn't measured everywhere is left out.

## While it is written

- *LBD Viewer* lists the file as **measuring…** (all its states: [Files being
  written](../viewer/library.md#files-being-written)) and shows it as it grows, with a status line:
  *Measuring · voltage 23 of 90 · 26 % · 47 069 of 180 090 points · about 12 min left* (what it
  shows is set in ⚙ → Measurements; it reads the [heartbeat](#the-heartbeat-sweep_livelbdlive)). It opens in **Explore**, never on the Figure page: a figure
  is made from a finished file, so **Open in Figure** waits until the measurement has finished (a
  stopped one: until it is recovered). When the measurement finishes, its tabs move to the
  finished file by themselves, and Figure works as for any file. It draws no Library preview
  until the file is finished, and never writes into it: only the program that measures does.
- *Your own programs* read it with `load("sweep_live.lbd.writing")` (or `open`, [Large
  files](large-files.md)), which warns that it is still being written. `writing_status(...)`
  (MATLAB `lbd.writingStatus`) says `"measuring"` or `"stopped"`; only programs on this computer
  are seen, so a file measured on another computer and synced here is always `"stopped"`.
- *Other programs* (HDFView, h5py without LBD, ...) are refused while it is written; this doesn't
  disturb the measurement. Open them after it is finished.

Data reaches the file within half a second of `write` (`flush_every`; `flush` writes at once)
and is forced to the disk every 2 seconds (`force_every`), so a power cut loses at most the last
moments.

## When it stops before finishing

A crash, an error in your program, or a program that ended without closing the Writer leaves
`sweep_live.lbd.writing` with everything that reached the file: all that was written except, at
most, the last half second (`flush_every`). A crash in the first half second of a measurement can
leave nothing measured in it. In Python and Julia an error inside the `with` / `do` block does
this by itself (the error goes on); in MATLAB call `w.abort()` in your `catch`, as above (a
Writer cleared without `close` does the same, with a warning).

LBD Viewer marks such a file **stopped before finishing** with a **Recover** button. From code:

=== "Python"

    <!-- no-check -->
    ```python
    lbd.recover("sweep_live.lbd.writing")      # -> sweep_live.lbd (or "sweep_live (2).lbd" if that exists)
    ```

=== "MATLAB"

    <!-- no-check -->
    ```matlab
    lbd.recover("sweep_live.lbd.writing");
    ```

=== "Julia"

    <!-- no-check -->
    ```julia
    LBD.recover("sweep_live.lbd.writing")
    ```

Recover copies what was written into an `.lbd` file (the same measurement: it keeps its
[id](concepts.md#the-id), and its writer stays the program that measured; the file's
`recovered_by` names the program that recovered it), checks the copy and removes the `.writing`
file (and its heartbeat). Points never measured stay `NaN` (or masked). It checks first that the
disk has room for a whole copy, and says so when it hasn't. It refuses while the measurement is
still running.

- *Stopped while it was being finished.* A program stopped in the moment its Writer finishes the
  file leaves HDF5's "open for writing" mark in it, and every program refuses to open it: `load`
  says *"was being finished when its program stopped … recover … repairs that mark"*. The data is
  all there: Recover (in LBD Viewer or from code) clears the mark, as HDF5's `h5clear -s` does
  (on a copy when the file is kept), and recovers everything. Rarely, HDF5 had written only part
  of the file's description in that moment: Recover then puts the mark back, says so and keeps
  the file as it was.
- *Nothing measured yet.* A measurement on a growing axis stopped before its first point holds
  nothing: Recover says so, makes no file, and the `.writing` file can be deleted.

A file measured *on another computer* and synced here can't be known to have stopped (it may
still run there). LBD Viewer then offers **Recover a copy…**: `sweep_live (recovered).lbd`, with
everything it holds now, and the file being written is left as it is (removing it would travel
back through the sync). From code: `recover(path, keep=True)` (MATLAB `Keep=true`, Julia
`keep=true`). `recover(path)` does the same by itself, with a warning saying why, whenever the
heartbeat names another computer, names none, or can't be read: however old it looks. A sync
tool may deliver a heartbeat late and clocks differ, so its time never decides. Recover it on the
computer that measured, or delete it by hand once you know it stopped.

### A finished file that HDF5 still marks as open

A finished file can get HDF5's "open for writing" mark too: when a program is killed while it
has the file open to change it (`open(path, mode="r+")`, another program than LBD, or an LBD before 3.2 writing a label
or a saved view). Every program then refuses it; LBD says *"… was being
changed when its program stopped, so HDF5 still marks it as open for writing. Its data is most
likely intact: lbd.recover(…) (or Repair in LBD Viewer) repairs it."* Only files in HDF5 1.10's
format (made by a Writer) can be marked; a file made by one `save` never is.

**Repair** (LBD Viewer: in the Library, Explore or Figure) or `recover("sweep_live.lbd")` from any
language copies the file beside it, clears the mark on the copy, checks that the copy reads, and
puts it in the file's place, forced to the disk (`keep=True` / `Keep=true`: as `sweep_live
(repaired).lbd` beside it, the file left as it is). It refuses while a program still has the file
open ("… close it there, then repair it"), when the file changed meanwhile (nothing is replaced),
and a file without the mark (nothing to repair).

## Measuring again under the same name

The Writer refuses a name that exists, as opening a file with mode `"x"` would: `sweep_live.lbd`,
or a `sweep_live.lbd.writing` left by an earlier measurement. Give the mode `"w"` to replace
them (a new measurement, not an edit of the old one; how LBD keeps finished files safe otherwise:
[Reading, writing and keeping data safe](../programs/reading-writing-safely.md)):

=== "Python"

    <!-- no-check -->
    ```python
    with lbd.Writer("sweep_live.lbd", mode="w") as w:     # replace an earlier sweep_live.lbd
        ...
    lbd.recover("sweep_live.lbd.writing", keep=True)       # sweep_live (recovered).lbd; the .writing file stays
    ```

=== "MATLAB"

    <!-- no-check -->
    ```matlab
    w = lbd.Writer("sweep_live.lbd", "Mode", "w");       % replace an earlier sweep_live.lbd (or Mode="w")
    lbd.recover("sweep_live.lbd.writing", Keep=true);     % sweep_live (recovered).lbd; the .writing file stays
    ```

=== "Julia"

    <!-- no-check -->
    ```julia
    LBD.Writer("sweep_live.lbd"; mode="w") do w           # replace an earlier sweep_live.lbd
        # ... add_axis!, add_value!, write! ...
    end
    recover("sweep_live.lbd.writing"; keep=true)          # sweep_live (recovered).lbd; the .writing file stays
    ```

- A stopped `.writing` file and its heartbeat are removed when the new file is created (at the
  first `write`).
- The finished `sweep_live.lbd` stays as it was until the new measurement finishes and replaces
  it, so a crash or a kill before that leaves the old file whole.
- Even with `"w"`, a file that may be measured now is never replaced: its writer holds it on this
  computer, or its heartbeat names another computer, or none (*"… may be measured now on LAB-PC;
  it is never replaced from here"*). The Writer refuses, saying so.
- Without `"w"`, if `sweep_live.lbd` appears while measuring, the measurement is saved as
  `sweep_live (2).lbd`, with a warning.

## Good to know

- If another program still has the file open when the measurement ends, the Writer waits up to
  10 seconds, then says which program holds it; the complete file stays as `.writing` (Recover,
  or rename it).
- *Measure into a folder on this computer* (or a synced folder: the sync tool copies it). Writing
  while measuring onto a network share (NAS) isn't tested, and a dropped connection can damage the
  file; every language warns when the folder is on one (a mapped drive or `\\server\share` on
  Windows, an NFS or SMB mount on macOS and Linux). Measure locally and copy the file afterwards.
- *A full disk, a read-only file or a file another program holds* are said as such, in the same
  words in every language ("couldn't write sweep.lbd: the disk is full (200 kB free; 1.0 MB
  needed). Nothing was replaced."), and nothing is replaced.
- Tested on Windows; macOS and Linux are checked by the automatic tests.
- Files being written use the HDF5 1.10 format, readable by every HDF5 since 1.10 (MATLAB needs
  HDF5 1.10 or newer to write them).
- *Labels* (star, project, users, tags, comment) go on the Writer like on a dataset (see
  [Labels in the file](../programs/labels.md)). Labels set before the first write are in the file
  from the start; labels set while measuring are written when it finishes, with the time they
  were set, so a label changed in LBD Viewer's Library during the measurement isn't undone.
- The rules for files being written are in the [file format](../format.md#7-files-being-written).
- Every Writer call, argument and error is in the Reference of your language (Python:
  [`lbd.Writer`][lbd.Writer]; [MATLAB](../reference/matlab.md#lbdwriter);
  [Julia](../reference/julia.md#lbdwriter)).

## The heartbeat: `sweep_live.lbd.live`

Beside the file being written, the Writer (every language) keeps a small JSON text file,
`sweep_live.lbd.live`: which computer and program measure, and how far they are (points written
and how many there will be, the outer axes' positions and how long each step takes). It is
rewritten at least every 30 seconds, even while nothing new is measured, and removed when the
measurement finishes. LBD Viewer reads it for the status line, and on *another computer* (the
folder synced there) to tell *Measuring on LAB-PC* from *No sign from LAB-PC since 10:06* (see
[Several computers](several-computers.md)). Programs read it too:

=== "Python"

    <!-- no-check -->
    ```python
    p = lbd.writing_progress("sweep_live.lbd.writing")
    p["computer"], p["values"]["signal"]["points"], p["values"]["signal"]["total"]
    ```

=== "MATLAB"

    No `writing_progress`: read the file as JSON,
    `jsondecode(fileread("sweep_live.lbd.live"))`. The heartbeat is rewritten when MATLAB is
    free: an instrument call that blocks for longer than about ten minutes shows as *no sign* on
    other computers meanwhile.

=== "Julia"

    No `writing_progress`: read the file as JSON, `JSON3.read(read("sweep_live.lbd.live",
    String))`. The heartbeat is rewritten when Julia is free: an instrument call that blocks for
    longer than about ten minutes shows as *no sign* on other computers meanwhile.

## Next

[Large files](large-files.md): read part of a file, or change it in place.
