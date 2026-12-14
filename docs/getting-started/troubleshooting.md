# Troubleshooting

Messages you may meet and what to do about them, in every part of LBD, grouped by where you are.
Each row: what you see, why, and what to do.

## Installing and starting

| You see | Cause and fix |
|---|---|
| Nothing happens when double-clicking (Windows) | Check the log in `%LOCALAPPDATA%\lbd\Logs\viewer.log`. A startup failure also shows a message box. |
| "port N is in use by another program" (with `--port`) | Choose another port, or leave `--port` out to pick a free one ([Command line](../viewer/command-line.md)). |
| "settings.json is not valid JSON; fix or delete the file" | The viewer's settings file is damaged. It is not reset automatically, so nothing is lost: fix it, or delete it to start with empty settings ([where it is](../viewer/settings.md#where-things-are-stored)). |

### macOS won't open the app: Open Anyway

| You see | Cause and fix |
|---|---|
| "Apple could not verify 'LBD Viewer'…", or nothing happens | The app isn't signed by a registered developer, so macOS asks for your approval once per version: System Settings → Privacy & Security → *Open Anyway* (see [Install](install.md#lbd-viewer-on-macos)). Otherwise, check the log in `~/Library/Logs/lbd/viewer.log`; a startup failure also shows an alert. |
| "LBD Viewer is damaged and can't be opened" | The download was changed on its way, or the app was copied without its signature. Download the disk image again, then approve it as above. |

## The viewer and its pages

| You see | Cause and fix |
|---|---|
| "This page has no valid session" | The tab belongs to a viewer that has stopped, or it was opened from a bookmark. Start the viewer again from the menu or by opening a file. |
| A red line at the top: "The viewer has stopped" | The viewer stopped while the page was open: it was closed, crashed, or stopped by itself because the page sent no sign for a while (a browser can put a tab to sleep: Edge's sleeping tabs, Chrome's Memory Saver). The page stays as it was, read-only, so you can still read and copy from it. Start the viewer again by opening a file or running `lbd-view`; it opens in a new browser tab. Until the line comes (within 30 s), a save says *The viewer doesn't answer (stopped?)*. |
| "Can't reach the viewer" | The viewer stopped, for example after all tabs were closed or after sleep. Start it again. |
| "Already open in Page N" | A file is open in Figure in one page at a time. Click **Show it in Page N**, or move the tab there (right-click → **Move to Page N**). See [Several browser tabs](../viewer/tabs.md#several-browser-tabs). |
| "The move was cancelled (…); the files stay here" | The other page was closed, or didn't take the files within a few seconds (a new browser tab blocked as a pop-up, or closed). Nothing is lost. Allow pop-ups for the viewer's address to move tabs to a new browser tab. |
| A tab shows 🔒 *now open in Page N* | This page was asleep (a closed laptop) and another page opened the file meanwhile. Close this copy; the file is in Page N. |
| Double-clicked files don't open in a new browser tab | By default they open as tabs in the viewer page you used last: see [**Files opened from Explorer / Finder open in**](../viewer/settings.md#general). |
| "This path is not inside one of your folders" | [Add the folder](../viewer/library.md#add-a-folder) that holds the file, or open the file by double-clicking it. |
| A notice that a folder no longer exists | A folder in the Library was moved, deleted, or is on a drive that isn't connected. Reconnect it, or right-click it → **Remove from the Library…**. |
| A folder item shows ⚠ | The viewer can't read that entry (no permission, or a link whose target is gone). Point at it for the reason. |
| "Couldn't search …" or "… couldn't be read, so the results may be incomplete" | Some folders couldn't be searched (permissions, a disconnected drive). The results show what could be read. |

## Files: opening, saving, measuring

| You see | Cause and fix |
|---|---|
| A file can't be opened | It may not be an LBD file, or it may be from a newer major format version. The message says which; update the viewer for newer files. |
| "… is a measurement that hasn't finished: it opens in Explore …", or **Open in Figure** greyed out | A file being measured (`name.lbd.writing`) opens only in Explore. Look at it there; open it in Figure once the measurement has finished, or after **Recover** of a stopped one ([why](../viewer/explore.md#files-that-change)). |
| "…was changed since this tab opened it" when saving | Another program, a script, or another computer wrote the file after you opened it. **Overwrite** saves your view anyway (the data stays); **Reload** shows the file as it is now. |
| "…your unsaved plot settings were dropped" | The file was written again (by your program, a script, a sync client) while you had changed its plot settings. Save a view into the file to keep it across runs. See [Files that change](../viewer/tabs.md#files-that-change). |
| "The file was changed on disk, but the new version can't be read" | The file is still being written, or the program writing it stopped halfway. The tab keeps the previous version and updates when the file is written again. |
| Saving fails: "… it is open in <program>; close it there and save again" (Windows) | Windows can't replace a file another program has open. Saving waits up to 3 seconds; if the file stays open (an image viewer, Excel, a sync client), close it there and save again. LBD Viewer only opens a file for a moment. |
| Saving fails: "… it is read-only", "… the disk is full (… free; … needed)" or "… the folder … doesn't exist" | Said at once, and nothing was replaced. Clear the read-only setting, free some room, or make the folder (or save elsewhere), and save again. |
| Your program's save wrote "name (2).lbd" with a warning | The file changed after your program loaded it (LBD Viewer saved a view or wrote a label, another script saved it). Both are kept: compare them, then delete the one you don't need. |
| An image shows "can't be read" | The file is damaged or not really an image of that type. Very large images (above about 180 megapixels) are refused for safety. |

### "The change was undone"

"… a program was stopped while it changed this file, so the change was undone. The file is as it was before": LBD or your script
was stopped (a crash, a power cut) in the middle of a small change, such as a label. LBD had kept what it replaced, and put it back.
Make the change again. If it says that LBD *left the file as it is*, another program changed the file after the stop: the
message names where what was there before is kept. Some of such a file may be damaged: look at it, or take a copy or an
[earlier version](../viewer/copies.md) of it. When it is as it should be, delete the named file and the message goes.

### "… is half changed"

The same, but LBD can't put the file right at this moment: another program has it open, or it is read-only. The message says
which. Solve that, and open the file again. Until then LBD doesn't read it, since some of its numbers may be wrong. MATLAB and
Julia say "may be half changed": open the file once in LBD Viewer, or with `lbd.info` in Python, which puts it right.

### Repair a file still marked open for writing

"… was being changed when its program stopped, so HDF5 still marks it as open for writing": a
program was stopped while it had the file open to change it, and every program
now refuses it. Its data is most likely intact: click **Repair** (in the Library, Explore or
Figure), or run `lbd.recover(path)`. If it says the file "is open in" a program, close it there
first. See [Writing while measuring](writing-while-measuring.md).

## Figures and styles

| You see | Cause and fix |
|---|---|
| A figure shows a red error | The message says what's wrong (a heat map of a 1-D value, an axis the value doesn't have, invalid math in a label). Change the setting, or **Undo it**. See [Notes and errors](../viewer/plotting.md#notes-and-errors-under-the-figure). |
| A yellow note under a figure | The figure was drawn, but something was adjusted or ignored, e.g. the file asks for a preset that only exists on another computer, or its saved view names a value that no longer exists. The note says what. |
| A single number isn't plotted | Values without axes (a fitted constant) are listed with their value under **Numbers**, not drawn. |
| "invalid style: rcparams.font.size: a font size is from 3 to 60 pt, …" | A style value is out of range. The message names the setting; see [Style settings](../styles/settings.md). |
| "rcparams.font.sise: matplotlib … has no setting 'font.sise'; did you mean 'font.size'?" | A typo in a style (JSON window, imported file, Python dict). Unknown settings are never ignored silently; fix the name. |
| "this style was made by an older LBD … and is not read" | A preset or style file of LBD 2.0 or before: older styles are not converted. Make it again on the Styles page (it lists such presets as made by an older LBD). |
| Error: the font '…' is not installed | The style's font isn't on this computer. The message lists fonts you can use. The default font, Arial, is on Windows and macOS; on Linux install it (e.g. the `ttf-mscorefonts-installer` package), or set the style's font to DejaVu Sans, which ships with matplotlib and gives identical figures everywhere. |

## Your programs

| You see | Cause and fix |
|---|---|
| Python: `ModuleNotFoundError: No module named 'lbd'` | The module is installed in another Python environment than the one running your script. Run `python -c "import sys; print(sys.executable)"` in the same place as your script, and run the `pip install` command of the [Language modules](../viewer/language-modules.md) page with that Python. |
| Python: pip says the package "requires a different Python", or finds no `h5py` for your Python | LBD needs Python 3.9 or newer, with a Python for which `h5py` has a ready-made package. Install a newer Python (or make an environment with one) and install LBD there. |
| MATLAB: `lbd` is unknown ("Unable to resolve the name 'lbd.…'") | The module's folder isn't on MATLAB's path. Add it as [Language modules](language-modules.md) says (`addpath`, then `savepath` to keep it). |
| Julia: "Package LBD not found in current path" | The module isn't installed in the Julia project you are in. Run its `Pkg.develop` there, as [Language modules](language-modules.md) says, or activate the project you installed it in. |
| "metadata 'big_array' is 800 KB; metadata holds at most 64 KB: store it as a value" | One metadata entry holds at most 64 KB (about 8 000 numbers), in every language. Store a long array as a value, which has no such limit, and keep short settings in the metadata. See [Concepts](concepts.md). |

Something not listed here: the message says what happened and what to do. If it doesn't, or
something fails silently, that is a bug: please [report it](about-these-docs.md).
