# Explore

**Explore** is where you look at data: zoom in, read exact values, step through traces, switch
between curves and maps. A double-clicked data file opens here. For a figure to export, use
**Figure** (one click away, see [Explore and Figure](#explore-and-figure)).

![The Explore workspace: numbered parts](img/explore.png)

1. **Workspaces:** **Library**, **Explore** and **Figure**. Each has its own tabs; a file can be
   open in Explore and in Figure at once.
2. **Tabs** of the files open in Explore. A single click on a file shows it in a *preview* tab (in
   italics), which the next single click replaces; a double-click keeps it open. Right-click a tab
   to close it, open it in Figure or in a new page; **⋯** at the end lists every tab.
3. **The controls**, in three folding sections (cards, as on the Figure page, each with its
   **?** help): **Data** (the plot type, the values, the axes,
   one curve per …, complex values, a slider for each other dimension, which traces), **Display**
   (scales, colours, and each plot type's own look) and **Processing**
   ([operations and equations](operations.md)).
4. **The panel's toolbar:** its name, **Follow the data** (see
   [below](#when-the-data-changes-follow-the-data)), ⟲ reset the view, ⇔ type the limits,
   ✂ cuts (maps, once there is a cursor), ⤓ data ([Getting data out](data-out.md)) and **⋯** (mouse and keys,
   duplicate or remove the panel).
5. **The cursors' values**, under the panel's title: see [Reading values](reading-values.md).
6. *The plot.* Zoom, pan and click on it: see [Moving around](#moving-around).
7. *The Inspector:* **About** (the file's description and details), **Cursors** (every number,
   typed positions, Max / Min / Peak), **Values & axes** (the file's tables, each folding),
   **Metadata** (with a box to find in it) and **Labels** (as in the [Library](labels.md); a file
   outside the Library's folders has none). It is the same panel as the Figure page's
   ([The Inspector](plotting.md#the-inspector)); here it starts open, on **Cursors**. **ⓘ** in the
   head opens **About**.

The header holds the title, the path (its copy button copies it), **Open in Figure**, 📂 show in folder,
**ⓘ** file info, the tag button (labels) and **⋯** (**Use as Library picture**, **Save the whole
file as CSV…**, **Reset all**). **?** above the panels (or on a plot) lists every mouse action and
key.

## Moving around

| Do | What happens |
|---|---|
| Turn the mouse wheel | Zooms around the mouse. Shift: only horizontally; Alt: only vertically. |
| Wheel over an axis' numbers | Zooms only that axis. With a right-hand axis, left and right zoom together. |
| Drag an axis' numbers | Moves only that axis. |
| Double-click an axis' numbers | Shows all of that axis; the other keeps its zoom. |
| Drag with the left button | Zooms to the box drawn. A flat box zooms one axis. |
| Drag with the right or middle button | Moves the view. |
| **Reset view** (⟲), 0 or Home | Shows all the data. **Follow the data** stays as it was. |
| Double-click **Reset view** (⟲) | Shows all the data and turns **Follow the data** on. |
| Click | Puts cursor 1 on the data: see [Reading values](reading-values.md). |
| Right-click | A menu: cursors, Max, Min, Peak, cuts, saving a cut, **Show everything**. |
| **Limits** (⇔): *from … to* for **Horizontal** / **Vertical** | Shows exactly that range, in the axis' unit; an empty box means "to the end of the data". With a right-hand axis: **Left** and **Right**, which move together. |
| Esc | Closes what is open (help, limits); with nothing open, removes the cursors (**Undo** in the message). |

While you zoom or pan, the data is drawn at half resolution; once the mouse rests, the sharp
picture follows. Every picture's axes match its data. Pictures are drawn by the same engine as the
figures, so Explore and Figure look alike. Every key: [Keys](index.md#keys).

### When the data changes: Follow the data

An operation, a slider, other traces or new data from a measurement change what is drawn.
**Follow the data** in the panel's toolbar says what the view does then:

- *On* (pressed): all of the new data is shown, and a map gets a colour range made for it.
- *Off:* the view stays exactly as it is, and a map keeps its colours (a colour means the same
  number as before), so you can compare before and after. Other numbers from an operation or
  equation get their own colour range.

Zooming, panning or typing **Limits** turns it off. **Reset view** (⟲) or 0 shows all the data and
leaves the switch as it is; a double-click on ⟲ turns it on. A double-click on the plot does
nothing (its first click places a cursor).

| Change | The view |
|---|---|
| Log / linear scale, **⇅** swap the axes, another plot type | always shows all of the new data |
| A new `x =` or `y =` equation | always shows that axis whole; the other axis keeps its zoom |
| Another value, axis, slider position, traces, complex mode, a plot type's own choices, an operation, new data while measuring | **Follow the data** decides |
| Looks only: colour map, Show points, Grid, values on the bars, digits | never moves the view |

"All of the data" is the data *as shown*, after the panel's operations and equations. With the
switch off, a change of only an axis's unit prefix (5 V becomes 5000 mV) converts the view, so the
same data stays in view; a change of quantity (an FFT turns time into frequency) keeps the old
numbers: press ⟲.

Cursors are removed when an axis shows another quantity (FFT, Normalize, another value in another
unit), and the line under the plot says why; when only the unit prefix changes they stay, their
numbers converted. How a new panel starts: [**When the data changes**](settings.md#explore).

## Choosing traces

Under the controls, a list shows each position of the axis that makes the traces: **Curves
shown** (one curve per …) or *Rows in the map*. While every trace is shown, the list is folded
under its title ("all 4001"); click the title to open it.

- Click a value: only that trace. Shift+click: every trace from the last one clicked to this one.
  Ctrl+click (⌘ on macOS) or the box: add or remove one.
- **All** and **None** at the top.

In a map, rows you leave out stay *empty, in their place*: the vertical axis always tells the
truth.

## Several values: panels

![Four values of one measurement in four panels, with one cursor](img/panels.png)

A measurement often records several *values* at each point (two quadratures and a magnitude, an
amplitude and a phase) over its swept *axes*. A file opened for the first time shows its first
value; [**Panels for a new file**](settings.md#explore) can give it a panel per value instead, up
to six. Single numbers never get a panel.

1. **+ Panel ▾** adds a panel for a value; **Open all** at its end adds one for every value not
   shown yet, up to six (a note names those left out). The two layout icons put the panels *side
   by side* or *stacked*.
2. *The active panel* is outlined: click in a panel (or press 1 … 6). The controls are its own
   ("Panel 2: Q"): plot type, values, operations, equations, scales and colours.
3. *A panel's title bar:* drag it to move the panel; **×** removes it; right-click it (or **⋯**)
   for **Move left**, **Move right**, **Duplicate panel** (the same value twice, for example with
   and without an operation) and **Remove panel**.
4. **Values** in the controls: tick one to add it to the active panel (untick all and the panel is empty), drag one onto a panel (or
   onto the bar above the panels for a new panel), right-click one for **Show in a new panel** or
   **Show only this value here**.
5. **Sync** above the panels: which panels follow each other
   ([below](#sync-panels-that-follow-each-other)).

*Two units in one panel:* a value in another unit than the panel's first goes on a right-hand
axis, labelled in its colour, its curves dashed. Both axes zoom together. A panel shows two units
at most: show a third in another panel. With operations or equations the panel has one axis, named
for all its curves (*dValue/dTime*; the legend names each curve); a note says when values of
different units share it.

### Sync: panels that follow each other

Four toggles each link one thing between the panels that have it in common; turning one on lines
the other panels up with the active one.

| Toggle | Links | Between panels with |
|---|---|---|
| **x** (on) | zoom and pan along the horizontal axis | the same horizontal axis (label and unit) |
| **y** (off) | zoom and pan along the vertical axis | the same vertical unit (curves) or vertical axis (maps) |
| **sliders** (on) | the step of an axis that isn't drawn | a slider of the same axis |
| **cursors** (on) | the cursors' positions (each panel reads its own value there) | the same horizontal axis |

- *x and y:* with four panels against time, two in mbar and two in K, **x** zooms all four
  horizontally; **y** zooms the two mbar panels together and the two K panels together. Panels
  are matched by the axis and its unit as stored in the file: every panel draws the file's
  numbers, so two panels of one frequency stored in Hz follow each other also when one shows GHz
  and the other MHz (a quantity stored in kPa and one stored in Pa don't). A title bar says why
  one doesn't follow, with the axes as drawn ("x not synced: Frequency (GHz), not Time (µs)").
  On curves, y matches by unit only.
- *sliders:* a signal measured over three axes and shown as a map of two has a slider for the
  third. With **sliders** on, every panel with a slider of that axis shows the same stored step
  (the 5th is the 5th in the others), so two values are always compared at the same setting.
  Switch it off to show, say, two steps of one value side by side.
- *cursors* are apart from **x**: zoom four panels to one time range but put a cursor on each
  one's own drop (x on, cursors off), or read every panel at one time while each keeps its zoom
  (x off, cursors on). While they are synced, a click puts the cursor at that x in every panel
  with the same horizontal axis, each on its own data; the clicked panel leads. The **Cursors**
  tab lists the other panels' values there. **Max**, **Min** and **Peak** search the active panel
  and move every cursor.

*Stepping through a slider:* **‹** and **›** beside a slider move one point (greyed at the ends);
holding one walks on, one point per new picture. A clicked slider takes ← → (one point), Page Up
/ Page Down and Home / End; after clicking the plot, [ and ] move the first slider. An axis of
named positions shows them on its slider; type one into its box to go there.

## Scales, colours and limits

- **Scales:** **Log x**, **Log y**, and for maps a log colour scale. Values of 0 or below can't be
  shown on a log scale; a note counts them.
- **Colour** (maps): a colour map (*viridis*, *plasma*, *magma* and *cividis* are even to the
  eye; *gray*; *RdBu* for values around zero; *twilight* for phases, which wrap around),
  **Invert**, and the **Colour range** (empty: from the data).
- **Colour range over** (maps with a slider): **All slices** (the default) takes the range over
  every slider position, so a colour means the same number at every step; **This slice** gives
  each position its own range. All slices is of the numbers as shown, worked out once in the
  background (the Colour section says how far) and kept while the viewer runs. Typed limits win
  over both; with one end typed, the other comes from the choice. The colour bar's prefix comes
  from every slice too.
- **Contrast** (maps): a histogram of all the map's values with the colour range as two lines.
  Drag a line to move that end, or between them to move the range. **Auto** leaves out 0.5 % of
  the cells at each end, **Full** spans every value, **Style** goes back to the style's range.
- **Complex values:** magnitude, dB, phase in radians or degrees, the phase *unwrapped* (its 2π
  jumps along the horizontal axis removed), real or imaginary part.
- **Several cells per pixel** (maps): see [Large data](#large-data).

## Grid and Equal axes on curves

**Grid** (Display, Curves and Scatter) draws grid lines at the ticks: matplotlib's `axes.grid`.
It starts as Explore's built-in style says, or on when [Settings → Explore](settings.md#explore)
says so for that plot type; **Show points** is `lines.marker` the same way. Both are the panel's
own looks, kept with its view. They are looks: **Open in Figure** leaves them to the figure's
style. **Equal axes** (`axes.aspect` equal, with `adjustable` datalim) works on curves as on a
[scatter plot](plot-types.md#scatter).

## Files that change

When the program writing a file adds data, Explore shows it within about two seconds and keeps
your zoom, choices and cursors (their values are read again); with **Follow the data** on, the
view grows with the data.

- Each update reads only the new rows and adds them, so it takes about as long however long the
  file is. A plot from a summary, with operations, a variable sweep, a log scale, chosen rows of a
  map or a typed colour range is prepared again whole instead.
- A large file is drawn again once its last picture is shown, then after a pause twice as long as
  that picture took, so Explore stays usable.
- A file rewritten with other axes or values starts afresh, with a note. One still being written
  shows "Updating…" until it can be read. One that is gone stays on screen as it was, with a note.

### A file being measured (live)

To watch a measurement grow:

1. Your program writes the file while it measures, with the Writer: see
   [Writing while measuring](../getting-started/writing-while-measuring.md). Until it is
   finished the file is called `name.lbd.writing`.
2. In the Library it is listed as **measuring…** (or **measuring elsewhere…** when another
   computer measures it into a synced folder; every state:
   [Files being written](library.md#files-being-written)). Double-click it: it opens here.
3. New points appear within about two seconds. Keep **Follow the data** on to see all of the data
   as it grows, or zoom in to watch one part.

A file being measured (a ● on its tab) has a status line under its name:
where and how far (*Measuring · 23 of 90 · 26 % · about 12 min left*; on another computer
*Measuring on LAB-PC*); what it shows is set in
[Settings → Measurements](settings.md#measurements). A map being measured is drawn at its full
planned size, the rows not measured yet empty (a cursor there reads *not measured yet*). When the
measurement finishes, or after **Recover**, the tab moves to the finished file with the same
panels, zoom and cursors, and a message says so.

**A file being measured opens only in Explore**, also when it stopped or broke before finishing:
**Open in Figure** is greyed out until it is finished or recovered, and every other way into
Figure (a double-click in Figure's Files sidebar, a file from Explorer or Finder) opens it in
Explore, with a message saying why.

A browser notification when it ends: [**Notify me when a measurement ends**](settings.md#measurements).

## Getting data out

⤓ **Data** in each panel's toolbar (and the plot's right-click menu) saves the numbers as CSV, a
cut as `.lbd`, or copies the picture: see [Getting data out](data-out.md).

## Explore and Figure

- *Explore has its own look:* LBD's built-in style, the same for every file and computer.
  Presets, style files and a file's own style are for figures only. What you change here: the
  theme, the browser's zoom, and per panel the colour map, colour range, log scales, limits, Show
  points and Grid (matplotlib's settings, `lines.marker` and `axes.grid`, over Explore's style).
  Explore draws the file's numbers, as figures do: readings, cursors and typed positions are in
  the units shown (GHz), and stored as the file's numbers (Hz).
- *The first time* Explore opens a file, it starts from the data choices of the file's saved view
  (values, plot type, complex mode, axes, curves per, sliders, All, colour by, log scales), never
  its title, labels, annotations or looks. After that, Explore keeps your own view. A choice
  Explore can't use is replaced by the automatic one, with a message.
- **Open in Figure** (at the top of an Explore tab) makes a figure of the active panel, asking
  what goes with it:
    - *always taken:* its data: values, plot type, complex mode, axes, curves per, slider
      positions, All, **Colour by**, log scales (`axes.xscale`, `axes.yscale`), Equal axes
      (`axes.aspect` with `adjustable`);
    - *to choose* (off at first; the dialog remembers): the zoom as axis limits (`axes.xlim`,
      `axes.ylim`), a map's colour range as colour limits (`mappable.clim`), a 3D plot's angle
      (`kwargs.view_init`, with its zoom `kwargs.set_box_aspect`), a matrix's range
      (`lbd.matrix.range`), each shown in the axes' units and stored as the file's numbers;
    - *not taken:* looks such as Grid and Show points (the figure's style decides), and what a
      figure can't draw (operations, equations, a histogram, statistics over All, the traces
      chosen, a map's log colour scale), each named;
    - when the file's Figure tab has unsaved changes, the dialog says Open in Figure replaces
      them, as one step that **Undo** on the Figure page takes back; **Cancel** keeps the figure.

  The Figure page then shows **View: from Explore, panel 2 · not saved** (see
  [Figure → The View line](plotting.md#the-view-line)). A figure shows one plot; it draws a
  second unit on a right-hand axis too.
- In Figure, **Open in Explore** goes the other way. In the Files sidebar or the Library,
  right-click a data file: **Open in Explore** or **Open in Figure**.

## Large data

A screen has far fewer pixels than a large file has numbers. The viewer chooses on purpose what a
pixel shows, and says so in the note above the plot:

- *Maps:* "average of 5×8 cells per pixel". **Several cells per pixel** (Display) shows the
  **max** of a pixel's cells (peaks stay visible), the **min** (dips stay visible) or the **mean**.
- *Curves:* each pixel column keeps its lowest and highest point, so a one-point spike shows.
- **Show points** (curves, Display) puts a dot on the stored points: one per pixel that holds
  points, at the first stored point in it, so it looks like a dot on every point at any zoom.
  Where a curve has more than two points per pixel column, the dots shrink to the line's width.
  Above 1.5 million stored points in view the dots are left out, with a note. Their size:
  [**Size of points**](settings.md#explore).
- *Many curves* (more than 30 on screen) are drawn together as one picture, much faster, without
  smoothing (antialiasing). Choose a few traces to see them drawn as in a figure.
- Zoomed in far enough, every cell or point is drawn as stored ("every cell shown").

Cursor values never come from the picture: they are read from the file. A file larger than the
memory available is read by part, and data too large to read at all is shown from a summary
(with the reason, progress and **Cancel**), deleted when the file closes: see
[Large files](../getting-started/large-files.md#large-files-in-lbd-viewer) and
[Settings → Memory](settings.md#memory).

## What is remembered, and where

Opening a file again brings back the parts of its Explore view ticked in [**Kept when a file is
opened again**](settings.md#explore):

| Kept by default | Started afresh by default |
|---|---|
| panels and layout; plot type, values and axes; traces; colours and scales; colour limits; slider positions | operations and equations; zoom (a 3D plot's angle too); sync; cursor options |

- Cursor positions always start afresh. All of it is remembered either way: a part ticked again
  later comes back. A kept zoom needs **Plot type, values and axes** kept too, and isn't used
  once the file changed. With **Panels and layout** unticked, the panels start as for a new file.
- It is kept *on this computer*, in LBD's database ([Where things are
  stored](settings.md#where-things-are-stored)). Nothing is written into the data file, which
  holds the data and the figure's [saved view](saving-and-exporting.md).
- Without a remembered view, Explore starts from what the file's saved view plots.
- **Reset all** (**⋯** at the top) starts afresh; **Undo** in the message brings the view back.
- If the file changed so that a panel no longer fits, that panel is left out and a note names
  it; a slider past an axis's new end goes to its last position.
- Renaming a file in the viewer keeps its remembered view.
- **Use as Library picture** (**⋯** at the top) makes the panels as they are now the file's
  [Library picture](previews.md#choose-a-files-picture).

## Any window size

Explore fills the window and never scrolls as a whole: the controls, the panels and the Inspector
each scroll on their own, so changing a setting never moves the plot.

| Explore's width | Controls | Panels | Inspector |
|---|---|---|---|
| 1100 px or more | a column on the left | the middle | a column on the right |
| 900–1100 px | a column | the middle | a strip under the panels |
| below 900 px | a drawer: ◧› (**Show the controls**) above the panels | the whole width | a strip under the panels |

Explore's width is the page's area beside the Files sidebar, the left bar (its icons) included.

- The controls drawer closes with Esc or a click beside it; while it is open, Tab stays inside it.
- Panels side by side narrower than 380 px are stacked for that size ("too narrow" beside the
  layout icons).
- The panels' room comes first: in a short window (below about 480 px), or when several panels would
  get less than their least height (about 220 px each), the Inspector under them folds to its bar
  ("folded: too little room"). Open it there (a tab, or ▴) and it stays, and so does one whose height you dragged;
  the panels then scroll.
- A panel too short for its cuts or side histograms leaves them out and says so.
- Drag the inner edge of the controls or the Inspector to resize it; double-click it for the
  default size. The sizes are remembered in this browser.

Next: [Plot types](plot-types.md), then [Reading values](reading-values.md).
