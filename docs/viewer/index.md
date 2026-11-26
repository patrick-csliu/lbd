# LBD Viewer

LBD Viewer lists the `.lbd` files in your folders, lets you explore their data (zoom, read
values, step through traces) and makes figures of them. It also shows your figures and style
files. It runs on your own computer and shows its window in your web browser. Nothing is
uploaded anywhere.

It has three workspaces, switched at the top left:

- **[Library](library.md):** find measurements: every data file under your folders as one list, by folder, date and search.
- **[Explore](explore.md):** look at data. The default: double-clicking a data file opens it here.
- **Figure:** make a figure to export, with its style ([Plotting](plotting.md),
  [Saving views and exporting](saving-and-exporting.md)). The window below shows Figure.

## The window at a glance

![LBD Viewer with a data file open: numbered parts](img/overview.png)

1. **Workspaces and pages:** **Library**, **Explore** and **Figure** on the left; **Styles** (how
   figures look) and **Language modules** (installing the module for each programming language
   you use) on the right; in a window narrower than 600 px they and **Help** are in the **⋯**
   menu, so the page never scrolls sideways. See [The viewer's pages](#the-viewers-pages) below. A new page starts
   on the **Library**; one opened for a file (from Explorer or a script) starts on that file; a
   reloaded page stays where it was.
2. **Page number:** this browser tab's number. You can open the viewer in several browser tabs.
   Each is a numbered *page*, and you can move open files between them. See
   [Several browser tabs](folders-and-files.md#several-browser-tabs).
3. **⚙ Settings:** where files opened from Explorer go, and the light or dark theme. See
   [Settings](#settings).
4. **Help** opens this documentation. It is part of the viewer, so it works without internet.
5. **Files sidebar:** the Library's list with this browser tab's filters (or, as chosen in ⚙, the
   folder tree, the starred or the recent files). Click a file to look at it, double-click to keep
   it open (here, in Figure: to plot it); ↑ ↓ step through the list. See
   [The Files sidebar](folders-and-files.md#the-files-sidebar).
6. **Tabs:** the files open in this page. **◧‹** at the top of the Files sidebar hides it for
   more room; **◧›** at the left of the tabs shows it again. Going to Explore or Figure with no
   file open there shows it, so you can choose one. Right-click a tab to close it or move it to another page. See
   [Tabs](folders-and-files.md#tabs).
7. **File header:** the file's title and path, and **Show in folder**.
8. **Plot controls,** in folding sections: **Data** (what to plot), **Axes**, **Curves**,
   **Annotations** and **Style**. See [Plotting](plotting.md).
9. **Figure toolbar:** zoom, the figure's printed size, and **Export** as PDF, SVG, PNG or JPG.
   See [Exporting](saving-and-exporting.md#exporting).
10. **The figure:** exactly as it will be exported, redrawn after every change.
11. **The View line:** what is shown (the saved view, the automatic plot, changed) and its look;
    **↶ / ↷** undo and redo; **Save view** stores your plot settings inside the `.lbd` file, and
    **Back to saved view** drops unsaved changes. See [Saving a view](saving-and-exporting.md#saving-a-view-into-the-file).
12. **File contents** (the file's description, values, axes and metadata) is a panel of its
    own, closed until you open it: with room beside the figure, the round **‹** on the window's
    right edge opens it as a sidebar; with less room (as here), the **▴ File contents** bar at the
    bottom opens it under the figure. See [Plotting](plotting.md).

## Starting the viewer

- **Double-click an `.lbd` file** in File Explorer (Windows), Finder (macOS) or your file
  manager (Linux). The viewer opens it as a tab in the viewer page you used last, or in a new
  browser tab if none is open.
- **Start menu / applications menu / desktop shortcut → LBD Viewer** opens the viewer without
  a file, in a new browser tab, also when the viewer already runs. (The viewer can't bring an
  open browser tab to the front: browsers don't allow it.)
- **Command line:** `lbd-view`, `lbd-view file.lbd` or `lbd-view some/folder`; see
  [Command line](command-line.md#command-line).

Only one copy of the viewer runs at a time. Opening more files adds them to the same viewer.

## Settings

![The ⚙ settings](img/settings.png){ width="620" }

**⚙** at the top right (or **Ctrl+,**, **⌘,** on macOS) opens the settings, in sections (1). They
are saved, and apply to every viewer tab and to the next start. **Find a setting…** (2) finds one in any section by a word
("cloud", "dark", "GB"); a dot marks a section where something isn't as LBD starts, and **Reset
this section…** puts it back. Each setting has its name, a line about it, and its control (3).
Esc, **×** or a click beside the dialog closes it. A link can open a section:
`#settings/memory` at the end of the viewer's address.

A setting takes effect at once, except one that changes a lot, which asks first and says what will
happen: how data files are edited (in place or copy and swap), reading each file's details (how many
files), previews of every file (how many are drawn), and emptying the picture cache (how much is
deleted). **Reset this section…** names
those it would switch. A risky memory limit is only warned about, under its field.

| Section | Settings |
|---|---|
| **General** | **Theme**: *System* follows the light or dark mode of Windows, macOS or Linux, also when it changes while the viewer is open; *Light* and *Dark* stay as chosen. Figures always stay on white, because they are print figures, and so do Explore's pictures and the Library's previews: every picture of data keeps the colours it is drawn with; the Help pages have their own light/dark switch. **Files opened from Explorer / Finder** open *in this viewer (a tab)*, the default, or *in a new browser tab*, and data files go to *Explore* (the default) or *Figure*. |
| **Display** | **Print size on this screen**: calibrate it once so that 100 % of a figure is its real printed size (see [Print size](#print-size-calibrate-the-screen) below). |
| **Library** | **Read each file's details** (for folders in cloud storage, see [Library](library.md#reading-each-files-details-cloud-storage)); which **previews** are drawn, and the picture cache ([Previews](library.md#previews)). |
| **Library, Dates** | **Show dates in**: this computer's time zone (the default), another time zone, or as written in each file (see [Library](library.md)) |
| **Files sidebar** | What the [Files sidebar](folders-and-files.md#the-files-sidebar) of Explore and Figure can list besides the Library selection: Folders, Starred, Recent. |
| **Explore** | **Panels for a new file**; **When the data changes** (Follow the data or Keep the view: how a new panel starts, see [Follow the data](explore.md#when-the-data-changes-follow-the-data)); **New plots start with**: Grid on Curves, Show points on Curves, Grid on Scatter (on: a new plot starts with it; off: as the style says, or without points); **Size of points** (Show points' dots: Small, 3 screen pixels, or Large, 4; Explore only); **Kept when a file is opened again**; how many visible traces a vertical or horizontal cursor marks at its line, at most (more can make each cursor move slow) |
| **Memory** | How much memory to leave free for the rest of the computer, and an optional most to use ([Large files](../getting-started/large-files.md#large-files-in-lbd-viewer)). |
| **About** | The viewer's version and the file format's. |
| **Measurements** | What the status line of a file being measured shows (time left, percentage, points, the slow outer axes; or nothing), and a browser notification when a measurement finishes or stops while the viewer is in the background (off at first; the browser asks once) ([Writing while measuring](../getting-started/writing-while-measuring.md)). |

The Library's own choices (its columns, the sidebar's layout) are made where they are used.

### Print size: calibrate the screen

A browser can't know how big its screen is: a pixel is a different length on every screen, and the
system's display scaling and the browser's zoom change it again. So **100 %** of a figure (the
Figure page's Zoom, the Styles page's **Real size**) is only approximate, 96 pixels per inch, and
says **100% (approximate)**, until the screen is calibrated once:

1. **⚙ → Display**. The bar starts at the width the computer reports for the screen, if it does
   (the system reports its main monitor: on another monitor the bar starts at 96 pixels per inch).
2. Hold a card against the bar (a bank or ID card is 85.6 mm wide) and make the bar as long as the
   card with the slider or **−** / **+**; or measure the bar with a ruler and type its length.
3. **Save for this screen**. 100 % then says **100% (print size)** and is the real size.

Zooming the browser (Ctrl + / −) or changing the system's display scaling keeps 100 % at the real
size: the calibration is kept as the screen's own pixels per mm, and the page works out the rest.
It is kept in the viewer's settings, so every browser on this computer uses it. Each screen is
kept by its size in pixels, with its physical size in pixels when it was calibrated (so it is
found again after a display-scaling change); a second monitor of another size needs its own
calibration (two monitors of the same size in pixels share one). A zoom and a new display scaling
at the same time may say approximate until you calibrate again. **Reset** forgets this screen's
calibration; **Reset this section…** forgets every screen's, and says so first. In Firefox,
whose screen size changes with its zoom, a zoomed page may say approximate again.

## The viewer's pages

| Page | What it does |
|---|---|
| **Library** | Every data file under your folders as one list, by folder, date and search; what is inside the file you select: [Library](library.md), [Folders and files](folders-and-files.md). |
| **Explore** | Look at data: zoom, read values, choose traces: [Explore](explore.md). |
| **Figure** | The figures of your files, their styles and export: [Plotting](plotting.md), [Saving views and exporting](saving-and-exporting.md). |
| **Styles** | Create and edit style presets, and choose the default one: [Styles page](styles-page.md). |
| **Language modules** | How to install the module for each programming language on this computer: [Language modules page](language-modules.md). |
| **Help** | Opens this documentation in a new tab. |

Small **?** buttons next to the plot controls, on the Styles page and on the Language modules
page open the matching page of this documentation.

## Menus, windows and keys

Everything in the viewer can be reached with the keyboard: **Tab** moves between the controls,
the **Menu** key or **Shift+F10** opens the menu of the focused row or tab, and the arrow keys
move in a menu. **Esc** closes the menu, pop-up, window, dialog or drawer on top, only that one,
and the focus goes back to what opened it, so the next Tab goes on from where you were.

## How it runs

- The viewer is a small web server on your computer. It only accepts connections from this
  computer (`127.0.0.1`).
- Each start creates a random **session code**. It is part of the address the viewer opens and
  is required for every request. This stops other web pages in your browser from reading your
  files through the viewer. As a result, a bookmarked address only works while that viewer is
  running.
- **Single instance:** a second start (for example double-clicking another file) hands the
  file to the running viewer, instead of starting a second server.
- **Automatic shutdown:** open tabs tell the viewer every 10 seconds that they are still there.
  About 90 seconds after the last tab closes, the viewer stops by itself. If no tab connects at
  all after a start, it waits at least 60 seconds first. While a tab is open the viewer keeps
  running, however long nothing happens, also after the computer slept: on waking, the tabs get
  15 seconds to say they are still there.
- **Stopping it yourself:** Ctrl+C in the terminal where it runs stops it within a second or
  two (it prints "LBD viewer stopped"). A save in progress finishes first, and labels not yet
  written go into their files. The drawing processes of the Library's previews stop with it, and
  also stop by themselves if the viewer was ended another way (killed, crashed).
