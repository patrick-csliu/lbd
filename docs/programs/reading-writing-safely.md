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
| `name.lbd.live` | The heartbeat beside a `.writing` file: whether the measurement still runs, and how far it is. Not part of the data. | a Writer |
| `name (2).lbd` | A second file, kept when the name was taken: saving back over a version another program wrote meanwhile, or a Writer or `recover` finding the name in use. Both are kept. | `save`, a Writer, `recover` |
| `name (recovered).lbd`, `name (repaired).lbd` | A copy that `recover` made, leaving the original as it is. | `recover` |
| `name.lbd.rescue` | Everything given to a `save` that couldn't make a valid file, kept as it was, to fix and save again. | `save` |
| `~name.lbd.….tmp`, `name.lbd.finishing` | Temporary files a program stopped during a save or a Writer's finish can leave behind. LBD Viewer offers to move old ones to the Recycle Bin ([Files left after a program stopped](../viewer/library.md#files-left-after-a-program-stopped)). | a stopped program |

A measurement that stopped before finishing leaves its `.writing` file; `recover` makes it into a
finished file ([When it stops before finishing](../getting-started/writing-while-measuring.md#when-it-stops-before-finishing)).

## Measured data and everything else

A finished file holds two kinds of things:

- *Measured data*: the axes (their coordinates, units and element names, and the order of an
  axis group), each value's axes, unit, type and category names (and the shape and element names
  of its data point), and every measured point. This is what was measured, and LBD's modules
  change it only when you ask for it explicitly (below).
- *Everything else*: the title, description, metadata, display names (labels of axes and
  values), saved view and labels. These change freely: they describe the data, and changing them
  never changes a number.

A point is *measured* when something was written there. A point never measured holds `NaN` (for
integer and boolean values, its
[measured mask](../getting-started/writing-while-measuring.md#points-not-measured) says so; a `NaN` your program wrote counts as never measured too), and filling it in later is not
a change.

## Every way to read and write

*Reading never changes a file:* `load`, `info`, `open` (read only by default), `labels`, and
reading a `.writing` file while it is measured (with a warning that it is still being written).

*Writing.* The names are Python's; MATLAB and Julia have the same functions under their own
names (`Overwrite=true` in MATLAB, `overwrite=true` in Julia). `open(..., mode="r+")` opens a
file to change it in place without loading it
([Large files](../getting-started/large-files.md#changing-an-opened-file-moder)); a *Writer* writes a measurement point by point while it is measured.

| What your program does | What happens |
|---|---|
| `save` to a new name | Written. |
| `save` over an existing file, when only the title, description, metadata, display names, saved view or labels differ | Written. |
| `save` over an existing file, adding a value, or more points to an axis after its old ones (the points already there, and their data, unchanged) | Written: nothing measured changes. |
| `save` over an existing file when *measured data would change* (also another file that happens to have that name) | *Refused*, saying what would change and the two ways out. With `overwrite=True` it is written, and the file notes the edit. |
| `save` over a file that can't be read as an LBD file | *Refused*; `overwrite=True` replaces it. A finished file HDF5 still marks as "open for writing": `recover` repairs it. |
| `save` back to the file it was read from, after another program changed that file | Saved as `name (2).lbd`, with a warning: both are kept. |
| `open(..., mode="r+")`, then `save()` | The title, description, metadata, saved view and labels are written into the file itself. |
| `open(..., mode="r+")`, then `save("other.lbd")` | A copy, piece by piece; over an existing file, as `save` above. |
| `open(..., mode="r+")`, then writing into *points never measured* | Written: filling isn't changing. |
| `open(..., mode="r+")`, then writing over *measured points* | *Refused.* `open(..., mode="r+", overwrite=True)` allows it, and the file notes the edit. |
| a Writer (measuring), default mode | Refuses a name that exists. |
| a Writer with `mode="w"` | Replaces the existing file with the new measurement when it finishes. This is a new measurement, not an edit. |
| `set_plot`, `set_labels`, `remove_labels` | Change only the saved view or the labels. |
| `recover` | Makes a stopped measurement into a finished file under a free name; repairs a finished file HDF5 still marks as "open for writing", checking the copy before it takes the file's place. |

`with` or not makes no difference to these rules: it only decides when an opened file is closed.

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

    lbd.load("signal.lbd").save("trial.lbd", overwrite=True)   # a copy to try this on (made again each run)
    d = lbd.load("trial.lbd")
    d.values["signal"].data[0] = 0               # the first trace set to zero: measured numbers changed
    try:
        d.save("trial.lbd")                      # refused: trial.lbd would change
    except lbd.LBDError as e:
        print(e)
    d.save("trial fixed.lbd", overwrite=True)    # a new name (overwrite: when run again)
    d.save("trial.lbd", overwrite=True)          # or replaced on purpose; the edit is noted
    print(lbd.load("trial.lbd").edited)          # [{'when': ..., 'by': ..., 'changed': ['values/signal']}]
    ```

=== "MATLAB"

    ```matlab
    lbd.load("signal.lbd").save("trial.lbd", Overwrite=true);  % a copy to try this on (made again each run)
    d = lbd.load("trial.lbd");
    d.write(voltage=1, signal=zeros(1, numel(d.Axes.freq.Data)));    % the first trace (position 1) set to zero
    try
        d.save("trial.lbd");                     % refused: trial.lbd would change
    catch e
        disp(e.message)
    end
    d.save("trial fixed.lbd", Overwrite=true);   % a new name (Overwrite: when run again)
    d.save("trial.lbd", Overwrite=true);         % or replaced on purpose; the edit is noted
    disp(lbd.load("trial.lbd").Edited)
    ```

=== "Julia"

    ```julia
    using LBD

    LBD.save("trial.lbd", LBD.load("signal.lbd"); overwrite=true)   # a copy to try this on (made again each run)
    d = LBD.load("trial.lbd")
    d["signal"].data[1, :] .= 0                  # the first trace set to zero: measured numbers changed
    try
        LBD.save("trial.lbd", d)                 # refused: trial.lbd would change
    catch e
        println(e)
    end
    LBD.save("trial fixed.lbd", d; overwrite=true)   # a new name (overwrite: when run again)
    LBD.save("trial.lbd", d; overwrite=true)     # or replaced on purpose; the edit is noted
    println(LBD.load("trial.lbd").edited)
    ```

*The edit note.* Each change made on request is noted in the file, so nobody later mistakes
edited data for data as measured: when, by which program, and what changed
(`edited` in Python and Julia, `Edited` in MATLAB). The note goes with the data when the dataset
is saved under another name. LBD Viewer shows it with the file's details, as **Data edited**.
A file keeps at most the first 10 and the last 40 notes, and says how many were left out between
them.

## What LBD does to keep data safe

- *A save to a file name never leaves half a file.* It is written under a temporary name, forced
  to the disk and then renamed into place: a crash or a power cut leaves the old file or the new
  one, never half of one. A failed save leaves the old file untouched.
- *A save back never replaces a version changed meanwhile.* When another program or LBD Viewer
  changed a file since your program read it, saving back keeps both (`name (2).lbd`).
- *A save never loses data.* A setting that can't be stored is left out and named, its text
  kept in the file; data that can't make a valid file goes to `name.lbd.rescue` ([If a save goes
  wrong](save-and-read.md#if-a-save-goes-wrong)).
- *Measured data changes only on request*, as above, and each such change is noted.
- *A measurement keeps what it measured.* A Writer puts each point into the file as it is
  measured; a crash loses at most the last moments, and `recover` makes the rest into a finished
  file ([Writing while measuring](../getting-started/writing-while-measuring.md)).
- *A file being measured is never replaced* by another Writer, from this computer or another.
- *LBD Viewer writes only labels, ids, saved views, metadata and plugins' results you save* into finished files, never
  measured data ([Edit data files](../viewer/settings.md#library)).
- *A small change is made completely, or not at all*: a label, a saved view, or anything LBD Viewer writes. A full disk, a program
  that is stopped or a power cut leaves the old file or the new one. Python (`set_labels`, `remove_labels`, `set_plot`) and LBD
  Viewer first keep what they will replace in a small **undo note** in LBD's own folder on this computer; after a stop, the
  next time LBD opens the file or LBD Viewer starts, the old file is put back, with a message. MATLAB and Julia change a copy
  that then takes the file's place.

## What LBD can't protect

- *A file you opened to change.* With `open(..., mode="r+")`, `write` and `save()` write into the file itself, as often and as
  much as you like, so there is no undo note. A program stopped at such a moment can leave, in a file a Writer made, HDF5's "open
  for writing" mark, which `recover` repairs ([A finished file that HDF5 still marks as
  open](../getting-started/writing-while-measuring.md#a-finished-file-that-hdf5-still-marks-as-open));
  a power cut at that moment can damage the file. Keep a copy of a file you change this way. LBD refuses to write when the disk is full.
- *Labels of a large file from MATLAB or Julia.* A file over 200 MB, or one without room for a copy beside it, is changed
  itself, with the same risk as above. Use LBD Viewer or Python for those.
- *A file on a network drive half changed by another computer.* Its undo note is on that computer: start LBD Viewer there.
- *Other programs.* h5py, HDFView or any program that writes HDF5 files directly can change
  anything in a file; LBD's rules are in LBD's modules. Write files with LBD to keep them.
- *Copies and sync.* A sync tool or a shared folder decides which copy wins when two computers
  change the same file: [Several computers](../getting-started/several-computers.md).
- *Deleting.* A deleted or overwritten file is gone unless you have a backup. LBD Viewer moves
  files it deletes to the Recycle Bin (Trash).

## Next

[Change a file](change-a-file.md): its metadata, saved view and style, from your program.
