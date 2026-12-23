# Figure

**Figure** makes a file's figure to export, in its style: double-click a data file in Figure's
Files sidebar, or press **Open in Figure** in Explore. Every change redraws the figure at once.
The same settings are available in Python as the [plot settings](../styles/plot-settings.md) of
[`lbd.plot.plot`][lbd.plot.plot]: the controls and **View as JSON…** edit the same stored
settings, matplotlib's own wherever matplotlib has one.

The page has the file's line at the top, as in Explore (name, path, **Open in Explore**, 📂 show
in folder, **ⓘ** the file's contents, **⋯** the tab's menu),
then [the View line](#the-view-line) (with **View as JSON…** at its end), the controls in folding sections on
the left (**Data**, **Axes**, **Curves**, **Annotations**, **Style**) and the figure on the right. Only the controls
scroll; in a narrow page (below 900 px, when Explore's controls become a drawer) the figure is on
top and the controls scroll under it. **Data** and
**Axes** start open; the others remember whether you opened them. While a figure is drawn,
*Drawing…* shows on it; notes about the plot are under it, each once, in a box that folds
(*⚠ N notes about this plot*; it stays folded for that file until its notes change).

[The Inspector](#the-inspector) (the file's description and details, its values, axes, metadata
and labels) is a panel of its own beside or under the figure, the same as Explore's.

## The controls

![The plot controls of a file with values on two axes and a single number](img/plot-controls.png){ width="340" align=right }

1. **Plot:** **Curves**, **Scatter**, **Heat map** and the other plot types.
2. **Values:** tick several to draw them together, e.g. data and fit.
3. **Numbers:** the file's single numbers with their value, e.g. `T = 21 µs`. They are listed,
   not plotted.
4. **Axes:** which axis runs left to right.
5. **Log x / Log y:** logarithmic axes.
6. **Axes** section: a title, your own labels, limits and ticks.
7. **Curves** section: one curve's colour, line or markers.
8. **Annotations** section: lines, bands, text and arrows on the figure (matplotlib calls).
9. **Style** section: the preset, the common settings and changes for this file only.

A folded section says what it holds.

<div style="clear: both"></div>

## Data

| Control | Meaning |
|---|---|
| **Plot** | **Curves** draws lines, **Scatter** markers, **Heat map** a colour map of a value with at least two axes of more than one point, **Matrix** cells with their numbers, **Bars** bars with labels, **3D bars** a bar per cell: see [Plot types](plot-types.md). A **Histogram** is Explore's only, since figures draw the stored numbers ([below](#computed-plots-are-explores)). |
| **Values** | The values to draw (a heat map shows one); ticked values share the horizontal axis. A value along another axis of the same unit joins the curves along its own; one that can't join (other axes, or a third unit on curves or bars) replaces the plot when you click it. Untick every value and the plot is empty: nothing can be saved or exported until one is ticked again. A value the plot type can't draw is greyed out; point at it for why and which types can show it. With a value as the horizontal axis, only values on its axes can join. |
| **Numbers** | The file's single numbers with their value, as in Explore. A file of only single numbers shows the list instead of a figure, unless its saved view draws them as bars (`lbd.set_plot`): then the figure is drawn, and the numbers are listed beside it. |
| **left / right** (curves of two units) | The vertical axis a value is drawn on. **(by unit)**: the first value's unit on the left, the other on the right, as Explore draws them. Choosing a side moves the value's unit there and the other unit to the other side; with one unit, two values of very different sizes can each have their own axis. Saved as `right`. |
| **Axes: Horizontal** | Which axis runs left to right. For curves and scatter this can also be another value with the same axes: the two are plotted against each other, point by point ([A value as the horizontal axis](plot-types.md#a-value-as-the-horizontal-axis)). |
| **Axes: Vertical** (heat maps), **⇅** | Which axis runs bottom to top; ⇅ swaps the two. A variable sweep's map: the view's `lbd.heatmap.cells` chooses `rows`, `nearest` or `smooth` ([Heat map](plot-types.md#heat-map)). |
| **One curve per** | Curves of a 2-D value: one curve per point of this axis. A short axis gets a legend, a long one a colour bar; an axis of named points (`elements`) always gets a legend of its names, and past the style's colours its curves take the colours again with dashed, dotted … lines. **(one curve)** draws one curve, with a slider for the other axis. With several values, each value with other axes than the first has its own **One curve per**; changing one leaves the others. |
| **Curves shown** | With **One curve per**: which of its curves are drawn (a matrix's entries by name: I·I, I·Q …). An axis of named points shows each number with its name. Click one to show it alone, Ctrl-click or its box to add or remove one, Shift-click for a run; **All** and **None**. One list for each axis when the values have different ones. The choice stays while its curves are plotted, also when you tick another value. Kept with **Save view** (plot setting `select`). |
| **Complex values** | Magnitude, magnitude in dB (20·log₁₀), phase in radians or degrees, real part, imaginary part. For scatter also **I/Q plane**: real against imaginary part, with equal scales. |
| **Colour by** | Scatter: colour the points by an axis or by another value with the same axes. A short axis gets a colour per point and a legend; a longer one or a value gets a colour bar, with the style's fixed scales. |
| **Log x / Log y / Log right** | Logarithmic axes; **Log right** when values are on the right-hand axis. |
| **Value**, **Columns**, **Rows** (Matrix) | Which value and which of its axes; complex values show **Re and Im** side by side. **Numbers**, **Significant digits** and **Colour range** (**From the data**: 0 to 1 or −1 to 1 when the numbers have no unit and fit, otherwise Auto; or **0 to 1**, **−1 to 1**, **Auto**). **Row sums** is Explore's only. |
| **Elevation**, **Azimuth** (3D bars) | The angle, in degrees: matplotlib's `view_init`, saved as `kwargs.view_init`; **Default angle** brings the style's back. A figure is a picture: there is no dragging here. |
| **Values**, **Groups**, **Bars in a group** (Bars) | What the bars are. **Bars** chooses Grouped or Stacked, **Values on the bars** writes each number at its bar. |

**Display** (curves; scatter has Grid and Equal axes):

- **Grid** is the style's `axes.grid`, and **Show points** puts a small dot, matplotlib's `.`
  marker, on every stored point: the style's `lines.marker`. Both are style settings of this
  file, the same as **Grid** and **Markers** in the [Style](#style) section, so a tick here
  changes them there too.
- **Equal axes** is the view's `axes.aspect: "equal"` with `axes.adjustable: "datalim"`: one
  stored unit as long both ways, on linear axes only. It starts off; a value it can't show (an
  `aspect` of 2, set in JSON) is shown as *set in JSON* and kept until you tick it.

**From plugins** (only with a plugin on that offers something for this plot type): a plugin plot
type's own options, the options plugins add to this plot type (a tick each) and the drawing
additions (**+ Add drawing…**); see [Plugins](plugins.md#plot-types-and-drawing-from-plugins).

### Choosing a point on an axis that isn't drawn

![A slider with the box to type the axis value](img/slider.png){ width="340" align=right }

When a value has more axes than the plot shows, you choose which point of the other axis to show:

1. *The slider* steps through the measured points (*point 1 of 13*). **‹** and **›** move one
   point (greyed out at the ends); hold one to walk through the points, as fast as the figure is
   drawn. A clicked slider takes ← → (one point), Page Up / Page Down and Home / End.
2. *The box* takes the axis value, in the unit the plots show (GHz for a frequency stored in
   Hz): type `-0.42` and press Enter. It goes to the nearest measured point and shows that
   point's exact value; a value beyond the axis goes to its nearest end, with a note.

On a scatter plot each axis not drawn is **All of …** (all its points go in) or a slider. A new
scatter plot starts with a short axis with named positions as the colours, the longest axis All
and the others sliders, as `lbd.plot` does. A figure saved before this choice keeps drawing all
its points.

<div style="clear: both"></div>

### Fixed parameters

![A fixed parameter: an axis with one point](img/fixed-parameter.png){ width="340" align=right }

An axis with a single point was not swept: one voltage, one temperature. The viewer treats it as
a fixed parameter:

1. it is shown as e.g. *Voltage = −0.5 V (fixed)*, without a slider;
2. it is never chosen as an axis or "one curve per" by itself, so a 1 × 401 value is drawn as
   curves, not as a heat map one row high. You can still pick it explicitly.

<div style="clear: both"></div>

## Axes

A title (`axes.title`), and your own axis, right-hand axis and colour bar labels (`axes.xlabel`,
`axes.ylabel`, `right_axes.ylabel`, `kwargs.colorbar.label`). Math is allowed between dollar
signs, e.g. `$|S_{21}|$`.

- *A label left empty is automatic*: the value's label with its unit as drawn; the field shows
  it in grey (*automatic, with GHz*). *Typed text is the whole label*: units aren't added, and a
  note under it says which unit the axis shows now (the prefix can change with the data or the
  style).
- **Limits** set the range shown on each axis (x, y, the right-hand axis, the colour scale):
  `axes.xlim`, `axes.ylim`, `right_axes.ylim`, `mappable.clim`.
- **Ticks** put ticks at the values you list (`-20, -10, 0`), with your own texts if you like:
  `axes.xticks` with `axes.xticklabels` (whole: no unit added). As in matplotlib, typed ticks may
  widen the range when no limits are set. How ticks are written and how many there are otherwise
  is the style's.
- Both are typed in the units the axis shows (GHz, mV) and saved as the file's numbers (Hz, V),
  so a saved range stays right when the prefix changes. An empty field is automatic.
- Beside each row: where its range comes from: **automatic**, a **fixed scale** of the style (its
  range in grey), or **this plot**.

Changes apply when you leave the field or press Enter.

### Log axes: Log x and Log y

**Log x** and **Log y** (in the **Data** section) make the horizontal or vertical axis
logarithmic (`axes.xscale`, `axes.yscale`); **Log right** the right-hand axis
(`right_axes.yscale`). Values of 0 or below can't be shown on a log axis: a note under the figure
says so. A log axis over less than a decade gets a few plain ticks
([the ticks LBD chooses](../styles/scales-and-units.md#the-ticks-lbd-chooses)).

## Curves

A row per curve drawn: its **colour** (click the swatch; matplotlib's colours: `C1`, `tab:red`,
`#D55E00`), its **legend name**, its **line** and its **marker**. An empty field takes the
style's: a curve on the colour cycle never gets a colour you gave another curve. Only what you
set is saved (the plot setting [`lines`](../styles/plot-settings.md#lines-each-curves-look):
matplotlib's Line2D properties); the section's title counts the curves and how many you changed.
With many curves, the first 40 have a row; the others: `lines` in **View as JSON…**.

A curve's settings belong to that curve: when it is no longer drawn (you untick its value, or
choose another plot type or **One curve per** axis), they go with it, and **Undo** brings them
back. **Legend: place and show → Style** opens the [Legend](#legend) row.

## Annotations

Lines, bands, text, arrows and shapes on the plot: matplotlib calls, the view's
[`calls`](../styles/plot-settings.md#calls). The list says what each is, in the units shown;
**✎** changes its positions and common arguments (text, colour, legend name) in a small form,
and every other argument of the call stays as it is; **×** removes it.

*Add, then click on the figure:*

| Button | The call | Clicks |
|---|---|---|
| **│ line** | `axvline` | where the vertical line goes |
| **─ line** | `axhline` | where the horizontal line goes |
| **▭ band** | `axvspan` | its left and right edges |
| **▬ band** | `axhspan` | its bottom and top edges |
| **T text** | `annotate` | where the text goes |
| **→ arrow** | `annotate` with an arrow | the point, then where its text goes |
| **(a) letter** | `annotate` in parts of the plot | none: a panel letter, top left |

Esc cancels. A call's positions are saved as the file's numbers (Hz, V), so it stays on its data
when the prefix changes; its look is written into the call's `kwargs` (a dotted line or a light
band in the style's frame colour as it is when you add it). On a plot type that doesn't take
clicks (3D bars), the buttons are greyed out: add calls with **Edit as JSON…**.

**Edit as JSON…** opens them all in a [JSON window](#json-windows): any matplotlib call too, e.g.
`[{"method": "axvline", "args": [7e9], "kwargs": {"linestyle": ":"}}]`, with its numbers in the
file's numbers.

## Style

| Control | Meaning |
|---|---|
| **Preset or the file's style** | What the figure's look starts from: the style saved in the file (or the preset it names, or your default), or a preset you pick. Each style name is listed once; your default is marked *(default)*, the style saved in the file *· saved in the file*. Only when the file's saved style differs from the preset of that name here are there two of that name: *· saved in the file* and *· your preset now* (or *· LBD's*, or the plugin's), with the same words as the View line's ⚠ under the list. When the preset the file names isn't here, the list says so (*No preset 'thesis' here.*). A plugin's preset shows its title, the name views and scripts use (`lbd-demo.print`) as its tooltip. Edit presets on [Styles](styles-page.md). |
| **Width (mm)**, **Height (mm)**, **Font**, **Font size (pt)**, **Title size**, **Axis label size**, **Line width (pt)**, **Markers**, **Marker size (pt)**, **Point size (pt)**, **Frame width (pt)**, **Ticks**, **Grid**, **Colour map**, **Property cycle**, **DPI (PNG/JPG)** | The settings most figures change, for this file only, in LBD's words and units over matplotlib's settings (the Width field writes `figure.figsize` in inches; **Point size** is the diameter of scatter's `s`, an area): the same fields as the Styles page's **Common** group; only those of the plot type are shown. Each says where its value comes from: **this file**, the **preset**, the style **saved in file**, or **matplotlib**; an empty field takes the value in grey. A number applies when you leave the field or press Enter (Esc puts it back); one outside its range is marked red and isn't used. A stored value a field can't show is shown as *set in JSON* and kept until you change the field. DPI is the resolution of PNG and JPG exports. |
| **Legend**: **Show**, **Where**, **Frame**, **Text size**, **Position** | See [Legend](#legend). |
| **All style settings…** | Every [style setting](../styles/settings.md), in a window over the page: **Common** first, then every [matplotlib setting](../styles/rcparams.md) by group, the arguments of LBD's calls (`kwargs`), LBD's own choices and the fixed scales. Each has its help (matplotlib's words, or LBD's where matplotlib has none) and where its value comes from (**matplotlib**, **built-in**, the **preset**, or the style **saved in file**); a setting a style can't set shows *not allowed* or *set by LBD*, with why. **Find a setting** keeps the matching settings; **Only changed** lists this file's; the [bar, **×** and **↶**](styles-page.md#edit-it) of a row say what this file sets and what isn't saved yet, as on the Styles page. |
| **Style changes as JSON…** | This file's own [style settings](../styles/settings.md), on top of the preset, in a [JSON window](#json-windows); delete a key to remove it. Example: `{"rcparams": {"font.size": 9}, "quantities": {"signal.db": {"vmin": -20, "vmax": 0}}}`. |

### Legend

- **Show:** *automatic* (a legend with 2 entries up to Max entries, 6 unless All style settings
  says otherwise), *on* (whenever there is an entry) or *off*. Its entries are the curves (and the
  points of a short colour axis) and each annotation with a label.
- **Where:** matplotlib's places inside the plot (`legend.loc`), or *outside right* / *outside
  top*, beside everything (a right-hand axis, a colour bar, the title): matplotlib's figure
  legend, `kwargs.legend.loc`. The plot gets smaller, the figure keeps its size.
- **Frame** and **Text size**: `legend.frameon` and `legend.fontsize`.
- **Position:** *drag the legend on the figure* (the pointer shows ✥ over it) to put it where you
  drop it: the point is matplotlib's `kwargs.legend.bbox_to_anchor` (parts of the plot area), with
  `legend.borderaxespad: 0`, and Position shows it. **Clear** removes both, and the legend goes
  back where Where puts it; Undo works too.

## The View line

Above the controls, the View line says what is shown: **View: saved in the file**, **automatic**
(the *automatic view*: nothing is saved in the file, so LBD chooses the plot; also when the
file's saved view was made by an older LBD, which isn't read) or **from Explore, panel 2**, with
*changed* or *not saved*. **Look:** names what
draws it: the preset (`'thesis'`), or the style saved in the file (`'thesis' (saved in the
file)`). **↶ / ↷** undo and redo; **Save view**, **Back to saved view** and **Remove saved view**
are described in [Saving views and exporting](saving-and-exporting.md#saving-a-view-into-the-file).

**⚠ 'thesis' saved in this file differs from 'thesis' on this computer:** the file carries the
style it was saved with, and the preset of that name here has other settings (a description alone
doesn't count). Click it to see each difference and choose which one draws: **saved in the file**
or **on this computer** (an unsaved change; Save view keeps it).

A figure that came from Explore with **Open in Figure** shows what was taken; the question that
button asks is in [Explore and Figure](explore.md#explore-and-figure).

### View as JSON…

**View as JSON…** (at the View line's end; *JSON…* in a narrow page) opens the whole view in a [JSON window](#json-windows):
`"lbd_view": 2`, LBD's data choices and matplotlib's settings, every number in the file's numbers
([Plot settings](../styles/plot-settings.md)). It is the same view the controls edit: an edit in
either changes both, and **Apply** checks the whole view by drawing it. Use it for what no control
offers, such as another Axes property (`"axes": {"facecolor": "0.95"}`) or every curve's look.

Changes are kept only with **Save view**. Reloading or closing the browser tab with unsaved
changes asks first (the browser's own question); a reloaded page shows the same workspace, not its
open tabs. Closing such a Figure tab (its ×, **Close**, **Close others**, **Close all**) asks too:
**Close without saving** or **Cancel**.

## The Inspector

The Inspector shows the file's contents in tabs, the same panel as Explore's (without its
**Cursors**):

- **About:** the whole description (*No description* when there is none), then when it was
  created, the writing program (and the one that recovered it, if any), its size and format (*file
  format 1.2, read by LBD Viewer 2.0.0 (it reads file formats up to 3.0)*: see
  [Versions and compatibility](../getting-started/concepts.md#versions-and-compatibility)), its id
  (with a copy button) and the matplotlib the view was saved with. A saved view or style made by
  an older LBD gets a line saying it isn't read.
- **Values & axes:** a **Values** table (name, label, unit, axes, shape, type) and an **Axes**
  table (name, label, unit, points, first and last value). Each folds (its count shows while it is
  folded); folding one keeps it folded for every file, here and in Explore.
- **Metadata:** a tree (large arrays summarized), with a box to find in it.
- **Labels:** as in the [Library](labels.md).
- A plugin that is on may add a tab after these, here, in Explore or both: what the plugin says
  about the open file. Turning the plugin off removes the tab.

![The Inspector beside the figure](img/file-contents.png)

1. *The Inspector* beside the figure, on its **About** tab: drag its left edge to widen it.
2. **›** closes it.

- It starts closed, so the figure has the room; **ⓘ** in the file's head opens it on **About**,
  the tag button on **Labels**. Closed, it is a slim bar with **‹** and its tabs.
- It lies along the window's edges, as Explore's, by the same rule: in a page area of 1100 px or
  more at the right, from the file's line down to the window's bottom. In a narrower one at the
  bottom, along the window's bottom edge: under the figure, at the right of the controls (they
  keep the whole height); below 900 px, where the controls go under the figure, the whole width
  under both. At the bottom **▴** opens it; drag its top edge. Double-click the edge for the
  default size; with the focus on the edge the arrow keys resize it. Moved from one place to the
  other (the window resized), it stays open or closed, on its tab, with the size chosen there.
- In a short window (below about 480 px of page area) at the bottom it starts folded to its bar,
  so the figure keeps its room.
- Esc closes it while the focus is in it. The figure is drawn to fit what is left; whether it is
  open, its tab and its size are remembered in this browser (the Figure page's apart from
  Explore's).

## Common tasks

| To show | Do this |
|---|---|
| Data and its fit together | Curves; tick both values under **Values**. |
| One curve per voltage | Curves; **One curve per** → Voltage. |
| A single voltage from a sweep | Curves; **One curve per** → *(one curve)*; then the slider or type the voltage. |
| A 2-D sweep as a map | Heat map; choose the horizontal and vertical axes. |
| Another value from the same file | Click it in **Values**: a value measured over other axes replaces the plot. |
| A decay over many decades of time | **Log x**. A spectrum over decades: **Log x** and **Log y**. |
| Fitted numbers against a setting | Scatter; Values = the fitted value, Horizontal axis = the setting. |
| One quadrature against the other | Scatter; Values = `Q`, Horizontal axis = `I`. |
| Complex points per group | Scatter; Value = the complex value, Complex values = I/Q plane, Colour by = the group's axis. |
| Magnitude in dB | **Complex values** → Magnitude (dB). |

## Scatter

Scatter has the same **Colour by** and **All of …** as Explore; in Figure, **Colour by** can also
be another value with the same axes. A figure always draws every marker (above 5000 they are
stored as a picture inside SVG and PDF files); the points per pixel and the side histograms are
Explore's.

## Computed plots are Explore's

A figure draws the stored numbers. What computes new numbers from them is in Explore only: a
**Histogram**, a bar's statistic over **All** (**Bar shows**) and its **Error bars**, a matrix's
**Row sums**, the histograms beside a scatter plot. A file whose saved view uses one is drawn
without it, with a message (the file keeps it, so Explore still shows it), and **Open in Figure**
from a histogram opens the file's figure and says why. To put a statistic in a figure, compute it
in Python and draw it with `lbd.plot`'s style: see
[Statistics and other computed plots](../examples/statistics_computed.md).

## What happens when you change the plot type

A file's saved view was made for one plot: its plot type and its horizontal axis. Only *another
plot type* or *another horizontal axis* is another plot:

- The values, complex mode, log scales, title, the other looks of `axes` and each type's own
  choices carry over.
- The saved axis, colour bar and right labels, calls (annotations), limits, ticks, Equal axes and
  curve looks were made for the saved plot: they are left out, and a note names them ("The saved
  vertical label, annotations are for another plot: not shown"). With another plot type the saved
  axes, series, colours and slider positions are left out too.
- Choose the saved type or axis again and everything comes back (the View line says *saved in the
  file*, not *changed*).

*Other values are the same plot:* ticking or unticking a value keeps the saved title, labels and
annotations; the same values in another order are the saved values. *Another complex mode* leaves
out the saved vertical, right and colour limits and ticks, with a note; back in the saved mode
they are used again.

**Save view** on another plot asks first and names what the file loses ("The saved vertical
label, annotations will be removed from the file"). `lbd.plot.plot` follows the same rule, so a
script and the viewer draw the same figure.

A file can hold a saved view or style an older LBD made, which this LBD doesn't read (File
contents says so). **Save view** replaces it, so it asks first, naming what the older LBD saved,
and says afterwards what it replaced.

## Notes and errors under the figure

- A *yellow note:* the figure was drawn but something was adjusted or ignored (the file names a
  preset that isn't on this computer, its saved view names a value that was removed, a log scale
  hides values ≤ 0). A title wider than the figure is cut off at both ends, on screen and in every
  export: the note says so.
- A *red error:* settings that can't work at all (an index out of range, an unknown axis).
- **This change can't be drawn**, with **Undo it**: the change you just made can't be drawn. The
  figure and the controls stay as the last figure that could be, and your next change starts from
  there.
- **A plugin this figure uses was turned off**: the figure can't be drawn without a plugin you
  turned off meanwhile. The last figure stays, your unsaved changes too (there is nothing to undo),
  and it is drawn again when the plugin is on.

## Zoom

| Option | Meaning |
|---|---|
| **Fit** | The whole figure, in the room beside the controls (and the Inspector, when open). |
| **100% (print size)** | The figure at its real printed size, on a screen calibrated once ([Settings → Display](settings.md#display)), at any browser zoom. On a screen not calibrated it says **100% (approximate)**: about 96 pixels per inch, also at any browser zoom ([Not calibrated](settings.md#print-size-calibrate-the-screen)). |
| 150 % / 200 % | Enlarges it. |

The figure's real size in mm is shown next to the zoom box.

### See the figure at its printed size

1. Calibrate this screen once: **⚙ Settings** → **Display** → hold a card against the bar and
   **Save for this screen** ([the steps](settings.md#print-size-calibrate-the-screen)).
2. Choose **100% (print size)** in the zoom box. The figure is then as large as it will be on
   paper, at any browser zoom.

## JSON windows

Settings written as JSON open in a window over the page, so the figure stays in view: drag it by
its title, size it by its edges; it opens where you last left it. Without a mouse: Tab to its
title, then the arrow keys move it and Shift+arrows size it.

- **Apply** (Ctrl+Enter) checks the text: first that it is JSON (no comments, no comma before a
  closing bracket, no key given twice), then the settings. Each problem is marked at its line, and
  nothing is applied until all are fixed. Nothing is checked while you type.
- **Format** (Shift+Alt+F, and every Apply) writes the JSON readably: two spaces, one key per
  line, a list of plain numbers or texts on one line when it fits, keys in your order. Numbers are
  written as JSON writes them (`1e9` becomes `1000000000`). Long lines scroll sideways.
- **Ctrl+Space** suggests what can go where the cursor is: the style's settings, matplotlib's
  settings in `rcparams`, and in calls the targets (`on`) and each one's methods.
- Esc or × at its top right closes the window; with text you haven't applied, it asks first (a second Esc
  closes without applying). Esc closes the suggestions or the search (Ctrl+F) first; in a field of
  All style settings it puts the value back.

Next: [Saving views and exporting](saving-and-exporting.md).
