# Plot types

Each plot type Explore draws, what it is for, and the settings that belong to it. Back to
[Explore](explore.md).

**Plot** in the Data section chooses how the data is drawn: **Curves** (the default for a value
over one axis: lines, one per trace), **Heat map**, **Matrix**, **Bars**, **3D bars**,
**Histogram** and **Scatter**. A type that can't draw the chosen value is greyed, and says why. A
panel whose plot can't be shown keeps its **Plot type** and **Values** in the controls, under the
reason, so you can change what made it fail. Each type's own look options are under **Display**.

## Heat map

![A variable sweep as a map, each stored point in its own cell](img/explore_group_map.png)

A value on two swept axes, as colours. A *variable sweep* (an axis group, where the inner points
depend on the outer ones) is a map too, with its real coordinates. **Cells** chooses how:

- **Rows:** each outer point is a strip, and each stored point in it owns a cell reaching halfway
  to its neighbours. Nothing is drawn where nothing was measured.
- **Nearest point:** for scattered points, each pixel shows the nearest stored point inside their
  outline. There are no rows, so no cuts.
- **Smooth:** shaded between the points. These colours are worked out, not stored.
- **Automatic** takes Rows when most rows have a few points of their own.

On a variable sweep's map a cursor sits on a stored point and reads its own coordinates.

- Drawn as Rows, the cut along a step is that step's own points: **Show row as curve** shows it
  against its real coordinates (Frequency at that Voltage), and **Save row as .lbd…** writes its
  stored points.
- The cut across the steps takes the cursor's place in each step ("point 3 of each step"); a step
  without that point is left out.
- With **Nearest point** or **Smooth** these are greyed, and their tip says why.
- Operations aren't available on such a map yet; a sweep of more than two levels can't show or
  save its rows yet.

## Matrix

For the numbers themselves: a density matrix, a confusion matrix, a covariance. Each cell shows
its number, in dark or light text by the colour behind it, with row 0 at the top as in a matrix.
It needs two axes, or a value with a matrix in each data point; the other axes get sliders.

- **Columns** and **Rows** choose the axes. Their named positions name the cells; otherwise the
  axes' numbers do.
- **Numbers** turns the numbers off, and **Significant digits** sets them. All cells share one
  unit prefix, shown on the colour bar. Numbers are drawn up to 32 × 32; a larger matrix is drawn
  as cells, with a note. A number that doesn't fit its cell is left out until you zoom in.
- **Colour range:** Auto, 0 to 1, or −1 to 1 with white at zero. Numbers without a unit start on
  one of the last two when they fit, so matrices compare.
- **Complex values** start as **Re and Im** side by side, on one colour range; or the usual
  choices.
- A click selects a cell: its row, column and value are in the **Cursors** tab, as stored.

Operations that keep the shape work (not on Re and Im). There are no cuts, and panels don't share
their zoom: a matrix's columns are positions, not an axis.

## Bars

For few named positions, where a line between them would mean nothing.

| Data | Drawing |
|---|---|
| A value on one short axis | a bar per position, labelled by its named positions or numbers |
| A value on two short axes | **Groups** along the first; **Bars in a group** for the second |
| Several values on one axis | a bar per value in each group |
| A vector in each data point | a bar per element; the other axes get sliders |
| Several single numbers | one bar each, named by the value |

- Tick more **Values** to put them side by side; a value on other axes replaces what is shown.
- **Bars** chooses Grouped or Stacked; stacked bars pile positive numbers up from zero and
  negative ones down, and need one unit.
- **Values on the bars** writes each number at the end of its bar, unless the bars are too
  narrow.
- Every other axis is a slider, or ticked **All of …**: its points all go into each bar. **Bar
  shows** then chooses what of them: **Mean** (at first), **Median**, **Max**, **Min** or **Sum**.
  Empty points are left out, and the vertical axis says which (*Mean of |signal|*).
- **Error bars** (Display, while an axis is All) draws one standard deviation of each bar's
  numbers, up and down. **Standard deviation (N − 1)** is the sample's, the usual choice; **Standard deviation (N)**
  is of these numbers only. A clicked bar's read-out and Save as CSV give it too (columns ending
  `_sd` or `_sd_n`).
- **Complex values:** the usual choices, or **Re and Im**, two bars side by side.
- Two units get a second vertical axis; a third is refused, saying which.
- A click selects a bar: its group, name and value are in the **Cursors** tab. The
  **Horizontal** cursor is a level to compare the bars with. Zero is always on the vertical axis;
  **Log y** is under Display.

Operations that keep the shape work when the bars have one unit. There are no cuts.

## 3D bars

![3D bars of a matrix, Re and Im side by side](img/bars3d.png)

The data of [Matrix](#matrix), a bar per cell. Row 0 is at the back and column 0 on the left, so
from the default angle it reads like the matrix. Numbers below zero go down from zero.

- *Turning it:* drag on the plot; the server draws each new angle. **Elevation** and **Azimuth**
  show the angle and can be typed in; **Default angle** brings the style's back. The arrow keys
  turn by 5° (Shift: 15°); Home, 0 or **Reset view** (⟲) go back. The wheel zooms. Above 32 × 32
  bars a quicker picture is shown while turning.
- **Complex values** start as **Re and Im**, two pictures turning together on one vertical scale
  (side by side, or one above the other when the picture is narrow). **Height |z|, colour the
  phase** draws one, with a phase colour bar.
- Row and column labels that would overlap are thinned to every second, third … one.
- There are no cursor lines in 3D. A click picks the nearest bar top (where tops overlap, the one
  nearest you) and shows its row, column and value in the **Cursors** tab. A hidden bar can be read
  in Matrix.
- Up to 64 × 64; beyond that bars hide each other, and the Plot menu says so.

The angle is remembered with the view, and **Open in Figure** offers to take it along. There are
no cuts, limits or zoom box, and panels turn on their own; sliders still follow each other.
Operations that keep the shape work, as on Matrix.

## Histogram

![A histogram with one outline per group](img/explore_histogram.png)

Counts how many numbers fall in each bin: the value along x, the count along y. It answers "how
are these numbers spread?", for example repeated measurements at two settings, each making a peak
of its own.

- *Which numbers:* every axis is a slider (one step at a time) or **All** (all its points go
  in). One axis, or none, can be chosen under **Colour by**: an outline per step, with a legend,
  at most 32 steps. To start with, a short axis with named positions gives the colours, the
  longest axis is All and the others are sliders. A variable sweep's points are always all
  counted.
- *Several values* of the same unit are overlaid as outlines, on the same bins. A value of another
  unit is shown alone.
- **Draw:** filled **Bars** or an **Outline** (several series are always outlines).
- **Vertical axis:** **Count**, **Fraction** of each series, or **Density** (per unit of x, so the
  area is 1). Changing it counts nothing again.
- **Log y:** empty bins are left out.
- **Complex values:** complex numbers are counted after this choice (magnitude, phase …). The
  two-dimensional count of the I/Q plane is the operation **I/Q histogram**.

**Bins** (Display). Empty means *Auto*, chosen from the numbers:

- Freedman-Diaconis, at most 200 bins. Whole numbers in a range of at most 200 get a bin each,
  centred on the number (also when stored as decimals, as counts often are).
- Clusters (numbers further apart than a bin, with an empty bin between them) holding at least 5 %
  of the numbers each get their own width, and the finest is used.
- When a few numbers lie so far out that 200 bins couldn't show the rest, the bins cover the
  central 99 %; a note says how many are left out and how far the numbers run.
- When every number is the same, the bins span 1 % of it each way (0.5 for 0).

A number from 2 to 10000 gives that many bins, from the lowest number to the highest, so every
number is counted. Numbers that aren't finite are not counted, with a note. Zooming shows part of
the bins; it doesn't count again.

*Large data:* up to two million numbers are counted at once. More are counted in the background,
part by part (a first pass finds the bins, a second counts), so a file larger than memory works;
*Counting…* says how far. Moving a slider stops the old count. A result is kept, so going back is
immediate.

*Operations and equations* come first: the numbers counted are those after them. They work on
curves, so at least one axis must be All; the longest All axis runs along the curves, the next
makes a curve per step. The I/Q histogram makes a map, so it is refused here.

*Not the operation Histogram:* the [operation](operations.md) turns each trace into its counts, as
a curve or map to work on further. Both count in the same way.

*Cursors:* only a vertical cursor. It snaps to a bin and reads the bin's range and each series'
count and fraction; two cursors also give the count and fraction between them, end bins
included. **Save as CSV** writes each bin's low and high edge and a count column per series,
once the count is done. A figure draws stored numbers, so **Open in Figure** names the histogram
as not taken. Panels of histograms of the same quantity follow each other's zoom along x.

## Scatter

![A scatter plot with histograms beside it](img/explore_scatter.png)

A marker per point, for numbers whose relation matters more than their order.

| Horizontal | Vertical | Example |
|---|---|---|
| An axis | A value | the points of a variable sweep, as measured |
| A value | A value on the same axes | one quadrature against the other |
| Re | Im of a complex value (**Complex values**: I/Q plane) | the I/Q plane |

- *Which points:* as for a histogram, every axis not drawn is a slider or **All**, and **Colour
  by** gives one axis's steps a colour each. A new plot starts with a short axis with named
  positions as the colours, the longest axis All and the others sliders, and a complex value in
  the I/Q plane: so repeated shots at two settings start as two clouds, and the slider moves
  them. A view saved before this choice existed draws all its points.
- **Equal axes** (Display) gives both axes the same scale, so a circle looks like a circle: one
  stored unit is as long on both, also with other prefixes. It starts off; linear axes only.
  Zooming then shows at least the box drawn, widened to keep the scale.
- *Many points:* up to 200 000 points are drawn as markers. Above that, each pixel shows how many
  points are there (*Points per pixel*), with a note; a pixel with a single point stays visible.
  Groups mix their colours by each one's share of the pixel; colours from a long axis show the
  pixel's mean. Zooming counts again.
- *A file larger than memory:* its points are counted into the pixels part by part, in the
  background, and zooming counts again from the file. A cursor can't choose a point then, and
  Save as CSV can't list them; make some axes sliders to read points.
- *Cursors:* a click chooses the nearest point in view (measured in screen pixels) and reads its
  x, y and colour with its stored index, also above 200 000 points. Two cursors give the
  difference and mean. The arrow keys do nothing (there is no next point), and Max, Min and Peak
  aren't offered.
- **Histograms** (in the toolbar, key C): strips beside the plot count the points in view along x
  and along y, so zooming into a cloud shows its own histogram. Groups are outlines in their
  colours. On a log axis the bins are even in the logarithm. Hover a strip for a bin's range and
  count.
- **Side histograms: Bins** (Display, while they are shown): empty is *Auto*: each colour group
  gets its own bin width from its points in view (Freedman-Diaconis, or Sturges when the middle
  half of its points have one value), and the finest is used. When both axes have the same unit
  (the I/Q plane), both sides get the same width. A number from 2 to 100 gives that many bins on
  each side. For points counted from the file, Auto is 64 bins on each side. The choice is kept
  with the panel's Explore view, never in the data file.
- **Save as CSV** writes x, each value, the colour and each point's stored index.

## Named positions and data points

- An axis with *named positions* (format 1.2, e.g. a setting `off` or `on`) shows them instead
  of its numbers: as tick labels, in the legend, in cursor read-outs and on its slider. Type a
  name into the slider's box to go to it.
- A value with *categories* (its numbers stand for names: 0 `A`, 1 `B`) names its ticks (curves'
  vertical axis, a map's colour bar), the cursor's read-out and a CSV comment line; **Values &
  axes** lists them beside its label.
- A value whose *data points are vectors or matrices* (a vector `x, y, z`, a 2 × 2 covariance)
  opens as curves against the sweep: one per element of a vector, one per entry of a matrix
  (named `I·I`, `I·Q`, `Q·I`, `Q·Q`). Only the plot types that mean something for it are offered;
  the others are greyed in **Plot** with the reason:

    | Data point | Offered |
    |---|---|
    | vector | **Curves**; **Bars** (its elements at one sweep point); **Scatter**: one element against another (**Horizontal element**, **Vertical element**), coloured by the sweep |
    | matrix | **Matrix**; **3D bars**; **Curves** (one per entry) |
    | 3 or more dimensions | none: read them with `lbd.load` |

## A value as the horizontal axis

The horizontal axis can also be another value of the file with the same axes, for example a
frequency that differs from trace to trace. Each trace is then drawn at its own x. A value against
a value that isn't sorted is drawn point after point as stored, with a note; above 200 000 points
it is thinned for drawing, keeping the lowest and highest point of each stretch.

*Curves of a variable sweep* (two levels, where the inner points depend on the outer ones) are
drawn on their real axes:

- **Horizontal: the inner coordinate** (Frequency, chosen per Voltage): one curve per outer step,
  each with its own points and length. They start so; Voltage is **One curve per**, or a slider.
- **Horizontal: the outer axis** (Voltage): one curve per position inside a step ("point 3 of
  each step"); a step without that point is left out.
- **Horizontal: the position inside a step** ("Frequency (point in step)"), last in the list: the
  points of each step numbered 0, 1, 2 ….

A value with one number per outer step (a fitted width per voltage) can be shown beside it while
Voltage is horizontal, not against Frequency. Cursors read the stored points, and **Save as CSV**
writes each stored point once, in rows (a table with a column per x point is refused, saying
why). A sweep of three levels or more is drawn against the point number, with a note.

Next: [Reading values](reading-values.md).
