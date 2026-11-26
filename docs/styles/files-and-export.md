# Style files and export

## Style files

A style file is the complete style as JSON, named `<name>.lbd.json`:

```json
{
  "lbd_style": 3,
  "name": "thesis",
  "description": "Thesis figures, serif text, 120 mm wide",
  "figure": {"width_mm": 120, "height_mm": 80, "dpi": 300, "font": {"family": "DejaVu Serif"}, "axes": {"...": "..."}},
  "quantities": {}
}
```

- **Viewer, Styles page:** **Export .lbd.json** downloads the selected preset as a file;
  **Import…** adds a file as a new preset (you choose its name; an existing preset is never
  overwritten).
- **Files sidebar** (Figure page): `.lbd.json` files in your folders are listed with a ✎ icon.
  Clicking one previews it on an open data file; **Import as preset** adds it.
- **Python:** `lbd.plot.load_style("thesis.lbd.json")`, `Style.load(path)`, `style.save(path)`.
  See [lbd.plot](../python/plotting.md).

Keep the style file of a paper next to its data, so anyone can make the figures again exactly.
Files may also be partial (only some keys); missing keys use the defaults.

### Settings from a newer LBD

A style file or preset written by a newer LBD may hold settings this version doesn't know, a value
of a known setting it can't take (a new legend place, say), or a matplotlib setting
(`rcparams`) this computer's matplotlib doesn't have. They are **never lost**:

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
`set_style!(d, "thesis.lbd.json")`) stores the style **whole** in the `.lbd` file: its name (`style_name`) and every
setting (`style_base`, LBD's built-in defaults included), with the file's own changes (`style`) on
top. So the file draws the same figure on every computer: where the preset is missing, where a
preset of the same name has other settings, and after a later LBD changes a default. It adds a
few KB to the file.

When the preset of that name on this computer differs from the one saved in the file, the file is
still drawn as saved, and you are told:

- **Python:** `lp.plot` warns once per style ("'thesis' saved in sweep.lbd differs from 'thesis'
  on this computer …"). `lp.plot(d, style="thesis")` draws with this computer's;
  `lp.style_differences(d)` lists the differences; `lp.restyle(paths, "thesis")` saves this
  computer's 'thesis' into files on purpose (only their style changes).
- **LBD Viewer:** a ⚠ in the Figure page's View line; click it to see each difference and choose
  which draws. After you save a preset on the Styles page, it offers to update the Library's files
  saved with it (**Choose files…**, or **Files using it…** later).
- Files never follow a preset by themselves: after changing a preset, update the files that should
  change, and leave the others (e.g. a published paper's) as they are.

Files saved by earlier versions hold only the preset's name and are drawn with the preset of that
name here, as before.

## matplotlib `.mplstyle` export

**Export .mplstyle** on the Styles page (or `style.to_mplstyle()` in Python) writes the style
in matplotlib's own format. Anyone with matplotlib, even without LBD, then gets the same figure
size, fonts, frame, ticks, colours and line widths:

```python
import matplotlib.pyplot as plt
plt.style.use("thesis.mplstyle")
```

The parts of a style that matplotlib has no setting for are not included:
- unit format and unit prefixes,
- fixed scales per quantity,
- colour bar size,
- scatter marker size and opacity,
- legend `show`, `max_entries`, `anchor` and the places beside the plot,
- different label sizes for x and y.

Use `lbd.plot` to get those too.

## Exported files

Exports use exactly the same drawing code as the screen.

| Format | Contents |
|---|---|
| **PDF** | Vector lines and text, fonts embedded (TrueType), as journals require. Heat-map pixels and dense scatter are embedded as images at `figure.dpi`. Size is exactly `width_mm × height_mm`. |
| **SVG** | Vector; text as outlines, so it looks the same everywhere without the fonts installed. Good for editing in Inkscape or Illustrator. |
| **PNG** | Raster at `figure.dpi`, exactly `width_mm × height_mm` (85 mm at 600 dpi is about 2007 px). The dpi is stored in the file, so other programs know its printed size. |

Each export records its creator (`LBD viewer <version> (matplotlib <version>)`) and the data
file's title. The viewer's image view shows this information for PNG and SVG files. Figures
are never cropped automatically, so the printed size is exactly what the style says.
