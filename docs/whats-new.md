# What's new

What changed for users in each release, newest first, in a few lines each. Every change, fix and
detail is in the [Changelog](changelog.md); its "Changes to how things behave" are worth reading
before an upgrade.

## Next release (in development)

- The Figure page, rebuilt: a View line that says what is shown, a Style section with the
  settings most figures change, each curve's look, limits and ticks, annotations placed by
  clicking, a legend you can drag, place beside the plot or turn on and off.
- A file carries its complete style when you save a view, so it draws the same figure on every
  computer; the Styles page offers to update the files saved with a preset when you change it.
- **Open in Figure** asks what goes with the plot (its zoom, a map's colour range).
- A file being measured opens in Explore only; Explore and the Library's previews have their own
  look, no longer a paper's style.
- Categories (names for a value's numbers) and data points that are vectors or matrices (file
  format 3.0).
- The Library's search takes filters typed as words (`tag:`, dates), as on GitHub; Explore's
  **Follow the data** shows all of a growing measurement.
- Calibrate the screen once (⚙ Settings → Display), and 100 % is a figure's printed size.
- One metadata entry holds at most 64 KB in every language; synced folders need a sync tool that
  keeps both copies ([Several computers](getting-started/several-computers.md)).
- These docs: a new order by what you do, About these docs, a Glossary and this page.
- Settings are matplotlib's own: a style holds matplotlib's settings (rcParams) by their names,
  every one of them settable and listed with its help ([matplotlib's settings](styles/rcparams.md)),
  and a view holds matplotlib's Axes properties and calls, in the file's numbers (Hz, also where
  the axis shows GHz). The Figure page and the Styles page show them in LBD's words; **View as
  JSON…** shows the same view.
- *No longer read:* saved views, styles and presets made by LBD 2.0 and before are not read and
  not converted. Such a file draws with its preset (or the default) and no saved view, saying so;
  save its view again. The Styles page lists older presets, to delete or make again.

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
