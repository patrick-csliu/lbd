# Folders and files

## The Files sidebar

Explore and Figure have a **Files** sidebar on the left: a quick way to the next file without
going back to the [Library](library.md).

![The Files sidebar in Figure, listing the Library selection](img/files-sidebar.png){ width="560" }

1. **Which list** (when ⚙ Settings → Files sidebar offers more than one).
2. **The Library's filters** of this browser tab, and **Edit ↗**.
3. **Search in these files…**
4. **The file shown.**
5. **◧‹** hides the sidebar; **◧›** at the left of the tab row shows it again.

- **Library selection** (always there): the Library's list with this browser tab's filters
  (its search, with the folder, date and labels chosen on the left written into it) and sort.
  The parts of that search show above the list as chips, read-only; **Edit ↗** goes to the
  Library to change them. So: narrow the files down once in the Library, then go through them
  in Explore or Figure.
- **Search in these files…** narrows the sidebar's list only; it never changes the Library's
  search. It is the same box as the Library's, with its suggestions, mistakes said under it and
  **ⓘ** (see [Searching the Library](search.md)), and both searches must match: `-draft` here lists the Library
  selection without the files with "draft". (When either search has an `OR`, it is kept apart in
  brackets, so `a OR b` in the Library and `c` here mean `(a OR b) c`.)
- In the **Recent** list the search works the same way, among the files opened lately. It can
  only find files in the Library's open folders: when some recent files are elsewhere, the
  sidebar says how many.
- **Click** a file to look at it, **double-click** (or Enter) to keep it open. **↑ ↓** step
  through the list, showing each file in turn. **Space** stars it; **right-click** gives the
  same menu as in the Library (star, tags, project, open, show in folder, rename, …).
- **◧‹** at the top of the sidebar hides it; **◧›** at the left of the tab row shows it again
  (each browser tab remembers its own choice). Drag its right edge to make it wider;
  double-click the edge to fit the longest name.

**How each file is shown** (the **⋯** next to the search; the same in every browser tab):

| Layout | Each file |
|---|---|
| **Two lines** (default) | the name and the date, then a small line with the fields you tick (sweep size, project, tags, …) |
| **One line** | the name, and the first field you tick on the right |
| **Columns** | a small version of the Library's list, to **sort** by any column: click a title (the sidebar's own order; the Library keeps its own). Drag a title's edge to make the column wider (remembered), or right-click the title (Shift+F10) → **Width of …**; when the columns don't fit, the list scrolls sideways with the names kept in place |

The name is the file's title, or its file name (**⋯ → Name: the file name**).

**Name** and **Date** above the list sort it, in every layout; a second click reverses the order.
It is the sidebar's own order: the Library keeps its own, and until you choose one the sidebar
follows the Library's.

**⚙ Settings → Files sidebar** adds other lists, chosen with a menu at the top of the sidebar
(Explore and Figure show the same one):

| List | Shows |
|---|---|
| **Library selection** | the Library's list with this browser tab's filters (always offered) |
| **Folders** | the folders you added, as a tree ([below](#folders)); in Figure also images and style files |
| **Starred** | the starred data files |
| **Recent** | the data files you opened lately in this browser tab, newest first |

A new browser tab made from this one (a file's **Open in a new browser tab**, or a tab's **Move
to a new browser tab**) starts with the same Library search; after that each tab has its own.
**Move to Page N** leaves that page's filters as they are.

In a window narrower than about 1280 pixels the sidebar slides over the plot when you click
**◧›**, and closes when you keep a file open (double-click), a file arrives from Explorer / Finder
or another page, or you press Esc or click beside it.

## Folders

The **Folders** list of the Files sidebar (switch it on in ⚙ Settings → Files sidebar) shows the
folders you added in the Library, and inside them every subfolder and these files. It is a way
in by place, apart from the Library's filters.

![The folder tree with a file's right-click menu](img/folders.png){ width="560" }

1. **Filter files in all folders…:** type part of a file name to find it in every listed folder.
2. **⋯** folds all folders, reads them again, or goes to the Library to add or remove folders.
3. **A folder you added.**
4. **A subfolder:** click to open or close it.
5. **A file.** The icon shows its kind (below). Click to look at it, double-click to keep it
   open: in Explore to explore it, in Figure to plot it. A file being measured
   (`name.lbd.writing`) opens in Explore, also from Figure: it is plotted in Figure once the
   measurement has finished.
6. **The right-click menu** of a file: show it in Explorer, copy its path, open it in a new
   browser tab, rename it, move it to the Recycle Bin.

| Icon | Files | Clicking opens |
|---|---|---|
| ◧ | `.lbd` data files | the file's details and plot |
| ✎ | `.lbd.json` style files (Figure only) | a preview of the style; see [Style files](images-and-style-files.md#style-files) |
| ▣ | images: `.png .jpg .jpeg .gif .bmp .tif .tiff .webp .svg` (Figure only) | the image and its metadata, view only; see [Images](images-and-style-files.md#images) |

Other files are not shown. In Explore the tree lists data files only.

| To | Do this |
|---|---|
| Add or remove a folder | In the [Library](library.md): **Folders → + Add folder**, then **Browse…** to pick one, or paste a path (for example copied from the Explorer address bar) and press **Add**; the **×** next to a folder removes it from the list (no files are deleted). |
| Open or close a folder | Click it, or select it and press Enter. Open folders are remembered in this browser. |
| Star a data file | Select it and press **Space**, as in every list of files (Space again takes the star off). |
| Close all folders | **⋯ → Fold all folders**. |
| Find a file | Type in **Filter files in all folders…**. It searches every subfolder of every listed folder for file paths containing the text, ignoring case. At most 500 matches are shown per folder. |
| See new files | Nothing to do: new, rewritten and deleted files show up within a few seconds (see [Files that change](#files-that-change)). **⋯ → Read the folders again** does it at once. |
| Open a file in a new browser tab | Ctrl+click it (⌘+click on macOS), middle-click it, or right-click → **Open in a new browser tab**. |

Hidden and system folders are skipped:
- names starting with `.`,
- `__pycache__`, `node_modules`, `venv`,
- Synology's `@eaDir`, `#recycle` and `#snapshot`,
- Windows' `$RECYCLE.BIN` and `System Volume Information`.

### Right-click menu

Right-click an item in the panel (or select it and press the Menu key or Shift+F10):

| Item | Menu |
|---|---|
| A listed folder | **Show in folder**, **Copy path**, **Manage folders in Library** |
| A subfolder | **Show in folder**, **Copy path** |
| A data, style or image file | **Show in folder**, **Copy path**, **Open in a new browser tab**, **Rename…**, **Move to Recycle Bin…** |

On macOS and Linux the menu says Trash for the Recycle Bin.

- **Show in folder** opens the folder in File Explorer, Finder or your file manager, with the
  file selected.
- **Rename…** asks for the new name. The extension must stay the same (`.lbd`, `.lbd.json`, or
  the image's), so the file stays in the panel; a name that already exists is refused. An open
  tab of the file follows the new name, in whichever browser tab it is open, and keeps its
  unsaved settings.
- **Move to Recycle Bin…** asks first, then moves the file to the Recycle Bin (Trash), where
  you can restore it. If the drive has no Recycle Bin (some network drives), the file is not
  deleted and you get a message. An open tab of the file is closed, with a note. For a file on a
  network drive the question says so first: there may be no Recycle Bin there (a NAS may have
  its own), so the file may be deleted for good. The same in the Library.
- When a file can't be renamed, moved or changed, the message says why: a read-only file or
  folder is said to be read-only, a full disk as full (with how much is free and needed), and
  only a file another program holds is said to be open in another program.

Folders can't be renamed or deleted from the viewer.

**Browse…** opens your system's folder dialog. If your system has none (some minimal Linux
installs), paste the path instead.

The viewer can only read files inside the listed folders, and files you open directly by
double-clicking or from the command line.

## Tabs

| Action on a file | Result |
|---|---|
| **Single-click** | Opens the file in a *preview tab*, whose name is in italics. For data files it shows the details. The next single-click replaces the preview tab, so browsing doesn't pile up tabs. |
| **Double-click** (or Enter), or the **Plot** button | Keeps the tab. In [Explore](explore.md) the data is shown to explore; in Figure it is plotted as a figure. A file being measured opens in Explore instead, with a message: Figure takes it once it has finished. |

Click a tab to switch to it, double-click a preview tab to keep it, and close a tab with its
**×**. Each tab keeps its own plot settings while it is open. Keeping several files in tabs is
a quick way to compare them.

To act on several tabs, select them: Ctrl+click (⌘+click on macOS) adds or removes a tab,
Shift+click selects a range. Right-click a tab (or the file's name above its plot) for:
- the tab: **Close**, **Close others**, **Move to Page N** with the files that page already has,
  **Move to a new browser tab** (see [Several browser tabs](#several-browser-tabs));
- its file: **Show in folder**, **Copy path**, **Rename…**;
- all tabs: **Close all**, **Move all tabs to Page N**, **Move all tabs to a new browser tab**.

The tab part acts on the selected tabs if you right-click one of them, otherwise on that tab
alone.

The menu for all tabs is also on the empty part of the tab row (right-click) and on the **⋯**
button at its right end, which stays in place however many tabs are open.

Ctrl+click means *select* on a tab, but *open in a new browser tab* on a file in the Folders
panel.

## Several browser tabs

You can open the viewer in several browser tabs or windows, for example to compare two files
side by side: put two browser windows next to each other, and hide the Files sidebar in each.

Each browser tab showing the viewer is a numbered **page**: its title and the badge at the top
say **Page 1**, **Page 2**, …. A new page takes the lowest free number, so after you close
Page 2, the next page you open is Page 2 again.

**Files you open from Explorer or Finder** (a double-click, or `lbd-view file.lbd`) go to the
page you used last, as kept tabs. That page comes to the front, or, if the browser doesn't
allow it, its tab title flashes ("● 1 file arrived"). With no page open, a new browser tab
opens. To get a new browser tab every time instead, choose it under **⚙** at the top right:
*Files opened from Explorer / Finder: in a new browser tab*. A file being measured
(`name.lbd.writing`) always opens in Explore, also when data files are set to open in Figure.

**A file is open in Figure in one page at a time.** So two pages can never hold different
unsaved settings for the same file. Opening a file that another page has asks **Show it in Page
N**, and a file from Explorer that is already open is shown in its page. [Explore](explore.md)
tabs don't count: Explore never writes into a file, so any page can explore any file, also
while another page has it in Figure. (Two pages exploring one file remember what the last one
showed.) To show an Explore tab in another browser tab, right-click it → **Open in a new
browser tab**.

![A tab's right-click menu with Move to Page 2](img/tabs-menu.png)

1. **This page's number**, also in the browser tab's title.
2. **The tab** that was right-clicked (or the selected tabs).
3. **Move to Page 2:** the other open pages are listed with the files they already have.
4. **Move to a new browser tab** opens a new page with the tab in it.
5. **The tab's file:** show it in Explorer, copy its path, rename it.
6. **All tabs:** close them, or move them all to another page or a new browser tab. The same
   menu opens from the empty part of the tab row and from the **⋯** button at its end.

**Moving tabs.** Right-click a tab → **Move to Page N** or **Move to a new browser tab**. The
tabs move with their unsaved settings. While they are moving, they show ⇢ and can't be closed,
saved, renamed or moved again. The files leave this page only once the other page has them: if
that page is closed, or a new browser tab is blocked or closed before it opens them, the move
is cancelled, the tabs stay here, and a message says why.

The **Move to Page N** entries always list the pages that are open now. A page you close leaves
the other pages' menus within a few seconds, even if the browser didn't say it was closing (a
crash, a killed browser). A menu that is open at that moment updates itself: the entry turns
grey and says *Page 2 was closed*.

If your browser blocks the new tab, allow pop-ups for the viewer's address
(`http://127.0.0.1:…`).

Changes reach every page: a renamed or deleted file updates the page that has it open (its
Figure and Explore tabs), and added or removed folders, label changes and changed style presets
show in every page.

**How many pages.** A browser opens at most six connections to the viewer, shared by all its
tabs. The pages of one browser share a single connection to hear the viewer's news, so many pages
can be open and each still answers at once. If requests wait for a free connection anyway (a
browser that can't share it, or a lot going on at once), the page says *Too many viewer pages are
open in this browser*: close some of them.

A page that was asleep for a while (a closed laptop) registers again when it wakes up. Its
tabs stay, except files another page opened meanwhile: they show 🔒 *now open in Page N*.

## Files that change

When a program writes a file again while the viewer shows it, for example a simulation you run
over and over while fixing it, the viewer shows the new version by itself, within about two
seconds. You don't need to close and open the file.

- **An open tab** reads the file again and redraws its plot. Above the plot it says *Updated
  14:32:05*.
- **Unsaved plot settings are dropped**, with a message, because they were made for the data
  before. To keep a view across runs, save it into the file (**Save view**) or
  have your program write it, then every new version opens like that.
- **The Files sidebar** shows new files, and removes deleted ones (in its folder tree: in the folders that are open).
- **A file that is gone** (deleted, or being written again) stays on screen as it was, with a
  note, and updates when it is back.
- **A file that can't be read yet** (still being written) keeps showing the previous version
  while the viewer tries again. If it still can't be read after about 10 seconds, the note
  says why; it updates when the file is written again.
- **A tab moved to another page** while its file changed drops its unsaved settings the same way.

The viewer only looks at each file's size and time to notice a change; it never keeps a file
open. While a browser tab is in the background, it doesn't check; it catches up as soon as you
come back to it. Images and style files update the same way.

The language modules write a file under a temporary name and then put it in place, so the
viewer never sees half a file from them. On Windows, if the viewer happens to be reading the
file at that moment, saving waits for it (up to 3 seconds).

## File details

Under **File contents** you see:
- the description, creation time, writing program (and the one that recovered it, if any), file
  size and format: *file format 1.2, read by LBD 2.0.0 (it reads formats up to 3.0)*, the
  file's format, this viewer's version and the newest format it reads (see
  [Versions and compatibility](../getting-started/concepts.md#versions-and-compatibility));
- a **Values** table: name, label, unit, axes, shape and type;
- an **Axes** table: name, label, unit, number of points, first and last value;
- **Metadata** as a tree; large arrays are summarized.

**Show in folder** opens the file's folder in File Explorer or your file manager, with the file
selected.
