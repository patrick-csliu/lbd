# Saving views and exporting

**Save view** keeps the plot in the file; **Export** makes a PDF, SVG, PNG or JPG at its real
size. Both are on the [Figure](plotting.md) page.

![The figure toolbar and the save buttons](img/save-export.png){ width="560" }

1. **Zoom:** how big the figure is shown here (it doesn't change the exported size).
2. **Export:** PDF, SVG, PNG or JPG, at the figure's real size.
3. **Save view** (in the View line above the controls, or Ctrl+S, ⌘S on macOS) stores what is
   shown inside the `.lbd` file.
4. **↶ / ↷** (Ctrl+Z, Ctrl+Y) undo and redo; **Back to saved view**, shown when the file has a
   saved view, drops your unsaved changes.

## Saving a view into the file

A *view* is how a file is plotted: the plot settings and the style. **Save view** stores what is
shown inside the `.lbd` file, replacing the saved view:

- the plot settings (type, values, axes, colour, complex mode, scales, labels, slider positions,
  annotations); a setting you cleared is removed;
- the file's own style settings as shown (a setting you cleared is removed);
- the preset, saved whole ([the style inside a data file](../styles/files-and-export.md#the-style-inside-a-data-file)).

Saving over a saved view of another plot (another plot type or horizontal axis) asks first, and
names the saved settings the file loses: see
[What happens when you change the plot type](plotting.md#what-happens-when-you-change-the-plot-type).

**Save view** waits until the figure shows your last change (*Wait for the figure*), and is
greyed out while a change can't be drawn, so what is saved is what is shown. The viewer also
draws the view once more before it writes the file: a view that can't be drawn is never saved.

From then on the file opens like this everywhere: on any computer with LBD Viewer, for anyone you
send it to, and with `lbd.plot.plot(path)` in Python. *The data itself is never changed.* How
the file is written: the setting [**Edit data files**](settings.md#library).

The [View line](plotting.md#the-view-line) says what is shown and offers what fits:

| View line | Buttons |
|---|---|
| View: saved in the file | **Save view** greyed out (nothing to save); **Remove saved view**: deletes the saved plot settings and style from the file, after asking |
| View: saved in the file · changed | **Save view**, **Back to saved view** |
| View: from Explore · not saved (or · changed) | **Save view**, **Back to saved view** (a figure from Explore that draws the saved view says *saved in the file*, and Undo of the hand-over takes *from Explore* back) |
| View: automatic · nothing saved in the file (or · changed) | **Save view** (there is no saved view to go back to: **↶** takes changes back) |

**Ctrl+S** (⌘S on macOS) is Save view, also while you type in a field: what you typed applies
first, and the view is saved once the figure shows it. **↶ / ↷** (or Ctrl+Z / Ctrl+Y outside a
text field) undo and redo any change of the figure: data choices, labels, style, Back to saved
view.

*If the file changed since you opened it* (another program, a Python script, or the viewer on
another computer wrote it), saving asks first:

- **Overwrite** saves your view anyway, replacing the saved view in the file (the data stays);
- **Reload** shows the file as it is now, dropping your unsaved changes;
- **Cancel** keeps your changes, unsaved.

*A view or a preset?* A saved view belongs to one file. A preset (on [Styles](styles-page.md)) is
a look shared by many files: size, fonts, colours. Change the preset to make every figure match,
and save a view to fix how one file is shown. From code: [`lbd.set_plot`][lbd.set_plot]
(Python), or setting `plot`/`style`/`style_name` before saving in any language.

## Exporting

**Export: PDF / SVG / PNG / JPG** saves the figure exactly as shown, at its real size:

- A **Save as** dialog opens in the data file's folder, with the name `<file>_<values>.<format>`
  filled in. Change the folder or name, or cancel. It asks before replacing a file, and the name
  must keep the format's extension.
- The dialog is a window of the system, which can open *behind* the browser window: a message
  says *The Save dialog is open (it may be behind this browser window)*. A second **Export** while
  it is open opens no second dialog; it says where the first one is.
- On a system without a save dialog (some minimal Linux installs), the figure goes to your
  browser's download folder instead.

| Format | Use it for |
|---|---|
| PDF | Papers, theses, LaTeX: sharp at any zoom, fonts embedded. |
| SVG | Editing in Inkscape or Illustrator, web pages. |
| PNG | Word, PowerPoint, chat and email, at the style's resolution (or the **DPI** set next to Width/Height). |
| JPG | Only when something insists on JPG. It compresses with loss: thin lines and small text get blurred edges, so the viewer shows a short warning after saving. Prefer PNG. |

What each format contains: [Exported files](../styles/files-and-export.md#exported-files).

**Copy picture** (next to the export buttons) puts the same PNG on the clipboard, to paste into
slides, a chat or notes without saving a file. Explore copies its pictures as on screen (see
[Getting data out](data-out.md#copy-picture)).

Next: [Styles](styles-page.md), to make every figure match.
