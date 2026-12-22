# Styles

**Styles** is where you make and edit *presets*: named looks for figures (size, fonts, frame,
ticks, colours). Presets are for figures: the Figure page, its exports and Python's `lbd.plot`.
Explore and the Library's pictures have their own look and never use them.

![The Styles page: preset list, settings, preview](img/styles-page.png)

1. *The presets.* **default** marks the default preset; **built-in**, or a plugin's name, says who
   gives a preset that isn't yours; **•** marks unsaved changes. Click one to edit it. Presets this
   LBD can't read are apart, at the end of the list ([below](#presets-made-by-an-older-lbd)).
2. **+ New** creates a preset, **Import…** adds one from a `.lbd.json` style file or a matplotlib `.mplstyle` file.
3. **Save** or **Discard changes**, **Edit as JSON…**, **Duplicate**, **Rename…**, **Make
   default**, and **Export** as a `.lbd.json` style file or a matplotlib `.mplstyle` file.
4. *The settings*: **Common** first (the settings most figures change, in LBD's words), then
   **matplotlib settings (rcparams)** by group (`axes`, `font`, `legend`, `xtick` …),
   **Arguments of LBD's calls (kwargs)**, **LBD's own choices (lbd)** and
   **Fixed scales (quantities)**.
5. *The preview:* a figure drawn with this preset as you edit it (see [below](#the-preview)).

The page opens on the current default preset. The preview stays in view while you scroll through
the settings. In a window too narrow for all three side by side, the presets become a drop-down
above the settings (with **+ New** and **Import…** beside it); below about 900 pixels the preview
sits on top, at most about 40 % of the window high, and the settings scroll under it. The preset's
name, **Save**, **Discard changes** and the search stay in view; **Hide the preview** gives the
settings its room.

## Make a preset

- **+ New**, then type a name. It starts from the built-in values.
- **Duplicate**, then type a name: a copy, with its unsaved changes and the settings kept from a
  newer LBD.
- **Import…**: pick a `.lbd.json` or `.mplstyle` file and give it a name ([below](#import-and-export-a-style-file)).

Preset names may contain letters, digits, spaces, `_`, `.` and `-`. Presets are shared with
Python: `lbd.plot.load_style("name")` uses exactly the same settings.

## Edit it

| Do | How |
|---|---|
| Find a setting | Type in **Find a setting** (*tick*, *legend*, `font.size`): only the settings that match stay, in every group. **Only changed** lists what this preset sets, and what you removed and haven't saved yet (*Only changed (4, 1 removed)*). The description is no setting: it isn't listed or counted. |
| Change a common setting | **Common** shows the settings most figures change in LBD's words and units, each with a line under it naming what it stores, in one form (*matplotlib:* `axes.prop_cycle`, *LBD's call:* `kwargs.scatter.s`, *LBD:* `lbd.legend.show`); each name opens its row in this Help, so a matplotlib user knows the setting at once and anyone can read about it: **Width (mm)** and **Height (mm)** write matplotlib's `figure.figsize` (in inches, both numbers), **Ticks** writes `xtick.direction` and `ytick.direction`, **Point size (pt)** the diameter of scatter's `s` (an area), the legend's **Where** `legend.loc` inside the plot or `kwargs.legend.loc` beside it. |
| Change any matplotlib setting | Open its group under **matplotlib settings (rcparams)**, or search for it: every rcParam is there, with matplotlib's help (or LBD's words where matplotlib has none) and its default; the list is on [matplotlib's settings](../styles/rcparams.md). A setting a style can't set shows *not allowed* or *set by LBD*, with why, and has no field. |
| Where a value comes from | The end and the left edge of each row say it. *Not set here:* the name of what gives the value, in italics (**built-in**: LBD's built-in style; **matplotlib**: its own default), the value itself in grey in the field. *Set by this preset:* a blue bar; point at the row (or press Tab from the field) for **×**, which removes the setting, so the value below is used again. *Changed and not saved:* an amber bar and **↶**, which takes the saved value back; its tooltip says what it was. The description has only the last. A stored value a field can't show (a list where it shows one number, say) is shown as *set in JSON* and kept until you change the field. The preview shows the result at once. |
| Property cycle | What curves, points and bars take in turn (matplotlib's `axes.prop_cycle`; with more curves than entries, the colour map gives their colours; curves of named points take them again with the next line style), as a table: one row per entry (row 1 is the first curve), one column per property: **color** (as text with a swatch: `tab:blue`, `#rrggbb`, `#rrggbbaa` with transparency), **linestyle** (with a small sample), and any other a cycle can set (marker, line width, alpha …), each with the input and bounds of matplotlib's setting of the same property. **+ Entry** adds a copy of the last row, **×** removes a row, the arrows move it; **+ Property** adds a column (filled from the style's matching setting, e.g. `lines.marker`), **×** in its heading removes it. Any way of writing a cycle is read back as this table (`+`, `*`, `2 *`, a slice, `concat`, written by hand in the JSON or an `.mplstyle`): it is kept as written until you change the table, then stored as `cycler('color', [...]) + cycler('linestyle', [...])`, and the note under the table says so. A value matplotlib refuses is marked, with its reason under the row, and nothing is stored. Not set in this preset: the rows below are greyed, with where they come from; the first change copies them here. |
| Edit as JSON | **Edit as JSON…** opens the preset's settings (only those that differ from the built-in values) in a [JSON window](plotting.md#json-windows), checked when you apply. The style format's version (`lbd_style`) and the preset's name are not in it: LBD keeps them. A fixed scale needs a value name. |
| Save | **Save** stores the changes; **Discard changes** throws them away. Choosing another preset, **+ New** or another page with unsaved changes asks first (Save, Discard or Cancel). |

If the preset is saved, renamed or deleted in another tab or program meanwhile, a bar says so and
your changes stay (after a rename: **Show** the new name, or **Save as** it with your changes);
saving over the newer version asks whether to overwrite it or reload. Settings a newer LBD wrote
into the preset are shown under **Kept from a newer LBD** (read-only) and kept when you save,
export or import ([more](../styles/files-and-export.md#settings-from-a-newer-lbd)).

### Presets made by an older LBD

Presets of style format 3 and before are not read and not converted. They are at the end of the
list, folded under **Can't be used (N)**; selecting one says **Made by an older LBD, not used**.
Make it again (**+ New**, or **Duplicate** a preset like it, and set what it set), then **Delete**
the older one; a built-in preset's older file goes with **Reset**.

- **Rename…** (your presets; unsaved changes are asked about first): the default stays the default
  under its new name. Files saved with the old name keep their look; the preset remembers its old
  names, so **Files using it…** lists those files too and **Update** gives them the new name.
- **Delete** removes one of your presets. Files saved with it keep their look (they carry it);
  files from older versions that only name it use the default instead. For built-in presets the
  button is **Reset** and restores the original settings.

### The preview

Choose what it draws with the buttons above it:

- **Curves:** several curves with a legend, a title and axis labels with units, and annotations
  without colours of their own (a level, a band, a moment, words and an arrow), so the style's
  `lines.color`, `patch.facecolor` and `text.color` show on them;
- **Heat map:** a heat map with its colour bar;
- **Scatter:** points coloured by group, with a legend;
- *Two axes:* two values in different units, the second on a right-hand axis;
- **Matrix:** a small signed matrix with its numbers in the cells;
- **Bars:** groups of bars, one colour per run, with a legend;
- **3D bars:** a grid of heights as 3D bars, coloured along the colour map;
- the *name of the file* in front on the Figure page, to see the style with your own data (greyed,
  *Open a file on the Figure page*, while none is open there). Tick **with this file's own style
  settings** to draw the file's own changes on top of the preset, as its figure is drawn.

The samples are made-up data, the same every time, so only the style changes them. Opening a group
of settings shows the sample made for it (the colour bar's and the image's show **Heat map**,
the right-hand axis' *Two axes*, scatter's **Scatter**, the legend's and the lines' **Curves**,
the matrix's **Matrix**, the bars' **Bars**, the 3D bars' and the view angle's **3D bars**) until
you pick one yourself; this browser remembers your pick. Every plot type a figure draws has its
sample (a histogram is drawn only in Explore).

**Show every part**, under the picture, has a box for each part a style can turn off but still
has settings for: **Grid**, **Minor ticks**, **Ticks top and right**, **Every frame side**,
**Legend**, **Legend frame**, **Markers** and **Colour bar**, each naming the settings it
overrides (a family by one name, `axes.spines.*`; every name in its tooltip). **all**, beside the
title, ticks them all. A ticked part is drawn in the preview even where the style turns it off, so you can see
and set how it looks (its colour, width, size … come from the style). The boxes change the preview
only, never the style, and are all off whenever the page opens. A plugin's drawing additions and
options on LBD's plot types are listed there too, each naming what it is (`plugin:
lbd-demo:mean_line`), and drawn where the sample's plot type offers them.

**Fit** scales the figure to the space; **Real size** shows it at the style's width and height in
mm. The line under it says **100% (print size)** on a calibrated screen, or **100% (approximate)**
with **Calibrate this screen** ([Settings → Display](settings.md#display)). From Python,
`lp.preview("name", sample="map")` draws the same samples
([Check a preset from Python](../styles/consistent-figures.md#check-a-preset-from-python-lppreview)).

## Make it the default

**Make default**. The default preset is used for a figure whose file carries no style of its
own, and by Python's `lbd.plot` when no style is given.

## Fixed scales

**+ Fixed scale** adds a block under **Fixed scales (quantities)**: a quantity's name on its first line (a value
name, a value name plus how complex numbers are shown such as `signal.db`, or an axis), then min,
max, colour map, linear or log scale and unit prefix (an empty field is automatic: "auto"). A name
must not be empty or used twice. See
[fixed scales](../styles/scales-and-units.md#fixed-scales-per-quantity).

## Update files saved with it

Files carry the style they were saved with, so a changed preset doesn't change them by itself.
After **Save**, a bar says how many files in your Library were saved with this preset:

1. **Choose files…** lists them (name, folder, date). LBD compares each file's saved style with
   this preset, not only its name, and groups the files:
    - *The same settings as this preset*: ticked. Updating changes no setting (a file saved under
      an old name of the preset gets its new name).
    - *Other settings*: the file was saved with a preset of this name that had other settings,
      on another computer or on this one before you changed it. Each group lists the settings
      that change, for example `rcparams.font.size 9 → 11`. These files are unticked, and a
      warning says how many there are: updating gives them this computer's preset.
2. Tick the files that should take the preset as it is now; leave unticked those that should keep
   their look (a published paper's). **Cancel** changes nothing.
3. **Update**. The update runs in the background: **Jobs** in the status bar shows its progress
   and **Stop**. Files updated before **Stop** stay updated; the others stay as they were. Only
   their saved style changes, not their data, plot settings or own style changes. A file being
   measured, changed since the list was shown, or that can't be written is left as it is, and
   **Jobs** says why. A message says how many files were updated when it ends.

**Files using it…** opens the same list any time. When the Figure page says a file's preset
differs from the one on this computer, its window links here too: **Files using it…** opens this
page on that preset with its list. Presets are kept on each computer: see
[Several computers](../getting-started/several-computers.md#before-you-sync).

## Import and export a style file

- **Import…** next to **+ New**: pick a `.lbd.json` file and give it a name. A style file in the
  Files sidebar has **Import as preset** too ([Style files](files-sidebar.md#style-files)).
- **Import…** takes a matplotlib `.mplstyle` file too: its settings become the preset's
  `rcparams`. A line LBD can't use (a setting a style can't set, an unknown one, an invalid value)
  is left out, and a message names it, its line and why.
- **Export .lbd.json** downloads the preset as a [style file](../styles/files-and-export.md#style-files)
  (the saved version, complete).
- **Export .mplstyle** downloads matplotlib's own format, for people without LBD; see
  [matplotlib export](../styles/files-and-export.md#matplotlib-mplstyle-export).

Next: [Settings](settings.md).
