# What's new

What changed for users in each release, newest first, in a few lines each. Every change, fix and
detail is in the [Changelog](changelog.md); its "Changes to how things behave" are worth reading
before an upgrade.

## 3.3.2 (2026-12-31)

Fixes only, most of them found by a check of the whole program:

- Labels can't be lost any more when a file moves to a folder that can't be written at that moment.
- MATLAB and Julia: numbers that don't fit the type you ask for are refused, as in Python, instead of
  rounded, cut or made infinite.
- Very long curves are drawn with every digit; small changes on a large number no longer become steps.
- Many curves with a colour bar: each has the colour the bar shows for its number. *Saved figures may
  look different.*
- Library: Ctrl+click takes one file out of the selection, and Shift+click selects the whole range.
- A saved view in a file from someone else can't start LaTeX.
- **Remove saved view** asks again when the file was changed meanwhile, and a file opened again keeps
  the analyses added to its panels.

## 3.3.1 (2026-12-24)

- Fixed: in Explore the mouse pointer could still be white on a white plot.

## 3.3.0 (2026-12-23)

- Curves of named points (one per model, sample, state …) always get a legend of their names, and
  each looks different; **Curves shown** lists the names too ([Plotting](viewer/plotting.md)).
- Values along different axes of the same unit are drawn together, such as a model at 241 widths and
  a simulation at 18. Each value has its own **One curve per** and **Curves shown**.
- Every value and curve can be unticked, also the last; the curves you ticked stay ticked.
- A curve keeps its colour whichever others are shown, and long names in a legend are shortened
  instead of squeezing the plot. *Saved figures may look different:* one that shows only some curves
  of a list, or has long names.
- Fixed: a slider's **›** could jump to the end after the slider was dragged; the first start
  showed a folder twice; placing something on the Figure page, the pointer could be white.
- For plugins that fit: complex values, also on a scatter plot, and settings that depend on the
  model chosen.
- Help links LBD's GitHub page.

## 3.2.0 (2026-12-16)

- LBD Viewer opens in a window of its own (on Linux the installed package still uses the browser);
  Settings → General → **Open LBD Viewer in** chooses. The window is there at once, and starting LBD
  again or double-clicking a file brings it forward ([Settings](viewer/settings.md#general)).
- [Plugins](viewer/plugins.md): add-ons for plot types, operations, analyses (a fit), converters for
  other programs' files, Library columns and more, added under Settings → Plugins.
- Data safety: a change of a data file is made completely or not at all; **Earlier versions** brings
  back what LBD replaced; copies that differ say whether the measured data is the same; each folder
  says whether it is synced or online only ([Copies and missing files](viewer/copies.md)).
- Explore: zoom or move one axis with the mouse over its numbers; a new operation **Scale 0 to 1**.
- [Messages and the Output panel](viewer/output.md): every problem says its cause and what to do.
- Faster, with steadier plots: files and figures open sooner, and opening or closing a side bar
  changes the plot's size once, with no jump.

## 3.1.1 (2026-12-03)

- The Library: **Needs attention** lists files that can't be read (and why), copies that differ
  and stopped measurements; a removed folder's files aren't missing; a folder that can't be found
  says so; **Rebuild the Library** starts afresh. Coming back keeps your place without reading
  the list again; hover shows a cell's whole text; a border drag changes that column only.
- Explore and Figure share one head, one look for sections, and one panel (the inspector) with an
  **About** tab, at the right of a wide window or at the bottom of a narrow one.
- Styles: the property cycle (curve colours, line styles …) is a table; every common setting names
  the matplotlib setting it writes, linked to its Help; sample figures for every plot type a
  figure draws, with annotations, and **Show every part** to see parts a style turns off.
- Light is the default theme. Programs that set a saved view with a wrong name are told which.
- Measured data is protected: a save over an existing file, or a write into a file opened with
  `mode="r+"`, that would change measured numbers, axes or units is refused unless you give
  `overwrite=True`; the file then notes the edit, and LBD Viewer shows it. Adding values or points
  and changing descriptions, metadata, views and labels work as before. All the rules: [Reading,
  writing and keeping data safe](programs/reading-writing-safely.md).
- One way to write the version everywhere; a build between releases names its commit
  (`X.Y.Z-dev+abc1234`) in About, the installer's name and Windows' installed apps.

## 3.0.0 (2026-11-29)

- Settings are matplotlib's own: a style holds matplotlib's settings (rcParams) by their names,
  each listed with its help ([matplotlib's settings](styles/rcparams.md)); a view holds matplotlib's
  Axes properties and calls, in the file's numbers (the axis still shows GHz). **View as JSON…**
  shows the whole view.
- *No longer read:* views, styles and presets of LBD 2.0 and before. Such a file draws with its
  preset (or the default), saying so; save its view again. The Styles page lists older presets.
- The Figure page, rebuilt: each curve's look, limits and ticks, annotations placed by clicking, a
  legend you drag or place beside the plot. A saved view carries its complete style.
- Categories (names for a value's numbers) and data points that are vectors or matrices (file
  format 3.0). A file being measured opens in Explore only.
- The Library: filters typed as words (`tag:`, dates), several folders, dates or tags at once
  (Ctrl+click, Shift+click); Explore's **Follow the data** shows all of a growing measurement.
- Calibrate the screen once (⚙ Settings → Display), and 100 % is a figure's printed size.

## 2.0.0 (2026-11-16)

- The Library: every data file under your folders in one list, with search, filters, labels (a
  star, project, users, tags, comment) and a preview of each; new files appear by themselves.
- Labels are written into the data files too, so they travel with them.
- Explore as a workbench: cursors that snap to the stored values, cuts, Max/Min/Peak, operations,
  equations, several panels that follow each other, and histograms and scatter plots.
- Getting data out: a row, a cut or the whole file as CSV, a cut as a new `.lbd` file.
- Writing while measuring, from every language, with a file that grows on screen and is recovered
  after a crash; files larger than memory open part by part.
- Variable sweeps (axis groups, file format 2.0) and an id for every measurement.
- ⚙ Settings as a dialog with sections; the first start asks what matters for your data.
- Install with one command on every system; LBD tells you when a new version is out.

## 1.2.0 (2026-10-28)

- Files that change on disk show their new version in the open tabs.
- The tab row has a menu (right-click or **⋯**) for all tabs.
- The documentation is online too, besides the copy in the viewer's **Help**.

## 1.1.0 (2026-10-17)

- Several browser tabs work together as numbered pages; move tabs between them.
- Type an axis value next to a slider; plot values that lie on other axes.
- A **Theme** setting (system, light or dark); shortcuts chosen in the installer.
- An axis with a single point is a fixed parameter; single numbers are listed, not plotted.
- How LBD works and the Quick start rewritten, with pictures.

## 1.0.0 (2026-10-16)

The first release: the `.lbd` file format with a module for each supported language, styles and
presets shared by LBD Viewer and Python's `lbd.plot`, curves, heat maps and scatter plots, saved
views, export at the real size, and installers for Windows, Linux and macOS.
