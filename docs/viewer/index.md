# The window

LBD Viewer lists the `.lbd` files in your folders, lets you explore their data and makes figures
of them. It runs on your own computer and shows itself in a window of its own (or in your web browser,
as you choose in [Settings](settings.md#general)); nothing is uploaded anywhere. This page names the parts of its window and every key.

It has three workspaces, switched at the top left:

- **[Library](library.md):** find measurements: every data file under your folders as one list.
- **[Explore](explore.md):** look at data: zoom, read values, step through traces. A
  double-clicked data file opens here.
- **[Figure](plotting.md):** make a figure to export, with its style. The window below shows
  Figure.

## The window at a glance

![LBD Viewer with a data file open: numbered parts](img/overview.png)

1. **Workspaces and pages:** **Library**, **Explore** and **Figure** on the left; **Styles** and
   **Language modules** on the right. A plugin's pages come after them, behind a thin line: its
   work pages after Figure, its settings-like pages after Language modules. A new page
   starts on the Library, one opened for a file starts on that file, and a reloaded one stays
   where it was.
2. **Page number:** this browser tab's number. The viewer can be open in several browser tabs,
   each a numbered *page*: see [Tabs and browser tabs](tabs.md).
3. **⚙ Settings:** see [Settings](settings.md).
4. **Help** opens this documentation. It is part of the viewer, so it works without internet.
5. **Files sidebar:** the Library's list with this browser tab's filters, or the folder tree,
   the starred or the recent files. Click a file to look at it, double-click to keep it open. See
   [The Files sidebar](files-sidebar.md).
6. **Tabs:** the files open in this page. ◧‹ at the top of the Files sidebar hides it; the
   **Files** icon in the [left bar](side-bars.md) shows it again. Right-click a tab to close it or move it to
   another page.
7. **File header:** the file's title and path (its copy button copies it), **Open in Explore**,
   📂 show in folder, **ⓘ** file info and **⋯** (the tab's menu). It looks the same in Explore.
8. **Plot controls,** in folding sections: **Data**, **Axes**, **Curves**, **Annotations** and
   **Style**. See [Figure](plotting.md).
9. **Figure toolbar:** zoom, the figure's printed size, and **Export** as PDF, SVG, PNG or JPG.
   See [Exporting](saving-and-exporting.md#exporting), and [at its printed size](plotting.md#see-the-figure-at-its-printed-size).
10. *The figure:* exactly as it will be exported, redrawn after every change.
11. *The View line:* what is shown and its look; **↶ / ↷** undo and redo; **Save view** stores
    the plot inside the `.lbd` file. See
    [Saving a view](saving-and-exporting.md#saving-a-view-into-the-file).
12. *The Inspector:* the file's description and details, values, axes, metadata and labels, in a
    panel of its own. See [Figure → The Inspector](plotting.md#the-inspector).

In a window narrower than 700 px, Styles, Language modules, the plugins' pages and **Help** are in
the **⋯** menu (Library, Explore and Figure stay), so the page never scrolls sideways.

## The ☰ menu

☰ at the top left holds what isn't daily work:

- **Add a folder…**, **Open a file…** ([below](#open-a-file-starting-the-viewer)), **Check folders
  now**, **Rebuild the Library…**;
- **Plugins ▸**: **Manage plugins…**, **Add a plugin…**, **Start without plugins…**
  ([Plugins](plugins.md));
- **Tools ▸**: one submenu per plugin that is on, with its commands, actions and pages;
- **Output** ([Output](output.md)), **Documentation**, **Keyboard shortcuts…**
  ([Keys](#keys)), **Report a problem**;
- **Check for updates**, **About LBD Viewer**.

An entry with ▸ opens its submenu beside it when you point at it or click it, or with → ; ← or
Esc closes it again. Every menu of the viewer (☰, the right-click menus, the tab menus) works the
same way.

## Open a file: starting the viewer

- **Double-click an `.lbd` file** in File Explorer (Windows), Finder (macOS) or your file
  manager (Linux). It opens as a tab in the viewer page you used last, or in a new page
  if none is open.
- **Start menu / applications menu / desktop shortcut → LBD Viewer** opens the viewer without a
  file. When it already runs, its window comes to the front. (In a browser tab or a Chrome or
  Edge window a new page opens instead: the viewer can't bring those to the front, browsers
  don't allow it.)
- **☰ → Open a file…** shows your system's Open dialog, with data files (`.lbd`) first and then
  the kinds of file a plugin that is on reads. The file opens in Explore, as a double-click on it
  does: one in your folders as from the Library, one outside them as from the file system, and a
  file only a plugin reads by that plugin. Where the viewer can't show a dialog, it asks for the
  file's path instead.
- **Command line:** `lbd-view`, `lbd-view file.lbd` or `lbd-view some/folder`; see
  [Command line](command-line.md).

Only one copy of the viewer runs at a time. Opening more files adds them to the same viewer.

## The viewer's pages

| Page | What it does |
|---|---|
| **Library** | Every data file under your folders as one list: [Library](library.md), [Searching the Library](search.md), [Labels](labels.md), [Previews](previews.md), [Copies and missing files](copies.md). |
| **Explore** | Look at data: [Explore](explore.md), [Plot types](plot-types.md), [Reading values](reading-values.md), [Operations and equations](operations.md), [Getting data out](data-out.md). |
| **Figure** | A file's figure, its style and export: [Figure](plotting.md), [Saving views and exporting](saving-and-exporting.md). |
| **Styles** | Make and edit style presets, and choose the default one: [Styles](styles-page.md). |
| **Language modules** | Install the module for each programming language on this computer: [Language modules](language-modules.md). |
| **⚙ Settings** | How the viewer behaves on this computer: [Settings](settings.md). |
| **Help** | Opens this documentation in a new tab. |

Small **?** buttons next to the plot controls, on the Styles page and on the Language modules
page open the matching page of this documentation.

## Menus, windows and keys

Everything in the viewer can be reached with the keyboard. **Tab** moves between the controls;
the **Menu** key or **Shift+F10** opens the menu of the focused row or tab, and the arrow keys
move in it. **Esc** closes the menu, pop-up, window, dialog or drawer on top, only that one, and
the focus goes back to what opened it.

## Keys

☰ → **Keyboard shortcuts…** lists every key of the viewer by page, the same list as below. A
page's keys work only on that page; Ctrl+, and Esc work everywhere. Some plugins let you give a
key to their functions there ([Plugins](plugins.md#keys-for-a-plugins-functions)). On macOS, ⌘
takes the place of Ctrl.

| Where | Key | Does |
|---|---|---|
| Anywhere | Tab | the next control |
| | Menu key, Shift+F10 | the menu of the focused row, tab or plot |
| | ↑ ↓, → ← in a menu | the entry below or above; open or close a submenu (▸) |
| | Esc | closes what is on top (menu, pop-up, window, dialog, drawer) |
| | Ctrl+, | opens [Settings](settings.md) |
| | ← → on a dragged edge | makes a column wider or narrower (↑ ↓ for a strip below); Home: its first size |
| Lists of files (Library, Files sidebar) | ↑ ↓, Page Up, Page Down, Home, End | move through the list |
| | ← → | in the Library's pictures: the file before or after |
| | Enter | opens the file (Library: in Explore; Shift+Enter: in Figure) |
| | Space | stars the selected files, or takes their star off |
| | Ctrl+A | selects every file loaded in the Library's list |
| | Ctrl+click, Shift+click | selects several files or tabs |
| | Esc | in the Library's list: no file selected (when nothing else is open on top) |
| Search boxes | ↑ ↓, Enter or Tab, Esc | choose a suggestion, take it, close the suggestions |
| Explore's tabs | ← → | the tab before or after |
| A slider | ← →, Page Up / Page Down, Home / End | one point, bigger steps, the ends |
| An Explore plot (after clicking it) | ← → | the active cursor one stored point (Shift: 10); 3D bars: turn by 5° (Shift: 15°) |
| | ↑ ↓ | curves: the next or previous trace; maps: one row |
| | A | switches the active cursor (1 ↔ 2) |
| | M, N, P | cursor 1 to the max, min, peak; with Shift, cursor 2 |
| | [ ] | the first slider one step back or on |
| | + − | zoom in or out around cursor 1 |
| | Home, 0 | show everything |
| | C | cuts on or off (maps); a scatter plot's side histograms |
| | K | cursors on or off |
| | 1 … 6 | makes that panel the active one |
| | Esc | cancels a box being drawn; else removes the cursors |
| | ? | the list of mouse actions and keys |
| Figure | Ctrl+S | Save view |
| | Ctrl+Z, Ctrl+Y | undo, redo (outside a text field) |
| | Esc | cancels placing an annotation; closes the Inspector when the focus is in it |
| JSON windows | Ctrl+Enter | Apply |
| | Shift+Alt+F | Format |
| | Ctrl+Space | suggestions |
| | Ctrl+F | search in the text |
| | arrows, Shift+arrows on the title | move, size the window |
| Labels | Ctrl+Enter in Comment | saves the comment |

With Ctrl, Alt or ⌘, a key on an Explore plot is the browser's, never the plot's (Ctrl+= zooms the
page, Ctrl+P prints). Explore's mouse actions are in [Explore](explore.md#moving-around) and
[Reading values](reading-values.md).

Next: [Library](library.md), to find your files.
