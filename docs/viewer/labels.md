# Labels

Labels mark files so you find them again: a star, a project, users, tags and a comment. This page
says how to set them, find by them and manage them, and where they are kept.

| Label | Per file | Example |
|---|---|---|
| **★ Star** | yes or no | the good measurements |
| **Project** | one | `Project A/Sample 3` |
| **Users** | any number | `Lab A/Team 1/Alex` (group / sub-group / name) |
| **Tags** | any number | `calibration`, `fit/ok` |
| **Comment** | text | "noisy above 5 GHz; redo with more averages" |

Projects, users and tags can be *nested* with `/`: choosing `Project A` in the filter also shows
everything under `Project A/…`. The file's description (written by the program that measured it)
is shown above, unchanged: the comment is for notes added later.

## Set a label: star, project, users, tags

For the selected file in the [Library](library.md#the-selected-file) (or Explore's **Labels**
tab):

- **☆** in front of its title stars it.
- The rows **Project**, **Users** and **Tags** beside its preview show each label as a pill with
  its **×** (a nested label reads `quality › redo`; a long one is shortened in the middle, whole
  when you point at it).
- **Set** / **+ Add** opens a box with the labels used most first (for users, this computer's
  login name). A word finds a label anywhere; a path shows the next level only (`Lab A/` lists
  Lab A's teams), at most 8 at a time, and **Tab** goes into the group shown. **Enter** takes it,
  or makes a new label with the path typed.
- **Comment** is saved when you leave the box (or Ctrl+Enter).

*Several files at once:* select them (Ctrl+click, Shift+click, Ctrl+A), then label them on the
right, under **Labels of 5 files**, or with the right-click menu (**Add tag…**, **Set project…**,
**Add user…**, **Star**). **Space** stars or unstars them. Files dragged from the list onto a
label get it (onto a project: it becomes their project), after a question.

A change made under **Labels of 5 files** goes to every selected file: a tag or user you add is
given to each, × takes it off each, **Set** gives each the project, and a comment you type
replaces each file's comment. Labels you don't touch stay as each file has them. Where the files
differ, a short note says so (the heading's ⓘ and each note's ⓘ say the rest, when pointed at or
reached with Tab):

- a tag or user only some of them have: *f · 1 of 5* on its chip (× removes it from the files that
  have it; **+ Add** gives a tag to all 5);
- projects that differ: *3 different*, then **Set** (gives all 5 one project);
- the star: *2 of 5* beside **☆ Star**;
- comments that differ: *3 different comments · typing replaces all* under the box, staying while
  you type; what you type replaces every file's comment when you leave the box.

## Find files by their labels

The boxes on the left, under **Labels** (**Project**, **Users**, **Tags**, **★ Starred only**),
filter the list. Several choices in one box (Ctrl+click or Shift+click, see [Choose several](library.md#choose-several)) show files with any of them; choices in different
boxes must all match. Each choice is written into the search (`tag:"paper","draft"`): see
[Filters write into the search](library.md#filters-write-into-the-search). The search also finds
labels and comments.

*Many labels:* each heading (Project · 12, Users · 300 …) says how many there are, stays at the
top while its labels scroll, and folds away with a click (this browser remembers it). A level
shows its 12 most used labels, then **Show N more…**; with more than 15 labels, **Find a
label…** narrows all three lists. A label no file has yet is in italic, with 0.

## Rename or remove a label everywhere

Under **Labels** on the left, **Project**, **Users** and **Tags** are always there:

- **+ New** makes a label before any file has it (a new project before its first measurement).
  Type its whole path; the suggestions show what is there, one level at a time. It is kept in the
  label file of a folder (you choose which when there are several) until you remove it.
- Right-click a label: **New … under it…**, **Rename…**, **Move into…** (type the group, or
  leave it empty for the top level), **Remove from all files…**. Every file with it follows, with
  the labels inside it; LBD first says how many files it changes, and asks.
- *Drag and drop:* a label onto another moves it inside it; onto its heading (Project, Users,
  Tags), to the top level. Each asks first.

## Labels in the file

Labels are kept in two places:

- *At once,* in a small file in each folder, `.lbd-library.json`, next to the data files. It
  travels with the folder (copied, synced, backed up). Its format:
  [The Library's label file](../developers/library-sidecar.md).
- *About 2 s later,* in the data file itself (its `/labels`; the data is never touched), so a
  file keeps its labels wherever it goes. See [Concepts](../getting-started/concepts.md).

The write into the data file can take longer: several edits in a row become one write; a file
being measured gets its labels when it is finished; a file that can't be changed now (read-only,
open in another program, a cloud file not downloaded) is tried again about every 30 s; labels set
on another computer are written there; and labels from before LBD wrote them into files are
caught up a few files at a time. A file that couldn't be written says so when you select it:
*Labels not yet in the data file: …*, with the reason. The labels are safe in the label file
meanwhile.

The data file's modification time changes then, and a sync tool uploads it again. How the file
is written is the setting [**Edit data files**](settings.md#library) (in place, or copy and
swap). With copy and swap, a change another program makes to the file meanwhile is never lost:
the edit is made again on the new version, and if the file changes yet again, nothing is
written and the viewer says so. Either way the changed file is on the disk before the viewer goes
on. A file HDF5 still marks as open for writing isn't edited: the viewer names **Repair**.

Identical [copies](copies.md) of a measurement share their labels.

## Two computers, and conflict copies

Two computers can label the same synced folder (Synology Drive, OneDrive, Dropbox …): changes
are merged label by label, and nothing is lost. If both changed it while apart, the sync tool
keeps a "conflict" copy of the label file. The Library shows both computers' labels at once; at
the next label change in that folder, LBD writes the merge into the label file, moves the copy
to the Recycle Bin, and tells you. Which sync tools are safe: [Several
computers](../getting-started/several-computers.md).

Next: [Previews](previews.md).
