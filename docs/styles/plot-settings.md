# Plot settings

The plot settings, the *view*, say what to draw: LBD's own data choices (the plot type, the
values, the axes, the sliders) and matplotlib's own settings for this one plot (limits, labels,
ticks, a curve's colour, lines and text drawn on it). A file keeps its view in `/plot` (the
attribute `spec`), so LBD Viewer and [`lbd.plot.plot`][lbd.plot.plot] draw it again as saved; the
same keys are `lbd.plot.plot`'s keyword arguments.

```json
{
  "lbd_view": 2,
  "kind": "curve", "values": ["signal", "phase"], "x": "freq", "series": "voltage", "complex": "db",
  "index": {"voltage": 3}, "right": ["phase"],
  "axes":       {"title": "Resonance", "xlabel": "Drive frequency (GHz)", "xscale": "log",
                 "xlim": [6.99e9, 7.01e9], "xticks": [6.99e9, 7e9], "xticklabels": ["−", "f0"]},
  "right_axes": {"ylim": [null, 0]},
  "lines":      [{"value": "signal", "index": 2, "color": "C3", "linestyle": "--"}],
  "calls":      [{"method": "axvline", "args": [6994460000], "kwargs": {"linestyle": ":", "label": "centre"}}]
}
```

Every key is optional; missing keys get defaults, and keys you give win over the ones saved in
the file. A setting matplotlib has is stored as matplotlib's: its name, its shape, its value. How
a figure *looks* in general (fonts, sizes, ticks, colours) is the [style](settings.md), not the
view.

!!! tip "The file's numbers"
    Every number in a view is the file's number, as stored (after the complex mode): a limit,
    a tick, a call's position. A frequency stored in Hz is written in Hz (`7e9`), also where the
    axis shows GHz, so a saved view means the same whatever unit prefix the data or the style
    gives the axis ([unit prefixes](scales-and-units.md#unit-prefixes)).

## LBD's data choices

| Key | Type | Default | Meaning |
|---|---|---|---|
| `lbd_view` | number | `2` | The view's format (2). Every writer puts it in; a view without it, or with a lower number, was made by an older LBD and is [not read](#a-view-made-by-an-older-lbd). |
| `kind` | text | `"auto"` | `curve`, `scatter`, `heatmap`, `matrix`, `bars`, `bars3d`, `histogram` (Explore only: computed), or `auto`: `heatmap` when the value has two or more axes with more than one point, else `curve`. Axes with a single point are fixed parameters. |
| `values` | list of names | the first value with axes, by name | Values to plot. A file has no order of values: read from a file they are listed by name (a dataset made in a script and not yet saved keeps the order the values were added in). Curves, scatter and bars can show several; heat maps and matrices use the first. Single numbers (values without axes) can only be drawn as bars; the viewer lists them with the values. |
| `complex` | text | `"abs"` | How complex values are shown: `abs` (magnitude), `db` (20·log₁₀\|z\|), `phase` (radians), `phase_deg` (degrees), `phase_unwrap` and `phase_deg_unwrap` (the phase without its 2π jumps along the horizontal axis; missing points are skipped), `real`, `imag`, for scatter only `iq` (the I/Q plane), for matrices, bars and 3D bars `re_im` (both parts side by side, for 3D bars one above the other in a figure narrower than twice its height; matrices and 3D bars of complex numbers start with it), and for 3D bars `abs_phase` (height the magnitude, colour the phase). Real values are shown as they are (with a warning if you asked for another mode). |
| `x` | name | the value's last axis | Horizontal axis. Heat maps: an axis. Curves and scatter: an axis, or a *value* with the same axes as the plotted one (value against value; for curves each trace is then drawn at its own x, along the value's last swept axis). Curves of a further value without this axis are drawn along its own axis of the same unit (e.g. 18 widths solved in a simulation beside the 241 of a formula, both in m), when it has exactly one; an axis of named points is shared only as the same axis. |
| `y` | axis name | the last remaining axis | Heat maps, matrices and 3D bars: the vertical axis (the rows). |
| `series` | axis name or `"none"` | the first other axis | Curves of a 2-D (or higher) value: one curve per point of this axis. `"none"` draws one curve and uses a slice instead. With several values: only when given (by default each value is one curve); the further values take it too when they have this axis, else their own first other axis. Bars: the bars in a group. |
| `series_of` | object `{value: axis name or "none"}` | as `series` says | Curves of several values: a further value's own series axis, e.g. `{"Z0_hfss": "case"}`, or `"none"` for one curve of it with a slider. |
| `select` | object `{axis: [positions]}` | every curve | Curves of a `series` axis: the curves drawn, by their positions on it (0-based; at least one curve of the plot), e.g. `{"cov[1·2]": [0, 3]}` for a matrix's entries I·I and Q·Q; values with series axes of their own: one entry per axis (an axis without one draws every curve). The *Curves shown* lists. |
| `color` | name or `"none"` | a new scatter plot: an axis with names for its points (at most 32) | Scatter: colour the points by an axis (its coordinates) or by a value with the same axes. A short axis (e.g. the prepared state) gets one colour per point and a legend; a longer axis or a value gets a colour bar. Histogram: one histogram per point of this axis. |
| `index` | object `{axis: index}` | `0` for each | For every dimension not shown, which point to show (0-based, whole numbers; `-1` is the last point; sliders in the viewer). Scatter: by default *all* points are drawn; an axis listed here is fixed at that index. |
| `all` | list of axis names | none | Scatter, histogram and bars: axes whose points all go in, instead of a slider (`index`). Bars: each bar then stands for all its numbers, shown as `stat` (Explore only). |
| `plugins` | object `{plugin id: version}` | none | What the view records: the plugins of LBD Viewer its parts come from, each with its version, e.g. `{"lbd-fit": "1.2.0"}`. LBD Viewer writes it; a program normally leaves it out. |
| `right` | list of names | the values of a second unit | Curves: the values drawn on a *right-hand axis*, a second matplotlib Axes with its own numbers, unit prefix and scale. Missing (or an empty list): automatic, by unit (the first value's unit on the left, another unit on the right, as in Explore); a third unit is an error (plot it in another figure). Chosen, it also puts values of one unit on two axes (very different ranges). Each side shows one unit; at least one value stays on the left. Its curves are dashed (the style's `kwargs.right_lines`) and, alone, it takes its curve's colour (the style's `lbd.right_axis.match_color`); one legend shows both sides; the grid is the left axis'. In Python, [`lp.right_axis(ax)`][lbd.plot.right_axis] gives that Axes. Explore uses its own rule (by unit) and doesn't read this. |
| `steps` | list of operations | none | Curves and heat maps: operations on the data, in order, as Explore's **Operations** list them, e.g. `[{"op": "subtract_mean", "along": "x"}]` (each step: `op`, `along` `"x"` or `"traces"`, `on`, and its parameters). LBD's own pages never put any here: **Open in Figure** leaves Explore's operations out, and Explore keeps its list with its own view. A plugin may put some here; a figure and `lp.plot` then draw the view with them. An operation that can't apply is said, and the figure shows the result of the ones before it. |

## matplotlib's settings for this plot

| Key | What it holds |
|---|---|
| `axes` | matplotlib's Axes properties, as `Axes.set` takes them: `title`, `xlabel`, `ylabel`, `xlim`, `ylim`, `xticks`, `xticklabels`, `xscale`, `aspect` … ([below](#axes-and-right_axes)) |
| `right_axes` | the right-hand axis' own: its `ylabel`, `ylim`, `yscale`, `yticks`, `yticklabels`, `ymargin`, `autoscaley_on` |
| `mappable` | the colours drawn from the data: `clim` (the colour limits), `norm` (`linear` or `log`), `cmap`, `alpha` |
| `kwargs` | arguments of the calls LBD makes, over the style's: `colorbar` (with its `label`), `view_init` (the 3D view: `elev`, `azim`, `roll`), `set_box_aspect` (the 3D box: `zoom`, `aspect`) |
| `lines` | each curve's look: matplotlib's Line2D properties ([below](#lines-each-curves-look)) |
| `calls` | matplotlib calls on the plot: lines, bands, text, arrows, shapes ([Calls](#calls)) |
| `lbd` | each plot type's own choices: `{"matrix": {"digits": 2}}` ([below](#each-plot-types-own-choices-lbd)) |
| `drawings` | drawings added to the plot, of types added to LBD later: `[{"type": …, "options": {…}}]` ([below](#places-that-can-grow)) |

### `axes` and `right_axes`

Any property `Axes.set` takes, by matplotlib's full name and with one spelling for each setting:
`xlim`, not `xbound` or `xinverted`. LBD checks the values it gives a meaning to and lets
matplotlib check the others, so a wrong one is refused naming it.

- *Labels.* `xlabel`, `ylabel` (and `right_axes.ylabel`, `kwargs.colorbar.label`) left out are
  automatic: the value's label with its unit as shown, *Frequency (GHz)*. Typed, the text is
  matplotlib's whole label: nothing is added, so write the unit yourself when you want one.
  Math is allowed between dollar signs, e.g. `"$|z|$"` or `"$T_1$"`.
- *Limits* `xlim`, `ylim`: `[from, to]` in the file's numbers, `null` for automatic at one end;
  from the higher number to the lower one turns the axis round. They win over a quantity's fixed
  scale (automatic < the quantity's fixed scale < `axes`). On a log axis a limit must be above 0.
- *Ticks* `xticks`, `yticks` (the file's numbers) with `xticklabels`, `yticklabels` (one text for
  each tick, whole: no unit added). As in matplotlib, typed ticks may widen the range when no
  limits are set; limits, applied after the ticks, still win. How tick numbers are written and
  how many there are otherwise is the style's.
- *Scales* `xscale`, `yscale`: `linear` or `log` only (LBD's checks and the unit prefix on the
  tick labels exist for these two). On a log axis, places at or below 0 are left out, with a note;
  a quantity with `"scale": "log"` makes the vertical axis log too, and `axes.yscale` wins over it.
- *Equal axes*: `"aspect": "equal"` with `"adjustable": "datalim"`: one stored unit as long both
  ways. The Figure page's Equal axes writes this pair.
- *Not in a view*, each refused with the reason: what needs a Python object or reaches outside
  the figure (`transform`, `url`, `gid`, `picker` …), what LBD lays out itself (`position`,
  `visible`, `zorder`, `label` …), and the colour cycle (the style's `rcparams` `axes.prop_cycle`).

Every other property works as in matplotlib: `facecolor`, `frame_on`, `xmargin`, `box_aspect` …

### `lines`: each curve's look

`[{"value": "S21", "index": 1, "color": "#D55E00", "marker": "o", "linestyle": "--", "label": "at −20 dBm"}]`:
`value` and, with one curve per point of an axis, `index` (its position on that axis) say which
curve; any Line2D property by its name (`color`, `linewidth`, `linestyle`, `marker`, `markersize`,
`alpha`, `zorder`, `label` …; `c`, `lw`, `ls` are written in full). Not: what would replace the
data or need a Python object (`xdata`, `transform`, `path_effects` …). A record that matches no
curve is not used, with a warning. The look of every curve is the style's (`rcparams` `lines.*`).

### `mappable` and `kwargs`

`mappable` takes `clim`, `norm`, `cmap` and `alpha` only: the other settings of the drawn colours
(the data, the points' places and sizes) would replace the data. `mappable.clim` is in the file's
numbers; with a log `norm` both ends are above 0.

`kwargs` takes `colorbar` (`fig.colorbar`'s arguments, e.g. `{"ticks": [-20, -10, 0], "extend":
"min", "label": "|S21| (dB)"}`), `view_init` and `set_box_aspect` (3D bars: the angle and the
box; dragging the 3D picture in Explore writes them). The view's `kwargs` go over the style's. The
legend is the style's (`kwargs.legend`, `rcparams` `legend.*`), so every figure drawn with one
style has it alike: `kwargs.legend` in a view is refused.

### Each plot type's own choices: `lbd`

`lbd` holds one object per plot type, so a choice of one type is kept while you switch to another
and back. Figures (`lbd.plot`, the Figure page) refuse the ones marked *Explore only*: they
compute new numbers ([computed plots are Explore's](../viewer/plotting.md#computed-plots-are-explores)).

| Matrix: `lbd.matrix` | Default | Meaning |
|---|---|---|
| `numbers` | `true` | each cell's number |
| `digits` | `3` | significant digits of those numbers (1 to 9) |
| `range` | from the numbers | the colour range: `auto`, `unit` (0 to 1), `signed` (−1 to 1) |
| `row_sums` | `false` | each row's sum (*Explore only*) |

| Bars: `lbd.bars` | Default | Meaning |
|---|---|---|
| `layout` | `grouped` | `grouped` or `stacked` |
| `numbers` | `false` | the numbers at the bars |
| `stat` | `mean` | with `all` (*Explore only*: computed): `mean`, `median`, `max`, `min`, `sum`; empty points are left out |
| `errors` | `false` | with `all` (*Explore only*): error bars of one standard deviation, `sd` (of N − 1) or `sd_n` (of N) |

| Heat map: `lbd.heatmap` | Default | Meaning |
|---|---|---|
| `cells` | `auto` | a map of a variable sweep (a value on an axis group): `auto`, `rows`, `nearest` or `smooth` ([Heat map](../viewer/plot-types.md#heat-map)); on a map on a grid it does nothing, so it is refused there |

| Scatter: `lbd.scatter` | Default | Meaning |
|---|---|---|
| `sides` | `false` | histograms of the points beside the plot (*Explore only*) |

| Histogram (*Explore only*): `lbd.histogram` | Default | Meaning |
|---|---|---|
| `bins` | `auto` | how many bins: `auto` or a whole number from 2 to 10 000 |
| `hist_style` | `bars` | `bars` or `outline` (several histograms are always outlines) |
| `hist_y` | `count` | the height: `count`, `fraction` or `density` |

3D bars have no choices of their own here: their angle is `kwargs.view_init`. The style's own
choices of a type (`lbd.bars.width` …) are the style's: given in a view they are refused, and the
other way round.

### Places that can grow

Some lists can take entries added to LBD later (from Python, with `register` in the module named):
LBD's own entries are there, and an added one is listed, drawn and saved like them.

- *Complex values* (`complex`, `lbd.plot.value_forms`): the forms of a complex value. The view
  keeps the form's name.
- *Drawing additions* (`drawings`, `lbd.plot.additions`): LBD has none of its own. Each entry
  names its type and gives its options; they are drawn in list order after `lines`
  ([the order](#the-order-lbd-applies)), and a labelled one joins the legend. Like `calls`, they
  are made for the plot drawn: another plot type or another horizontal axis leaves them out.
- *Axis formats* (`lbd.<type>.axis_formats`, `lbd.plot.ticks`): how an axis writes its numbers,
  `{"x": <format>}` for `x`, `y`, `right` and `color`. LBD's own is `number` (the number with the
  unit prefix); another one writes the file's numbers its way, so the automatic label shows the
  stored unit. The Figure page's Axes section shows a **Labels** choice when there is more than
  LBD's own.
- *Plot options* (`lbd.<type>.plugins.<name>`, `lbd.plot.kinds`): options on a plot type declared
  by something added later, under its name; drawn right after the type draws.

A view that names an entry this LBD doesn't have (added on another computer) is drawn without it,
with a note saying which (a complex value: its magnitude); the others stay in the view.
A wrong one is refused when given and left out of a saved view with a note, as every setting.

### What each plot type sets itself

Some settings are made by the drawing of one plot type, so a view can't set them for it: given,
they are refused ("set by LBD for Matrix: …"); in a saved view, left out with a note. A style is
for every plot type, so its settings in the last column are not refused, only not used by that
type.

{{ set_by_lbd_table() }}

LBD Viewer's forms mark these settings: on the Figure page such a field reads "set by LBD for
Matrix: …" with no input, for the plot type shown; on the Styles page the field keeps its input
and says which plot types set it themselves.

### Scatter modes

| You want | View |
|---|---|
| Measured points against an axis | `{"kind": "scatter", "values": ["signal"], "x": "freq"}` |
| One value against another, point by point | `{"kind": "scatter", "values": ["Q"], "x": "I"}` |
| A complex value in the I/Q plane | `{"kind": "scatter", "values": ["z"], "complex": "iq"}` |
| …coloured by a third quantity | add `"color": "voltage"` (an axis) or `"color": "T"` (a value) |

Curves of a `series` axis, and scatter points coloured by an axis, get one colour of the style's
colour cycle each and a legend entry (*Voltage = 0.5 V*). When the axis has more points than the
cycle has colours, they are coloured along `image.cmap` instead, with a colour bar for that axis
(several values: each value's curves in a line style of their own). An axis of named points
(`elements`) always gets a legend of its names; when they are long or many for the figure, without
their axis' label, ended with "…", or (many) in a slightly smaller font, and left out with a note where even that has no room; past the cycle's colours they come again with the
next line style (dashed, dotted …), as do the curves of several values with series axes.
A scatter plot also uses a colour bar when the style fixes a colour scale for the axis (`vmin`,
`vmax` or `cmap` in its quantity), or when it is coloured by a value.

### A slice of a value

A value `T(a, b, c)` as a heat map of `b` (vertical) against `c` (horizontal), at the third
point of `a`:

```json
{"kind": "heatmap", "values": ["T"], "x": "c", "y": "b", "index": {"a": 2}}
```

## Calls

<span id="annotations"></span>`calls` (called annotations on the Figure page) adds anything matplotlib can draw on the plot: reference lines, shaded bands, text,
arrows, markers, rectangles. Each entry names a matplotlib method and its arguments, exactly as
you would call it in Python, with its numbers in the file's numbers. LBD checks that matplotlib
has that method and that no setting above does its job; the arguments are matplotlib's. Two
complete examples: [state centres on a single-shot heat map](../examples/heatmap_single_shot.md)
and [a box saved with the file](../examples/box_power_sweep.md).

| Entry | Calls | Use for |
|---|---|---|
| `{"method": "<name>", "args": [...], "kwargs": {...}}` | `ax.<name>(*args, **kwargs)`, any [Axes method](https://matplotlib.org/stable/api/axes_api.html) | `axvline`, `axhline`, `axvspan`, `axhspan`, `text`, `annotate`, `plot`, `fill_between`, `errorbar`, `tick_params`, … |
| `{"patch": "<name>", "args": [...], "kwargs": {...}}` | `ax.add_patch(matplotlib.patches.<name>(*args, **kwargs))` | `Rectangle`, `Circle`, `Ellipse`, `Polygon`, `FancyArrowPatch`, … |
| `{"on": "<target>", "method": "<name>", …}` | the method of another of the plot's objects | `"on": "xaxis"` / `"yaxis"`: `set_label_position`, `set_major_formatter` with a format text such as `"{x:.2f}"`; `"colorbar"`: the colour bar; `"legend"`: `set_title`; `"right_axes"`: the right-hand axis |

`args`, `kwargs` and `on` (`axes`, `xaxis`, `yaxis`, `right_axes`, `colorbar`, `legend`; default
`axes`) are optional. A target the plot doesn't have is an error that says so ("this plot has no
colour bar"). The Figure page's **Annotations** section adds `axvline`, `axhline`, `axvspan`,
`axhspan` and `annotate` calls by clicking on the figure.

### An example

Lines, a band, an arrow, a box and a text that mark a dip at 6.9995 GHz (stored in Hz):

```json
"calls": [
  {"method": "axvline", "args": [6.9995e9], "kwargs": {"linestyle": ":", "color": "0.4"}},
  {"method": "axvspan", "args": [6.9993e9, 6.9997e9], "kwargs": {"alpha": 0.15}},
  {"method": "annotate", "args": ["$\\omega_\\mathrm{r}$"],
   "kwargs": {"xy": [6.9995e9, -15], "xytext": [0.6, 0.3], "textcoords": "axes fraction",
              "arrowprops": {"arrowstyle": "->"}}},
  {"method": "plot", "args": [[6.9995e9], [-15]], "kwargs": {"marker": "o", "linestyle": "", "label": "fit"}},
  {"patch": "Rectangle", "args": [[6.9992e9, -18], 0.6e6, 8], "kwargs": {"fill": false}},
  {"method": "annotate", "args": ["T = 20 mK"], "kwargs": {"xy": [0.03, 0.92], "xycoords": "axes fraction"}}
]
```

### Coordinates and text

- *The file's numbers.* A call's positions are the file's numbers, as the view's limits: 7 GHz
  stored in Hz is `7e9`, whatever prefix the axis shows. The call stays on its data when the
  prefix changes.
- *Text in a corner*, independent of the data: `annotate` with `"xycoords": "axes fraction"`
  (0–1 across the plot), as in the last entry above.
- *Calls widen the automatic range* exactly as matplotlib's calls do: a line outside the data
  makes room for itself, unless the view's limits are set.
- *Texts take no room in the layout*: the plot keeps its size whatever a call's text is. A text
  that runs off the figure is cut off there, and a note names the call.
- *Only JSON values* can be passed: numbers, text, lists, objects, `true`/`false`/`null`. Python
  objects such as `transform=ax.transAxes` can't, nor arguments that reach outside the figure
  (`url`, `gid`, `picker` …); use the `…coords` options of `annotate` instead.
- *The style applies*: font size, line width and the colour cycle come from the style unless you
  set them; `"color": "C1"` is the second colour of the cycle. An entry with a `"label"` joins
  the legend.

### What is drawn, and when

- *Order*: LBD draws the plot, its scales, colour bar, labels and ticks first; then `axes`,
  `right_axes` and `lines`; then the calls on the axes, the axis objects, the right-hand axis and
  the colour bar, in the list's order; then the legend, made from everything with a label; then
  the calls on the legend ([the order](#the-order-lbd-applies)). So nothing you call is
  overwritten: `tick_params` really changes the ticks.
- *A formatter of your own*: an axis given a `set_major_formatter` call (or typed tick labels)
  no longer shows LBD's unit prefix, so its automatic label shows the stored unit (*Frequency
  (Hz)*); a typed label stays as typed.
- *On 3D bars* only text goes (calls such as `text`, `text2D` and `annotate`): lines, bands and
  shapes are flat, so they are refused, naming the entry.
- *One home for each setting*: a call that does what a setting of the view or the style does is
  refused and names that setting: every `set_…` of an `axes` property (`set_title`, `set_xlabel`,
  `set_xlim`, `set_xscale`, `set_xticks` …: use `axes`), `set` (the `axes` group), `semilogx`,
  `semilogy`, `loglog` (`axes.xscale`, `axes.yscale`), `axis` (`axes.xlim`, `ylim`, `aspect`),
  `margins` (`axes.xmargin`, `ymargin`), `invert_xaxis`, `invert_yaxis`, `set_xbound`,
  `set_ybound`, `set_xinverted`, `set_yinverted` (`axes.xlim`, `ylim`: from the higher number to
  the lower), `legend` (the style's legend), `twinx`, `twiny`, `secondary_xaxis`,
  `secondary_yaxis` (`right`), `view_init` (`kwargs.view_init`), `set_prop_cycle` (the style's
  `axes.prop_cycle`); on `xaxis` / `yaxis`: `set_ticks`, `set_ticklabels`, `set_label_text`,
  `set_inverted`, `set_view_interval`, `set_data_interval` (the `axes` ticks, labels and limits);
  on the colour bar: `set_ticks`, `set_ticklabels` (`kwargs.colorbar.ticks`), `set_label`
  (`kwargs.colorbar.label`), `set_alpha` (`mappable.alpha`); on the legend: `set_bbox_to_anchor`
  and `set_loc` (the style's `kwargs.legend.bbox_to_anchor`, `legend.loc`). The same holds on
  `right_axes`. In a file's saved view such an entry is left out with a warning; the others are
  drawn.
- *Not allowed*: `clear`, `cla`, `remove`, `draw`, `draw_artist`, `redraw_in_frame` and the
  `get_…` methods, which would remove the plot or do nothing (on the axis objects also
  `set_visible`, `set_units`, `set_converter`).
- *Errors*: an unknown name stops the plot with a suggestion (*no method 'axvlin'; did you mean
  'axvline'?*); an error from matplotlib names the entry (*calls[2] (annotate): …*).
- *The matplotlib version*: calls are matplotlib's, so a much newer matplotlib could one day
  rename an option. Every saved view records the matplotlib version that wrote it
  (`/plot/matplotlib` in the file); an error message shows it when it differs from yours.

## The order LBD applies

A view is applied in one order, never the JSON's key order:

1. matplotlib's own defaults, then the style's `rcparams`;
2. LBD draws: the scales (`axes.xscale`, `yscale`, `right_axes.yscale`) and the colours
   (`mappable.norm`, `clim`) are set once, when the data is drawn; LBD's calls with their
   `kwargs`; the colour bar after the colour norm; the automatic labels; LBD's ticks; last, the
   unit prefix on the tick labels, on every axis whose formatter the settings don't give;
3. `axes`, then `right_axes`, each: `aspect` with `adjustable`; ticks with their labels; limits;
   title and labels; every other property. Scales are not set again;
4. `lines`; then the right-hand axis' colour (`lbd.right_axis.match_color`), so it takes a line's
   colour from `lines`; then the `drawings`, in list order;
5. the calls on `axes`, `xaxis`, `yaxis`, `right_axes` and `colorbar`, in list order;
6. the legend (LBD's automatic rule, the style's `lbd.legend`), from every labelled artist;
7. the calls on the legend.

## How settings are checked

- *Errors.* A setting that can't work stops the plot with a message that lists the valid
  choices: an unknown key (`xscale` at the top instead of in `axes`), a value or axis that
  doesn't exist, an unknown `kind` or `complex` mode, `iq` for a plot that isn't a scatter plot,
  an `index` that is out of range or not a whole number, a property or call matplotlib doesn't
  have or can't take. Text with math matplotlib can't read (between `$` signs) is refused naming
  the setting (`axes.title`, `calls[0]`); in a label from the file it is shown as typed, with a
  note.
- *Warnings.* A setting that is valid but has no effect is ignored with a warning that names
  it: `color` on a curve, `series_of` when one value is plotted, an `index` for an axis that
  is drawn, a heat map of several values (only the first is shown).
- *Saved views are lenient.* A file's saved view may be older than its data. If it refers to
  something that no longer exists, that part is ignored with a warning and the default is used,
  so the file still opens. Names this LBD doesn't know (a program or a newer LBD wrote them) are
  kept in the file but not used, with a note that names them, with a "did you mean" as below.
- *Another plot leaves out what was made for the saved one* (another `kind` or `x`), path by
  path: the axes' positions and texts (`axes.xlim`, `axes.xlabel` …), `aspect`, `right_axes`,
  `mappable.clim`, `kwargs`, `lines` and `calls`; with another `kind` its axes and sliders too.
  The title, the scales and every other `axes` look carry over. Another complex mode leaves out
  what was made for the saved one (`axes.ylim`, `yticks`, `mappable.clim`, `norm`,
  `kwargs.colorbar.ticks` …). Which settings carry over:
  [What happens when you change the plot type](../viewer/plotting.md#what-happens-when-you-change-the-plot-type);
  `lbd.plot` follows the same rule.

LBD Viewer shows warnings as notes under the figure. It doesn't report a plot type's own choices
(`lbd`) that don't apply to the chosen type, because it keeps them while you switch between types.

### Names a program may use

A view has only the names on this page: at the top, LBD's data choices (`kind` … `steps`), the
groups (`axes`, `right_axes`, `mappable`, `kwargs`, `lines`, `calls`, `lbd`) and `lbd_view`
([the spec](../format.md) lists them). A view a program sets with another name is refused in
every language, naming it and the closest name, if one is close. A title, a y label and lines
set at the top:

<!-- no-check -->
```python
d.plot = {"kind": "curve", "title": "Sweep", "y_label": "Signal (V)",
          "annotations": [{"method": "axvline", "args": [7e9]}]}
```

are refused with *unknown plot setting(s) 'annotations', 'title' (did you mean 'axes.title'?),
'y_label' (did you mean 'axes.ylabel'?)*. They belong in `axes` and `calls`:

```python
d.plot = {"kind": "curve", "axes": {"title": "Sweep", "ylabel": "Signal (V)"},
          "calls": [{"method": "axvline", "args": [7e9]}]}
```

A file whose view has such names (written by a program with HDF5 directly, or by a newer LBD) is
read and saved again keeping them, and reading it names them: *the saved view has setting(s)
this LBD doesn't know: … They are kept in the file but not used.*

### A view made by an older LBD

A saved view without `"lbd_view": 2` (LBD 2.0 and before wrote `x_scale`, `limits`, `curves`,
`annotations`, `options` …) is not read and not converted: the file draws as having no saved
view, reading it says so once, and File contents has a line for it. The next **Save view** (or
`lbd.set_plot`, `d.plot = …`) replaces it whole. Save the view again in this LBD to keep a
figure as it was.

## Limits

A few things would take minutes to draw, or more memory than a computer has, so they are refused
at once with the reason and what to change:

| What | At most | Instead |
|---|---|---|
| Bars | 2,000 bars in one chart (groups × bars in a group) | Curves; or a shorter axis for the groups. LBD Viewer doesn't offer Bars for a value whose every axis is longer. |
| 3D bars | 64 × 64 cells | Matrix |
| An export | 20,000 px a side and 200 Mpx in all (the figure's size × its dpi, for every format: PDF and SVG draw their maps and dense scatter plots at that dpi too) | A smaller figure or a lower `savefig.dpi` |
| Histogram | 10,000 bins | Fewer bins |
| Typed ticks | 1,000 on one axis | Fewer ticks |
