# Changelog

All components (the viewer and every language module) share one version number.
The file format has its own version (`lbd_version`, currently 3.0; a file is written with the
lowest version its content needs: 1.2 for most files, 1.3 with labels, 1.4 with categories, 2.0 with an axis group,
3.0 with a data point of a shape).

## Unreleased

## 3.3.2 (2026-12-31)

**Library and labels**

- **Labels stay with a file you move**: when the labels file of its new folder can't be written, its
  labels stay where they were, are still shown, and follow as soon as the folder can be written.
  Before, they could be lost, and the labels of other moved files didn't follow either.
- **A labels file that is only half there** (a sync tool is still writing it) is waited for, also when
  it is cut in the middle of a letter; before, the labels of every folder stopped being worked out.
- **Copies that can't be read at the moment** are no longer called "in conflict".
- **LBD's own database stays as it is** when another program holds it or the disk is full: LBD works
  without it until it is started again, and says so. Before, it was put aside as damaged.
- **Search by date**: dates a computer can't work with (before 1970 with a time, the year 9999) no
  longer stop the search with an error.

**Figures, tables and saving**

- **Python: a number just past the largest whole number** (2^63 for `int64`) is refused when saving;
  before, it was stored as a wrong number.
- **Many curves**: each curve has the colour the colour bar shows for its number, also when the
  numbers aren't evenly spaced. Such saved figures look different now.
- **Tables (`lp.table`, Save as CSV)** hold the curves you chose, and say in words when values lie
  along different axes and can't be in one table.
- **Normalize** leaves out a constant trace also when its numbers aren't exact in the computer; before,
  it drew rounding errors.
- **An I/Q histogram that can't be made** says which other operations weren't applied because of it.
- **A saved view can't start LaTeX** (`usetex` in its calls): opening a file never runs a program.
- **MATLAB and Julia: numbers that don't fit the type you ask for** (1.5 or 300 as `int8`, 1e300 as
  `float32`) are refused with the value's name, as in Python; before, MATLAB rounded or cut them.
- **Julia: finishing a measurement** waits while another program has the file open for a moment;
  before, it could leave a second copy of the file.
- **macOS and Linux: a file keeps its permissions** when LBD replaces it by a new version, so a
  private file stays private.

**Explore**

- **Very long curves shown from a summary** are drawn with every digit; before, small changes on a
  large number (100 Hz on 6 GHz) became steps.
- **A saved cut** keeps the names of the points along its axis and the categories of its values, and is
  named after the point it was cut at. Its suggested name leaves out every character Windows forbids.
- **A click where the data has a gap** puts the cursor on the nearest point there is.
- **Settings that can't be shown** leave the plot as it was, with its cursors and numbers.
- **A file being measured** is shown again at once when several of its values have gaps; before, that
  could stop with an error.

**Settings and starting**

- **Your default style stays chosen** while its file is missing for a moment, e.g. not synced yet;
  before, changing any other setting made LBD's own style the default.
- **"Choose its new place…"** for a moved folder keeps its place in the list, and a full disk can't take
  the folder out of the Library any more.
- **Save as CSV or picture**: a yes to "replace?" counts once; the next save to the same place asks again.
- **`lbd-view --port` or `--idle-exit`** while LBD Viewer is running already says that they change nothing.
- **LBD Viewer stops at once again** when it was installed with `uv` and newer packages (anyio 4.17):
  it took 10 s, and `lbd-view --stop` said that it was still running.

**Pages**

- **Library: Ctrl+click** takes one file out of the selection; before, it left only that file selected.
- **Library: Shift+click** selects every file in between, also those the list hasn't shown yet.
- **Styles: clicking quickly from one style to another** can't show the first one's settings under the
  second one's name any more.
- **Explore: a file opened again** keeps the analyses added to its panels.
- **Remove saved view** asks again when the file was changed since you opened it, as Save view does.
- **A file opened again while its tab is closing** opens.
- **The Recent list** follows a file you rename.

## 3.3.1 (2026-12-24)

**Explore**

- **Over a plot the mouse pointer stays LBD's own dark cross when the mouse moves**: in 3.3.0 every move in Explore brought back Windows' crosshair, which can be a thin white cross, unseen on the white figure.

## 3.3.0 (2026-12-23)

**Help**

- **Help links LBD's GitHub page**, at the top right of every page (in the ☰ menu of a narrow window), as the online docs do. It is a plain link: Help still asks nothing online, only a click opens GitHub.

**Files open in another page**

- **"Already open in Page 2" is asked once**: on a slow computer the question could come back after it was closed, as a double-click asked three times.
- **Files opened together share one window on a slow computer too**: LBD waits longer for its first window (20 s instead of 10) and for a new page to take a file (9 s instead of 3) before it opens another.

**Values and curves** (plan 45)

- **Every value can be unticked**, also the last one: the plot is then empty and says "No value is ticked" (in Explore and on the Figure page, for curves, scatter, bars and histograms). Nothing is saved or exported meanwhile, and the view saved in the file stays. **None** in **Curves shown** works the same way; the Figure page refused it.
- **Curves shown names its points**: the number and the name (*0 Hammerstad-Jensen*) for an axis of named points; it listed 0, 1, 2 … only.
- **The curves you ticked stay ticked** when you tick or untick another value, and a second value keeps the **One curve per** you see: ticking it could drop to one curve each.
- **Explore's legend names only the curves shown**, no longer the ones not ticked.
- **A curve keeps its colour and line style whichever others are shown**, on the Figure page and in `lbd.plot`. A saved figure that shows some curves of a longer list may get other colours by this: those the curves have among all of them.
- **Long names fit**: under a horizontal axis they are slanted (they lay over each other), beside a vertical one in Explore they have room; a legend of long names is shortened to fit a small figure instead of squeezing the plot (also in figures saved before), and left out with a note when there are too many for its height.

**First start** (plan 44)

- **A folder is shown once while LBD asks where it is kept**: the question opens in the folder's own row; its path stood there a second time, as if there were two folders. For a folder without an answer (one given to `lbd-view`) the question is open from the start, says when your system syncs the folder, as for a folder chosen there, and **Next** says what it waits for.

**Plots** (plan 43)

- **A slider's ‹ › step from the point shown**: after the slider was dragged or a value typed, they stepped on from where they last went, so one click could jump to the end (› to point 7, dragged back to 1, › went to point 8) or do nothing.
- **Curves of named points always get a legend of their names** (one curve per model, sample, state …): past 6 curves they got none, and past the style's 7 colours their colours came from the colour map with a colour bar of their numbers 0 … 7, so no curve could be told by its name. Past the colours, the curves take them again with dashed, dotted … lines. A legend set to **off** stays off.
- **Values along another axis of the same unit are drawn together**: e.g. Z0 of 8 models along 241 widths with Z0 from a simulation solved at 18 widths (both in m). Ticking the second value replaced the first without a word; now each is drawn along its own axis. A value that still can't join says why in the form. With several values, **One curve per** is chosen for each value (`series`, and `series_of` for the further values), and each series axis has its own **Curves shown** list; by default several values are one curve each, as before. The legend says whose curve it is (*Z0, Model = Chang (Nb)*); many numbered curves of several values keep the colour scale, each value in its own line style.
- **Over a plot the mouse pointer is LBD's own cross**, dark on a light edge: Windows' crosshair could be a thin white cross, unseen on the white figure.

**Fit plugin** (plan 42)

- **Fits work whatever the units**: a peak a few nanoseconds wide (stored as 1e-9 s), a slow or very fast oscillation, or values in nV could fail or stop at the starting values, and beside a very large parameter (a frequency in Hz) a fit could stop too early. The same data now gives the same fit in every unit.
- **An error the data can't give is shown as missing**, no longer as almost 0 (a very large parameter, or two that can't be told apart).
- **A fit script may bring its own fit**: with a function `fit(x, values, start)`, its numbers and errors are used as they are; without it the plugin fits its `model`, as before. A fit that takes `rng` gets random numbers whose seed LBD keeps.
- **A fit script may say more about its results**: `derived` (numbers worked out from the parameters, with their errors), `check` (its own warnings), `titles` (what the table calls a parameter), and `places`, `widths`, `heights`, `scales` (the same warnings, and places on a map, as the built-in models have).
- **A fit script may have settings of its own**: numbers, choices, texts and on/off, shown under **Model** when the script is chosen and kept with the fit. A script may also use the curve's place in the sweep (`at["power"]`).
- **A fit script may fit complex values** (`values = "complex"`), the real and imaginary parts together. One fit is drawn in every form of the value: magnitude, dB, phase …
- **The Fit tab works on a scatter plot of a complex value** (the I/Q plane): the fit is drawn through the points, and **Fit along** chooses the axis its curves run along. **Saved fit** draws it on the Figure page's scatter plots too.

**For plugin authors** (plan 42)

- An analysis with a tab may name a function `describe` that says what the settings chosen need: further fields of the form, and complex values (`lbd.plugins.Described`). `Number(derived=True)` marks a number worked out from the others, `Grid.at` says where a curve is on the other axes, and `PlotData` has `axes`, `whole` and `color` for drawings on scatter plots.

## 3.2.0 (2026-12-16)

**Found in the installed app**

- **Files whose saved view has a setting LBD doesn't know open again in the installed app**: "Explore can't open this file … No such file or directory: …view-names.json". A file LBD reads was missing from the Windows, macOS and Linux packages (3.1.1 too); now every data file of LBD's Python package is in them, and each build is checked for it. Such a file opens with a warning that names the settings and, where it can, the right ones.
- **LBD no longer freezes when it is started again on a busy computer** (the Start menu, a double-clicked file, while its own window is open): bringing the window to the front could lock it for good.
- **Double-clicked files stay with the LBD you have open**: a second LBD started on purpose (`lbd-view --new`, e.g. by a script or an assistant looking at its own plots) took its place, so files opened in the browser, in a viewer that could be gone minutes later. A busy LBD also gets more time to answer before another one is started.
- **Files opened together share one window**: choosing two files and opening them while LBD wasn't running gave each a window of its own; the later ones now wait for the first window. (Settings → General can still open each file in a new page.)

**Faster, and figures that don't jump** (plan 41)

- **Double-clicking a file while LBD Viewer runs hands it over in a fraction of the time**: the second program sent the file only after loading the whole viewer (about a second).
- **A converted file shows in the Library right away**: LBD tells its Library about the files it converts, instead of waiting for the system to report them (a late or lost report could hide one for minutes).
- **Figures draw about 6 % faster**, looking exactly the same: LBD chooses an axis' ticks once per drawing, not each time matplotlib asks.
- **LBD Viewer answers faster**: its settings and the style presets are read again only when their files change.
- **A folder on a network share that can't be reached no longer holds up the viewer**: not its start page, the Library or the files in your other folders. It is checked in the background.
- **The Library doesn't ask for changes while its page is hidden**, and asks at once when you come back to it.
- **A figure opened in the Figure page comes about 0.2 s sooner**: the first figure of a tab is drawn at once, and a figure opened from Explore no longer shares its drawing time with the saved view it is compared with.
- **Explore draws the picture for the new room as soon as a side bar or the Inspector opens or closes** (0.15 s instead of 0.4 s); while a window or divider is dragged it still waits for the size to settle.
- **The page starts with less to load**: the JSON editor is loaded the first time a JSON window opens.
- **The Figure page's figure moves and takes its new size in one step** when the Files side bar or the Inspector opens or closes, or the window changes size: it showed for a moment at the old size in the new place first. In Explore, a new picture no longer shows for a moment at the old one's size.
- **Explore's plot changes size once when a side bar or the Inspector opens or closes**: until the picture for the new room comes (about 0.15 s), the old one is stretched to that room, so the plot no longer moves first and resizes later.
- **The Inspector keeps one width whatever tab it shows**: the width its widest tab needs (Fit's), so switching between Fit and the other tabs no longer narrows and widens the plot and draws it again.
- **LBD's own window opens at once**, saying "Starting LBD Viewer…", and shows the viewer in it when it is ready, instead of appearing only after the viewer had loaded (on the computer measured: after 1 s instead of 3 s, and the viewer itself after 2 s). Closing it before that leaves LBD without a window.
- **A figure you change quickly draws only the newest**: a figure replaced by a newer one of the same tab (or of the Styles preview) while it waits for a drawing process isn't drawn any more.
- **The Fit plugin's words about a saved fit it can't draw are in the Saved fit box, not a warning on the figure**: e.g. "The saved fit of temperature isn't drawn: it was made along y, and the figure shows x" shows in that drawing's own box. A fit drawn over data that changed since it was saved is still a warning. Plugins say such notes with the new `lbd.plugins.PluginNote`.
- **3D bars no longer stop with "This is a bug" when Log x or Log y was on** for the plot type before: the bars stand at the cells' places, so their axes stay linear.
- **The Styles page knows a plugin's plot type turned on after it first opened** (what that type sets itself was missing until LBD started again).
- **A Figure tab's title shows also when another tab opened while it was being read** (it showed only after something else changed on the page).

**LBD in its own window** (plan 40)

- **LBD Viewer opens in a window of its own**, with its name and icon and no address bar or tabs, made by the web engine your system already has (nothing of a browser is added to LBD). Starting LBD again (the Start menu, a double-clicked file) brings that window to the front instead of opening another browser tab. Settings → General → **Open LBD Viewer in** chooses between LBD's own window, a Chrome or Edge window and a browser tab, for this computer; `lbd-view --open-in` for one start. When a way isn't possible here, LBD uses the next one and says why. "Open in a new browser tab" is now **Open in a new page**: a new window, or a new tab. On Linux the installed app opens in a Chrome or Edge window, or a tab, for now.

**Found by the tests on macOS and Linux**

- **A plugin's temporary files are deleted after each call on macOS and Linux too.** LBD's own cleanup was refused by the plugin's file watcher there ("couldn't remove all of … temporary files"), so they stayed until the next start of the plugin. The watcher now judges a name given relative to an open folder (`dir_fd`) by the folder it is in, so a plugin can't change a data folder's files that way either.
- **A link to another folder is marked in the Files list on macOS and Linux**, as a Windows junction already was ("a link to another folder, not looked through"), instead of the folder being shown as holding no data files.
- **Turning a plugin off while it draws a figure stops that figure at once on macOS too**: the figure waited for its drawing process, which LBD had already ended, until its time limit.
- **Stopping LBD Viewer ends it on Linux when it shows its own window**: the window closed, but the program could keep running.
- **Closing LBD's own window on Linux no longer leaves LBD Viewer hanging**: remembering the window's size asked the window while it closed, which waited for itself.
- **A press in a plugin's window brings it to the front also straight after a press in another plugin's window** (it did only when coming from LBD's own page).
- **Figure's toolbar stays on one line at 1440 px with the Files list beside it** with macOS's and Linux's wider system fonts: the figure's size gives way first (cut short, the whole in its tooltip).

**Plugins from a folder**

- **A plugin added from its project folder gets the packages it needs.** In the installed app such a plugin was added and turned on without a word, then failed (Fit: "No module named 'scipy'"). **Add a plugin…** now lists the packages with their sizes and installs them, as for a plugin file; nothing is written into the project's folder. A package that is missing all the same is named, with what to do.
- **LBD Viewer opened with "Open LBD Viewer now" at the end of setup** couldn't add a plugin that needs packages (*untrusted mount point*, error 448), nor follow a folder link you made in a data folder, until it was started again from the Start menu.

**Data safety, copies and folders** (plan 39)

- **A change of a data file is made completely, or not at all.** A label, a saved view, a saved fit or an id changed on a full disk, or by a program stopped at a bad moment, could leave a file that LBD couldn't open any more. LBD Viewer and Python now keep what they will replace in a small undo note on this computer first; after a stop the old file is put back by itself, with a message. MATLAB and Julia change a copy that takes the file's place (files up to 200 MB). The file format is the same. A file opened with `mode="r+"` is still changed directly, but refused when the disk is full.
- **A change made while a script saves the same file is kept**: `save` looks once more just before it replaces the file, in every language; the script's dataset is then saved as `name (2).lbd`.
- **Labels aren't lost by a label file on its way**: one that a sync tool is still writing is waited for, where LBD renamed it at once; only conflict copies that were really merged go to the Recycle Bin, whatever the sync tool calls them; recycling one of two copies in a folder keeps the other's labels; and an edit made now wins over one from a computer whose clock is ahead, which LBD names.
- **A fit that isn't saved is kept on this computer** until you save or remove it: it went when LBD Viewer stopped, when the file was renamed and when a script wrote a label. Explore says how many results of a file aren't saved.
- **Copies that differ say whether the measured data is the same**, then what else differs: metadata, the saved view, and results of plugins by their names in the file. A fit or a view in one copy was called a difference in "the data itself". Before a copy goes to the Recycle Bin, the question names what only it has.
- **Earlier versions**: what LBD Viewer replaces or removes in a file (a saved view, a plugin's results such as a fit, metadata, labels) can be brought back, under **Earlier versions** in the file's details: the newest 20 of a file, for 90 days, on this computer.
- **Where a folder is kept is asked when you add it**, in the same place, with what each answer means: only on this computer, synced with other computers, or online only. LBD opens no file by itself in a folder kept online only; before, one such folder switched reading off everywhere. In a synced folder LBD says how much is sent again before it changes many files. Settings → Library shows each folder's answer and changes it.
- **Settings and presets for another computer**: Settings → General saves them to a file and takes them from one, after listing what changes. A preset with the name of another one here is kept beside it ("mine 2").
- **A file half changed by a stopped program is never read as if it were whole**: when LBD can't put it right now (another program has it open, it is read-only), it says so. MATLAB and Julia refuse such a file and say how to put it right.
- **A save that waits for another program looks again before every try**, so what that program changed meanwhile is kept; in every language.
- **A database of a newer LBD is left as it is** by an older one, which works without it and says so.
- **Temporary copies are named `~sweep.lbd.<number>.tmp`** beside the file, so Synology Drive and OneDrive don't upload them; exported pictures are written completely before they take a name.

**Seeing the fit** (plan 38)

- **The fits can be seen over many curves**: above 12 curves each was a pale line lying on its data, so its colour was lost. Every fit has its full colour now, however many there are.
- **All N curves is about all of them**: the Fit tab no longer names one curve ("x = −5 mm") there. It says how all the fits ended and each parameter from its lowest to its highest; a click on a curve, a row or a point shows that curve's numbers.
- **The dots of a fit on a map are explained** beside **Show fit**: "● centre of each row (fit)", and "○ to check" when there are such.
- **A fit that isn't in the file says so**: **not saved** beside its name in the lists of values, where saved and unsaved ones looked the same. The fit along the other axis has its own **Save…** in the Fit tab, the question names the fit it saves and those not saved yet, and the log names what was written.
- **Show data**, beside **Show fit**: off, only the fits are drawn, on the same axes, each in its curve's colour. It comes from the plugin (`hide_data` in its manifest); LBD without one has no such box. With no fit to look at the data stays. The Figure page's **Saved fit** drawing has the same option.
- **With Equal axes on, choosing 3D bars or Matrix** in Explore was refused.

**The Fit tab again, and one axis at a time** (plan 37)

- **A fit has a direction**: the Fit tab starts with **Fit along**, the plot's horizontal axis, and says what comes out ("one fit per y: 81"; over A, B and C: 3 × 4 × 5 = 60). A fit along x and one along y are kept side by side, in Explore and in the file, and their names say which is which (of complex data also the form: "as Magnitude (dB)"). Before, the second took the place of the first, also in the file. What was fitted before is still read.
- **The fit is always of a curve you see**: without a cursor the tab worked on the file's first curve, shown or not, and drew its fit over another. It takes the first curve shown now, names it, and says so when none is shown. A point clicked in the tab's small plot shows its curve.
- **Show fit** stays while there are fits, grey with the reason when none can be drawn here.
- **The parameters of a fit are data over the other axes, joined with their curves**: **With parameters** in the Fit tab shows the parameter you choose beside the curves (over one swept axis with its errors, over more as a map with sliders). Click a point and its curve is shown with its fit; move a slider or choose another curve and its point is marked. On a panel of a parameter, the Fit tab shows the fit it comes from, not "Choose a value to plot first".
- **One axis at a time with the mouse**: in Explore the wheel over an axis' numbers zooms only that axis, a drag moves it and a double-click shows all of it; the pointer and a tip say so. The wheel there zoomed both axes before, around a place outside the plot. Inside the plot nothing changed.
- **Data outside the view is said**, with **Show all**: after a zoom, an operation that changes the numbers left a blank plot without a word.
- **Scale 0 to 1**, a new operation in Explore: each curve from its lowest to its highest value, so flat and tall curves can be compared by their shape. Constant curves are left out, and a note counts them (Normalize says so too now).
- **A fit is never called good**: the line says "Fit found · R² 0.993", or what to check. Every model is checked now, not only peaks: a damped sine fitted to a decay, with an amplitude of 0 ± 250000, was "Good fit". The reasons are saved with the fit.
- **The lock never holds a parameter at 0 by itself**: without a number it asks for one. A lowest above the highest is said at its box, limits belong to the model they were typed for, and the ends of a range no longer swap.
- **Numbers smaller than their error keep their digits** (−13.7 ± 2300, not 0 ± 2300), the small plot's scale is readable for very small numbers, and a map model names the file's axes ("centre along Across", not x0).
- **No error without its reason**: a fitted number a plot type can't draw is grey in the list, with the reason and **as curves** beside it (it was offered in a heat map, and choosing it broke the plot until the plot type was changed). A refused change leaves the plot and its controls as they were. "This plot can't be shown" has its reason in view.
- **Panels of fitted numbers are there when the file is opened again**: LBD said such a number "is gone" and dropped the panel, or the whole view, even when it was saved in the file.
- **What can't work is said before the fit, not after it**: a range without points, limits that can't be, an equation on the horizontal axis. **Save in file…** and **Copy numbers** are of the fit shown: grey while another is made, after the settings changed and when there is no result. A fit that fails says why in plain words.
- **About lists each saved fit by its name**, with its own **Remove**, which also takes out the metadata written with it.
- **A fit is never lost or mixed up**: one not saved yet stays when LBD writes metadata, a view or another fit into the file; saving one that takes another's place writes the new one first, so a full disk leaves the old one; a run you stop doesn't replace a whole one; the question names what is replaced, with its direction, form and operations; Save takes the fit the page shows, not one made in another tab; a figure draws the newest fit, and a map's model only over its own two axes.
- **One curve drawn against another value** can be fitted.

**After the project check** (plan 36)

- **Style settings say their state at a glance**: on the Styles page, in Figure's Style section and in All style settings, a setting that isn't set here names what gives its value (*built-in*, *matplotlib*, a preset); one set here has a blue bar and, on pointing at it or with Tab, **×** to remove it; a change not saved yet has an amber bar and **↶** back to the saved value. Nothing moves when the state changes. The legend's dragged position has the same marks in place of **Clear**.
- **Only changed** on the Styles page keeps a setting you removed until you save, so it can be taken back; it counts what the line under the form counts, without the description.
- **Presets made by an older LBD** are apart, folded under **Can't be used (N)** at the end of the Styles list, in place of a tag that looked like a preset's source.
- **The Library's Actions are one line, right under the file's head** (above the labels and the comment), every button the same size and without "…": the actions you starred, else the two used last, and **All (N) ▾** with every one by plugin, their stars and a search. Five plugins took a third of the panel before.
- **Room for many plugins**: the top bar is measured and folds the plugins' pages into **⋯** first, so Settings and Help never leave the window; the status bar keeps the items that fit and lists the others under **+N ▴**, and an item's box stays inside the window; the plugins' export formats share **More formats ▾** above the figure; the right-click menu holds a few of their actions or one **Plugin actions ▸**, and **Open in ▸** for their pages; + Add operation and Plot type say whose each entry is; a plugin's card starts with *What it adds* folded.
- **A plugin turned off or on is followed everywhere at once**: the Plot type menus drop and bring back its types, Explore's panels of them are opened again, and a saved plugin type opens with its own controls. A plot type whose plugin is off stays the one shown ("Steps (demo): LBD Demo is off"), so any other, Curves too, can be chosen.
- **A plugin that is only turned off is said so**: "… of the plugin LBD Demo 0.1.0, which is turned off", with **Turn it on** above the figure, in place of "not here … ask whoever made the file".
- **A file only a plugin's reader can open** opens in Explore from everywhere (a new browser tab or Open in Figure made a broken image of it); its head says *read-only*, with **Convert to .lbd…**, as long as it is open, and it is no warning any more.
- **Fitting has a tab of its own beside the plot** (the example plugin lbd-fit; any plugin can have such a tab): choose the model and see where it starts, press Fit, and read each parameter with its error in one table that also holds and limits them. A line says whether the fit is good or what to check, so noise isn't called a good fit. Every curve of a sweep is fitted at once, each parameter plotted over the swept axis; a click goes to that curve.
- **A fit is saved as parameters, not as curves**: **Save in file…** writes one group per fitted value, the parameters with their errors and how each curve ended, and can add them as metadata in the same question. Opened again, the fit is drawn from them. A single curve of a sweep isn't saved. Fits kept by earlier builds aren't read as fits: fit again.
- **Figure draws the saved fit** over the data (**+ Add drawing… → Saved fit**), following the sliders and the chosen curves; plugins' drawing parts get what their plugin keeps in the file (`PlotData.kept`, `places`, `along`).
- **Analyses take room only when added**: Explore → Processing has **+ Add analysis ▾**, by plugin, in place of every form of every plugin; a wide table of results scrolls instead of being cut.
- **Results no longer mix with the data** in the lists of values: each set is one folded line ("Fit of S21 along Frequency: Lorentzian"), and errors are drawn as error bars, not listed.
- **Plugins' forms** show the default as simply chosen (no "(Gaussian)" beside Gaussian), fold what is seldom needed under **More settings**, and show a setting only with the choice it belongs to (`x-lbd-show-when`).
- **A floating window comes to the front** from a press anywhere in it, a plugin's own page included; before, only its title bar did it.
- **Axes say From, To and Step** with their units in the Library, Explore and Figure ("uneven" when the points aren't evenly spaced).
- **Convert all converts all**: each file with the converter that takes it, asking only where several do; the message and Jobs name the new files, with **Show in Library**.
- **Plugins' forms keep what you typed**: Run with a needed field empty says which one and stays open; a number outside its range says so below the field, and that it isn't used.
- **Add a plugin** shows what it declares first, and the words about trust beside **Add**.
- **Plugins' own pages** hear which file is opened on them (`lbd.on("file", f)`) and can take LBD's look from one stylesheet (`/plugin-ui/lbd-screen.css`); a plugin's key works there too, and is offered only where its function can run.
- **The first start checks a typed folder at once**, also a path in quotes.
- **Smaller words**: Figure's *Look* says when the figure has changes of its own; ☰ → Check for updates checks; a plugin's settings are in ☰ → Tools for every plugin; a missing Library column and plot type are named by their titles; a plugin that stopped is said once.
- **`lbd.plugins` works after `import lbd`**, as the missing-plugin warning of `lbd.plot` says to use it.
- **The Styles page in a narrow window** keeps the preset's name, Save, Discard changes and the search in view, and its preview can be hidden.

**Plugins** (plan 35)

- **The ☰ menu, shorter, with submenus** (plan 35 §1): Add a folder…, Open a file…, Check folders now, Rebuild the Library…; **Plugins ▸** (Manage plugins…, Add a plugin…, Start without plugins…); **Tools ▸** *the plugin* **▸** its commands, actions and pages; Output, Documentation, Keyboard shortcuts…, Report a problem; Check for updates, About. The Pages section and the on/off entry of each plugin are gone (Styles and Language modules are in the top bar; a plugin is turned on and off on its card). Every menu of the viewer (☰, right-click, tab menus) is one menu: an entry with ▸ opens its submenu beside it on pointing, a click or →, ← and Esc close it, and a submenu that doesn't fit on the right opens on the left.
- **☰ → Open a file… opens a file** (plan 35 §1.1): the system's Open dialog, data files first and then the kinds the plugins that are on read; the file opens in Explore as a double-click on it does, also from outside your folders. Without a dialog (no desktop), a box for the file's path.
- **☰ → Keyboard shortcuts…** (plan 35 §1): every key of the viewer, by page, from the same list as an Explore plot's **?**. A plugin's file actions and actions marked `shortcut = true` are listed under their pages: **Set key…** (with Ctrl or Alt, or ⌘) and **Remove**; a key LBD or another function uses there is refused, naming which. Keys are your settings, work only on the pages where the function is offered, and do what its menu entry does; a plugin that is off keeps them, greyed.
- **A plugin page's Files view** (plan 35 §11): a page may open on **Folders** (`files_list = "folders"`; then the list you choose there is kept, apart from Explore's and Figure's), and when Folders is off a line says so, with the way to Settings → **Files sidebar**. Its lists follow its kinds of file: the Library selection and Starred list data files only, Folders and Recent the page's kinds. With `empty_folders = "hide"`, its Folders shows a folder once LBD finds a file of the page's kinds in it or below it (looked through in the background, "Looking through folders…" meanwhile; a folder LBD can't read shows, marked ⚠). lbd-textdata's **Text tables** page opens on Folders.
- **Settings' list in groups, a page per plugin** (plan 35 §4): the side list has LBD's sections under **LBD** and, below, a **Plugins** group with one entry per plugin (on or off, with settings or not), each with an icon (a plugin's: its manifest's `icon`, shown while it is off too, else its first letter). A plugin's own page holds its information, **On**, **Check** and **Report…**, then its settings and its background automation; its settings can be filled in while it is off. Settings → **Plugins** shows information only, one card per plugin, with **Save as file…**, **Remove…**, a **Settings…** link to its page and *N functions can have a key* (to Keyboard shortcuts). **Find a setting** finds a plugin and its settings; ☰ → Tools → the plugin → *settings…* and the crash question's link open its page.
- **A plugin page's Files view** (plan 35 §11): a page may open on **Folders** (`files_list = "folders"`; then the list you choose there is kept, apart from Explore's and Figure's), and when Folders is off a line says so, with the way to Settings → **Files sidebar**. Its lists follow its kinds of file: the Library selection and Starred list data files only, Folders and Recent the page's kinds. With `empty_folders = "hide"`, its Folders shows a folder once LBD finds a file of the page's kinds in it or below it (looked through in the background, "Looking through folders…" meanwhile; a folder LBD can't read shows, marked ⚠, and so does one holding a link or a Windows junction, which LBD never follows, or one too large to look through). lbd-textdata's **Text tables** page opens on Folders.
- **Settings' list in groups, a page per plugin** (plan 35 §4): the side list has LBD's sections under **LBD** and, below, a **Plugins** group with one entry per plugin (on or off, with settings or not), each with an icon. A plugin's own page holds its information, **On**, **Check** and **Report…**, then its settings and its background automation; its settings can be filled in while it is off. Settings → **Plugins** shows information only, one card per plugin, with **Save as file…**, **Remove…**, a **Settings…** link to its page and *N functions can have a key* (to Keyboard shortcuts). **Find a setting** finds a plugin and its settings; ☰ → Tools → the plugin → *settings…* and the crash question's link open its page.
- **Save as file… on a plugin's card** (plan 35 §19a.3): the plugin exactly as installed, with the packages it installed, as one `.lbdplugin` file (each file checked first) to send with data or keep with a paper; whoever adds it with **Add a plugin…** gets the same files, offline.
- **A file field of a plugin's form has Choose…** (plan 30 leftover): the system's file dialog, starting in your first folder; the path can still be typed.
- **A plugin's pages in the top bar follow their kind** (plan 35 §3.2): a work page after Figure, a settings-like page after Language modules, each behind a thin line, with the tooltip *A page of* the plugin; in a narrow window they fold into ⋯ (Library, Explore and Figure never do).
- **One viewer per Library, whatever its runtime folder** (plan 30g): `lbd-view` finds a viewer running on the same settings by its mark, also when that viewer keeps its record in another `LBD_RUNTIME_DIR` (or none, `--dev`), and hands it the files instead of starting a second viewer on the same Library; `lbd-view --stop` stops it too. The marks are this computer's own: in LBD's local data folder (with `LBD_CONFIG_DIR`, in a folder named after the computer), never carried to another computer by a roaming or synced settings folder.
- **A plugin can't reach your own viewer from a viewer with scratch settings** (recheck N1): besides the viewer's own files, a plugin's process may neither read nor change LBD's default settings, local data (the Library) and runtime folders (the running viewer's record with its token), and it can't connect to any LBD Viewer running on this computer, found by its record or its mark.
- **A plugin's right bar doesn't move the side panel** (recheck N6): the panel's right-or-bottom rule counts only the left bar, as the layout's other width rules do, so both change at the same widths with a plugin's right view too.
- **An external link already in a plugin's own HDF5 file can't write a measurement file** (recheck N2): reading through it works (LBD opens the linked file read-only); changing data, attributes or objects through it is refused like any other write.
- **A plugin's refusals and LBD's writes for it are said once in Output** (recheck N5): LBD's own log keeps them as records (`[record <plugin-id>]`), which Output's All and the status bar's count leave out while that plugin's log is read with them; they are read in the plugin's log. A removed plugin's records, or one whose log couldn't be written, show in Output as LBD's lines.
- **Plugins add no section to the Library any more**: `library_sections` is no longer a kind (a manifest
  that has it is refused, saying to use a status item's counts instead); counts a plugin wants shown are
  rules LBD counts in the Library, in its status item's box.
- **A figure that needs a plugin travels** (§19a): **Save view** records each plugin the view uses with its name and homepage, and its plot type's fallback. Opened where the plugin isn't, the figure is drawn as that fallback (one of LBD's plot types) with the view's settings, marked *drawn as <type>: needs <plugin>* (**Save view** then keeps the plugin's type in the file, as the page shows it), instead of without the saved view, and says "This view uses the plot type '<title>' of the plugin <name> <version> (not here). Get it from <homepage>, or ask whoever made the file."; a missing drawing addition, axis format or plot options say the same and the figure is drawn without them. `lbd.plot` in Python does the same, with a warning; a file never makes LBD or `lbd.plot` load a plugin. Views saved before still open.
- **Plugin plot types in Explore** (§19a): Explore's **Plot type** menu lists them after LBD's own, drawn by the plugin drawing worker; cursors, Max, Min and Peak work on those whose manifest says `explore_cursors = true` (x the swept axis, y the value), the others are the plugin's whole picture and say they have no cursors.
- **The Inspector**: the panel beside the plot in Explore and Figure (About, Cursors, Values & axes, Metadata,
  Labels) is called the Inspector in its tooltips, on a plugin's card and in the docs.
- **New manifest keys** (read and checked by `lbd plugin check`; what they do is built with the parts that use them): a status item's `counts` (a title and a Library search each, at most 20 per plugin), `text` with `{count}` placeholders, `hide_when_zero`, `buttons` and `refresh` (at least 10 s), and its `function` is optional with `text`; a page's `files_list`, `empty_folders`, and a window page's `size`, `resizable` and `copies`; a plot type's `fallback` (one of LBD's own plot types, required) and `explore_cursors`; `shortcut = true` on actions and file actions (a key named by the plugin, or a key on a command, is refused: only the user assigns keys). A development plugin's homepage is read from `[project.urls]` as an installed one's is.
- **A plugin's refusals and LBD's writes for it are said once in Output** (recheck N5): LBD's own log keeps them as records (`[record <plugin-id>]`), which Output's All and the status bar's count leave out while that plugin's log is read with them; they are read in the plugin's log. A removed plugin's records, or one whose log couldn't be written, show in Output as LBD's lines. The same for LBD removing a plugin's results as you asked, and for a plugin's drawing parts left out.
- **A stale installed copy of a plugin is said** (after plan 30e): `lbd plugin check` (a `warning` line) and `lbd-view --plugin-dev` (in the plugin's log and the terminal) warn when the plugin's package can also be imported from somewhere other than its project folder, which its process would use instead of the source, naming both places and how to remove the copy.
- **The selected file's Actions**: plugins' actions under the Library's selected file are one quiet group, **Actions** (a line per plugin, its name small and grey, small buttons side by side, wrapping), in the order of Settings → Plugins; after about 4 lines the rest fold under *+ N more*, remembered in the browser. No more cards per plugin.
- **Convert to .lbd… is LBD's own**: offered on every file a converter of a plugin that is on takes, in its right-click menu, under the selected file's **Actions** and on Explore's note of a file opened read-only (several converters: the dialog asks which). A plugin's file action naming its converter is no longer needed (it adds nothing twice; `lbd plugin check` says so); lbd-textdata no longer has one. The Library's status line names the plugins, "1 file can be converted to .lbd (Text tables). **Show…**", and **Show…** lists those files (folder, plugin, **Convert to .lbd…** one or all; a double-click opens one read-only in Explore) instead of converting files you couldn't see. The Library still lists `.lbd` files only.
- **Open in Explore** on a file a plugin's reader opens shows it in Explore, read-only; it opened in Figure, which said it couldn't show it as an image.
- **The example plugin lbd-fit replaces lbd-peaks** (plan 35 §9): `examples/plugins/lbd-fit` fits models to your data, with built-in models (curves and maps) and your own fit scripts (a setting of Python files, each chosen with **Choose…**; ☰ → Tools → Fit → **Check your fit scripts** says what each holds or what is wrong, with its file and line). It adds **Fit a curve** (an analysis, trace by trace or at every slider position: the model's parameters with their errors, held fixed or bounded, errors from refits with a recorded seed, R² and the reduced χ², the fit drawn dashed over the data and the residuals as values, Keep in file…) and **Fit a map as an image** (a 2-D Gaussian with rotation, a plane, or your script), **Subtract a fitted background** (an operation), **|value|² (magnitude squared)** (a value form), **Model curve** (a drawing addition: a model drawn from given parameters, nothing fitted), **Propose fit metadata…** (from the fit kept in the file) and a status item, **Not fitted: N**, whose box counts the files **Not fitted yet** and **Fit failed**. It needs scipy, as lbd-peaks did; lbd-peaks is removed.
- **A plugin's choice can offer the items of one of its settings** (plan 35 §9, review A1): a parameter that is a choice may say `x-lbd-choices-from = "<setting>"`, naming a setting that is a list of texts or files; its form offers its own choices, then each item of the setting (a file by its file name), the call gets the item chosen, and a run asking for an item taken out of the setting is refused, saying so. lbd-fit's **Model** offers each of your fit scripts this way, beside the built-in models (its separate **Your fit script** field is gone).
- **Plot this parameter draws its error as error bars** (plan 35 §9, review A4): an analysis's result opened as curves in Explore, with its error beside it (`<plugin>/<name>_error`, made in Explore or kept in the file), is drawn with error bars in its colour; over two axes, as a map, the error stays a value of its own.
- **lbd-fit counts a decay from the data's start** (plan 35 §9, review A2, A7, A8): an exponential decay and a damped sine are written from `x_start`, the lowest x fitted (kept with the result, said in a note), so data far from x = 0 give the right amplitude and errors; a 2-D Gaussian is given one way (sigma_x ≥ sigma_y, the angle from 0 to π; a round spot says its angle means little); below the table the points fitted (missing ones left out), and without refits a note that the run's seed is unused. Unit rules of a fit script may use brackets (`value/(x*y)`). **Propose fit metadata…** works after keeping the fit of one curve or of a map (it said the part held no fit's parameters).
- **`lbd plugin check` calls a part whose form has a file to type** (an analysis's, say) with that field's default, instead of passing it over.
- **A plugin's floating windows** (plan 35 §8): moved by the title bar and resized by the edges (at least 240 × 160, never larger than the browser window; a fixed size with the manifest's `resizable = false`, starting at its `size`), minimised and maximised by buttons beside ✕, brought to the front by a click; with the keyboard the title bar moves them (arrows) and resizes them (Shift+arrows), and Esc is left to the plugin's screen. Their place and size are kept per window in the browser (as panel sizes), and those open in a browser page open again after its reload. A plugin may open several copies of a window, each for a key (opening it again for that key brings it to the front), at most its `copies`; from ☰ → Tools (for the file open on the page; it closes with that file), from its screen (`lbd.openWindow`, `lbd.context`, `lbd.setTitle`) and from a command, file action or action returning `lbd.plugins.OpenWindow`.
- **An analysis's values and results as panels** (plan 35 §9): an analysis may declare `values`, numbers it works out on the data's points (a fitted curve, the residuals; `Analysis.values`). Explore places them and the run's results on the file's axes as values named `<plugin>/<name>`: one with `over_data = true` is drawn dashed over the data, a button per value, named after it (**Show Residuals alone**), opens it as a panel of its own, and **Plot** in a result's column opens the result over the swept axes (a curve, or a map over two). With sliders, **At every slider position** runs the analysis at each, so its results hold every swept axis. Where they can't be placed (several values in a panel, an operation that changed the horizontal axis), the card says so.
- **An analysis may name its results itself** (plan 35 §9): `results = "from_function"` in its manifest instead of a list, and each answer names its `Number`s (with `fixed=True` for one it was given, not worked out). The card's table is made from the first answer: one line per result (name, value ± error, unit, *fixed*, **Plot this parameter**) for one row, in a sweep the curve at cursor 1's with every row's table under **All rows**, and an answer's `summary` numbers (e.g. how well a model fits) with the points used below it. An answer naming other results than the run's first, a name twice or a name that isn't one is refused with the reason; `lbd plugin check` checks the answer's shape.
- **A plugin's floating windows** (plan 35 §8): moved by the title bar and resized by the edges (at least 240 × 160, never larger than the browser window; a fixed size with the manifest's `resizable = false`, starting at its `size`), minimised and maximised by buttons beside ✕, brought to the front by a click; with the keyboard the title bar moves them (arrows) and resizes them (Shift+arrows), and Esc is left to the plugin's screen. Their place and size are kept per window in the browser page, and they open again after a reload. A plugin may open several copies of a window, each for a key (opening it again for that key brings it to the front), at most its `copies`; from ☰ → Tools (for the file open on the page; it closes with that file), from its screen (`lbd.openWindow`, `lbd.context`, `lbd.setTitle`) and from a command, file action or action returning `lbd.plugins.OpenWindow`.
- **An analysis's values and results as panels** (plan 35 §9): an analysis may declare `values`, numbers it works out on the data's points (a fitted curve, the residuals; `Analysis.values`). Explore places them and the run's results on the file's axes as values named `<plugin>/<name>`: one with `over_data = true` is drawn dashed over the data, **Open as a panel** opens each as a panel of its own, and **Plot** in a result's column opens the result over the swept axes (a curve, or a map over two). With sliders, **At every slider position** runs the analysis at each, so its results hold every swept axis. Where they can't be placed (several values in a panel, an operation that changed the horizontal axis), the card says so. They are held until the viewer stops or the file changes: values made for an earlier version of a file are never shown on it.
- **An analysis may name its results itself** (plan 35 §9): `results = "from_function"` in its manifest instead of a list, and each answer names its `Number`s (with `fixed=True` for one it was given, not worked out). The card's table is made from the first answer: with one row shown, one line per result (name, value ± error, unit, *fixed*, **Plot**), and an answer's `summary` numbers (e.g. how well a model fits) with the points used below it. An answer naming other results than the run's first, a name twice or a name that isn't one is refused with the reason; `lbd plugin check` checks the answer's shape.
- **Keep in file…** on an analysis's card (plan 35 §9): its values and results go into the data file's part for the plugin (asked first, as a plugin's results; for a plugin that declares `writes = true`). A plugin's own `FileResults` may hold such values too (`lbd.plugins.DataValue`: numbers over the file's axes).
- **Values a plugin keeps in a file are plotted like the file's own** (plan 35 §9, spec §1.10): a dataset of `/plugins/<id>/` with a value's attributes (`axes`, `unit`, `label`) over the file's fixed axes is listed as `<plugin-id>/<name>` in Explore and on the Figure page, drawn in figures and exports, and by `lbd.plot`; readers loading the file still leave it out.
- **`lbd plugin bundle --include-deps` judges what LBD holds by the installed app's own list**, never by the Python that runs it (a developer's Python with scipy left scipy out, and the bundle didn't add offline). Without LBD Viewer installed on the computer, every package the plugin lists goes in the bundle but lbd itself, and it says why.
- **Adding a plugin's version that is already added says so plainly**: *Text tables 0.2.0 is already added.* (an older version still says how to go back to it).
- **A plugin listing a package LBD holds only in part is refused when the Add dialog reads it** (pyyaml, say: the app holds its `yaml` but not all of it), with the reason Add gave before, so **Add** is off from the start.
- **A plugin's status counts aren't shown before the Library has read your folders** after LBD starts: until then a count shows "?" (*the Library is still reading your folders*) rather than a 0 that would be too low, and an item with `hide_when_zero` is hidden only by a count known to be 0.
- **What a removed plugin left is deleted at LBD's next start** (its cache folder, the temporary folders of its ended processes, an empty `plugins/.removing`), and Settings → **Plugins** says how much space the tools for adding plugins take (a Python and the packages downloaded, in `plugin-tools`) and that the folder may be deleted while LBD is closed; the Plugins page of the documentation lists what LBD keeps for plugins and where.

**Library** (plan 36)

- **The selected file's title has its own line** above **Open in Explore** and **Open in Figure** where the side column is narrow (it was cut to a few letters, or gone), and its path a line of its own; a list as narrow as a phone's writes the day only (*12-01*), so the names get the room (the time is in the tooltip).

**Library** (plan 35)

- **Labels of several files say where they differ**: a tag or user only some have shows *f · 1 of 3*, projects that differ *3 different* before **Set**, a mixed star *1 of 3*, and comments that differ a note under the box (*3 different comments · typing replaces all*) that stays while you type; each note's ⓘ, and the heading's, say what a change does (pointed at, or reached with Tab).
- **No file selected**: a click on the list's empty space (List and Pictures), or **Esc** in the list, clears the selection, as in Windows Explorer and macOS Finder; a row, a column title or the scroll bar isn't empty space. The right side then says *No file selected*, as when the Library starts.
- **Output: one menu, and opening shows what is new** (plan 35 §6, §7): the cause menu is gone (the view menu is the one control; each line still says its cause). The status bar's **Output** counts only warnings and errors, and one counts as seen only once the open panel showed it. Opening the closed panel with new ones shows them all (the view that holds them, Warning and Error on, a search that hid one emptied), scrolls to the first and marks them a moment; with nothing new it opens as you left it. While open, LBD changes none of your choices: a **↓ N new** button says what came below; a click on **Output** closes it.
- **A plugin's status item opens a box**: a click on its text in the status bar opens a small box above it (▴ on the item; Esc, a click outside or a second click closes it) with the counts LBD made for it, the state its function gives (rows of name and value) and its buttons (the plugin's own commands, file actions or pages). An item's `text` shows a count in the bar ("Demo: 3 starred"), `hide_when_zero` hides it while a count is 0 (and until it is counted), and `refresh` asks its function again on a timer while it is on screen (not after a failure).
- **Counts LBD makes for plugins**: a plugin's counting rules (a title and a Library search, in its manifest or as `lbd.plugins.Count` from its status item's function) are counted by LBD over the whole Library and kept current as files change, without the plugin seeing the files; a click on a count opens the Library with that search. A search the Library would read as plain text (an unknown field, an unclosed quote) is refused: the plugin's card, its log and `lbd plugin check` say which rule and why.
- **A plugin's status item opens a box**: a click on its text in the status bar opens a small box above it (▴ on the item; Esc, a click outside or a second click closes it) with the counts LBD made for it, the state its function gives (rows of name and value) and its buttons (the plugin's own commands, file actions or pages). An item's `text` shows a count in the bar ("Demo: 3 starred"), `hide_when_zero` hides it while a count is 0, and `refresh` asks its function again on a timer while it is on screen (not after a failure).
- **Counts LBD makes for plugins**: a plugin's counting rules (a title and a Library search, in its manifest or as `lbd.plugins.Count` from its status item's function) are counted by LBD over the whole Library and kept current as files change, without the plugin seeing the files; a click on a count opens the Library with that search. A count is never shown too low: one whose `/pattern/` couldn't check every file in time shows `?` (⚠ in the box, the tooltip saying why) and is counted again shortly; counting waits while the Library indexes folders and gives way to your own searches. A search the Library would read as plain text (an unknown field, an unclosed quote) is refused: the plugin's card, its log and `lbd plugin check` say which rule and why.
- **`col.<plugin-id>.<column>:`** searches a plugin's Library column (`col.lbd-demo.values:>2`), with the usual comparisons; `plugins.<plugin-id>.<column>:`, as written before, still works.
- **The window never scrolls as a whole** (LBD's own): each part scrolls inside itself, so selecting text and dragging past the window's edge (with a translate extension's button beside the selection) no longer moves the whole window; the status bar's texts aren't selectable (an item's text is in its tooltip).
- **A plugin's style presets show their titles** (plan 35 §16): on the Styles page and in Figure's style choice a plugin's preset is listed by its title (*Demo print*), with the name views and scripts use (`lbd-demo.print`) as its tooltip.
- **Turning off a plugin a figure needs isn't your change** (recheck N3): when Figure can't draw a figure any more because a plugin it uses was turned off, it says *A plugin this figure uses was turned off*, keeps the last figure and your unsaved changes, and offers no **Undo it** (which took back your last change); it draws again when the plugin is on.
- **The Inspector** is written with a capital in the viewer's buttons and tooltips (*Show the Inspector*, *Width of the Inspector*).

**Explore** (plan 36)

- **Bars of several values show their legend**: it stands above the bars, and Explore now keeps room for it (it was cut off at the picture's edge).
- **An operation on several values names the axis for every curve** (*dValue/dTime*, not the first value's name; the legend names the curves, a cursor says which one it is on), and a note says when values of different units share that axis. `lbd.plot` labels a view's `steps` the same way, with a warning about the units.
- **Limits names each axis with its unit** (*Horizontal Frequency (GHz)*) and has a line for the right-hand axis; its boxes show their numbers whole.
- **The number under the mouse is written as the axes write it** (*x = 5.025 GHz, y = −48 mV*; with two vertical axes *left* and *right*), in the line with the cursors' values instead of over the picture.
- **A dashed curve stays dashed with a cursor on it**, and the cursors' table is named *Every trace at the cursors* when its rows are of several values; what doesn't fit its width wraps instead of being cut off.
- **More room for the plots on a laptop**: a map's cuts take room once there is a cursor, not before; every panel has a larger least height, and when several panels would get less, the Inspector below them folds first ("folded: too little room"; opened or sized by you, it stays and the panels scroll). Side by side needs 380 px a panel (it was 450), and stacked panels are one wide in a window as narrow as a phone.
- **A cursor moved while a new picture is on its way stays where you moved it** (Max or an arrow key right after a click could be undone by the picture's own, later answer).
- **Small layout points**: one background for one panel and several; an operation's buttons stay together; the horizontal axis' choice uses its whole row; a folded *Rows in the map* is one line; the numbers in the cuts aren't crossed by the curve; Settings → Explore has switches like the other sections.

**Figure** (plan 35)

- **View as JSON… is in the View line** (plan 35 §10), at its end after **Save view**; in a narrow page it reads **JSON…**, its full name the tooltip. The link above the sections is gone.
- **Figure's style choice lists every style name once** (plan 35 §17): the entry for "no preset chosen" takes the place of the preset it draws as (your default, the preset the file names, or *· saved in the file*), never beside it, so *default (default)* no longer shows twice. Only when the style saved in the file differs from the preset of that name here are there two entries, *· saved in the file* and *· your preset now* (or *· LBD's*, or the plugin's), with the View line's ⚠ words under the list; a preset the file names that isn't here is said (*No preset 'paper' here.*). The differences are known whichever of the two is drawn, so the list and the ⚠ don't change when you pick the other one.

**Plugins** (plan 30)

- **`lbd plugin dev` beside a running viewer** (plan 30g): a development viewer never takes over or removes the running viewer's record, so files you double-click keep going to your viewer; `lbd plugin dev`, `lbd-view --plugin-dev` and `lbd-view --no-plugins` don't start a viewer on the same settings as a running viewer, whichever runtime folder it uses (two viewers on one Library), and say how to use scratch settings.
- **What it adds** on a plugin's card and in Add a plugin… lists every part, each with where it shows in the place's own words (e.g. *Explore → Processing → + Add operation*, *Figure → Plot type*, *the Inspector*, *Settings → General → Colours*, *a .demo.txt file's right-click → Convert to .lbd…*).
- **Figure → Data → From plugins**: a plugin plot type's own options, the options plugins add to LBD's plot types (a tick each) and drawing additions (**+ Add drawing…**) are set in forms made from the plugin's manifest, instead of only in **View as JSON…**. A plugin's failure shown on a plot (Explore or Figure) has **Show in Output**, which opens the plugin's log at that call.
- **An analysis runs only from Explore** (Processing → Analysis), which gives it the data shown: called from a page or a plugin's screen (`lbd.call("analyses/…")`) LBD refuses and says where to run it, instead of running it without data and blaming the plugin.
- **A Library preview drawn without a plugin's saved view says so**: *needs <plugin>* beside when it was drawn (previews never run plugins). A figure open in Figure that uses a plugin is drawn again when the plugin is turned off or on. A plugin's failure is said once in Output (in its own log), not also in LBD's.
- **The left bar doesn't change the layout**: its 40 px aren't counted in Explore's and Figure's width rules, so the Inspector stays at the right, the controls beside the plot and Figure's Export row on one line at the same window widths as before the bar; the View line's *Look* shortens before the line wraps.
- **Plugin tools without matplotlib** (plan 30g): `lbd plugin check` and `lbd.plugins.testing` say that LBD's `plot` extra is needed (a plugin's process loads it as LBD Viewer's does) instead of failing while starting.
- **Plugin forms in narrow places** (plan 30h, P-2): a plugin's parameters in Explore's Analysis cards and plugin operations fit the controls at any width, with no sideways scroll: in a narrow card each name is above its input and the inputs take the card's width; a value you set has a small mark that takes the default again (the grey "default" / "not set" chips are gone from plugin forms); a plugin operation's longer name wraps by words.
- **LBD's log** (`viewer.log`, next to LBD's database) holds LBD's own lines (started, settings
  read, folder opened) besides errors, each line with its time, level, LBD's version, its cause and
  where it was seen; a traceback continues on indented lines.
- **Every error and warning says its cause**: *your action*, *your file*, *the computer* or *a bug
  in LBD* (`lbd.LBDError.cause`, a warning's `category.cause`; LBD Viewer's refusals answer with
  it). A message about a file that breaks a rule of the file format ends with that rule, e.g.
  *(the file format's rule: §1.1)*; the words before it are unchanged.
- **Messages on the plot take none of its room.** In Explore and Figure a problem that leaves
  nothing to draw is said in the plot area itself; notes and warnings float in one box at the
  panel's top right (one per Explore panel), closed by **×** or by themselves after about 8 s (the
  countdown waits while the pointer or the focus is on the box; a message that asks for something,
  such as *Undo it*, doesn't count down). A closed box doesn't come back: its messages are in the
  Output panel. This replaces the folding notes under the figure. Explore's notes after a change of
  settings are in that box too, not a red message at the bottom.
- **Think the file is fine? Report it** after a message about your file: a text for a bug report
  with the message, the file's structure (never its data) and LBD's version, shown before copying.
- **The status bar and the Output panel.** A status bar at the bottom of every page has **≣ Output**,
  counting the warnings and errors that are new since you last looked (red for a new error). It
  opens the Output panel (also ☰ → **Output**): LBD's log, by view (*Your files and actions*,
  *LBD*, *All*), level and text (`!text` leaves out; each line says its cause), with Clear and **Show them again**,
  following new lines, copy, the log's folder and **Report**. It lies over the page's lower part
  and is closed with its **×**; its height is dragged and remembered.
- **Jobs** in the status bar, while long work runs in the background: each job's progress and
  **Stop**, and how it ended. Explore's Save as CSV is listed there (its own progress display
  stays).
- Python: `lbd.plugins` finds LBD plugins and checks their manifests (`lbd-plugin.toml`) without
  running any plugin code; `lbd.plugins.use("<plugin id>")` lets a script ask for an installed
  plugin's drawing. Install with `pip install "lbd[plugins]"`. The developer docs have a new
  part, Plugins (overview, the manifest, versions).
- **A plugin's results in the file.** The file format gains an optional part, `/plugins/<plugin-id>/`
  (spec §1.10): what a plugin of LBD Viewer made from the file, with the plugin's version, when it
  was written and what made it. It is not measured data, every save keeps it, and it needs no new
  format version. Every language module reads it (Python's `lbd.plugin_data`; the others' in their
  Reference). `/extra` stays free space for people and other programs.
- A saved view may record the plugins its parts come from, `plugins` (`{plugin id: version}`):
  every language module accepts the name when a program sets a view.
- Explore: a view the viewer closed after a long pause draws its picture again when the window is
  resized (it could stay on its old picture).
- LBD Viewer runs each plugin's code in that plugin's own process, with time limits and **Stop**;
  a plugin's failure is said as the plugin's (its name, version and what it ran; cause *a
  plugin*), never as a bug in LBD. When a plugin crashes or hangs, LBD asks whether to keep it on
  or turn it off, with **Don't ask again for this plugin**. A plugin can't open a measurement file
  or anything in your data folders for writing (it is told so, and nothing is written), and
  internet use it didn't declare is written in its log.
- A plugin can't delete, rename, move, copy over or cut short a measurement file (`.lbd`,
  `.lbd.writing`) or anything in your data folders, nor delete a data folder, nor write one through
  h5py's low-level calls or LBD's own save: it is told so (with what to do instead), and nothing
  changes; another spelling of a data folder (a junction, a link) is the same folder. Its own cache
  and temporary folders stay free; a call's temporary folder left by a stopped plugin is removed
  the next time it runs. The refusal names the file by its name and the plugin once; the plugin's
  log has the full path.
- When LBD ends a plugin's process (a time limit, **Stop**, turned off, the viewer stops), the
  programs the plugin started end with it. A call whose process LBD ended for its own reasons (a
  newer copy of the plugin, idle) is said as stopped, not as a crash, and asks nothing. A plugin's
  long work that is busy answers at once ("busy with other long work") instead of waiting; arrays
  without dimensions and arrays with named fields reach a plugin and come back unchanged.
- A plugin also can't make a hard link to a measurement file, open one to be deleted when closed,
  change its permissions or times, or make a folder in a data folder; deleting a link or junction
  in its own folders removes only the link. A plugin that starts Python worker processes
  (`multiprocessing`, `ProcessPoolExecutor`) is told it can't for now and to use threads, instead
  of Python's "daemonic processes are not allowed to have children". A plugin whose files change
  while its process runs is turned off at its next call and its processes end at once (before, the
  old process went on running); so do those of a plugin project that is now in a data folder. On
  Windows a program a plugin started through a launcher ends with the plugin's process too. A
  crash seen first by another call is still said as the crash; a process that can't start at all
  is said as the computer's, not the plugin's; a masked array is refused instead of losing its
  mask; two viewers no longer delete each other's plugin temporary folders; a call's `seconds`
  leaves out starting the plugin's process; `state.json` with entries set aside is kept as
  `state.broken.json` before it is written over.
- A plugin added from a project folder (`POST /api/plugins/add`) is turned off when its files
  change, as an installed one is; the files are checked again before a plugin's process starts,
  and only files whose size or time changed are read. A project folder in a data folder is never
  added or loaded (`--plugin-dev` refuses it too). A plugin's settings file keeps only the values
  you changed, so a newer version's defaults apply to the others. Values of the wrong type in the
  plugins' `state.json` are set aside and listed. A page's long call of a plugin can be stopped
  (`POST /api/plugins/{id}/stop`, with a number from `POST /api/plugins/call-id`).
- `lbd-view --no-plugins` starts a viewer with plugins turned off (none is looked for, listed or
  run); `lbd-view --plugin-dev <folder>` loads a plugin project from its source, on for that run
  (for writing a plugin; give it again for more folders). Both start a separate viewer.
- LBD Viewer keeps which plugins are on (every plugin is off until turned on; a plugin whose files
  changed since is turned off, with the list of changed files) and each plugin's settings, and
  answers the plugin routes of the HTTP API (`/api/plugins`).
- **A plugin's parts in the window come from its manifest**, drawn by LBD in LBD's own look and
  only while the plugin is on: turning a plugin on or off (or saving its settings) shows in every
  open browser tab at once, without reloading. A plugin is turned on or off on its card or its own
  page in Settings; ☰ → Tools has one submenu per plugin with its commands, each answering with a
  message named by the plugin; Settings → Plugins has a card per plugin (on or off, what it adds and
  declares; the hosts it says it connects to, `[declares.network] hosts`, shown but not checked),
  and the plugin's own page in Settings its settings.
  Its views in the side bars, its actions on a file, its tab in Explore's
  Inspector and its status bar item show what its functions return; a failure there names the plugin,
  with **Show in Output**. A plugin's parts carry no mark of their own: its card lists them. With no
  plugin on, every page looks as before.
- **A plugin's tab in the Inspector** of Explore, Figure or both (as its manifest says), after
  LBD's tabs: what the plugin says about the open file (it gets the file's path through the
  parameter it declares). The tab shown last is shown again; turning the plugin off takes the tab
  away and the panel goes back to its first tab.
- **A plugin's actions on files.** Its file actions are at the end of a file's right-click menu (the
  Library, the Files view) and in the selected file's box in the Library; its actions on several
  files are in the Library's box for the selected files, at the end of their right-click menu and in
  ☰ → Tools (on the files selected in the Library). The plugin gets exactly the files it was chosen
  on, through the parameter its manifest declares for them (`x-lbd-kind = "file"` or `"files"`,
  checked by `lbd.plugins`); any other parameter is asked in a form before it runs (**Run** /
  **Cancel**).
- The developer docs' Plugins part has a new page, **Places in the window**:
  file actions, actions on several files and the Inspector's tab, each with its manifest part and
  function from LBD's test plugin. The user docs say what a plugin may add to the Library, the
  Files sidebar's right-click menu and the Inspector.
- An example plugin, `examples/plugins/lbd-hello`, and the developer docs' "Your first plugin".
- The developer docs' Plugins part is one guide, in reading order: overview, your first plugin,
  the manifest, the kinds (a new page lists every kind with its place, its function and its time
  limit), places, the log, a new page "Testing a plugin", the authors' tools, packaging, the
  rules, versions. Extending LBD points to it.
- The developer docs have a reference of `lbd.plugins`, generated from the code: every name a
  plugin imports, and those for scripts and checks.
- The users' page Plugins is one guide: trust in plain words first, then adding a plugin, turning it
  on and off, its card in Settings → Plugins, when it stops working (Output, Check, Report, Start
  without plugins), where its parts show, and what LBD makes sure of, guards against, or leaves to
  the plugin's author's promise.
- **A log per plugin**, written by LBD: each call (what was asked, how long it took, worked or
  failed with the traceback), what the plugin printed and wrote through `lbd.plugins.log`, and when
  it was added, turned on or off; at most 1 MB plus one older file, removed with the plugin. The
  Output panel has a view per plugin (a click on a line's call shows only that call's lines), and
  *All* mixes them with LBD's log. **Write Debug** (Levels ▾ on a plugin's view) writes its Debug
  and Trace lines too; `lbd-view --plugin-dev` writes them for the plugins given there (not for
  others of the same viewer) and also prints those plugins' lines to the terminal. LBD's own log says when a plugin is added, turned on or off,
  removed or can't be used.
- **The side bars of work pages.** Explore and Figure have a narrow bar of icons at the window's
  left edge: its **Files** icon opens and closes the Files sidebar (it replaces the ◧› button at
  the left of the tab row). Plugins add their views there, below a line, on the pages they name
  (the Library shows the bar only then), and in a right bar, which shows only when a plugin has a
  view for the page. One view is open at a time; a plugin's view takes Files' place until the Files
  icon brings Files back. A view opens beside the page or over it, as it prefers; in a window
  narrower than 1280 px every view lies over the page, and a right bar's view always does. The pin
  in a view's header switches it in a wide window (remembered per view in this browser). A view
  over the page closes with a click on the page or Esc. A plugin's view shows its own icon (an SVG
  or PNG in its package, `GET /api/plugins/{id}/icon`).
- **Settings → Display → Files view**: the Files sidebar of Explore and Figure opens *Beside the
  page* (as before, the default) or *Over the page* in a wide window; the pin in its header
  changes the setting too.
- **A plugin's long work in Jobs.** A plugin's command, file action or action on selected files
  that runs longer than a second, or reports progress, is listed in the status bar's **Jobs** with
  its progress and **Stop**; a failed one has **Show in Output**. A plugin's status item whose
  function fails shows ⚠ with the plugin's name (a click: **Show in Output**, its log at that
  call); one with its own `text` keeps its counts and says the failure in its box.
- **A plugin's own pages** in the top bar (a work page after Figure, a settings-like page after
  Language modules; in the ⋯ menu of a narrow window) and in ☰ → Tools. A work page with files has the left bar's **Files**, listing
  the kinds of file it names (its own endings too, `GET /api/list?also=`), and its own file tabs,
  which follow Figure's rules (one browser tab per file, Move to another page). Every file
  list's right-click offers **Open in** the page. Its own content comes in a later version.
- **Settings → Plugins** shows a card per plugin: on or off, its version (*development* for one
  given with `--plugin-dev`) and where it comes from, what it adds and declares, **Check** (its manifest
  and the versions it needs, read again), **Report…** (a text for its author with the last lines
  of its log, shown before copying) and **Remove…**. It says how often the plugin stopped working
  and, after *Don't ask again*, offers **Ask again**. **Add a plugin…** reads a plugin's project
  folder and lists what it adds and declares before anything is added or run; the plugin is off
  until you turn it on. **Start without plugins…** turns every plugin off until LBD is started
  again, as `lbd-view --no-plugins`; your open files stay open. Its settings (a value you set is
  marked; emptied, it goes back to the plugin's default) are on the plugin's own page in Settings.
- **The ☰ menu** opens LBD's own tools: *Add a folder…* (the Library's Add folder), *Open a file…*
  (the system's Open dialog; the file opens in Explore), *Check folders now* and *Rebuild the
  Library…*. ☰ → Plugins ▸ has *Manage plugins…*, *Add a plugin…* and *Start without plugins…*;
  ☰ → *Report a problem* opens the docs' page on reporting a problem.
- **When a plugin stops working**, every open browser tab asks *<plugin> stopped working*: **Keep
  it on** or **Turn it off**, with **Don't ask again for this plugin** and **Show in Output**;
  answered in one tab, the question leaves the others. LBD's test plugin for failures gains a
  command that ends its own process.
- A plugin's manifest is checked further: a command with `on = "folder"` is refused (LBD doesn't
  give a command a folder yet), a page's `file_kinds` are LBD's kinds or file endings such as
  `.demo`, and a view's `pages` may name the plugin's own work pages. An answer of a plugin's view,
  panel tab or status item larger than 256 KB is refused as the plugin's failure.
  A plugin's icon is served as a picture only (never run as a page) and its size is checked before
  it is read.
- A plugin's parts ask it only while they are on screen (an Explore or Figure tab that isn't shown
  asks nothing), parts asking the same share one call, and a plugin busy with another call is asked
  once more a second later before its part says so. What they show is bounded: a list or a panel
  tab's facts show the first 200 rows and how many more there are; a status item at most 80
  characters, a message at most 300 (the whole text in the tooltip).
- A plugin page's file tabs are Figure's own (one shared tab row and tab menu): titles as Figure
  shows them, Ctrl/⌘+click and Shift+click to select several, Move to a page that was closed shown
  as closed. Figure's tabs are unchanged.
- The Files sidebar's **Recent** offers **Open in Figure** for every kind of file Figure shows
  (data, style files, images) and **Open in Explore** for data files, as before plugins, also in a
  plugin page's own Recent.
- When the plugins can't be read (the viewer was busy or restarting), the page tries again after 2
  s, then less often, and ☰ → Plugins ▸ offers **Read the plugins again**; turning a plugin on or off
  shows its parts as soon as the answer comes. A plugin's view over the page keeps the keyboard's
  Tab inside it, as the Files drawer does.
- A plugin's setting or parameter written as `oneOf` of `const` values is a choice list showing each
  value's `title`.
- The browser's request for `/favicon.ico` is answered, so it is no longer a refused request in
  LBD's log or a ⚠ in the Output panel.
- **A plugin's operations in Explore**: after LBD's own in **+ Add operation**, with the plugin's
  name and a form for their settings; the plugin works out the numbers in its own process. A newer
  change stops a plugin's operation still working on the older one. A step whose plugin is off or
  not installed stays in the list, off, with why, and the plot is drawn without it.
- **A plugin's value forms** are listed after LBD's own in Explore's **Complex values** (not on the
  Figure page). When the plugin is off, the panel shows the magnitude and says so.
- **A plugin's analyses run in Explore** (Processing → Analysis; before, **Run** said it couldn't
  yet): a results table that fills a row per trace, with progress and **Stop**, each row's error
  with **Show in Output**, its curves and marks on the plot, **Copy**, and **Save as .lbd**, a new
  file with the results and where they came from (`meta.derived_from`: the source, the operations,
  the analysis with its plugin and version). Every language reads such a file. Without such a
  plugin, Explore has no Analysis block.
- The developer docs' Plugins part has pages for three kinds: operations, value forms and analyses.
- **One note of where a file came from** for every file LBD writes for a plugin (a converted file,
  an analysis's results, a summary): `meta.derived_from`, with the plugin and its version, which of
  its parts, its parameters, the source files (names and ids; a converted file's size, SHA-256 and
  time), when and by which program. Every language reads it; the developer docs describe it
  (Plugins → Where a file came from).
- **A plugin's random numbers in Explore come back the same**: an operation that uses them keeps
  its seed in its step (shown in its row, remembered with the panel), so the plot is drawn with the
  same numbers each time; an analysis shows its run's seed, and **Save as .lbd** keeps it (and the
  operations' seeds) in the new file.
- **A plugin's operations on complex values**: listed with Electrical delay and Rotation in **+ Add
  operation** (for a complex value), they change the complex numbers before the complex form makes
  numbers of them, so the plot, cursors, cuts and analyses all see them.
- **A plugin's analysis on a map** draws each row's curves in the cut through cursor 1 (its marks
  stay on the map), and one run across the traces draws its marks up their columns and its curves in
  the cut beside the map; on a curve plot, the card says why such a run isn't drawn.
- **A plugin's own screen** that calls a part proposing metadata or results to keep in a file: LBD
  asks in its own dialog, as from a menu, and writes only what you confirm (before, such a call's
  proposal was never asked).
- **A plugin's long work in Jobs, file by file** (lane 3e): work on files lists one item per
  file, each with how it ended (done, *skipped* with the reason, failed with the error; a plugin
  says so with `ctx.row`). **Stop** keeps the files done; the others stay as they were. A plugin
  silent for 30 s says so in its job, beside Stop.
- **A plugin's export formats work**: their buttons after LBD's in Figure → **Export**, and under
  **Other formats** in Explore's Save as CSV dialog (the panel's numbers, or the whole file). You
  choose where in the system's Save dialog; the plugin writes a temporary file beside it, which LBD
  renames once the export worked, so a failed or stopped export leaves nothing behind. A data file
  is never replaced by an export, and the plugin may write no other file there.
- **A plugin's action on several selected files is a job over them** from its start, one item per
  file. A plugin may ask for a **summary file** (`ctx.save_summary`): LBD writes a new `.lbd`
  beside the first file (never over another file), with an axis *file* naming each file, a value
  per result (with its error, if given), and in its metadata which plugin made it from which files
  (`derived_from`); its path is said when it is saved.
- **Random numbers that can be made again**: a contribution that declares `random = true` gets
  `ctx.rng`, seeded with a seed LBD chooses (or the one asked for) and hands back with its result;
  the same data, parameters and seed give the same numbers.
- **Background automation**: a plugin's automation is off until you turn it on for a folder on its
  card in Settings → **Plugins**, choosing the folder its results go into. Then each new file in
  that folder (not its subfolders) is acted on once, as a job in Jobs: never while it is being
  measured or still being copied, and never edited (it is only read); what the plugin makes is
  written by LBD as new files into the folder you chose. The files there before are left alone.
- **A plugin's own page shows its own content**, closed off from LBD (a sandboxed frame with an
  origin of its own: no access to your session, LBD's page or the network); it asks LBD to run one
  of the plugin's parts, for the selected files, for a message or for the colours. A page may also
  open as a floating window from ☰ → **Tools**.
- **Library columns from plugins** (plan 30e, 3d): a plugin may offer columns made from each file's
  header (right-click the column titles → **From plugins**). They sort, are found by the search
  (`plugins.<plugin-id>.<column>:`), are made again only when a file or the plugin changes, and
  show ⚠ with the plugin's words where it failed. A plugin that is off or gone: its columns are
  hidden with a note, and come back with it.
- **Plugin results in the file** (plan 30e, 3d): a plugin's file action may offer to keep its
  results in the file (its part `/plugins/<plugin-id>/`). LBD shows what will be written and writes
  it only after **Keep**; the file's details list each plugin's results with **Remove**. The data,
  metadata, labels and saved views stay as they are; a file changed meanwhile or being measured is
  never written.
- **Metadata proposals** (plan 30e, 3d): a plugin's file action may propose changes to a file's
  metadata. LBD shows each key old → new with a tick box and writes only the ticked ones
  (**Write ticked**), only if the file hasn't changed since; the plugin's log records what changed.
  A refusal that may pass (the file open in another program) can be answered again in the same
  window. LBD's own note of where a file came from (`/meta/derived_from`) can't be proposed.
- **Updating files to a style preset** (Styles → **Files using it…**, and the bar after **Save**)
  compares each file's saved style with this computer's preset, not only its name: the files are
  grouped into *the same settings as this preset* and *other settings* (a same-named preset of
  another computer, or this one before it changed), with the settings that change (e.g.
  `rcparams.font.size 9 → 11`). Files with other settings are unticked at first, with a warning
  saying so. **Update** runs as a job in the status bar's **Jobs** (progress, **Stop**: files done
  before Stop stay updated, the rest as they were); a file being measured, or changed since the
  list was shown, is left as it is, with why.
- The Figure page's window for a file whose preset differs from the one of that name here links
  to **Files using it…** on the Styles page, to check every file saved with that preset.
- **Plot types and drawing from plugins** (plan 30, 3c). A plugin's plot type is in the Figure
  page's **Plot type** menu; its drawing additions, axis formats and options on LBD's plot types
  are drawn in pictures, exports and by `lp.plot` after `lbd.plugins.use`, the same figure each
  time. Such a figure is drawn by a process that loads only the plugins it uses. A saved view
  records the plugins and versions it uses (`plugins`); where a plugin isn't on, the figure says
  so once and is drawn without that part (without its plot type: without the saved view), and the
  file is not changed; another version of the plugin draws it and says so. Library previews never
  run a plugin: a file whose saved view uses one is previewed without its saved view. A drawing
  part's refusal is said in the plugin's words, its warnings beside the figure, and each figure is
  a call in the plugin's log; a plugin whose drawing parts can't be set up has them left out (said
  in its log), never stopping a page. Python: `lbd.plugins.PlotData` is what a drawing part gets.
- **Plugin colours** (plan 30, 3c). A plugin's colour theme is chosen in Settings → General →
  **Colours**, over **Theme** (its light colours in Light, its dark ones in Dark; System picks).
  With its plugin turned off or removed, LBD's own colours are used with a note; settings.json is
  never refused for it. Figures keep their own colours.
- **Plugin style presets and drawing on the Styles page** (plan 30, 3c). A plugin's presets are
  listed with the plugin's name where LBD's say **built-in** (`<plugin id>.<name>`; changed: saved
  as yours, **Reset** goes back); `lp.plot(style=...)` uses them after `lbd.plugins.use`. **Show
  every part** lists a plugin's drawing additions and plot options, each with what it is and a link
  to Help, drawn in the preview where its plot type offers them.
- **A plugin is added from its file** too: a wheel (`.whl`) or a folder of wheels is added into
  LBD's plugin folder, one folder per plugin and version, after it was read (nothing of it runs);
  it is off until you turn it on. A file with a name that would land outside its folder, or a file
  that doesn't match its wheel's checksums, is refused whole; a wheel made for another Python or
  system, or the same or an older version of a plugin already added, is refused with the reason.
- **The packages a plugin needs** (those it lists, as any Python package does) that LBD doesn't
  have are shown, with their sizes, before anything is added, then installed into that plugin's
  own folder only. LBD's own packages are never installed again nor replaced: a plugin that needs
  another version of one is refused with the names and the versions.
- **Plugin bundles and packs.** A `.lbdplugin` file holds a plugin's wheel and the wheels of the
  packages it includes, so it is added without the internet; a bundle may hold a plugin's wheel
  for several systems (the one for yours is used); a bundle of several plugins (a pack) adds each
  of them on its own, each off until you turn it on, each with its own packages, all together or
  none (one that can't be used is said when the file is read and left out).
- **Add a plugin…** takes a plugin's file too (**Choose file…**, **Choose folder…**, or a pasted
  path): before anything is installed or run it lists, for each plugin, what it adds, the
  packages it installs (with sizes, those to download marked), what it declares, and in plain
  words what a plugin may do and what LBD checks. **Cancel** installs nothing. **Add** adds what
  was shown: a file, or a package to download, changed since it was read is refused, and what is
  installed must be the plugin shown, with no other plugin. While the file is read the dialog has
  **Stop**, which stops that dialog's reading only. A package of a plugin may not change the
  plugin's own files nor bring a module of a name LBD has; packages without a checksum, damaged
  wheels, names this computer can't hold, and requirements given as a URL (at any depth) are
  refused; the size limit counts the whole file.
- **Updates only when you add a newer version.** Adding a newer version of a plugin replaces the
  older one once the newer one can be used (a newer version that can't be used leaves the older
  one working); its settings are kept, and it is off until you turn it on again. The older
  version is kept until the newer one has started: if it fails when you turn it on, the older
  one comes back as it was, and LBD says why; if starting it couldn't finish (the computer busy),
  both stay and you can turn it on again. The version replaced is always the one in use. Adding,
  updating, removing and turning on one plugin wait for each other. LBD never updates a plugin by
  itself.
- Two plugins drawn in one figure that installed different versions of one package, or a module
  of the same name from different packages, are refused with the names and versions, instead of
  one of them getting the other's package.
- **Remove…** deletes the plugin's folder with the packages it installed there and its log, after
  ending its process; you choose whether its settings are kept or removed too. A folder that can't
  be deleted yet (a file still open) is deleted at LBD's next start, and the rest of LBD doesn't
  wait for a deletion.
- **Convert to .lbd…** (plan 30e): a plugin's converter makes new `.lbd` files from another
  program's data files, from a file's right-click menu or the Library's status line ("N files can
  be converted to .lbd"). The plugin reads, LBD writes: under a temporary name, read back, then
  renamed, never over another file; the source isn't changed. Each new file notes where it came
  from in `/meta/derived_from` (file, size, SHA-256, converter and version, parameters, when).
  A file converted before is said and only converted again when asked. It runs as a job with
  **Stop**. The same from a terminal: `lbd convert FILE...` (Python, with `lbd[plugins]`).
- **Open in Explore** for another program's file a plugin's reader opens: shown read-only, as the
  plugin reads it; nothing is written to it or next to it, and nothing is saved from it. LBD keeps
  what the plugin read in its own folder, at most 20 files and 2 GB together (never one open in
  Explore). A file no plugin's reader takes is said as before.
- **Testing a plugin** (plan 30g): `lbd.plugins.testing` holds the data LBD hands a plugin (grids
  of fixed numbers, a sample `.lbd` file, a `Context`) and `Plugin(folder).call("<kind>/<name>",
  ...)`, which calls a contribution with LBD Viewer's own call code: in the plugin's own process,
  its parameters checked against the manifest, an analysis's grid cut as Explore cuts it, its
  arguments and answer crossing as JSON values and read-only arrays, LBD's file watcher on, the
  same time limits (long work has none); a `PluginError` comes back with its words, any other
  failure as `CallFailed` saying what went wrong. `Plugin(folder, out=...)` keeps a converter's
  files.
- **`lbd plugin new lbd-<name>`** (plan 30g) makes a plugin project from LBD's template: its
  `pyproject.toml` (with the `lbd.plugins` entry point), its manifest, one analysis, tests with
  `lbd.plugins.testing` and a README saying what to try next, for the Pythons LBD Viewer runs on.
  It passes `lbd plugin check` and its own tests as it is.
- **`lbd plugin check FOLDER`** (plan 30g) checks a plugin as LBD will use it and prints one line
  per check (`ok`, `FAILED`, `skipped`), exit status 1 when one failed, for a plugin's CI: its
  manifest and how LBD found it, `requires_lbd`, the files the manifest names, the packages it
  lists (by LBD Viewer's rules for adding a plugin), each module imported without side effects,
  each contribution called on LBD's sample data in the plugin's own process with LBD's file watcher
  (operations and analyses must not read settings; no undeclared internet use), drawing parts drawn
  with `lbd.plot`, and a converter's files read in every programming language whose module is
  there (`[crosslang] read` in a language's `language.toml`; a language whose reader can't start
  is skipped, saying why). It really runs each part once; long work has no time limit unless
  `--timeout` caps it. A converter's or reader's sample file comes from the project's `tests/`
  folder or `--sample`.
- **`lbd plugin bundle FOLDER`** (plan 30g) builds the plugin's wheel and writes it as one
  `.lbdplugin` file (`dist/<id>-<version>.lbdplugin`) to add in LBD Viewer; with `--include-deps`
  the packages it lists are in it too (LBD's own left out, the rest in versions that fit LBD's,
  as wheels for LBD Viewer's Python on this system; `--platform` adds other systems), for adding
  without the internet. **`lbd plugin dev FOLDER`** starts LBD Viewer (this Python's, or the
  installed app) with the plugin from its folder (`--plugin-dev`) and prints its address. The
  `lbd` command writes on any console, characters it can't show replaced.
- **The plugin data rules, review 30h**: a plugin's process can't write a data file through the other files HDF5 opens (h5py's split driver, a family's members, a dataset's external storage, a virtual dataset's sources, an external link), can't read or change LBD's own files (its settings, its database, the running viewer's record with its token) and can't connect to LBD Viewer itself, so it can't confirm its own changes; a temporary file asked for in a data folder is refused once instead of tried for ever, a call refused 1000 times ends, and the same warning is counted ("and 17000 more like it"); what LBD wrote into a data file for a plugin is in LBD's own log too; a plugin's text can't make a line of its own in the logs; a metadata key with a hidden character (a NUL wrote over another key) is refused; a converter's output name is never one of Windows' reserved names (`CON`) and has no hidden characters; a proposal from a plugin's own screen says so in the dialog. `lbd` (Python) refuses a metadata key with a NUL character.

**Fixed**

- Library: with previews of every file on, the pictures on screen (and the selected file's) were drawn only after every other file of the Library that was waiting, so a **Pictures** view could show "Drawing…" for a long time; they are drawn first again.
- Explore: **Max**, **Min** or **Peak** pressed right after choosing another plot type, before its picture came, searched in the view of the picture still shown (another plot type's axes) and could put the cursor somewhere else; it now waits for the new picture and finds there (when that picture can't be drawn, it says "Max wasn't found: the picture of this plot couldn't be drawn.").
- MATLAB: closing an `lbd.Writer` could rarely fail with "Invalid timer object" when its flush timer fired at that moment; it closes normally now.
- Library: several browser tabs opening a new Library index at once could update its tables twice, then log that the index "couldn't be read" and build it again (or fail to, with the file in use); the update now runs once (plan 35, P-8). An index another viewer holds longer than 30 s is kept as it is (busy isn't damaged): LBD says it is in use and to try again, and never builds it again for that.

## 3.1.1 (2026-12-03)

- The Styles preview keeps its size when **Show every part** opens or closes, and when **with this
  file's own style settings** appears: both are under the picture now, in the room it leaves, and
  scroll there on a short window.
- The built-in style's description (*Journal figure for APS and AIP …*) belongs to the built-in
  style, not the **default** preset: the Styles page says **built-in** beside it (it said *this
  preset*), and a style that writes no description of its own reads it, as any other setting.
- Bar charts: the title stands above the legend (they were drawn over each other), and the legend
  has as many entries side by side as fit the figure.
- The active tab of a long tab row stays in view also when it widens after it was opened (its title
  arriving later).
- **One way to write the version.** A build between releases names the commit it was made from,
  `3.1.1-dev+abc1234` (`.modified` after it when built with uncommitted changes), in every place a
  person sees the version: About, `lbd-view --version`, the error log, the installer's file name,
  Windows' installed apps, the macOS disk and app, the Linux package. A release shows its number
  only. Versions are compared without the commit. The viewer calls itself *LBD Viewer* everywhere
  (`lbd-view --version` says `LBD Viewer 3.1.1`); a file's format is always *file format 3.0*,
  never "LBD 3.0" (*file format 1.2, read by LBD Viewer 3.1.1*). Files written by Julia say
  `julia lbd …` like the other languages; a development build of the Python module writes
  `python lbd 3.1.1-dev` (not `3.1.1.dev0`); a file the viewer saves names it too:
  `python lbd 3.1.1 (LBD Viewer 3.1.1)`.
- Releasing: `bump_version.py` also dates What's new and writes the release into the build guide's
  `git clone --branch`; the guide and the script say to push the release tag by name.

- **Show every part** is an even grid: as many columns as the width takes, every cell one height,
  each part's settings on one line (a family by one name, `axes.spines.*`, every name in its
  tooltip); **all** sits beside the title and the note is one short line.

- **Light is the default theme** (Settings → General → Theme; it was *System*). A settings file that
  says *System* or *Dark* keeps it.
- **Show every part** under the Styles page's preview: a box for each part a style can turn off
  (grid, minor ticks, ticks top and right, every frame side, legend, legend frame, markers, colour
  bar), all off when the page opens; a ticked part is drawn in the preview even where the style
  turns it off, so its look can be seen and set; the style itself never changes. The **Curves**
  sample has annotations (a level, a band, a moment, words, an arrow) in the style's own colours.
- **More sample figures on the Styles page: Matrix, Bars and 3D bars**, so every plot type a figure
  draws can be checked with a style (also `lp.preview(..., sample="matrix" | "bars" | "bars3d")`).
  Opening those settings shows their sample; the note that no sample shows them is gone.
- **Property cycle** (Styles, Common; it was *Colours*): the name of matplotlib's `axes.prop_cycle`,
  which gives curves, points and bars their colour, line style, marker … in turn. Every Common
  field now says under it what it stores, in one form (*matplotlib:* `axes.prop_cycle`, *LBD's
  call:* `kwargs.scatter.s`, *LBD:* `lbd.legend.show`), each name a link to its row in the Help's
  settings tables (highlighted when opened), so it can be looked up there or searched by name.
- **The Styles page's preview stays where it is when you edit or save:** "Unsaved changes shown"
  sits beside the Preview title and keeps its room; it no longer pushes the figure down on the
  first edit, so a small change can be compared. A value the preview can't draw is said under the
  picture.
- **One column's width changes without moving the others.** Dragging a column border in the
  Library's list changes only the column left of it; the columns after it keep their widths and
  move, and the room freed is an empty space at the right end, which a column added next takes;
  made wider than the room, the columns after it shrink together. Shift + drag trades width with
  the neighbour (the old way); ← → on a focused border change this column, Shift + ← → with its
  neighbour; the border's tooltip says so. A narrower list loses the empty space first, then
  every column shrinks in proportion; it never scrolls sideways. Widths are kept in px (widths
  saved before are read as the px they were set at). The Files sidebar's columns follow the same
  rule (Shift + drag, Shift + ← →, double-click: the column's own width).
- **A cut-short cell shows its whole text on hover**, in every column of the Library's list, on
  the Pictures cards and in the Files sidebar (one rule for all): the name its title and its file
  name, each on its line, and its folder; a date its other form; a file size its exact bytes; a
  sweep size its axes' names. The Library's list answer has the sweep's axes' names
  (`sweep_axes`).
- **Back in the Library, the list is there at once.** Coming back from Explore or Figure shows the
  rows, the counts and the previews last seen without reading them again (it asks only whether
  anything changed); if files changed meanwhile, the rows in view are brought up to date in place,
  without an empty list or a jump.
- **Library search: no word is reserved.** The search's ⓘ help and the Library's page say it in one
  line: a word is a filter only with a colon straight after it (`is:starred`); alone (`is`,
  `unreadable`) it is searched as text, and so is text in quotes (`"is:x"`).
- **The Styles page uses the viewer's shared parts**: its groups fold with the same ▾/▸ mark as
  other folds, the box that finds a setting ("Find a setting (e.g. tick, legend, font.size)") has
  an × to empty it and Escape, and is as tall as the "Only changed" row beside it; the chip that
  takes the value below again shows the reset icon (it was "↺"); the notes above the form (changed
  or renamed in another tab, files saved with the preset) are the shared warning and note boxes.
- **The Figure page's Style section fits its panel.** Each setting had its name, a sliver of an
  input and its chip pressed into one line, and the second column was cut off at the panel's edge.
  The section now takes as many columns as fit (one in the side panel); in a narrow column a
  setting's name is on its own line above its input, which gets the whole width. The legend's row
  and the property cycle's table fit the same way.
- **The Styles page's Colours show the whole property cycle as a table**: one row per curve, one
  column per property (colour, line style, marker, width …), each with its own input. A cycle that
  also sets line styles (`cycler('color', …) + cycler('linestyle', …)`) showed the built-in colours
  as if they were the style's, and changing one colour dropped the line styles without a word. Any
  way of writing a cycle is read back (by matplotlib, on the server): `+`, `*`, `2 * …`, a slice,
  `concat`. Rows and properties can be added, moved and removed; a text you didn't change stays as
  written; a cycle matplotlib refuses shows its reason instead of other colours. `C0`, `C1` …
  elsewhere in the form show the cycle's own colours. A style may now repeat (`2 * cycler(...)`) or
  slice (`cycler(...)[::2]`) a cycle, as matplotlib allows.
- **The Styles page's Description box can be read and edited whole.** It is as wide as the form:
  one line at rest, ending in "…" when longer (the whole text in its tooltip), and while you edit
  it, it grows downward over the settings below (nothing moves). Enter or leaving the box applies,
  Escape puts the stored text back. It was a one-line box of 16 characters' width.
- **The Styles form's remove buttons show ×** again, with a tooltip saying what they remove; they
  showed a "?" that looked like the help links.
- **The Library's parts look as on the other pages**: the selected file's head is the file head
  of Explore (with its star; the date and path under it), and so is "N files selected"; the label lists'
  folds use the same ▾/▸ marks and "· N" counts; "Find a label…", "Find files in all folders…"
  (was "Filter files…") and Settings' "Find a setting…" are the same box, with × and Escape to
  empty it; the × of label chips, of Settings and of Check folders now's note is the same icon;
  messages are the shared problem, warning and note boxes (a file's reading notes fold when long).
  The column edges of the Library's list and the Files sidebar look the same and, focused, take ←
  and →. The note under a preview writes its date year-month-day ("Drawn 12-03 14:02"), as the
  Files sidebar does.
- **The Library keeps its place**: back from Explore or Figure, the list (and the **Pictures**
  view) is where you left it, not at the top, once its rows have come; the selected file stays in
  view, also in a smaller window. A new search still starts at the top, and so does a reload.
- **A notice for an open folder that can't be found** (deleted, a network or USB drive offline, a
  paused sync, renamed or moved: LBD can't tell which): it names the folder and since when (kept
  over a restart), with **Check again**, **Choose its new place…** (its files and labels follow,
  nothing is read again) and **Remove from the Library…**. Its files stay listed, marked *not
  reachable*; opening one says why instead of failing. Before, the only sign was a small "couldn't
  be read" in the status line. A folder that can't be listed gets the same notice, with the reason.
- **Missing files: Discard all…**, after a question with how many in each folder; it warns when an
  open folder can't be reached now (a missing file may be there). The panel also says that a file
  moved to a folder not in the Library is followed once that folder is added.
- **Settings → Library → Rebuild the Library…**: forget the Library's list and read every folder
  again, when something went wrong. Files, labels, Explore's views, previews and settings are not
  touched; the question says what is lost.
- **A folder's label file deleted or damaged is said**: its labels come back from the data files,
  and the files whose labels couldn't come back (not yet written into them) are named, never lost
  silently.
- The question before **Move to Recycle Bin** in the Library says that a file restored by hand
  brings back the labels written into it. Docs: a section "When files or folders move, go away or
  come back", and a line on a file replaced by another with the same name.
- **No Recover… for a measurement that stopped before its first point**: there is nothing to
  recover, so the measurement box says "Stopped before its first point: nothing to recover" and
  offers **Show in folder** (delete it there; LBD doesn't delete a file being written). The red
  "can't be read" box says it once; the measurement box no longer repeats it. Told by what the
  viewer found in the file, not by the error's words.
- **Library: "Needs attention"**, a fold under the label lists with the files that need a look,
  each kind with its count: **⚠ Copies that differ** (moved here from the switches), **⚠ Can't be
  read** with its kinds folded under it (**Left open (repair)**, **Cut off**, **Needs a newer
  LBD**, **Nothing measured**, **Other**), **Stopped before finishing** and **No sign lately**.
  Entries are chosen as in every filter list, and each writes its search word: `is:conflict`,
  `is:unreadable` (`is:damaged` is the same), `unreadable:left-open|cut-off|newer|nothing-measured|other`,
  `is:stopped`, `is:silent`. The kind of a file that can't be read is told by what the reader
  found, never by the message's words; every such file is in **Can't be read**, and its kinds
  always add up to it.
- **Removing a folder from the Library no longer lists its labelled files as Missing files**, and
  no longer changes anything in it: its label file stays as it was (before, if its files had copies
  in another open folder, its labels were moved there and its label file deleted), and renaming or
  removing a label doesn't write into it. Adding the folder again brings its labels back. A label
  renamed while a folder is out of the Library doesn't reach it.
- **A folder that is there but can't be listed** (no permission, a cloud drive's error) is treated
  like an open folder that can't be reached: its files stay listed with their labels until it can
  be read again, instead of leaving the list and their labels going to Missing files.
- **A panel that gets smaller no longer shows its old picture cut off:** while the picture for the
  new size is drawn (a second panel added, the window made smaller), the old one is shrunk to fit
  the panel, its proportions kept and centred; its cursors, cuts and the area you drag follow the
  picture as shown. Every plot type does so (a 3D one, slowest to draw, showed it most).
- **One Inspector on Explore and Figure, with an About tab:** the Figure page's File
  contents became the same panel as Explore's inspector, with tabs (Explore: **About**,
  **Cursors**, **Values & axes**, **Metadata**, **Labels**; Figure: the same without Cursors), the
  same button to open and close it, Escape, and the same resize handle (drag, double-click for the
  default size, arrow keys). It is at the right of a page area of 1100 px or more and at the
  bottom of a narrower one, by one rule on both pages, along the window's edge from the head down
  (or along its bottom), open or closed, not a box inside the page's margins. At the bottom of the
  Figure page it lies as on Explore: under the figure at the right of the controls, which keep the
  whole height; below 900 px of page area, where the controls go under the figure (on Explore: a
  drawer), the whole width. Both pages change at the same widths of their area (the Figure page
  went by the window's width); in a narrow, short window the panel no longer runs off the
  window's bottom, and closed at the right of a short one its tabs scroll instead of being cut
  off. Explore's starts open on Cursors, Figure's
  closed on About; each page remembers its own state, size and tab. **About** has the whole
  description (*No description* when there is none), Created, Written by, Size, Format and the Id
  with its copy button; **ⓘ** in the file's head opens it, the tag button opens **Labels**.
- **Values and Axes fold** in the inspector's **Values & axes** tab, open at first, with their
  count while folded; folding one keeps it folded for every file, on both pages. **Metadata** has
  its find box ("Find in metadata…").
- **The notes under a figure are said once each, and fold:** a note that came both from reading
  the file and from drawing it (a saved view with names a view doesn't have) is listed once, and
  without the file's name in front on that file's own page. The notes fold under "⚠ N notes about
  this plot"; folded, the box stays folded for that file while its notes are the same (a new or
  changed note opens it again), and open it is at most about six lines tall and scrolls, so the
  figure keeps its room.
- **Problems, warnings and notes look the same on every page:** a red box when something didn't
  happen ("This plot can't be shown"), a yellow one when it was done but needs a look, a neutral one
  for information (the file changed on disk). Explore's notes about a plot are now the same
  yellow box as Figure's, apart from short messages such as "Saved …".
- **One symbol for each meaning, from one icon set:** close (a window, a message, a tab) and
  remove (a panel, a cursor, an annotation, an operation, a folder in the first start's list) are
  each one button, with a tooltip saying what they close or remove; **⋯** (more), copy and help
  (**?**) are the same icon everywhere in Explore, Figure and the tab rows. Explore's button that
  shows the controls in a narrow window was a gear that looked like a sun (and a gear means
  Settings): it is now the same ◧› button as the Files sidebar's, **Show the controls**.
- **Explore's control sections are cards, as on the Figure page:** **Data**, **Display** and
  **Processing** look and fold like Figure's sections (one part for both pages), and each has its
  **?** help link. Each page still remembers which of its sections are open.
- **One file head on every page that shows a file:** Figure, a picture and a style file now have
  Explore's head, a bar with the title, the path while there is room (its copy button beside it),
  the page's own action as a text button (**Open in Figure**, **Open in Explore**, **Plot**,
  **Import as preset**) and icon buttons (📂 show in folder, **ⓘ** file info, **⋯** more). On a
  narrow page the head stays one line: the path gives way first, then the title is cut.
- **The mouse wheel scrolls a row of file tabs** in Explore and Figure while the mouse is over it
  (down: to the right, up: to the left); the page doesn't scroll instead. The row's thin scroll
  bar grows while the mouse is over it, without moving the tabs, and the tab shown is scrolled
  into view when it changes (opened, chosen in the **⋯** list, or moved to with the arrow keys),
  on both pages.
- **Every language module refuses a saved view with a name a view doesn't have** (`d.plot = …` and
  its equivalents). Julia and MATLAB used to take any name, stamp the view as version 2 and save it;
  nothing was said until the file was drawn, and the setting was missing from the figure (a
  `title` at the top instead of in `axes`). Python already refused such a view. A view read from a
  file and saved again still keeps names this LBD doesn't know (a newer LBD may have written them).
  The spec (§1.5) now lists a view's names and says writers refuse others.
- **"Did you mean" for a view's unknown names**, in every language module: the refusal and the
  note when such a file is read name each unknown name with the closest name of the view or of
  its groups (`title` → `axes.title`, `y_label` → `axes.ylabel`, `colour` → `color`); a name close
  to none gets no hint. Reading such a file no longer guesses that another LBD wrote the names: it
  says they are kept but not used, and what to do if a program or a newer LBD wrote them.
- **A plugin's own screen that loads another page in its place is closed**: LBD says it once,
  writes a Warning in the plugin's log, and **Open again** shows it afresh. A screen's address
  has a key that is new each time LBD starts; a screen takes at most 5 `lbd.call` and 5
  `lbd.toast` a second; `lbd.call` runs only the kinds a page calls, with files from your folders,
  read-only for the call. A manifest's `ui`, icons and preset files must be plain paths in the
  plugin's package.
- **Background automations** watch and write only inside your folders, and one can't be turned on
  where it would feed another (its output watched by another, or the reverse). They make summary
  files only (no edits proposed to a file); what they make is never acted on again; a run with
  warnings shows them in the automations card and in Jobs. The automations card says when it
  couldn't read them, instead of showing none.
- **A plugin's own screen, second review**: each opening of a screen has a key of its own, for
  that plugin only, and LBD hands its channel only to the page it served for that opening (a page
  loaded in its place, even before it finished loading, is closed and logged). LBD's page lets a
  frame show only LBD's addresses. A screen takes at most 5 `lbd.call` and 5 `lbd.toast` in any
  second and has at most 2 calls waiting for their answers; its calls save no summary files ("a
  plugin's screen can't save files; use its action or command"); its messages always read
  "<name> (plugin): …".
- **The automations card** says how the last file ended: done, done with warnings, skipped or
  failed, each with why; a list that couldn't be read again turns **Turn on for a folder…** off
  until it is read.
- **A plugin's file watcher** refuses another spelling of a data folder or of a file a call is
  given (a share of this computer such as `\\localhost\C$`, an earlier hard link, a named stream,
  Windows' own `CreateFile`), in both of the plugin's processes while the call runs. Internet use
  it notices now includes name lookups by `gethostbyname`, asyncio's connections and programs
  started with `os.system`; connections to this computer (127.0.0.1, `::1`) are no longer said as
  internet use. An export's file is checked right before it is renamed; a summary's name may not
  hold hidden characters, and a summary holds at most 10000 rows and 1000 values.
- **Jobs** lists the words of items that finished with something to say, and at most 10000 items
  (with how many more).
- **Exporting**: a name typed without the ending is refused when the file with the ending exists
  (the dialog asked only about the name typed); a temporary file that couldn't be removed is said.
  A plugin's batch summaries are each written without replacing a file made meanwhile; when one
  fails, the message names those written.
- A plugin's display part (a side bar view, status item, panel tab, analysis) that hands back results
  to keep or metadata changes is refused, naming the plugin and its version: only commands, file
  actions and actions can propose.

**Measured data is protected** (plan 31)

- **Each change of measured data made on request is noted in the file** (`edited`: when, by which
  program, what changed; `edited` / `Edited` on the dataset), kept and copied with the data.
  Spec §1.1 and §7.1; the format version stays 3.0.
- **New page: Reading, writing and keeping data safe**: the kinds of file, every way a program
  reads and writes one, what LBD protects and what it can't. Save and read a file now says how
  saving once differs from writing while measuring.
- **LBD Viewer shows Data edited** with a file whose measured data was changed on request (the
  Library's file facts, the Inspector's About tab), and now also who recovered a file after its
  measurement stopped (*Written by …; recovered by …*: it was never shown before).

**Changes to how things behave** (read these when upgrading)

- **A save or an `r+` write no longer changes measured data unless asked** (plan 31). Saving over
  an existing file, or writing into a file opened with `mode="r+"`, that would change measured
  numbers, axes, units, element or category names, or remove a value, is refused, saying what
  would change and the two ways out: a new name, or `overwrite=True` (MATLAB `Overwrite=true`,
  Julia `overwrite=true`). Filling points never measured, adding values or points, and changing
  the title, description, metadata, saved view and labels work as before. **Scripts that load a
  file, change its numbers and save it under the same name now stop:** add `overwrite=True` if
  that is what you mean.

## 3.0.0 (2026-11-29)

- **Save view no longer refused on macOS and Linux while the viewer reads the same file.** A
  picture or preview of the file being drawn at that moment made HDF5 refuse the change ("already
  open for read-only"); Save view now waits for it, up to 3 s, as it already did on Windows.
- **Valid math in a label is no longer refused now and then.** matplotlib's math reader isn't safe in
  two threads at once: checking a label (Save view) beside a drawing could refuse `$E_\parallel$`.
  The check now waits for the drawing, as drawing does.
- **The Styles page keeps unsaved changes when the shown style is read again** (a second read of
  it right after opening replaced what was typed meanwhile).
- **On the Styles page, what you type right after choosing a style is no longer lost.** Until the
  chosen style's settings have arrived the form held the previous style's, and their arrival
  replaced what was typed (so + New didn't ask about it); the form now waits for them.
- **A measurement made again under the same name is followed to its end on Linux too.** Linux soon
  gives a deleted file's inode number to a new file, so a second measurement (after the first one's
  file was deleted) could be taken for the first: its open tab never moved to the finished file.
  The measurement's id is now read again once the file has changed.
- **Duplicate no longer fails now and then on macOS and Linux.** The Library could be reading the
  new copy (it had just appeared) when Duplicate gave it its new id, and HDF5 refused; Duplicate
  now waits for that read, as Save view does.
- **A file's warnings are no longer lost now and then in LBD Viewer.** A part of the program that
  left its own warnings out for a moment (the Library reading files in the background, lbd's
  "said once" checks) used Python's warning filters, which every thread shares, so a page asking at
  that moment lost its warnings (a file's summary said nothing about a mask of the wrong shape).
  lbd and the viewer now leave out warnings in the current thread only.
- **Quick steps of a slider in Explore end where they should.** Two quick clicks on › sent two
  requests at once; when their answers came back in the other order, Explore (and the file's open
  session) stayed at the step before the last. Explore now sends one at a time, the newest wish
  next.
- **A file open elsewhere in the same program is no longer called damaged.** HDF5's "already open
  for read-only" now says the file is in use and to try again in a moment.
- **The top bar folds into ⋯ below 700 px** (was 600 px): with Linux's wider font (DejaVu Sans)
  Help ran past the window's edge at 600 px.
- **`lbd.plot` needs matplotlib 3.11 (and so Python 3.11).** It said matplotlib 3.8, but uses
  matplotlib 3.11's calls: with an older matplotlib most figures failed. The `[plot]` extra now
  asks for 3.11, and LBD Viewer for Python 3.11. Reading and writing files (`lbd` without
  `[plot]`) still works from Python 3.9.

**What the user found** (plan 28)

- **A log axis over less than a decade gets plain numbers.** A log axis with no power of ten in
  view (e.g. 6.99–7.01 GHz) was labelled "6.99 × 10⁰ 6.9925 × 10⁰ …", written over each other; it
  is now labelled as a linear axis would be, a few plain numbers ("6.99 7.00 7.01") with plain minor
  ticks between them, and the scale stays log. With a power of ten in view, the log ticks are as
  before. Also, where LBD chose the ticks, labels that would run into each other (long numbers on a
  narrow figure) are thinned to fewer ticks until they don't; typed ticks are never changed. In
  figures, Explore and exports alike.
- **Library: choose several folders, dates and labels, with Ctrl and Shift.** Every filter list
  (Folders, Dates, Project, Users, Tags) takes the same keys as the list of files: a click chooses
  one entry, Ctrl+click (⌘ on macOS) adds one or takes it away, Shift+click chooses the range from
  the last clicked to this one, Ctrl+Shift+click adds that range. The list marks every chosen entry,
  and the search box shows them as one part: `in:"A" OR in:"B"`, `tag:"a","b"`, a range of dates
  as `date:2026-03-03..2026-03-10` when it is one. Typed that way (also with `OR`), the lists mark
  them. A click on a tag now chooses that tag alone (Ctrl+click adds one, as before a plain click did).
- **Security: a style can no longer run a function when Python draws.** matplotlib's `figure.hooks`
  names functions pyplot calls when a figure is made, and `lp.plot` makes its figures with pyplot, so a
  data file's own style, a preset or a style file could run any importable function on the reader's
  computer. It is refused when set and dropped with a warning when read, as LBD's other settings that
  could run programs.
- **Library: every chosen column is always shown.** Changing a column's width no longer hides
  other columns (the "+N" at the end of the titles is gone): dragging the line at a title's right
  edge moves the border with the next column, the columns share the list's width (a narrower window
  makes each narrower in proportion), and a column gets no narrower than its title's first letter.
  Double-click the line: the column as wide as its title. The line is shown at every title's edge,
  so a narrow column's border can be found.
- **Docs: drawing from code is Python only, said where you start copying.** Each gallery page, the
  examples index, the Quick start's drawing step and Plotting from your code open with a note:
  drawing from code is `lbd.plot` (Python); from another language, save the data in an `.lbd` file
  and open it in LBD Viewer, which draws the same figure.
- **Mock data: each broken file is its own measurement.** The files of `Broken/format/` (and the
  cross-language tests' broken files they are made from) each have an id of their own, so the
  Library no longer shows them as copies of one measurement that differ; the case about the id
  keeps its broken one. Copies stay where a case tests copies.
- **Developers: `dev_viewer.py` has the mock data's presets.** It starts the viewer with the mock
  data's own `_config` as its settings folder (`LBD_CONFIG_DIR`), so the presets the S-files name
  (`lab`, `talk`, `group`) are on the Styles page; for a folder you name, its `_config` when it has one.
- **Figure page: choose which curves of a series are drawn** (F-1515). Under **One curve per**, a
  **Curves shown** list (as Explore's) ticks the curves drawn; a matrix drawn as Curves lists its
  entries by name (I·I, I·Q …, also in Explore's list, which showed their positions). The choice is
  the new plot setting `select` (`{"cov[1·2]": [0, 3]}`), kept by **Save view** and drawn the same
  by `lp.plot`. Before, the Figure page always drew every curve of the series.
- **Scatter: a slider step keeps Colour by.** On a new scatter plot (such as I/Q plane of single
  shots), a step of a slider dropped the colours and put every point in; now it changes only the
  slider, in Explore, on the Figure page and in `lp.plot` (an `index` of the starting choice's
  sliders keeps that choice).
- **Explore: Max, Min and Peak search by the cursors' shape.** On a map, one vertical line searches
  its column, one horizontal line its row, one crosshair both (the best of the two); two vertical
  or horizontal lines the band between them, two crosshairs their rectangle; no cursor what is in
  view. On curves as before: cursor 1's trace, between two cursors on x. The line under the
  buttons says where they search, and Peak's median is that of what is searched.
- **Explore: Max · Min · Peak at the top of the Cursors panel**, right below the cursor type
  buttons and before the cursors' numbers, with the line saying where they search.
- **Explore: drag in a map's cuts to move a cursor along one direction.** In the cut above the map
  the cursor nearest the mouse moves across only, in the cut beside it up and down only; a click
  there moves it there. A vertical line moves only in the cut above, a horizontal one only in the
  cut beside; the pointer shows ↔ or ↕ where a drag would move a cursor, and Move both cursors
  together applies. Scatter's side histograms don't move cursors.
- **Library: copies that differ are readable at any number.** "Copies of one measurement that
  differ" lists one row per copy instead of a column per copy: its place on one line (the folder
  shortened in the middle, the whole path on hover), then only what differs from this file; every
  copy is listed (the list scrolls), with **Show it** on each.
- **Library: a file clicked while the missing files are shown is shown.** The list of labels whose
  file can't be found no longer stays on the right until **Close**: a click on a file (or the arrow
  keys) shows that file, as always.
- **Library: what wrote a file is with its other facts.** The fold **File (written by, format)**
  moved from under METADATA, where it looked like one more metadata group, to the file's facts
  (Created, Size, Id) beside the preview; METADATA holds only the file's metadata.
- **Library: the grey file name after a title can be turned off.** Right-click the column titles
  (or Shift+F10 on one) → **File name after the title**. On at first; kept like the columns, the
  same in every browser tab.
- **Library: a wider search box that shows all its text.** **List / Pictures** (with the pictures'
  sort buttons and **⋯**) moved to the right end of the line below the search ("N files"), so the
  box takes the whole search row. While the box has the focus, a search longer than one line wraps
  and the box grows downward over the list (its top and width stay; the list doesn't move); a click
  elsewhere puts it back on one line, ending in "…". Enter makes no new line; the suggestions and
  the note about a mistake open under the grown box.
- **Viewer: each page gets only its own file's warnings.** Two pages (or tabs) opening files at the
  same time could get each other's warnings, because the viewer gathered them in Python's warnings
  store, which every thread shares. Each request now gathers its own (lbd gives a warning to the
  request that read the file), and the Figure page's picture and its list of plot types say the
  warnings of reading the file, which they used to lose.
- **Library and Explore: what LBD's reader says about a file is shown.** A value whose numbers lie
  outside its categories, or a measured mask of the wrong shape, used to be said only when that
  value was drawn; the file's box in the Library and Explore's note now say it, in the reader's
  words, as soon as the file is shown.
- **Library and Explore: a measurement with nothing measured yet says so.** A `.writing` file
  whose measurement wrote no point used to be listed as "being written"; it now says "nothing was
  measured yet", as LBD's reader does, and once no measurement on this computer writes it, that
  there is nothing to recover and the file can be deleted.
- **Library: a rescue file is listed, and Recover… offers it back.** A save that fails because its
  data can't make a valid file keeps everything in `name.lbd.rescue`; the Library didn't list it,
  and its summary said "not an LBD file". It is now listed with a note (a save that failed: this
  is the data that couldn't be saved), what went wrong and what it holds, and **Recover…** makes
  it `name.lbd` again when its data can make a valid file (beside an existing `name.lbd`, both
  are kept: `name (rescued).lbd`). Nothing is deleted: the rescue file goes to the Recycle Bin
  once the new file reads back.
- **File tabs: a thin scroll bar that leaves the tabs their height.** When more files are open
  than fit, the strip of tabs on the Explore and Figure pages shows a thin scroll bar in a row it
  always keeps under the tabs, so the tabs no longer get lower; the mouse wheel over the tabs
  scrolls them sideways.
- **100 % on a screen not calibrated no longer changes with the browser's zoom.** The first time
  the viewer sees a screen without a calibration, it keeps about 96 pixels per inch at that
  moment's zoom and display scaling, so "100% (approximate)" on the Figure page and the Styles
  page's Real size behave as "100% (print size)" does, only less accurately. A calibration
  replaces it; Settings → Display says *Not calibrated: about 96 dpi*, and its **Reset** keeps it
  again at the zoom of that moment.
- **One name for a file on both pages' tabs: a setting, Title by default.** The Figure page's tabs
  showed file names and Explore's titles; now both follow **⚙ Settings → Display → Tab names**:
  *Title* (the file name in the tooltip, and beside the title when two open files have the same
  one) or *File name* (the title in the tooltip). A file without a title shows its file name.

**Settings: matplotlib's own** (plan 28a)

- **No longer read: views, styles and presets of an older LBD.** A saved view without
  `"lbd_view": 2` (`x_scale`, `limits`, `curves`, `annotations`, `options` …) and a style without
  `"lbd_style": 4` (`figure.width_mm`, `font.size_pt` …) were made by LBD 2.0 or before: they are
  not read and not converted. A file with an older saved view draws as one without a saved view, a
  file with an older saved style draws with the preset it names (or the default), and each says so
  in words: once when the file is read (`lbd.load`, `lbd.info`; MATLAB and Julia too: one note each
  for the view, the own style changes and the complete style, saying which preset draws instead;
  `lp.plot` doesn't say it again), in the Figure page's File contents and under the picture. The older part
  stays in the file until a new view or style replaces it whole. A style file of an older LBD is
  refused in words when it is loaded, imported, previewed or drawn with; presets of an older LBD
  are listed apart, as "older LBD, not used", to delete or make again
  (`PresetStore.older_names()`, `is_older()`). Make such views and styles again in this LBD.
- **A style holds matplotlib's own settings (style version 4).** A setting matplotlib has is stored
  as matplotlib's, by its name and in its value: `rcparams` (`"font.size": 9`,
  `"figure.figsize": [3.35, 2.52]`, `"xtick.direction": "in"` …: nearly every rcParam works), and
  `kwargs`, the arguments of the calls LBD makes (`kwargs.scatter.s`, `kwargs.colorbar.pad`,
  `kwargs.legend.ncols`, `kwargs.view_init.elev` …). LBD's own choices are in `lbd` (when the
  legend shows, the unit format, automatic prefixes, whether there is a colour bar, bar groups,
  the colour maps LBD picks from the data); `quantities` are as before. The built-in style is the
  same journal figure as before, written this way. Every style a program sets (`d.style`,
  `d.style_base`, `lbd.set_plot`, presets, style files) is stamped `"lbd_style": 4`.
- **Every rcParam is classified, with upper bounds.** A style may set it; or it is refused with
  its reason (settings that could run programs or name files, the program's own settings, global
  or computer-dependent ones, the layout and export LBD controls); or LBD sets it for every
  figure. Font sizes 3–60 pt, the figure 10–1000 mm a side, 50–2400 dpi, at most 10 minor ticks
  between major ones, dash lengths and counts are bounded. `axes.prop_cycle` is read by LBD before
  matplotlib (only `cycler(...)` / `concat(...)` of written-out lists, at most 100 entries): a
  text such as `cycler('color', ['k']) * 100000000` no longer stops the viewer.
- **Every setting a style may set has help:** matplotlib's own words from its `matplotlibrc`
  template, and LBD's words for the ones it has none for (`font.size`, `legend.loc`, the box plot
  settings …), in the forms and on the new docs page *matplotlib's settings*.
- **Figures draw from matplotlib's own defaults.** A `matplotlibrc` on the computer or a
  `plt.style.use` earlier in the session no longer changes `lp.plot`, `lp.use` or an export.
- **The legend:** a place inside the plot is the rcParam `legend.loc`; beside the plot it is
  matplotlib's figure legend, `kwargs.legend.loc` `"outside right upper"` or `"outside upper
  center"` (`null` puts it back inside, over a style that puts it beside the plot); a position is
  `kwargs.legend.bbox_to_anchor` with `legend.borderaxespad` 0.
- **A saved view holds matplotlib's own settings too (`"lbd_view": 2`).** Besides LBD's data
  choices (`kind`, `values`, `x`, `series`, `index`, `complex`, `right`, `select` …): `axes`
  (matplotlib's Axes properties: `title`, `xlabel`, `xlim`, `xticks`, `xticklabels`, `xscale`,
  `aspect`, `facecolor` …), `right_axes`, `mappable` (`clim`, `norm`, `cmap`, `alpha`), `kwargs`
  (the colour bar's arguments and label, `view_init`, `set_box_aspect`), `lines` (each curve's
  look, as `curves` was) and `calls` (matplotlib calls, as `annotations` were; the marks are gone).
  Each plot type's own choices are in `lbd.<type>` (`lbd.matrix.numbers` …). Show points is the
  style's `lines.marker`, the grid its `axes.grid`, equal axes `axes.aspect: "equal"` with
  `axes.adjustable: "datalim"`. A call that does a setting's job is refused, naming the setting
  (also on the right-hand axis). Every view a program sets is stamped `"lbd_view": 2`;
  `spec/LBD-v1.md` §1.5 says all this for every language.
- **Figures draw the file's numbers; the unit prefix is on the tick labels.** A frequency axis
  draws Hz and writes "7.00" under "Frequency (GHz)", by matplotlib's own formatter classes (the
  offset text, `ticklabel_format` and `axes.formatter.*` work as on any axis). Limits, ticks and a
  call's positions are the file's numbers (`axes.xlim: [6.99e9, 7.01e9]`, `axvline(7e9)`), so they
  stay on the same data whatever prefix a style or the data gives: the notes that calls may move
  with the prefix, the calls left out for another prefix and the refused restyles are gone. An
  axis whose formatter a call replaces shows its label with the stored unit (Hz). Every plot type
  does this: scatter (its colours too), bars (and their right axis), 3D bars' heights, matrices
  and bar charts with numeric rows, columns or groups ("4.5" under "Frequency (GHz)", or a
  quantity's fixed prefix, not "4.5e+09"), maps of variable sweeps and histograms.
- **A typed axis label is the whole label;** an empty one is automatic ("Frequency (GHz)"). Typed
  ticks may widen the range when no limits are set, as matplotlib's do; typed limits win, and
  ticks outside them are noted with the range in the unit shown.
- **What a plot type sets itself is refused, naming it.** A matrix's aspect, limits and ticks, 3D
  bars' cell limits, ticks and box, a bar chart's group places and names (`axes.xlim`,
  `axes.xticks` …): "axes.xlim is set by LBD for Matrix: …"; from a file's saved view they are
  left out with a note. A style's colour bar place a matrix can't use (`kwargs.colorbar.shrink` …)
  and a style's legend place on bars are said, not dropped without a word; `lbd.heatmap.cells` on
  a map on a grid is refused (it is for maps of variable sweeps); a scatter plot's own choices are
  checked. The view's `mappable` now colours a scatter plot and a map of a variable sweep too;
  given where the points aren't coloured by numbers, a note says so.
- **Bars stand in the middle of their slot,** under their error bars and numbers (they sat a
  little to the left). The bars' legend is made after the calls, so a labelled line joins it; it
  takes the style's legend settings but its place (above the bars). A bar chart's right axis takes
  the view's `right_axes` label and ticks, as curves' does (its range and scale follow the left
  axis, so they are refused, naming it).
- **3D bars:** a view's calls may use Axes3D's own methods (`text2D`); `kwargs.set_box_aspect.aspect`
  replaces LBD's box; `kwargs.colorbar.ticks` is used for the phase colours too; 3D bars of Re and
  Im take the view's `axes` on both panels. A scatter plot's side histograms come after the view's
  limits, and keep equal axes equal.
- **LBD Viewer's Styles page and "All style settings…".** "Common" comes first, in LBD's words and
  units (Width and Height in mm, Font, Ticks for both axes, the legend's place, Point size as a
  diameter, Colours …), each saying which matplotlib setting it stores; then every rcParam of
  matplotlib by group, with matplotlib's default, LBD's built-in value and its help (refused ones
  show "not allowed" or "set by LBD" with the reason, never an input); then the arguments of LBD's
  calls (`kwargs`, added by name), LBD's own choices and fixed scales. Form and JSON edit the same
  stored settings; a value a field can't show is shown as "set in JSON: …" and kept until the
  field is changed. The JSON window suggests rcParams, calls and their arguments, and marks a
  problem at matplotlib's name (`"font.size"`).
- **LBD Viewer's Figure page edits the new view and style.** Each field writes one stored setting:
  Title and the labels `axes.title`, `axes.xlabel` … (empty: automatic; a typed label is whole,
  and the page says which unit the axis shows now), Limits and Ticks the file's numbers typed in
  the units shown (`axes.xlim`, `axes.xticks`, `right_axes.ylim`, `mappable.clim`,
  `kwargs.colorbar.ticks`), Log x `axes.xscale`, Equal axes `axes.aspect` with `axes.adjustable`,
  the 3D angle `kwargs.view_init`, Curves `lines`, a plot type's own choices `lbd.<type>`. Grid and
  Show points are the file's style (`axes.grid`, `lines.marker`). The Style section has the Styles
  page's Common fields; dragging the legend sets `kwargs.legend.bbox_to_anchor` with
  `legend.borderaxespad` 0 (Clear in the Legend row takes both back). Annotations are matplotlib
  calls: the Add buttons (│ line, ─ line, ▭ band, ▬ band, T text, → arrow, (a) letter) write
  `axvline`, `axhline`, `axvspan`, `axhspan` and `annotate` calls with their look (the frame's
  colour as the style has it), ✎ changes their positions in the units shown and their common
  arguments, every other argument stays. **View as JSON…** shows the whole view; the controls and
  the JSON edit the same settings. Another plot type, horizontal axis or complex mode leaves out
  the saved settings made for the old one by the same paths as `lbd.plot`.
- **LBD Viewer reads and saves the new style and view.** Pictures, exports and Save view take the
  new keys; a view's calls are checked as calls (with their paths for the JSON editor). Styles can
  be read from a matplotlib `.mplstyle` file (the lines LBD can't use are listed by name) and
  exported as one. Updating files to a preset no longer checks whether their calls would move
  (they are in the file's numbers).
- **The Styles page's Import… takes a matplotlib `.mplstyle` file too:** its settings become the
  new preset's `rcparams`, and each line LBD can't use is said in a message naming its setting,
  its line and why.
- **The forms mark what a plot type sets itself:** on the Figure page a field the plot type shown
  sets itself (a matrix's limits and ticks and its grid, the bars' legend place …) reads "set by
  LBD for Matrix: …" with no input; on the Styles page such a field keeps its input and says which
  plot types set it. The style catalogue (`/api/style-catalogue`) lists them under `kinds`.
- **Save view asks before it replaces what an older LBD saved in the file** (its saved view, its
  own style changes, the style saved in it whole), naming them, and says afterwards what it
  replaced; the file's summary lists them (`older_parts`). The viewer's notes on them say what to
  do in the viewer's words (Save view), not Python's (`d.style`).
- **Explore draws the file's numbers too,** with the unit prefix on the tick labels: cursors, Max /
  Min / Peak, cuts, the contrast histogram, Calculate and Save as CSV all work in the file's own
  numbers, so a read-out is the stored number exactly and a new prefix (V → mV, after an operation
  or another value) never moves the view or the cursors. Panels follow each other's zoom when
  their quantities and stored units match, whatever prefix each shows. A second unit's right-hand
  axis gets its own prefix. Typed limits and the colour range are still typed in the units the
  axes show.
- **Explore's plots are views of the new format:** each plot type's own choices in `lbd.<kind>`,
  Equal axes as `axes.aspect` "equal" with `axes.adjustable` "datalim", Grid and Show points as
  matplotlib's `axes.grid` and `lines.marker` over Explore's style (Settings → Explore → New plots
  start with sets the ones under them). Open in Figure hands over the view's own paths:
  `axes.xscale`, `axes.xlim` / `ylim`, `mappable.clim`, `kwargs.view_init` with
  `kwargs.set_box_aspect.zoom`, `lbd.matrix.range`, `axes.aspect`. An Explore view remembered by an
  older LBD starts afresh, with a note.
- **The examples and the gallery use matplotlib's own settings,** in every language: the legend's
  place as `rcparams["legend.loc"]`, typed axis labels and titles as `axes`, the marks as `calls`
  placed in the file's numbers (Hz, V), figure sizes as `figsize` in inches. The task "Mark points,
  lines and regions" now says "(matplotlib calls)".
- **Python:** `lp.subplots(figsize=(w, h))` in inches, as matplotlib (no more `width_mm` /
  `height_mm`); `lp.prefix` and `lp.axis_label` have no `axis=` (one setting for both axes);
  `lp.apply` sets an existing figure's look from the style's rcParams; `Style.rc(key)`,
  `Style.kw(call)`, `Style.colors`, `Style.size_mm`; `lp.OlderStyleError`; `.mplstyle` both ways:
  `Style.to_mplstyle()` writes the `rcparams`, `lbd.plot.style.from_mplstyle` reads a file's
  settings into a style, listing the lines it can't use.
- **Every language module writes the new versions.** A saved view or style set from any
  programming language (the view, the file's own style changes, the complete style of a style
  file) is stamped `"lbd_view": 2` / `"lbd_style": 4`, so LBD Viewer and `lbd.plot` read it. In
  every module a file's older view, own style changes or complete style is empty, a flag says so
  (Python `d.plot_older`, `d.style_older`, `d.style_base_older`; the same names in each module's
  own spelling), and a save writes it back unchanged until a new one replaces it. A style file of
  an older LBD is refused when it is set. The complete style a module saves from a style file is
  Python's exactly, each quantity with all its settings.
- **Docs:** Plot settings and Style settings rewritten for the new view and style (each plot
  type's own choices, what each type sets itself, the one home of each setting, the order LBD
  applies a view); a new page *matplotlib's settings* lists every rcParam with its help,
  matplotlib's default and LBD's built-in value, or why a style can't set it; Fixed scales and
  unit prefixes explains the file's numbers, the prefix on the tick labels and the ticks LBD
  chooses. Old addresses of moved sections are sent on.
- **Mock data and the oracles on the new view and style:** the looks, S1–S19 (S19: what an older
  LBD saved, never read), a preset of an older LBD (`older-look`) on the Styles page, and the
  oracles' files (R18: a view and styles as LBD 2 wrote them); the examples are made over an older
  view.
- **Close numbers on a matrix's or 3D bars' axis read apart:** 6.9905 and 6.9910 GHz show as
  "6.9905" and "6.991" (they both showed "6.991"); each place gets as many digits as it takes.
- **`right_axes.ylim` and `right_axes.yticks` no longer widen the horizontal range** (they added
  margins on x); a right-axis setting changes only the right axis.
- **An unknown colour map in `rcparams["image.cmap"]` is refused when the style is checked**
  (saving a preset, importing, the Styles page's check), naming the setting and suggesting close
  names; before, the style was accepted and every map drawn with it failed.
- **An `lp.plot` figure saved twice gives the same picture twice** (`lp.save` or `fig.savefig`,
  in one format or after another, after a look on screen too): each save lays the figure out from
  where `lp.plot` left it, so every save is the viewer's export. Before, the layout started from the
  last drawing and a second save could differ (bars, 3D bars, dragged legends).
- **The legend's two places:** one style giving both a place inside (`legend.loc`) and one beside
  the plot (`kwargs.legend.loc` other than `null`) is refused, naming both (the place inside was
  dropped without a word). Over another style, the upper one's place wins: a `legend.loc` over a
  preset that puts the legend beside the plot brings it back inside.
- **3D bars' heights take `image.cmap`,** like every other colour map of values: `lbd.bars3d.cmap`
  (a second home for it in earlier 2.1 test builds) is gone and refused as an unknown setting;
  `lbd.bars3d.phase_cmap` stays.
- A view's call or colour-bar argument refused for `url`, `gid` and the like now says "a view
  can't hold it" (it said "a style").
- **Widths, lengths and distances have bounds too:** line widths 0 to 50 pt, marker sizes and
  tick lengths 0 to 100 pt, label and tick distances −100 to 100 pt, the legend's spacings −20 to
  20 font sizes (a line width of 1e6 drew a black picture). The forms show the ranges.
- A matplotlib without its `matplotlibrc` template (where the settings' help comes from) is said
  once, with what to do; the forms then show LBD's own help, or that there is none and why (the
  help was lost without a word).

**Mock data** (plan 27)

- **Mock data: `Broken/format/` and `Broken/saved-views/`.** `make_mock_data.py` now writes every
  broken-file case of the cross-language tests (one file each, named in words, such as "a newer
  major version.lbd") and every file of the check-2 oracles, each with what LBD should do with it
  (refuse, warn or read, with the words): in the folder's `README.txt`, and inside every file LBD
  can read (its title, description and metadata `mock`). `--healthy` leaves them out.
- **Mock data: a test of `Broken/format/` and `Broken/saved-views/`** (`test_mock_broken.py`):
  every case has its file and row, the names are distinct and in words, the READMEs list every
  file, each file reads and draws as its row says, and `--broken-only` writes only `Broken/`.
- **Mock data: `Broken/while-measuring/` and `Broken/limits/`.** Every state a measurement, a save
  or a change in place can leave a file in, made by killing LBD's own writer in a child process: a
  measurement that stopped, one killed while finishing, a file killed while changed in place (Repair),
  a failed save's rescue file, a save that kept both as `name (2).lbd`, a read-only file, another
  computer's measurement whose heartbeat went silent, an empty one, a variable sweep stopped
  mid-row. And files at LBD's limits: an older writer's metadata entry over 64 KB, one just under,
  a recovered file with `recovered_by`, a fully valid format 3.0 file, and what a save left out in
  `/extra/not_saved`. Each folder's `README.txt` says what each file tests and what LBD should do.
- **Mock data: every combination of a saved view's style name, base and own changes.** `Styles/`
  holds the files S1–S18, at least two per name: up to date, a preset changed since (three versions
  of `lab`), the same base under another name, own changes on an old base, a deleted or renamed
  preset, a style file, a base without a name, a name without a base, and a base with newer keys, a
  bad value or no valid JSON. The presets they name (`lab`, `talk`, `group` renamed from `lab-2025`)
  go into the mock data's own config folder, so with `LBD_CONFIG_DIR` pointed at it the Styles
  page's **Files using it…** and **Update files saved with it** show them. `--healthy` leaves out
  the four that warn.
- **Mock data: looks on the files it has.** About 40 files of the mock Library, Panels and Examples
  get a saved view, a style and annotations, written with `lbd.set_plot` as a script would: every
  plot type (with complex views, a right-hand axis, log axes, slices and a value as the horizontal
  axis), styles set each of the three ways the Figure page offers, and marks and matplotlib calls.
  Each file says in its metadata `mock.style` and `mock.view` what look it should show and how it
  was made (`viewer/tests/mock_looks.py`).
- **Mock data: `MOCK-INDEX.md` and a test that opens every special file.** The mock data's top
  folder lists every special file in one table per kind: its path, case, what it tests and what LBD
  should do, with the message's words, and for a file with a look its style and saved view. A test
  makes the mock data and opens each of these files in the viewer (summary, Library, Explore, Figure
  page) to check that LBD reads, warns, refuses, or offers Repair or Recover as listed, and that
  the files cover every plot type, the three ways to set a style, S1–S18 and each `Broken/` folder.
- **Mock data docs: failed and odd files, looks and styles, what a file tests.** The developer page
  on mock data describes `Broken/`'s four folders and their sources, the looks and the S1–S18
  style combinations with their presets in `_config/`, how each file says what it tests (title,
  description, metadata `mock`, READMEs, `MOCK-INDEX.md`), and `--broken-only` and `--config`.

**Docs** (plan 25)

- **Docs: what a second beginner's test found.** The task examples and the Glossary rank below the
  page that explains a task; *Install a language module* is named apart from the viewer's page; the
  Quick start says it is the tour; Concepts' examples match the Quick start; the 64 KB metadata rule
  says from which LBD it refuses early.
- **Docs: every part merged; the docs check fails on what isn't documented.** Every style field,
  plot setting, public function of each language, `lbd-view` flag, setting, `LBD_*` variable and HTTP
  route is named on a page (test-only variables and an internal MATLAB method are on its allow-list,
  each with its reason); the old pages that moved are gone, their addresses sent on.
- **Docs: a new order, by what you do.** Getting started holds About these docs, First start, LBD
  for a lab, a Glossary, What's new and Troubleshooting; the viewer pages follow the viewer (Library,
  Explore, Figure, Styles, Settings) under the names it shows; one **Your programs** part for every
  language; developer and reference pages rank lower in the search. Old addresses (bookmarks, the
  viewer's **?** buttons) still open the right section. Every page says which LBD it describes.
- **Docs: a permanent check** (`scripts/check_docs.py`, test suite `docs-check`): what the code has
  (style settings, plot settings, each language's functions, command-line flags, settings, HTTP
  routes) must be on a docs page, every Help address the viewer opens must exist, bold names must be
  names the UI shows, and guide and example pages have a tab for every language.
- **Docs: a shorter start page** says what LBD is and who it is for, gives the path for a newcomer
  with the time each step takes (How LBD works, Install, First start, Quick start), and one row
  per kind of reader; *How LBD works* no longer repeats it.
- **Docs: About these docs and a Glossary** (Getting started): where everything is, what bold
  words mean, how to search, which version the docs describe and how to report a problem; the
  words of LBD, A–Z, one line each with the page that explains it.
- **Docs: Install in four pages**: *Install* (the viewer on each system), *Language modules*,
  *First start* (its five questions under the names the viewer shows, with a picture) and
  *Updates and older versions*. Links to the old sections, and the Language modules page's **?**,
  open the new pages.
- **Docs: the Quick start follows the viewer step by step**, with the time each step takes: the file
  opens in Explore (a new picture), **Open in Figure** and the window it shows, a new step *Find it
  in the Library* (a tag), and a short step on presets. Its example is a general signal over voltage
  and frequency, and it ends with one row per kind of reader.
- **Docs: LBD for a lab and What's new** (Getting started): installing for several users, one
  version everywhere, shared data and shared styles, where settings live; and each release in a
  few lines of what you notice, with a link to the full Changelog.
- **Docs: fixes from the beginner re-test**: the Quick start takes 25 minutes everywhere (its
  steps add up to it) and says which folder its file goes into; data on a NAS or network drive is
  answered in one place (*LBD for a lab*); Install says which of its two routes is for whom and
  that an install for all users isn't offered; the start page links Writing while measuring and
  the Glossary; Language modules explains a development build's wheel name.
- **Docs: the developer pages** say in their first line that they are for working on LBD itself.
  New: **Oracles and random runs** (out of Testing), the environment variables of the install
  scripts and the tests, the docs check, a What's
  new step in Releases, and the docs' writing rules (bold only for names the UI shows).
- **Docs: the HTTP API is one page per area** (App, settings and styles; Folders, files and
  figures; the Library; Pages; Explore) under a short page of the rules they share, and names
  every route and request field the viewer has (`POST /api/library/missing`, `GET /`, `/docs`,
  the settings groups, `whole`, `style_complete`, `preset_version`, `draft`, `angle`, the cursor
  options).
- **Docs: The window, Settings and Command line.** The viewer's start page is *The window*, with
  one table of every key; a new *Settings* page names every setting as the dialog does, section by
  section (Measurements, Data files go to, What the Files sidebar can list … included), with where
  the viewer keeps its files; *Command line* names `--stop`.
- **Docs: the Library in four pages.** *Library* (with *Add a folder*, *Remove a folder* and
  *Rename or delete a file*), *Labels*, *Previews*, and *Copies and missing files*; the menu
  entries as the viewer names them (**Give this file an identity…**, **Update N previews**).
- **Docs: Explore in five pages.** *Explore* (the window, moving around, panels and Sync,
  scales, large data, what is remembered, files that change), *Plot types*, *Reading values*,
  *Operations and equations* and *Getting data out*; examples in general words; **Show row as
  curve** as the map's menu says it.
- **Docs: Figure** (the page's new title) has a heading per control section as the UI names
  them, and its own for **Legend**, **The View line** (what **Look:** means) and **File
  contents** (with a picture of it); *Saving views and exporting* says what it is for, and that the system's Save dialog
  can open behind the browser.
- **Docs: The Files sidebar and Tabs and browser tabs** take the place of *Folders and files* and
  *Images and style files*: the sidebar's lists, the folder tree, images and style files on one
  page; the tab menu as the viewer builds it, moving tabs between pages and files that change on
  the other.
- **Docs: Styles** (the page's new title) is in headings by task: make a preset, edit it, make it
  the default, fixed scales, update files saved with it, import and export a style file.
- **Docs: Troubleshooting for all of LBD**, at the end of Getting started, grouped by where you
  are (installing, the viewer, files, figures, your programs), with new rows for a module your
  program can't find (Python, MATLAB, Julia), a Python too old, and a file being measured that
  opens only in Explore.
- **Docs: the viewer pages are easier to find in the search** (headings for *Print size*, *Log
  axes*, *Repair*, moving tabs to another page), and bold marks only names the viewer shows.
- **Docs: an old address of a page that was split opens the right section** (Folders and files,
  Images and style files): its sections are sent to the page they moved to, not to the top of one.
- **Docs: one place for each viewer task** (the beginner re-test): saving a cut as `.lbd` in
  three steps on *Reading values*; watching a measurement grow on *Explore*; seeing a figure at
  its printed size on *Figure*; what can delay labels reaching the data file; Explore and Library
  start with what you do, their reference parts (window sizes, how new files are noticed) last.
- **Docs: examples in every language.** Eight task examples (save and read, write while measuring
  and recover, a variable sweep, part of a large file, change a file, categories, data points, a
  table of many files), each with a tab per language and what it prints. The curves, heat map,
  scatter and box figures have MATLAB and Julia tabs that write the same file with its saved view;
  a new Style gallery shows one dataset in six styles. The gallery's pictures are made again, and
  `make_gallery.py --check` now fails on a stale picture.
- **Docs: Styles and figures.** How styles work says how to move files to another preset; Plot
  settings lists the Histogram and each plot type's options in a table of its own, with its
  annotation rules under headings; Style examples moved into the Style gallery (its old address
  still opens).
- **Docs: one guide for your programs, with a tab per language.** *Save and read a file*, *Change
  a file*, *Labels in the file*, *Data types* and *Recipes* replace the Python files page: every
  example has a Python, a MATLAB and a Julia tab, and choosing a language once shows it on every
  page. Concepts is the one place for the id and the metadata rules (refused when set, 64 KB per
  entry); Writing while measuring for the Writer's refusals, `mode="w"`, the finish, Recover and
  Repair. The examples use general names (a signal over voltage and frequency).
- **Docs: a complete MATLAB reference**, one heading per function: `lbd.Writer` (`start`,
  `write`, `flush`, `close`, `abort`, its options and properties), `lbd.OnDisk`, `lbd.open`,
  `lbd.recover`, `lbd.writingStatus`, the label functions, `check`, `coords`, `rows`, `toDense`,
  and every error and warning identifier. It replaces the MATLAB page, whose guide parts are in
  the tabbed guide.
- **Docs: a complete Julia reference**, one heading per function: `LBD.Writer` (`start!`,
  `write!`, `flush`, `close`, `abort!`, the do-block), `LBD.OnDisk`, `LBD.open`, `LBD.check`,
  `Group`, `add_group!`, `new_id!`, `coords`, `rows`, `to_dense`, `Labels`, `add_tags!`,
  `set_style!`, `file_version` and `changed_since`. It replaces the Julia page.
- **Docs: *Which function do I need?* for every language**: one row per task, a column per
  language, each linking its Reference entry (the `lbd.plot` rows stay, as Python only). The
  Python reference lists its constants (`FORMAT_VERSION`, `KINDS`, `COMPLEX_MODES`, …), `Meta`,
  `Group`, `SaveReport` and `lbd.plot`'s `Column` and `Group`; *Plotting from your code
  (Python)* moves under Styles and figures. Each `language.toml` names its docs pages
  (`[docs] pages`), which the docs check reads.
- **Docs: after the beginner re-test.** The old MATLAB and Julia page addresses open *Save and
  read a file* (their function sections still open the Reference); Concepts says values can be
  complex and puts names, units and metadata before axis groups; Writing while measuring and
  Large files put the tasks first (the heartbeat at the end, table headers filled); the HTTP API
  says `save-cut`'s `index` is `{axis: position}` and names the plot kinds.

**Explore fixes** (plan 26)

- **Save as CSV works when the horizontal axis is a value** (F-2201, found by the check-2 oracles):
  it failed with "IndexError: list index out of range. This is a bug".
- **A saved cut's name writes its number with the prefix the axes use** (F-1305): 5 THz, 2 fF and
  123 fHz instead of "5000 GHz", "2e-15 F" and "1.23e-13 Hz" (names knew only G to p).
- **Save trace as .lbd on one curve without a slider** proposes "… – a.lbd" (the value's name),
  not "… – .lbd", and titles the new file the same way (F-1306); **Save cut on a scatter** (only
  scripts can ask) is refused with a plain message instead of a 500 (F-1307).
- **Contrast's Auto leaves out exactly 0.5 % of the cells at each end, by count** (F-1504): with
  exactly 0.5 % outliers it kept the last one, and the main cloud got a quarter of the colours.
- **Bars after Normalize read a number without a unit** (F-1508), as curves and maps do; before,
  the stored unit ("s", "W") was written on it.
- **A matrix or 3D bars turned into Curves: the curve list opens** (F-1515): `/api/axis` answers
  for the curves' trace axis the plot makes from the matrix's two dimensions (`rho[1·2]`), with
  its entries' names; before, it answered 404 and the list failed.
- **Recover keeps the open tab's Explore view** (zoom, cursors, operations) as a finished
  measurement does (F-1207): the server says the recovered file is that measurement's end. A
  colour range kept when a file is opened again is dropped when the operations it was made for
  aren't kept (a plain map was one colour).
- **Settings → Explore → Kept: with "panels and layout" unticked, the other parts still come
  back** on the first panel (its values, log scales, colours …), while the panels start as for a
  new file (F-1507); before, everything started afresh. The docs say that a kept zoom needs the
  plot part kept too.
- **Leaving a Limits box without typing changes nothing** (F-1905): it set the rounded limits
  shown and turned Follow the data off.
- **Every reset to all of the data shows the data as it is shown** (plan 26 item 4, F-1500): with
  an operation or equation on, Equal axes on or off, another plot type and back, another value or
  a slider step (Follow the data on) showed the stored data's range, often an empty plot. A zoom
  remembered or copied (Duplicate panel) with operations on is checked against the data as shown.
- **A new `x =` or `y =` equation shows that axis whole** also with Follow the data off, and keeps
  the other axis's zoom (F-1505); before, the old numbers stayed and the plot was empty.
- **A change of only an axis's unit prefix converts the view after any change** (a slider step,
  another value, a complex mode; F-1503), not only after an operation; **cursors follow one rule**
  (F-1502): another quantity on an axis removes them, with the reason under the plot; only another
  prefix keeps them on the same data.
- **A refused picture is asked for once** (F-1506): a refusal (an operation on a large map shown
  from its summary, numbers near 1e300, a zoom on a log axis reaching 0) made the page ask again
  hundreds of times a second. Numbers too large to draw are said in the data's words, not as
  limits to type; a margin past ±1e300 is cut.
- **Explore opens a file whose saved view has a slider at −1** (F-1002): a negative position
  counts from the end, as on the Figure page and in `lp.plot` (−1 is the last point); it was
  refused ("outside the axis").
- **A click on an Explore plot places a cursor at a display scaling or browser zoom of 125 %**
  (F-1204): the plot area is then fractional in CSS pixels, and the cursor request was refused
  with no message. A cursor that can't be placed now says why under the plot.
- **Explore's colour-range histogram follows Processing** (F-1205, F-1501): after an operation
  or equation it is counted again, so Contrast's **Full** and **Auto** use the numbers shown, not
  the stored ones.
- **A map's held colour range goes with an operation or equation** (F-1206): with Follow the data
  off (a zoom, a live map) a new operation kept the stored numbers' range, and the map was one
  flat colour; other numbers now get their own range, the view stays.
- **Save row / column / trace as CSV with operations on starts on "stored"** (F-1214): it started
  on "as shown", which a cut with operations on can't hold; the choice remembered is kept for
  next time.
- **The cursor's trace is marked in its own colour** (F-1216), thicker and on a halo; it was drawn
  near-black over its colour, looked like another trace, and hid the one under it on the dark
  theme.
- **After an FFT the new axis has its unit** (F-1509): "Time (µs)" from a frequency in Hz,
  "Frequency (MHz)" from a time in s, with the usual prefix; it read 0…5 with its "×1e−6" under
  the position text, which now sits at the plot's top right. Read-outs of other numbers without a
  unit follow the number rule (2.487562e−6, not 0.000002487562); whole numbers stay in full.
- **The difference of two level readings is in dB** (F-1218): "ΔPower = 2.761506 dB", not dBm
  (dBm, dBW, dBV, dBu … from one table, in every Δ the cursors show).
- **Two cursors on nearly the same number are told apart** (F-1514): 5 GHz ± 3 Hz read "5 GHz" at
  both; the numbers now get as many digits as show their difference (under the plot and in the
  Cursors tab).
- **Open in Figure's dialog says what the plot says** (F-1223, F-1512): the data as the axis
  names it ("|S21| (dB)", not "S21 (db)"), the operations by their names in Processing ("Subtract
  the mean", not "subtract mean"); **Equal axes** goes to the figure (it draws it), no longer listed
  among the looks not taken; the ⚠ line says "operations or equations not applied" when an
  equation is among them. **Enter** in the dialog presses Open in Figure (F-1217).
- **The plot's keys leave Ctrl, Alt and ⌘ to the browser** (F-1900): Ctrl + = zooms the page,
  Ctrl + P prints, Alt + ← goes back, also with the plot focused. **Tab leaves the plot** with two
  cursors (F-1901); **A** switches the active cursor, and a click on a cursor's mark makes it
  active at once. **Shift + M / N / P** put cursor 2 on the max, min, peak (F-1217: no key gave
  cursor 2). **Shift + F10** or the **Menu** key opens the plot's menu at cursor 1, with Save row /
  column / trace as .lbd (F-1907). On 3D plots **?** opens the keys list and **Esc** lets go of
  the bar read (F-1908).
- **Explore on a short window or with six panels** (F-1510, F-1215, F-1813): a plot takes the room
  its panel has (it was at least 120 px and ran under the next panel); a panel too short for its
  cuts or side histograms leaves them out and says so (a map with cuts said "Opening…" for ever);
  below about 480 px for Explore's area the inspector's strip folds to its tab row, so the plots
  keep their room (a tab or ▴ opens it anyway); the **⇔ Limits** box and the **?** list are
  placed on the window, under their button, never cut by a short panel.
- **A file renamed or deleted outside LBD: Explore says it is gone** (F-1609, Explore part), with
  the Figure page's words, keeps showing it as it was and asks nothing of it until it is back;
  it showed "This plot can't be shown".
- **Settings → Explore → When the data changes no longer flips open panels** (F-1712): a panel
  takes Follow the data from the setting when it is made, as the setting says ("how a new panel
  starts"); open panels can draw again when **Size of points** changes (`setPointSize`, called by
  the page shell).
- **Duplicate panel is offered on a single panel too** (F-1513), in its ⋯ menu; the copy keeps a
  zoom made after an operation.
- **A panel the server refuses keeps the controls that fix it** (F-1516): the reason in view, its
  **Plot type** and **Values**; a change there opens the plot again. It showed only "This plot
  can't be shown here", also after opening the file again.
- **A cut of a value in V/cm is named "… V per cm.lbd"** (lane D's note to F-1306): the "/" a file
  name can't hold became "-", which read as a minus sign ("V-cm").

**Changes to how things behave** (read these when upgrading)

- **If your data is in a synced folder: use a sync tool that keeps both copies** (Synology Drive,
  OneDrive, Dropbox, Syncthing). A tool that keeps only the newest copy (a mirror script,
  `robocopy /MIR`, a mirror task) can drop another computer's change to a file, with no message;
  LBD writes labels into a data file by itself, about 2 s after a label edit. See *Several
  computers → Before you sync*.
- **Use the same LBD version on every computer**: an older version can drop what it doesn't know
  when it saves a file. Update every computer to this version.
- **One metadata entry holds at most 64 KB** (about 8 000 numbers; spec §1.4), the same in every
  language: a larger one is refused when it is set, before anything is written, with "metadata
  'big_array' is 800 KB; metadata holds at most 64 KB: store it as a value". Before, Julia wrote
  it, MATLAB refused it with HDF5's raw text, and Python's `Writer` failed at the first `write`.
  A file an older Julia wrote with such an entry is read whole, and a save keeps the entry as it
  was (Python's load → save dropped it, with a warning saying it was kept). What a save leaves
  out is kept whole in `/extra/not_saved` (it was cut to a short text, an array to its ends).

- **The legend shows automatic, on or off** (style `figure.axes.legend.show`, replacing `visible`):
  automatic is the rule so far (2 entries up to Max entries); **on** shows it also for one curve
  and above Max entries; **off** never. A style or file with the old `visible` draws the same:
  `true` reads as automatic, `false` as off (with a warning saying so, until the style is saved
  again). An LBD older than this one doesn't know `show` and ignores it, with a warning.
- **The legend at a chosen position** (style `figure.axes.legend.anchor`: across and up, as parts
  of the plot area): its Where corner sits at that point (with best: its upper-right corner), so
  it can go where no curve is. Because this is now a setting, the annotation calls
  `set_bbox_to_anchor` and `set_loc` on the legend are refused, naming it; in a saved view such an
  entry is left out with a warning.
- **The legend beside the plot**: the legend locations **outside right** and **outside top** put it
  right of or above everything (a right-hand axis, a colour bar, the title), so it covers no data;
  the plot area gets smaller, the figure keeps its size, on screen and in every export.
- **A Legend row in the Style section** (Figure): **Show** (automatic / on / off), **Where** and
  **Position** across / up, each saying where its value comes from; All style settings has the
  position as two number fields too.
- **Style numbers apply when you leave the field or press Enter** (Figure: Style section and All
  style settings; Styles page): typing 150 into DPI is one change and one Undo step, no longer
  three renders with two red errors on the way. A number outside the setting's range is marked
  at the field, which says the range, and isn't sent; Esc puts the value back.
- **Units written one way** (Figure: Style section): "Width (mm)", "Height (mm)", "Font size (pt)",
  "Line width (pt)", as in All style settings and on the Styles page.
- **A file being measured opens in Explore, never on the Figure page** (also a stopped or broken
  one, `name.lbd.writing`): every way into Figure shows it in Explore with a message, and **Open
  in Figure** waits, greyed out with the reason, until it has finished (or is recovered).
- **Figures draw the stored numbers; computed plots are Explore's** (`lbd.plot`, the Figure page,
  exports): histograms, a bar's statistic over All with its error bars, a matrix's row sums and the
  histograms beside a scatter plot are refused with what to do (compute it, e.g. with numpy, and
  draw it with `lp.quick` or matplotlib inside `lp.use(style)`); a saved view using one is drawn
  without it, with a warning, and keeps it for Explore, which still has them all. Their style
  settings (`figure.axes.histogram`, `figure.axes.scatter.sides_*`) are gone; the style format is
  version 3 (version 2 files are read as before).
- **A file carries its complete style**: saving a view (LBD Viewer's Save view,
  `d.set_style("thesis")`, `w.set_style(…)` while measuring) stores the style whole in the file
  (`/plot` `style_base`, beside `style_name`). The file then draws the same figure on every
  computer: where that preset is missing (no warning any more) or has other settings, and after
  LBD's built-in defaults change. Before, a file stored only the preset's name and was drawn with
  whatever that name meant on the computer. When the preset of that name here differs, `lp.plot`
  warns once per style and draws the file as saved (`style="thesis"` uses this computer's);
  `lp.style_differences(d)` lists the differences, `lp.restyle(paths, "thesis")` updates files on
  purpose. Files saved before keep working as before. MATLAB (`d.setStyle("thesis.lbd.json")`)
  and Julia (`set_style!(d, "thesis.lbd.json")`) save a style file's style whole the same way
  (also their Writers), and read it back (`StyleBase`, `d.style_base`).
- **Figures of curves with two units get a right-hand axis** (`lp.plot`, the Figure page, exports),
  as Explore draws them: the second unit's curves on a second matplotlib Axes with its own numbers
  and unit prefix, dashed, one legend for both sides. Before, one axis without a unit and a
  warning. A third unit is now an error (plot it in another figure) instead of that warning.
- **A new scatter plot starts the same everywhere**: `lp.plot(d, "scatter", …)` (and an export
  without a saved view) now starts as LBD Viewer's pages do: an axis with names for its points
  (e.g. the prepared state) gives the colours, the longest other axis goes in whole, the rest are
  sliders. Before, `lp.plot` drew every point in one colour. Saved scatter views draw as before;
  `color="none"` or `all=[...]` choose explicitly.
- **Styles are for figures; Explore has its own look**: Explore and the Library's previews draw
  with LBD's built-in style, never a preset, a style file or a file's own style (before, they used
  the file's preset). A paper figure's fonts, colours or fixed scales no longer change Explore;
  changing a preset no longer makes previews out of date. The first time a file opens in Explore it
  still starts from its saved view's data choices, now including `all`, Colour by and the log
  scales; never its looks.
- **Saved-view settings this LBD doesn't know are kept** (Python): a view saved by a newer LBD
  (e.g. with settings added later) is read with a warning, those settings are not used, and saving
  the file (`save`, saving in place, `lbd.set_plot`, LBD Viewer's Save view) writes them back
  unchanged, and so are `/plot` attributes it doesn't know. Before, they were dropped when the file was saved. Files from this version can carry
  new settings: update LBD on every computer that saves the same files.
- **MATLAB keeps a file's saved view exactly** when it saves it again: settings whose names aren't
  MATLAB names (`"S21.db"`, `"xtick.major.pad"`), one-item lists, settings this LBD doesn't know
  and other `/plot` attributes come back as they were; only what you changed in `d.Plot` /
  `d.Style` changes.
- **Julia keeps the order of a saved view's settings** (`d.plot` / `d.style` read from a file are
  `OrderedDict`s) and keeps `/plot` attributes it doesn't know when it saves.
- **MATLAB `toDense` takes `RelTol=` / `AbsTol=`**, the names MATLAB's own functions use; `RTol=` /
  `ATol=` give an error naming the new one.
- **Julia writes while measuring with `LBD.Writer(path; ...) do w … end`**, like `open(path) do f`;
  `lbd_writer` gives an error naming the new form.
- **File format 3.0: a data point is stored on its value.** A value whose data points are vectors
  or matrices (`add_value(..., shape=...)`) now says so in the file (`point_shape`,
  `point_elements`, and the new optional `point_labels`, e.g. `["row", "column"]`); only what was
  swept is an axis. Before, each dimension of a data point was an axis of its own (`bloch_dim1`,
  `role="point"`). Such a file is written as format 3.0, which LBD 2.0 can't open ("please
  update"); every other file keeps its lower version. Files written by LBD 2.0 are read as before.
- **`Axis.role` is gone** (Python): every axis in a dataset is swept. Plots name a data point's
  dimensions `bloch[1]`, `cov[1]`, `cov[2]` (files from LBD 2.0 keep `bloch_dim1` …, so their saved
  views still fit).
- **A data point offers the plot types that mean something for it**: a vector Curves, Bars and
  Scatter (new: one element against another, e.g. Bloch x against z, coloured by the sweep); a
  matrix Matrix, 3D bars and Curves (now one curve per entry, every one named, `I·I` …, instead of
  a row with the column on a slider); three or more dimensions none. The others are greyed with the
  reason, and `lp.plot` refuses them saying which are offered.
- **Categories: names for a value's numbers**: `add_value(..., categories=["ground", "excited"])`
  (MATLAB `Categories=`, Julia `categories=`): number 0 is ground, 1 excited. Plots name the ticks
  (curves' vertical axis, a map's colour bar), read-outs, CSV comments and Values & axes name the
  numbers. Format 1.4 / 2.2 (3.0 has them); an older reader shows the numbers.
- **Live updates read only the new rows** (Explore): a file being measured adds its new rows to the
  open panel instead of being opened and read anew (2.5 times faster at 6 million points; the
  picture is drawn as before). A summarised plot, operations, equations or a variable sweep still
  read it whole, paced.
- **Data too large to show says so** (Explore): a variable sweep drawn as curves with one step far
  longer than the others (a grid of every step × the longest, e.g. 30 GB for 2 million points)
  is refused before reading, suggesting a Map; it failed after half a minute. Running out of
  memory anywhere gives a message with what to do instead of "this is a bug".
- **Values & axes lists only swept axes** (viewer): a data point is described in a new **Data
  point** column ("vector of 3: x, y, z", "2 × 2 matrix: row I, Q × column I, Q"); sliders over a
  data point's dimension are named from `point_labels` ("Covariance column").

- **A file being measured shows all of its data as it grows** (Explore). With all the data shown,
  the view stayed where the first picture was, so new points arrived outside it; now it follows
  the data. A zoom you made still stays.
- **Follow the data** (Explore): a button in each panel's toolbar. On, a change of the data (an
  operation, a slider, other traces, new data) shows all of the new data; before, the view kept
  the old range and the new data could be outside it (*Std of the traces*, a Bars slider). Off,
  the view and a map's colour range stay as they are, to compare before and after: only another
  plot type, swapping the axes and a log / linear scale always show all of the data; any other
  change (another value or axis, a slider, an operation, an equation) keeps the view exactly, an
  axis's unit prefix changed by an operation (V → mV) converted. Zooming turns it off; Reset view
  and the key 0 show all of the data and leave it as it is; a double-click on Reset view turns it
  on. A double-click on the plot no longer resets the view (its first click places a cursor).
  Settings → Explore → **When the data changes** chooses how a panel starts.
- **Size of points** (Settings → Explore): Show points' dots are Small (3 screen pixels, about as
  before) or Large (4). Explore only; dense curves' dots still shrink to the line.
- **Update preview asks nothing** (Library): it draws the picture again at once, also on a file
  whose picture was chosen in Explore (before, a question came first).
- **Error bars of N − 1 or N** (Bars with All): Display → **Error bars** chooses None, Standard
  deviation (N − 1) or (N); before, it was always N. `options={"errors": "sd"}` or `"sd_n"` in
  `lp.plot`; a view saved as `true` still draws N. An error bar has an outline in the background
  colour, so it shows on a black bar (or a light one in the dark theme), and a clicked bar's
  read-out and Save as CSV give its standard deviation.
- **A CSV says what its numbers stand for**: for every axis the table uses that has elements, a
  comment line such as `state (Prepared state): 0 = ground, 1 = excited` (before, only Bars and
  Matrix wrote one, for their own axis).
- **Live updates are paced** (Explore): a file being measured is drawn again only once its last
  picture is shown, and then after a pause of at least 2 s or twice as long as that picture took.
  A large file no longer keeps the panel redrawing without a stop.
- **Update the files saved with a preset** (Styles page): after saving a preset, a bar says how many
  files in your Library were saved with it; **Choose files…** (or **Files using it…**) lists them,
  all ticked, and updates only the ticked files' saved style. Files being measured or that can't be
  written are left as they are, with the reason.
- **The Styles page, rebuilt on the shared style form**: search and Only changed; each setting says
  whether the preset sets it or takes the built-in value (↺ takes it again); automatic is its own
  choice; colours as text with a swatch (`C1`, `tab:blue`, transparency kept); fixed scales refuse an
  empty or repeated name (before, a row could vanish); other matplotlib settings by name; the preview
  shows a removed setting (before, a removal seemed to do nothing) and the preset alone unless you
  tick the open file's own style; Edit as JSON… in a window, checked when applied; **Rename…**; the
  page opens on the current default preset and keeps the saved answer; texts say presets are for
  figures.
- **Open in Figure asks what goes with it** (Explore): the panel's data always; its zoom as axis
  limits, a map's colour range, a 3D angle or a matrix's range when ticked (remembered); looks
  (Show points, Grid, colour map, bars' layout) and what a figure can't draw (operations, a
  histogram, chosen traces) named, not taken; the Figure tab's unsaved changes asked about. Before,
  curves and maps opened the file's own figure, and Show points and bars' looks went along.
- **The Style section** (Figure): the settings most figures change (size, font, line width, markers,
  legend, ticks, grid, colour map, DPI), each saying where its value comes from (this file, the
  preset, the style saved in the file); and a ⚠ in the View line when the style saved in the file
  differs from the preset of that name here, with the differences and a choice of which one draws.
- **Annotations placed by clicking** (Figure: Annotations): Add a vertical or horizontal line, a band,
  a text, an arrow or a panel letter, then click on the figure; the list says what each is in the
  units shown, ✎ changes a mark, × removes it; Edit as JSON… for any matplotlib call.
- **Each curve's look on the Figure page** (Curves): a row per curve with its colour, legend name,
  line and marker; empty takes the style's; saved as the plot setting `curves`.
- **Limits and ticks on the Figure page** (Axes): the range shown on each axis and ticks at chosen
  values, typed in the units shown (GHz, mV) and saved in the data's own unit; each row says where
  its range comes from (automatic, a fixed scale of the style, this plot). Ticks at chosen values
  no longer widen the range shown (`lbd.plot` too: matplotlib widened it to show every tick).
- **The Figure page shows what it holds** (plan 20.20): a View line at the top says what is shown
  (saved in the file, changed, from Explore, automatic) and which look, with **Save view**, **Back
  to saved view**, **Remove saved view**, and **↶ ↷** undo / redo over every change (Ctrl+Z, Ctrl+Y).
  The controls are in folding sections (Data, Axes, Annotations, Style) beside the figure, which
  stays in view (above them in a narrow window). The file's own style is shown in the fields and
  the style JSON, and clearing a saved setting removes it from the file when saving (before, it
  came back). A view of other values or another plot type doesn't take the saved labels,
  annotations, limits and curve looks (a note says so), and saving over another plot's saved
  view asks first. **Save this view to the file** is now **Save view**, **Reset** is **Back to
  saved view**.
- **One data form for Explore and Figure**: what is plotted (plot type, values, axes, one curve per,
  complex values, sliders) is chosen with the same form and the same rules on both pages; each page
  keeps its own choices. On the Figure page: values measured over other axes are in the same list
  (clicking one replaces the plot, as in Explore) instead of a separate "On other axes" list;
  **Complex data as** is now **Complex values**; the axes are one block with ⇅ for maps. New on the
  Figure page: **left / right** beside each value of curves of two units, and **Log right**.
- **All style settings, with where each comes from** (Figure: All style settings…): every style
  setting in a window, folded like matplotlib's objects, each saying where its value comes from
  (built-in, the preset or the style saved in the file, this file, your unsaved change); empty takes
  that value, **auto** lets LBD choose; search, Only changed; colours accept matplotlib's names
  (`C1`, `tab:blue`, `#rrggbbaa`) with a swatch; a fixed scale's name can't be empty or used twice;
  other matplotlib settings (`rcparams`) by name. The Styles page will use the same form.
- **JSON in a window, checked when you apply** (Figure: style changes and annotations): the JSON
  opens in a window over the page that you can move and size (the figure stays in view). Apply or
  Ctrl+Enter checks that it is JSON (a key given twice too) and then the settings, marking each
  problem at its line and applying nothing until all are fixed; Format writes it readably;
  Ctrl+Space suggests style settings, matplotlib's settings and methods. Before, a plain text box
  showed only the first error.
- **3D bars without overlapping text at small sizes** (Explore, Figure, `lp.plot`, exports): row and
  column labels that would overlap are thinned to every n-th, as are the height axis's numbers; the
  axis titles keep clear of the labels and are no longer cut off at the figure's edge; Re and Im are
  one above the other when the figure is narrower than twice its height (their names then in the
  plots' top left corner), with the colour bar after them.
- **The right-hand axis, chosen**: plot settings `right` (which values go right; also two values of
  one unit with very different ranges), `right_label`, `right_scale`, `limits.right`,
  `ticks.right`, calls `"on": "right_axes"`; style `figure.axes.right_axis` (`match_color`,
  `linestyle`); `lp.right_axis(ax)` gives that Axes for your own changes.
- **Marks in the data's own unit** (annotations `{"mark": "vline", "x": …}`, `hline`, `span`,
  `text`, `arrow`, `letter`): what the Figure page will place by clicking; their positions are in the
  plotted base unit, so a mark stays on the same data when the unit prefix shown changes.
- **Each curve's look** (plot setting `curves`; `lbd.plot` now, the Figure page later): colour,
  line, marker, legend name … of one curve, by matplotlib's own Line2D property names, picked by
  value and position on the series axis; the legend shows the change.
- **Limits and ticks at chosen values** (plot settings `limits`, `ticks`; `lbd.plot` now, the Figure
  page's controls later): stored in the plotted base unit (Hz, V, dB …), so a saved range stays
  the same data when the unit prefix shown changes; a plot's limits win over a quantity's fixed
  scale. `set_xlim`, `set_ylim`, `set_xticks` … in annotations are refused, naming them.
- **Annotations: other targets, and nothing is overwritten**: an entry can call a method of the
  plot's axis objects, colour bar, legend or right-hand axis (`"on": "xaxis"` …); LBD draws the plot
  and its tick setup first, then the calls in order, then the legend (with every labelled call),
  then the calls on the legend: `tick_params` now really changes the ticks (before, LBD's tick
  setup ran after it and undid it, silently). A call that does what a plot setting does
  (`set_title`, `set_xlabel`, `set_xscale`, `legend`, `twinx` …) is refused naming the setting; in a
  saved view it is left out with a warning. Errors from the viewer name the setting's path.
- **Any other matplotlib setting in a style** (`rcparams`, beside the style's tree): e.g.
  `{"rcparams": {"xtick.major.pad": 2}}`, checked by matplotlib (a typo says "did you mean"); those
  LBD sets from its own settings, and those that could run programs or change how files are saved
  (`text.usetex`, `savefig.*` …), are refused with the reason; from a file, left out with a warning.
- **Operations stay across plot types** (Explore): choosing a plot type that can't run some
  operations or equations draws the picture anyway (before, a type without operations showed an
  error instead of the picture); each one that doesn't run is marked in its row with why, a type
  without operations says so at the top of Processing, and the panel's toolbar shows **⚠ N
  operations not applied** (it opens Processing), as does the section's title. Going back, they all
  run again.
- **The Styles page never loses changes silently**: choosing another preset, **+ New** or another
  page with unsaved changes asks Save / Discard / Cancel (closing the browser tab warns too); a
  preset saved or deleted in another tab or program shows up here, and when this page has unsaved
  changes a bar says so instead of replacing them; saving over a newer version asks Overwrite /
  Reload; settings of a preset that this LBD doesn't know (a newer LBD wrote them) are kept when
  it is saved.
- **Check boxes and radio buttons keep their size** everywhere: an operation with a long name
  ("Subtract the mean") squeezed its box narrower than the others. A long name wraps instead.
- **A development build says which commit it is**: `lbd-view --version`, Settings → About and the
  error log show e.g. `2.1.0-dev+abc1234`. A release shows only its version.
- **Data larger than the free memory is asked about, not refused** (Explore): an axis too large
  for the free memory, and on data shown from its summary operations, choosing a map's rows,
  several values in one curve plot and an unwrapped phase, now read the whole data after asking
  "This needs about 12 GB; 8 GB is free. Your computer may slow down, and a measurement running on
  it may be disturbed." with **Try anyway** / **Cancel**. With a maximum set in Settings → Memory,
  more than it is refused, naming the setting; running out of memory anyway is a message. Before,
  these were refused (or, for an axis, failed when memory ran out).
- **Summaries of large data are no longer kept**: a map or curves larger than the memory LBD may
  use are prepared each time the file is opened, into a temporary file deleted when no tab or
  panel shows it any more (and at the viewer's exit; leftovers at its start, including the
  summaries an older LBD kept). The wait says why, with progress, the time left and Cancel (then
  "not drawn", with Try again); a full disk is a message. Settings → Memory no longer has "Keep on
  disk, up to" and "Summaries now".
- **Long thin maps larger than memory are shown** (Explore): a map with a few rows of millions of
  cells is summarised reading strips of columns (the rows are the long side) instead of being
  refused because two rows didn't fit.
- **Live updates no longer slow down as the file grows** (Explore): the new points of curves along
  the growing axis, or the new rows of a map, are added to the plot and its summary pyramid in
  place instead of preparing all the data again (about 30 ms per update at 1 or 5 million points,
  was about 100 ms at 1 million and growing). A single long curve of a file being measured is drawn
  from a pyramid too. Operations, a summarised plot, a variable sweep, log scales, chosen map rows
  and a typed colour range still prepare it all again.
- **The Figure page's controls show your change at once** (plan 21): two quick clicks both count
  (a second click no longer undoes the first while the figure is drawn), and a change the figure
  can't draw no longer breaks every later change: the error says *This change can't be drawn*
  with **Undo it**, the controls show the last figure drawn, and the next change starts from it.
- **Save view saves what is shown** (plan 21): it waits for the figure of your last change and is
  greyed out while a change can't be drawn (it used to save the last figure that worked, and could
  write a style the figure refuses, after which the file didn't draw); a view with a value as the
  horizontal axis can be saved again (*unknown plot setting 'along'*); a double-click saves once;
  a figure still being drawn for an older change is cancelled by a newer one.
- **Clicks on the Figure page no longer build a plot the figure refuses** (plan 21): choosing
  **left** for a value when every value has one unit, unticking a value after choosing a side, or
  ticking one while a side is chosen gave *"right must be a list …"* and similar errors; now
  nothing on the right is the same as by unit, and a ticked value joins the side of its unit. A
  value the plot type can't draw is greyed out with the reason (a matrix as bars, a single row as a
  heat map); a third unit on a bar chart replaces it as on curves; a click on a log axis that
  starts at 0 says why it can't place a mark; a curved map on a log axis draws, leaving out the
  rows at or below 0 (with the usual note) instead of matplotlib's error. In `lbd.plot`,
  `right=[]` means by unit.
- **A curve's look goes with its curve** (Figure page, plan 21): unticking its value, another
  plot type or another *One curve per* axis drops the colour, line or marker set for a curve no
  longer drawn (Undo brings it back), instead of *"curves[0] … matches no curve of this plot"*
  and saving it into the file; a look of one curve of a series no longer moves to another curve.
- **The Figure page keeps still while it draws** (plan 21): *Drawing…* shows on the figure instead
  of in the toolbar, which no longer re-wraps and moves the Export buttons in a half window;
  **Copy picture** stays with the Export buttons; the notes about the plot are under the figure;
  in a narrow window the figure stays on top while the controls scroll under it.
- **Errors and notes on the Figure page speak the page's words** (plan 21): *Left / right: every
  value is on the right. Choose left for one of them, or (by unit)* instead of the setting's name;
  *Style: DPI must be at least 50*; a curve look and the log-scale notes name values and axes by
  their labels; *the saved limits are for another plot*.
- **Drag the legend on the figure** (Figure page, plan 21): drop it where it should go; that
  fills in the style's legend position, saved with the view and drawn the same by `lbd.plot`;
  Undo puts it back. With a position the legend's corner sits exactly on the point. The Curves
  section links to the Legend row of the Style section.
- **Open in Figure over unsaved changes can be undone** (plan 21): replacing a Figure tab's unsaved
  changes with Explore's plot is one step there, so **Undo** brings them back.
- **A title wider than the figure gets a note** (Figure, `lp.plot`, exports): it is cut off at both
  ends, so the Figure page says "The title is wider than the figure: shorten it or make the figure
  wider", and `lp.plot` gives the same text as a `RenderWarning`.
- **‹ › beside every slider** (Figure and Explore): each moves one point, greyed out at the ends;
  holding one walks through the points, never faster than the pictures come back (a large map
  in Explore gets no queue of steps).
- **Leaving with unsaved Figure changes asks first**: reloading or closing the browser tab while
  a Figure tab has unsaved changes shows the browser's own question (tabs aren't restored after a
  reload, so the changes would be lost).
- **No sideways scroll in a narrow window**: below 600 px the top bar puts Styles, Language
  modules and Help in a **⋯** menu, and the Figure page's file header puts its buttons under the
  title and the path on one line, cut short with the whole path in the tooltip and a copy button
  (as in the Library).
- **Open in Figure's dialog** (Explore): the zoom is shown in the units the axes show, with their
  prefix (x 4.498–5.502 GHz); over unsaved Figure changes it says that opening replaces them
  (Cancel keeps them) instead of offering a choice that did nothing.
- **The Styles page keeps its preview in view**: wide, the preview stays beside the settings while
  they scroll, at least about 320 pixels wide; when the preset list, the settings and the preview
  don't fit side by side, the presets become a drop-down above the settings; in a narrow window
  the preview sits on top (at most about 40 % of the window) and the settings scroll under it.
  Before, a half-width window left the preview about 150 pixels wide, and a narrow one put it
  under the whole form.
- **Built-in sample figures for checking a style** (`lbd.plot`): `lp.preview(style, sample=…)`
  draws one of four made-up figures in a style: `"curves"` (colours, lines, markers, legend, title,
  axis labels, ticks, grid, frame), `"map"` (colour map and colour bar), `"scatter"` (markers,
  colours by group, legend) and `"two_axes"` (the right-hand axis). The data is fixed, so only the
  style changes the picture. `lbd.plot.samples.sample(name)` gives the data as a Dataset.
- **The Styles page previews a style without a file**: buttons above the preview choose Curves,
  Map, Scatter, Two axes or the file in front on the Figure page (greyed while none is open).
  Opening a group of settings shows the sample made for it (Colorbar → Map, Right axis → Two
  axes, …) until you pick one yourself; the pick is remembered in this browser. **Fit / Real
  size** shows the figure scaled to the space or at the style's size in mm. Before, the preview
  needed a file open on the Figure page.
- **Typed ticks can no longer hang the viewer** (plan 22, F-019): ticks typed outside the range
  shown (e.g. after choosing another horizontal axis) are left out with a note, instead of
  matplotlib placing millions of minor ticks between them, which took all memory and never
  finished; while a figure is drawn, an axis asked for more ticks than matplotlib's limit stops
  with an error naming its ticks and limits.
- **More Figure page clicks that led to an error or a stale note** (plan 22, found by rechecking
  plan 21): a value not on the axes of the value used as the horizontal axis is greyed out with the
  reason; a curved map on a log axis draws the cells above 0 instead of refusing when every row has
  some at or below 0; an axis chosen as horizontal or vertical leaves its slider; limits and ticks of
  a right-hand axis or colour scale the plot no longer has go with it (Undo brings them back); a look
  for one curve of a series goes when a second value is ticked; the View line says *saving…* while
  Save view runs; a wide table of values scrolls in its own box at 360 px.
- **The Figure page doesn't move when you scroll** (plan 22): only the controls scroll; the file's
  line (now one line: name, path, buttons) and the View line with Save view stay visible, and the
  figure stays where it is. File contents is the last part of the controls.
- **The figure's own edge is visible** (Figure page, Styles preview, plan 22): the area around it is
  grey instead of white, and the picture has a thin outline and shadow, so its white margin isn't
  mistaken for the page.
- **The Figure page's Zoom 100 % is the printed size on a calibrated screen** (plan 22): it uses the
  calibration of ⚙ Settings → Display (the same as the Styles page's Real size), says *100% (print
  size)* or *100% (approximate)* with **Calibrate**, and at 100–200 % the figure keeps its size and
  scrolls in its column instead of being scaled down.
- **The Library's preview note is one line**: **Drawn 20 Nov 16:00 · Update** (Update draws the
  picture again, as right-click → Update preview) or **Chosen in Explore 20 Nov · Reset**, with
  *file changed since* when it applies; the explanation is in the line's tooltip and its ⓘ.
  Before, it took several lines in a half-width window.
- **Metadata groups no longer move the other entries** (Library and Explore): the plain entries come
  first, in columns, each key and its value on one row with the keys lined up; then each group
  below them across the whole width, under its heading with its count (**▾ group** · 1 entry).
  Folding or opening a group changes only its own height; before, the columns re-balanced and a
  folded group could sit beside a plain entry as if it were its value.
- **⚙ → Display: calibrate the screen for "100% (print size)"**. A browser can't know its screen's
  size, so 100 % was 96 pixels per inch, which is a different real size on every screen, display
  scaling and browser zoom. Now a bar is matched once against a card (85.6 mm) or measured with a
  ruler; the viewer keeps that screen's own pixels per mm in its settings (every browser on the
  computer shares it) and works out 100 % at any browser zoom or display scaling. The size the
  system reports for the screen is the bar's starting value (`GET /api/screen`), never saved without
  the check. Each screen is kept by its size in pixels; **Reset** forgets this screen's.
- **The Styles page's Real size uses the calibration**: the style's mm are its real size on a
  calibrated screen, at any browser zoom, and the line under the buttons says **100% (print
  size)**; on a screen not calibrated it says **100% (approximate)** with **Calibrate this screen**.

**Styles page and settings: fixes** (plan 26)

- **Duplicate keeps the settings kept from a newer LBD** (Styles page): the copy holds them as the
  original does (and the form's unsaved changes, as before). Before, the copy lost them, with no
  message. A file saved with a preset gets the preset as this LBD draws it; settings kept from a
  newer LBD stay in the preset.
- **A preset renamed in another tab is named so** (Styles page, with unsaved changes): "'lab' was
  renamed to 'group' in another tab or program", with **Show group** and **Save as group
  (yours)**. Before, the bar said "was deleted", and **Save it again** made the old name again
  beside the new one.
- **Find a setting finds every setting** (⚙ Settings): Panels for a new file, the New plots start
  with ticks, the ten Kept when a file is opened again, and Check for new versions online were
  missing ("panels", "grid", "kept" found nothing).
- **The "⚠ differs" window shows its three columns** (Figure page): a list (the curve colours) is
  written one item per line and long values wrap in their cell, so "On this computer" is in the
  window; the whole value shows on hover. Before, a list of colours pushed that column out of
  sight.
- **Show dates in counts as a Library setting** (⚙ Settings): changing it marks the Library
  section with its dot, and **Reset this section…** puts it back to this computer's time zone.
- **A preset name with "/" gets the name rule** (Styles page, + New, Duplicate, Rename, Import):
  the name question says what a name may hold and stays open, as for other names a preset can't
  have; the server answers such a name with the rule too. Before: a red "Method Not Allowed".
- **The preset's Edit as JSON… holds only its settings** (Styles page): `lbd_style` is no longer
  shown (LBD puts it back on Apply), a preset with nothing set shows `{}`, and Apply of an
  unchanged text no longer turns Save on. A fixed scale with an empty name is refused ("a fixed
  scale needs a value name"), also on save over HTTP.
- **A preset whose description alone changed is no "⚠ differs"** (Figure page; also Python's
  `lp.style_differences` and its warning): the description doesn't change the figure.
- **A refused matplotlib setting names the style setting to use** ("'font.size' is LBD's style
  setting figure.font.size_pt: change it there"; one LBD sets for every figure says so), in a
  form, a JSON window and Python. The Styles form says "(the preview says why)" where it said
  "(Apply says why)" on a page without Apply. **Import as preset** of an opened `.lbd.json` asks
  the name in LBD's dialog, with the name rule, as the Styles page's Import does.
- **Fixed scales show whole names and "auto"** (Styles page, All settings…): each fixed scale is a
  block with its name on a line of its own (as wide as the name, the whole name on hover) and
  its fields below, each titled; an empty field says "auto". Before, a narrow table cut the
  names ("tempe") and "automatic" ("auton").
- **Files using it… writes dates as the Library does** ("2026-11-23 20:10", in the zone of
  Settings → Library → Show dates in), not in the browser's own format ("2026/11/24").

**Explore: histogram bins** (plan 26)

- **A scatter plot's side histograms get bins that suit each cloud**: Auto takes each colour
  group's own Freedman-Diaconis width and uses the finest, so two clouds side by side no longer
  give one side wide bins and the other narrow ones; when both axes have the same unit (the I/Q
  plane always), both sides get the same bin width. Still 2 to 100 bins a side; points counted
  from the file keep 64 bins, apart from the shared width. A new row **Display → Side histograms:
  Bins** (while the histograms are shown) takes Auto or a number from 2 to 100 for both sides,
  kept with the panel's Explore view on this computer, never in the file.
- **Whole numbers stored as decimal numbers get a bin each** (Histogram, F-1304): Auto looks at
  the numbers counted, not their type, so counts saved as floats (as MATLAB writes them) get one
  bin per number when they span at most 200. Before, 0 to 5 as floats got 23 bins, most empty, or
  with few numbers 5 bins, the last counting 4 and 5 together.
- **The histogram of one number keeps its scale** (Histogram, F-1309): when every number is the
  same, the bins span 1 % of it each way (0.5 for 0) and a note says "all 1,000 numbers are
  2.5 mV". Before, they spanned ±0.5 in stored units: 2.5 mV became a thin line from −497.5 to
  502.5 mV.

**Language modules: fixes** (plan 26)

- **`lbd.writing_status` answers while a stopped writer still holds its file** (Python, Windows):
  for a moment after a measuring program is killed, its `.writing` file can't be opened at all;
  `writing_status` raised a raw `PermissionError` then, and now says "measuring" until the file is
  free, then "stopped".
- **Saving into a folder that doesn't exist names the folder** (every language): "couldn't write
  sweep.lbd: the folder … doesn't exist; make it first, or save elsewhere.", before anything is
  written (Python: an `LBDFileError` that is also a `FileNotFoundError`, also from `lbd.Writer`
  at once; MATLAB `lbd:noFolder`). Before, HDF5's text named a temporary file
  (`sweep.lbd.tmp-<pid>`) the user never asked for.
- **Julia: a `BigInt`, `Rational` or `π` in metadata is refused in plain words** ("meta/n: can't
  store value of type BigInt in meta"), as other types are; before, a raw `MethodError` about
  `hdf5_type_id`.
- **A recovered file still names the program that measured** (every language, also Recover in
  LBD Viewer): its `writer` stays as the `.writing` file had it (e.g. "matlab lbd 2.1.0"), and a
  new attribute `recovered_by` (spec §1.1) names the program that recovered it. Before, the file
  said "Written by python lbd" after the viewer's Recover of a MATLAB measurement.

**JSON windows, menus, dialogs and keys** (plan 26)

- **JSON windows: every object one key per line, no wrapped lines.** Format (and Apply) writes
  each object with one key per line, however short, so two annotations look alike; only a list of
  plain numbers or texts stays on one line, when it fits the window's width. A long line scrolls
  sideways instead of breaking in two, and the window opens larger (about 90 characters, at most
  90 % of the browser window). Before, a short `kwargs` sat on one line that the window then
  wrapped. Windows open at the new size once, then where you leave them again.
- **The page no longer grows while a JSON window is open**: with the annotations or a style's JSON
  open, the page was twice the window's height, and scrolling showed an empty area.
- **Menus and messages are drawn over JSON and style windows** (F-1802): a right-click menu,
  a label picker, search suggestions or the Limits box opened under such a window was partly
  hidden by it. A message shown before a dialog opened lay under the dialog's shade, and its ✕ and
  Undo couldn't be clicked; it now stays on top and usable.
- **Closing a menu, window, dialog or drawer gives the focus back to what opened it** (F-1903):
  Esc (or a choice) in a right-click or ⋯ menu, a JSON or style window, Settings, Save as CSV,
  Open in Figure, a question, the Files drawer or the Library's filters and one-pane file put the
  focus back on the button, row or tab you opened it from (or the nearest thing still there), so
  the next Tab goes on from there; before, it went to the top of the page. One Esc closes one
  thing: Esc in a menu inside the Files drawer closes the menu, not the drawer too.
- **Drawers and Tab** (F-1910): in a narrow Explore panel the closed controls drawer is no longer
  in the Tab order (17 presses went through fields off screen); while a drawer is open over the
  page (Explore's controls, the Files drawer, the Library's filters), Tab and Shift+Tab go round
  inside it instead of into the covered page, and Esc closes Explore's controls drawer too.
- **Esc closes a pop-up wherever the focus is** (F-1217): Explore's **?** keys list, the **Limits**
  box and the label picker closed on Esc only while the focus was inside them; now also with the
  focus on their button or elsewhere on the page. The edges you can drag (and size with the arrow
  keys) show a clear ring when Tab reaches them.
- **Esc in a JSON or style window closes the innermost thing** (F-1904): in a field with a typed
  value it puts the value back (as the docs said) and the window stays; in the JSON editor it
  closes the suggestions or the search panel (Ctrl+F) first. With text not applied, the question
  has the focus on **Keep editing**, and a second Esc closes without applying.
- **Without a mouse: column widths and a window's place** (F-1907): right-click a column title in
  the Library or the Files sidebar (or Shift+F10 on it) → **Width of …** to type its width; a JSON
  or style window's title takes the focus, and the arrow keys move the window, Shift+arrows size
  it.
- **Menus fit the window** (F-1812, F-1803): a right-click or ⋯ menu taller than the window
  scrolls (a wheel turn in it scrolls it), so its last items can be reached on a small laptop
  screen or at 150 % zoom; a menu opened near the right edge keeps each item on one line (before,
  it was measured where it opened and its items wrapped).
- **A menu item reached by the keys shows a ring** (F-1909), like every other focused control;
  before, only a pale background marked it, hard to see in both themes.
- **Text easier to read in both themes** (F-1804): every text checked here reaches 4.5 : 1 against
  what is behind it. Dark theme: dark text on the red buttons (Remove, Move to the Recycle Bin)
  and the error messages, and on the active panel's number; lighter cursor tags 1 and 2; the "not
  applied" warning has its own colour. Light theme: the accent blue a little darker (chosen
  choices, "All folders", the sorted column, links on pale notices), a darker star colour. The
  words on the Library's white picture cards ("No preview") stay dark grey in the dark theme.
- **Dark theme: one rule for pictures, dark notes** (F-1805): Explore's curve pictures were
  inverted to a dark background (a black trace turned white) while maps stayed on white; now every
  picture of data keeps the colours it is drawn with, on white, as figures and the Library's
  previews do (written next to the Theme setting in Help). The Figure page's "Notes about this
  plot", a style file's notes and warning messages turn dark with the theme instead of staying
  pale yellow.
- **Style groups show ▸ / ▾** (F-1807) in All style settings and on the Styles page, as the plot
  controls' sections do: a folded group ("Font", "Axes") no longer looks like an empty heading.
- **A JSON or style window stays whole on screen** (F-1809): when the browser window gets
  narrower (or the window opens where it was left in a wider one), it moves in and gets smaller
  if it must, so its ✕ stays in view; before, only its title bar was kept on screen.
- **Dialogs: one title style; the update reminder starts on Remind later** (F-1810): the
  questions (Rename, Move to the Recycle Bin, Open in Figure, …) had small upper-case titles,
  Save as CSV and Settings large ones; now all are alike. The update reminder opened with the
  focus on **Never remind**, so Enter turned reminders off for good; now Enter reminds later.
- **The focused thing no longer disappears** (F-1911): a message stays while the pointer is on it
  or the focus is in it (its **Undo** or ✕), and its time starts again when they leave; when it
  goes with the focus in it, the focus goes back to where it was. A slider's ‹ › at the first or
  last point look disabled but keep the focus (before, the focus dropped to the top of the page).
- **Enter in a field keeps the focus there** (F-1906): Enter in the Figure's Title and labels, a
  slider's value, Explore's Limits, an annotation's fields or the 3D bars' angles (and Ctrl+Enter
  in the Library's comment) applies the value as before and leaves the focus in the field; before,
  it went to the top of the page and the next Tab started there.
- **Text cut with … can be read whole** (F-1806): pointing at it shows the whole of the Figure
  page's file title, a Library picture card's name, a Files sidebar row's title and second line
  (labels, project, …), a JSON or style window's name and an Explore panel's name.
- **Text stays in its box** (F-1219): an annotation's fields (Point x, Text x, Colour, Legend name)
  fit the panel instead of running past its right edge (Tab no longer shifts the panel sideways);
  a long path in a question (Recover) or a message ("Saved C:\…") wraps instead of being cut or
  scrolling sideways.

**Several viewer pages, the server and the app shell: fixes** (plan 26)

- **Seven or more viewer pages in one browser work** (F-1800): a browser opens at most six
  connections to the viewer, and each page kept one waiting for news, so with six pages every
  request waited up to 25 s and a seventh page didn't load. The pages of a browser now share one
  (`POST /api/pages/poll`); a request that still waits for a free connection says *Too many viewer
  pages are open in this browser*.
- **A rename after a label change keeps a Figure tab's unsaved settings** (F-2005): LBD's record
  that it wrote only labels into a file stayed under the old name, so the renamed file looked
  changed and the open tab dropped its unsaved settings with a wrong message ("changed on disk
  while this tab was being moved"). The record now follows the rename, and goes with a recycle.
- **A renamed file's Figure tab stays as it is** (F-2001): a rename (from any page) made the tab
  anew under the new name, which closed its open JSON window with the text typed in it, and
  started its Undo again. The tab now keeps everything; only its name changes.
- **A file moved to the Recycle Bin from another page closes its Explore tab too** (F-2002), with
  the same note as a Figure tab ("… was moved to the Recycle Bin / Trash; its tab was closed").
  It stayed open, as if nothing had happened.
- **The viewer stopping shows at once** (F-2003): for 20–30 s after it stopped the pages looked
  normal and a save said only "Failed to fetch". A request that doesn't reach the viewer now
  checks at once and shows the red line *The viewer has stopped*; its own message says *The viewer
  doesn't answer (stopped?). Your changes here are not saved …*.
- **A killed or crashed browser leaves the other pages' menus within seconds** (F-2008), as the
  docs say, not after 40–65 s: the viewer didn't notice a long poll's connection drop (its
  request guard hid it). A tab of the same browser that crashes is said goodbye for by the page
  that polls for the browser.
- **Explore's Labels tab follows label changes from another page** (F-2009): it read the labels
  once, so a tag added elsewhere didn't show, and a comment typed there then replaced the other
  page's without a word. Every label change now reaches every page (event `labels_changed`).
- **Measuring words agree** (F-1222): a file's tab dot follows its status line (green while
  measured, amber with no sign lately, red once stopped; it stayed green after *Stopped before
  finishing*); a stopped measurement says how many points it wrote ("230 points written"), never
  "100 %"; every place showing a file being measured reads one answer of the viewer, so the
  header and the Library never give two counts.
- **A file opened from outside closes the Files slide-over** (F-1811): below 1280 px a file
  opened from Explorer / Finder or sent from another page showed under the slide-over, which
  covered its controls. It closes as it does for a file kept open from it.
- **`lbd-view --port N` with N taken says what to do** (F-2006): "lbd-view: port 8850 is in use by
  another program. Choose another port, or leave --port out to pick a free one." (exit code 2),
  in place of uvicorn's raw bind error.
- **A new page that is slow to open its file stays connected** (F-2007): it opened the files it
  came with before it first listened to the viewer, so on a slow or busy computer it counted as
  gone and its tab said 🔒 *this viewer page is no longer connected … Close this tab*, until it
  joined again by itself. It now listens first.
- **Ctrl+, (⌘, on macOS) opens the settings** (F-1217), as in most programs; the ⚙ button's tip
  says so.

**Figure page fixes** (plan 26)

- **Closing a Figure tab with unsaved changes asks first** (F-1401): its ×, **Close**, **Close others**
  and **Close all** ask "Close without saving" or Cancel, as reloading the browser tab already did;
  before, the changes were dropped without a word.
- **Remove saved view asks first, and never sits where Save view was** (F-1200): right after Save
  view, one more Enter or a second click at the same place removed the file's saved view and style
  without a word. Save view now stays in its place, greyed out ("Nothing to save"), and **Remove
  saved view** is a button of its own beside it that asks before it deletes anything (Cancel is the
  default).
- **Only another plot type or another horizontal axis is "another plot"** (Figure page and
  `lbd.plot`, plan 26 item 1): unticking or ticking a value keeps the saved title, labels and
  annotations (they disappeared, and came back only when the values were ticked again in the saved
  order); values are compared as a set. Another horizontal axis now leaves out the saved axis
  labels, annotations, limits and ticks made for the old one, with a note (F-1403: the old axis's
  range made an empty plot); the title always carries over, on the page as in `lbd.plot` (F-1100).
- **Another complex mode leaves out the saved vertical and colour limits on the Figure page too**,
  with a note, as `lbd.plot` does (F-1402: a phase map drawn in the dB range was one colour).
- **A choice set back gives the saved view again** (F-1404): Log x on and off, another plot type
  and back, another horizontal axis or One curve per and back, a value ticked and unticked: the
  saved axes, limits, slider positions and curve looks come back, and the View line says *saved in
  the file*. A plot type's own options (Display) come back with the type (F-1412).
- **Save view on another plot names what the file loses** ("The saved vertical label, annotations
  will be removed from the file"); saving other values asks nothing and keeps them (F-1405). A mark
  added with a value unticked joins the saved ones (F-1407).
- **Save view works on a file whose style has a setting from a newer LBD** (F-1003): it was refused
  ("unknown style setting(s) 'future_section'") although the figure drew it with a note. Such a
  setting is now saved again as it is (and ignored, as the figure does); any other unknown setting
  is still refused.
- **A change made while Save view is still writing is kept** (F-1400): when the save answered, the
  page showed the saved view again and dropped the newer change without a word. It now stays, over
  the view just saved, and the View line says *changed*.
- **Saved ticks in the list form no longer blank the Figure page** (F-1406): a file whose saved view
  had `"ticks": {"x": [...]}` (as `lbd.set_plot` takes it) took the whole viewer page down, with every
  tab's unsaved work, at the first change. The Ticks fields read both forms, and a control that
  hits an error shows it in its place (with Undo) instead of blanking the page.
- **Retyping the tick positions keeps the ticks' own texts** (F-1410): the Ticks field now shows
  them beside it (*written "−5 MHz", "f₀", …*); they stay while the positions are the same.
- **A preset deleted or renamed in another page no longer breaks the Figure tab using it**
  (F-2000): every change was refused ("no style named 'lab'") until another preset was picked. The
  tab now follows a rename, and after a deletion draws with the file's own look; a note says which.
- **File contents in a panel of its own on the Figure page** (plan 26 item 7): no longer the last
  part of the controls column, it opens from a round **‹** handle on the right edge as a sidebar
  (resizable, **›** closes it), or in a narrower window from a **▴ File contents** bar as a bottom
  panel, with room for the Values and Axes tables. Closed by default; open or closed and its size
  are remembered in this browser; Esc closes it. The controls column is only controls.
- **Marks that can't be placed by clicking say so** (F-2200): on a plot type whose figure doesn't
  give its axes (a scatter plot, before its axes are reported), the Annotations' Add buttons were
  offered, and a click on the figure did nothing. They are now greyed out with the reason (*add
  them with Edit as JSON…*), and a click that can't be placed says why.
- **Notes about an export are yellow, not red** (F-1213): a saved export with notes (a missing
  glyph, a title cut off) showed them as red error toasts, which read as "the export failed".
- **A slider's box is in the unit the plots show** (F-1411): on a frequency axis it showed
  `5000100000 Hz` while the axes said GHz, and a typed `5.0001` went to the axis's start. It now
  shows `5.0001 GHz` and takes a typed value in GHz (Figure page and Explore).
- **A matrix data point as curves offers what the figure draws** (F-1413): One curve per and the
  Horizontal axis offered the matrix's row and column one by one, and the figure refused them. They
  now offer its entries together ("Covariance: row × column"), as the curves are drawn.
- **A saved view of single numbers as bars is drawn on the Figure page** (F-1417), as `lbd.plot`
  draws it; before, a file of single numbers always showed only the list.
- **Zoom: Fit shows the whole figure** (F-1215): it fitted the width only, so on a laptop screen
  the bottom of a tall figure was out of view. It now fits the width and the height.
- **The View line tells what is shown** (F-1225, F-1414): a figure from Explore that draws the saved
  view says *saved in the file* (not *from Explore · not saved*); Undo of Open in Figure takes *from
  Explore* back with it; **Back to saved view** is offered only when the file has a saved view.
- **Ctrl+S (⌘S) is Save view on the Figure page** (F-1217), also from a text field: what was typed
  applies first, and the view is saved once the figure shows it.
- **Save view never saves a look the page didn't show** (F-2004): saved right after another page
  saved the preset in use, the file got the new preset, not the one on screen. The page now sends
  the preset's version it drew with, and the viewer refuses (*the preset 'lab' was changed
  meanwhile … look at the figure again, then save*) when it differs.

**Drawing fixes** (plan 26)

- **A setting only a newer LBD knows, in a file's saved style, is said once** by `lp.plot`: it was said
  twice when the file's preset is on this computer too (found by plan 27's mock data).
- **`lp.save(fig, path)` saves a figure from `lp.plot` in the style it was drawn with** (F-1310): without a
  `style`, it used the default preset, so 3D bars with a large font came out with the box placed
  apart from the viewer's export (found by the check-2 oracles).
- **A figure from `lp.plot` saved with a plain `fig.savefig()` keeps the screen's ticks** (F-1203):
  `lp.save` and the viewer's export already did; a plain `savefig` to PDF or PNG could still get
  another tick step (found by the check-2 oracles).
- **A left-out annotation call is named by its legend label** (F-1409): "annotations[1] (axhline
  'threshold 1.5 V') is left out: …", so you can tell which line went, not only its number.
- **A legend beside or above the plot follows the curves' own looks** (F-1202, F-1418): with the
  legend at outside right or outside top, the legend was made before the Curves settings (colour,
  line, marker, legend name) were applied, so it showed other names and colours than the curves.
  Now every legend place shows each curve as it is drawn, on the Figure page, in every export and
  in `lp.plot`. A curve that keeps the colour cycle's colour no longer shares a colour with a
  curve you gave that colour: it gets the next colour of the cycle that no curve uses.
- **Marks can be placed by clicking on every plot type of the Figure page** (F-2200): on a
  Scatter plot (and on bars, group maps and matrices) a click after **│ line** or another mark
  did nothing, because the figure didn't say what its axes show. Now it does, so the click places
  the mark in the data's own unit, and the Limits rows show for these plot types too.
- **A matplotlib call of the saved view is no longer drawn 1000× off** (F-1409, F-1700): calls such
  as `axhline(1.5)` are in the numbers an axis shows. When a value is left out and the axis turns
  from V to mV, such a call of the saved view would have been drawn at 1.5 mV; now it is left out
  with a note naming it ("written for the vertical axis in V, which now shows mV"), on the Figure
  page, in every export and in `lp.plot`. A call added or changed since is drawn as written.
  **Styles → Update files** and `lp.restyle` leave a file as it is, saying why, when the preset
  would show an axis with such a call with another prefix (a fixed MHz instead of GHz).
- **The screen, PNG and PDF of one figure have the same ticks** (F-1203): matplotlib counts
  automatic ticks from the plot area's height, which each format makes a fraction of a point
  different, so at a border a PNG or PDF export (and `lp.save`) could show 0, −2.5 … −12.5 where the
  Figure page showed 0, −2 … −14. Now the ticks are worked out once, as on the screen, and every
  format uses them.
- **A long annotation text no longer squeezes the plot; corner tick labels don't collide**
  (F-1226): the layout made room for annotation texts, so a long arrow text running off the
  right turned a map into a thin strip. Now annotation texts take no room: a text that runs off
  the figure is cut there, and a note names it. Where the first tick labels of the two axes run
  into each other in the corner, the vertical axis' one is left out.
- **A legend at best over the data gets a background** (F-1420): a legend without a frame at
  location best had the curves running through its texts when no free place was left. Now, when
  more than 5 % of the curves' points are under it, it gets a background in the plot's colour (no
  frame line); to keep the data visible, choose another Where or put it beside the plot.
- **A legend above the plot fits the figure's width** (F-1419): with legend location outside top,
  up to four entries stood side by side whatever their length, and a legend wider than the figure
  was cut at both edges. Now it has as many entries side by side as fit, in more rows; when even
  one entry is wider than the figure, a note says so.
- **The prefix note for annotations names only the axes the calls are on** (F-1408): an
  `axhline` on a dB axis gave the note about the frequency axis' automatic GHz, which fixing
  changes nothing for. Now the note names only the axes with calls on them (none for an
  `annotate` in axes fractions), and the prefix they are written for ("quantities.freq.prefix:
  "G""), since fixing another prefix moves them.
- **A log axis with a fixed range at or below 0 gives LBD's note only** (F-1415): matplotlib's own
  "Attempt to set non-positive ylim on a log-scaled axis" came beside LBD's note about the values at
  or below 0; it is left out where LBD's note says it, and said in LBD's words elsewhere.
- **A character the font lacks is noted in words** (F-1416): instead of matplotlib's "Glyph 8320
  (\N{SUBSCRIPT ZERO}) missing from font(s) Arial.", the Figure page says which character is
  missing, in which text, and what to do: "The font Arial has no '₀' (in the text 'f₀'), so it is
  drawn as an empty box: write it as math text between $ signs (e.g. $f_0$), or choose a font
  that has it".
- **One rule for a number's unit prefix** (F-1305): an axis took "999.9999 s" where the page wrote
  "0.9999999 ks"; now the axes, like the page, count a number within 1e-7 below a step of 1000 as
  that step (the larger prefix). `lbd.plot.units.si_number` writes a number with its unit by the
  page's rule (every prefix from q to Q; units off the plots' list as stored, very large or small
  numbers in scientific notation), checked against the page's own code.
- **`lp.plot` of a file gives its notes once** (F-1004): a file from a newer LBD (a newer format,
  saved settings this LBD doesn't know) gave each of these warnings twice.
- **A large scatter plot is drawn several times quicker** (F-1308): matplotlib drew each point of
  a scatter without a marker edge on its own; a dense one-colour scatter now gets an edge of its
  own colour and no width, so the points are stamped as one marker. A million points: the Figure
  page's picture about 4 s instead of 24 s, an SVG export and `lp.plot` + `lp.save` about half
  the time (measured on one laptop). A scatter coloured by a value is drawn as before.
- **Matrix: a note when the numbers don't fit their cells, and the title above Re / Im**
  (F-1421): numbers too long for their cells (or, on bars, for the bars) were left out with no
  word; now a note says so (make the figure wider or show fewer digits). A title no longer sits over the Re and Im
  captions of a complex matrix.

**Library and search fixes** (plan 26)

- **A Library preview takes only the data choices of a saved view**, as Explore does: never its
  title, notes, marks or a plot type's options. A file whose saved view has a mark got no preview
  ("Cannot access local variable 'name' …"); it now gets one, the chosen picture too.
- **Unticking a box in the Library's left column no longer leaves a lone AND** in the search
  (`tag:"paper" AND date:2026-03` without the tag was `AND date:2026-03`, read as a word "AND" and
  a mistake): the AND or OR that joined the part goes with it.
- **A selected file keeps its labels on the right when a search takes it out of the list**: its
  star, project, users, tags and comment stay, with a line saying the search leaves it out; with
  several selected files, a label changed there reaches every one, also those not listed.
- **The Library's left boxes under a search**: an empty box says *None in these results* (not
  "No projects yet"), a chosen year, month or day stays in the date tree with 0, and "Find a
  label" stays while it holds text (it no longer filters while hidden).
- **A label group's count counts each file once**: a file with the tags *fit/ok* and *fit/bad*
  added 2 to *fit*; the counts are files, as a click there finds.
- **Copies that differ in one folder no longer share labels before you choose**: a tag on one
  showed on the others (and was written into their data files). Each now keeps its own labels;
  after **They are the same measurement** they share them again, at once.
- **A pasted id line (`# id: …` from a CSV) gives no false mistake note** ("id: has no value"): it
  is read as the id, one part.
- **Case never matters beyond A–Z either**: `meta.ω_load:50` finds a file with `Ω_load` 50, and a
  quoted project, user or tag (`project:"ωmega"`) matches whatever the case of its letters.
- **Stepping through a long list with ↓, the selected file's picture comes next**: it waited
  behind every file selected on the way (about 7 s with 20 000 files); those now wait as rows near
  the selection.
- **The first start says that "online only" turns details off for every folder**: Read each
  file's details is one setting for all folders; the words promised it for that folder only.
- **A file's Axes table** (Library, Explore's Values & axes, the Figure page's file contents):
  **From** and **To** are the first and last points (a decreasing sweep starts at its first),
  with a unit prefix (5.12031 GHz, not 5.1203e+9); a variable sweep's axes keep their units there
  and in the search (`unit:Hz` finds it); a file of single numbers says *None* instead of an empty
  table; a metadata group with an entry named "array" is shown and searched as a group; folding a
  metadata group near the end keeps its heading under the pointer. The Library index is built again
  once (its format changed).
- **The search's ⓘ rules give folders**: `folder:2026/03` (any part of a path) and
  `in:"D:/Data/2026"` (one folder and those inside it, as the folder tree writes it).
- **One name for a file on every page**: its title, with the file name beside it where they
  differ (in the Library's list, unless the File name column is shown); Explore tabs of equal
  titles show their file names, and a Figure tab's tooltip gives the file's title.
- **The Library's column titles work with keys**: Enter or Space on a title sorts by it (it opened
  or starred the selected file), Shift+F10 opens the columns menu.
- **Below 900 px, a double-click on a Library row explores the file** (its second click landed in
  the panel that opened over the list, e.g. in the comment).
- **A file renamed or moved outside LBD is followed** by the Library's selected file, found by its
  id ("Renamed outside LBD: it was …, now …"); with no file of its id it says so instead of
  "waiting for the list…" for ever.
- **The Library on a laptop**: the selected file starts narrower below 1400 px, so the list keeps
  Date and Sweep size; a list sorted by a column it can't show says so ("by Date, newest first").
- **Library words and states**: "1 file looks like a copy …", "(still counting …)" while the
  folders are read, "These 3 files have the same identity"; a file that can't be read has Open in
  Explore / Open in Figure off and says what to do; a label box's heading counts labels, not the
  groups they are in (800 tags in 20 groups: Tags · 800).
- **Nothing in the Library moves under the pointer**: List / Pictures sit in the search row (the
  progress notes come and go below them), "Check folders now"'s answer floats over the list's top,
  and the picture grid has no empty strip beside its pictures.
- **The Library's Modified column follows Settings → Library → Show dates in**, as Date does.
- **A file's details say "recovered by …"** beside Written by, for a file recovered after its
  measurement stopped (the measuring program stays the writer).
- **A file's metadata in columns has a line between the columns**, so two entries side by side
  don't read as one line; each value's tooltip names its key.
- **A comment being typed is never replaced** when the labels change on another page meanwhile:
  the box keeps the text, says what the comment was changed to, and saves yours when you leave it
  (**Use that one** takes the other).

**Words and docs** (plan 26)

- The viewer guide says where **File contents** is: a panel of its own, opened by the round ‹ on
  the window's right edge (or the ▴ File contents bar in a narrow window), not "below the figure"
  (F-1101).
- **Settings → Explore → When the data changes** says that a double-click on Reset view turns
  Follow the data on; it said Reset view did, which only shows everything (F-1102).
- **Metadata that can't be stored is refused when it is set**, in every language, and the
  Python, MATLAB and Julia pages now say so in the same words; their type tables said "refused at
  save". What got in by hand afterwards (Python, Julia) is left out at the save with a warning
  and kept as text in `/extra/not_saved` (F-1103).
- Concepts, Consistent figures and Python plotting name all six plot types the viewer draws
  (curves, scatter plots, heat maps, matrices, bars and 3D bars), not only the first three; the
  HTTP API page no longer says Explore refuses a scatter (F-1104).
- The docs name the sections as the UI titles them: the Styles page's **X axis**, **Y axis** and
  **Quantities**, and **⚙ Settings → Memory** (F-1106).
- **File contents says the three version numbers in one sentence**: "file format 1.2, read by
  LBD 2.0.0 (it reads formats up to 3.0)" (this viewer's version), not "Format LBD 1.2" (F-1224). Concepts explains the
  three numbers and lists every format number, categories' `1.4` and `2.2` included (F-1107);
  `lbd.version()`'s help shows today's numbers.
- **Help search lists the Changelog's hits last** (F-1227): its long entries filled the list
  before the page that explains the word.
- **One name for each action, the Figure page's** (F-1105): Explore's Display says **Log x / Log
  y** (was Log horizontal / Log vertical); the plot type is **Heat map** on both pages, in
  messages and on the Styles page's samples (Explore said Map); every file menu says **Open in a
  new browser tab** and **Show in folder** (was Show in Explorer / Finder / file manager; its
  tooltip names the program). The plot's menu says **Mouse and keys… (?)** as the panel's does.
- **Space stars a data file in the Files sidebar's folder tree too** (F-1912), as in the Library
  and the sidebar's Library list; it opened a preview there. A click previews, Enter keeps the file
  open. The Library's key table lists Space, Ctrl+A and the Menu key (Shift+F10).
- The HTTP API page says that duplicating a preset that doesn't exist answers 404.
- **The docs pictures are taken again** with today's viewer (colours, dialog titles, the File
  contents panel, the names above); the overview marks File contents as part 12, and *Saving
  and exporting* says that **Back to saved view** shows only when the file has a saved view.

**File safety on one computer: MATLAB and Julia** (plan 24)

- **MATLAB and Julia: a new file is on the disk before it replaces the old one** (spec §7.1):
  `save`, the Writer's finish and `recover` force the new file to the disk before the rename (and,
  on macOS and Linux, the folder after it; Julia on macOS with `F_FULLFSYNC`), and label edits and
  changes in place force the file after closing it, so a power cut leaves the old file or the new
  one, whole. Julia's `save` replaces the old file in one step (it removed it first before).
- **MATLAB and Julia never remove a measurement that may still run on another computer**
  (spec §7): `recover` and `Writer(..., mode="w")` judge a heartbeat (`name.lbd.live`) by the
  computer it names, never by the file's time. One that names another computer, or **none** (it
  counted as this computer's before), or can't be read, means "may still run there": `recover`
  makes `name (recovered).lbd` and keeps the `.writing` file, saying why; `mode="w"` refuses
  ("… may be measured now on LAB-PC; it is never replaced from here"). Only this computer's own
  stopped heartbeat lets them remove it, as before.
- **MATLAB and Julia: `mode="w"` keeps the old file until the finish** (MATLAB `"Mode", "w"`):
  the old `name.lbd` is no longer removed at the start; the finished measurement replaces it in
  one step, as in Python. A crash or a kill while measuring leaves the old file as it was, beside
  the `.writing` file.
- **MATLAB and Julia say why a file couldn't be written** (the same words in every language):
  "couldn't write sweep.lbd: the disk is full (… free; … needed)", "… it is read-only" (or "the
  folder … is read-only"), "… it is open in <program>; close it there and save again", each ending
  "Nothing was replaced." (MATLAB `lbd:diskFull`, `lbd:readOnly`, `lbd:held`; Julia `LBDError`,
  where `save` threw an `IOError` for a held file before). A read-only file is refused before
  anything is written, on every system. `recover` says first when the disk has no room for a whole
  copy.
- **MATLAB and Julia: a save over a file changed since it was loaded keeps both**: saving a
  loaded dataset back to its file, when another program or LBD Viewer (a saved view, a label)
  changed that file since it was loaded or last saved, writes `name (2).lbd` with a warning
  (MATLAB `lbd:changed`) and returns that path; later saves to the name go there. Before, the
  other change was replaced without a word. A file whose time alone was touched, and the
  dataset's own repeated saves, are no change.
- **MATLAB and Julia repair a finished file left with HDF5's mark** (spec §7.1): a program stopped
  while it changed a finished file in place leaves it marked "open for writing", and every reader
  now says so and names the repair (MATLAB `lbd:marked`): `recover("name.lbd")` repairs a copy,
  checks it, and puts it in place (refused while the file is open, or when it changed meanwhile;
  `keep=true` makes `name (repaired).lbd`). Label edits skip such a file, naming the repair.
  `recover` of a `.writing` file puts the mark back when its data can't be read after all.
- **MATLAB and Julia: the Writer's finish can't break a file given everything at the start**:
  what is given before the first write (now also the saved view) is in the file from the start,
  and when nothing changed after it the finish only renames the file (complete masks stay; every
  LBD reads them as no mask). **`FinishOnCopy` / `finish_on_copy`** (off by default) finishes a
  copy, `name.lbd.finishing`, so a kill at any moment leaves a readable file; it costs one copy
  of the file, and is refused with the numbers when the disk has too little room.
- **MATLAB and Julia warn about a network share on every system** (Linux and macOS too: an NFS,
  SMB, … mount), with the new words: measure into a local folder and copy it afterwards.

**Library search, GitHub style** (plan 22)

- **The search syntax is read by the viewer** (`GET /api/library/parse`): words, `"phrases"`,
  `-` / `NOT`, `OR`, brackets, `field:value` (with `meta.<key>:`), comparisons and ranges for
  numbers, dates and sizes, numbers with units, and `/patterns/`; every mistake (an unclosed quote,
  an unknown field, text where a number belongs, a bad pattern, …) is said with its place, and
  that part is searched as plain text.
- **Search the Library like GitHub**: `rabi -draft` (without), `rabi OR ramsey`, brackets,
  `"exact words"`, one field (`name:`, `value:`, `axis:`, `unit:`, `tag:`, `user:`, `project:`,
  `folder:`, `in:`, `date:`, `points:`, `size:`, `is:starred`, `has:view`, `no:tag`, …), one
  metadata entry (`meta.fridge.T_mxc:<20mK`: numbers with units compared after their prefix, a
  unit only as the file states it), dates and numbers with `>`, `<=` and ranges (`10..50`), and
  `/patterns/` (with a 2 s limit that says how many files weren't checked). Mistakes are said in
  the list's answer (`problems`). The left boxes' counts leave out their own field. The rules:
  the new page **Searching the Library**.
- **Suggestions and stored filters for the search box** (`GET /api/library/suggest`, `POST
  /api/library/text`): field names, labels, value and axis names, units, metadata keys and the
  `is:` / `has:` / `no:` words at the cursor, most used first; a label typed that no file has is
  said with the closest one ("no tag 'papr' — did you mean paper?"). `/api/library/list` can
  search among given files only (`paths`, for the Recent list).
- **The search stays fast**: with 20 000 files, a search of 6 parts and a metadata comparison
  takes about 50 ms here (the search runs once per page of the list; long texts are stored after
  the columns a search reads). For developers: the SQL is checked against a Python reference of
  the same rules over random searches (`test_search_differential.py`).
- **The search box helps while typing** (Library, and the Files sidebar's **Search in these
  files…**): a mistake is underlined in red where it is and said under the box, with "that part is
  searched as plain text" when it is; suggestions at the cursor (field names, labels, value and axis
  names, units, metadata keys, `is:` words; ↑ ↓ choose, Enter or Tab takes one, Esc closes); **ⓘ**
  beside the box shows the rules in a short table, and a click on an example puts it in the box.
- **The left boxes write into the search, and show what is typed** (Library): ticking a tag puts
  `tag:"paper"` in the search box (two tags in one box: `tag:"paper","draft"`, any of them), the
  folder tree `in:"<folder>"`, the date tree `date:2026-03`, ★ `is:starred`, ⚠ `is:conflict`;
  unticking removes it. The other way round, a part typed the way a click writes it ticks its box;
  `-tag:"old"` shows *old* crossed out (⊘, a click removes it); a part a box can't show (part of a
  name, a range, inside `OR` or brackets) leaves the box as it is and its heading says **+ 1 typed
  filter**. The line under the search shows every part as a chip with ×. A browser tab's kept
  filters and a new browser tab's handed-over ones are read once as the same search text. The
  Files sidebar's search joins the Library's by AND (in brackets when either has an `OR`), and its
  **Recent** list is searched by the viewer with the same rules (files outside the open folders
  can't be found; the sidebar says so).
- **The Library's index is built again once** after upgrading (it now also keeps each file's values,
  axes and metadata entries, with numbers and units, for searching by field). Until it is done the
  list fills up as files are read; labels are kept.

**Files and the Writer** (plan 23)

- **A measurement stopped while its Writer finished it is recovered whole** (Python): such a
  file keeps HDF5's "open for writing" mark, which made every program refuse it. `lbd.load` now
  says what happened and to recover it, and `lbd.recover` (also LBD Viewer's Recover) clears the
  mark, as HDF5's `h5clear -s` does, and recovers every measured point and all metadata. With
  `keep=True` a copy is repaired and the file kept is left unchanged. The spec (§7) describes the
  repair. Rarely HDF5 had written only part of the file then: Recover says so at once and keeps
  the file as it was (before, a repaired file of that kind made HDF5 read it again and again for
  minutes).
- **A crash while data is written never marks an integer or boolean point as measured whose
  number didn't reach the file** (Python Writer: the mask is written after the data).
- **Recovering a measurement stopped before its growing axis got a point** says "nothing was
  measured yet … the file can be deleted" instead of failing and leaving a `.rescue` file.
- **`lbd.recover` keeps a file another computer may still measure** (its heartbeat names another
  computer and changed lately): it makes `name (recovered).lbd` and leaves the `.writing` file,
  with a warning saying why, as LBD Viewer does.
- **The Writer can measure again under the same name**: `lbd.Writer(path, mode="w")` (Python; MATLAB
  `"Mode", "w"`, Julia `mode="w"`) replaces `name.lbd` when the new measurement finishes (it stays
  until then) and a stopped `name.lbd.writing` with its heartbeat when it starts; a measurement
  that runs, here or on another computer, is never replaced. The default `mode="x"` refuses as
  before, and its message now says how to replace the file.
- **A file another program holds is never called damaged**: it says it can't be read now (permission
  denied) and to try again once it is released; LBD Viewer's Library tries it again by itself.
- **`close()` again after a Writer couldn't rename its finished file** says to use
  `lbd.recover`, instead of an `AttributeError`.
- **The docs say what a crash keeps**: everything written except at most the last half second.
- **A load and a save keep everything the file had** (Python): `/extra`, groups and datasets other
  programs put in a file (also in `/meta`), attributes LBD doesn't use, and each metadata entry's
  type (an int32, a uint64 serial number, a float32 setting: read as that numpy type, written back
  as it). `lbd.open(..., mode="r+")` and `save()` keep `style_base` (it was dropped, so the figure
  was drawn with a preset of the same name instead). A save that can't copy them (the file they
  came from is gone) says what it left out.
- **Broken files read the same in every language** (`tests/crosslang/broken.py`, a table of 60
  broken and damaged files and what each reader must do; Python here, MATLAB and Julia follow):
  a damaged file says "damaged or incomplete: it ends early" instead of HDF5's text; an axis with
  `NaN` is read with a warning naming it (a save still refuses it and keeps everything in a
  `.rescue` file); a measured mask of another shape is ignored with a warning (it was taken, cut,
  also by `lbd.open`); a `created` that isn't a date and time is read with a warning and saved
  unchanged (it was replaced by the time of the save); a metadata attribute without a value is
  skipped with a warning (it was a `TypeError`). The spec says which of these a reader refuses,
  and that a finished file uses at most HDF5 1.10's formats.
- **A save that raises a file's major format version warns** (an old file with a data point of a
  shape becomes 3.0, which older LBD can't open).

MATLAB and Julia:

- **MATLAB and Julia: the Writer replaces a file only when told**: `lbd.Writer(path,
  "Mode", "w")` / `LBD.Writer(path; mode="w")` replaces `name.lbd`, or a stopped
  `name.lbd.writing` with its heartbeat `name.lbd.live`; the default `"x"` refuses, and its
  message names `Mode="w"` / `mode="w"`. A file being measured now is never replaced: its writer
  holds it here, or its heartbeat names another computer and changed in the last 10 minutes.
- **MATLAB and Julia: `recover` can keep the file being written**:
  `lbd.recover(path, Keep=true)` / `recover(path; keep=true)` makes `name (recovered).lbd` and
  leaves the `.writing` and `.live` files. `recover` keeps them by itself, saying why, when the
  heartbeat names another computer and changed lately, so a synced measurement still running
  there is never removed from here.
- **MATLAB and Julia: a measurement stopped while its file was being finished is recovered**:
  such a file is marked "open for writing", which HDF5 refuses to read; `recover` now
  clears that mark (as HDF5's `h5clear -s` does; on a copy when the file is kept) and recovers
  everything measured. `load` says what happened and to use `recover` (or the viewer's Recover),
  instead of HDF5's "file is not already open for SWMR writing".
- **MATLAB keeps metadata keys as they are in the file**: a key that isn't a MATLAB
  name (`with space`, `a.b`, `1st`) is read under a field name of its own and saved back under its
  own key, no longer renamed; two keys that would give one field name both stay (before, one was
  lost). Two fields that would be saved under one key are refused, naming both.
- **MATLAB reads a file with an unreadable label**: a `users` or `tags` label that isn't
  a JSON list is left out with a warning, as in the other languages, instead of the file failing
  to open.
- **Julia: `w.meta = Dict(...)` on a Writer** works as on a dataset: a Writer's `meta`,
  `plot`, `style`, `style_name` and `title` are set with the dataset's checks and conversions,
  instead of a raw `TypeError` or a mistake found only at the end.

- **MATLAB and Julia: a load → save keeps what LBD doesn't read**: `/extra` (the
  spec's place for other tools' data), other groups at the top of the file, and attributes LBD
  doesn't know on the file, its axes, axis groups and values are written back as they were, also
  by `lbd.open` + save. Before, a save dropped them without a word. What can't be kept (a file
  read with `info`, an attribute of a type the language can't read) is said with a warning.
- **MATLAB keeps metadata types and shapes**: a load → save keeps a one-item list a
  list, a 1-by-3 matrix a matrix, a one-item text list a list, and an axis group's integer axes
  integers (before: saved as one number, a vector, one text, float64).

- **MATLAB and Julia read broken files as the other languages do** (the shared cases in
  `tests/crosslang/broken.py`): a float value marked as booleans, an axis of texts, complex
  numbers or two dimensions, a file without `/axes` or `/values`, a `_parent` that isn't whole
  numbers, a value or axis whose name LBD doesn't allow are refused, naming it (before, some were
  read as wrong data without a word); a file without `/meta`, and a metadata entry without a
  value, are read with a warning.
- **MATLAB and Julia: damaged files are said in words**: a file cut short or overwritten
  in part says it is damaged or incomplete and that a copy or backup may be whole; one that isn't
  an HDF5 file says it isn't an LBD file. MATLAB says when a file was written in a newer HDF5
  format than its HDF5 reads, and to save it again with LBD from Python or Julia. Before: HDF5's
  own error text.
- **MATLAB and Julia: a fixed axis must be finite** (as Python): a file whose axis holds
  NaN or Inf is read with a warning naming it, and a save refuses it, keeping everything in
  `name.lbd.rescue` (MATLAB now writes rescue files too; `lbd.recover` reads one back).
- **MATLAB and Julia keep a `created` that isn't an ISO time**: it is read with a
  warning and saved unchanged, as the spec says, instead of the save being refused.

**Plotting fixes** (plan 23)

- **Typed ticks on a wide axis draw at once.** Two close ticks (say 1 and 1.001 on an axis 200 000
  wide) made the figure never finish and took all memory; a few ticks gave "an axis would get
  5,501 ticks". The minor ticks now go only between evenly typed ticks (none between uneven ones),
  in the viewer and in `lp.plot` alike.
- **Bars: at most 2,000 in one chart.** More took half a minute or longer to draw and held up
  every other figure; such a chart is now refused with the count and "Use Curves", and the Figure
  page doesn't offer Bars for a value whose every axis is longer than that.
- **Exports: at most 20,000 px a side and 200 Mpx.** The largest size a style allows at 2400 dpi
  made a PNG that never finished and a PDF that ran out of memory; such an export (also
  `lp.save`) is now refused at once with its size in pixels and what to lower (the figure's size
  or `figure.dpi`). *Plot settings → Limits* lists these limits.
- **A log scale on a heat map axis with nothing above 0 draws that axis linear**, with a note
  naming it ("y_scale: every place of the axis Power is at or below 0, so it is drawn on a linear
  scale"), instead of a red error. This happened when a log scale carried over from another plot
  type. On a map of points placed anywhere, the points at or below 0 of a log axis are left out
  with a note, as curves do.
- **Explore's zoomed-out maps show the stored numbers.** Their max and min were rounded to 7
  digits, so a map on a large offset (say 5 000 000 000 ± 2) turned one colour when zoomed out, a
  read-out showed numbers that aren't in the file, and values above 3.4 × 10³⁸ became infinite.
  They are kept exactly now; a large map's summary takes a little more memory (counted in the
  Settings → Memory maximum).
- **What can't be drawn is refused naming the setting**, instead of "An unexpected error … This is
  a bug" or matplotlib's own message: math text matplotlib can't read in a typed title, axis label
  or annotation text ("title: '$\frac{1$' isn't valid math text …"; one from the file is shown as
  typed, with a note); a limit at or below 0 on a log axis, or beyond 10²⁰⁰; `C3`-style colours in
  the colour cycle; `legend.numpoints` or `legend.scatterpoints` below 1; the marks span, vline and
  hline (and calls such as `axvspan`) on 3D bars, which have no flat plot to draw them on. Any other
  error inside matplotlib says "matplotlib couldn't draw this plot: …". A phase unwrapped at one
  point is drawn.
- **Style numbers are finite**: NaN and infinity are refused in every number setting (a 3D bars'
  azimuth took them, and a preset then held `NaN`, which isn't JSON), also in `rcparams`.
- **`rcparams.figure.frameon` is refused** (the export and `lp.save` drew it differently); for a
  figure without its background, set `figure.facecolor` to `none`.
- **3D bars draw their letters without the note that annotations are ignored**, and an empty
  setting (`annotations=[]`, `limits={}`) is no setting, so it gets no note either.
- **The notes under a figure are LBD's**: matplotlib's own warnings are said in LBD's words, once
  ("the figure is too small for what is in it …"), and not at all when LBD's note already says it
  (a log scale with values at or below 0); the note about typed ticks outside the range gives the
  range with its unit ("6.99 … 7.01 GHz").

**The viewer stays usable** (plan 23, the whole-project check)

- **A figure that draws for too long is stopped** (Figure page: the picture, Export, Save view's
  check): after 60 s it ends with "This took too long to draw (more than 60 s): the figure of
  a.lbd …", naming what to change back. Figures are drawn in two drawing processes beside the
  viewer, so one slow figure no longer holds up the other tabs' figures, Explore or the pages'
  connection to the viewer. Explore draws as before.
- **The Figure page follows the memory rule** (Settings → Memory), as Explore does: a figure whose
  data is more than the maximum set is refused, naming the setting; more than the free memory, and
  the page asks first (Try anyway). A part of large data (one slice of a cube) is read by part and
  drawn as before. Before, a 1 GB map with a 0.5 GB maximum took 2 minutes and 5.7 GB.
- **Parts of other files kept in memory no longer block a read**: they are a cache, so they are
  dropped first, and a message about the maximum counts only memory that can't be freed.
- **Odd requests are answered with their reason, never "This is a bug"** (every route walked with
  odd input, in a test): a session token with other than ASCII characters is a wrong token (403);
  a path or name with a NUL character is refused saying so (400); a label kind that isn't
  project, users or tags, and a missing-labels entry without its folder, name the field; a
  recover or trash that fails for a known reason (no trash on that drive, the folder read-only)
  says it and that nothing changed (409, was 500).
- **A settings file with a section that isn't an object** (`"library": [1]`, from editing by hand)
  says "settings.json: 'library' must be an object …; fix or delete the file", as other mistakes
  there do; before, every request answered "This is a bug".
- **`lbd-view` starts a viewer when its "running viewer" record is unusable** (`server.json` of
  another shape: `null`, a list, a port that isn't a number). Before, every start ended with a
  traceback until the file was deleted, and from Explorer nothing happened at all.
- **Several files opened together from Explorer give one viewer**: each started its own viewer
  (one per file, each with its own Library index and pages). Now the starts wait for each other
  (a start lock next to `server.json`), and the later ones hand their files to the first.
- **A double-clicked file that is being moved between pages opens once the move has ended**;
  before, nothing visible happened (a message went to a console Explorer doesn't show).
- **Two edits of one data file at once wait for each other** (Save view, labels written into the
  file, ids, updating files to a preset): in "copy and swap" mode one of them failed with "can't
  read: … used by another process". Both changes now end in the file.
- **Two saves to the same new CSV name at once**: the second says "'x.csv' is being saved already;
  choose another name" instead of both succeeding with one lost.
- **settings.json saved with a BOM** (Windows PowerShell 5, some editors) reads; a settings file
  that can't be written (read-only, in use) says "couldn't save settings.json …: it may be
  read-only or open in another program" and leaves no temporary file behind.
- **When the viewer stops under an open page, the page stays**: a red line at the top says "The
  viewer has stopped" and how to start it again, and the page stays as it was, read-only, so its
  tabs and unsaved Figure settings can still be read and copied. Before, the whole page was
  replaced by one line.
- **The system's Save and folder dialogs open in front of the browser** on Windows (Export, Save
  as CSV, Add folder); they could open behind it, unseen.

**Figure page fixes** (plan 23)

- **The value used as the horizontal axis is no longer offered to draw as well**: ticking it gave
  a red error. Its box is disabled, saying it is the horizontal axis; choose an axis as horizontal
  to draw it.
- **Another plot type starts its sliders afresh**, as the page describes: a slider position of the
  old type could name an axis the new one doesn't have (Bars: *"index: no axis named …"*) or the
  axis a scatter plot draws across, and every later change failed with it.
- **Export while the Save dialog is open** (it may open behind the browser window) says so,
  instead of a red error, and after a moment the page says the dialog is open.
- Settings: the notification switch has the setting's name, "Notify me when a measurement ends".
- **A figure that needs more memory than is free asks first** (Try anyway / Cancel, as Explore
  does), for the picture and for Export, instead of a red error.
- Library: a wide Axes table of the selected file scrolls sideways at every width (at 960 px it
  was cut off).
- **Bars offer only what they can draw**: choosing Bars keeps the values that share the groups,
  and a value that would make more than 2,000 bars isn't offered, saying why.

**Explore fixes** (plan 23)

- **Explore no longer draws a file's annotations, title or axis labels**: it takes only the data
  choices of the saved view, as the docs say, so the band and lines of a figure stay on the Figure
  page, and the note about an annotated axis's unit prefix no longer comes up in Explore.
- **A map being measured with planned axes shows each new row**: rows filled in place after the
  file was opened were never read again (the picture stopped growing, cursors there said *not
  measured yet*).
- **A live curve's range is its data's**: opened at its first point, the ± 0.5 shown around that
  point was kept as the data grew, so the curve filled half the plot (Follow the data on).
- **When a measurement finishes, the tab keeps its zoom, cursors and Follow the data** on the
  finished file, as the docs say; before, it showed all of the data and the cursors were gone.
- **A measurement made again under the same name finishes in the page** (the earlier result
  moved or deleted): its tab kept ● and *Measuring* after the end.
- **A heartbeat synced from a computer whose clock is behind** reads *Measuring on …* when first
  seen, not *No sign since …* (its file time is the other computer's): it is judged by when this
  computer saw it.
- **Equations work out every number as a decimal**: `y * 10**-3` was refused with a misleading
  reason, and `2**70 * y` silently gave 0. A number too large (a long whole number,
  `round(y, 10**30)`) is refused at its field instead of a red "unexpected error"; limits typed
  beyond ±1e300 are refused with the reason.
- **The FFT no longer doubles its last term** for an even number of points: a cosine of
  amplitude 0.5 at the highest frequency shows 0.5, not 1.
- **Data shown from a summary because of the maximum in Settings → Memory says so** (and to raise
  it there), instead of "little free memory … close other programs"; an equation alone on such
  a plot is called an equation.
- **Clicking a bar right after switching to 3D bars** no longer gives a red error: cursors kept
  from the plot type before are not asked for (3D bars have none).
- **A file rewritten with a shorter axis opens with its remembered view**: a slider past the new
  end goes to the last position, with a note (it said "This plot can't be shown").
- **A saved cut's file name has its unit once**: a cut at 0.125 mm was named `… y = 125 mmm.lbd`
  (and 0.5 dB `500 mdB`); only units the plots give a prefix get one.
- **`lbd-view --dev` writes every refused request (4xx) to the viewer's log** with its URL and
  answer, to trace a page that repeats one.
- Requests only a stale page could send (a slider or cut position outside its axis, −1 included,
  which saved the last row; chosen positions that aren't whole numbers; a cursor step that isn't
  two numbers; a pixel ratio that isn't a number) are refused with the reason, not answered as an
  unexpected error or silently wrong.
- Operations on a histogram without an All axis turn red with the reason, and the histogram is
  drawn (it was refused whole); a rotation or delay kept for a real value says it applies to
  complex values only.
- Narrow windows: the panel bar's sync chips wrap onto a second line and **+ Panel ▾** stays on
  one; two cursors on a matrix's Re and Im blocks no longer show a difference of the two, and two
  axes with the same name say which is the row and which the column.

**Library and search fixes** (plan 23)

- **Opening a file no longer hides its labels in the Library**: a file the Library had to read
  again when it was clicked (a folder whose details aren't read, as for cloud storage, or a file a
  script had just saved) showed no labels in the list, the search, the boxes and Explore's Labels
  tab until another change. Its labels and copies now stay (F-500).
- **Labels on identical copies match what a fresh look shows**: a copy saved in LBD (and so no
  longer identical) stops showing the original's labels at once, and when a labelled file is moved
  next to its own copy, its labels follow the moved file and both copies show them (F-506).
- **`meta.<key>:*` finds the files that have the entry** (it answered with an error, also inside
  `x,*`) (F-501).
- **A quote left open inside a word is said** (`abc" tag:x`): the quote is read as a plain
  character and the words after it stay words; it used to take the rest of the search into the
  word without a note (F-504).
- **A name pattern ending in `$` works without `.lbd`**: `name:/shot$/` finds `big_shot.lbd` (a
  file name is tried with and without `.lbd` / `.lbd.writing`; plain patterns too) (F-024).
- **A unit that no entry has is said**: `meta.T:<20mK` that finds nothing says "no entry has a unit
  (as the file states it): leave out mK to compare plain numbers", or which unit the entries are in
  (F-025).
- **A file by the end of its id**: `id:`, `from:` and an id pasted into the search also match the
  end of an id (8 characters or more). The start of an id is the time it was made, so files saved
  in the same minute share it; such a start is now said ("4 files have an id starting with …: type
  more of it") (F-505).
- **A file that couldn't be read for a moment is read again**: one held by another program or a
  cloud client, or on a drive that didn't answer, stayed "can't be read" until it changed; it is
  now tried again at the next check. A damaged file or one that isn't LBD still waits for a change
  (F-503).
- **A sync tool's conflict copy of a folder's label file shows at once**: the other computer's
  label changes are shown as soon as the copy arrives (before, only after a label was changed in
  that folder); the next change there writes the merge and moves the copy to the Recycle Bin as
  before. Keys a newer LBD wrote into the copy's entries are kept (F-507).
- **A slow search pattern no longer freezes the viewer**: `/patterns/` are checked in separate
  worker processes. One stuck on a single long text (`name:/(a+)+b/`) is stopped about 3 s after
  it started, with the note "the pattern took too long: N files not checked"; every other page,
  search and check of the folders answers meanwhile. Before, the whole viewer waited, for minutes
  with a long enough name. A pattern is tried on the first 10 000 characters of each piece of text
  (F-502).
- **Two Library texts say what is true**: the missing-files view no longer says "Data files are
  never changed here" (a file you point labels to gets them in the file too, about 2 s later, as
  for any label; its data is never changed), and an empty Library says to add a folder under
  **Folders** (there is no Filters heading).
- **A label in the search stays in its box** when the rest of the search finds no file: it is
  shown with 0, so it can be unticked there (F-508).
- **Esc keeps the search**: a second Esc in the search box no longer empties it (the browser's
  own clearing); the box's × does (F-509).
- **Filters kept from before the new search mean the same**: their words were plain text, so a word
  that is syntax now (`OR`, `-draft`, `name:x`, a quote or bracket) is quoted when they are read,
  by the page and by `POST /api/library/text` alike (F-510).
- **Nested metadata keys as plain words, and phrases with spaces at an end**: `fridge.T_mK` (as
  the suggestions write keys) and `" Qubit"` now find what they name. The Library's index is
  built once more after this update (F-511).
- **An automatic preview says when the file changed since it was drawn** (*file changed since*,
  as for a chosen one), with Update beside it (F-512).
- **An open folder that can't be reached for a moment keeps its files listed** (a network drive
  offline, a folder renamed and back): they stay with their labels, the folder is named as not
  reachable, and nothing is read again when it is back (F-513).
- **The search box keeps its width in a narrow window**: the buttons beside it go under it
  (F-514).
- **`in:` with a path that isn't a full one says so** ("in: takes a full path …; folder: finds any
  part of a folder's path") instead of finding nothing silently (F-515).
- **A leftover `.writing` names its finished file**: when a synced folder brings the finished
  `d.lbd` first and the measurement's stale `d.lbd.writing` later, the `.writing` says it was
  finished as `d.lbd` and that Recover isn't needed (F-115).

**Styles page and settings: fixes** (plan 23)

- **Settings from a newer LBD are never lost** (styles and presets): a preset with settings this
  version doesn't know can be previewed and saved on the Styles page again, which shows them under
  **Kept from a newer LBD**; **Export .lbd.json** carries them and **Import…** takes such a file,
  with a warning naming them. A value this version can't take (e.g. a newer legend place) no
  longer makes the whole style unusable: it is left out with a warning naming it, and kept. So
  are `rcparams` entries this computer's matplotlib doesn't have. `PresetStore.kept(name)` lists
  them; `PresetStore.import_file(..., overwrite=True)` now replaces the preset whole.
- **Fixed scales take decimals and minus signs typed key by key** (Styles page, and All style
  settings on the Figure page): typing `2.5` gave 25. Their numbers apply on Enter or when you
  leave the field, as every other number field; a number not finished is marked, never stored.
- **Renaming the default preset keeps it the default** (it used to make `default` the default).
  Rename is one step on the server (`POST /api/styles/{name}/rename`, `PresetStore.rename`); the
  preset remembers its old names (`PresetStore.renamed_from`), so **Files using it…** lists the
  files saved with an old name too, and **Update** gives them the new name. An update skips a
  file that was saved with another preset since the list was shown, and says so.
- **+ New after "Unsaved changes"** asks for the new name after Save or Discard (it did nothing).
- **100% (print size) survives a display-scaling change**: each calibration is kept with the
  screen's physical size in pixels (`display.screens`: `{key: {px_per_mm, physical}}`; the plain
  numbers stored before still work), and after the system's scaling changed the calibration of
  the same physical screen is used.
- **The system's screen size is offered only on that screen**: `GET /api/screen` also answers
  the main monitor's pixels (`width_px`, `height_px`), and Settings → Display offers its size as
  the bar's start only when this page is on it.
- **Display → Reset this section…** says that every screen's calibration is forgotten.
- **+ New and Duplicate never replace a preset another tab has just made** (they say the name
  exists), and of two saves sent at once from the same copy only one is saved (`PUT
  /api/styles/{name}` takes `new`; the version check is under the store's lock).
- **Bars, 3D bars and Matrix settings** (Styles page): no sample figure shows them; opening one of
  these groups says so and how to see them (a file of that plot type).

**File safety on one computer** (plan 24)

- **Changing a read-only file in place says it is read-only** (every language): `set_labels`
  and saving a file opened with `open(..., "r+")` say "couldn't write f.lbd: it is read-only.
  Nothing was replaced." before the file is opened. Before, Python said another program held the
  file and to try again, and MATLAB and Julia passed on HDF5's own error. The file was always
  kept whole.
- **A new file is on the disk before it replaces the old one** (Python): `save`, the Writer's
  finish, `recover`, the measurement's heartbeat, style presets and CSV saves force the new file
  to the disk (`fsync`; on macOS `F_FULLFSYNC`) before renaming it over the old one, and the folder
  after the rename on macOS and Linux; `set_labels`, `set_plot`, `remove_labels` and `save()` of a
  file opened with `mode="r+"` force the file after changing it. A power cut then leaves the old
  file or the new one, both whole (spec §7.1).
- **A save that can't replace a file says why** (Python): a file another program keeps open says
  "couldn't write sweep.lbd: it is open in <program>; close it there and save again" (still a
  `PermissionError`, now also an `LBDFileError`), and a read-only file or folder says it is
  read-only, at once, instead of "another program kept it open" after 3 s.
- **`lbd.recover` repairs a finished file left with HDF5's "open for writing" mark** (Python): a
  program killed while it changed a file made by the Writer in place (`set_labels`, `set_plot`,
  `lbd.open(..., "r+")`, LBD Viewer writing a label) leaves that mark, and every program refused
  the file. Reading it now says "… was being changed when its program stopped, so HDF5 still marks
  it as open for writing. Its data is most likely intact: lbd.recover(…) (or Repair in LBD Viewer)
  repairs it." `lbd.recover("name.lbd")` repairs a copy beside it, checks that it reads, and puts
  it in the file's place (with `keep=True`: `name (repaired).lbd` beside it). It refuses while a
  program has the file open ("… is open in <program>; close it there, then repair it.") or when
  the file changed meanwhile; a file without the mark has nothing to repair. A file made by
  `save` is never marked (spec §7.1).
- **The Writer warns about a network share on every system** (Python): on macOS and Linux too (an
  NFS, SMB, … mount, read from the system's mount table), not only a mapped drive or
  `\\server\share` on Windows: "<folder> is on a network share: measuring there is not tested and
  a dropped connection can damage the file; measure into a local folder and copy it afterwards."
- **Python never removes a measurement that may still run on another computer**: `lbd.recover`
  and `Writer(mode="w")` judge a heartbeat by the computer it names, never by its file's time (a
  sync tool may deliver it late, clocks differ). A heartbeat naming another computer, none, or one
  that can't be read: `recover` makes `name (recovered).lbd` and keeps the `.writing` file, with a
  warning; `mode="w"` refuses: "… may be measured now on LAB-PC; it is never replaced from here.
  Remove it on LAB-PC, or by hand once you know it stopped." Before, an hour of silence counted
  as stopped. "LAB-PC" and "lab-pc.local" are one computer.
- **Python says why a file couldn't be written, in the words every language uses**: `save`, the
  Writer (its start, a failed write, its finish) and `recover` raise `LBDFileError` (an `OSError`
  and an `LBDError`): "couldn't write sweep.lbd: the disk is full (200 kB free; 1.0 MB needed).
  Nothing was replaced.", "… it is read-only.", "… the folder … is read-only.", "… it is open in
  <program>; close it there and save again." A read-only file is refused before anything is
  written (also by `Writer(mode="w")`), and `recover` checks that there is room for a whole copy
  first ("recovering … needs room for a whole copy (…); the disk has … free.").
- **Python: a save over a file changed since it was loaded keeps both**: saving a dataset back to
  the file it was loaded from (or last saved to), when another program or LBD Viewer changed that
  file since (a view saved, a label written, another script's save), writes `name (2).lbd` with
  the warning "… changed since it was loaded (by another program, or LBD Viewer), so this was saved
  as … (2).lbd. Both are kept; compare them, then delete the one you don't need." and returns that
  path; later saves to the name go there. Before, the other change was gone without a word. A file
  whose time alone was touched, and the dataset's own repeated saves, are no change; saving over
  another existing file replaces it as before (spec §7.1).
- **The Writer's finish has no risky moment when everything was given at the start** (Python): the
  title, description, metadata, labels and now also the saved view and style given before the
  first `write` are in the file from the start, and when nothing was set or changed after it the
  finish doesn't open the file outside SWMR at all (complete `measured` masks stay in the file,
  and read as no mask, spec §1.7). Before, the finish always rewrote them, and a kill in that
  moment could leave a file no program reads.
- **`lbd.Writer(..., finish_on_copy=True)`** (off by default): what was set after the start (an end
  temperature, a note, labels while measuring) is written on a copy, `name.lbd.finishing`, which
  is checked, forced to the disk and renamed; a kill at any moment of the finish leaves a readable
  file (the `.writing` file, or the finished one). It costs one copy of the file and room for it:
  without room it is refused before the copy, "m.lbd couldn't be finished on a copy: it needs
  1.2 GB, the disk has 800 MB free. Free some room, or finish without finish_on_copy." (the
  `.writing` file keeps the measurement).

**LBD Viewer: file safety on one computer** (plan 24)

- **Copy and swap keeps another program's change** (Settings → Library → Edit data files): if a
  script changes the file while the viewer makes its copy, the copy is dropped and the edit made
  once more on the new version, so both changes end in the file; if it changes again, nothing is
  written and the viewer says so ("… was changed by another program while this was saved;
  nothing was written. Try again."). Save view and Update files to the preset check the version
  they read in the edit itself, so a change just before the edit is refused, never written over.
- **The messages say the real reason**: a read-only data file (or, on macOS and Linux, a read-only
  folder) is said to be read-only, no longer "may be open in another program", and is refused
  before anything is copied; a full disk when writing the label file says the disk is full, with
  how much is free and needed; an error of an LBD module about a file (`lbd.LBDFileError`) is
  shown with its own words, not after "can't read:".
- **Settings → Library → Edit data files says what each way survives**: in place, a stop in its
  10 ms is put right by Repair, a power cut then can still damage the file; copy and swap, a power
  cut leaves the old file or the new one.
- **Move to Recycle Bin on a network drive says what may happen** (Library and Folders panel):
  "This folder is on a network drive. There may be no Recycle Bin there (the NAS may have its
  own), so the file may be deleted for good. Delete it?" (`GET /api/file/network`; each open
  folder's `network` in the Library status).
- **Files left after a program stopped are shown** beside the Library's status line: temporary
  files of a save, copy and swap, a finish on a copy or the label file (`*.lbd.tmp-*`,
  `*.lbd.finishing`, `.lbd-library.json.tmp-*`, a `*.lbd.live` without its `.lbd.writing`) over an
  hour old: "Left after a program stopped: 2 files, 1.2 GB. Move them to the Recycle Bin?". A
  question lists them first; they are never removed by themselves (`left_behind` in `GET
  /api/library/status`, `POST /api/library/left-behind/trash`).
- **The first start's "Where is each folder kept?"** says which sync tools are safe: one that
  keeps both copies (Synology Drive, OneDrive, Dropbox, Syncthing), not one that keeps only the
  newest, with a link to Help → Several computers.
- **The viewer's writes are on the disk before they replace anything**: copy and swap forces its
  copy before the swap and the folder after it, an in-place edit forces the file once closed, and
  the label file, the settings, the summaries of large data and Duplicate's copy go through
  `lbd._durable` the same way. A finished file HDF5 still marks as open for writing is never
  edited (Save view, labels, ids, Update files to the preset): the viewer says what lbd says,
  naming Repair.
- **Repair** a file a program stopped while changing it (HDF5 still marks it as open for
  writing, and every program refuses it): the Library's box for an unreadable file, Explore and
  Figure say so in plain words and offer **Repair**, which copies the file, clears the mark on the
  copy, checks it and puts it in the file's place (`lbd.recover`, `POST /api/file/repair`). If a
  program still has it open or it changes meanwhile, nothing is replaced and lbd's words say why.
  The label writer leaves such a file alone and names Repair.

**Documentation**

- *Writing while measuring* has two new sections: **One save, or the Writer?** (one-time writing
  against live writing, and when to use which) and **Values known only at the end** (what is
  written at the start and what at the finish, `finish_on_copy`), each with examples in every
  language, run by the doc checks. The page also says how to repair a finished file HDF5 still
  marks as open, that a heartbeat from another computer is never judged by its time, and that the
  network warning holds on every system.
- *Several computers* starts with **Before you sync**: six things LBD can't do for you (a sync tool
  that keeps both copies, one LBD version, clocks from the network, the set-aside label file,
  what is uploaded again, measuring locally). "Both copies hold the same data" and "nothing is
  lost" now say when they hold.
- Troubleshooting: the read-only, full-disk and "(2)" save messages; the API reference's
  `LBDFileError` row covers files that can't be written.
- *Plot settings → Annotations* no longer gives `set_xlim` as an example call (`limits` does it, so
  it is refused); the "one home for each setting" rule lists every refused call, limits and ticks
  included; the Marks table no longer swallows the next sentence (tests check all three). The
  example style file `thesis.lbd.json` (`examples/make_examples.py`) loads without a warning (a
  test loads every example style).
- A new example, **Statistics and other computed plots**: mean ± standard deviation with error bars
  and a histogram from a file, computed with numpy and drawn in LBD's style (figures draw the
  stored numbers).
- The format has no order of values and axes: readers list them by name, so the default plot is the
  first value by name (the spec and the `values` plot setting say so; tests in every language).
- **How a figure gets its style, described as it works**: a file you saved a view in keeps the
  style saved in it, until you update it on the Styles page; only files without a saved style
  follow their preset or the default (How LBD works, How styles work, Consistent figures, the
  Quick start's step 5, Which function).
- **Labels are written into the data file too**, about 2 s after an edit (the data is never
  touched): the Library page and Several computers said data files never change for a label.
- **The Help inside the viewer never goes online**: its pages no longer ask GitHub for the
  repository's stars and latest version (only the published site links the repository).
- Smaller corrections: format and `version()` numbers, the style file's `lbd_style` number,
  *(one curve)*, Matrix's Row sums (Explore only) and its **From the data** colour range,
  Explore's **Cursors** tab and **Processing** section, where Explore's remembered views are kept,
  the first start's folder question, and **Folders → + Add folder** in the Library.

**For developers**

- **The HTTP API page describes every route** (15 were missing: the CSV saves and their progress,
  the summaries, the live state, plot types, the label managing routes, the Save dialog, and
  more), and the error list names 409 for memory asks and 503 for busy drawing. A test compares
  the viewer's routes with the page, both ways.
- **Figures are drawn in worker processes** (`viewer/src/lbd_viewer/workers.py`): a small pool of
  long-lived processes with matplotlib already imported, each task with a time limit; a task past
  it has its process ended and replaced.
- **Nothing names the coming version before its release**: `bump_version.py --dev` starts the
  CHANGELOG with `## Unreleased`, and a text that must name the coming version says
  `{next version}`, written in at the release (`check_versions.py` refuses a release with one left).
  The build scripts stamp the commit (`scripts/stamp_build.py`). *Releases* explains both.
- Tests that failed under load wait for the event instead of a fixed time; the packaging tests also
  run from a PowerShell terminal (they took the WSL launcher for their shell).
- **A hung test no longer holds the whole run.** A browser test still running after 5 minutes
  (`LBD_E2E_TEST_LIMIT`) prints where every thread is and ends its process, and the others go on. A
  suite's command still running after 90 minutes (`test_all.py --suite-limit MIN`) is stopped, with
  everything it started, and its output so far is shown.
- The cross-language test of reading a measurement while it is written no longer fails on a busy
  computer: MATLAB warms up before the measurement starts, and if no read succeeds it says the last
  refusal.
- A test that failed while the suites ran side by side runs again alone **by name**: with no cached
  failures, `--lf` ran the whole browser suite again (half an hour).
- **Crash points** (plan 24): with `LBD_CRASH_AT=<name>` the Python module ends its process (exit
  code 3, as a kill) at that named step of the Writer's start and finish, `save`, an in-place edit
  (`set_labels`, `set_plot`, `remove_labels`, `save()` of `lbd.open(..., "r+")`), `recover` and
  the repair; nothing happens without it. The names, the same in every language, are in
  `tests/crosslang/README.md`; the crash tests use them instead of patching the module.
- **The shared broken-file table has a finished file left with HDF5's mark** (`marked.lbd`, plan 24):
  every reader must name the repair, and Python's `recover` must repair it; MATLAB and Julia may
  still say it their earlier way until their repair is built. Python's live fixture in the
  cross-language matrix is finished with `finish_on_copy=True`, so every language reads such a file.

## 2.0.0 (2026-11-16)

**Changes to how things behave** (read these when upgrading)

- **A Library preview stays when its file changes.** It is no longer drawn again when data is
  added: right-click → **Update preview** draws it again (it asks first for a picture chosen in
  Explore). An automatic preview is now **one panel**: the plot saved in the file (Save view,
  `lbd.set_plot`) when it has one, else its first value that isn't a single number (before: up to
  four values side by side, ignoring the saved plot). Several panels come only from Explore's
  **Use as Library picture**, now with a thin frame around each and a gap between them. A file
  being measured shows **Live** in place of its preview. Pictures drawn before are kept as they are.
- **Explore's numbers get a unit prefix by the plots' rule.** Only a unit on the plots' list
  (`Hz s V A W Ω Ohm F H T K m g J C S Pa N eV Wb`, compared whole) gets a prefix; every other
  unit is shown as stored. Before, the cursor read-outs and tables put a prefix on almost any
  unit: 0.75 mm read "750 mmm", 5000 kHz "5 kkHz", 1500 counts "1.5 kcounts". Now K gets one
  (2 mK), as on the plots; rad, ppm and V*s no longer do. Very large or small numbers of a unit
  without a prefix are written as 2e−7 V/cm.
- **A value on two levels of an axis group opens as a map**, no longer against its point number.
- **The Library's dates are in one time zone.** Date, the pictures and the Files sidebar show every
  file's time in this computer's time zone, so they can be compared; before, each date was as
  written in its file, with the file's zone when it differed. **Settings → Library → Show dates
  in** chooses another zone or **As written in the file**, and a date's tooltip gives the other
  form. A file's Created line, the date tree and the date filter stay as written.
- **Saving asks where, with the system's Save dialog** (Explore's Save as CSV and Save picture as
  PNG; before: always next to the data file, or the browser's Downloads). Save as CSV has two
  steps: the choices, then **Next** shows the size, the columns and any warnings before **Save…**.
  **Every save writes one file**: "all panels" holds the panels with the same axes, the others are
  left out and named (before: one file per set of axes).

- **CSV files always have the units stored in the file** (Hz, not GHz). Save as CSV no longer
  has a Units choice, and `lbd.plot.table` no longer takes `units=`: a script still passing it
  gets an error saying to remove it. Each choice of the Save as CSV dialog says what it does when
  you point at it.

- **A save never loses the measurement** (every language). Metadata, the saved view, the style
  and `created` are checked when they are set, so a mistake shows before measuring. Python and
  Julia: a setting that still can't be stored (changed by hand afterwards) is left out with a
  warning, everything else is saved, and its text is kept in the file's `/extra/not_saved`;
  data that can't make a valid file is kept as it is in `name.lbd.rescue`, which `recover`
  reads back. `check()` (Python `d.check()`, MATLAB `d.check()`, Julia `LBD.check(d)`) lists
  what a save would refuse, and a dry run (`dry_run=True`, `DryRun=true`) checks the folder too,
  writing nothing. Python's `d.save` returns the path with `left_out`.

- **The Library writes labels into the data files.** A star, project, users, tags or comment
  set in the Library is written into the `.lbd` file about 2 s after the last edit (and before
  the viewer closes), so labels go with a file that is copied or moved. Labels already given
  are written in once, in the background. Labels a script wrote into a file show in the Library;
  label by label, the newer change wins. A file that can't be changed now (being measured,
  read-only, open elsewhere) gets them later, and the Library says why they aren't in it yet. Only
  the computer that made a change writes it, so two computers on one synced folder never both
  write a file. Copies of one measurement are compared by their data, so different labels don't
  make them "copies that differ". The label file stays, and keeps an entry whose labels were all
  removed (the removal counts).

- **Settings → Library → Edit data files: In place or Copy and swap.** Every change LBD makes
  to a finished data file (giving it an id, New measurement, Save view, its labels) follows it.
  In place (the default) takes about 10 ms at any size. Copy and swap writes a complete copy and
  puts it in the file's place, so even a power cut can't damage the file; it needs room on the
  disk for the copy (and says so if there isn't any) and takes about 1 s per GB.

- **Labels in the data file** (file format 1.3 / 2.1, spec §1.9). A file can hold its labels:
  star, project, users, tags and comment, so they go wherever the file is copied or moved.
  Python: `d.labels` (`d.labels.star = True`, `d.add_tags("calibration")`, or a dict), also on
  `lbd.Writer`; `lbd.set_labels`, `lbd.remove_labels` and `lbd.labels` for an existing file,
  without loading or rewriting its data. MATLAB: `d.Labels` (a struct), `d.addTags`,
  `lbd.setLabels`, `lbd.removeLabels`, `lbd.labels`. Julia: `d.labels`, `add_tags!`,
  `LBD.set_labels`, `LBD.remove_labels`, `LBD.labels`. Each label is checked when it is set.
  Every language keeps a file's labels when it saves it again. A file with labels is written as
  format 1.3 (2.1 with an axis group); older LBD reads it and ignores the labels.

- **File format 2.0: variable sweeps** (axis groups, spec §1.8; every language). A sweep whose
  inner points depend on the outer ones (frequencies chosen per power, a different number of
  points per row, adaptive points) is stored as an axis group: only the measured points, level
  by level. Writers write 2.0 only for a file with an axis group; **every other file is still
  written as 1.2**, so older LBD keeps reading it. **LBD older than 2.0 can't open file format 2.0 files**
  ("please update"). `lbd.version()` gives `"2.0"`, the newest format read and written. See
  *Concepts → Variable sweeps* and *Grid or group?*.

- **A value's `axes` are what was swept** (every language). The dimensions of a data point
  (`shape=`, format 1.2) are no longer axes of the dataset: `d.axes` holds only sweep axes, and
  the value describes its data point with `point_shape` and `elements`; new is `dims`, how the
  sweep part is stored (`[("amp",)]`, or `[("A", "B")]` for a group's points). Gone: Python
  `v.point_axes` and `d.axes["bloch_dim1"]`; MATLAB `PointAxes` and `Axes.bloch_dim1` (new
  `PointShape`, `Dims`); Julia `v.point_axes` and `d.axes["bloch_dim1"]` (`v.point_shape` is a
  field now, `v.dims` new). `data` and the file are unchanged (the file still stores a data
  point's dimensions as axes with `role="point"`).

- **File format 1.1: every file gets an `id`** (every language). It is the measurement's
  identity, so LBD can recognise the same measurement in two places: a UUID version 7 (RFC 9562)
  made at the first save from the time and the operating system's random bits, with nothing to
  set up or coordinate. Saving again to the same file keeps it; **saving to another file gives
  that file a new id**, with `parent_id` naming the one it was made from (`new_id()` /
  `newId()` / `new_id!` does it on purpose). 1.0 files stay valid (they get an id at their next
  save); readers for 1.0 read 1.1 files with a warning. Explore's saved cuts record their
  source's id as `parent_id`.

- **`created` is when the data was created, and saving again keeps it** (every language).
  Before, each save set it to the time of that save, so a file loaded and saved again got a new
  date. Now it can be given (`lbd.Dataset(created=...)`, MATLAB `Created=`, Julia `created=`; a
  datetime or ISO-8601 text), is filled with the time of the first save when not given, and is
  written unchanged afterwards. Files and readers are unchanged (format 1.0).

- The viewer has three workspaces, switched at the top left: **Library** (find files), **Explore**
  (look at data) and **Figure** (what the Data page was: figures, styles, export). Double-clicking
  a data file opens it in Explore now; data files opened from Explorer / Finder too, unless
  **⚙ → Data files … open in → Figure** is chosen. **Styles** and **Language modules** moved to
  the right of the header. Each browser tab keeps the workspace it shows across a reload.

- **The Folders panel of Explore and Figure is now the Files sidebar.** It lists the Library's
  files with this browser tab's filters (folder, date, search, labels): narrow them down in the
  Library, then step through them with ↑ ↓ in Explore or Figure. Its search narrows only the
  sidebar; **Edit ↗** goes to the Library. The folder tree is still there as a list to switch on
  (**⚙ → Files sidebar → Folders**; in Figure with images and style files, in Explore with data
  files only), with **Starred** and **Recent**. Folders are added and removed in the Library
  only (**Filters → + Add folder**). The sidebar's toggle is ◧‹ inside it and ◧› at the left
  of the tab row. **⋯** next to its search shows each file on **two lines** (the default: the
  fields you tick on a second line), **one line**, or as **columns** that sort the sidebar only,
  with column widths dragged and kept; the name is the title or the file name.

- **The installers refuse an older version.** On Windows and Linux, installing a version older
  than the one installed stops with a message: to go back, uninstall first, then install the
  older one (settings and Library are kept). On macOS, an older app started after a newer one
  says so once, and carries on. Settings that only a newer version knows are now kept when an
  older one saves its settings.

**Viewer**

- **Values & axes of a variable sweep say what they are.** A value shows its real axes (A, B,
  not only B) and its shape in steps ("40 steps × 1–40 (820 points)"); the inner axis counts its
  points per step ("1–40 per step (820 in all)"), its From and To are its real values over the
  file, and a short note says what it depends on ("variable sweep: depends on A"). Before, the
  inner axis showed its total like a number of steps, and a note about point numbers that is no
  longer true.
- **Curves of a variable sweep use its real axes** (Explore, Figure, `lp.plot`, CSV). Against
  the inner coordinate (Frequency chosen per Power) there is one curve per outer step, each with
  its own points; against the outer axis, one curve per position in a step ("point 3 of each
  step"); the position inside a step is last in Horizontal. A value with one number per step (Q
  per power) joins with Power horizontal, and says why it can't against Frequency. Before, these
  curves were drawn against the point number. Groups of three levels still are, with a note.
- **Clearer section titles in Values & axes** (Explore's inspector at the right or below, the
  Library, the Figure page). Values, Axes and Metadata are a little larger, in the text colour,
  with a line under them and more space above each section; in the narrow list at the right the
  names are no longer bold and the lines between them are lighter, so the sections stand out.
- **New files appear in the Library in about a second**, told by the system's notifications,
  no longer by looking through every open folder every 3 seconds (60 when the Library isn't
  shown). Every folder is still looked through at start and every 7 minutes, in case a notice was
  lost. A folder on a network drive is looked through every 60 seconds instead, and one where
  notifications can't be had every 10 seconds; the status line says how the folders are watched
  (point at it for each folder and why).
- **Check folders now** in the Library (next to the search box) looks through the open folders
  at once, for a file that should be listed but isn't yet. It says what it found ("3 new files",
  "Nothing new", changed, moved and gone files) and names every folder it couldn't read, with why.
- **Row as curve and Save row on a variable sweep's map** (Explore, drawn as Rows). The row
  through the cursor is its step: shown as a curve against the real inner coordinate, or saved
  (.lbd and CSV) with that step's stored points; a column is the cursor's place in each step,
  against the outer axis. Drawn as nearest points or smooth, they stay greyed, now with a tip
  saying why; the plot's right-click menu greys them the same way (before, it didn't).
- **Equal axes no longer starts on for the I/Q plane.** Tick it under Display. It now counts
  stored units, so a circle stays a circle when the two axes show other prefixes.
- **Grid and Equal axes on Curves and Scatter** (Display, Explore and Figure; `options.grid`,
  `options.equal` in `lp.plot`). Grid starts as the style says and can be turned on or off per
  plot. With Sync x, a panel with Equal axes widens only its own view.
- **Operations per plot type, and three on Scatter** (Explore). Each plot type lists only the
  operations it offers: Curves and Map all; Matrix, Bars and 3D bars Subtract the mean and
  Normalize (before: also Derivative, Smooth, Subtract the first and previous trace); Histogram
  the complex ones, Subtract the mean, Normalize, Derivative and Smooth; Scatter now Rotation,
  Auto-rotate (on the I/Q plane) and Subtract the mean. An operation a type doesn't offer, from a
  view made on another type, is left out with a note instead of an error.
- **A scatter plot too large to hold can be saved as CSV** (Explore): its points are read from
  the file part by part while the file is written, with progress and Cancel. Before, it was
  refused.
- **Legend dots are big enough to see their colour**, whatever the size of the plotted points (a
  scatter plot of small points, the strips beside it, curves with points): at least 6 pt.
- **A new page starts on the Library**, not on an empty Explore. A page opened for a file still
  starts on that file, and a reload stays where it was. Going to Explore or Figure with nothing
  open there shows the Files bar (in a narrow window, its drawer), even if it was hidden.
- **Explore opens a new file with its first value**, not four panels: **Settings → Explore →
  Panels for a new file** chooses first value only, at most 2 … 5, or all (up to six). **+ Panel →
  Open all** adds the values not shown, and a panel's menu has **Move left** and **Move right**.
- **A file opened again in Explore keeps what you choose.** **Settings → Explore → Kept when a
  file is opened again**: by default panels, plot, traces, colours and scales, colour limits and
  sliders come back; operations and equations, zoom, sync and cursor options start afresh
  (before, everything came back, cursors too). Cursor positions always start afresh; a kept zoom
  is not used once the file changed. **Forget this view** is now **Reset all**.
- **The first start asks what matters for your data**: your folders; for each, whether it is on this
  computer only, synced with other computers, or in the cloud with files kept online only (which
  turns off reading each file's details); for a synced folder, how data files are edited (in place
  or copy and swap, both explained); which previews the Library draws (every file reads every
  file); and whether to check online for new versions. It asks until
  answered. After an upgrade only the last question is asked. It replaces the Library's notice about
  cloud folders. Each question starts with its first answer chosen; a folder added by mistake can be
  removed; nothing is saved, and no folder is read, until **Start**.
- **A fast measurement's status line no longer shows "0 of 50 points"** next to "60 %": the
  count, rounded to the measurement's pace, now keeps at least its leading digit.
- **Dates and times are written one way everywhere** (2026-03-14 23:30), also when the browser is
  set to another language: the Library's "Drawn on", a measurement's status line, "Updated" after a
  change on disk and Settings → About were written in the browser's language (e.g. "2026年11月13日
  下午5:46" in English text).
- **A question asked while the last one's change was still being made** (two settings changed
  quickly) could keep its button greyed out, or close by itself; it now starts afresh.
- **The check for new versions can be turned off** (Settings → About → Check for new versions
  online), and it runs only when allowed: asked at the first start, not before.
- **Settings that change a lot ask first** and say what will happen: how data files are edited, reading
  each file's details, previews of every file, less room for summaries than they take, and emptying
  the picture cache or the summaries. A reset names those it would switch; a risky memory limit is
  warned about under its field.
- **Settings → Explore → Reset this section** puts the Explore settings back; it did nothing.
- **Settings → Explore → New plots start with**: Grid on Curves, Show points on Curves, Grid on
  Scatter, each on its own. On: a new plot in Explore starts with it; off: as before (Grid as the
  style says). A tick under Display still changes one plot; the Figure page is not affected.
- **A cursor shows in its colour on a dark Scatter, Histogram or Bars picture** (dark theme). Its
  edge was white and wider than its red line, so the cursor looked white.
- **Project, Users and Tags line up with "Starred only"** in the Library's Labels, instead of
  looking like items inside it.
- **A label change no longer makes others wait on a busy computer.** The first change in a
  program loaded the plotting code while it held the folder's labels lock; on a busy computer that
  took seconds, and other programs changing the same folder's labels could give up after 15 s.
- **A Labels tab in Explore** (the inspector, or the tag button beside ⓘ): the file's star,
  project, users, tags and comment, edited as in the Library, which shows a change at once. The
  inspector's tabs wrap rather than being cut in a narrow panel, and a label picker stays inside
  the window.
- **Look options are under Display.** Data says what is plotted, Display how it looks: a
  histogram's Bins, Draw and Vertical axis; Scatter's Equal axes and Histograms beside the plot;
  a map's Cells; a matrix's Numbers, Significant digits, Row sums and Colour range; Bars' Bars and
  Values on the bars; 3D bars' angle. The Figure page has a Display section for them too.
  Histogram's second log switch (**Log**, the same as **Log vertical**) is gone.
- **All of an axis on Bars** (Explore, Figure, `lp.plot`). An axis that isn't Groups or Bars in a
  group can be **All** instead of a slider, as on Histogram and Scatter: each bar then stands for
  all its numbers, and **Bar shows** chooses Mean (the default), Median, Max, Min or Sum; empty
  points are left out, and the vertical axis says which ("Mean of |S21|"). **Error bars** (under
  Display, off at first) draw one standard deviation on each bar. In `lp.plot`: `all=[...]`,
  `options={"stat": "median", "errors": True}`.
- **Show points on curves** (Display, Explore and Figure; `options={"points": True}` in
  `lp.plot`). A small dot on the stored points, off by default; Open in Figure keeps it. Explore
  draws one stored point per pixel that holds points, at every zoom: dots in one pixel would cover
  each other, so it looks the same, and a one-point spike keeps its dot. Where a curve has more
  than two points per pixel column the dots shrink to the line's width; with more than 1.5
  million points in view they are left out, with a note.
- **No value is locked in Curves** (Explore). A value on another axis, or with a third unit, used
  to be greyed out, and with one value ticked nothing could be changed; now clicking it shows it in
  that panel instead (its tip says so), as Histogram and Scatter already did.
- **Fixed: a right-hand axis squashed its curves** (Explore, two units in one panel). On a linear
  vertical scale each side now fills the height with its own range (temperatures beside a
  pressure no longer use 2 % of it); on **Log vertical** the middles of the two ranges line up as
  before. **Fixed:** two units in one Explore panel no longer show a red "the vertical axis shows
  no unit": each has its own axis there (the Figure page, with one axis, still says so in its
  notes).
- **A slider no longer moves the plot** (Explore, curves and scatter). While a slider steps
  through a measurement, the unit prefix, the plot's size and (until you zoom) its limits stay the
  same at every step, so the steps can be compared; before, a step could change the unit (mV to V)
  and leave the old limits, showing the points as a dot, and Equal axes widened the view a little
  more at each step.
- **Fixed: the Display controls jumped while a measurement grew** (a map's colour range shrank
  for a moment each time the file was read again).

- **A plot's layout depends only on its panel's size** (Explore). Two panels of one size have
  plots of one size, whatever came before (the window resized, F12 opened and closed, another
  value or slider step), and a colour bar is never pushed out of the picture. The margins are
  worked out from the style's font sizes; a label too long for its room ends in "…" instead of
  being cut off.

- **Fixed: a red "This file can't be read" when a measurement finished** while it was selected in
  the Library. The selection now follows the finished file, as open tabs do; a file that is
  briefly gone (renamed, moved) says so plainly instead of being called a bad file.

- **Fixed: a red "This plot can't be shown" after leaving Explore idle.** The server closes a view
  unused for 10 minutes; the first click, key, zoom, cursor, Peak or size change after that opened
  it again but showed an error on every panel. Now the view opens again quietly ("Drawing…"), the
  request is done on it, and several requests share one reopening.

- **LBD tells you when a new version is out.** At most once a day, when the viewer starts, it
  asks GitHub for the latest release (5 s at most, in the background, sending only the program's
  name and version; quiet without internet). **Settings → About** shows *"LBD X is available"*
  with its release page, the install command and **Check now**. On the first start of a day with
  a newer version, one page shows a reminder: Remind later, Install… (Settings → About) or Never
  remind (this version only). LBD never downloads or installs anything by itself. `--dev` skips
  the check.

- **Install with one command**, on every system: `install.ps1` (Windows, PowerShell),
  `install.sh` (Linux) and `install-macos.sh` (macOS) come with each release. Each downloads the
  latest release's installer, checks its SHA-256 checksum against the release's new
  `SHA256SUMS` file, and runs it (on macOS: copies the app to Applications). The commands are
  in the README and *Install*. The Linux package's `install.sh` takes `--desktop`, `--no-desktop`,
  `--menu` and `--no-menu` to answer its shortcut questions.

- **The installers stop a running viewer gently** before replacing it: `lbd-view --stop` asks
  the viewer to stop (labels still waiting are written into their files first) and waits up to
  10 s; only then is it stopped by force. The Linux install keeps `uninstall.sh` next to the
  app (`~/.local/share/lbd-viewer/uninstall.sh`).

- **Fixed: changing the plot type while a picture was drawn** (for example a map to Scatter on a busy
  computer) could show "This plot can't be shown". Each Explore view now finishes one change before
  the next step reads it.
- **Fixed: Settings broke after "Another time zone"** (Library → Show dates in). The time zone list
  stood beside the first one and squeezed the setting's name and help into a strip of single
  letters, with the list at the window's edge. It now goes under the first list, and every
  setting's name and help keep a minimum width.
- **Fixed: label changes refused on a busy computer.** When several programs change labels in one
  folder, a change now waits its turn for up to 15 s (before: 3 s), and the Library shows
  "Saving labels…" while it waits. A change that is refused in the end is shown as an error that
  says it was not made, and why. A program that works long keeps its lock fresh, so it is never
  mistaken for one that crashed, and a lock left behind is recognised by its time not changing,
  so clocks that differ between computers no longer matter.

- **Ctrl+C stops the viewer within a second or two**, and it prints one line, "LBD viewer
  stopped", not error text (before: 8 to 15 s with a page open, and three `Traceback` blocks). A
  save in progress finishes first, and labels still waiting are written into their files.
- **The viewer stays up under an open page after the computer slept.** On waking, the open
  pages get 15 seconds to say they are there before the viewer counts them as closed; before, it
  could stop at once, as the sleep counted as time without a page.
- **A preview worker no longer stays behind** when the viewer is killed or crashes: it stops by
  itself within a few seconds (before, it kept running, holding memory and keeping files open).

- **⚙ Settings are a dialog with sections** (General, Library, Files sidebar, Memory,
  Measurements) instead of one long menu: each setting with its name, a line about it and its
  control (switches, choices side by side); **Find a setting…**; a dot on a section that was
  changed and **Reset this section…**; Esc or a click beside it closes it (moving the mouse away
  no longer does). `#settings/memory` in the address opens a section.
- **Library: removing a folder asks first.** The **×** on the folders is gone (it moved the
  counts); right-click a folder or its **⋯** → **Remove from the Library…** says how many files
  leave the Library, how many have labels, the labels only they have, and open tabs showing
  them. Nothing on disk changes. The same menu shows the folder in Explorer / Finder and copies
  its path.
- **Explore: files open on a computer short of memory.** With little memory free (other
  programs open), small files were refused ("small enough to show without a summary", "show one
  value at a time"), and the equations' list of names was empty. Now a value under 64 MB is
  always read whole, **Leave free** is 0 unless set (the automatic 2 GB / 10 % reserve is gone; a
  number you set is kept), and a plot summarised only for lack of free memory says so once.
- **Explore: a steady tab bar.** It is 30 px high with or without files (it grew by 34 px when
  the first file opened); right-click on its empty part lists the tabs and has **Close all**.
  The copy icon sits right after the file's path.
- **Explore: resizable columns.** Drag the inner edge of the controls or of the inspector (on
  the right, or the strip below) to resize it; double-click it for the default size.
- **Explore: a map's axes as one block.** Horizontal and vertical are two drop-downs of the same
  width, with the swap button ⇅ beside both; curves keep the horizontal one in the same place.
- **Explore: a cursors sync, and syncs that line up at once.** A fourth chip, **cursors**, shares
  the cursors between panels with the same horizontal axis; **x** and **y** now only zoom and pan
  together (a view saved before keeps sharing its cursors as its x did). Turning a chip on lines
  the panels up with the active one at once, not only from the next zoom.
- **Explore: Names and functions** is a short table: the names and what they stand for, the
  functions in groups, examples; a click puts one into the equation field used last.
- **Explore: the cursors.** Cursor 2 has a **×**; **Remove** is now **Remove cursors**, beside the
  cursor types (with Undo), apart from **Move cursor 1 to the Max / Min / Peak**. The line under
  a panel's title has a row per cursor (nothing cut off in a usual panel; the whole text when you
  point at it), "Click the plot …" shows only in the active panel, the inspector's numbers wrap
  to its width, and a mean that is zero up to rounding reads 0 (not 2.8e−17).
- **CSV files name the measurement's id** (Save as CSV, `lbd.plot.table`): `# id: …` (and
  `# made from: …`) in the comments, so a CSV found later can be traced back to its `.lbd` file.
- **Library: find a file by its id.** Paste an id, its start, or the `# id: …` line of a CSV into
  the search box: the file, its copies and the files made from it. A file's details show its id
  with a copy button.
- **The whole file as CSV.** Save as CSV's **How much → the whole file** (also in the file's **⋯**
  menu and the Library's right-click menu) saves every point as stored, for any number of axes:
  you choose one group of values on the same axes, a file bigger than memory is read part by
  part. For scripts: `lbd.plot.groups(d)` and `lbd.plot.table(d, group="S21")`.
- **Explore: a row, column or trace as CSV.** The Cursors tab's buttons save the line through
  cursor 1 as CSV, for this panel or all panels with the same cut (one file, a column each). The
  `.lbd` cut is in the plot's right-click menu, and asks where with the Save dialog too.
- **Explore: the sync toggles are explained**: their tooltips say what each links and between
  which panels (sliders: what a slider is), and *Explore → Sync* in the Help has examples.
- **Explore: Values & axes as a list.** In the narrow side panel each value and axis is a small
  block of lines, so nothing needs sideways scrolling (a wide panel keeps the tables).
- **Library: labels look like what they are.** Project, Users and Tags sit indented under **Labels**,
  without lines between them; they looked like sections of their own.
- **Library: the label pop-out stays inside the pane.** It moves left at the window's edge; it went
  past it, and the right pane scrolled sideways.
- **Files tab: sort by name or date**, with two buttons in every layout (Explore and Figure); only
  the Columns layout could sort before. It never changes the Library's order.
- **Library: a more useful Pictures view.** **Name** and **Date** sort the pictures (one order with
  the list), and **⋯** chooses what each picture shows: its title or file name, and any of the
  fields, such as sweep size, project or tags.
- **The version is in Settings → About**, no longer in the header.
- **Explore: two cursors, both cuts.** With two cursors, the cuts beside a map show two curves in the
  cursors' colours, on one scale.
- **Explore: move two cursors together.** The tick box **Move both cursors together** in the Cursors
  tab: dragging either cursor, or the arrow keys, moves both by the same amount, each on its own
  trace, and both stop at the data's edge, so the distance between them stays.
- **Explore: the Cuts button changes the plot in one go.** The strips, the plot and the picture change
  together when the new picture is here; before, the strips went first and the picture followed
  half a second later.
- **Variable sweeps are maps.** A value on two levels of an axis group draws with its real coordinates,
  in Explore, on the Figure page and from scripts: as **Rows** (each stored point owns a cell, nothing
  is drawn where nothing was measured) or **Nearest point** for scattered points, or **Smooth** when
  asked for. Cursors read the stored points, rows have cuts, Save as CSV gives every point.

- **Open in Figure** takes a plot type of its own along with its choices.
- New plot type **Bars**, in Explore and Figure: bars with labels, grouped or stacked, for short axes, a vector in each data point, several values, or several single numbers. Two units get a second vertical axis. A click reads a bar; a horizontal cursor is a level to compare them with.
- New plot type **Matrix**, in Explore and Figure: cells with their numbers, for two axes or a matrix in each data point. A click reads a cell; complex values show Re and Im side by side; the colour range can be fixed to 0 to 1 or −1 to 1.

- New plot type **3D bars**, in Explore and Figure, for the data of Matrix: a bar per cell, up to 64 × 64. Complex values show Re and Im side by side on one scale, or height the magnitude and colour the phase. In Explore a drag turns the picture, the wheel zooms, the arrow keys turn, and a click reads a bar; on the Figure page the angle is in boxes.

- **A new plot type: Histogram, in Explore and Figure.** It counts how many numbers fall in each bin.
  Each axis is a slider or All, one axis can give an outline per step (**Colour by**), and values of one
  unit are overlaid. Bins Auto or a number, Bars or Outline, Count, Fraction or Density, linear or log.
  Complex values are counted after the complex choice, and operations and equations come first. Large
  files are counted part by part in the background, the bars growing. A cursor reads a bin's range and
  counts; two cursors the count and fraction between them. Save as CSV and Open in Figure take it along.
  The bars' opacity and the outlines' width are in the style.

- **Explore: scatter plots.** A marker per point: an axis against a value, a value against a value, or the
  I/Q plane. **Colour by** gives one axis's steps a colour each, every other axis is a slider or All, and
  **Equal axes** keeps circles round. Above 200 000 points each pixel shows how many points are there, none
  dropped, and a file larger than memory is counted part by part. A cursor chooses the nearest point on
  the screen and reads its stored index; two cursors give the difference and mean.
- **Explore: histograms beside a scatter plot.** The strips show histograms of the points in view, per group,
  with the button **Histograms** or key C.
- **Figure: scatter plots** have the same **Colour by** and a slider or All per axis, and an option
  **Histograms beside the plot**.
- **Changes to how things behave:** a file whose saved view is a scatter plot now opens as one in Explore,
  instead of offering Figure or curves. A saved scatter view keeps drawing all its points in Figure.

- **Explore: the preview tab's name** (one click, in italics) is at the same height as the other
  tabs' names; it took the Library preview's margins before.
- **Explore: a map's colours can mean the same at every slider position.** Display → Colour →
  **Colour range over: All slices** (the default for new panels) takes the colour range from
  every slider position (complex mode, operations and equations applied), worked out once in the
  background; **This slice** keeps each position's own range, as before (and for panels set up
  before). The Contrast histogram counts the same values.
- **Explore: every trace at a cursor line.** On curves, a vertical or horizontal cursor marks where
  it meets each visible trace and lists the numbers in a table under the cursors, one line per
  trace in the file's order, the cursors' traces marked: a vertical cursor
  each trace's value (with two cursors both and Δ), a horizontal cursor every crossing and, for
  two, the distance between them. **Interpolated** (default) or **Nearest stored point**; **Copy**
  and **Save as CSV…**; a tick box turns it off, and **Settings → Explore** sets how many traces
  it marks at most (20).
- **Explore: cursors show on any map.** Their lines, circles and numbers have a white edge (a blue
  cursor on a blue map was lost), the numbers are small badges that keep apart when two cursors
  are close, and share one badge at the same point.
- **Explore: a new equation shows that axis whole.** Changing the x (or y) equation, or an
  operation that changes what an axis measures (FFT, d/dx, normalize), shows all of that axis and
  keeps the other's zoom; the cursors, at the old numbers, are removed; a new z equation clears
  typed colour limits. Before, the plot kept the old limits and showed an empty or tiny part.
- **Explore: Max, Min and Peak on one line.** "Move cursor 1 to: Max Min Peak" fits the
  inspector's default width; a narrower inspector puts the three buttons together on the next line.
- **Explore: plainer pixel note**: "average of 5×8 cells per pixel" (was "mean of …"), "lowest
  and highest point per pixel column"; its tooltip says what it means and where to change it.
- **Explore is a workbench that fills the window.** The controls, the plots and a new
  inspector each scroll on their own, so the page never scrolls and changing a control or reading
  a cursor never moves the plot. The controls fold into **Data**, **Display** and **Processing**;
  the inspector has **Cursors**, **Values & axes** (the file's tables and facts) and **Metadata**
  (with its filter). Every panel has a one-line read-out of its cursors under its title. In
  narrower windows the inspector becomes a strip under the plots and the controls a drawer
  (**⚙** in the panel bar); panels too narrow side by side are stacked for that size only.
- **Explore: icon buttons.** A panel's toolbar is one row: ⟲ Reset view, ⇔ Limits (a popover),
  ✂ Cuts, ⤓ Data, ⋯; the layout is ▥ ▤, the syncs are toggle chips. Each has its name and key in
  its tooltip. The header is one line: the path (shortened in the middle, with ⧉ copy),
  **Open in Figure**, Show in folder, File info and ⋯ (Use as Library picture, Forget this view,
  with Undo).
- **Explore: plainer messages.** Esc closes the help or a popover first; it removes the cursors
  only when nothing is open, with Undo. A saved scatter view offers **Open in Figure** or **Show
  as curves**; a damaged file says so, with Show in folder; a variable sweep's note shows in the
  panel, not as a red message. Tabs show the file's title, the active tab is scrolled into view,
  ⋯ lists all Explore tabs, and ← → move along them.
- **Library: columns in any order and any width.** Drag a column title to move the column (★
  first, say), drag its edge to resize it; right-click → Move left / right / to the start, and
  Reset columns. The Files sidebar's columns move the same way.
- **Library: a clearer sidebar.** Tree rows line up level by level with guide lines and one
  column of counts; Project, Users and Tags have headings with their number of labels, stay at
  the top while their labels scroll, and fold away; a level shows its 12 most used labels, then
  **Show N more…**; **Find a label…** with many labels.
- **Labels as pills.** Each project, user and tag is one pill with its × inside, `›` between
  levels, on one line (a long one shortened in the middle) — in the selected file, the list's
  label columns and the filters above the list.
- **Long label lists are typed into, not scrolled.** New label, Move into and the Set / + Add
  pickers take a path (`Lab A/`) and suggest the next level, at most 8 at a time (Tab goes into a
  group); the pickers show the labels used most first. The pickers close on a click elsewhere and
  on Esc.

- **The Library in narrower windows and its filters.** The filters on the left (folders, dates,
  labels) can be hidden (◧‹ in their sidebar, ◧› to show them again; the number of filters in
  use on it) and dragged wider, as can the selected file's side; they stay while you go to Explore or
  Figure and back; a new browser tab made from a page (Open in new browser tab, Move to a new
  browser tab) starts with its filters. Below about 1280 pixels the filters (and Explore's and
  Figure's Files sidebar) slide over the content when asked for; below about 900 pixels the
  Library shows the list or the selected file, with ← Back. No more sideways scrolling: columns
  that don't fit are left out (a **+N** says which), and the date's time zone is shortened
  (`+08`, none when it is the computer's own).
- **Library: the selected file shows as much as it can without scrolling, on any screen.** It
  works out its layout from its own width: from about 650 pixels the preview and the file's
  facts sit side by side (the description, created, size, and its labels one row per kind:
  project, users, tags, comment); the star is ☆/★ in front of the title; the Values and Axes
  tables follow (columns empty in every row left out), then the metadata in columns, and at the
  end, folded, what wrote the file. Tested from 1280×720 to 3440×1440 and on 2× screens.
- **Library labels, managed.** Project, Users and Tags are always on the left, with **+ New**: a
  label can be kept before any file has it (in the folder's label file, new key `labels`).
  Right-click a label to make one under it, rename it, move it into another group or remove it
  from all files; drag a label onto another to move it, or files onto a label to give it to
  them. Each asks first, saying how many files it changes. A new label given to a file can be
  put under a group.
- **Previews are the data only** (no axes, numbers, colour bar or legend), drawn at 2× for
  high-density screens; the automatic ones are drawn again once.
- **Library: the selected file.** The title, the path (one line, cut in the middle; ⧉ copies it)
  and the date use the whole width, with the buttons below; a stopped or measuring file shows
  its state and **Recover…** above its preview; a preview with nothing to show takes one line.
  The preview no longer stays pinned over the labels when the right side scrolls. Shift-click no
  longer selects page text; the selected row is easier to see. An unreadable file says why in
  plain words (⚠ in its row; the technical message under Details). No matches: **Clear the
  search**, **Clear all filters**; filter chips say what they are ("Date: 2026").

- **Files being measured: a status line, and the finished file takes over.** A file being
  written (`name.lbd.writing`, ● on its tab) shows where it is measured and how far: *Measuring
  · power 23 of 90 · 26 % · 47 069 of 180 090 points · about 12 min left*, in Explore, Figure and
  the Library; the numbers keep their place while they change. ⚙ Measurements chooses the parts,
  and can turn on a browser notification when a measurement finishes or stops while the viewer
  is in the background. When it finishes, its tabs move to the finished file (panels, zoom,
  cursors and the remembered view kept) with a message, instead of staying on a name that is
  gone. The "still being written" message no longer repeats with every update; a cursor on a
  cell not measured yet says so.
- **Measured on another computer:** a file being written that comes through a synced folder
  shows *Measuring on LAB-PC*, or *No sign from LAB-PC since 10:06* (it probably stopped, or the
  sync is paused) instead of always "stopped"; **Recover a copy…** makes `name (recovered).lbd`
  and leaves the file being written alone. New page *Several computers*: what is safe to sync
  and what to watch out for (LBD has no sync of its own).
- **Getting data out of Explore** (each panel's **Data ▾** menu, and the right-click menu):
  **Save as CSV…** writes the numbers the panel shows (complex mode, operations, equations and
  chosen traces applied) into a new file next to the data. You choose the numbers (as shown,
  stored, or both), everything or the zoomed range, one data point per row or a table (matrix)
  for 2-D data, stored units or those on screen, and this panel or all panels. The dialog says
  how big the file will be and warns above 100 MB or beyond what Excel opens; large data is
  written part by part with progress and Cancel. The file reads back with `numpy.loadtxt`.
  **Copy picture** puts a PNG of the panel (or all panels) on the clipboard, as on screen or
  the plot alone; Figure has **Copy picture** too.
- **Values bigger than the memory available open**: a value that fits is read whole as before;
  a bigger one is read by part, only the map or curves shown. Parts read are kept while memory
  is free, the next slider positions are read ahead, and LBD always leaves some memory for the
  rest of the computer. ⚙ Settings → *Memory for data*: how much to leave free (automatic: 2 GB
  or 10% of the memory, whichever is more) and an optional most to use.

- **Maps and curves bigger than the memory available open too**: they are summarised once (a
  map's blocks' max, min and mean; each trace's min and max over blocks of points), reading the
  file part by part with progress and Cancel, and the summary is kept on disk, so they open at
  once next time. Zooming, panning and the reductions work as usual, showing the same picture;
  clicks, cursors, cuts and max/min/peak read the exact stored numbers from the file; a map's
  contrast histogram is counted from the summary and says so. Operations, choosing a map's rows,
  several values in one plot and an unwrapped phase of such curves are refused, with a message.
  ⚙ Settings → *Memory for data*: how much disk the summaries may take (20 GB; the least
  recently used go first) and *Empty*. Library previews of such data say to open it in Explore.

- **Files with variable sweeps open** (format 2.0): a value on a group's points is drawn against
  its point number for now, with a notice (drawing against the coordinates comes later); the
  file page names the group, and the Library counts the points ("44 points (variable)").

- **Files being written** (`name.lbd.writing`, from `lbd.Writer` in any language) are listed in
  folders and the Library, marked **measuring…** while their measurement writes them, or
  **stopped before finishing** with a **Recover** button that makes them an `.lbd` file. Explore
  opens them as they are now (with a notice). LBD doesn't save views into them, rename, recycle
  or copy them, and draws no preview until they are finished.

- **Elements and data points** (format 1.2): an axis's elements are shown instead of its numbers
  (tick labels, legends, cursor read-outs, sliders — type an element to choose it — and the
  axes table). A value whose data points are vectors or matrices is drawn as curves against its
  sweep (one per element: Bloch vector x, y, z), not as a map; the Library's sweep size counts
  sweep axes only.
- **Previews in the Library:** the selected file shows a picture of its data, as Explore first
  shows it, and the files near it are drawn ahead, so stepping with the arrow keys shows them at
  once. **Pictures** shows the list as a grid of pictures. Explore's **Library preview** button
  makes the panels as shown the file's picture (kept as a picture; Reset in the Library).
  **⚙ → Library → Previews:** every file drawn in the background (the default; needs the files'
  details read), only the selected file and those near it, or only on request. Drawn in the
  background at low priority, as small WebP pictures kept on this computer.
- **Labels in the Library:** a star, a project, users and tags (all nested, like
  `Qubit A/Device 3`) and a comment, set on one file or many at once (Space stars), filtered
  on the left and searched. Kept in a small label file in each folder: data files are never
  changed for a label, and labels travel with the folder; edits from two computers are merged
  without losing anything, and sync conflict copies are merged and recycled.
- **The same measurement in two places:** identical copies share their labels; files renamed or
  moved outside LBD keep them (labels that lose their file are listed as Missing); copies that
  differ are shown side by side, explained in plain words, and the user chooses: make one a new
  measurement, keep them as the same, or recycle one. **Duplicate as new measurement** makes a
  separate copy without touching the original.

- **Explore**: zoom with the wheel (around the mouse), drag a box, pan with the right or middle
  button, double-click for everything; click a point or cell to read its stored value. Curves or
  maps, the values, axes, one curve per …, complex modes and sliders, typed limits, log scales,
  colour maps (with invert, a log colour scale and a colour range), and a list to choose which
  traces are drawn (in a map, left-out rows stay empty in their place). Drawn by the same engine
  as the figures, so both look alike.
- Large data stays fast and honest: a map with more cells than the screen has pixels shows the
  max, min or mean of the cells under each pixel (chosen above the plot; a single hot cell stays
  visible with max), and curves keep the lowest and highest point of each pixel column, so a
  one-point spike shows. The note above the plot says what is shown.
- **Reading values in Explore**: a click puts a cursor on the nearest stored point or cell
  (Alt: anywhere), Shift+click a second one with differences and means. Crosshair, vertical
  (every trace's value at one x) or horizontal cursors; positions can be typed. **Max**, **Min**
  and **Peak** (farthest from the median: a dip or a spike), between the cursors or in view.
  Beside a map, the row and column through the cursor follow it while you drag. A row, column
  or trace can be shown as a curve or saved as its own `.lbd` file (with where it came from). A
  histogram with draggable limits sets a map's colour range (**Auto** leaves out outliers).
  Keys for all of it; **?** lists every mouse action and key. Clicking the chosen cursor type again
  (or key K) switches cursors off, so a click does nothing.
- **Operations in Explore**: subtract the mean, normalize, derivative, smoothing (running mean,
  Gaussian or median), subtract the first or previous trace, average or std of the traces, FFT
  and histogram, in any order, along the horizontal axis or across the traces (a map's
  background along its other axis). A unit stays where the operation keeps it; otherwise none is
  shown and the label says what was done. Cursors read the shown value and the stored one. An
  operation that can't apply says why. For complex values: electrical delay and rotation, each
  with **Calculate** (from the data between the cursors), auto-rotate each trace, and an I/Q
  histogram (a map of counts). Explore only: never written into the file.
- **Equations in Explore**, as in Labber: `x =`, `y =` (maps also `z =`) after the operations,
  using the other values and axes of the file by name, `pi`, `e`, and functions such as `sqrt`,
  `log10`, `abs` and per-trace `mean`. A legend above the fields says what each name stands for
  and in which unit. Only formulas are read (never run as a program); a field that can't be used
  says why; points without a value become gaps and are counted.
- **Several values at once in Explore** (Labber's log channels are LBD's values): a file with
  several values opens with one panel each (up to four; up to six with **+ Panel**), side by side
  or stacked. Click a panel to make it active: the side panel shows its controls. Panels are
  added, removed, duplicated and moved; a value is dragged onto a panel to join it. Panels with
  the same horizontal axis zoom together, sliders of the same axis move together, and one cursor
  sits at the same x in every panel, with their values listed in the Cursors section (each can be
  switched off). Two values of different units in one panel get a right-hand axis.
- Explore: a narrow plot no longer cuts off its last horizontal tick label, and never shows the
  stand-in tick numbers ("−8.888888") it uses to lay itself out.
- Explore: cursors switched off (key K) or removed (Escape) just as a new picture arrives stay
  off; before, the cursors read for that picture could bring them back, as if the key was lost.
- Explore views remembered before panels open as one panel; a panel that no longer fits a
  changed file is left out with a note, the others stay.
- Nothing in Explore is hidden silently: points a log scale can't show are counted in a note above
  the plot, a log scale with nothing above 0 stays linear and says so, an empty result says why,
  and an unexpected error says it's a bug and where the details are (`viewer.log`, next to LBD's
  database), keeping the last picture.
- Explore remembers, per file, what you showed (plot, chosen traces, operations, colours, scales, zoom, cursors), in
  the viewer's own database on this computer, never in the file. **Forget this view** starts
  afresh. A file that grows while it is shown (a running measurement) keeps the zoom and choices.
- **Library**, like Labber's Log Browser: every data file under your folders as one list (or
  under one folder), with a date tree (year → month → day, from when each file's data was
  created), search inside the files (names, descriptions, values, axes, units, metadata),
  sortable columns (name, date, sweep size; more from the header's menu), the keyboard, and the
  selected file's axes, values, description and metadata on the right; open it in Explore or
  Figure. An index on this computer (`library.sqlite`) keeps it fast with thousands of files and
  up to date by itself; files that can't be read are listed with the reason. For folders in cloud
  storage, **⚙ → Library** can switch off reading each file's details (reading a cloud-only file
  downloads it).
- After the viewer is updated, the browser loads the new viewer page at once (it no longer keeps
  an old copy of the page). The folder panel's right-click menu has **Open in Explore** and **Open in Figure**.

**Plotting (Figure, `lbd.plot`)**

- `lbd.plot.table(...)`: the numbers a curve plot or heat map shows (same arguments as
  `lbd.plot.plot`), as shown, stored or both; `Table.to_csv(path, layout="rows" | "matrix")`
  writes them as Explore's Save as CSV does, readable by `numpy.loadtxt`.
- Curves can use a value as the horizontal axis (one with the same axes as the plotted value):
  each trace is drawn at its own x, e.g. a frequency span that changes with power.
- Complex modes `phase_unwrap` and `phase_deg_unwrap`: the phase without its 2π jumps along the
  horizontal axis (missing points are skipped).
- New module `lbd.plot.reduce`: reduce maps and curves to a screen's pixels without losing peaks.
- Choosing the saved "one curve per" axis (or a map's vertical axis) as the horizontal axis swaps
  the two, instead of warning that the saved view can't be used.

**File format and languages**

- **The heartbeat of a measurement, `name.lbd.live`** (spec §7; every language's Writer): a small
  JSON file beside a file being written, saying which computer and program measure and how far
  (points of how many, the outer axes' positions and seconds per step), rewritten at least every
  30 s and removed at the finish, so other computers can tell a running measurement from a
  stopped one. Python: `lbd.writing_progress(path)` reads it; `lbd.recover(path, keep=True)` makes
  a copy and leaves the file being written. Recover (every language) also removes a left-over
  heartbeat.
- **MATLAB and Julia name the program that keeps a file open** when a measurement can't be
  finished or recovered because of it ("… LBD Viewer (process 1234) kept it open …"), as Python
  does, and **warn when a Writer writes onto a network share** (Windows).

- **`lbd.open`: read only what is needed** (every language). `with lbd.open("big.lbd") as d:`
  reads the structure; each value's `data` is an on-disk array: `d.values["S21"].data[3]` reads
  row 3 only, `np.asarray(...)` all of it, and `rows`, `coords`, `to_dense` read only what they
  need. In MATLAB: `d = lbd.open("big.lbd", Mode="r")`, `d.Values.S21.Data(4, :)` reads row 4
  only (`Data` is an `lbd.OnDisk`), `d.close()`. In Julia: `LBD.open("big.lbd"; mode="r") do d …
  end`, `d["S21"].data[4, :]` reads row 4 only (`data` is an `LBD.OnDisk`, an `AbstractArray`).
  `mode="r"` (default) only reads; `mode="r+"` writes into the file at points that exist and
  saves (in place, or a copy piece by piece). A file being written opens too, as it was at that
  moment.

- **Variable sweeps** (every language, format 2.0): make a group and its axes, outer to inner,
  and values on its points; `write` takes a group axis's coordinate (the same coordinates are
  the same point, found or added; a new point that differs from one there only by rounding is
  warned about) or the outer point's index, which `write` returns. Reading: each point's
  coordinates, the value row by row (each row a dataset), and the full rectangle (gaps `NaN`;
  merging coordinates that differ only by rounding on request; a size limit). The Writer does
  the same while measuring, each level growing in the file.
  - Python: `d.add_group("scan")`, `add_axis(name, group="scan")`, `i = d.write(A=3)`,
    `d.write(parent=i, B=25, f=x)`; `v.coords()`, `v.rows(by="A")`,
    `v.to_dense(round=, rtol=, atol=, limit=)` (also `d.coords("f")` …).
  - MATLAB: `d.addGroup`, `d.addAxis(name, [], Group=)`, `i = d.write(A=3)`,
    `d.write(Parent=i, B=25, f=x)` (indices from 1); `d.coords("f")`, `d.rows("f", By="A")` (a cell
    `{key, dataset}`), `d.toDense("f", Round=, RTol=, ATol=, Limit=)`.
  - Julia: `add_group!`, `add_axis!(d, name; group=)`, `i = write!(d; A=3)`,
    `write!(d; parent=i, B=25, f=x)` (indices from 1); `coords(d, "f")`, `rows(d, "f"; by="A")`
    (`key => dataset`), `to_dense(d, "f"; round=, rtol=, atol=, limit=)`.

- Reading a file being written no longer fails now and then at the moment its writer finishes it
  (every language): the writer rewrites the description and metadata then, and the reader reads again
  a moment later, or says the file was finished.

- **File format 1.2: elements and the shape of a data point** (every language). An axis's
  positions can have names: `add_axis("state", elements=["ground", "excited"])` (numbered 0, 1
  by itself). A value's data point can be a vector or a matrix, said like numpy:
  `add_value("bloch", b, axes="amp", shape=(3,), elements=["x", "y", "z"])` — the data's
  dimensions are the value's axes first, then the data point's; LBD makes an axis for each
  dimension of the data point (`bloch_dim1`, marked `role="point"`), so earlier readers still
  read these files. Data with more dimensions than axes needs `shape=` (a clear error says so).
  1.1 files stay valid; readers for 1.1 read 1.2 files with a warning.

- **Filling a file piece by piece** (every language): `add_value("S21", axes=["power", "freq"],
  dtype="complex128")` without data makes a value that is "not measured yet" (`NaN`; for
  integers and booleans a `measured` mask, saved as `/measured/<value>` when something is
  missing), and `d.write(power=i, S21=trace)` puts a point, a trace or a whole map in its place —
  fixed axes by index or element, several values at once. `add_axis("time", grows=True)` makes
  an axis of unknown length whose points `write` adds (`d.write(time=t, T=x)`). In MATLAB:
  `d.addValue("S21", [], ["power" "freq"], Dtype="complex128")`, `d.write(power=i, S21=trace)`
  (indices count from 1), `d.addAxis("time", [], Grows=true)`. In Julia:
  `add_value!(d, "S21"; axes=["power", "freq"], dtype=ComplexF64)`, `write!(d; power=i, S21=trace)`
  (from 1), `add_axis!(d, "time"; grows=true)`.

- **Writing while measuring** (every language): `lbd.Writer("rabi.lbd")` takes the same calls
  (`add_axis`, `add_value`, `write`) and writes `rabi.lbd.writing` as the data comes, so the
  data so far can be read at any time (`lbd.load` reads such a file, with a warning); when the
  measurement ends (`close()`, or leaving the `with` block) it becomes `rabi.lbd`. A crash or an
  error leaves the `.writing` file with everything written up to then: `lbd.writing_status`
  tells "measuring" from "stopped", and `lbd.recover` makes a stopped one an `.lbd` file. Other
  programs opening it while it is written are refused without disturbing the measurement.
  Saving at the end with `Dataset.save` is unchanged. In MATLAB: `w = lbd.Writer("rabi.lbd")`
  … `w.close()`, with `w.abort()` on an error; `lbd.writingStatus`, `lbd.recover`. In Julia:
  `lbd_writer("rabi.lbd") do w … end`; `writing_status`, `recover`.

**Documentation**

- **The README and the documentation's home page describe LBD 2.0**: find and label your data in
  the Library, look into it in Explore, make figures on the Figure page; with screenshots, cards for
  the Library, Explore and writing while measuring, and *How LBD works* opening with the three
  pages. *Concepts* lists a file's labels and id.

- **Build LBD yourself** (Developers): from the source at a release tag to installing the
  result, with the tools needed on each system; linked from the README and *Install*.

- **Variable sweeps**: *Concepts* explains axis groups (sweep axes, dimensions, data points) and
  **Grid or group?**, the pros and cons of each; the Python, MATLAB and Julia pages show building,
  writing (by coordinates and by the outer point), `to_dense`, `rows` and `coords`; *Writing
  while measuring* shows a variable sweep written live. `viewer/tests/mock_values.py` writes a
  variable sweep, a triangle and an adaptive map.

- A new page, **Writing while measuring** (Getting started): the Writer in every language, what
  `write` takes, growing axes, points not measured, what other programs see, and Recover.
  `viewer/tests/mock_live.py` writes a file slowly (and leaves a stopped one) to try the viewer.

**For developers**

- `scripts/make_mock_data.py --healthy`: mock data with nothing broken or in conflict (no damaged
  file, copies, conflicts, files without an id, missing file or stopped measurement), to show the
  tool or play around with it.
- `viewer/tests/mock_live.py --kind map|curve|scatter|variable` chooses what is written live (a
  power sweep as a map; a fridge cool-down log as a curve; single-shot readout as a scatter; a
  variable sweep), and `--name` the file's name. It writes only the live measurement now;
  `--stopped` also leaves one that stopped before finishing (`make_mock_data.py --live` asks for it,
  `--healthy` doesn't).
- The dev group installs `httpx2`: Starlette's `TestClient` uses it, so the viewer tests no longer
  warn "Using httpx with starlette.testclient is deprecated". `httpx` stays for the browser tests.
- The example files (`examples/data`, written by LBD 0.1.0) are no longer in the repository:
  `examples/make_examples.py` writes them in today's format where they are needed (run it before
  `lbd-view --dev examples/data`). The mock data, the screenshots, the smoke test, the release
  workflow, `test_all.py` (for the language modules' tests) and the `example_files` test fixture
  make them; `ensure_examples(folder)` writes a missing folder.
- The installer builds without warnings: `uv` runs quietly in the build scripts (PowerShell showed
  its progress as errors), esbuild's install step is approved in `package.json`, Vite's
  chunk-size hint is raised for this local page, Material's MkDocs 2 notice is off
  (`NO_MKDOCS_2_WARNING`; mkdocs stays below 2), and the viewer depends on `tzdata` on Windows
  (PyInstaller asked for it: time zone names for Python's `zoneinfo`).
- The viewer depends on `watchdog` (the Library's notifications, `library_watch.py`; bundled in
  every installer). `LibraryIndex.scan(folders=...)` checks only some folders; `scan()` returns
  what it found (`ScanResult`).
- **Faster tests.**
  - The viewer's tests and its browser tests run in parallel processes (pytest-xdist, whole files
    each); `test_all.py --workers N` (`1`: one by one). Tests that need the computer to themselves
    are marked `serial`.
  - Browser tests split into shards balanced by `viewer/tests/e2e/durations.json`: `--shard I/N`,
    `--record-durations`.
  - On GitHub, the tests run as side-by-side jobs: the web UI is built once, the suites run per
    system, the browser tests in shards (3 on Linux and Windows, 2 on macOS), cross-language per
    system. Chromium and Arial are cached.
  - Each e2e viewer server gets a port already bound for it.

- Mock data with long lists: `--many-labels` (`make_mock_data.py`, `dev_viewer.py`,
  `mock_library.py`; 300 users, 800 tags, names over 80 characters) and the
  `many_labels_files` fixture. New endpoints: `GET /api/roots/summary`, `POST
  /api/settings/reset`; the Library setting `column_widths`.

- **Mock data and a test viewer in one command each.** `scripts/make_mock_data.py FOLDER` makes a
  Library with every kind of label (stars, projects nested 1–3 levels, users in groups, flat and
  nested tags, comments, labels kept without a file), the files for Explore's panels, the
  examples, and with `--live` a measurement being written. `scripts/dev_viewer.py [FOLDER]`
  opens a test viewer on it (`lbd-view --dev`, with scratch settings). Documented in
  *Developers → Mock data* and a new *Quick start for developers*; *Releases* starts with a
  summary and a "Before releasing" list.
- `dev_viewer.py --build` builds the docs too (`mkdocs build --strict` into `site/`, the test
  viewer's Help), and without `--build` a line says when Help is older than the docs. Its scratch
  folders are deleted when the viewer stops, and those of stopped runs at the next start; never
  one still running, a `--keep-settings` folder or a folder you named.
- **Large files in the mock data.** `make_mock_data.py` (and `dev_viewer.py`'s new mock data)
  also writes `Large/`: the four engine tests (`viewer/tests/mock_large.py`, about 214 MB, the
  same numbers as the Labber logs): a curve of 1 000 000 points with a spike, a dip and a gap,
  1000 traces × 10 000 points, a 4001 × 4001 map, and a small map with uneven x. `--small` leaves
  them out. `Panels/` gets uneven grids (a map uneven on both axes, a map on a log-spaced axis, a
  curve with uneven x), and `mock_live.py --variable` writes a variable sweep live.
  *Developers → Mock data* says what to look for in each.
- `scripts/test_all.py` runs the suites side by side (`--jobs`, default 4), the longest first:
  a whole run takes about as long as the browser tests instead of the sum of all. `--changed
  [REF]` runs only the suites the changed files can affect, `--only` names suites. Viewer and
  browser tests that fail side by side run again alone, and the summary says so.
- New endpoints `GET /api/updates`, `POST /api/updates/check` and `POST /api/updates/remind`
  (`updates.py`; the settings group `updates`); tests never ask GitHub (`LBD_NO_UPDATE_CHECK=1`
  for a real viewer process).
- New endpoint `POST /api/stop` (local, with the token). The release workflow's Windows and Linux
  jobs run `scripts/upgrade_test.py`: v1.2.0 from its release, the new build over it, then an
  older-numbered build of the same installer, which must be refused.

## 1.2.0 (2026-10-28)

**Changes to how things behave** (read these when upgrading)

- A file written again while the viewer shows it (e.g. by a simulation you run over and over)
  updates by itself within about two seconds. Unsaved plot settings of its tab are dropped,
  with a message, since they were made for the data before; save a view into the file to keep
  it across runs.

**Viewer**

- Files that change on disk: open tabs (data, images, style files) show the new version; the
  Folders panel shows new and deleted files without ⟳. A file that is gone, or still being
  written, stays shown as it was, with a note, until it can be read again. The viewer only
  reads sizes and times to notice changes, and doesn't check while its browser tab is in the
  background.
- The tab row: right-click on its empty part, or the new **⋯** button at its end (always in
  reach, however many tabs are open), for **Close all** and **Move all tabs to Page N / a new
  browser tab**. A tab's menu also has these, plus **Show in Explorer**, **Copy path** and
  **Rename…** for its file. Right-click on a file's name above its plot opens its tab's menu.

**File format and languages**

- Saving on Windows waits up to 3 seconds when another program (e.g. LBD Viewer reading the
  previous version) has the file open, then fails with a message naming the file. Every
  language module alike.

**Documentation**

- The documentation is online at [patrick-csliu.github.io/lbd](https://patrick-csliu.github.io/lbd/),
  for the latest release: it is published from the release's tag each time a release is
  published (`.github/workflows/docs.yml`).

**For developers**

- Between releases every component says `X.Y.Z-dev` (Python `1.2.0.dev0`, npm `1.2.0-dev.0`),
  so a build from the repository is never mistaken for a release. `bump_version.py 1.2.0 --dev`
  starts it, `bump_version.py 1.2.0` releases it; the Release workflow refuses a development
  version. The viewer shows `1.2.0-dev`.

## 1.1.0 (2026-10-17)

**Changes to how things behave** (read these when upgrading)

- `lbd.plot` and the viewer no longer plot single numbers: the "single number" plot type
  (`kind="scalar"`) is removed and gives an error that names the valid kinds. The viewer lists
  a file's single numbers with their value (`T1 = 21 µs`), and a file with only single numbers
  shows that list. An old saved view with `kind: "scalar"` falls back to the default, with a
  note.
- An axis with a single point is a fixed parameter (a setting that wasn't swept). A 1 × N
  value is now drawn as curves; it was a heat map one row high, or N one-point curves. The
  viewer shows `Power = -40 dBm (fixed)` instead of a slider.
- Files double-clicked in Explorer / Finder (or `lbd-view file.lbd`) open as tabs in the
  viewer page you used last, instead of a new browser tab each time. **⚙** switches back to
  new browser tabs.

**Viewer: several browser tabs**

- Several browser tabs work together. Each is a numbered page (a new page takes the lowest
  free number). Select tabs (Ctrl/⌘+click, Shift+click) and right-click → **Move to Page N** or
  **Move to a new browser tab**, unsaved settings included.
- A file is open in one page at a time. A rename, deletion, folder or preset change shows in
  every page.
- Robust moves: a closed page leaves the other pages' menus within seconds, even without
  saying goodbye (a crash, a killed browser), and an open menu updates itself ("Page 2 was
  closed"). A move to a page that is gone is refused with a clear message, and closing the new
  browser tab of a move cancels it at once. Messages to a page are sent again if the
  connection dropped, so a file never ends up in two pages. A closing tab can no longer leave a
  ghost page behind that others offered as a target.
- **Open in new browser tab** for files in the folder panel (also Ctrl/⌘+click or middle-click),
  and **◧ Folders** to hide the panel.

**Viewer: plotting**

- Changing the plot type no longer shows a misleading note such as "saved view: 'I' can't be
  used as horizontal axis": settings that belong to the saved plot type are no longer borrowed
  by another type (`lbd.plot` too).
- A value on another axis (e.g. a noise spectrum next to a decay) can be chosen: **On other
  axes** switches the plot to it, instead of the error "can't share the x axis".
- Type the axis value next to a slider (e.g. Power `-42`): it goes to the nearest measured
  point.
- **DPI (PNG/JPG)** next to Width/Height, for this file's raster exports.
- Saving a view into a file that changed since you opened it asks first: Overwrite or Reload.
- Windows: renaming a file, or moving it to the Recycle Bin, failed if the file was open at that
  moment, even briefly (the viewer drawing it in another page, an antivirus scan). The viewer
  now waits a few seconds for it, and otherwise says the file is open in another program.

**Viewer: settings and starting**

- A **Theme** choice under **⚙**: System (follows the light or dark mode of Windows, macOS or
  Linux), Light or Dark. Saved, and every open viewer tab follows at once.
- Starting LBD Viewer from the Start menu (or a shortcut, or with only a folder) while it
  already runs opens a viewer tab. Before, only the open tab's title flashed, because browsers
  don't let a page come to the front.

**Installers**

- Shortcuts: on Windows the installer asks for a **Start menu** shortcut (default yes) and a
  **desktop** shortcut (default no); on Linux `install.sh` asks the same about the applications
  menu and the desktop. On macOS the app is in Launchpad by itself.
- The Windows installer is named `LBD-Viewer-<version>-windows-x64-setup.exe`, like the macOS and
  Linux files.
- The uninstall question is now "Keep your LBD presets and settings…?" (Yes, the default,
  keeps them), on Windows and Linux. "Also remove…? No" was easy to read as "don't keep".
- The Windows uninstaller also removes the empty `.lbd` and `Applications\lbd-view.exe` registry
  keys and the "running viewer" record, so nothing is left behind.
- Linux: `uninstall.sh` ended with an error code when no settings folder existed.

**Documentation**

- **How LBD works**: the core idea in one page, with a diagram: a data file (what you
  measured) + a style (how figures look) → a figure, so one style makes every figure match.
  Also on the home page and in the README.
- The LBD Viewer pages describe every part of the window, with numbered screenshots, and a
  "Common tasks" table for plotting.
- The Quick start is rewritten as six short steps with pictures; its example resonance now
  moves with power, so the plots show something.
- General pages no longer list the supported languages; they link to the one list (Install).
  The format specification says any language with HDF5 can implement LBD.

**For developers**

- Browser tests (Playwright, headless Chromium) of the viewer: several pages, moving tabs in
  unusual ways, a seeded random "chaos" run, the plot controls, the theme. Part of
  `scripts/test_all.py` and CI.
- `scripts/make_screenshots.py` makes the documentation's screenshots;
  `tests/scripts/test_screenshots.py` checks they are all used and exist.
- HTTP API: `GET /api/axis`; the page list (`pages_changed`) and `settings_changed` events;
  `GET /api/pages/{id}/next?after=` confirms commands; `theme` in `/api/settings`. See
  *HTTP API* in the developer docs.
- `LBD_RUNTIME_DIR` moves the "running viewer" record; tests and the smoke test use their own,
  so they never touch an installed viewer's.

## 1.0.0 (2026-10-16)

The first release.

**File format and languages**

- The LBD file format 1.0: a plain HDF5 file with axes, values (real, complex, integer, boolean),
  units and labels, free metadata with nested groups, and an optional saved view and style.
- Modules for Python, MATLAB and Julia that write and read it identically, checked by a
  cross-language test matrix.
- A saved view records the matplotlib version that wrote it (`/plot/matplotlib`).

**Styles**

- Style settings organised like matplotlib's objects: Figure → font, Axes → frame, title, axis
  (label, ticks, minor ticks), x-/y-axis overrides, grid, legend, colours, lines, scatter, image
  and colour bar.
- Presets, shared between the viewer and Python; style files (`<name>.lbd.json`) to save,
  import and export; `.lbd.json` files in your folders can be previewed and imported.
- Export a style as a matplotlib `.mplstyle` file for people without LBD.
- One built-in preset, `default`, with a description of what it is for; make your own presets
  for anything else (two-column figures, slides).
- Fixed scales per quantity (limits, colour map, log scale) and unit prefixes: automatic for
  base units (q … Q), or fixed per quantity (`quantities.freq.prefix = "M"` always shows MHz).
- The built-in `default` style follows the figure rules of APS and AIP journals: 85 × 64 mm,
  Arial 10 pt for all text, 600 dpi, every line ≥ 0.5 pt, colours ordered to stay
  distinguishable in greyscale.

**Python: `lbd.plot`** (install with `pip install "lbd[plot]"`)

- Plot datasets in memory or `.lbd` files exactly like the viewer (`lbd.plot.plot`), quick plots
  of plain arrays (`lbd.plot.quick`).
- Make your own matplotlib figures in the same style: `lbd.plot.use`, `activate`, `subplots`,
  `apply`, `prefix`, `axis_label`, `save`.
- `lbd.plot.prefix` puts a unit prefix on data like the viewer does (7e9 Hz → 7 GHz), or the
  prefix you choose, for any unit (`to="M"`, `to="m"`, `to="c"`, …).

**Plots**

- Curves, heat maps, scatter plots (value against an axis, value against value, the complex I/Q
  plane) and single numbers; complex data as magnitude, dB, phase, real or imaginary part.
- Curve families and scatter points coloured by a short axis get one colour each and a legend
  (with a real minus sign, *Power = −60 dBm*); longer axes and values get a colour bar.
- Annotations: a plot's `annotations` setting draws lines, text, arrows and shapes as matplotlib
  calls (`{"method": "axvline", "args": [7.0]}`, `{"patch": "Rectangle", ...}`). They can be
  saved in the file's view, edited in the viewer (Annotations box) and passed to `lp.plot`.

**Nothing fails silently**

- Invalid input raises an error that names the problem and the valid choices: unknown style
  settings (with a "did you mean" suggestion), unknown values or axes in plot settings, indexes
  out of range, lossy `dtype` conversions, invalid colours, colour maps and markers, unknown
  annotation methods, a font that isn't installed (the message lists the fonts that are),
  unknown request fields in the viewer's HTTP API, broken settings files.
- Input that is used but changed or partly ignored gives a warning (`lbd.LBDWarning` and its
  subclasses): settings that don't apply to a plot type, styles from newer versions, unsorted
  axes, unreadable metadata, annotations on an axis whose unit prefix may change. The viewer
  shows these as notes.
- The folder panel lists entries it can't read instead of hiding them; search reports folders it
  couldn't search.

**Viewer**

- Folder panel with search, plot controls, style presets and the Styles page, saving a view into
  the file, PDF/SVG/PNG/JPG export with a Save as dialog (starts in the data file's folder, name
  filled in; JPG with a warning about its blurred lines), and a Language modules page with the
  Python, MATLAB and Julia modules.
- Folder panel: right-click menu (show in Explorer, copy path, rename, move to the Recycle Bin;
  rename and delete ask first and only work on data, style and image files), collapse all, a line
  between listed folders, and an adjustable width (drag the edge, double-click to fit). Right-click
  a tab to close others or all.
- The Styles page offers the fonts installed on this computer; the file details show which
  matplotlib version saved a file's view.
- Images (PNG, JPEG, GIF, BMP, TIFF, WebP, SVG) in the folder panel, view only, with metadata:
  pixels, dpi, printed size, embedded text.
- **Help**: the documentation ships with the viewer and opens from the top bar, without
  internet. Small **?** buttons open the matching page.

**Documentation**

- A searchable documentation site (MkDocs + Material) with a quick start for all three
  languages, guides, and dark mode.
- An Examples section: eight short scripts with their figures, a "find an example by task"
  table, and a step-by-step explanation on every page with links to the API reference.
- The Python API reference and the style settings tables are generated from the code.
- Every code example in the documentation is run by the test suite.
- Every function documents when to use it, its errors and warnings; a "Which function do I need?"
  page maps tasks to functions.

**Tests**

- Tests for every part: the Python modules, the viewer's HTTP API and helpers, the command
  line, the scripts and packaging tools, the documentation examples, plus robustness tests in
  the MATLAB and Julia suites.

**Project and installers**

- MIT License. Tests run on GitHub on every push (Linux and Windows; MATLAB in its own job).
- Releases: `scripts/bump_version.py` sets the version everywhere and dates the CHANGELOG; a
  version tag makes GitHub test, build and smoke-test the Windows installer, the Linux package
  and the MATLAB toolbox, then create a draft release to check and publish.
- macOS: tests run on macOS too; the viewer installs as two Python wheels with `uv tool install` (with its
  Help and language modules inside); the folder and Save as dialogs use macOS's own dialogs.
- macOS app: LBD Viewer.app in a disk image, for Apple Silicon and Intel, opens `.lbd` files by
  double-click (not signed by a registered developer: approve it once in System Settings).
- Repository organised into `languages/<id>/` with a `language.toml` manifest per language;
  tests, version checks, packaging and the viewer discover languages automatically.
- Installers for Windows (Inno Setup, per user, no admin rights) and Linux (tarball with
  `install.sh`). The Windows installer stops a running viewer before installing or
  uninstalling, and removes its whole folder on uninstall. Uninstalling asks whether to remove
  the presets and settings too (default: keep them; removed ones go to the Recycle Bin). The
  Linux installer checks for Arial, the default style's font, and offers to install it.
