# Previews

The Library shows a picture of each file's data: this page says what it shows, how to choose it,
and which files are read for it.

## What a preview shows

The selected file shows **one panel**: of the data its saved view plots (**Save view** on the
Figure page, `lbd.set_plot` in a script), as Explore first shows it; otherwise of its first value
that isn't a single number, as curves over one swept axis or a heat map over two. A file of single
numbers only has no picture, and says so.

A preview is *the data only*: no title, notes or calls of the saved view, no axes, numbers,
colour bar or legend (those are in the file's details next to it). It is drawn as Explore draws,
with Explore's own look (never a preset or the file's style), sharp enough for high-density
screens. So every preview looks alike, and changing a preset never makes them out of date. Step
through the list with ↑ ↓ and the pictures follow at once: the files near the selection are drawn
ahead.

## The picture view

![The picture view](img/library-pictures.png)

**Pictures** (above the list at the right, next to **List**, on the line that says how many files) shows the files as a grid of pictures, with their
name, date and state (*measuring…*, *stopped*). **Name** and **Date** beside it sort them, one
order with the list; **⋯** chooses what each picture shows (the title or file name, and any of the
fields). Clicks, selecting several, right-click and the keys work as in the list. The selected
file on the right then leaves out its preview. Point at "No preview" on a card to see why.

## A preview stays

One line under the picture says where it comes from: **Drawn 20 Nov 16:00 · Update**, or **Chosen
in Explore 20 Nov · Reset**. Point at it or its **ⓘ** for the full date.

Once a file has a picture, it keeps it when the file changes (data added, a plot saved later);
the line then says *file changed since*. It changes only when you ask:

- **Update** on that line, or right-click → **Update preview** (several selected files: **Update
  N previews**), draws it again from the file as it is now, so it picks up a plot saved since. It
  replaces a picture chosen in Explore too, without asking.
- **Reset** on a chosen picture goes back to an automatic one.

A file that couldn't be drawn is tried again when it changes.

## Choose a file's picture

Open the file in Explore, show what you want (panels, zoom, operations), then **⋯ → Use as Library
picture** at the top. The Library then shows that picture, "Chosen in Explore …", however you
change Explore afterwards. It is the only way to a picture of several panels; each gets a thin
frame, with a gap between them. Only the picture is kept, so if the file changes later it says
*file changed since*: choose again to update it. Identical [copies](copies.md) of a measurement
share a chosen picture.

## Which previews are drawn

[**Draw previews of**](settings.md#library) sets which pictures are drawn without being asked:

| Choice | What happens |
|---|---|
| **Every file (in the background)** (default) | every file's picture is drawn once, after the list is read (the line above the list counts them); then every preview shows at once |
| **The selected file and rows near it** | only what you look at, and the files near it |
| **Only when I click Show preview** | no file is read for a picture by itself; the right side has **Show preview** |

*Every file* reads every file in full, so it needs **Read each file's details** on; while that is
off, the files near the selection are drawn instead. Drawing runs in the background at low
priority, on one processor core, so Explore and the rest of the computer stay quick. The pictures
are kept on this computer (about 20–40 kB each); **Picture cache → Empty** removes them.

## Reading each file's details (cloud storage)

To list dates, sweep sizes and values, and to search inside files, the viewer opens each data
file once and reads its header (not its data); after that only files that changed are read again.

In a folder kept in cloud storage with files only in the cloud (Synology Drive on-demand sync,
OneDrive Files On-Demand, Dropbox online-only …), opening a file downloads all of it. Say
that such a folder is kept [**Online only**](../getting-started/first-start.md#where-each-folder-is-kept). For its files the list then shows only
what the disk tells (file name, size, file dates), search looks at names only, and a file's
details and picture are read when you select it. Other folders are read as usual.
[**Read each file's details**](settings.md#library) off does the same for every folder. Which sync
tools are safe for LBD's files: [Several computers](../getting-started/several-computers.md).

Next: [Copies and missing files](copies.md).
