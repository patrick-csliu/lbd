# Style settings

Find a setting in the list on the right, or search for its name (for example `legend`).
Every setting of a style, grouped like matplotlib's objects: Figure → Axes → frame, axis,
legend, …. The tables are generated from the code (`lbd.plot.style`), so they always match what
LBD Viewer, `.lbd.json` files and `lbd.plot` accept.

In a style file or dict, a setting's path is its group path plus its name. For example, the tick
direction is `figure.axes.axis.ticks.direction`:

```json
{"figure": {"axes": {"axis": {"ticks": {"direction": "out"}}}}}
```

!!! tip "Empty means automatic"
    Settings shown as *automatic* are empty by default. They follow another setting, as the
    Meaning column says (for example, the tick label size follows the font size).

## Figure

`figure` — matplotlib's Figure: the whole image, including labels and colour bar.

{{ style_table("FigureStyle") }}

The default, 85 mm × 64 mm, is one column of an APS or AIP journal; 170 mm is the full page
width (see [the default style](index.md#the-default-style-and-journal-rules)). `dpi` is matplotlib's
`savefig.dpi`: it sets the resolution of PNG exports, and of raster parts (heat-map pixels,
dense scatter) inside PDF/SVG.

### Font

`figure.font` — text of the whole figure.

{{ style_table("FontStyle") }}

The default font is Arial (on Windows and macOS). DejaVu Sans and DejaVu Serif ship with
matplotlib, so they look identical on every computer. Any other installed font works too.

The font must be installed on the computer that draws the figure. If it isn't, drawing stops
with an error that names the fonts you can use instead (DejaVu Sans, DejaVu Serif, similar
installed fonts, or the generic `serif` / `sans-serif` / `monospace`). The figure is never drawn
quietly with a different font. Loading or editing a style with a missing font is fine; only
drawing needs it. Fonts are embedded in PDF exports.

## Axes

`figure.axes` — matplotlib's Axes, the plotting area.

{{ style_table("AxesStyle") }}

### Frame

`figure.axes.frame` — the four spines around the plotting area.

{{ style_table("FrameStyle") }}

For an open frame, set `top` and `right` to `false`, and `axis.ticks.mirror` to `false`.

### Title

`figure.axes.title` — shown when a plot spec has a `title`.

{{ style_table("TitleStyle") }}

### Axis: label and ticks

`figure.axes.axis` — both the x and the y axis. It has three parts.

{{ style_table("AxisStyle") }}

`axis.label` — the axis title, e.g. "Frequency (GHz)". The unit formats write it as
`Frequency (GHz)`, `Frequency [GHz]` or `Frequency / GHz`; see also
[unit prefixes](scales-and-units.md#unit-prefixes).

{{ style_table("LabelStyle") }}

`axis.ticks` — major ticks and their numbers.

{{ style_table("TicksStyle") }}

`axis.minor` — minor ticks.

{{ style_table("MinorTicksStyle") }}

**One axis different.** `figure.axes.xaxis` and `figure.axes.yaxis` take the same keys as
`axis`, but only the ones that differ for that axis. For example, outward ticks on the y axis
only:

```json
{"figure": {"axes": {"yaxis": {"ticks": {"direction": "out"}}}}}
```

On the Styles page these are the **X axis** and **Y axis** sections. Empty fields
there show the shared value they inherit.

### Grid

`figure.axes.grid`

{{ style_table("GridStyle") }}

### Legend

`figure.axes.legend`

{{ style_table("LegendStyle") }}

`location` takes any matplotlib legend location: `best`, `upper right`, `lower left`,
`center right`, …, or a place beside the plot:

- `outside right`: right of everything (a right-hand axis, a colour bar), at the top;
- `outside top`: above everything (also the title), up to 4 entries side by side.

The plot area gets smaller to make room; the figure keeps its size. matplotlib's own setting
(`legend.loc`, e.g. in an `.mplstyle` export or `lp.use`) has no such place and gets `best`.

`show` says when there is a legend. Its entries are the curves (and the points of a short colour
axis), and each annotation with a `"label"`:

- `automatic` (the default): with 2 entries up to `max_entries`. One curve needs no legend, and
  very many entries would cover the plot.
- `on`: whenever there is an entry, also one, and above `max_entries`.
- `off`: never.

`anchor` puts the legend at a point of your choice: `[across, up]`, as parts of the plot area
(`[0, 0]` its bottom left, `[1, 1]` its top right; from −1 to 2, so a little outside it is
allowed). The legend's `location` corner sits at that point: `{"location": "lower left",
"anchor": [0.05, 0.6]}` puts its lower-left corner there. `best` has no corner, so with an anchor
the upper-right corner is used; with `outside right` the upper-left corner, with `outside top`
the lower-left one. Empty (`null`, the default): the place `location` gives. In
annotations, the legend's own `set_bbox_to_anchor` and `set_loc` are refused for this reason
(one home for each setting).

Styles and files from LBD 2.0 have `visible` instead: `true` is read as `automatic`, `false` as
`off` (with a warning, until the style is saved again).

### Colours

`figure.axes.colors` — a list of colours used for successive curves and scatter series. The
default is the colour-blind-safe Okabe–Ito palette, ordered so that the first colours also
differ in greyscale print: `#000000` (black), `#0072B2` (blue), `#E69F00` (orange), `#D55E00`,
`#56B4E9`, `#009E73`, `#CC79A7`. From the fourth curve on, also vary the line style or marker.

### Lines

`figure.axes.lines` — curves. Markers are any matplotlib marker (`o`, `s`, `^`, `x`, `.`, …);
empty means none.

{{ style_table("LinesStyle") }}

### Right-hand axis

`figure.axes.right_axis` — the second Axes beside the plot when curves have two units (or the plot
setting `right` chooses values for it). Its ticks, frame and fonts are those of `axis` / `yaxis`.

{{ style_table("RightAxisStyle") }}

### Scatter

`figure.axes.scatter` — markers of [scatter plots](plot-settings.md).

{{ style_table("ScatterStyle") }}

Scatter plots with more than 5000 points are stored as an image inside PDF/SVG files (at
`figure.dpi`), so the files stay small. Axes, labels and text stay vector.

### Matrix and bars

`figure.axes.matrix` — cells with their numbers. The colour map of the range 0 to 1 and of Auto is
`image.cmap`.

{{ style_table("MatrixStyle") }}

`figure.axes.bars` — bars with labels, grouped or stacked. Their colours are the colour cycle.

{{ style_table("BarsStyle") }}

`figure.axes.bars3d` — 3D bars. `elev` and `azim` are the default angle.

{{ style_table("Bars3dStyle") }}

### Image and colour bar

`figure.axes.image` — heat maps, and colour scales in general (scatter colouring, long curve
families). `cmap` is any matplotlib colour map, e.g. `viridis`, `magma`, `cividis`, `RdBu_r`,
`twilight`.

{{ style_table("ImageStyle") }}

`figure.axes.image.colorbar`

{{ style_table("ColorbarStyle") }}

## Other matplotlib settings (rcparams)

`rcparams` — beside the tree: any other of [matplotlib's settings](https://matplotlib.org/stable/users/explain/customizing.html)
in the groups `font`, `lines`, `axes`, `xtick`, `ytick`, `legend`, `grid`, `patch`, `hatch`, `image`,
`markers`, `errorbar`, `boxplot`, `contour`, `scatter`, `mathtext` and `figure`, by matplotlib's own names:

```json
{"rcparams": {"xtick.major.pad": 2, "legend.handlelength": 1.5}}
```

They are applied after LBD's own settings. matplotlib checks each name and value: a typo is an
error with "did you mean". Refused, each with its reason:

- a setting LBD sets from its own settings above (e.g. `font.size` is `figure.font.size_pt`): change
  it there, so each setting has one home;
- settings that could run programs or change how files are saved (`text.usetex`, LaTeX preambles,
  `savefig.*`, backends …);
- other groups.

In a style read from a file (a preset, a data file's style), a refused or unknown one is left out
with a warning, so a style from a newer matplotlib still works. A figure keeps them when it is
drawn and exported by LBD; save a figure of your own inside `lp.use(style)`.

## Quantities

`quantities.<name>` — fixed scales and units for one physical quantity, used by every plot
whose axis or value has that name: fixed limits, colour map, scale and unit prefix. See
[Fixed scales and unit prefixes](scales-and-units.md).

{{ style_table("QuantityStyle") }}
