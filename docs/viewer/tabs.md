# Tabs and browser tabs

Files open as tabs in each workspace, and the viewer can be open in several browser tabs at once,
each a numbered page. This page says how tabs work, how to move them between pages, and what
happens when an open file changes.

## Tabs

| Action on a file | Result |
|---|---|
| Single-click | Opens it in a *preview tab*, its name in italics. The next single-click replaces it, so browsing doesn't pile up tabs. |
| Double-click (or Enter) | Keeps the tab. In [Explore](explore.md) the data is shown to explore; in [Figure](plotting.md) it is plotted. A file being measured opens in Explore instead ([why](explore.md#files-that-change)). |

Click a tab to switch to it, double-click a preview tab to keep it, close a tab with its **×**.
Each tab keeps its own settings while it is open. To act on several tabs, select them: Ctrl+click
(⌘+click on macOS) adds or removes a tab, Shift+click selects a range. (On a file in the Files
sidebar, Ctrl+click opens it in a new page instead.)

A tab shows the file's title, and its file name when it has no title or when another open file has
the same title; the tooltip has the rest. **⚙ Settings → Display → Tab names** switches every tab,
on both pages and in every browser tab, to the file name instead
([Settings](settings.md#file-tabs-tab-names)). When there are more tabs than fit, a thin scroll
bar shows under them (wider while the mouse is over the tabs, easier to grab), and the mouse wheel
over the tabs scrolls them sideways: down to the right, up to the left. The tab shown is always
scrolled into view, also when you choose it in the **⋯** list.

### The tab menu

Right-click a tab (or the file's name above its plot):

- *the tab* (or the selected tabs, if you right-clicked one of them): **Close**, **Close others**,
  **Move to Page N** for each other page, with the files it already has, and **Move to a new
  page**;
- *its file:* **Show in folder**, **Copy path**, **Rename…**;
- *all tabs:* **Close all**, **Move all tabs to Page N**, **Move all tabs to a new page**.

The menu for all tabs is also on the empty part of the tab row and on the **⋯** at its right end.
An Explore tab's menu has **Close**, **Close others**, **Close all**, **Open in Figure** and **Open
in a new page**.

![A tab's right-click menu with Move to Page 2](img/tabs-menu.png)

1. **This page's number**, also in the window's or browser tab's title.
2. **The tab** that was right-clicked (or the selected tabs).
3. **Move to Page 2:** the other open pages, with the files they already have.
4. **Move to a new page** opens a new page with the tab in it.
5. **The tab's file:** show it in Explorer, copy its path, rename it.
6. **All tabs:** close them, or move them all to another page or a new page.

## Several browser tabs

You can open the viewer in several windows (or browser tabs), for example to compare two files
side by side: put two windows next to each other, and hide the Files sidebar in each. A *new
page* is a new LBD window, or a new browser tab when the viewer opens in a browser
([**Open LBD Viewer in**](settings.md#general)).

Each window or browser tab showing the viewer is a numbered *page*: its title and the badge at the top say
**Page 1**, **Page 2**, …. A new page takes the lowest free number.

*Files from Explorer or Finder* (a double-click, or `lbd-view file.lbd`) go to the page you used
last, as kept tabs. That page comes to the front, or, if the browser doesn't allow it, its tab
title flashes ("● 1 file arrived"). With no page open, a new page opens. To get a new
page every time: [**Files opened from Explorer / Finder open in**](settings.md#general).

**A file is open in Figure in one page at a time**, so two pages can never hold different unsaved
settings for the same file. Opening a file that another page has asks **Show it in Page N**, and a
file from Explorer that is already open is shown in its page. Explore tabs don't count: Explore
never writes into a file, so any page can explore any file. (Two pages exploring one file remember
what the last one showed.)

### Move tabs to another page

Right-click a tab → **Move to Page N** or **Move to a new page**. The tabs move with their
unsaved settings. While moving, they show ⇢ and can't be closed, saved, renamed or moved again.
The files leave this page only once the other page has them: if that page is closed, or a new
browser tab is blocked or closed before it opens them, the move is cancelled, the tabs stay, and a
message says why. If your browser blocks the new tab, allow pop-ups for the viewer's address
(`http://127.0.0.1:…`). **Move to Page N** leaves that page's Library filters as they are.

The **Move to Page N** entries list the pages open now. A page you close leaves the other pages'
menus within a few seconds, even after a crash; an open menu turns that entry grey: *Page 2 was
closed*.

Changes reach every page: a renamed or deleted file updates the page that has it open, and added
or removed folders, label changes and changed style presets show in every page.

*How many pages:* a browser opens at most six connections to the viewer, shared by all its tabs.
The pages of one browser share a single connection for the viewer's news, so many pages can be
open. If requests still wait for a free connection, the page says *Too many viewer pages are open
in this browser*: close some of them.

A page that was asleep (a closed laptop) registers again when it wakes up. Its tabs stay, except
files another page opened meanwhile: they show 🔒 *now open in Page N*.

## Files that change

When a program writes a file again while the viewer shows it (a simulation you run over and over
while fixing it), the viewer shows the new version by itself, within about two seconds.

- *An open tab* reads the file again and redraws its plot: *Updated 14:32:05*. Explore keeps your
  view ([Explore → Files that change](explore.md#files-that-change)).
- *Unsaved Figure settings are dropped*, with a message, because they were made for the data
  before. To keep a view across runs, save it into the file (**Save view**) or have your program
  write it. A tab moved to another page meanwhile drops them the same way.
- *The Files sidebar* shows new files and removes deleted ones.
- *A file that is gone* (deleted, or being written again) stays on screen as it was, with a note,
  and updates when it is back.
- *A file that can't be read yet* keeps showing the previous version while the viewer tries
  again; after about 10 seconds the note says why.

The viewer only looks at each file's size and time to notice a change; it never keeps a file open.
A browser tab in the background doesn't check, and catches up when you come back. Images and
style files update the same way. The language modules write a file under a temporary name and
then put it in place, so the viewer never sees half a file; on Windows, a save waits (up to 3
seconds) if the viewer is reading the file at that moment.

Next: [Styles](styles-page.md).
