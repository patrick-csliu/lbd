# Plugins

A plugin adds to LBD Viewer: a converter for another program's files, an analysis in Explore, a
plot type, an export format, a command, a list beside the page, a tab in the Inspector, an item
in the status bar, and so on. LBD draws every part of a plugin in its own look, in fixed places,
after LBD's own items; the plugin only says what goes there. With no plugin on, every page looks as
it does without plugins.

LBD comes with no plugins, and there is no shared list or store of them: a plugin's author gives
you a file (or a folder), and you add it. Writing one: [Plugins for
developers](../developers/plugins/index.md).

## Trust: a plugin is a program

A plugin is a program, written in Python. It runs with your rights on this computer, as any
program you install: LBD can't fence it in. Add a plugin only if you trust where it comes from.

What LBD does to keep you in charge:

- You add it, and you turn it on: a plugin is off until you turn it on. A data file can name a
  plugin (a figure saved with a plugin's plot type), but it can never bring a plugin with it or
  turn one on, and LBD never takes a plugin from one of your data folders.
- You see what it says it does before you add it: what it adds, and what it declares (whether
  it uses the internet, reads other files than those LBD gives it, asks to keep results in data
  files). These are its author's statements; LBD checks some of them, not all.
- It runs apart from LBD, in processes of its own (one more for its long work), never shared
  with another plugin: a plugin that crashes or hangs doesn't take LBD with it, and LBD asks what
  to do.
- It hands its results to LBD, and LBD writes them: new files, never over another file; a
  change to a data file only after you confirm it, and never to the measured data.
- A plugin whose files change is turned off until you turn it on again.

What a plugin can and can't do, in detail: [the end of this page](#what-a-plugin-can-and-cant-do).

## Adding a plugin

**Add a plugin…** (Settings → Plugins, or ☰ → Plugins ▸ **Add a plugin…**) adds a plugin from what its author gives
you:

- a plugin file: a `.whl` file (a Python wheel), or a `.lbdplugin` file (a plugin bundle,
  which can also hold the packages the plugin needs, and even several plugins);
- a folder: a plugin's project folder (the folder with its `pyproject.toml`, for a plugin
  you are writing), or a folder holding a plugin's `.whl` files.

**Choose file…** or **Choose folder…**, or paste its path and **Read it**. Before anything is
added, the dialog lists for each plugin what it adds, what it declares and the packages it
installs: each with its version and size, and whether it comes in the plugin's file or is
downloaded when you add it. Nothing of the plugin runs. Packages to download are looked up
online first, which can take a while; **Stop** stops that dialog's reading (only it: another
tab's goes on) and adds nothing. **Add** adds what was shown (if the file or a package to download
changed since, nothing is added); **Cancel** adds and installs nothing.

- A plugin is off until you turn it on in its card.
- Its packages go into its own folder only, in LBD's plugin folder. A project folder is used where
  it is and nothing is written into it: its packages go into LBD's own data. LBD's own packages are
  never replaced: a plugin that needs another version of one (for example another numpy) isn't
  added, and the dialog says which package and which versions. A plugin made for another Python
  or system is refused with the reason too.
- A file holding several plugins (a pack) adds each of them on its own: each has its own card
  and is turned on on its own. One that can't be used says why when the file is read and isn't
  added; the others are added all together, or none of them if one fails while being added.
- Updates come only from you: LBD never updates a plugin by itself. Adding a newer version of
  a plugin replaces the older one (the dialog says *Updates … to …*): its settings are kept, and
  it is off until you turn it on again. A newer version that can't be used leaves the older one
  working. When you turn the newer one on, LBD starts it; if it fails, the older version comes
  back, as it was, and LBD says why. If LBD couldn't finish starting it (the computer too busy,
  for example), both versions stay and LBD says so: turn it on again to try once more. The same
  or an older version is refused; to go back to an older one, remove the plugin first.
- A project folder inside one of your data folders is never added: data can't bring code with
  it. A plugin file can be added from anywhere: it is copied into LBD's plugin folder.

Add a plugin only if you trust where it comes from ([Trust](#trust-a-plugin-is-a-program)).

## Turning a plugin on and off

Turn a plugin on with **On** on its card (Settings → Plugins) or on its own page in Settings. It stays on when LBD
starts again. Nothing of it runs until you first use one of its parts (open its view, run its
command, pick its plot type); then it runs in a process of its own (and a second one for long
work, such as a conversion), which ends after 10 minutes without work.

Turned off, all its parts leave every page at once, in every browser tab, and its process ends.
What it made stays: files it saved, results you let it keep in a file. A figure saved with its plot
type is drawn without it (and says so) until it is on again.

## Settings → Plugins

The list on the left of ⚙ Settings is in two groups: **LBD** (LBD's own sections, **Plugins**
among them) and, below it, **Plugins**, with one entry per plugin you added, on or off. Each
entry opens that plugin's own page ([below](#a-plugins-own-page-in-settings)). Without plugins the
second group isn't shown.

⚙ Settings → **Plugins** (also ☰ → Plugins ▸ **Manage plugins…**) has one card per plugin. The card
says what the plugin is; what you set for it is on its own page.

- **On**: turns the plugin on or off. Off, all its parts leave every page at once, in every
  browser tab, and its process ends. A plugin you add is off until you turn it on.
- Its name, id and version (*development* for a plugin given with `lbd-view --plugin-dev`), and
  where it comes from: a project folder, LBD's plugin folder or LBD's Python.
- **What it adds**, folded to one line (how many parts, and whether it uses the internet); a press on
  it lists every part and where it shows, in the words of the place (☰ → **Tools**, a side bar,
  the Library, a file's right-click menu, the Inspector, Explore's Processing, Figure's Plot type…).
- **What it declares**: whether it uses the internet (and the hosts it says it connects to),
  reads files besides those LBD gives it, and asks LBD to save results into data files. These are
  the author's statements; LBD checks some of them, not all (the hosts it doesn't check).
- **Check** reads the plugin again from disk and says whether this LBD and its Python can use it,
  or what is wrong.
- **Report…** shows a text for the plugin's author: its version and where it comes from, LBD's
  version, your system and the last lines of its log. Nothing is sent: copy it into your report.
- **Remove…** asks first. A project folder is only forgotten (the folder stays; the
  packages LBD installed for it go); a plugin in LBD's
  plugin folder is deleted from it, with the packages it installed there and its log. Its
  settings: *Keep them* (adding the plugin again brings them back) or *Remove them too*. LBD
  doesn't remove a plugin given with `--plugin-dev` (start the viewer without it) or one installed
  in LBD's Python (uninstall it there: `pip uninstall <its package>`); it says so.
- **Save as file…** saves the plugin as it is installed here, with the packages it installed, as
  one `.lbdplugin` file: to send with your data or keep with a paper. Anyone adds it with
  **Add a plugin…** (it asks the same trust question as any plugin file), also without internet.
  Only for a plugin added from a file; one used from its project folder is made into a file there
  (`uv build`, [Packaging](../developers/plugins/packaging.md)). If a file of the installed plugin
  was changed since it was added, nothing is saved and LBD says which file.
- **Settings…** opens its own page (every plugin has one: its information and buttons, and its settings and background automation when it has them).
- *N functions can have a key*: a link to ☰ → **Keyboard shortcuts…**, at that plugin's functions
  ([below](#keys-for-a-plugins-functions)), for a plugin that lets you give its functions keys.
- When a plugin was turned off because its files changed since you turned it on, the card lists
  the files; turn it on again to use it as it is now. If a project folder lists a package that
  isn't installed for it, LBD names the package: remove the plugin and add its folder again.
- How often it stopped working, and **Ask again** when you chose not to be asked
  ([When a plugin stops working](#when-a-plugin-stops-working)).

A plugin that can't be used (made for another LBD or Python, a mistake in it) shows why on its
card, and its **On** can't be switched.

### Space the plugins take

What LBD keeps for plugins is in LBD's local data folder (`%LOCALAPPDATA%\lbd\` on Windows,
`~/.local/share/lbd/` on Linux, `~/Library/Application Support/lbd/` on macOS):

- `plugins/`: the plugins you added from a file, each with the packages it installed. Removing a
  plugin (**Remove…**) deletes its folder.
- `plugin-packages/`: the packages LBD installed for the project folders you added. Removing the
  plugin deletes them.
- `plugin-cache/`: each plugin's own cache. A removed plugin's cache is deleted at LBD's next
  start.
- `plugin-tools/`: the tools for adding plugins that need packages: the Python that `uv` downloads
  once for the installed app (about 70 MB) and `uv`'s cache of the packages it downloaded
  (`uv-cache`, growing with each package). Settings → **Plugins** says how much space they take,
  below the cards. You may delete this folder while LBD is closed: LBD downloads what it needs
  again the next time a plugin that needs packages is added. Uninstalling LBD may keep it, with
  the rest of LBD's local data; delete the folder to free the space.

### A plugin's own page in Settings

Every plugin has a page of its own in Settings, under the **Plugins** group, also when it is off
and when it has nothing to set. ☰ → **Tools** → the plugin → *(its name)* **settings…**, the
**Settings…** link on its card and the link in [the question when it stops
working](#when-a-plugin-stops-working) open it too, and **Find a setting** finds a plugin by its
name and description and each of its settings by its name. The page shows, top to bottom:

1. what its card shows about it: its name, version, where it comes from, what it adds and
   declares, its problems;
2. **On**, **Check** and **Report…** (**Save as file…** and **Remove…** are on its card only);
3. **Its settings**, when it has some: a form like LBD's own. A value you set is marked; emptied,
   the setting goes back to the plugin's default. The plugin gets the new value at its next call.
   You can fill them in while the plugin is off (nothing of it runs for that), so a plugin that
   needs a folder or a choice first can be set up before you turn it on. A setting that is a file
   has **Choose…** beside it: the system's file dialog, starting in your first folder (or type the
   path);
4. its **Background automation**, for a plugin that is on and has one
   ([below](#long-work-exports-automation-and-a-plugins-own-page)).

In the ☰ menu, **Plugins ▸** has **Manage plugins…** (this page), **Add a plugin…** and **Start
without plugins…**, and **Tools ▸** has one submenu per plugin that is on, with its commands, its
actions on the selected files and its pages.

## Keys for a plugin's functions

A plugin can let you give some of its functions a key; it never chooses the key itself. In
☰ → **Keyboard shortcuts…**, such functions are listed under the plugin's name on each page where
they are offered, with **Set key…** (press the keys, with Ctrl or Alt, or ⌘ on macOS) and
**Remove**. A key LBD uses on that page or on every page, or one another function already has, is
refused, and LBD says which has it. The key works only on those pages and does what the
function's menu entry does: a file action on the file open in Explore or Figure or the one file
selected in the Library, an action on the Library's selected files. A function for files that
aren't LBD's has its key in Explore and on a plugin's own page with such a file open. Your keys are kept in your
settings: while a plugin is off or removed they stay (greyed, *plugin off*) and do nothing. If an
update of a plugin no longer lets a function have a key, its key is removed and LBD says so once.

## When a plugin stops working

Any failure of a plugin is said as the plugin's, with its name and version, never as a bug in LBD
or a problem with your file, where its part is (a message, its row in Explore, its view), with
**Show in Output** for that call's lines. LBD is fine and your data is unchanged.

When a plugin's process ends unexpectedly or a call takes far too long, every open browser tab
asks: *(the plugin) stopped working*. **Keep it on** (it starts again at its next use), or
**Turn it off**. **Don't ask again for this plugin** stops the question for that plugin; its card
still counts how often it stopped, and **Ask again** turns the question back on. Answered in one
browser tab, the question leaves the others. Its link opens the plugin's own page in Settings.

To find out more, or to tell the plugin's author:

- **Show in Output** opens the plugin's log in the [Output panel](output.md#a-plugins-view)
  (also ☰ → **Output**, then the plugin's view): what each call was asked, how long it
  took and how it ended, and what the plugin wrote. LBD writes it, so a plugin can't forget to.
- **Check** on its card reads the plugin again and says what is wrong, if anything.
- **Report…** on its card gives a text for the plugin's author (its version, LBD's, your system,
  the last lines of its log), shown before you copy it; nothing is sent.
- To see whether a problem comes from a plugin at all, **Start without plugins…**
  ([below](#start-without-plugins)).

## Start without plugins

**Start without plugins…** (Settings → Plugins, or ☰ → Plugins ▸ **Start without plugins…**) turns every plugin off until LBD is
started again, as `lbd-view --no-plugins` does: their parts leave every page and their processes
end, while your open files stay open. Which plugins are on is kept, so the next start brings
them back. Use it to see whether a problem comes from a plugin. `lbd-view --no-plugins` starts a
separate viewer, so it isn't started while LBD Viewer runs on the same settings (two viewers on one
Library): stop that one first (`lbd-view --stop`), or use **Start without plugins…** in it.

## Where a plugin's parts show

**What it adds** on its card lists each part and where it is. In the window:

- ☰ → **Tools** → the plugin: its commands, its actions on the selected files, its pages and its
  settings.
- [The side bars](side-bars.md): its views, as icons in the left bar (below LBD's Files) or a right
  bar, on the pages it names.
- [The Library](library.md): its actions on the selected file (in its **Actions**) or on
  several selected files; its columns.
- A file's right-click menu: its file actions, at the end, behind a line.
- Explore's and Figure's Inspector: a tab after LBD's.
- The status bar: a short text of its own, and its long work in **Jobs**. A click on its text
  opens a small box with its counts (a click on one opens the Library with that search), what
  it says about its state, and its buttons.
- The top bar: a page of its own. A work page (with the left bar) comes after Figure, a
  settings-like page after Language modules, each group's plugin pages behind a thin line (or a
  floating window, from ☰ → **Tools**).

A plugin's floating window is moved by its title bar and resized by its edges (unless the plugin
gives it a fixed size), minimised to its title bar or maximised with the buttons beside ✕; with the
keyboard, focus its title bar and use the arrow keys (Shift+arrows resize it). A plugin may open
several of its windows, each for one thing (its name is in the title bar after the page's). They
open again where they were after a reload; a window for a file closes when the file is closed.

The sections below say what the larger parts do.

## Plot types and drawing from plugins

A plugin can add a plot type (in the Figure page's **Plot type** menu, after LBD's own), and
parts a figure draws besides its data: drawing additions (marks, bands, notes), axis formats
(another way to write an axis's tick numbers, in the axis settings' **Labels**) and options on
LBD's own plot types.

On the Figure page they are set under **Data**, in a part of its own (only when a plugin that is
on offers something for the plot type shown): a plugin plot type's own options; a tick for each
option a plugin adds to LBD's plot type, with its settings once ticked; and the drawing additions,
added with **+ Add drawing…**, each with its settings and a **×** to remove it. They are the view's
settings like any other: **View as JSON…** shows them, **Undo** takes them back, and **Save view**
keeps them in the file. A Python script sets the same ones.

- A figure that uses them is drawn by a process of its own that loads only the plugins that figure
  uses; the picture, the export and a Python script give the same figure.
- **Save view** records which plugins the view uses: their versions, names and where to get them
  (each plugin's homepage). Opened where a plugin isn't added (another computer, say), the figure says once what is missing and where to get it: "This view uses the plot
  type '<title>' of the plugin <name> <version> (not here). Get it from <homepage>, or ask whoever
  made the file." Where it is added but turned off, the words say that, and **Turn it on** above the
  figure does it. A plugin's plot type is drawn as the LBD plot type it names for this (its
  fallback, often Curves) with the view's settings, marked *drawn as <type>: needs <plugin>* (or *<plugin> is turned off*) above
  the figure; a drawing addition, axis format or plot options of it are left out of the figure. The
  file is not changed: with the plugin on again, the figure is drawn whole. A file never makes LBD
  run a plugin you didn't add or turn on. A figure open on the Figure page is drawn again as soon
  as a plugin it uses is turned off or on. With another version of the plugin, the figure is drawn
  with it and says so once.
- Explore lists the plot types of the plugins that are on after LBD's own. Cursors, Max and Min
  work on those whose plugin says its axes are plain data axes; the others are shown as the
  plugin draws them, without cursors, and the panel says so. Library previews never run a plugin:
  a file whose saved view uses a plugin's drawing is previewed without it, and its preview says
  *needs* and the plugin's name.
- In a Python script (`import lbd`), `lbd.plugins.use("<plugin id>")` before `lp.plot` draws them too (the plugin
  installed in that Python); without it, `lp.plot` draws the file as in the viewer without the
  plugin and its warning says what is missing and where to get it.

A plugin can also bring colours for LBD's pages: choose them in Settings → General → **Colours**
(shown when a plugin that is on has some). They go on top of **Theme**: its light colours in Light,
its dark ones in Dark, and System picks as your system does; figures keep their own colours. With
the plugin turned off or removed, LBD's own colours come back with a note, and the plugin's come
back when it is on again.

A plugin's style presets are listed on the Styles page by their titles, with the plugin's name where
LBD's own say **built-in**; their names, `<plugin id>.<name>`, show as the tooltip. Change one
and it is saved as yours (**<plugin>, changed**); **Reset** goes back to the plugin's. With the
plugin turned off they are not listed (one you changed stays, as a preset of yours).

## In Explore: operations, value forms, analyses

A plugin can add to an Explore panel's Processing and Data sections, on curves and maps:

- **Operations**: its operations are in **+ Add operation**, after LBD's own, with its name; one
  that works on the complex numbers as stored is listed with Electrical delay and Rotation, and
  comes before the other operations as they do. A row shows the operation's form; the plugin works
  out the numbers in its own process. One that uses random numbers shows its seed: the plot shows the
  same numbers each time. When the
  plugin is off or not installed, its row stays in the list, off, with why, and the plot is drawn
  without it.
- **Complex values**: its ways to show complex numbers are listed after LBD's own. They are
  Explore's only: the Figure page doesn't list them. When the plugin is off, the panel shows the
  magnitude and says so.
- **Analysis**: **+ Add analysis ▾** under **Processing → Analysis** lists the analyses, by plugin; each one added has a card with its form, and × takes it away.
  **Run** works on what the panel shows (after its operations); the results come in a table, a row
  per trace as each is done, with **Stop** while it runs. A row that failed says why, with **Show
  in Output**. Its curves and marks are drawn on the plot in the trace's colour (on a map, its
  curves in the cut through cursor 1; **Hide on plot**
  takes them away). **Copy** puts the table on the clipboard; **Save as .lbd** saves it as a new
  file next to the data, with where it came from: the file, the operations and the analysis with
  its plugin, version and settings. The data file itself is never changed.
- *What an analysis works out on the data's points* (a fitted curve, the residuals) and its
  results become values of the file in Explore, named after the plugin (`lbd-fit/fit`): one drawn
  dashed over the data where the plugin says so, and a button for each, named after it (**Show Residuals alone**),
  which opens it as a panel of its own. **Plot** in a result's column (**Plot this parameter** on a
  result's line) opens that result as a panel: over the traces' axis a curve, with its error as
  error bars (where the analysis gives one), over two swept axes a map (its error is then a value
  of its own, `<name>_error`). An analysis that names its results shows them one per line for one curve: in a sweep, the
  curve at cursor 1 (the first until a cursor is set), with every row's table under **All rows**. With sliders, **At every slider
  position** runs it at each, so its results hold every swept axis (the table shows the rows at the
  positions shown; **Copy** and **Save as .lbd** have them all). These values stay while the viewer
  runs, until the analysis runs again; where they can't be placed on the file's axes (several
  values in a panel, an operation that changed the horizontal axis), the card says so and the
  results stay in the table.
- **Keep in file…** keeps them in the data file's part for the plugin (asked first, as a plugin's
  results are; its data, metadata, labels and saved views stay as they are). Kept, they are
  listed and plotted like the file's own values, on the Figure page too, and `lbd.plot` draws them.

### An analysis in a tab: the example plugin's Fit

Some analyses have a tab of their own beside the plot, in the Inspector. With the example plugin
lbd-fit it is **Fit**:

1. Choose the direction: **Fit along** an axis, the plot's horizontal one. The line below says what comes
   out: along x of a map over x and y, *one fit per y*; along D of data over A, B, C and D, one per point of
   A, B and C.
2. Choose the model. Its start is drawn on the plot at once, with its numbers in the table. A fit script of your
   own may have settings: they appear under the model.
3. On a sweep, choose **This curve** (the one at cursor 1, else the first one shown; its place is named above its numbers)
   or **All N curves** (no single curve is named: each number is shown from its lowest to its highest over them).
4. Press **Fit**. One line says that a fit was found and how well it fits (R²), or what to check; the
   form folds to a line. Whether the model is the right one is for you to judge.

- *Each direction is a fit of its own.* A fit along x and one along y are kept side by side, also in the
  file; turn the plot to see the other one (**Also: along y**).
- *The table* has each parameter with its error. The lock holds a parameter at its value; **⋯** sets
  what it starts from, its lowest and its highest, for this model. Values can be typed with their unit ("2 MHz"). After
  a change the old result is greyed until you fit again.
- *Complex values.* A fit script of complex values is fitted to the real and imaginary parts together, and that one fit
  is drawn in every form: magnitude, dB, phase. On a **Scatter** plot in the I/Q plane it is drawn through the points;
  a scatter plot has no axis to fit along, so **Fit along** offers the axes it shows all points of. The built-in models
  fit real numbers: use them on Curves or a Heat map.
- A number *worked out from the others* (a script's) has an error too, but no lock: hold the parameters it comes from.
- **More settings** holds what is seldom needed: the range (what is in view, or a range you set)
  and, for the fit, refits for the errors.
- **Show fit**, above the plots, draws or hides the fits, as dashed lines over the data: with **All N curves** all alike, with
  **This curve** that one thicker.
  On a map, the fitted positions are drawn
  over it as dots, and a line beside **Show fit** says which number they are, and a map fitted as an image is drawn as contour lines.
- **Show data**, beside it, takes the data away while fits are drawn, so you see the fits alone, each in its curve's colour, on
  the same axes. Curves without a fit are counted. Cursors still read the data. It is grey, with the reason, when no fit is drawn: then the data stays.
- *Every curve of a sweep:* below the table, the parameter you choose over the swept axis. A point
  that is not filled is a fit to check; click a point, or a curve or a row on the plot, and the tab is about **This curve**, with its own numbers
  (it is shown on the plot if it wasn't; nothing is fitted again). **With parameters**
  shows that parameter in a panel beside the curves, with its errors: over one swept axis as a curve, over more as a
  map, with sliders for the rest. The two panels are joined: click a point and its curve is shown with its fit;
  move a slider or choose another curve and its point is marked.
- *A parameter is data over the other axes.* The centre of a fit along D of data over A, B, C and D is a value
  over A, B and C: choose it in any plot, with sliders, cursors and operations. On a plot of it, the Fit tab shows
  the fit it comes from.
- *What is in the file and what isn't:* a fit that isn't saved has **not saved** beside its name in the lists of values, and
  **Save…** beside its direction in the tab (**Also: along y (not saved) Save…**), so each direction can be saved without turning the plot.
- *A fit not saved yet* is kept on this computer, also when LBD Viewer stops or LBD renames the file, until you save it, fit
  again or **Remove** it (90 days at most). It goes when the data it was made from changes, not when a label, a view or metadata
  does. A copy of the file doesn't have it: **1 result not saved** beside the file's name says so.
- **Copy numbers** puts one curve's numbers on the clipboard. A single curve of a sweep can't be saved.
- **Save in file…** asks once, and can write the same numbers as metadata, so the Library can search them. The
  file gets the parameters, never the curves; its data isn't changed. Open the file again and the fit is
  there. If the data changed since, the tab says so. Each saved fit is listed under **About**, with its own **Remove**
  (the metadata written with it go too).

On the Figure page, **Data → + Add drawing… → Saved fit** draws the saved fit over the data; its option
**Show data**, off, leaves only the fit, on the same axes (data whose fit can't be drawn stays). On a scatter plot it draws a fit of complex
values. Without the
plugin, the figure shows the data with a note.

Results are one folded line in the lists of values (*Fit of S21 along Frequency: Lorentzian*), apart from the file's own
values.

Which operations, form and analysis a panel used is remembered with the panel, not in the file.
Without such a plugin, Explore has no Analysis block.

## Long work, exports, automation and a plugin's own page

- *Long work:* a plugin's command or action that runs long is listed in the status bar's
  **Jobs**, with its progress and **Stop**. Work on several files lists each file and how it
  ended: done, skipped (with the reason) or failed (with the error). **Stop** keeps the files
  done; the others stay as they were.
- *Export formats:* a plugin's formats are buttons after LBD's own in Figure → **Export**, and
  under **Other formats** in Explore's Save as CSV dialog. You choose where in the system's Save
  dialog. A data file is never replaced by an export, and a failed or stopped export leaves
  nothing behind.
- *Summary files:* an action on several files may make a summary: a new `.lbd` file beside the
  first file, never over another file, with one row per file and, in its metadata, which plugin
  made it and from which files. Its path is said when it is saved.
- *Background automation:* a plugin's automation is off until you turn it on for a folder, on
  the plugin's own page in Settings under **Background automation** (**Turn on for a folder…**): you choose the
  folder to watch and the folder its results go into. Each new file in the watched folder (not
  its subfolders) is then acted on once, as a job in **Jobs**; a file still being measured or
  copied waits. The files there before are left alone. The file is only read; what the plugin
  makes is saved as new files in the folder you chose. Its page shows the last file and how it
  ended; **Turn off** stops it for that folder. The automation runs only while the viewer runs,
  only on this computer.
- *A plugin's own page:* a page a plugin adds in the top bar (or as a floating window, from the
  ☰ menu's **Tools**) shows the plugin's own content, closed off from LBD: it can't read your
  session or other pages, and it can't fetch or connect (`fetch`, `XMLHttpRequest`, WebSocket);
  that it sends nothing through WebRTC, which the browser lets through, is its author's promise.
  It asks LBD for what it needs (running one
  of the plugin's parts, the selected files, a message, the colours).
- *Random numbers:* a part that uses random numbers gets them from a seed LBD records with its
  result, so the same data, settings and seed give the same numbers again.
- *Internet:* a plugin that uses the internet says so under **What it declares**; one that
  connects without declaring it is let through, and each connection is written in its log as a
  warning.

## Columns from plugins

A plugin may offer columns for the Library's list, made from what the Library knows of each file
(its title, date, metadata, axes and values; nothing is read from the file for them). Right-click
the column titles: they are listed under **From plugins**, each with the plugin's name; tick one
to show it after LBD's own columns. It sorts, can be moved among the other plugin columns and made
wider like any column, and the search finds by it (`col.<plugin-id>.<column>:`, see
[Searching the Library](search.md#columns-from-plugins)).

- Its values are made in the background while it is shown, and made again only when a file
  changes or the plugin is updated.
- A cell with ⚠ is a file the plugin couldn't give a value for; its tooltip says why, and the
  plugin's log in the Output panel has more.
- When the plugin is off or removed, its columns aren't shown and the Library says so once; they
  come back when the plugin is on again.

## Results and metadata from plugins

A plugin's file action may offer to keep its results in the file, or propose changes to the
file's metadata. LBD asks first, and writes nothing unless you confirm:

- **Results:** the dialog names the plugin, the file and what will be kept; **Keep** writes them
  into the file's part for that plugin (replacing its earlier results there). The file's details
  list them under **Plugins' results**, with **Remove**.
- **Metadata:** each key is shown with its value now and the proposed one, each with a tick box;
  **Write ticked** writes only the ticked ones.

Your data, labels and saved views are never changed, and a file being measured is never written.
If the file changed after the plugin looked at it, nothing is written and LBD says so: run the
action again. The plugin's log in the Output panel records what was written.

## Other programs' files

A plugin can bring a converter or a reader for another program's data files:

- **Convert to .lbd…** makes new `.lbd` files from them, next to each file. LBD offers it on every
  file a converter of a plugin that is on takes: in the file's right-click menu, under the selected
  file's **Actions**, and in Explore's **Labels** tab of a file opened read-only. When several
  converters take a file, the dialog asks which. The Library lists `.lbd` files only; when its
  folders hold files a converter takes, its status line says so with the plugins' names, e.g.
  "1 file can be converted to .lbd (Text tables). **Show…**": **Show…** lists them, each with its
  folder and the plugin that takes it, with **Convert to .lbd…** for one or all of them (each with the converter that takes it); a
  double-click opens one read-only in Explore when a plugin's reader takes it. The plugin reads; LBD writes, under a temporary name first, and never over another file.
  The files themselves aren't changed. Each new file notes where it came from (the file's name,
  size and checksum, the converter and its version), in its metadata. A file converted before is
  said, with **Convert it again** to make new files beside the earlier ones (their labels aren't
  carried over). The conversion runs as a job: status bar → **Jobs**, with **Stop**. Its message names the
  new files, with **Show in Library**.
- **Open in Explore** on such a file (where a plugin page lists it) shows it read-only, as the
  plugin reads it: nothing is written to it or next to it, and nothing is saved from it until it
  is converted (it has no labels and no Library picture either). LBD keeps what the plugin read in
  its own folder: at most 20 files and 2 GB together, the oldest removed first, never one open in
  Explore.

From a terminal: [`lbd convert`](command-line.md#lbd-convert).

## What a plugin can and can't do

LBD says plainly which of these it makes sure of, which it guards against, and which are
promises the plugin's author makes.

### What LBD makes sure of

- A plugin is off until you turn it on, and never comes from a data file or a data folder.
- It runs in processes of its own, never inside LBD's server or LBD's own drawing, so a plugin
  that crashes or hangs doesn't take LBD with it. A part that shows something (a view, an
  analysis, a figure) is ended when it takes too long; long work (a conversion, a command, an
  action on files) has no time limit and runs in **Jobs** until it ends or you press **Stop**.
- What LBD writes for a plugin: new files never replace another file, and its results or
  metadata go into a data file only after you confirm.
- A plugin whose files changed since you turned it on is turned off.
- It shows nothing of its own design, except on a page of its own (which can't fetch or connect
  (`fetch`, `XMLHttpRequest`, WebSocket), read LBD's page or load another site in its place):
  LBD draws its parts, so they look like LBD's.

### What LBD guards against

LBD guards against mistakes here, but can't promise it against a plugin that sets out to get
around it:

- It can't change your measured data: it can't open a data file (`.lbd`, or one being measured)
  or anything in your data folders for writing, nor delete, move or overwrite them. LBD stops such
  an attempt and says which plugin tried. A plugin with compiled code, or a program it starts,
  could still get around this check, as any program on your computer could.
- It can't read or change LBD's own files (its settings, its database, the running viewer's
  token) nor use LBD Viewer's own connection, so it can't confirm its own changes for you. The
  same check, with the same limits.

### What the plugin's author promises

Shown under **What it declares** where it is a declaration, and checked where LBD can:

- It doesn't change your labels, the Library, saved views, presets or settings. LBD gives a
  plugin no way to change them and refuses it LBD's own folders and connection, but compiled code
  could get around that: a plugin that did would break its author's promise.
- It reads only the files LBD gives it, unless it declares that it reads more, and why. Not
  checked.
- It uses the internet only if it declares it, and why. A connection it didn't declare isn't
  stopped, but it is written in its log as a warning. The hosts it names aren't checked.
- Its own page sends nothing through WebRTC (the browser lets that through: no security header
  can refuse it).

So the plainest rule stays: add a plugin only from someone you trust, as with any program.
