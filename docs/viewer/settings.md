# Settings

Every setting in the viewer's **⚙ Settings**, in the order the dialog shows them, and where the
viewer keeps its files.

![The ⚙ settings](img/settings.png){ width="620" }

**⚙** at the top right (or **Ctrl+,**, **⌘,** on macOS) opens the settings, in sections (1).
They apply to every viewer tab and to the next start.

- **Find a setting…** (2) finds one in any section by a word ("cloud", "dark", "GB").
- A dot marks a section where something isn't as LBD starts; **Reset this section…** puts it
  back, and names the settings it would switch.
- Each setting has its name, a line about it, and its control (3).
- Esc, **×** or a click beside the dialog closes it. `#settings/memory` at the end of the
  viewer's address opens that section.

A setting takes effect at once. Those that change a lot ask first and say what will happen:
**Edit data files**, **Read each file's details** (how many files), **Draw previews of** every
file (how many are drawn) and emptying the **Picture cache** (how much is deleted). A risky
memory limit is only warned about, under its field.

## General

| Setting | What it does |
|---|---|
| **Theme** | *Light* at first. *System* follows the light or dark mode of your system, also when it changes while the viewer is open; *Light* and *Dark* stay as chosen. Figures, Explore's pictures and the Library's previews always stay on white: a picture of data keeps the colours it is drawn with. The Help pages have their own light/dark switch. |
| **Open LBD Viewer in** | How the viewer shows its pages on this computer. *LBD's own window*, the default: a window of its own, with LBD's name and icon and no address bar, made by your system's web engine; starting LBD again brings it to the front. *A Chrome or Edge window*: a window of Chrome, Edge, Chromium or Brave without their address bar. *A browser tab*: a tab of your default browser, as in LBD 3.1. Each choice says when this computer doesn't have it; LBD then uses the next one down and says why. Used from LBD Viewer's next start. This setting belongs to this computer, not to the settings file. |
| **Files opened from Explorer / Finder open in** | *This viewer (a tab)*, the default: in the viewer page you used last. *A new page*: a new page every time (a new window, or a new browser tab). |
| **Data files go to** | *Explore* (the default) or *Figure*, for a data file double-clicked outside LBD. A file being measured always opens in Explore. |
| **Settings and presets** (For another computer) | **Save to a file…** writes LBD's settings and your presets into one file. **Take from a file…** on the other computer lists what would change before it changes anything; the settings and the presets can be taken separately. A preset whose name is another one there is kept beside it (*mine 2*). What belongs to one computer isn't in the file: folders, memory, the screen's size, the answer about new versions, and plugins with their settings. |

## Display

### Print size: calibrate the screen

**Print size on this screen** makes 100 % of a figure its real printed size (the Figure page's
zoom, the Styles page's **Real size**). A browser can't know how big its screen is, so until the
screen is calibrated, 100 % is about 96 pixels per inch and says **100% (approximate)**; this
section then says *Not calibrated: about 96 dpi*.

1. **⚙ → Display**. The bar starts at the width the computer reports for the screen, if it does
   (the system reports its main monitor: on another monitor the bar starts at 96 pixels per inch).
2. Hold a card against the bar (a bank or ID card is 85.6 mm wide) and make the bar as long as the
   card with the slider or **−** / **+**; or measure the bar with a ruler and type its length.
3. **Save for this screen**. 100 % then says **100% (print size)**.

The calibration is kept as the screen's own pixels per mm, so the browser's zoom (Ctrl + / −) and
the system's display scaling keep 100 % at the real size. It is kept in the viewer's settings, so
every browser on this computer uses it.

- Each screen is kept by its size in pixels; a second monitor of another size needs its own
  calibration (two of the same size share one).
- A zoom and a new display scaling at the same time may say approximate until you calibrate
  again. In Firefox, whose screen size changes with its zoom, a zoomed page may too.
- **Reset** forgets this screen's calibration; **Reset this section…** forgets every screen's.

**Not calibrated** works the same way, only less accurately. The first time the viewer sees a
screen without a calibration, it keeps 96 pixels per inch at the browser's zoom and display
scaling of that moment, so a later zoom or display scaling doesn't change the size of 100 %
either. Calibrating the screen replaces it.

- Known limit: if the browser was zoomed when the viewer first saw the screen, every size is off by
  that zoom (steadily, not changing with later zooms) until you calibrate the screen, or set the
  browser's zoom to 100 % and press **Reset**.

### File tabs: Tab names

| Setting | What it does |
|---|---|
| **Tab names** | What the file tabs of Explore and the Figure page show. *Title* (the default): the file's title, with the file name in the tab's tooltip; two open files with the same title show their file names beside it. *File name*: the file name, with the title in the tooltip. A file without a title shows its file name either way. Every open browser tab follows at once. |

### Side bars: Files view

| Setting | What it does |
|---|---|
| **Files view** | Where the [Files sidebar](files-sidebar.md) of Explore and Figure opens in a window 1280 pixels wide or more. *Beside the page* (the default): the page makes room for it. *Over the page*: it lies over the page, which keeps its place, and closes when you click the page or press Esc. A narrower window always shows it over the page. The pin in its header changes this setting too. See [The side bars](side-bars.md). |

## Library

| Setting | What it does |
|---|---|
| **Where each folder is kept** | Each open folder with its answer: *Only on this computer*, *Synced with other computers*, *Online only*, or *not set* for a folder added before LBD asked (it is read as before). Click one to change it. See [First start](../getting-started/first-start.md#where-each-folder-is-kept). |
| **Read each file's details** | On (the default): the title, date, sweep size, values and metadata of every file are read, to list and search them. Off: names, sizes and file dates only, in every folder. A folder kept *online only* is never read by itself, so this can stay on: see [Previews → Reading each file's details](previews.md#reading-each-files-details-cloud-storage). |
| **Draw previews of** | *Every file (in the background)* (the default; needs **Read each file's details**), *The selected file and rows near it*, or *Only when I click Show preview*. See [Previews](previews.md#reading-each-files-details-cloud-storage). |
| **Picture cache** | How many preview pictures are kept, and their size; **Empty** deletes them. They are drawn again as needed; previews chosen in Explore are kept. |
| **Show dates in** | *This computer's time zone* (the default), *Another time zone*, or *As written in the file*. See [Library → Dates](library.md#dates). |
| **Edit data files** | How LBD writes a label, an id or a saved view into a finished data file. *In place* (the default) changes only what changes, in about 10 ms at any size. LBD first keeps what it will replace, so after a full disk, a crash or a power cut you have the old file or the new one. *Copy and swap* writes a complete copy and puts it in the file's place, so a power cut leaves the old file or the new one, both whole; it needs room for the copy and takes about 1 s per GB. See [Several computers](../getting-started/several-computers.md). |
| **Rebuild the Library…** | Forgets the Library's list and reads every folder again, when the list looks wrong and **Check folders now** doesn't put it right. Your files, their labels, Explore's views, previews and settings are not touched; the question says what is lost: see [When files or folders move, go away or come back](copies.md#when-files-or-folders-move-go-away-or-come-back). |

## Files sidebar

**What the Files sidebar can list**, besides the Library selection (always there): **Folders**
(in Figure also images and style files), **Starred**, **Recent**. You choose between them in the
sidebar: see [The Files sidebar](files-sidebar.md).

## Explore

| Setting | What it does |
|---|---|
| **Panels for a new file** | *First value only* (the default), *At most 2 … 5 values*, or *All values (up to 6)*: a file opened in Explore for the first time gets a panel per value, up to this many. |
| **When the data changes** | *Follow the data* (the default) or *Keep the view*: how a new panel starts. See [Follow the data](explore.md#when-the-data-changes-follow-the-data). |
| **Grid on Curves**, **Show points on Curves**, **Grid on Scatter** | *New plots start with*: on, a new plot of that type starts with grid lines or dots on the stored points; off (the default), as the style says, or without points. |
| **Size of points** | The dots of **Show points**: *Small* (3 screen pixels, the default) or *Large* (4). Explore only: figures draw the style's markers. |
| **Kept when a file is opened again** | Which parts of a file's Explore view come back: **Panels and layout**, **Plot type, values and axes**, **Traces**, **Colours and scales**, **Colour limits**, **Slider positions**, **Operations and equations**, **Zoom**, **Sync**, **Cursor options**. See [What is remembered](explore.md#what-is-remembered-and-where). |
| **Every trace at a cursor line, at most** | How many visible traces a vertical or horizontal cursor marks and lists (20 at first). A high number can make every cursor move slow. |

## Memory

| Setting | What it does |
|---|---|
| **Leave free** | Memory in GB for the rest of the computer. Empty: 0, the viewer uses what the computer reports as available. Data under 64 MB is always read whole. |
| **Use at most** | Empty: no limit; reading something larger than the free memory then asks first. With a limit, more than it is refused. |

See [Large files](../getting-started/large-files.md#large-files-in-lbd-viewer).

## Measurements

| Setting | What it does |
|---|---|
| **Show the progress** | The status line of a file being measured. Under it, each part on or off: **Time left**, **Percentage**, **Points measured**, **Slow axes** (e.g. 23 of 90). All on at first. |
| **Notify me when a measurement ends** | A browser notification when a measurement finishes or stops while the viewer is in the background. Off at first; the browser asks once. |

See [Writing while measuring](../getting-started/writing-while-measuring.md).

## Plugins

| Setting | What it does |
|---|---|
| **Plugins** | One card per plugin: on or off, what it adds and declares, **Check**, **Report…**, **Save as file…**, **Remove…**, and how often it stopped working. **Add a plugin…** adds one from its file or folder, off until you turn it on; **Start without plugins…** turns them all off until LBD is started again. |

Below LBD's own sections, the list has a **Plugins** group: one entry per plugin, on or off, each
opening the plugin's own page with its settings and background automation
([A plugin's own page](plugins.md#a-plugins-own-page-in-settings)).

See [Plugins](plugins.md).

## About

| Setting | What it does |
|---|---|
| **LBD Viewer** | The viewer's version. |
| **New version** | Whether a newer release exists. **Check now** asks GitHub at once. LBD never downloads or installs anything by itself. |
| **Check for new versions online** | Once a day when the viewer starts, it asks GitHub for the latest release, sending only the program's name and version. Off: it never goes online. From the next start; the first start asks. |
| **File format** | The file format version of this LBD (see [Versions and compatibility](../getting-started/concepts.md#versions-and-compatibility)). |

The Library's columns and the Files sidebar's layout are chosen where they are used.

## Where things are stored

| What | Windows | Linux | macOS |
|---|---|---|---|
| Settings: folder list, default preset, the ⚙ settings (`settings.json`) | `%APPDATA%\lbd\` | `~/.config/lbd/` | `~/Library/Application Support/lbd/` |
| Style presets (`styles/<name>.lbd.json`) | `%APPDATA%\lbd\styles\` | `~/.config/lbd/styles/` | `~/Library/Application Support/lbd/styles/` |
| Log of the installed app (`viewer.log`) | `%LOCALAPPDATA%\lbd\Logs\` | none; messages go to the terminal or the desktop session log | `~/Library/Logs/lbd/` (the app); with uv none, messages go to the terminal |
| LBD's database: the remembered [Explore](explore.md#what-is-remembered-and-where) views (`catalog.sqlite`), the Library's index of your files (`library.sqlite`) and previews (`previews.sqlite`), both caches, and the log of unexpected errors (`viewer.log`) | `%LOCALAPPDATA%\lbd\` | `~/.local/share/lbd/` | `~/Library/Application Support/lbd/` |
| Summaries of maps and curves larger than memory (`summaries/`, deleted when the file closes) | `%LOCALAPPDATA%\lbd\summaries\` | `~/.local/share/lbd/summaries/` | `~/Library/Application Support/lbd/summaries/` |
| Running-viewer record (`server.json`) and the start lock (`start.lock`) | `%LOCALAPPDATA%\Temp\lbd\` | `$XDG_RUNTIME_DIR/lbd/` | `~/Library/Caches/TemporaryItems/lbd/` |
| A mark of each viewer running on these settings on this computer (`running/<computer>/<process>.lock`; with `LBD_CONFIG_DIR`, in that folder) | `%LOCALAPPDATA%\lbd\` | `~/.local/share/lbd/` | `~/Library/Application Support/lbd/` |
| Which folders are expanded in the Files sidebar's folder tree | the browser's site storage | the browser's site storage | the browser's site storage |

Uninstalling the viewer asks whether to keep settings and presets (the default is to keep them).
The environment variable `LBD_CONFIG_DIR` sets another settings folder (the database then goes
there too), and `LBD_RUNTIME_DIR` another running-viewer record. A second, separate copy needs
both: on the same settings, `lbd-view` finds the running viewer by its mark and hands it the files,
whatever its `LBD_RUNTIME_DIR` (two viewers on one Library could both write its files and its
database).

Next: [Command line](command-line.md).
