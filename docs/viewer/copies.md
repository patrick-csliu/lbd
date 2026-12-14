# Copies and missing files

How the Library recognises one measurement in several files, what it does with copies that
differ and with labels whose file is gone, and what it keeps on this computer.

## Copies and the same measurement

When a file is first saved, LBD gives the measurement a hidden *identity* inside the file (every
language module does it, with no setup). That is how the Library recognises the same measurement
in two places (a backup, a shared folder, a file copied in Explorer), also under another name.

- **Identical copies** show "2 copies" and, on the right, "Also at …" with **Show it**. They
  share their labels and their chosen preview: labelling one labels all of them.
- **Files renamed or moved outside LBD** keep their labels: the Library finds them again by their
  identity (older files without one: by their place on the disk, then by their date).
- **To make a separate measurement on purpose:** right-click → **Duplicate as new measurement**
  (a copy next to it, `name (copy).lbd`, with its own identity; the original is not touched). From
  a program, save under another name (a new identity, with the original's as its parent), or call
  the module's `new_id` (as each language spells it; see [Concepts](../getting-started/concepts.md)).
- **Files written before LBD 2.0** have no identity yet. They get one the next time a language
  module saves them, or right-click → **Give this file an identity…** (several: **Give N files an
  identity…**), which writes it into them after you confirm.

## Copies that differ

⚠ marks two files with the same identity but different contents: usually one was changed after
it was copied (its description edited in a script, a fit saved on another computer), or a program copied the identity by hand.
**⚠ Copies that differ** on the left lists them. The right side lists every copy, one row each
(many copies scroll): its place on one line (a long folder is shortened in the middle; point at it
for the whole path), whether *the measured data is the same*, what else differs (metadata, the saved view, results of a plugin by
their names in the file, such as "Fit of S21 along Frequency: Lorentzian"), **Show it**, and three choices for this file;
until you choose, nothing is changed, merged or shared:

| Choice | What happens |
|---|---|
| **Make this a new measurement** | this file gets its own identity, written into this file only (the other is not touched). Its labels stay, and stop following the other file's. |
| **They are the same measurement** | nothing is written into either file; their labels follow each other again. If one changes again, you are asked again. |
| **Move this one to the Recycle Bin…** | you can get it back from there. The question names what only this copy has. |

## Missing files

Labels whose file can't be found (renamed, moved or deleted outside LBD, with no identity to
follow) are listed under *Missing* on the left. For each: **Point to a file…** gives its labels
to the file you choose (its data is never changed), or **Discard** drops them. **Discard all…**
drops every one, after a question with how many in each folder; the data files keep the labels
written into them. Moved to a folder not in the Library? Add that folder, and its labels follow.

## When files or folders move, go away or come back

LBD never loses a label because a file or folder went away for a while: what it can't see, it
keeps until you say otherwise.

| What happens | What LBD does |
|---|---|
| *You remove a folder from the Library* (it stays on disk) | Its files leave the list. Nothing in it is changed: its labels stay in its label file and in its data files, and come back when you add it again. Nothing is listed as missing. A label renamed meanwhile isn't renamed there. |
| *An open folder can't be found* (deleted, a network or USB drive offline, a paused sync, renamed or moved) | LBD can't tell these apart, so its files stay listed, marked *not reachable*, with their labels; they can't be opened meanwhile. A notice above the list names the folder and since when, with **Check again**, **Choose its new place…** (it was renamed or moved: its files and labels follow, nothing is read again) and **Remove from the Library…**. When it is back, everything is as before. |
| *A folder can't be listed* (no permission, a cloud drive's error) | The same: its files stay listed as they were, and the notice says why. |
| *A subfolder is deleted* | Its files leave the list; their labels went with them (its label file and the data files). Nothing is listed as missing. |
| *A file is deleted outside LBD* | Listed under **Missing files**: its labels are kept until you point them to the file or discard them. |
| *A file is renamed, or moved to another open folder* | Its labels follow it (with an identity by it, else by the file system's id or its creation time). |
| *A file is moved to a folder not in the Library* | Listed under **Missing files**; its labels travel inside the file. Add that folder, and it is followed. |
| *A file is copied into another open folder* | The copy shares its labels: it is the same measurement. |
| *A folder's label file is deleted or damaged* | The labels come back from the data files, and what can't come back is said: an edit of the last seconds, labels not yet written into the file. |
| *A file moved to the Recycle Bin by LBD is restored* | It brings back the labels written into it; its entry left its folder's label file when it was moved. |
| *A file is replaced by another one with the same name* | With an identity (every file LBD writes has one), it is a new measurement: the old labels go to **Missing files**. A file without one takes the old file's labels by its name. |

*Something went wrong, and you want to start again:* **Discard all…** in Missing files drops
the labels of every missing file; **⚙ Settings** → **Library** → **Rebuild the Library…** forgets the
Library's list and reads every folder again. Rebuild touches no file, label, view or setting, but
loses what only the list knew: missing files in folders with no data file left (their labels stay
in the label file), files without an identity renamed or moved but not seen yet, and, until it is
back, the files of a folder that can't be reached. Reading everything again takes a while.

## What is kept, and where

- *The list* comes from an index on this computer (`library.sqlite`, in LBD's local data folder:
  [Where things are stored](settings.md#where-things-are-stored)). It holds only what is in the
  files, so deleting it is safe: the files are read again.
- *The automatic previews* are a cache beside it (`previews.sqlite`), safe to delete the same
  way. Pictures chosen in Explore are kept with the remembered Explore views (`catalog.sqlite`).
- *Into a data file* the Library writes only its [labels](labels.md#labels-in-the-file) and what
  you ask for (an identity, a new measurement, a saved view).

Next: [Explore](explore.md).
