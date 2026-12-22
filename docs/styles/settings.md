# Style settings

A style has four parts: matplotlib's own settings (`rcparams`), the arguments of the calls LBD
makes (`kwargs`), LBD's own choices (`lbd`) and fixed scales per quantity (`quantities`). Find a
part in the list on the right, or search for a setting's name (for example `legend.loc`). The
tables are generated from the code (`lbd.plot.style`), so they always match what LBD Viewer,
`.lbd.json` files and `lbd.plot` accept.

```json
{
  "lbd_style": 4,
  "description": "Thesis: 120 mm wide, serif",
  "rcparams": {"figure.figsize": [4.724, 3.15], "font.family": ["DejaVu Serif"], "font.size": 11,
               "xtick.direction": "out", "ytick.direction": "out"},
  "kwargs": {"scatter": {"s": 9}, "legend": {"loc": "outside right upper"}},
  "lbd": {"legend": {"max_entries": 8}, "labels": {"unit_format": "bracket"}},
  "quantities": {"signal.db": {"vmin": -20, "vmax": 0}}
}
```

A style file or preset holds only what it changes; the rest is LBD's built-in style, over
matplotlib's own defaults. `lbd_style` is the style's format (4): LBD writes it into every style.

{{ style_table("Style") }}

## matplotlib's settings: `rcparams`

Every [matplotlib setting](https://matplotlib.org/stable/users/explain/customizing.html) by its
own name, in matplotlib's value, as in a `matplotlibrc` or `.mplstyle` file:

```json
{"rcparams": {"axes.linewidth": 0.8, "xtick.major.pad": 2, "legend.handlelength": 1.5,
              "axes.prop_cycle": "cycler('color', ['#000000', '#0072B2', '#E69F00'])"}}
```

Every rcParam, with its help, matplotlib's default and LBD's built-in value, is listed on
[matplotlib's settings](rcparams.md). Each one is in one of three classes:

- *allowed*: matplotlib checks the value, then LBD's bounds: font sizes 3 to 60 pt, the figure
  10 to 1000 mm a side, `savefig.dpi` 50 to 2400 (a number), whole numbers such as
  `xtick.minor.ndivs` at most 10, dash patterns of at most 16 lengths, line widths
  (`*linewidth`, `xtick.major.width` …) 0 to 50 pt, marker sizes and tick lengths 0 to 100 pt,
  label and tick distances (`axes.labelpad`, `xtick.major.pad` …) −100 to 100 pt, the legend's
  spacings (`legend.handlelength` …) −20 to 20 font sizes;
- *not allowed*, with the reason: settings that could run programs or name files (`text.usetex`,
  `figure.hooks`, LaTeX preambles, any path), settings of the program rather than the figure
  (`backend`, key maps), settings that depend on the computer (`timezone`, `date.epoch`), and the
  layout and export LBD controls itself (`figure.dpi`, `figure.subplot.*`,
  `figure.constrained_layout.*`, `savefig.*` except `savefig.dpi`, `svg.*`, `pdf.*`, `ps.*`);
- *set by LBD* for every figure: constrained layout, so labels are never cut at the figure's edge;
  text as outlines in SVG and embedded TrueType fonts in PDF.

A matplotlib setting this LBD doesn't know yet (from a newer matplotlib) is refused, saying so.

*The common ones*, in the words of the Styles page's **Common** fields (a field shows LBD's words
and units, and stores matplotlib's value):

| Field | rcParam | |
|---|---|---|
| **Width (mm)**, **Height (mm)** | `figure.figsize` | inches; a field writes both numbers |
| **Font**, **Font size (pt)** | `font.family`, `font.size` | the first font of the list; a field writes the whole list |
| **Title size**, **Axis label size** | `axes.titlesize`, `axes.labelsize` | pt, or a size from the font size (`medium`, `large` …) |
| **Line width (pt)**, **Markers**, **Marker size (pt)** | `lines.linewidth`, `lines.marker`, `lines.markersize` | curves |
| **Frame width (pt)** | `axes.linewidth` | the tick and grid widths are their own settings |
| **Ticks** | `xtick.direction`, `ytick.direction` | one field writing both; *mixed* when they differ |
| **Grid** | `axes.grid` | |
| **Colour map** | `image.cmap` | heat maps, matrices, coloured points, 3D bars |
| **Property cycle** | `axes.prop_cycle` | what curves, points and bars take in turn: colour, line style, marker …; with more curves than entries the colour map gives their colours (curves of named points: the colours again, with the next line style) |
| **DPI (PNG/JPG)** | `savefig.dpi` | the resolution of exported pictures |
| **Legend: Where**, **Frame**, **Text size** | `legend.loc` (inside), `legend.frameon`, `legend.fontsize` | beside the plot: `kwargs.legend.loc` ([legend](#the-legend)) |

*The colours.* `axes.prop_cycle` is read by LBD before matplotlib: only `cycler(...)` and
`concat(...)` of written-out lists (or a text of letters, `'rgb'`), joined with `+` or `*`,
repeated (`2 * ...`, 1 to 100 times) or sliced (`[::2]`), at most 100 entries at every step
(matplotlib's own check of some texts runs for minutes). Besides colours a cycle may set line
styles, markers, widths and other properties of the curves; the forms show it as a table of
entries. The built-in colours are the
colour-blind-safe Okabe–Ito palette, ordered so that the first colours also differ in greyscale
print: `#000000` (black), `#0072B2` (blue), `#E69F00` (orange), `#D55E00`, `#56B4E9`, `#009E73`,
`#CC79A7`. From the fourth curve on, also vary the line style or marker.

*The font* must be installed on the computer that draws the figure (any font of the
`font.family` list will do, as in matplotlib). If none is, drawing stops with an error that names
the fonts you can use instead (DejaVu Sans, DejaVu Serif, similar installed fonts, or the generic
`serif` / `sans-serif` / `monospace`). The figure is never drawn quietly with a different font.
Loading or editing a style with a missing font is fine; only drawing needs it. Fonts are embedded
in PDF exports. The built-in font is Arial (on Windows and macOS); DejaVu Sans and DejaVu Serif
ship with matplotlib, so they look identical on every computer.

*Resolution.* `savefig.dpi` sets the resolution of PNG exports, and of raster parts (heat-map
pixels, scatter plots of more than 5000 points) inside PDF and SVG; axes, labels and text stay
vector.

## The calls LBD makes: `kwargs`

What a style gives the calls LBD makes to draw, in the calls' own argument names: a scatter
plot's `s` (each point's area in pt²; the forms show its diameter), the colour bar's `fraction`
and `pad`, the legend's `ncols` …

```json
{"kwargs": {"scatter": {"s": 9, "alpha": 0.8}, "colorbar": {"pad": 0.02}, "legend": {"ncols": 2}}}
```

{{ calls_table() }}

- *One home for each setting.* An argument that is also an rcParam is refused, naming it: the
  legend's `frameon` is `rcparams` `legend.frameon`, scatter's `marker` is `scatter.marker`. The
  looks of curves and heat maps are rcParams only (`lines.*`, `pcolor.*`, `pcolormesh.*`,
  `image.*`), so there is no `kwargs.lines` or `kwargs.heatmap`; one curve's look is the view's
  [`lines`](plot-settings.md#lines-each-curves-look).
- *Refused*, with the reason: what LBD passes itself (the data, `c`, `color`, `cmap`, `norm`,
  `label` …), and arguments that need Python objects or reach outside the figure (`transform`,
  `path_effects`, `picker`, `url`, `gid`, `prop`, `handler_map`, `bbox_transform`, `draggable` …:
  a `url` would become a link in an exported SVG or PDF).
- `kwargs.right_lines` is the look of the curves on the right-hand axis (dashed in the built-in
  style); `kwargs.view_init` the 3D bars' starting angle (`elev`, `azim`, `roll`).

### The legend

Where the legend goes and how it looks are matplotlib's:

- *Inside the plot*: `rcparams` `legend.loc`: `best`, `upper right`, `lower left`, `center right`
  …, or `"(x, y)"` in parts of the plot.
- *Beside the plot*: `kwargs.legend.loc` `"outside right upper"` (right of everything: a
  right-hand axis, a colour bar) or `"outside upper center"` (above everything, also the title),
  matplotlib's figure legend; the forms call them *outside right* and *outside top*. These are the
  only places `kwargs.legend.loc` takes (the rcParam `legend.loc` can't hold them); while it is
  set, `legend.loc` isn't used. `null` puts the legend back inside, at `legend.loc` (over a
  preset that puts it beside the plot). One style can't give both places: a `legend.loc` and a
  `kwargs.legend.loc` other than `null` together are refused, naming both. Over a preset, the
  style on top wins: its `legend.loc` brings the legend back inside, its `kwargs.legend.loc` puts
  it beside the plot. The plot gets smaller to make room; the figure keeps its size. Above
  the plot without `kwargs.legend.ncols`, LBD puts up to 4 entries side by side.
- *At a point of your choice*: `kwargs.legend.bbox_to_anchor` `[across, up]`, in parts of the plot
  area (`[0, 0]` its bottom left, `[1, 1]` its top right; from −1 to 2), with `rcparams`
  `legend.borderaxespad: 0`, so the legend's `legend.loc` corner sits exactly there. Dragging
  the legend on the Figure page writes both; **Clear** beside **Position** removes both.
- *When there is a legend* is LBD's own choice, `lbd.legend.show` ([below](#lbds-own-choices-lbd)).
  Its entries are the curves (and the points of a short colour axis), and each call with a
  `"label"`. Bars fill the plot, so their legend always goes above them.

## LBD's own choices: `lbd`

Only what matplotlib has no setting for: choices LBD makes from the data.

`lbd.legend`: when there is a legend. `automatic` (the default): with 2 entries up to
`max_entries`: one curve needs no legend, and very many entries would cover the plot. `on`:
whenever there is an entry, also one, and above `max_entries`. `off`: never.

{{ style_table("LegendChoices") }}

`lbd.labels`: how the automatic axis labels are written, `Frequency (GHz)`, `Frequency [GHz]`
or `Frequency / GHz`, and whether base units get an automatic prefix
([unit prefixes](scales-and-units.md#unit-prefixes)).

{{ style_table("LabelChoices") }}

`lbd.right_axis`: the right-hand axis, for values of a second unit (or the values the view's
`right` chooses). Its ticks, frame and fonts are those of the y axis (`ytick.*`); its curves'
look is `kwargs.right_lines`.

{{ style_table("RightAxisChoices") }}

`lbd.colorbar`: whether LBD adds a colour bar to heat maps and coloured points; its arguments are
`kwargs.colorbar`.

{{ style_table("ColorbarChoices") }}

`lbd.bars`: groups of bars (the bars' look is `kwargs.bars`; their colours are the colour cycle).

{{ style_table("BarsChoices") }}

`lbd.bars3d`: 3D bars (their look is `kwargs.bars3d`, their starting angle `kwargs.view_init`).
The colour map of the heights is `image.cmap` (in a figure, `mappable.cmap`); a phase gets
`phase_cmap`.

{{ style_table("Bars3dChoices") }}

`lbd.matrix`: matrices (the cells' look is `kwargs.matrix_cells`, the numbers'
`kwargs.matrix_numbers`). The colour map of the range 0 to 1 and of Auto is `image.cmap`.

{{ style_table("MatrixChoices") }}

## Quantities

`quantities.<name>` — fixed scales and units for one physical quantity, used by every plot
whose axis or value has that name: fixed limits, colour map, scale and unit prefix. See
[Fixed scales and unit prefixes](scales-and-units.md).

{{ style_table("QuantityStyle") }}

## Styles read from files

- *A style made by an older LBD* (no `"lbd_style": 4`: LBD 2.0 wrote `figure`, `width_mm`,
  `font.size_pt` …) is not read and not converted. A style file says so when it is loaded; a
  preset is listed on the Styles page as made by an older LBD, to delete or make again; a data
  file's saved style is left out, and the file draws with its preset or the default, with a note.
- *A setting this LBD can't use* in a style read from a file (a preset, a style file, a data
  file's style), a setting or value from a newer LBD or matplotlib, is left out with a warning
  that names it, and kept in the file, so a newer LBD still reads it. A refused setting is left
  out and not kept.
- *Typed directly* (a dict in Python, the viewer's forms and JSON windows), the same mistakes are
  errors that name the setting, with "did you mean" for a typo.
