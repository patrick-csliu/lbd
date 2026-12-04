# Style files and export

Where a style lives outside the viewer: in a style file, inside a data file, as a matplotlib
`.mplstyle` file, and in exported figures.

## Style files

A style file is the complete style as JSON, named `<name>.lbd.json`:

```json
{
  "lbd_style": 4,
  "name": "thesis",
  "description": "Thesis figures, serif text, 120 mm wide",
  "rcparams": {"figure.figsize": [4.724, 3.15], "savefig.dpi": 300, "font.family": ["DejaVu Serif"], "...": "..."},
  "kwargs": {"scatter": {"s": 6.25, "alpha": 0.6, "linewidths": 0}, "...": "..."},
  "lbd": {"legend": {"show": "automatic", "max_entries": 6}, "...": "..."},
  "quantities": {}
}
```

- *Viewer, Styles page:* **Export .lbd.json** downloads the selected preset as a file;
  **Import…** adds a file as a new preset (you choose its name; an existing preset is never
  overwritten).
- *The Files sidebar* (Figure page): `.lbd.json` files in your folders are listed with a ✎ icon.
  Clicking one previews it on an open data file; **Import as preset** adds it.
- *Python:* `lbd.plot.load_style("thesis.lbd.json")`, `Style.load(path)`, `style.save(path)`.
  See [lbd.plot](../python/plotting.md).

Keep the style file of a paper next to its data, so anyone can make the figures again exactly.
Files may also be partial (only some keys); missing keys use LBD's built-in style. A style file
made by an older LBD (an `lbd_style` below 4, or none, with `figure`, `width_mm` …) is not read: loading
or importing it says so; make the style again in this LBD.

### Settings from a newer LBD

A style file or preset written by a newer LBD may hold settings this version doesn't know, a value
of a known setting it can't take (a new legend place, say), or a matplotlib setting
(`rcparams`) this computer's matplotlib doesn't have. They are *never lost*:

- Drawing leaves each of them out with a warning naming it; the rest of the style is used.
- The Styles page shows them under **Kept from a newer LBD** (read-only). **Save**, **Export
  .lbd.json**, **Import…** and **Duplicate** keep them unchanged, so the newer LBD finds them again.
- A data file saved with such a preset (**Save view**, **Files using it…**) gets the preset as this
  LBD draws it: the settings kept from a newer LBD stay in the preset, not in the file.
- A setting you type yourself (in a form, a JSON window or a Python dict) that this LBD doesn't
  know or can't take is refused with what is wrong: there it is a typo.

## The style inside a data file

Saving a view (**Save view** on the Figure page, `d.set_style("thesis")` in Python, `w.set_style`
while measuring; a style file in MATLAB, `d.setStyle("thesis.lbd.json")`, and Julia,
`set_style!(d, "thesis.lbd.json")`) stores the style *whole* in the `.lbd` file: its name (`style_name`) and every
setting (`style_base`, LBD's built-in defaults included), with the file's own changes (`style`) on
top. So the file draws the same figure on every computer: where the preset is missing, where a
preset of the same name has other settings, and after a later LBD changes a default. It adds a
few KB to the file.

When the preset of that name on this computer differs from the one saved in the file, the file is
still drawn as saved, and you are told:

- *Python:* `lp.plot` warns once per style ("'thesis' saved in sweep.lbd differs from 'thesis'
  on this computer …"). `lp.plot(d, style="thesis")` draws with this computer's;
  `lp.style_differences(d)` lists the differences.
- *LBD Viewer:* a ⚠ in the Figure page's View line; click it to see each difference and choose
  which draws. Its link **Files using it…** opens the Styles page with every file in your Library
  saved with that preset, grouped by their settings.

To give files this computer's version of the preset, or another preset, see
[Moving files to another preset](index.md#moving-files-to-another-preset).

A saved style made by an older LBD (LBD 2.0 and before) is not read: such a file draws with the
preset its `style_name` names, if it exists here, else the default preset, and File contents says
so. **Save view** stores the style again, whole, in this LBD's format.

## matplotlib `.mplstyle` export

**Export .mplstyle** on the Styles page (or `style.to_mplstyle()` in Python) writes the style's
`rcparams` in matplotlib's own format. Anyone with matplotlib, even without LBD, then gets the
same figure size, fonts, frame, ticks, colours and line widths:

```python
import matplotlib.pyplot as plt
plt.style.use("thesis.mplstyle")
```

The parts of a style that are not matplotlib settings are not included: the arguments of LBD's
calls (`kwargs`: the colour bar's size, the scatter points' size, the legend beside the plot or
at a point), LBD's own choices (`lbd`: when the legend shows, the unit format and prefixes) and
the fixed scales (`quantities`). Use `lbd.plot` to get those too.

The other way, an `.mplstyle` file becomes a style's `rcparams`: **Import…** on the Styles page
takes it as a preset ([Import and export](../viewer/styles-page.md#import-and-export-a-style-file)),
and in Python `lbd.plot.style.from_mplstyle(text)` (texts made into JSON values: numbers, lists,
true/false). A line that can't be used (a setting a style can't set, an unknown one, an invalid
value) is left out and said, naming it:

```python
from pathlib import Path
from lbd.plot.style import from_mplstyle

style, problems = from_mplstyle(Path("thesis.mplstyle").read_text(encoding="utf-8"))
lp.PresetStore().save("thesis-from-mpl", style)
```

## Exported files

Exports use exactly the same drawing code as the screen.

| Format | Contents |
|---|---|
| **PDF** | Vector lines and text, fonts embedded (TrueType), as journals require. Heat-map pixels and dense scatter are embedded as images at `savefig.dpi`. Size is exactly `figure.figsize`. |
| **SVG** | Vector; text as outlines, so it looks the same everywhere without the fonts installed. Good for editing in Inkscape or Illustrator. |
| **PNG** | Raster at `savefig.dpi`, exactly `figure.figsize` (85 mm at 600 dpi is about 2008 px). The dpi is stored in the file, so other programs know its printed size. |

Each export records its creator (`LBD Viewer <version> (matplotlib <version>)`) and the data
file's title. The viewer's image view shows this information for PNG and SVG files. Figures
are never cropped automatically, so the printed size is exactly what the style says.
