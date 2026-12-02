# Reading, writing and keeping data safe

Measured data can't be measured again, so LBD's modules keep it safe while your programs read and
write files. This page is the one place for those rules: the kinds of file you meet, every way a
program opens or writes one, what LBD does to protect your data, and what it can't protect.
How to build, save and read a file is in [Save and read a file](save-and-read.md).

## The kinds of file

| File | What it is | Made by |
|---|---|---|
| `name.lbd` | A finished file: the measurement, its description, metadata, saved view and labels. | `save`, or a Writer when it finishes |
| `name.lbd.writing` | A measurement still being written, point by point. LBD Viewer shows it as it grows. It becomes `name.lbd` when the measurement finishes. | a Writer ([Writing while measuring](../getting-started/writing-while-measuring.md)) |
| `name.lbd.live` | The heartbeat beside a `.writing` file: how far the measurement is. Not part of the data. | a Writer |
| `name (2).lbd` | A second copy, kept when saving over `name.lbd` would have replaced a version another program wrote meanwhile. Both are kept. | `save` |
| `name.lbd.rescue` | Everything given to a `save` that couldn't make a valid file, kept as it was, to fix and save again. | `save` |

A measurement that stopped before finishing leaves its `.writing` file; `recover` makes it into a
finished file ([When it stops before finishing](../getting-started/writing-while-measuring.md#when-it-stops-before-finishing)).

## Measured data and everything else

A finished file holds two kinds of things:

- **Measured data**: the axes (their coordinates, units and element names, and the order of an
  axis group), each value's axes, unit and category names, and every measured point. These are
  what was measured, and LBD changes them only when you ask for it in so many words (below).
- **Everything else**: the title, description, metadata, saved view and labels. These change
  freely: they say *about* the data, and changing them never changes a number.

A point is *measured* when it holds a number. A point never measured holds `NaN` (for integer and
boolean values, its [measured mask](../getting-started/writing-while-measuring.md#points-not-measured)
says so), and filling it in later is not a change.

## Every way to read and write

`with` or not makes no difference to the rules: it only decides when an opened file is closed.

=== "Python"

    ```python
    import lbd

    with lbd.open("signal.lbd") as d:        # closed at the end of the block
        print(d.values["signal"].data[0, :3])
    d = lbd.open("signal.lbd")               # stays open until close()
    print(d.title)
    d.close()
    ```

=== "MATLAB"

    ```matlab
    d = lbd.open("signal.lbd");              % stays open until close
    disp(d.Title)
    d.close();
    ```

=== "Julia"

    ```julia
    using LBD

    LBD.open("signal.lbd") do d              # closed at the end of the block
        println(d.title)
    end
    ```

**Reading never changes a file:** `load`, `info`, `open` (read only by default), `labels`, and
reading a `.writing` file while it is measured (with a warning that it is still being written).

**Writing.** The names are Python's; MATLAB and Julia have the same functions under their own
names (`Overwrite=true` in MATLAB, `overwrite=true` in Julia):

| What your program does | What happens |
|---|---|
| `save` to a new name | Written. |
| `save` over an existing file, when only the title, description, metadata, saved view or labels differ | Written. |
| `save` over an existing file, adding a value or more points to an axis written one position at a time, with every measured number unchanged | Written: nothing measured changes. |
| `save` over an existing file when **measured data would change** (also another file that happens to have that name) | **Refused**, saying what would change and the two ways out. With `overwrite=True` it is written, and the file notes the edit. |
| `save` back to the file it was read from, after another program changed that file | Saved as `name (2).lbd`, with a warning: both are kept. |
| `open(..., mode="r+")`, then `save()` | The title, description, metadata and saved view are written into the file itself. |
| `open(..., mode="r+")`, then `save("other.lbd")` | A copy, piece by piece; over an existing file, as `save` above. |
| `open(..., mode="r+")`, then writing into **points never measured** | Written: filling isn't changing. |
| `open(..., mode="r+")`, then writing over **measured points** | **Refused.** `open(..., mode="r+", overwrite=True)` allows it, and the file notes the edit. |
| a Writer (measuring), default mode | Refuses a name that exists. |
| a Writer with `mode="w"` | Replaces the existing file with the new measurement when it finishes. This is a new measurement, not an edit. |
| `set_plot`, `set_labels`, `remove_labels` | Change only the saved view or the labels. |
| `recover` | Makes a stopped measurement into a finished file under a free name; never replaces one. |

The refusal says what would change and how to go on, e.g.:

> *signal.lbd already holds measured data, and this save would change it (values/signal). Save to
> a new name, e.g. d.save("signal fixed.lbd"), or if you mean to replace the measured data:
> d.save("signal.lbd", overwrite=True)*

## Changing measured data on purpose

Two common cases: a simulation you rerun under the same name until it is right, and a
correction you know is right. Write the permission once, in the call that saves:

=== "Python"

    ```python
    import lbd

    d = lbd.load("signal.lbd")
    d.values["signal"].data *= 2                 # measured numbers changed
    try:
        d.save("signal.lbd")                     # refused: signal.lbd would change
    except lbd.LBDError as e:
        print(e)
    d.save("signal doubled.lbd")                 # a new file: fine
    d.save("signal.lbd", overwrite=True)         # replaced on purpose; the edit is noted
    print(lbd.load("signal.lbd").edited)         # [{'when': ..., 'by': ..., 'changed': ['values/signal']}]
    ```

=== "MATLAB"

    ```matlab
    d = lbd.load("signal.lbd");
    d.write(voltage=1, signal=2 * d.Values.signal.Data(1, :));   % measured numbers changed
    try
        d.save("signal.lbd");                    % refused: signal.lbd would change
    catch e
        disp(e.message)
    end
    d.save("signal doubled.lbd");                % a new file: fine
    d.save("signal.lbd", Overwrite=true);        % replaced on purpose; the edit is noted
    disp(lbd.load("signal.lbd").Edited)
    ```

=== "Julia"

    ```julia
    using LBD

    d = LBD.load("signal.lbd")
    d["signal"].data .*= 2                       # measured numbers changed
    try
        LBD.save("signal.lbd", d)                # refused: signal.lbd would change
    catch e
        println(e)
    end
    LBD.save("signal doubled.lbd", d)            # a new file: fine
    LBD.save("signal.lbd", d; overwrite=true)    # replaced on purpose; the edit is noted
    println(LBD.load("signal.lbd").edited)
    ```

**The edit note.** Each change made on request is noted in the file, so nobody later mistakes
edited data for data as measured: when, by which program, and what changed
(`edited` in Python and Julia, `Edited` in MATLAB). The note goes with the data when the dataset
is saved under another name. LBD Viewer shows it with the file's details (*Data edited …*).
A file keeps at most the first 10 and the last 40 notes, and says how many were left out between
them.

## What LBD does to keep data safe

- **A save never leaves half a file.** It is written under a temporary name, forced to the disk
  and then renamed into place: a crash or a power cut leaves the old file or the new one, never
  half of one. A failed save leaves the old file untouched.
- **A save never replaces a version it didn't see.** When another program or LBD Viewer changed
  a file since your program read it, saving back keeps both (`name (2).lbd`).
- **A save never loses data.** A setting that can't be stored is left out and named, its text
  kept in the file; data that can't make a valid file goes to `name.lbd.rescue` ([If a save goes
  wrong](save-and-read.md#if-a-save-goes-wrong)).
- **Measured data changes only on request**, as above, and each such change is noted.
- **A measurement keeps what it measured.** A Writer puts each point into the file as it is
  measured; a crash loses at most the last moments, and `recover` makes the rest into a finished
  file ([Writing while measuring](../getting-started/writing-while-measuring.md)).
- **A file being measured is never replaced** by another Writer, from this computer or another.
- **LBD Viewer writes only labels, ids and saved views** into finished files, never measured data
  ([Edit data files](../viewer/settings.md#library)).

## What LBD can't protect

- **Other programs.** h5py, HDFView or any program that writes HDF5 files directly can change
  anything in a file; LBD's rules are in LBD's modules. Open files with LBD to keep them.
- **Copies and sync.** A sync tool or a shared folder decides which copy wins when two computers
  change the same file: [Several computers](../getting-started/several-computers.md).
- **Deleting.** A deleted or overwritten file is gone unless you have a backup. LBD Viewer moves
  files it deletes to the Recycle Bin (Trash).

## Next

[Change a file](change-a-file.md): its metadata, saved view and style, from your program.
