# Reading values

Cursors, cuts and max, min and peak: reading exact numbers off a plot in Explore. Back to
[Explore](explore.md).

![Two cursors on a map, with its cuts](img/reading.png)

1. *The row* through cursor 1, on the map's horizontal axis.
2. *The column* through cursor 1, on the map's vertical axis.
3. **Cursor 1** (red) on a cell, **cursor 2** (blue), and the range between them.

Under the plot are their values, and the differences and means between them. The inspector's
**Cursors** tab has the same and more: the cursor type, typed positions, Max · Min · Peak and the
cuts.

## Place a cursor

| Do | What happens |
|---|---|
| Click | Cursor 1 on the nearest stored point of the nearest trace (curves), or on the cell (maps). |
| Shift+click | Cursor 2: a range, shaded, with the differences (Δ) and means. |
| Drag a cursor | Moves it. A cursor on a trace stays on that trace. |
| Alt+click or drag | A free position, not on the data; the read-out gives the nearest stored value. |
| Type a position in the **Cursors** tab | The cursor goes to the nearest stored point. A prefix is fine: `5.12 GHz`. |
| A | Switches the active cursor (1 ↔ 2); so does a click on a cursor's mark. |
| ← → | Moves the active cursor one stored point (Shift: 10). |
| ↑ ↓ | Curves: the next or previous trace; maps: one row. |
| Esc | Removes the cursors (with **Undo**). |

Cursor 1 is red and cursor 2 blue, each with a white edge and its number in a small round badge.
The **×** beside cursor 2 in the **Cursors** tab removes it alone; **Remove cursors** removes
both, with Undo. To switch the cursors off, click the chosen cursor type again (or press K): a
click on the plot then does nothing, and the cursors, cuts and values are hidden until you choose
a type again. Every key: [Keys](index.md#keys).

## What the numbers are

Cursors sit *on the stored data*: every number shown is the value stored in the file, with its
index ("stored at freq[4031], trace[12]"), as plotted (a complex value shown in dB reads in dB).

- Two cursors on nearly the same number get as many digits as tell them apart ("5.000000002
  GHz", "5.000000007 GHz").
- The difference of two levels (dBm, dBV …) is in dB: −10 dBm and −12.8 dBm differ by 2.8 dB.
- Numbers get a unit prefix by the plots' rule: only the units on its list get one (5120310000 Hz
  reads 5.12031 GHz); others are shown as stored (0.75 mm, 1500 counts), very large or small ones
  in scientific notation. A table has one prefix per column. The rule:
  [which units get a prefix](../styles/scales-and-units.md#which-units-get-a-prefix).
- After an operation, a cursor reads the value as shown and, while each shown point is still one
  stored point, the stored value too: see [Operations](operations.md#cursors-after-operations).

## Cursor types

In the **Cursors** tab:

- **Crosshair** (the default): a point of one trace, or a cell.
- **Vertical:** a line at one x. On curves the tab lists *every visible trace's value there*, in
  the file's order, the cursors' traces in bold; with two cursors, both and the Δ per trace.
- **Horizontal:** a line at one height. On curves the tab lists *where each trace crosses it*
  (up to 10 crossings per trace, or *doesn't cross*); two crossings give their distance, such as
  the width of a peak at half its height.

**Every trace at the line** (curves): a dot marks where the line meets each trace (point at one
for its trace and number). **Values at the line** says how they are read: **Interpolated** (the
default) straight between the two neighbouring stored points, so every row is exactly at the line
(marked ≈), or **Nearest stored point**, each at its own place. **Copy** puts the table on the
clipboard; **Save as CSV…** saves it. Untick it to read only the cursor's own trace. It works up
to 20 visible traces ([**Every trace at a cursor line, at most**](settings.md#explore)) and for
curves that fit in memory; above that a note says so.

**Move both cursors together** (with two cursors): dragging either, or the arrow keys, moves
both by the same amount; each stays on its own trace, and both stop at the data's edge.

## Max, min and peak

**Move cursor 1 to:** **Max**, **Min** or **Peak** (the point farthest from the median: a dip or
a spike, whichever stands out more). Where they search follows the cursors, and the line under
the buttons says it:

| Cursors | On a map | On curves |
|---|---|---|
| none | what is in view | what is in view, every trace shown |
| one vertical line | its column (the cut beside the map), in view | cursor 1's trace, in view |
| one horizontal line | its row (the cut above the map), in view | cursor 1's trace, in view |
| one crosshair | its row and its column: the best of both | cursor 1's trace, in view |
| two cursors | between them: two vertical lines, the band between; two horizontal lines, the band between; two crosshairs, their rectangle | between them on x, on cursor 1's trace |

They search the stored data, not the picture. Peak's median is that of what is searched (along a
cut: that cut's values). Keys: M, N, P for cursor 1; with Shift, cursor 2 (searching as if it
weren't there: by cursor 1 alone).

## Cuts

On a map, the row and the column through the cursor are drawn above and beside it, on exactly the
map's axes, and follow the cursor while you drag it. Their value axis fits the part in view; when
a cut has more points than pixels, each pixel shows its lowest and highest value. With two
cursors each cut shows two curves, in the cursors' colours. Hover a cut to read it. **Cuts** above
the plot (or C) turns them off.

Drag in a cut to move a cursor along one direction only: in the cut above the map across (its y
stays), in the cut beside it up and down (its x stays); a click there moves it there. It moves the
cursor whose mark in that cut is nearest the mouse, snapped to the stored data as a drag on the
map. A vertical line moves in the cut above only, a horizontal line in the cut beside only; the
pointer shows ↔ or ↕ where a drag would move a cursor. **Move both cursors together** applies.
A scatter plot's side histograms show counts, not cuts: they don't move cursors.

To cut at a given position, type it in the **Cursors** tab; the cuts move there.

## Take a cut out

To save the cut through a map as a file of its own:

1. Click the map where the cut should go (cursor 1 on that cell; or type its position in the
   **Cursors** tab).
2. Right-click the plot → **Save row as .lbd…** or **Save column as .lbd…**.
3. Choose where in the Save dialog. The new `.lbd` file holds the stored numbers of that row or
   column, with its axis and units, and in its metadata the file and position it came from
   ([more](data-out.md#save-a-cut-as-lbd)).

The other ways to take a cut out:

- **Show row as curve** / **Show column as curve** in the plot's right-click menu (**Row as
  curve** / **Column as curve** in the **Cursors** tab) shows it as a curve in the same tab;
  **◂ Back to the map** returns.
- **Save row as CSV…**, **Save column as CSV…** (maps) and **Save trace as CSV…** (curves), in
  the **Cursors** tab, save the line through cursor 1, through the steps of
  [Save as CSV](data-out.md#save-as-csv); its comments say where it lies. *all panels with the
  same cut* puts the panels cut along the same axis in one file, a column each.
- **Save trace as .lbd…** (curves, the plot's right-click menu) saves the trace through cursor 1
  the same way.

Next: [Operations and equations](operations.md).
