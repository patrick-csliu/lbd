# Styles page

A **preset** is a named look for figures: size, fonts, frame, ticks, colours. Presets are for
figures: the Figure page, its exports and Python's `lbd.plot`. Explore and the Library's pictures
have their own look and never use them.

![The Styles page: preset list, settings, preview](img/styles-page.png)

1. **The presets.** **default** marks the default preset; **built-in** marks the presets that
   come with the viewer; **•** marks unsaved changes. Click one to edit it.
2. **+ New** creates a preset, **Import…** adds one from a `.lbd.json` style file.
3. **Save** or **Discard changes**, **Edit as JSON…**, **Duplicate**, **Rename…**, **Make
   default**, and **Export** as a `.lbd.json` style file or a matplotlib `.mplstyle` file.
4. **The settings**, folded like matplotlib's objects: **Figure** (size, resolution, font) →
   **Axes** → **Frame**, **Title**, **Axis** (label, major and minor ticks), **X axis / Y axis**,
   **Grid**, **Legend**, **Lines**, … plus **Quantities** (fixed scales per quantity,
   added with **+ Fixed scale**) and **Other matplotlib settings (rcparams)**.
5. **The preview:** a figure drawn with this preset as you edit it. Choose what it draws with
   the buttons above it:
    - **Curves**: several curves with a legend, a title and axis labels with units (colours,
      lines, markers, ticks, grid, frame);
    - **Heat map**: a heat map with its colour bar;
    - **Scatter**: points coloured by group, with a legend;
    - **Two axes**: two values in different units, the second on a right-hand axis;
    - the **name of the file** in front on the Figure page, to see the style with your own data
      (greyed, saying *Open a file on the Figure page*, while no file is open there).

    The samples are made-up data, the same every time, so only the style changes them. Opening a
    group of settings shows the sample made for it (**Colorbar** or **Image** shows **Heat map**,
    **Right axis** shows **Two axes**, **Scatter** shows **Scatter**, **Legend** or **Lines**
    shows **Curves**), until you pick one yourself; your pick stays, and this browser remembers
    it. No sample shows the **Bars**, **3D bars** and **Matrix** settings: opening one of these
    groups says so; to see them, open a file of that plot type on the Figure page and choose its
    button. **Fit** scales the figure to the space; **Real size** shows it at the style's width and
    height in mm, as it will be printed. The line under it says **100% (print size)** once this
    screen is calibrated, then at any browser zoom, or **100% (approximate)** with **Calibrate this
    screen** (see [Print size](index.md#print-size-calibrate-the-screen)). From Python, `lp.preview("name",
    sample="map")` draws the same samples (see
    [Check a preset from Python](../styles/consistent-figures.md#check-a-preset-from-python-lppreview)).

The page opens on the current default preset.

The preview always stays in view while you scroll through the settings. In a window too narrow
for the list, the settings and the preview side by side, the presets become a drop-down above the
settings (with **+ New** and **Import…** beside it). In a narrow window (a phone, or a window
less than about 900 pixels wide) the preview sits on top, at most about 40 % of the window high,
and the settings scroll under it.

| Action | How |
|---|---|
| Find a setting | Type in **Search settings** (*tick*, *legend*, *font size*): only the settings that match stay. **Only changed** lists what this preset sets. |
| Change a setting | Edit its field. Beside it: **this preset** (it sets this value) or **built-in** (LBD's own value, shown in grey in the field). Click **this preset ↺** to take the built-in value again. **auto** lets LBD choose, for settings that have an automatic value (e.g. a title as large as the font). The preview shows the result immediately, a setting removed included. |
| One axis different | Open **X axis** or **Y axis**: its settings show the shared axis' value until you set one. |
| Colours | Each colour as text with a swatch: matplotlib's names (`C1`, `tab:blue`), `#rrggbb` or `#rrggbbaa` (with transparency). **×** removes one, **+ Add** adds one. Curves and scatter series use them in order. |
| Fixed scales | **+ Fixed scale** adds a block: a quantity's name (a value name, a value name plus how complex numbers are shown such as `signal.db`, or an axis) on its first line, then min, max, colour map, linear or log scale and unit prefix (an empty field is automatic: "auto"). A name must not be empty or used twice. See [fixed scales](../styles/scales-and-units.md#fixed-scales-per-quantity). |
| Other matplotlib settings | Type a matplotlib setting's name (suggested as you type, e.g. `xtick.major.pad`) and its value. Names LBD sets from its own settings are refused, and say which setting to use. |
| Preview with a file's own style | Choose the file's button above the preview, then tick **with this file's own style settings**: the file's own changes on top of the preset, as its figure is drawn. |
| Save | **Save** stores the changes; **Discard changes** throws them away. Choosing another preset, **+ New** or another page while there are unsaved changes asks first (Save, Discard or Cancel). If the preset is saved, renamed or deleted in another tab or program meanwhile, a bar says so and your changes stay (after a rename: **Show** the new name, or **Save as** it with your changes); saving over the newer version asks whether to overwrite it or reload. Settings a newer LBD wrote into the preset are shown under **Kept from a newer LBD** (read-only) and kept when you save, export or import ([more](../styles/files-and-export.md#settings-from-a-newer-lbd)). |
| New preset | **+ New**, then type a name. It starts from the built-in values. |
| Copy a preset | **Duplicate**, then type a name. The copy includes unsaved changes and the settings kept from a newer LBD. |
| Update files saved with it | Files carry the style they were saved with, so a changed preset doesn't change them by itself. After **Save**, a bar says how many files in your Library were saved with this preset: **Choose files…** lists them (name, folder, date), all ticked; untick any that should keep their look (e.g. a published paper's) and **Update**. Only their saved style changes, not their data, plot settings or own style changes. A file being measured or that can't be written is left as it is, and the list says why. **Files using it…** opens the same list any time. |
| Rename | **Rename…** (your presets; unsaved changes are asked about first). The default stays the default under its new name. Files saved with the old name keep their look (they carry the style they were saved with); the preset remembers its old names, so **Files using it…** lists those files too and **Update** gives them the new name. |
| Make it the default | **Make default**. The default preset is used for a figure whose file carries no style of its own, and by Python's `lbd.plot` when no style is given. |
| Delete | **Delete** removes one of your presets. Files saved with it keep their look (they carry it); files from older versions that only name it use the default instead. For built-in presets the button is **Reset** and restores the original settings. |
| Export | **Export .lbd.json** downloads the preset as a [style file](../styles/files-and-export.md#style-files) (the saved version, complete). **Export .mplstyle** downloads matplotlib's own format, for people without LBD; see [matplotlib export](../styles/files-and-export.md#matplotlib-mplstyle-export). |
| Import | **Import…** next to **+ New**: pick a `.lbd.json` file and give it a name. |
| Edit as JSON | **Edit as JSON…** opens the preset's settings (only those that differ from the built-in values) in a [JSON window](plotting.md#json-windows), checked when you apply. The style format's version (`lbd_style`) and the preset's name are not in it: LBD keeps them. A fixed scale needs a value name. |

Preset names may contain letters, digits, spaces, `_`, `.` and `-`. Presets are shared with
Python: `lbd.plot.load_style("name")` uses exactly the same settings.
