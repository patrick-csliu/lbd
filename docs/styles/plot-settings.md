# Plot settings

The plot spec says what to draw. Every key is optional; missing keys get defaults, and keys you
set win over the ones saved in the file.

| Key | Type | Default | Meaning |
|---|---|---|---|
| `kind` | text | `"auto"` | `curve`, `scatter`, `heatmap`, `matrix`, `bars`, `bars3d`, `histogram` (Explore only: computed), or `auto`: `heatmap` when the value has two or more axes with more than one point, else `curve`. Axes with a single point are fixed parameters. |
| `values` | list of names | the first value with axes, by name | Values to plot. A file has no order of values: read from a file they are listed by name (a dataset made in a script and not yet saved keeps the order the values were added in). Curves, scatter and bars can show several; heat maps and matrices use the first. Single numbers (values without axes) can only be drawn as bars; the viewer lists them with the values. |
| `complex` | text | `"abs"` | How complex values are shown: `abs` (magnitude), `db` (20·log₁₀\|z\|), `phase` (radians), `phase_deg` (degrees), `phase_unwrap` and `phase_deg_unwrap` (the phase without its 2π jumps along the horizontal axis; missing points are skipped), `real`, `imag`, for scatter only `iq` (the I/Q plane), for matrices, bars and 3D bars `re_im` (both parts side by side, for 3D bars one above the other in a figure narrower than twice its height; matrices and 3D bars of complex numbers start with it), and for 3D bars `abs_phase` (height the magnitude, colour the phase). Real values are shown as they are (with a warning if you asked for another mode). |
| `x` | name | the value's last axis | Horizontal axis. Heat maps: an axis. Curves and scatter: an axis, or a *value* with the same axes as the plotted one (value against value; for curves each trace is then drawn at its own x, along the value's last swept axis). |
| `y` | axis name | the last remaining axis | Heat maps: vertical axis. |
| `series` | axis name or `"none"` | the first other axis | Curves of a single 2-D (or higher) value: one curve per point of this axis. `"none"` draws one curve and uses a slice instead. |
| `select` | object `{axis: [positions]}` | every curve | Curves of a `series` axis: the curves drawn, by their positions on it (0-based, at least one), e.g. `{"cov[1·2]": [0, 3]}` for a matrix's entries I·I and Q·Q. The axis is the `series` axis. The Figure page's *Curves shown* list. |
| `color` | name or `"none"` | a new scatter plot: an axis with names for its points (at most 32) | Scatter: colour the points by an axis (its coordinates) or by a value with the same axes. A short axis (e.g. the prepared state) gets one colour per point and a legend; a longer axis or a value gets a colour bar. |
| `index` | object `{axis: index}` | `0` for each | Curves and heat maps: for every dimension not shown, which point to show (0-based, whole numbers; `-1` is the last point; sliders in the viewer). Scatter: by default *all* points are drawn; an axis listed here is fixed at that index. |
| `all` | list of axis names | none | Scatter, histogram and bars: axes whose points all go in, instead of a slider (`index`). Bars: each bar then stands for all its numbers, shown as `options.stat`. |
| `x_scale` | text | `"linear"` | `linear` or `log`. On a log axis, places at or below 0 are left out, with a note; a heat map axis with no place above 0 is drawn linear, with a note. |
| `y_scale` | text | `"linear"` | `linear` or `log`. A quantity with `"scale": "log"` also makes it log. |
| `right` | list of names | the values of a second unit | Curves: the values drawn on a *right-hand axis*, a second matplotlib Axes with its own numbers, unit prefix and scale. Missing (or an empty list): automatic, by unit (the first value's unit on the left, another unit on the right, as in Explore); a third unit is an error (plot it in another figure). Chosen, it also puts values of one unit on two axes (very different ranges). Each side shows one unit; at least one value stays on the left. Its curves are dashed and, alone, it takes its curve's colour (style `figure.axes.right_axis`); one legend shows both sides; the grid is the left axis'. In Python, [`lp.right_axis(ax)`][lbd.plot.right_axis] gives that Axes. Explore uses its own rule (by unit) and doesn't read this. |
| `right_label` | text | the right values' label | Replaces the right-hand axis label; the unit is still added. |
| `right_scale` | text | `"linear"` | The right-hand axis: `linear` or `log`, each side its own. |
| `title` | text | none | Title above the plot. Usually left empty for publication figures. |
| `x_label` | text | the axis/value label | Replaces the horizontal axis label; the unit is still added. |
| `y_label` | text | the value's label | Replaces the vertical axis label. With several values, the default is `Value`, since the legend names them. |
| `z_label` | text | the label | Replaces the colour bar label (heat maps, coloured scatter). |
| `limits` | object | automatic | The range shown: `{"x": [from, to], "y": [...], "color": [...]}` (`right` with the right-hand axis), `null` for automatic at one end. *In the plotted base unit*: after the complex mode, before the unit prefix (Hz, V, dB, rad), so a saved range means the same whatever prefix the data or the style gives the axis. Wins over a quantity's fixed scale (automatic < the quantity's fixed scale < `limits`). Saved for another complex mode: its `y`, `right`, `color` are not used (with a warning). On a log axis a limit must be above 0; at most 10²⁰⁰ as shown. |
| `ticks` | object | automatic | Ticks at chosen positions, in the base unit: `{"y": [0, 0.5, 1]}`, or with your own texts `{"x": {"at": [0, 9], "labels": ["start", "end"]}}`; for `x`, `y`, `right` (the right-hand axis), `color` (the colour bar). How tick numbers are written and how many there are: the style. A tick outside the range shown is left out, with a note. Minor ticks go only between the typed ticks, and only when they are evenly spaced (a log axis keeps its own). |
| `curves` | list | none | Curves: each curve's look, by matplotlib's Line2D properties: `[{"value": "S21", "index": 1, "color": "#D55E00", "marker": "o", "linestyle": "--", "label": "at −20 dBm"}]`. `value` and, with one curve per point of an axis, `index` (its position on that axis) say which curve; any Line2D property by its name (`color`, `linewidth`, `linestyle`, `marker`, `markersize`, `alpha`, `zorder`, `label` …; `c`, `lw`, `ls` are written in full). Not: what would replace the data or need a Python object (`xdata`, `transform`, `path_effects` …). A record that matches no curve is not used, with a warning. |
| `annotations` | list | none | Extra drawing on the plot: lines, text, arrows, shapes. See [Annotations](#annotations). |
| `options` | object | none | A plot type's own choices: see [Options by plot type](#options-by-plot-type). |

### Options by plot type

`options` holds the choices of one plot type; a key another type doesn't use is kept while you
switch types. Figures (`lbd.plot`, the Figure page) refuse the ones marked *Explore only*.

| Curves | Default | Meaning |
|---|---|---|
| `points` | `false` | a small dot (matplotlib's `.` marker) on every stored point |
| `grid` | the style's | `true` or `false` (also Scatter) |
| `equal` | `false` | one stored unit as long on both axes, linear axes only (also Scatter) |

| Scatter | Default | Meaning |
|---|---|---|
| `grid`, `equal` | as Curves | |
| `sides` | off | histograms of the points beside the plot (*Explore only*) |

| Matrix | Default | Meaning |
|---|---|---|
| `numbers` | `true` | each cell's number |
| `digits` | `3` | significant digits of those numbers |
| `range` | from the numbers | the colour range: `auto`, `unit` (0 to 1), `signed` (−1 to 1) |
| `row_sums` | `false` | each row's sum (*Explore only*) |

| Bars | Default | Meaning |
|---|---|---|
| `layout` | `grouped` | `grouped` or `stacked` |
| `numbers` | `false` | the numbers at the bars |
| `stat` | `mean` | with `all` (*Explore only*: computed): `mean`, `median`, `max`, `min`, `sum`; empty points are left out |
| `errors` | `false` | with `all`: one standard deviation on each bar |

| 3D bars | Default | Meaning |
|---|---|---|
| `elev`, `azim` | the style's | the view's angles, in degrees |
| `zoom` | `1` | how close the view is |

| Histogram (*Explore only*) | Default | Meaning |
|---|---|---|
| `bins` | `auto` | how many bins: `auto` or a whole number from 2 to 10 000 |
| `hist_style` | `bars` | `bars` or `outline` (several histograms are always outlines) |
| `hist_y` | `count` | the height: `count`, `fraction` or `density` |

### Scatter modes

| You want | Spec |
|---|---|
| Measured points against an axis | `{"kind": "scatter", "values": ["signal"], "x": "freq"}` |
| One value against another, point by point | `{"kind": "scatter", "values": ["Q"], "x": "I"}` |
| A complex value in the I/Q plane | `{"kind": "scatter", "values": ["z"], "complex": "iq"}` |
| …coloured by a third quantity | add `"color": "voltage"` (an axis) or `"color": "T"` (a value) |

### Curve families and coloured scatter plots

Curves of a `series` axis, and scatter points
coloured by an axis, get one colour of `colors` each and a legend entry (*Voltage = 0.5 V*). When
the axis has more points than there are colours in `colors`, they are coloured along
`image.cmap` instead, with a colour bar for that axis. A scatter plot also uses a colour bar when
the style fixes a colour scale for the axis (`vmin`, `vmax` or `cmap` in its quantity), or when
it is coloured by a value.

### A slice of a value

A value `T(a, b, c)` as a heat map of `b` (vertical) against `c` (horizontal), at the third
point of `a`:

```json
{"kind": "heatmap", "values": ["T"], "x": "c", "y": "b", "index": {"a": 2}}
```

### Labels with symbols

Labels may contain matplotlib math between dollar signs, e.g. `"$|z|$"` or `"$T_1$"`.

## Annotations

`annotations` adds anything matplotlib can draw on the plot: reference lines, shaded bands,
text, arrows, markers, rectangles. Each entry names a matplotlib function and its arguments,
exactly as you would call it in Python. LBD only checks that matplotlib has that function and
calls it after the data is drawn; everything else is matplotlib's. Two complete examples:
[state centres on a single-shot heat map](../examples/heatmap_single_shot.md) and
[a box saved with the file](../examples/box_power_sweep.md).

### Kinds of entries

| Entry | Calls | Use for |
|---|---|---|
| `{"method": "<name>", "args": [...], "kwargs": {...}}` | `ax.<name>(*args, **kwargs)`, any [Axes method](https://matplotlib.org/stable/api/axes_api.html) | `axvline`, `axhline`, `axvspan`, `axhspan`, `text`, `annotate`, `plot`, `fill_between`, `errorbar`, `tick_params`, … |
| `{"patch": "<name>", "args": [...], "kwargs": {...}}` | `ax.add_patch(matplotlib.patches.<name>(*args, **kwargs))` | `Rectangle`, `Circle`, `Ellipse`, `Polygon`, `FancyArrowPatch`, … |
| `{"on": "<target>", "method": "<name>", …}` | the method of another of the plot's objects | `"on": "xaxis"` / `"yaxis"`: `set_label_position`, `set_major_formatter` with a format text such as `"{x:.2f}"`; `"colorbar"`: the colour bar; `"legend"`: `set_title`; `"right_axes"`: the right-hand axis |
| `{"mark": "<kind>", …}` | a mark LBD draws, its positions in the data's own unit | see below |

`args`, `kwargs` and `on` (default `axes`) are optional. A target the plot doesn't have is an error
that says so ("this plot has no colour bar").

### Marks

Marks are what the Figure page places when you click on the figure. Their positions are in the
plotted base unit (after the complex mode, before the unit prefix: Hz, V, dB), so a mark stays on
the same data when the prefix shown changes; matplotlib calls (above) use the numbers shown on the
axes.

| Mark | Needs | May have |
|---|---|---|
| `{"mark": "vline", "x": 4.95e9}` | `x` | `color`, `linestyle`, `linewidth`, `label` |
| `{"mark": "hline", "y": -3}` | `y` | the same |
| `{"mark": "span", "x": [4.9e9, 4.92e9]}` | `x` or `y`: [from, to] | `color`, `alpha`, `label` |
| `{"mark": "text", "x": …, "y": …, "text": "dip"}` | `x`, `y`, `text` | `color`, `fontsize` |
| `{"mark": "arrow", "x": …, "y": …, "text": "peak", "text_x": …, "text_y": …}` | the point, the text and where the text goes | `color`, `fontsize` |
| `{"mark": "letter", "text": "(a)"}` | `text` (top left, inside the plot) | `fontsize` |

### An example

Lines, a band, an arrow, a box and a text that mark a dip:

```json
"annotations": [
  {"method": "axvline", "args": [6999.5], "kwargs": {"ls": ":", "color": "0.4"}},
  {"method": "axvspan", "args": [6999.3, 6999.7], "kwargs": {"alpha": 0.15}},
  {"method": "annotate", "args": ["$\\omega_\\mathrm{r}$"],
   "kwargs": {"xy": [6999.5, -15], "xytext": [0.6, 0.3], "textcoords": "axes fraction",
              "arrowprops": {"arrowstyle": "->"}}},
  {"method": "plot", "args": [[6999.5], [-15]], "kwargs": {"marker": "o", "ls": "", "label": "fit"}},
  {"patch": "Rectangle", "args": [[6999.2, -18], 0.6, 8], "kwargs": {"fill": false}},
  {"method": "annotate", "args": ["T = 20 mK"], "kwargs": {"xy": [0.03, 0.92], "xycoords": "axes fraction"}}
]
```

### Coordinates

- *Calls use the units shown on the axes.* On a frequency axis shown in MHz, 7 GHz is `7000`. If
  the unit prefix of an axis is chosen automatically, it may change with the data or the style,
  and the annotations would land in the wrong place, so LBD warns, naming the axes your calls are
  on (`axvline` and `axvspan` are on the horizontal axis, `axhline` and `axhspan` on the vertical
  one, an `annotate` in `"axes fraction"` on none) and the prefix shown now. Fix that prefix for
  the quantity in the style, e.g. `{"quantities": {"freq": {"prefix": "G"}}}` for calls written
  for GHz (see [unit prefixes](scales-and-units.md)); fixing another prefix moves the calls.
- *Text in a corner*, independent of the data: `annotate` with `"xycoords": "axes fraction"`
  (0–1 across the plot), as in the last entry above.

### Text

- *Texts take no room in the layout*: the plot keeps its size whatever an annotation's text is. A
  text that runs off the figure is cut off there, and a note names the annotation.
- *Only JSON values* can be passed: numbers, text, lists, objects, `true`/`false`/`null`. Python
  objects such as `transform=ax.transAxes` can't; use the `…coords` options of `annotate` instead.
- *The style applies*: font size, line width and the colour cycle come from the style unless you
  set them; `"color": "C1"` is the second colour of the cycle. An entry with a `"label"` joins
  the legend.

### What is drawn, and when

- *Order*: LBD draws the plot, its title and tick setup first; then the calls on the axes, the
  axis objects, the right-hand axis and the colour bar, in the list's order; then the legend, made
  from everything with a label; then the calls on the legend. So nothing you set is overwritten:
  `tick_params` really changes the ticks.
- *On 3D bars* only text goes (the marks `letter` and `text`, calls such as `text` and
  `annotate`): lines, bands and shapes are flat, so they are refused, naming the entry.
- *One home for each setting*: a call that does what a plot setting does is refused and names it:
  `set_title` (use `title`), `set_xlabel` / `set_ylabel` (`x_label`, `y_label`), `set_xscale` /
  `set_yscale` (`x_scale`, `y_scale`), `legend` (the style's legend), `set_bbox_to_anchor` and
  `set_loc` on the legend (the style's legend position, `figure.axes.legend.anchor` and
  `location`), `twinx`, `twiny`, `secondary_xaxis`, `secondary_yaxis` (the right-hand axis),
  `set_xlim`, `set_ylim`, `set_xbound`, `set_ybound` (`limits`), `set_xticks`, `set_yticks`,
  `set_xticklabels`, `set_yticklabels` (`ticks`). In a file's saved view such an entry is left out
  with a warning; the others are drawn.
- *Not allowed*: `clear`, `cla`, `remove`, `draw`, `draw_artist`, `redraw_in_frame` and the
  `get_…` methods, which would remove the plot or do nothing (on the axis objects also
  `set_visible`, `set_units`, `set_converter`).
- *Errors*: an unknown name stops the plot with a suggestion (*no method 'axvlin'; did you mean
  axvline?*); an error from matplotlib names the entry (*annotations[2] (annotate): …*).

### Saved with the file

- *A call of the saved view is left out when its axis shows another prefix.* The saved view's
  calls were written for its axes as it shows them. When the figure shows one of those axes
  differently (you leave out a value, and the vertical axis turns from V to mV), such a call would
  be somewhere else in the data, so it isn't drawn and a note names it ("written for the vertical
  axis in V, which now shows mV"); a call you add or change is written for the axes as they are
  now and is drawn. [Moving files to another preset](index.md#moving-files-to-another-preset)
  leaves a file as it is, saying why, when the preset would show an axis with a call on it with
  another prefix. Marks (above) don't have this problem: they are in the data's own unit.
- *The matplotlib version*: annotations are matplotlib calls, so a much newer matplotlib could
  one day rename an option. Every saved view records the matplotlib version that wrote it
  (`/plot/matplotlib` in the file); an error message shows it when it differs from yours.

## How settings are checked

- *Errors.* A setting that can't work stops the plot with a message that lists the valid
  choices: an unknown key (`xscale` instead of `x_scale`), a value or axis that doesn't exist,
  an unknown `kind` or `complex` mode, `iq` for a plot that isn't a scatter plot, an `index`
  that is out of range or not a whole number, an annotation matplotlib doesn't have or can't
  draw. Text with math matplotlib can't read (between `$` signs) is refused naming the setting (`title`,
  `x_label`, `annotations[0].text`); in a label from the file it is shown as typed, with a note.
- *Warnings.* A setting that is valid but has no effect is ignored with a warning that names
  it: `color` on a curve, `series` when several values are plotted, an `index` for an axis that
  is drawn, a heat map of several values (only the first is shown).
- *Saved views are lenient.* A file's saved view may be older than its data. If it refers to
  something that no longer exists, that part is ignored with a warning and the default is used,
  so the file still opens.
- *Another plot leaves out what was made for the saved one* (another `kind` or `x`): labels,
  annotations, limits, ticks and curve looks, and with another `kind` its axes and sliders too.
  Which settings carry over: [What happens when you change the plot type](../viewer/plotting.md#what-happens-when-you-change-the-plot-type);
  `lbd.plot` follows the same rule.

LBD Viewer shows warnings as notes under the figure. It doesn't report a plot type's `options`
that don't apply to the chosen type, because it keeps them while you switch between types.


## Limits

A few things would take minutes to draw, or more memory than a computer has, so they are refused
at once with the reason and what to change:

| What | At most | Instead |
|---|---|---|
| Bars | 2,000 bars in one chart (groups × bars in a group) | Curves; or a shorter axis for the groups. LBD Viewer doesn't offer Bars for a value whose every axis is longer. |
| 3D bars | 64 × 64 cells | Matrix |
| An export | 20,000 px a side and 200 Mpx in all (the figure's size × its dpi, for every format: PDF and SVG draw their maps and dense scatter plots at that dpi too) | A smaller figure or a lower `figure.dpi` |
| Histogram | 10,000 bins | Fewer bins |
