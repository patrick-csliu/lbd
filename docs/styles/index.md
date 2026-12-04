# How styles work

A figure is the data's plot settings plus a style: this page says how the two fit together.
LBD draws every figure with matplotlib, in LBD Viewer and in Python (`lbd.plot`):

- A *style* controls how it looks: size, fonts, frame, ticks, colours, markers, colour maps and
  fixed scales. Styles are named *presets* (Styles page, shared with Python) or *style files*
  (`*.lbd.json`). A data file can also carry its own style changes. Styles are for figures (the
  Figure page, exports, `lbd.plot`); Explore and the Library's previews have their own look.
- The *plot settings* (the view) control what is drawn: which values, curve / scatter / heat
  map, which axis is horizontal, how complex data is shown, and this plot's own limits, labels
  and lines ([Plot settings](plot-settings.md)).

Both are JSON objects. You can edit them in the viewer, write them from code (the dataset's plot
and style fields, e.g. `d.plot` / `d.style` in Python), or pass them to
[`lbd.plot`](../python/plotting.md).

## Structure

A setting matplotlib has is stored as matplotlib's: its name, its shape, its value. So most of a
style is matplotlib's own settings (its *rcParams*, as in a `matplotlibrc` or `.mplstyle` file),
and LBD adds only what is its own:

```
style
├── lbd_style      4: the style's format
├── rcparams       matplotlib's settings by their names: "figure.figsize", "font.size", "axes.linewidth" …
├── kwargs         arguments of the calls LBD makes: the scatter points, the colour bar, the legend …
├── lbd            LBD's own choices: when the automatic legend shows, how units are written …
└── quantities     fixed scales per quantity (colour range, scale, unit prefix)
```

```json
{
  "lbd_style": 4,
  "rcparams": {"figure.figsize": [4.724, 2.52], "font.size": 9, "axes.grid": true},
  "kwargs": {"colorbar": {"pad": 0.02}},
  "lbd": {"labels": {"unit_format": "bracket"}},
  "quantities": {"signal.db": {"vmin": -20, "vmax": 0}}
}
```

The same parts appear on the viewer's Styles page and in style files. Every key is optional: a
preset or a file's style only needs the settings it changes. Units are matplotlib's: the figure
size in inches (the forms show mm), line widths and font sizes in points (1 pt = 1/72 inch ≈
0.353 mm). Every setting: [Style settings](settings.md).
## How a style is put together

Exactly one style applies to a figure. It is chosen in this order:

1. the preset or style file picked in the viewer's **Preset or the file's style** box (or passed
   as `style=` in Python);
2. otherwise the style saved in the file: **Save view** stores the style whole (`style_base`,
   with its name in `style_name`), so the file draws the same figure on any computer, whatever
   the presets there;
3. otherwise, for a file without a saved style, the preset its `style_name` names, if it exists
   on this computer;
4. otherwise the `default` preset (set on the Styles page).

Files never follow a preset by themselves: see [Moving files to another preset](#moving-files-to-another-preset).

The final style is built by layering, where later layers win, key by key:

```
matplotlib's defaults  ←  LBD's built-in style  ←  the style chosen above  ←  the file's own style  ←  unsaved changes in the viewer
```

So `{"rcparams": {"font.size": 9}}` changes only the font size. LBD draws from matplotlib's own
defaults, never from a `matplotlibrc` on the computer or a style used earlier in a Python
session, so a style draws the same figure everywhere. Presets store only what differs from the
built-in style; style files store the complete style.

Styles and presets made by an older LBD (style format 3 and before, with `figure`, `width_mm` …)
are not read and not converted: the Styles page lists such presets as made by an older LBD, to
delete or make again, and a file whose saved style is older draws with its preset or the default,
saying so.

The built-in preset `default` is the journal style for APS and AIP: one column
85 × 64 mm, Arial 10 pt for all text, 600 dpi ([why](#the-default-style-and-journal-rules)). It
can be changed (**Reset** restores it) but not deleted. Make your own presets for anything else:
the [Style gallery](../examples/style-gallery.md) shows common ones (a thesis, slides, two
columns, …) with their settings.

## Moving files to another preset

A saved file carries its style whole, so changing a preset changes no file by itself; you choose
which files follow:

- *Files saved with that preset:* after **Save** on the Styles page, a bar says how many files in
  your Library were saved with it. **Choose files…** lists them, grouped by whether their saved
  style has the same settings as the preset now, with the settings that change; tick those that
  should take the preset as it is now (a published paper's keeps its look) and **Update**, which
  runs in **Jobs** in the status bar. **Files using it…** opens the same list later. Only their
  saved style changes: not their data, plot settings or own style changes. See
  [Update files saved with it](../viewer/styles-page.md#update-files-saved-with-it).
- *Files saved with another look* (another preset, or none): open each in Figure, choose the
  preset in **Preset or the file's style** and **Save view**. For many files, a script does it at
  once: [`lp.restyle(paths, "thesis")`][lbd.plot.restyle] (Python).

## The default style and journal rules

The built-in default is made for APS (Physical Review) and AIP journals. It follows every
figure rule both publishers state; where they differ, it uses the stricter one (AIP's).

| Rule | Source | Default |
|---|---|---|
| Width ≤ 8.5 cm for one column, ≤ 17 cm for two | AIP (APS: 8.6 cm column) | 85 × 64 mm (`figure.figsize` in inches); for two columns set it to `[6.693, 2.520]` (170 mm) |
| Height ≤ 21.1 cm | AIP | 64 mm |
| Text ≥ 8 pt (APS: ≥ 2 mm, about 5.7 pt) | AIP | all text 10 pt: axis titles, tick numbers, legend, title |
| No large differences in lettering size | AIP | one size for all text |
| Lines ≥ 0.5 pt | APS and AIP | frame and major ticks 0.6 (`axes.linewidth`, `xtick.major.width`), minor ticks 0.5, grid 0.5, curves 1.0 (`lines.linewidth`) |
| Units in parentheses: `Frequency (GHz)` | APS | `lbd.labels.unit_format: paren` |
| Line art at 600 dpi | AIP (APS: preferably ≥ 600) | 600 dpi (`savefig.dpi`) |
| Fonts embedded; no unusual fonts | AIP / APS | Arial, embedded in PDF (TrueType) |
| Readable in greyscale print | APS | colours ordered by grey level; viridis colour map |

What a style can't do for you, so check it in each figure:

- *Panel labels* (a), (b), … (APS and AIP).
- *No ×10ⁿ above an axis.* APS wants the factor in the unit: `Counts (10⁶)`, not `×10⁶`. Use
  base units with [unit prefixes](scales-and-units.md#unit-prefixes), or divide the data and
  write the factor in the label. The built-in style sets `axes.formatter.useoffset` to `false`.
- *Captions* belong in the paper, not in the figure; captions of colour figures may need
  "(Color online)" (APS).

Sources: [APS — Information for Contributors](https://journals.aps.org/prmaterials/authors/information-for-contributors),
[APS — color online figures](https://journals.aps.org/prl/authors/guide-acceptable-color-online-figures-h24),
[AIP Publishing — Author Instructions](https://publishing.aip.org/resources/researchers/author-instructions/).
For another journal (e.g. Nature Physics: 89 mm, 5–7 pt sans-serif), make a preset with its
values.

