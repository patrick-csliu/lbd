# Getting data out

Saving what Explore shows as CSV, a cut as a new `.lbd` file, or a picture. Back to
[Explore](explore.md).

Each panel has a ⤓ **Data** menu in its toolbar; the same entries are in the plot's right-click
menu.

## Save as CSV

**Save as CSV…** writes the numbers the panel shows into a new `.csv` file; the data file is not
changed. The dialog's choices (the last ones used are kept):

| Choice | Options |
|---|---|
| **Numbers** | **as shown** (complex mode, operations and equations applied) · **as shown + stored** (each shown column followed by the file's own numbers) · **stored** |
| **How much** | **what the panel shows** (all chosen traces, every point, at the slider's position) · **the zoomed range** · **the whole file** (below) |
| **Layout** | **one data point per row** · **table (matrix)**, for 2-D data: a map, or curves of a series |
| **Panels** | **this panel** · **all panels with the same axes**: one file, a column per panel; panels on other axes are left out, and the next step names them |

Numbers are always in the units stored in the file (Hz, not GHz: nothing rounded); the header
names each column's unit. Point at a choice for what it does. A choice that can't be made for this
panel is greyed, and says why (for example the stored numbers after an FFT).

1. **Next** shows what will be written: the size (*About 48 MB: 1 010 101 rows × 3 columns*), the
   columns, and warnings: above 100 MB, and when Excel would open only part of the file (more than
   1 048 576 rows or 16 384 columns). **Back** returns to the choices.
2. **Save…** opens the system's Save dialog in the data file's folder, with a name filled in; it
   asks before replacing a file. On a computer without a Save dialog, the name is typed in the
   dialog and the file goes next to the data file.
3. A large file is written part by part, with a progress bar and **Cancel saving**. A file being
   replaced stays as it was until the new one is complete; a disk that fills up stops it, says so,
   and leaves no part file behind. The saving is also listed in **Jobs** in the status bar, with
   its progress and **Stop**, so you can follow it from any page.

A scatter plot with more points than this computer can hold is saved too: its points are read from
the file a block at a time, one per row (x, the value, the colour; without the stored indices).

### The whole file

**The whole file** saves every point of every slider position as stored, like converting the
file to CSV. It is also **Save the whole file as CSV…** in the file's **⋯** menu, and **Save as
CSV…** in the Library's right-click menu.

- A table holds one group of values on the same axes. A file with values on different axes (`u(A)`,
  `v(A, B)`, `t(C)`) lists the groups (*v (A, B): 10 100 rows*); choose one, and save again for
  another.
- Its columns are the axes, then the values (a complex value: `signal_re`, `signal_im`; a data
  point of several numbers: a column each); a variable sweep gives each point its coordinates.
- Single numbers and the file's metadata are in the comments. A file bigger than memory is read
  part by part.

### What the file looks like

The comments name the data file and its *id* (the measurement's identity, the same when the file
is moved or copied; also `made from:` when it was made from another), so a CSV found later can be
traced back to its `.lbd` file: [Find a file by its id](library.md#find-a-file-by-its-id).

One data point per row (the coordinates, then the values):

```text
# voltage,freq,signal
# LBD export: sweep.lbd, 2026-11-01 14:03, LBD 2.0.0
# id: 0192d4e2-7b3a-7c1e-9f2a-1c2b3d4e5f60
# complex mode: db (for signal)
# numbers as shown; stored units
# after: subtract mean (along x)
# columns: voltage: Voltage (V); freq: Frequency (Hz); signal: |signal| − mean (dB)
-0.5,6990000000,-0.512
-0.5,6990100000,-0.52
```

A table (matrix): the first row holds the horizontal axis, the first column the traces (or the
other way round, as chosen); the corner is `nan`, so the whole file is numbers:

```text
# table: rows = voltage: Voltage (V), columns = freq: Frequency (Hz), cells = signal: |signal| (dB)
# the first row holds the columns' coordinates, the first column the rows'; the corner is nan
nan,6990000000,6990100000
-0.5,-0.512,-0.52
-0.4,-0.509,-0.517
```

Reading it back in Python (the names come from the first line):

<!-- no-check -->
```python
a = np.loadtxt("sweep_signal_db.csv", delimiter=",", encoding="utf-8")
t = np.genfromtxt("sweep_signal_db.csv", delimiter=",", names=True, encoding="utf-8")
t["freq"], t["signal"]
```

Excel and Origin read the file too (`,` between columns, `.` as decimal point; in Excel with
another decimal sign, use **Data → From Text/CSV**). The same table comes from a script with
[`lbd.plot.table`](../python/plotting.md#as-numbers-a-csv-table).

## Save a cut as .lbd

**Save row as .lbd…**, **Save column as .lbd…** (maps) and **Save trace as .lbd…** (curves), in
the plot's right-click menu (by keys: Shift+F10 or the Menu key on the plot), write the line
through cursor 1 as a new `.lbd` file, asking where with the system's Save dialog.

- It holds the stored data (complex values stay complex), its axis and units.
- Its metadata says where it came from: the source file, and the index and value of each fixed
  axis (`cut_from`, `cut_index`, `cut_at`; the source's own metadata under `source_meta`).
- The name proposed says where the cut is, e.g. `sweep – Voltage = -0.5 V.lbd`.
- The source file is not changed, and an existing `.lbd` file is never replaced.

A cut after an operation that makes new points (an average, an FFT) can't be saved: see
[Cursors after operations](operations.md#cursors-after-operations). To save a cut as CSV instead:
[Take a cut out](reading-values.md#take-a-cut-out).

## Copy picture

**Copy picture** puts a PNG of the panel on the clipboard, to paste into slides, a chat or notes;
**Save picture as PNG…** saves it with the system's Save dialog. Two choices in the same menu
decide what it holds (the last ones used are kept):

- **Picture as on screen (cursors, cuts)** or **Picture of the plot only**;
- **Picture of this panel** or **Picture of all panels**, as laid out.

It is the picture on screen, at the screen's resolution: a quick look to share, not a figure for
print. For a figure at its real size, in the file's style, use **Open in Figure** and its **Copy
picture** or **Export** ([Saving views and exporting](saving-and-exporting.md)). Where the
browser can't put pictures on the clipboard, **Save picture as PNG…** saves the same picture.

Next: [Figure](plotting.md).
