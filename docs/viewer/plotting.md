# Plotting

In the **Figure** workspace, double-click a data file to plot it (from Explore: **Open in
Figure**). The View line at the top says what is shown ([Saving views](saving-and-exporting.md));
the controls are in folding sections on the left — **Data**, **Axes**, **Curves** (curve plots), **Annotations**, **Style** —
and the figure on the right. Only the controls scroll: the file's line (name, path, Open in Explore, Show in folder), the View line and the figure stay where they are (in a narrow window the figure is on top and the controls scroll under it). **File contents** (description, values, axes, metadata, as in the Library) is a panel of its own, closed until you open it: with room beside the figure, the round **‹** on the window's right edge opens it as a sidebar (drag its left edge to make it wider, **›** closes it); in a narrower window, the **▴ File contents** bar at the bottom opens it under the figure (drag its top edge). **Esc** closes it while the focus is in it. The figure is drawn to fit what is left; open or closed and its size are remembered in this browser. While a figure is drawn, *Drawing…* shows on it; notes about the plot are under it. Data and Axes start
open; the others remember whether you opened them.
Every change redraws the figure straight away. The same settings are available in Python as the
[plot spec](../styles/plot-settings.md) of [`lbd.plot.plot`][lbd.plot.plot].

## The controls

![The plot controls of a file with values on two axes and a single number](img/plot-controls.png){ width="340" align=right }

1. **Plot:** **Curves** (lines), **Scatter** (markers), **Heat map** (a colour map of a
   value with two swept axes) and the other plot types.
2. **Values:** tick several to draw them together, e.g. data and fit. A value measured over
   another axis (a noise spectrum over frequency next to a decay over delay) replaces the plot
   when you click it, on its own axis.
3. **Numbers:** the file's single numbers (values without axes) with their value, e.g.
   `T1 = 21 µs`. They are listed, not plotted.
4. **Axes:** which axis runs left to right.
5. **Log x / Log y:** logarithmic axes.
6. **Axes** section: a title, your own axis and colour bar labels, limits and ticks.
7. **Curves** section: one curve's colour, line or markers.
8. **Annotations** section: lines, text and marks on the figure.
9. **Style** section: the preset, the common settings (size, fonts) and changes for this file only.

The sections fold; a folded one says what it holds. Each is described below.

<div style="clear: both"></div>

### Data

| Control | Meaning |
|---|---|
| **Plot** | **Curves** draws lines. **Scatter** draws markers (see [below](#common-tasks)). **Heat map** draws a colour map of a value with at least two axes that have more than one point. **Matrix** draws cells with their numbers, **Bars** bars with labels, and **3D bars** a bar per cell; see [Plot types](explore.md#plot-types) for what each one is for. A **histogram** counts values: it is Explore's ([Histogram](explore.md#histogram)), since figures draw the stored numbers. |
| **Value**, **Columns**, **Rows** (Matrix) | Which value and which of its axes; complex values show **Re and Im** side by side, or the usual choices. **Numbers**, **Significant digits** and **Colour range** (**From the data**: 0 to 1 or −1 to 1 when the numbers have no unit and fit, otherwise Auto; or **0 to 1**, **−1 to 1**, **Auto**) set what the cells show. **Row sums** is in Explore only. |
| **Elevation**, **Azimuth** (3D bars) | The angle of the picture, in degrees; **Default angle** brings the style's back. A figure is a picture: there is no dragging here. |
| **Values**, **Groups**, **Bars in a group** (Bars) | What the bars are. **Bars** chooses Grouped or Stacked, **Values on the bars** writes each number at its bar. |
| **Values** | The values to draw (a heat map shows one). Tick several to draw them together; they share the horizontal axis. A value measured over other axes, or of a third unit on curves or bars, replaces the plot when you click it. A value the plot type can't draw (e.g. a matrix as bars, a single row as a heat map) is greyed out; point at it for why and which types can show it. With a value as the horizontal axis, only values on its axes can join. **Numbers** lists the file's single numbers with their value. A file with only single numbers shows the list instead of a figure, unless its saved view draws them as bars (as a script can save it with `lbd.set_plot`): then the figure is drawn, as `lbd.plot` draws it, and the numbers are listed beside it. The same list, with the same rules, as in Explore. |
| **left / right** (beside a ticked value, curves of two units) | The vertical axis the value is drawn on. **(by unit)**: the first value's unit on the left, the other on the right, as Explore draws them. Choosing a side moves the value's unit there and the other unit to the other side (nothing on the right is the same as **(by unit)**; a value you tick joins the side of its unit); with one unit, two values of very different sizes can each have their own axis. Saved as `right`. |
| **Axes: Horizontal** | Which axis runs left to right. For curves and scatter this can also be another **value** with the same axes: the two values are then plotted against each other, point by point. |
| **Axes: Vertical** (heat maps), **⇅** | Which axis runs bottom to top; ⇅ swaps the two. |
| **One curve per** | Curves of a 2-D value: one curve per point of this axis, e.g. one curve per power. A short axis gets a legend, a long one a colour bar. Choose **(one curve)** to draw one curve and pick the other axis's point with a slider instead. |
| **Complex values** | For complex values: magnitude, magnitude in dB (20·log₁₀), phase in radians or degrees, real part, imaginary part. For scatter also **I/Q plane**: real part against imaginary part, with equal scales. |
| **Colour by** | Scatter: colour the points by an axis (e.g. power) or by another value with the same axes. A short axis (e.g. the prepared state) gets one colour per point and a legend; a longer axis or a value gets a colour bar, with the style's fixed scales. |
| **Log x / Log y / Log right** | Logarithmic axes; **Log right** when values are on the right-hand axis. |

**Show points** (curves, under **Display**) puts a small dot, matplotlib's `.` marker, on every
stored point; its size is the style's marker size (`figure.axes.lines.marker_size_pt`), halved.
Its [plot setting](../styles/plot-settings.md) is `points` in `options`.

### Choosing a point on an axis that isn't drawn

![A slider with the box to type the axis value](img/slider.png){ width="340" align=right }

When a value has more axes than the plot shows, for example a power sweep drawn as a single
curve, you choose which point of the other axis to show:

1. **The slider** steps through the measured points (*point 1 of 13*). **‹** and **›** beside it
   move one point back or on (greyed out at the ends); hold one to walk through the points, as fast
   as the figure is drawn. A clicked slider also takes keys: **←** **→** one point, **Page Up** /
   **Page Down** bigger steps, **Home** / **End** the first and last point.
2. **The box** takes the axis value, in the unit the plots show for that axis (GHz for a
   frequency stored in Hz): type `-42` for Power in dBm and press Enter. It goes to the
   nearest measured point (−40 dBm) and shows that point's exact value. A value beyond the axis
   goes to its nearest end, with a note.

On a scatter plot each axis not drawn has a choice: **All of …** ticked, all its points go in; unticked,
it has a slider. A new scatter plot starts with a short axis with named positions as the colours, the
longest axis All and the others sliders: the same rule as `lbd.plot` (so a script and the viewer start
alike). A figure saved before this choice keeps drawing all its points.

A **variable sweep** (an axis group) is drawn as a heat map with its real coordinates: see
[Plot types](explore.md#plot-types). The `options` setting `cells` chooses `rows`, `nearest` or `smooth`.
As curves it is drawn on its real axes too, one curve per outer step: see
[A value as the horizontal axis](explore.md#a-value-as-the-horizontal-axis).

<div style="clear: both"></div>

### Fixed parameters

![A fixed parameter: an axis with one point](img/fixed-parameter.png){ width="340" align=right }

An axis with a single point was not swept: one power, one temperature. The viewer treats it as
a fixed parameter:

1. it is shown as e.g. *Power = −40 dBm (fixed)*, without a slider;
2. it is never chosen as the horizontal axis, vertical axis or "one curve per" by itself, so a
   1 × 401 value is drawn as curves, not as a heat map one row high.

You can still pick it explicitly.

<div style="clear: both"></div>

### Axes

Set a title, or replace the axis, right-hand axis and colour bar labels.

**Limits** set the range shown on each axis (x, y, the right-hand axis, the colour scale), and
**Ticks** put ticks at the values you list (`-20, -10, 0`). Both are typed in the units the axis
shows (e.g. GHz, mV) and saved in the data's own unit (Hz, V), so a saved range stays right when
the prefix shown changes. Leave a field empty for automatic. Beside each row: where its range comes
from — **automatic**, a **fixed scale** of the style (its range is shown in grey), or **this
plot**. A tick outside the range shown is left out; how ticks are written and how many there are
is set by the style. Units are added
automatically. Changes apply when you leave the field or press Enter. Math is allowed between
dollar signs, e.g. `$|S_{21}|$`.

### Style

| Control | Meaning |
|---|---|
| **Preset or the file's style** | What the figure's look starts from: the style saved in the file (or the preset it names, or the default), or a preset you pick. Edit presets on the [Styles page](styles-page.md). |
| **Width, Height, Font, Font size, Line width, Markers, Ticks, Grid, Colour map, DPI** | The settings most figures change, for this file only. Each says where its value comes from: **this file**, the **preset**, or the style **saved in file**; an empty field takes the value shown in grey. A number applies when you leave the field or press Enter (Esc puts the value back); one outside the setting's range is marked red, says the range when you point at it, and isn't used. DPI is the resolution of PNG and JPG exports (PDF and SVG are vector files; the preview doesn't change). |
| **Legend: Show, Where, Position** | **Show**: *automatic* (a legend with 2 entries up to Max entries, 6 unless All style settings says otherwise), *on* (whenever there is an entry, also one curve or many) or *off*. Its entries are the curves (and the points of a short colour axis) and each annotation with a label. **Where**: matplotlib's places inside the plot, or **outside right** / **outside top**, beside everything (a right-hand axis, a colour bar, the title): the plot gets smaller, the figure keeps its size. **Position across / up**: a point as parts of the plot area (0 0 bottom left, 1 1 top right; a little below 0 or above 1 is outside it) where the legend's Where corner sits; with *best*, its upper-right corner. Applied when you leave the fields or press Enter (the arrow keys nudge it by 0.01); empty: the place Where gives. Or **drag the legend on the figure** (the pointer shows ✥ over it): where you drop it fills in the position; Undo puts it back. The Curves section's **Legend: place and show → Style** opens this row. |
| **All style settings…** | Every [style setting](../styles/settings.md), in a window over the page, folded like matplotlib's own objects (figure → font, axes → frame, ticks, legend …). Beside each setting: where its value comes from (**built-in**, the **preset** or the style **saved in file**, or **this file**: the file's own settings, with your changes); an empty field takes the value below (shown in grey), numbers apply as in the Style section (when you leave the field or press Enter, only within their range), and **auto** lets LBD choose (e.g. a title as large as the font). **Search** keeps the settings that match (*tick*, *legend*); **Only changed** lists this file's. Click a setting's **this file ↺** to take the value below again. |
| **Style changes as JSON…** | This file's own [style settings](../styles/settings.md) (saved, with your changes), on top of the preset, in a [JSON window](#json-windows); delete a key to remove it. Example: `{"figure": {"font": {"size_pt": 9}}, "quantities": {"S21.db": {"vmin": -20, "vmax": 0}}}`. |


### Curves

For curves, a row per curve drawn: its **colour** (click the swatch; matplotlib's colours: `C1`,
`tab:red`, `#D55E00`), its **legend name**, its **line** and its **marker**. An empty field takes the
style's: the colour cycle, the curve's own legend text, the style's line (a curve on the colour
cycle never gets a colour you gave another curve: it takes the next free one). The legend, wherever
it is, shows each curve as it is drawn. Only what you set is
saved (plot setting [`curves`](../styles/plot-settings.md)); the section's title counts the curves
and how many you changed. With many curves the first 40 have a row; the others: the `curves`
setting in JSON.

A curve's settings belong to that curve: when it is no longer drawn (you untick its value, choose
another plot type, or another **One curve per** axis), they go with it, and **Undo** brings them
back.

### Annotations

Lines, text, arrows and shapes on the plot. The list says what each is, in the units shown;
**✎** changes a mark (its position, text, colour, legend name), **×** removes it.

**Add, then click on the figure:** **│ line** (one click: where), **─ line**, **▭ band** (two clicks:
its edges), **T text** (where), **→ arrow** (the point, then where its text goes), **(a) letter** (a
panel letter, top left; no click). **Esc** cancels. A position is saved in the data's own unit
(Hz, V), rounded to about a thousandth of the axis span, so a mark stays on the same data when the
prefix shown changes.

**Edit as JSON…** opens them all in a [JSON window](#json-windows): any matplotlib call too, e.g.
`[{"method": "axvline", "args": [7.0], "kwargs": {"ls": ":"}}]`. See
[Annotations](../styles/plot-settings.md#annotations).

**⚠ 'thesis' saved in this file differs from 'thesis' on this computer** (in the View line): the file
carries the style it was saved with, and the preset of that name here has other settings (a
different description alone doesn't count: it doesn't change the figure). Click it
to see each difference and choose which one draws: **saved in the file** (as it was saved) or **on
this computer** (an unsaved change; Save view keeps it).

These changes are not saved until you use **Save view**
([Saving views](saving-and-exporting.md)). Reloading or closing the browser tab while a Figure
tab has unsaved changes asks first (the browser's own question): a reloaded page shows the same
workspace, but not its open tabs or their unsaved changes. Closing such a Figure tab (its ×, **Close**,
**Close others** or **Close all**) asks first too: **Close without saving** drops the changes,
**Cancel** keeps the tab.

## Common tasks

| To show | Do this |
|---|---|
| Data and its fit together | Curves; tick both values under **Values**. |
| One curve per power | Curves; **One curve per** → Power. |
| A single power from a sweep | Curves; **One curve per** → *(one curve)*; then the slider or type the power. |
| A 2-D sweep as a map | Heat map; choose the horizontal and vertical axes. |
| Another value from the same file | Click it in **Values**: a value measured over other axes replaces the plot. |
| A decay over many decades of time | **Log x**. A noise spectrum: **Log x** and **Log y**. |
| Measured points against frequency | Scatter; Values = `T1`, Horizontal axis = `freq`. |
| Quadrature against in-phase | Scatter; Values = `Q`, Horizontal axis = `I`. |
| Readout I/Q blobs per prepared state | Scatter; Value = `IQ`, Complex values = I/Q plane, Colour by = `prep`. |
| Magnitude in dB | **Complex values** → Magnitude (dB). |

## Scatter

Scatter has the same **Colour by** and **All of …** as Explore, plus **Grid** and **Equal axes** (under
Display, as for curves; Equal axes starts off). In Figure, **Colour by** can also
be another value with the same axes. The histograms beside the plot are Explore's (they are computed;
figures draw the stored numbers).

A figure is exact: it always draws its markers, however many (above 5000 they are stored as a picture inside
SVG and PDF files). The points per pixel are only Explore's way of showing very many.

## Computed plots are Explore's

A figure draws the stored numbers. What computes new numbers from them is in Explore only: a
**Histogram**, a bar's statistic over **All** (**Bar shows**) and its **Error bars**, a matrix's **Row
sums**, the histograms beside a scatter plot. The Figure page doesn't offer them; a file whose saved
view uses one is drawn without it, with a message (the file keeps it, so Explore still shows it),
and **Open in Figure** from a histogram opens the file's figure and says why. To put a statistic in a
figure, compute it in Python and draw it with `lbd.plot`'s style: see the example
[Statistics and other computed plots](../examples/statistics_computed.md) (mean ± standard
deviation with error bars, a histogram).

## What happens when you change the plot type

A file's saved view was made for one plot: its plot type and its horizontal axis. Only
**another plot type** or **another horizontal axis** is another plot:

- The values, complex mode, log scales, title and each type's own options (Display) carry over.
- The saved axis, colour bar and right labels, annotations, limits, ticks and curve looks were
  made for the saved plot: they are left out, and a note under the figure names them ("The saved
  vertical label, annotations are for another plot: not shown"). With another plot type the saved
  axes, series, colours and slider positions are left out too: they start from the new type's
  defaults.
- Choose the saved type or axis again and everything comes back: a choice set back gives the
  saved view again (the View line says *saved in the file*, not *changed*).

**Other values are the same plot.** Ticking or unticking a value keeps the saved title, labels and
annotations; the same values in another order are the saved values. **Another complex mode**
(e.g. Phase instead of Magnitude (dB)) leaves out the saved vertical, right and colour limits and
ticks, which mean something else there, with a note; back in the saved mode they are used again.

**Save view** on another plot asks first and names what the file loses ("The saved vertical label,
annotations will be removed from the file"). `lbd.plot.plot` follows the same rule, so a script
and the viewer draw the same figure.

## Notes and errors under the figure

A **yellow note** means the figure was drawn but something was adjusted or ignored. For
example, the file names a style preset that doesn't exist on this computer, its saved view
refers to a value that was removed, or a log scale hides values ≤ 0. A title wider than the
figure is cut off at both ends (on screen and in every export): the note says so, and a shorter
title or a wider figure (Style: **Width**) fixes it.

Settings that can't work at all (an index out of range, an unknown axis) show a **red error**
instead.

When a change you just made can't be drawn, the red error says **This change can't be drawn**
and why, with **Undo it**. The figure and the controls stay as the last figure that could be
drawn, and your next change starts from that figure, so the refused change doesn't stay under
it. Undo (or **Undo it**) takes the refused change back.

## Zoom

| Option | Meaning |
|---|---|
| **Fit** | Shows the whole figure, its width and its height, in the room beside the controls (and the File contents panel, when open). |
| **100% (print size)** | Shows the figure at its real printed size, on a screen calibrated once in **⚙ → Display** (see [Print size](index.md#print-size-calibrate-the-screen)); it stays the real size at any browser zoom. On a screen not calibrated it says **100% (approximate)**: 96 pixels per inch, which is a different size on every screen. |
| **150 % / 200 %** | Enlarges it, from the same size. |

The figure's real size in mm is shown next to the zoom box.

## JSON windows

Settings written as JSON open in a window over the page, so the figure stays in view: drag it by
its title, size it by its edges or corners; it opens where you last left it. Without a mouse:
Tab to its title, then the arrow keys move it and Shift+arrows size it.

- **Apply** (or **Ctrl+Enter**) checks the text, and only then: first that it is JSON (no comments,
  no comma before a closing bracket, no key given twice), then the settings themselves. Each
  problem is marked at its line, and nothing is applied until all are fixed. Nothing is checked
  while you type.
- **Format** (or **Shift+Alt+F**, and every Apply) writes the JSON readably: two spaces, every
  object one key per line, a list of plain numbers or texts on one line when it fits the window's
  width (else one item per line), keys in the order you wrote them. Numbers are written as JSON
  writes them (`1e9` becomes `1000000000`). Lines are never wrapped: a long one scrolls sideways.
- **Ctrl+Space** suggests what can go where the cursor is: the style's settings (with what each
  does), matplotlib's settings in `rcparams`, and in annotations the targets (`on`) and the methods
  of each.
- **Esc** or **✕** closes the window; with text you haven't applied, it asks first (a second Esc
  closes without applying). Esc closes the suggestions or the search panel (**Ctrl+F**) first,
  and in a field of All style settings it puts the value back, the window staying open.
