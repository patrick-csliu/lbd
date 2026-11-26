# Writing while measuring

Usually a script measures everything and then saves the file once. For a long measurement you
may want more: to look at the data while it is measured (in LBD Viewer, or another script), and
to keep what was measured when the script crashes or the computer loses power. The **Writer**
does that, from every language, with the same calls you use to build a dataset.

## One save, or the Writer?

**One save** (one-time writing): the script fills an `lbd.Dataset` in memory and calls `save`
once at the end. `save` writes a temporary file beside the real one and renames it into place
only when it is complete and on the disk, so a crash leaves the old file, or no file: never half
a file. **The Writer** (live writing) puts each point into the file as it is measured.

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

    powers = np.linspace(-60, 0, 7)
    freqs = np.linspace(6.99e9, 7.01e9, 201)

    def measure(p):                                   # your instrument here
        return 1 - 0.8 / (1 + 2j * (freqs - 7e9) / 1e6)

    with lbd.Writer("power_sweep.lbd", title="Resonator power sweep") as w:
        w.add_axis("power", powers, unit="dBm")
        w.add_axis("freq", freqs, unit="Hz")
        w.add_value("S21", axes=["power", "freq"], dtype="complex128")   # no data yet
        w.meta["T_mK"] = 12
        for i, p in enumerate(powers):
            w.write(power=i, S21=measure(p))          # one trace: power i, every frequency
    print(lbd.load("power_sweep.lbd").values["S21"].data.shape)   # (7, 201)
    ```

=== "MATLAB"

    ```matlab
    powers = linspace(-60, 0, 7);
    freqs = linspace(6.99e9, 7.01e9, 201);
    w = lbd.Writer("power_sweep.lbd", Title="Resonator power sweep");
    w.addAxis("power", powers, Unit="dBm");
    w.addAxis("freq", freqs, Unit="Hz");
    w.addValue("S21", [], ["power" "freq"], Dtype="complex128");   % no data yet
    w.Meta.T_mK = 12;
    try
        for i = 1:numel(powers)
            trace = 1 - 0.8 ./ (1 + 2i * (freqs - 7e9) / 1e6);   % your instrument here
            w.write(power=i, S21=trace);              % one trace: power i (from 1), every frequency
        end
        w.close();
    catch err
        w.abort();                                    % keep what was measured, as a .writing file
        rethrow(err);
    end
    disp(size(lbd.load("power_sweep.lbd").Values.S21.Data))   % 7 201
    ```

=== "Julia"

    ```julia
    using LBD

    powers = collect(range(-60.0, 0, 7))
    freqs = collect(range(6.99e9, 7.01e9, 201))
    measure(p) = 1 .- 0.8 ./ (1 .+ 2im .* (freqs .- 7e9) ./ 1e6)   # your instrument here

    LBD.Writer("power_sweep.lbd"; title="Resonator power sweep") do w
        add_axis!(w, "power", powers; unit="dBm")
        add_axis!(w, "freq", freqs; unit="Hz")
        add_value!(w, "S21"; axes=["power", "freq"], dtype=ComplexF64)   # no data yet
        w.meta["T_mK"] = 12
        for (i, p) in enumerate(powers)
            write!(w; power=i, S21=measure(p))        # one trace: power i (from 1), every frequency
        end
    end
    println(size(LBD.load("power_sweep.lbd")["S21"].data))   # (7, 201)
    ```

Give every axis and value first, then `write` the data as it is measured. While the script
runs, the file is called `power_sweep.lbd.writing`; when it ends, it becomes `power_sweep.lbd`.

## Values known only at the end

While the Writer measures, HDF5 lets it only add data to the file (SWMR mode: that is how other
programs can read it at the same time). So:

- What you give **before the first `write`** (title, description, metadata, labels, the saved
  view and style) goes into the file at the start.
- What you set **after it** (an end temperature, how long it took, a note, a label added while
  measuring) is written when the Writer finishes, in a short step outside SWMR.

When you can, give everything at the start. Then the finish only renames the file, and nothing
in it can break:

=== "Python"

    ```python
    import numpy as np
    import lbd

    with lbd.Writer("at_start.lbd", title="Field ramp", description="Sample A, 10 mK") as w:
        w.add_axis("B", np.linspace(0, 1, 11), unit="T")
        w.add_value("R", axes="B", unit="Ohm")
        w.meta["T_mK"] = 10                          # before the first write: in the file at once
        for i in range(11):
            w.write(B=i, R=100 + i)
    print(lbd.load("at_start.lbd").meta["T_mK"])     # 10
    ```

=== "MATLAB"

    ```matlab
    w = lbd.Writer("at_start.lbd", Title="Field ramp", Description="Sample A, 10 mK");
    w.addAxis("B", linspace(0, 1, 11), Unit="T");
    w.addValue("R", [], "B", Unit="Ohm");
    w.Meta.T_mK = 10;                                % before the first write: in the file at once
    for i = 1:11
        w.write(B=i, R=100 + i);
    end
    w.close();
    disp(lbd.load("at_start.lbd").Meta.T_mK)         % 10
    ```

=== "Julia"

    ```julia
    using LBD

    LBD.Writer("at_start.lbd"; title="Field ramp", description="Sample A, 10 mK") do w
        add_axis!(w, "B", collect(range(0.0, 1, 11)); unit="T")
        add_value!(w, "R"; axes="B", unit="Ohm")
        w.meta["T_mK"] = 10                          # before the first write: in the file at once
        for i in 1:11
            write!(w; B=i, R=100 + i)
        end
    end
    println(LBD.load("at_start.lbd").meta["T_mK"])   # 10
    ```

A value known only at the end is set after the loop. To make the finish safe as well, give the
option **`finish_on_copy`**:

=== "Python"

    ```python
    import time
    import numpy as np
    import lbd

    with lbd.Writer("end_values.lbd", title="Field ramp", finish_on_copy=True) as w:
        w.add_axis("B", np.linspace(0, 1, 11), unit="T")
        w.add_value("R", axes="B", unit="Ohm")
        start = time.time()
        for i in range(11):
            w.write(B=i, R=100 + i)
        w.meta["duration_s"] = time.time() - start   # known only now: written at the finish
        w.description = "Ramp ended without a quench."
    print(lbd.load("end_values.lbd").description)    # Ramp ended without a quench.
    ```

=== "MATLAB"

    ```matlab
    w = lbd.Writer("end_values.lbd", Title="Field ramp", FinishOnCopy=true);
    w.addAxis("B", linspace(0, 1, 11), Unit="T");
    w.addValue("R", [], "B", Unit="Ohm");
    t = tic;
    for i = 1:11
        w.write(B=i, R=100 + i);
    end
    w.Meta.duration_s = toc(t);                      % known only now: written at the finish
    w.Description = "Ramp ended without a quench.";
    w.close();
    disp(lbd.load("end_values.lbd").Description)     % Ramp ended without a quench.
    ```

=== "Julia"

    ```julia
    using LBD

    LBD.Writer("end_values.lbd"; title="Field ramp", finish_on_copy=true) do w
        add_axis!(w, "B", collect(range(0.0, 1, 11)); unit="T")
        add_value!(w, "R"; axes="B", unit="Ohm")
        start = time()
        for i in 1:11
            write!(w; B=i, R=100 + i)
        end
        w.meta["duration_s"] = time() - start        # known only now: written at the finish
        w.description = "Ramp ended without a quench."
    end
    println(LBD.load("end_values.lbd").description)  # Ramp ended without a quench.
    ```

Why the option exists: HDF5 keeps no journal, so a program killed (or a power cut) in the moment
the finish rewrites the file can leave a file no program reads. Without the option that moment
lasts about 0.2 s, at the very end. With `finish_on_copy`, the finish works on a copy,
`end_values.lbd.finishing`, checks that it reads, and only then puts it in place: a kill at any
moment leaves a readable file (the `.writing` file to Recover, or the finished one). It costs one
copy of the file (about 1 s per GB on a local disk, more on a network drive) and room for that
copy. Without the room, the finish says so with the numbers, and the measurement stays whole in
the `.writing` file (Recover makes it an `.lbd` file).
It is off by default: most measurements don't need it, and with everything given at the start
there is nothing to protect.

## What `write` takes

One call puts data where the axes say: a single point, a trace, a whole map, or several values
at once.

- A **fixed axis** takes an **index** (from 0 in Python, from 1 in MATLAB and Julia), or one of
  its [elements](concepts.md): `state="excited"`.
- The **data** has the size of the axes you didn't give, in order: `write(power=i, S21=trace)`
  for `S21[power, freq]` takes one number per frequency; `write(power=i, freq=j, S21=z)` one
  number; `write(S21=map)` the whole map.
- Several values in one call: `write(power=i, S21=trace, T=temperature)` (`T` lies on `power`).
- Writing again to the same place replaces what was there; the points can come in any order.
- A name that can't be a keyword: `w.write({"if": 3}, S21=z)` in Python,
  `w.write("if", 3, "S21", z)` in MATLAB, `write!(w, Dict("if" => 3); S21=z)` in Julia.

Mistakes are refused with the reason, before anything is written: a position out of range, data
of the wrong size (the message gives the size it needs), complex data for a real value, or
`1.5` for an integer value.

## An axis of unknown length

A log, or a measurement that runs until you stop it: make its axis **growing**, and give each
point's coordinate with its data. A value on a growing axis has it as its first axis.

=== "Python"

    ```python
    import time
    import lbd

    with lbd.Writer("cooldown.lbd", title="Cool-down") as w:
        w.add_axis("time", unit="s", grows=True)
        w.add_value("T", axes="time", unit="K")
        start = time.time()
        for k in range(5):
            w.write(time=time.time() - start, T=300 - k)   # adds a point
    print(lbd.load("cooldown.lbd").values["T"].data)        # [300. 299. 298. 297. 296.]
    ```

=== "MATLAB"

    ```matlab
    w = lbd.Writer("cooldown.lbd", Title="Cool-down");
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

    LBD.Writer("cooldown.lbd"; title="Cool-down") do w
        add_axis!(w, "time"; unit="s", grows=true)
        add_value!(w, "T"; axes="time", unit="K")
        for k in 0:4
            write!(w; time=k, T=300 - k)              # adds a point
        end
    end
    ```

A vector of coordinates adds as many points at once (`write(time=[1, 2], T=[10, 20])`).

## A variable sweep

When the inner points depend on the outer ones (here: frequencies chosen around a resonance that
moves with power), use an [axis group](concepts.md#variable-sweeps-axis-groups): `write` adds
each point by its coordinates, and the file holds only measured points, growing as they come.

=== "Python"

    ```python
    import numpy as np
    import lbd

    with lbd.Writer("adaptive.lbd", title="Resonance tracking") as w:
        w.add_group("scan")
        w.add_axis("power", group="scan", unit="dBm")
        w.add_axis("freq", group="scan", unit="Hz")
        w.add_value("S21", axes=["power", "freq"], dtype="complex128")
        for p in np.linspace(-60, 0, 7):
            f0 = 7e9 - 2e6 * 10 ** (p / 20)              # where the resonance is now
            freqs = np.linspace(f0 - 3e6, f0 + 3e6, 21)
            i = w.write(power=p)                         # the power point …
            w.write(parent=i, freq=freqs, S21=1 - 0.8 / (1 + 2j * (freqs - f0) / 6e5))
    print(lbd.load("adaptive.lbd").values["S21"].shape)   # (147,): 7 powers × 21 points each
    ```

=== "MATLAB"

    ```matlab
    w = lbd.Writer("adaptive.lbd", Title="Resonance tracking");
    w.addGroup("scan");
    w.addAxis("power", [], Group="scan", Unit="dBm");
    w.addAxis("freq", [], Group="scan", Unit="Hz");
    w.addValue("S21", [], ["power" "freq"], Dtype="complex128");
    for p = linspace(-60, 0, 7)
        f0 = 7e9 - 2e6 * 10^(p / 20);                     % where the resonance is now
        freqs = linspace(f0 - 3e6, f0 + 3e6, 21);
        i = w.write(power=p);                             % the power point ...
        w.write(Parent=i, freq=freqs, S21=1 - 0.8 ./ (1 + 2i * (freqs - f0) / 6e5));
    end
    w.close();
    disp(size(lbd.load("adaptive.lbd").Values.S21.Data))   % 147 1
    ```

=== "Julia"

    ```julia
    using LBD

    LBD.Writer("adaptive.lbd"; title="Resonance tracking") do w
        add_group!(w, "scan")
        add_axis!(w, "power"; group="scan", unit="dBm")
        add_axis!(w, "freq"; group="scan", unit="Hz")
        add_value!(w, "S21"; axes=["power", "freq"], dtype=ComplexF64)
        for p in range(-60.0, 0, 7)
            f0 = 7e9 - 2e6 * 10^(p / 20)                 # where the resonance is now
            freqs = collect(range(f0 - 3e6, f0 + 3e6, 21))
            i = write!(w; power=p)                       # the power point …
            write!(w; parent=i, freq=freqs, S21=1 .- 0.8 ./ (1 .+ 2im .* (freqs .- f0) ./ 6e5))
        end
    end
    println(size(LBD.load("adaptive.lbd")["S21"].data))   # (147,)
    ```

Readers see complete points only: a point whose outer point isn't in the file yet waits for the
next read.

## Points not measured

Before a point is written it holds `NaN`, LBD's "missing". If the measurement stops early, the
points never measured stay `NaN`, and plots leave them empty.

Integer and boolean values (counts, flags) have no `NaN`. For them LBD keeps a **measured
mask**: `d.values["counts"].measured` (`Measured` in MATLAB, `measured` in Julia) is true where
something was written, and `None` / empty / `nothing` when everything was measured. In the file it
is `/measured/counts`, stored only when something is missing.

When you stop on purpose before the end, say so: `w.close(stopped=True)` (MATLAB
`w.close(Stopped=true)`, Julia `close(w; stopped=true)`). The file is finished the same way;
only the warning that an integer value wasn't measured everywhere is left out.

## While it is written

- **LBD Viewer** lists the file as **measuring…** and shows it as it grows, with a status line:
  *Measuring · power 23 of 90 · 26 % · 47 069 of 180 090 points · about 12 min left* (what it
  shows is set in ⚙ → Measurements). It opens in **Explore**, never on the Figure page: a
  figure is made from a finished file, so **Open in Figure** waits until the measurement has
  finished (a stopped one: until it is recovered). When the measurement finishes, its tabs
  move to the finished file by themselves, and Figure works as for any file. It draws no
  Library preview until the file is finished, and never writes into it: only the program that
  measures does.
- **Your own scripts** read it with `lbd.load("power_sweep.lbd.writing")` (any language), which warns
  that it is still being written. `lbd.writing_status(...)` (MATLAB `lbd.writingStatus`) says
  `"measuring"` or `"stopped"`.
- **Other programs** (HDFView, h5py without LBD, ...) are refused while it is written; this
  doesn't disturb the measurement. Open them after it is finished.

Data reaches the file within half a second of `write` (`flush_every`; `w.flush()` writes at
once) and is forced to the disk every 2 seconds (`force_every`), so a power cut loses at most
the last moments.

### The heartbeat: `power_sweep.lbd.live`

Beside the file being written, the Writer (every language) keeps a small text file,
`power_sweep.lbd.live`: which computer and program measure, and how far they are (points written
and how many there will be, the outer axes' positions and how long each step takes). It is
rewritten at least every 30 seconds, even while nothing new is measured, and removed when the
measurement finishes. LBD Viewer reads it for the status line, and on **another computer** (the
folder synced there) to tell *Measuring on LAB-PC* from *No sign from LAB-PC since 10:06* (see
[Several computers](several-computers.md)). Scripts read it too:

<!-- no-check -->
```python
p = lbd.writing_progress("power_sweep.lbd.writing")
p["computer"], p["values"]["S21"]["points"], p["values"]["S21"]["total"]
```

In MATLAB and Julia the heartbeat is rewritten when MATLAB / Julia is free: an instrument call
that blocks for longer than about ten minutes shows as *no sign* on other computers meanwhile.

## When it stops before finishing

A crash, an error in your script, or a script that ended without closing the Writer leaves
`power_sweep.lbd.writing` with everything that reached the file: all that was written except, at
most, the last half second (`flush_every`). A crash in the first half second of a measurement
can leave nothing measured in it. In Python and Julia an error inside the
`with` / `do` block does this by itself (the error goes on); in MATLAB call `w.abort()` in your
`catch`, as above.

LBD Viewer marks such a file **stopped before finishing** with a **Recover** button. From code:

=== "Python"

    <!-- no-check -->
    ```python
    lbd.recover("power_sweep.lbd.writing")      # -> power_sweep.lbd (or "power_sweep (2).lbd" if that exists)
    ```

=== "MATLAB"

    <!-- no-check -->
    ```matlab
    lbd.recover("power_sweep.lbd.writing");
    ```

=== "Julia"

    <!-- no-check -->
    ```julia
    LBD.recover("power_sweep.lbd.writing")
    ```

Recover copies what was written into an `.lbd` file (the same measurement: it keeps its id, and
its writer stays the program that measured; the file's `recovered_by` names the program that
recovered it), checks the copy and removes the `.writing` file (and its heartbeat). It refuses while the
measurement is still running.

- **Stopped while it was being finished.** A program stopped in the moment its Writer finishes
  the file leaves HDF5's "open for writing" mark in it, and every program refuses to open it:
  `lbd.load` says *"was being finished when its program stopped … lbd.recover … repairs that
  mark"*. The data is all there: Recover (in LBD Viewer or from code) clears the mark, as HDF5's
  `h5clear -s` does, and recovers everything. Rarely, HDF5 had written only part of the file's
  description in that moment: Recover then says so and keeps the file as it was.
- **Nothing measured yet.** A measurement on a growing axis stopped before its first point holds
  nothing: Recover says so, makes no file, and the `.writing` file can be deleted.

A file measured **on another computer** and synced here can't be known to have stopped (it may
still run there). LBD Viewer then offers **Recover a copy…**: `power_sweep (recovered).lbd`, with
everything it holds now, and the file being written is left as it is (removing it would travel
back through the sync). From code: `lbd.recover(path, keep=True)` (MATLAB `Keep=true`, Julia
`keep=true`). `recover(path)` does the same by itself, with a warning saying why, whenever the
heartbeat names another computer, names none, or can't be read: however old it looks. A sync
tool may deliver a heartbeat late and clocks differ, so its time never decides. Recover it on the
computer that measured, or delete it by hand once you know it stopped.

### A finished file that HDF5 still marks as open

A finished file can get HDF5's "open for writing" mark too: when a program is killed while it
changes the file in place (a label written by LBD Viewer or `set_labels`, a saved view, a file
opened with `lbd.open(path, "r+")`). Every program then refuses it; LBD says *"… was being changed
when its program stopped, so HDF5 still marks it as open for writing. Its data is most likely
intact: lbd.recover(…) (or Repair in LBD Viewer) repairs it."*

**Repair** (LBD Viewer: in the Library, Explore or Figure) or `recover("power_sweep.lbd")` from
any language repairs a copy beside the file, checks that it reads, and puts it in the file's
place (`keep=True` / `Keep=true`: as `power_sweep (repaired).lbd` beside it). It refuses while a
program still has the file open ("… close it there, then repair it"), or when the file changed
meanwhile. A file made by one `save` never gets the mark.

## Good to know

- The Writer doesn't replace a file unless asked: it refuses at once if `power_sweep.lbd` or
  `power_sweep.lbd.writing` exists, and if `power_sweep.lbd` appears while measuring, it saves as
  `power_sweep (2).lbd` with a warning.
- **To measure again under the same name**, give the mode `"w"`, as for opening a file to write:
  `lbd.Writer("power_sweep.lbd", mode="w")` in Python, `lbd.Writer("power_sweep.lbd", "Mode", "w")`
  in MATLAB, `LBD.Writer("power_sweep.lbd"; mode="w")` in Julia (the default is `"x"`: refuse).
  A stopped `power_sweep.lbd.writing` (and its heartbeat) is removed when the new measurement
  starts; `power_sweep.lbd` stays as it was until the new measurement finishes, and is then
  replaced, in every language: a crash before the finish leaves the old file. A measurement that
  may still run (on this computer, or one whose heartbeat names another computer or none) is
  never replaced: the Writer refuses, saying so.
- If another program still has the file open when the measurement ends, the Writer waits up to
  10 seconds, then says which program holds it; the complete file stays as `.writing`
  (Recover, or rename it).
- **Measure into a folder on this computer** (or a synced folder: the sync tool copies it).
  Writing while measuring onto a network share (NAS) isn't tested, and a dropped connection can
  damage the file; every language warns when the folder is on one (a mapped drive or
  `\\server\share` on Windows, an NFS or SMB mount on macOS and Linux). Measure locally and copy
  the file afterwards.
- **A full disk, a read-only file or a file another program holds** are said as such, in the
  same words in every language ("couldn't write sweep.lbd: the disk is full (200 kB free; 1.0 MB
  needed). Nothing was replaced."), and nothing is replaced.
- Tested on Windows; macOS and Linux are checked by the automatic tests.
- Files being written use the HDF5 1.10 format, readable by every HDF5 since 1.10 (MATLAB needs
  HDF5 1.10 or newer to write them).
- **Labels** (star, project, users, tags, comment) go on the Writer like on a dataset:
  `w.labels.tags.add("calibration")` (MATLAB `w.addTags("calibration")`, Julia
  `add_tags!(w, "calibration")`). Labels set before the first write are in the file from the
  start; labels set while measuring are written when it finishes, with the time they were set,
  so a label changed in LBD Viewer's Library during the measurement isn't undone.
- The same calls work without a Writer: `add_value` without data and `write` fill an
  `lbd.Dataset` in memory, which you `save` at the end.
- The rules for files being written are in the [file format](../format.md#7-files-being-written).
