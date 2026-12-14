# Library

**Library** is the list of every data file under your folders: you narrow it down by folder,
date, labels and search, and the file you select is described on the right.

![The Library workspace: numbered parts](img/library.png)

1. **Folders:** the folders you added, with the number of data files below each. **All
   folders** lists everything in all of them; a folder lists everything below it, at any depth.
2. **Dates:** year → month → day, with the number of files on each. Click one to see only those
   files; click it again to see all dates. Ctrl+click and Shift+click choose several, as in every
   filter list (see [Choose several](#choose-several)).
3. **Search:** words, fields and comparisons (`tag:paper -user:alex`, `points:>1000`); the box
   suggests what can come next. No word is reserved: a word is a filter only with a colon
   straight after it (`is:starred`); alone (`is`, `unreadable`) it is searched as text, and so
   is text in quotes (`"is:x"`). See [Searching the Library](search.md).
4. *The list:* one row per data file, newest first. Click a column title to sort by it; click
   again to reverse.
5. **The selected file:** see [below](#the-selected-file).

## Add a folder

1. **Folders** → **+ Add folder**.
2. **Choose a folder…**, or paste its path (for example copied from the Explorer address bar) and press **Add…**.
3. Say where it is kept: *only on this computer*, *synced with other computers*, or *online only*. What each means for LBD is said
   there, and in [First start](../getting-started/first-start.md#where-each-folder-is-kept).
4. **Add this folder**.

The Library reads the folder's data files and lists them. The viewer can only read files inside
the folders you added, and files you open directly (a double-click, the command line).

## Remove a folder

Right-click the folder (or point at it and click **⋯**) → **Remove from the Library…**. LBD
first says what changes: how many files leave the Library (and how many have labels), the
labels only they have, and open tabs showing them. Nothing on disk is changed: the files and
their labels come back when you add the folder again. The same menu shows a folder in Explorer /
Finder, copies its path, shows only this folder, and changes where it is kept (**Kept: …**).

## Filters write into the search

The folders, dates and [labels](labels.md) on the left are the *filters*. A click puts the part
you could also type into the search box, and a second click takes it out again, so the box
always shows everything the list is narrowed by.

| Click | Writes |
|---|---|
| a folder | `in:"D:\Data\2026"` (that folder and the folders inside it; **All folders** removes it) |
| a year, month or day | `date:2026`, `date:2026-03`, `date:2026-03-14` |
| a project, user or tag | `project:"Project A"`, `user:"alex"`, `tag:"paper"` |
| ★ Starred only | `is:starred` |
| an entry of **Needs attention** | its word, below (`is:conflict`, `is:unreadable`, …) |

### Choose several

Every filter list (Folders, Dates, Project, Users, Tags, Needs attention) takes the same keys, as the list of
files does:

| Key | Chooses |
|---|---|
| a click | that entry alone (a click on the only chosen one: none) |
| **Ctrl**+click (**⌘**+click on macOS) | adds that entry, or takes it away |
| **Shift**+click | every entry from the one you last clicked to this one, in the order the list shows them (the insides of folded entries don't count) |
| **Ctrl**+**Shift**+click | adds that range to the chosen ones |

The list marks everything chosen, and the search box shows a list's chosen entries as one part,
any of them:

| Chosen | Writes |
|---|---|
| two folders | `in:"D:\Data\A" OR in:"D:\Data\B"` (in brackets when the search has more) |
| days, months or years next to each other | a range: `date:2026-03-03..2026-03-10` (no day with files lies between them unchosen) |
| other dates | any of them: `date:2026-03-10,2026-03-03` |
| two projects, users or tags | `project:"A","B"`, `user:"alex","sam"`, `tag:"paper","draft"` (a file has one project: either of them) |

It works the other way round too: a part typed the way a click writes it ticks its box, also
several typed with `OR` (`in:"A" OR in:"B"`, `tag:"a" OR tag:"b"`) and a range of dates. A
label typed as "without" (`-tag:"old"`) shows crossed out, ⊘ old. A part a box can't show
(`tag:pap`, `date:>=2026-03`, an `OR` with other kinds of parts, anything in brackets with other parts)
leaves the box as it is, and its heading says **+ 1 typed filter**.

The counts in each box are for the rest of the search, so they say what a click there would
give; each file is counted once. A chosen date with no file in the search stays with 0, and an
empty box says *None in these results*.

◧‹ at the top of the filters hides them; ◧› at the edge of the list brings them back (its
number counts the filters in use). Drag the edge of the filters or of the selected file to make
them wider (double-click: fit the longest name); the widths are remembered in this browser. The
filters belong to the browser tab: they stay while you go to Explore or Figure, and the
[Files sidebar](files-sidebar.md) there lists the same files. Back in the Library, the list is
where you left it (also in **Pictures**), with the selected file in view; a new search starts at
the top, and so does a reload. The rows, the counts and the previews you saw are shown at once,
without being read again; if files changed meanwhile, the rows in view are brought up to date in
place.

### Needs attention

Under the label lists, **Needs attention** gathers the files that need a look, each kind with the
number of its files. It shows only the kinds some file has, and isn't there at all when nothing
needs attention. Its entries are chosen as in every filter list: a click, **Ctrl**+click,
**Shift**+click; several chosen show the files of any of them.

| Entry | Writes | What to do |
|---|---|---|
| **⚠ Copies that differ** | `is:conflict` | see [Copies that differ](copies.md#copies-that-differ) |
| **⚠ Can't be read** (every reason) | `is:unreadable` (`is:damaged` is the same) | see its kinds below |
| · **Left open (repair)** | `unreadable:left-open` | its program stopped while writing it, so HDF5 still marks it open: **Recover…** or **Repair** |
| · **Cut off** | `unreadable:cut-off` | it ends early: copy it again from where it came from |
| · **Needs a newer LBD** | `unreadable:newer` | update LBD |
| · **Nothing measured** | `unreadable:nothing-measured` | its measurement stopped before its first point: there is nothing in it |
| · **Other** | `unreadable:other` | any other reason (most often a file that breaks the LBD format: fix the program that wrote it) |
| **Stopped before finishing** | `is:stopped` | **Recover…** makes it an `.lbd` file |
| **No sign lately** | `is:silent` | a measurement on another computer that went silent: look there |

**⚠ Can't be read** holds every file the Library can't read, whatever the reason, also one never
seen before; its kinds always add up to it (**Other** takes the rest), and it chooses them all at
once. A file that another program holds for a moment isn't broken: the next check usually reads
it. Chosen entries show ✓; a word typed as "without" (`-is:stopped`) shows ⊘. The states of
files being measured follow the measurement: one that finishes leaves **Stopped before
finishing** by itself. ★ Starred only stays a switch, and **Missing files** stays a link (those
files aren't in the list).

## Find a file by its id

Every `.lbd` file has an id, and a CSV saved from it names that id in its comments
(`# id: 0192d4e2-…`). Paste the whole id, its last part (after the last `-`), or the whole
comment line into the search box: the Library lists the file, its [copies](copies.md) in other
folders, and the files made from it (*made from this file*). Only the folders you added are
searched: if nothing is found, add the folder that holds the file.

## The selected file

The right side shows as much as it can without scrolling, laid out for its own width:

- *The header*, as on the Explore and Figure pages: ☆ / ★ (click to star), the title, **Open in
  Explore** and **Open in Figure**; under it the date and the path (its copy button copies it;
  point at it for the whole path).
- **The [preview](previews.md) and the file's facts** side by side when there is room (about 650
  pixels), else one under the other: the description, when it was created, its size, folded
  **File (written by, format)**, and its [labels](labels.md): **Project**, **Users**, **Tags** and
  **Comment**. A file whose measured data a program changed on request after it was measured says
  so: **Data edited** with when and what (every edit when you point at it; [the
  rules](../programs/reading-writing-safely.md#changing-measured-data-on-purpose)). The file
  panel's **About** tab in Explore and Figure shows it too.
- **Values** and **Axes:** the tables of what the file holds. An axis's **Step** is from one point to the next (*uneven*: the points aren't evenly spaced). Its **From** and **To** are
  its first and last points, with a unit prefix (5120310000 Hz is 5.12031 GHz); a variable
  sweep's give its range. A file of single numbers says *None* under Axes.
- **Metadata**, with a filter box: the plain entries in columns, then each group under its
  heading (**▾ group** · 2 entries).

A search that leaves the selected file out of the list keeps it selected, and says so; a label
changed there still reaches every selected file. A selected file renamed or moved outside LBD is
followed by its id: *Renamed outside LBD: it was …, now …*.

Plugins that are on may add their actions, on one line under the file's head: **Actions**. It shows
the actions you starred or, while none is starred, the two you used last; **All (N) ▾** lists every
one by plugin, with a star (☆) that puts it on the line and, from ten on, a search. Stars and the
last used are remembered in this browser. The same actions are at the end of the file's right-click
menu: a few as they are, more under **Plugin actions ▸**, after the starred ones. With several files
selected, they are the actions on all of them (also in ☰ → **Tools** → the plugin). The plugin gets
only those files. If an action has settings, they are asked first: *Run* or **Cancel**. What it answers is
said in a message that names the plugin.

## Rename or delete a file

- **Rename…** asks for the new name. The extension must stay (`.lbd`, `.lbd.json`, an image's),
  and a name that already exists is refused. An open tab follows the new name, in whichever
  browser tab it is open, and keeps its unsaved settings.
- **Move to Recycle Bin…** asks first, then moves the file to the Recycle Bin (Trash), from
  where you can restore it. An open tab of it is closed, with a note. On a network drive there
  may be no Recycle Bin (a NAS may have its own), so the question says the file may be deleted
  for good; if the drive has none, the file isn't deleted and a message says so.

A file that can't be renamed or moved says why: read-only, a full disk, or open in another
program.

## Dates

A file's date is its `created` time: when its data was created, written into the file by the
program that made it, in the time zone it was made in. Copying, syncing or renaming the file
doesn't change it. A file whose date can't be read is dated by its modification time, greyed.

[**Show dates in**](settings.md#library) sets how the Date column, the pictures and the Files
sidebar show dates: in this computer's time zone (the default), in another one, or as written in
the file, with its zone (`+08`) when it isn't yours. Point at a date for the other form. Sorting
always goes by the real moment. A file's **Created** line, the date tree and the date filter stay
as written in the file, so a file made at 23:30 at `+00` is under its own day there, though Date
may show the next day.

## Files being written

A measurement written while it runs (see
[Writing while measuring](../getting-started/writing-while-measuring.md)) is called
`name.lbd.writing` until it is finished. It shows **Live** in place of a preview, LBD never
writes into it, and it opens only in Explore (see
[Explore → A file being measured](explore.md#a-file-being-measured-live), which also says how to watch it grow). The Library lists its state; its
tab's dot in Explore says the same (green, amber, red):

| State | Means |
|---|---|
| **measuring…** | its measurement is writing it now, on this computer |
| **measuring elsewhere…** | measured on another computer and synced here; its heartbeat (`name.lbd.live`) keeps changing: *Measuring on LAB-PC* |
| **no sign lately** | measured elsewhere, but no sign came for about ten minutes (longer with slow steps): it stopped, or the sync is paused. **Recover a copy…** makes `name (recovered).lbd` and leaves the file as it is |
| **stopped before finishing** | its measurement ended without finishing it (a crash, a script that didn't close it); its line says how many points it wrote. **Recover** makes it `name.lbd` (or `name (2).lbd`) with everything it holds |

A file being written into which *nothing was measured yet* (its measurement started, but no point
came) says so, in LBD's words, instead of a state: while its measurement runs on this computer,
it shows once the first point is written; otherwise its box says that there is nothing to
recover (it stopped before its first point, or the computer measuring it hasn't written one yet)
and that the file can be deleted.

See also [Several computers](../getting-started/several-computers.md).

## Files that change

The list keeps itself up to date: a new data file appears, a removed one disappears and a
changed one is read again, usually within a second or two, while your selection stays.

- *A file that can't be read* (damaged, not an LBD file, or from a newer LBD) stays in the list,
  greyed and marked ⚠; select it to see why.
- *A rescue file* (`name.lbd.rescue`): a save from a program failed because its data couldn't
  make a valid file (a value whose shape no longer fits its axis), and LBD kept everything it was
  given there. The Library lists it with a note (*a save that failed: this is the data that
  couldn't be saved*), what went wrong and what it holds. It isn't an `.lbd` file, so it doesn't
  open in Explore or Figure. **Recover…** makes it `name.lbd` again when its data can make a
  valid file; if `name.lbd` exists, both are kept (the rescue's as `name (rescued).lbd`). The new
  file is read back first; only then the rescue file goes to the Recycle Bin. When its data still
  can't make a file, the note says why: read it back in a script (`lbd.recover`), fix it and save.
- *A file read with a warning* (a value's numbers outside its categories, a part LBD ignores):
  its box says what LBD's reader said, in its words, above the preview; Explore's note says it too.
- *A file a program stopped while changing it* is still marked by HDF5 as open for writing, and
  every program refuses it, though its data is most likely intact. Its box has **Repair**: LBD
  copies the file, clears the mark on the copy, checks that it reads, and puts it in the file's
  place (as `lbd.recover`). Viewing a file never repairs it. See
  [Writing while measuring](../getting-started/writing-while-measuring.md).
- *A file held for a moment* (by another program, a cloud file not downloaded) is tried again at
  the next check.
- *A folder that can't be reached* (a network drive offline) keeps its files listed, with their
  labels, and is named as not reachable until it is back.

**Check folders now** (next to the search box) looks through every folder at once. It says
**Checking the folders…**, then what it found (**3 new files, 1 changed**, or **Nothing new**),
and names every folder or file it couldn't read, with why.

## Columns

| Column | Shows |
|---|---|
| **Name** (shown) | the file's title, with the file name beside it in grey where they differ (unless **File name** is shown, or **File name after the title** is off); the file name when it has none |
| **Date** (shown) | when the data was created (see [Dates](#dates)) |
| **Sweep size** (shown) | the swept axes' points, e.g. `401×31`; empty for a file of single numbers |
| **Values** | the names of the values in the file |
| **Folder** | where the file is, below its added folder |
| **File size**, **File name**, **Modified** | from the disk |

- *Choose the columns:* right-click the titles (or Shift+F10 on one); **Reset columns** gives
  the first order and widths. **File name after the title** in the same menu shows or hides the
  grey file name after a title (on at first).
- *Move a column:* drag its title, or right-click it → **Move … left / right / to the start**.
- *Change a width:* drag the line at the right edge of its title: only that column changes; the
  columns after it keep their widths and move. The room freed is an empty space after the last
  column, which a column added next takes first; a column made wider than the room there is
  makes the columns after it narrower, together, in proportion. Shift + drag: the two columns
  beside the line trade width, the others don't move. Double-click the line: the column as wide
  as its title. With the line focused (Tab), ← and → do the same as a drag, Shift + ← → as
  Shift + drag. Or right-click a title → **Width of …**.

A cell cut short shows its whole text when the pointer rests on it, with more where there is
more: a name its title and its file name, each on its line, and its folder; a date its other
form; a file size its exact number of bytes; a sweep size its axes' names. The **Pictures** cards
and the [Files sidebar](files-sidebar.md) show the same.

The columns, their order and widths are remembered. Every chosen column is always shown and the
list never scrolls sideways: when the list gets narrower, the empty space after the last column
goes first, then every column gets narrower in proportion. A column gets no narrower than the
first letter of its title. Widths set with an earlier version are read as the widths they had
when they were set.

## Keys and mouse

A click shows a file on the right; **Enter** or a double-click opens it in [Explore](explore.md),
**Shift+Enter** in [Figure](plotting.md). **Ctrl**+click and **Shift**+click select several
files; **Space** stars them. A click on the list's empty space (below the last row or picture), or
**Esc** in the list, clears the selection: the right side says *No file selected*. A click on a
row, a column title or the scroll bar doesn't. Every key: [Keys](index.md#keys).

Right-click a row (or the Menu key, or Shift+F10) for **Star**, **Add tag…**, **Set project…**,
**Add user…**, [the measurement's identity](copies.md), **Update preview**, **Open in Explore**,
**Open in Figure**, **Save as CSV…**, **Show in folder**, **Copy path**, **Open in a new browser
tab**, **Rename…** and **Move to Recycle Bin…** (Trash on macOS and Linux).

## Narrow windows

Below about 1280 pixels (half a screen, a laptop), the filters slide over the list when you click
◧›, and close when you click a folder or a date (not with Ctrl or Shift: you are choosing several), press Esc or click beside them. Below about 900
pixels the Library shows the list or the file you clicked, with **← Back to the list** (or Esc).

## How the Library notices new files

- *When the viewer starts,* it looks through every folder.
- *While it runs,* the system tells it when something changes in a folder, and only that folder
  is looked at again: a new file appears in about a second.
- *Every 7 minutes* it looks through every folder again, as a safety net, since a notice can be
  lost (many changes at once, a computer waking from sleep).
- *A folder on a network drive* (a NAS, a mapped drive, `\\server\share`) is looked through every
  60 seconds instead: notices of files added by another computer don't reliably arrive.
- *A folder where notices can't be had* is looked through every 10 seconds, and the reason is
  told.

The status line under the search says how the folders are watched (**New files: noticed at
once**, or how many are checked every 60 or 10 seconds); point at it for each folder. A file in
the Files sidebar or an open tab is checked on its own every 2 seconds.

## Files left after a program stopped

A program stopped while saving can leave a temporary file
beside the data (`~name.lbd.….tmp`, `name.lbd.finishing`, `~.lbd-library.json.….tmp`, or a
heartbeat `name.lbd.live` without its `name.lbd.writing`). Once one is over an hour old, the
status line says so: **Left after a program stopped: 2 files, 1.2 GB. Move them to the Recycle
Bin?** Clicking it lists them and asks first; they are never removed by themselves.

Next: [Searching the Library](search.md), then [Labels](labels.md).
