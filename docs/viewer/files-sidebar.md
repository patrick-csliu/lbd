# The Files sidebar

The **Files** sidebar on the left of Explore and Figure is a quick way to the next file without
going back to the [Library](library.md): the Library's selection, the folder tree, the starred or
the recent files, and in Figure also images and style files.

![The Files sidebar in Figure, listing the Library selection](img/files-sidebar.png){ width="560" }

1. *Which list* (when [Settings → Files sidebar](settings.md#files-sidebar) offers more than one).
2. *The Library's filters* of this browser tab, and **Edit ↗**.
3. **Search in these files…**
4. **The file shown.**
5. ◧‹ hides the sidebar; the **Files** icon in the [left bar](side-bars.md) shows it again.

## The lists

| List | Shows |
|---|---|
| **Library selection** (always there) | the Library's list with this browser tab's filters and sort. The parts of its search show above the list as chips, read-only; **Edit ↗** goes to the Library to change them. So: narrow the files down once in the Library, then go through them here. |
| **Folders** | the folders you added, as a tree ([below](#folders)); in Figure also images and style files |
| **Starred** | the starred data files |
| **Recent** | the data files you opened lately in this browser tab, newest first; only those in the Library's folders can be found (the sidebar says how many are elsewhere) |

The other lists are switched on in [**What the Files sidebar can list**](settings.md#files-sidebar)
and chosen with a menu at the top of the sidebar (Explore and Figure show the same one).

**Search in these files…** narrows the sidebar's list only, never the Library's search. It is the
same box as the Library's, with its suggestions and **ⓘ** ([Searching the Library](search.md)),
and both searches must match: `-draft` here lists the Library selection without the files with
"draft". (A search with `OR` is kept in brackets, so `a OR b` in the Library and `c` here mean
`(a OR b) c`.)

On a [plugin's](plugins.md) own page with a **Files** sidebar, the lists follow the kinds of file
the page names: the **Library selection** and **Starred** list data files only (and are offered
only when the page lists data files), **Folders** and **Recent** the page's kinds. The page may open
on **Folders** the first time; after that it keeps the list you choose there, apart from Explore's
and Figure's. When the page lists its files in **Folders** and Folders is off, a line at the top
says so, with the way to Settings → **Files sidebar**. A page may also leave out the folders that
hold none of its files: they show as LBD finds such files in them (*Looking through folders…*
stands at the tree's end meanwhile), and a folder it can't read shows, marked ⚠.

A new browser tab made from this one (**Open in a new browser tab**, **Move to a new browser tab**)
starts with the same Library search; after that each tab has its own.

## Files in the list

- *Click* a file to look at it, *double-click* (or Enter) to keep it open: in Explore to explore
  it, in Figure to plot it. A file being measured opens in Explore, also from Figure
  ([why](explore.md#files-that-change)).
- **↑ ↓** step through the list, showing each file in turn. **Space** stars the selected file (and
  takes the star off again).
- *Right-click* for the same menu as in the Library (star, tags, project, open, show in folder,
  rename, [move to the Recycle Bin](library.md#rename-or-delete-a-file) …).
- *Ctrl+click* (⌘+click on macOS) or middle-click opens a file in a new browser tab.

**⋯** next to the search chooses how each file is shown, the same in every browser tab:

| Layout | Each file |
|---|---|
| **Two lines** (default) | the name and the date, then a small line with the fields you tick (sweep size, project, tags, …) |
| **One line** | the name, and the first field you tick on the right |
| **Columns (sort by any)** | a small version of the Library's list: click a title to sort by it; drag a title's edge (or right-click it → **Width of …**) to change only that column's width, Shift + drag to trade width with the next column, double-click it for the column's own width, as in the [Library](library.md#columns); when the columns don't fit, the list scrolls sideways with the names kept in place |

The name is the file's title, or its file name (**⋯ → Name: the file name**). **Name** and
**Date** above the list sort it, in every layout; a second click reverses it. It is the sidebar's
own order: until you choose one, it follows the Library's.

◧‹ hides the sidebar and ◧› shows it again (each browser tab remembers its choice). Drag
its right edge to make it wider; double-click the edge to fit the longest name. In a window
narrower than about 1280 pixels it slides over the plot, and closes when you keep a file open, a
file arrives from Explorer / Finder or another page, or you press Esc or click beside it.

## Folders

The **Folders** list shows the folders you added in the Library, every subfolder in them, and the
files below. It is a way in by place, apart from the Library's filters.

![The folder tree with a file's right-click menu](img/folders.png){ width="560" }

1. **Find files in all folders…:** part of a file name, found in every subfolder of every
   listed folder, ignoring case (at most 500 matches per folder).
2. **⋯:** **Fold all folders**, **Read the folders again**, **Manage folders in Library**.
3. *A folder you added.*
4. *A subfolder:* click it (or select it and press Enter) to open or close it. Open folders are
   remembered in this browser.
5. **A file.** Its icon shows its kind (below).
6. *The right-click menu* (below).

| Icon | Files | Clicking opens |
|---|---|---|
| ◧ | `.lbd` data files | the file's details and plot |
| ✎ | `.lbd.json` style files (Figure only) | a preview of the style ([Style files](#style-files)) |
| ▣ | images: `.png .jpg .jpeg .gif .bmp .tif .tiff .webp .svg` (Figure only) | the image and its metadata, view only ([Images](#images)) |

Other files are not shown; in Explore the tree lists data files only. New, rewritten and deleted
files show up within a few seconds (**⋯ → Read the folders again** does it at once). Hidden and
system folders are skipped: names starting with `.`, `__pycache__`, `node_modules`, `venv`,
Synology's `@eaDir`, `#recycle` and `#snapshot`, Windows' `$RECYCLE.BIN` and `System Volume
Information`. Folders are added and removed in the [Library](library.md#add-a-folder); they can't
be renamed or deleted from the viewer.

### Right-click menu

Right-click an item (or select it and press the Menu key or Shift+F10):

| Item | Menu |
|---|---|
| A listed folder | **Show in folder**, **Copy path**, **Manage folders in Library** |
| A subfolder | **Show in folder**, **Copy path** |
| A data, style or image file | **Open in Explore**, **Open in Figure** (data files), **Show in folder**, **Copy path**, **Open in a new browser tab**, **Rename…**, **Move to Recycle Bin…** (Trash on macOS and Linux) |

**Show in folder** opens the folder in File Explorer, Finder or your file manager, with the file
selected. **Rename…** and **Move to Recycle Bin…** work as in the Library:
[Rename or delete a file](library.md#rename-or-delete-a-file). A plugin that is on may add its
actions on a file at the end of the menu ([the Library's](library.md#the-selected-file)).

## Images

Clicking an image shows it, *view only*: the viewer never changes images. Below it:

| Item | Meaning |
|---|---|
| Format, pixels | e.g. PNG, 2007 × 1464. |
| Printed size | Pixels ÷ dpi, in mm, when the file stores its dpi. For figures exported by LBD this equals the style's size, e.g. 85 × 64 mm. |
| Resolution | The stored dpi. |
| Colour | Colour mode and bit depth, e.g. RGBA, 8 bit; 16-bit camera TIFFs are shown with their contrast stretched. |
| Frames | For animated GIFs and multi-page TIFFs (the first is shown). |
| File size, modified | |
| Embedded information | Text stored in the file: figures exported by LBD record which program, version and data file made them; photos show their camera data. |

*Zoom: 100 %* shows the image at its printed size when the dpi is known. TIFF and BMP files are
converted for display only. SVG files are shown as images, with scripts blocked.

## Style files

Clicking a `.lbd.json` [style file](../styles/files-and-export.md#style-files) shows its name,
description, size and font; a *preview* (the first data file open in another tab, plotted in this
style); and **All settings** as JSON. **Import as preset** adds it to [Styles](styles-page.md)
under a name you choose; a preset with that name is never overwritten.

Next: [Tabs and browser tabs](tabs.md).
