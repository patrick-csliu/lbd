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
it was copied (its description edited in a script), or a program copied the identity by hand.
**⚠ Copies that differ** on the left lists them. The right side lists every copy, one row each
(many copies scroll): its place on one line (a long folder is shortened in the middle; point at it
for the whole path), what differs from this file, **Show it**, and three choices for this file;
until you choose, nothing is changed, merged or shared:

| Choice | What happens |
|---|---|
| **Make this a new measurement** | this file gets its own identity, written into this file only (the other is not touched). Its labels stay, and stop following the other file's. |
| **They are the same measurement** | nothing is written into either file; their labels follow each other again. If one changes again, you are asked again. |
| **Move this one to the Recycle Bin…** | you can get it back from there. |

## Missing files

Labels whose file can't be found (renamed, moved or deleted outside LBD, with no identity to
follow) are listed under *Missing* on the left. For each: **Point to a file…** gives its labels
to the file you choose (its data is never changed), or **Discard** drops them.

## What is kept, and where

- *The list* comes from an index on this computer (`library.sqlite`, in LBD's local data folder:
  [Where things are stored](settings.md#where-things-are-stored)). It holds only what is in the
  files, so deleting it is safe: the files are read again.
- *The automatic previews* are a cache beside it (`previews.sqlite`), safe to delete the same
  way. Pictures chosen in Explore are kept with the remembered Explore views (`catalog.sqlite`).
- *Into a data file* the Library writes only its [labels](labels.md#labels-in-the-file) and what
  you ask for (an identity, a new measurement, a saved view).

Next: [Explore](explore.md).
