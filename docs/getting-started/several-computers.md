# Several computers

LBD reads and changes data on any computer, and many labs keep their data in a folder that a
sync tool (Synology Drive, OneDrive, Dropbox …) copies between computers, or on a network
share. *LBD has no sync of its own*: what happens when two computers change the same file is
decided by the sync tool or the share, not by LBD. This page says what is safe and what to
watch out for. LBD's own rule is never to lose or mix up data because of another computer: when
in doubt, it keeps both and says so. What LBD can't control, the sync tool and the computers'
setup, is in [Before you sync](#before-you-sync). Setting up a whole group: [LBD for a lab](lab.md).

## Before you sync

1. *Use a sync tool that keeps both copies* of a file two computers changed (Synology Drive,
   OneDrive, Dropbox and Syncthing do). A tool that keeps only the newest copy (a mirror script,
   `robocopy /MIR`, a mirror task) can drop another computer's change to a file, with no message.
   LBD writes labels into a data file by itself, about 2 s after a label edit, so a label edit
   on one computer can be the newer copy that wins, and a fit just saved on another is lost. Conflict copies show in the Library as
   "copies" or "copies that differ": keep both until you have looked.
2. *Use the same LBD version on every computer.* An older version can drop what it doesn't
   know when it saves a file: LBD 2.0.0 drops fits saved in the file, without a word.
3. *Set every computer's clock from the network* (Windows, macOS and Linux do by default).
   Labels from two computers are merged by the time they were set: a clock that is ahead makes
   that computer's labels win.
4. *If the Library says the label file couldn't be read and was set aside*, don't delete the
   `.lbd-library.broken-<time>.json` file: it holds the folder's labels, and LBD merges it in once it can be read. LBD waits
   for a label file that a sync tool is still writing, so this is rare.
5. *In a synced folder, every edited data file is uploaded again whole*: a label, Save view,
   Give ids, Update files to the preset, and identical copies too. LBD says how many files and how much before it
   changes many, when the folder is marked as [synced](first-start.md#where-each-folder-is-kept). Files kept online only are
   downloaded first. The other computer then reads the file again.
6. *Measure into a local folder*, not onto a network share or into a synced folder that is
   still uploading. A stopped measurement from another computer is recovered as a copy, never
   removed.
7. *Presets and settings are per computer*: a preset with the same name on two computers can differ. Settings → General →
   **Save to a file…** holds them all, and **Take from a file…** on the other computer lists what changes first. Share one
   preset as a `.lbd.json` file; updating files to a preset (Styles →
   **Files using it…**) shows which files were saved with a different one.

## Safe to sync

- *Finished data files* (`.lbd`). A file is written once. Afterwards it changes when you ask
  for it (Save view, a fit saved in the file, metadata, give ids, rename, recycle) and about 2 s after a label edit, which writes the
  labels into the file too (never its data). Copies of one measurement are recognised by their id.
  If two computers label the same file while the sync is paused, each writes it, and a sync tool
  that keeps both makes a "conflict" copy of the data file. Both copies hold the same measured
  data; their labels, saved views or fits may differ. The Library shows them as copies of one
  measurement, says first whether the measured data is the same, and then what else differs.
- *Labels* (`.lbd-library.json` in each folder: stars, projects, users, tags, comments). Two
  computers can label the same files: their changes are merged item by item, and a sync tool's
  "conflict" copy of the label file is merged in too, as long as the tool keeps both copies
  (point 1 above).
- *Files being measured* (`name.lbd.writing`). Only the measuring computer writes them; the
  others watch. The heartbeat file `name.lbd.live` tells them *Measuring on LAB-PC*, or *No sign
  from LAB-PC since 10:06* when it stopped changing (it probably stopped, or the sync is paused:
  this computer can't tell which). Recover on such a computer makes a copy and leaves the
  original alone, however old the heartbeat looks. See
  [Writing while measuring](writing-while-measuring.md).

## Kept on each computer, on purpose

- *LBD's database*: the Library's index, previews and summaries of large data (all made again
  from the files on each computer), the Explore views LBD remembers and the Library previews you
  chose. Explore views stay on the computer where you made them, like a browser's history; the
  view saved *into the file* (Save view in Figure) is the one every computer sees.
- *Settings and styles.* A style can be shared as a `.lbd.json` file.

Never put LBD's settings or database folder into a synced folder: a database copied by a sync
tool while it is in use gets damaged.

## Watch out

- *Two computers changing the same file* before the sync has passed the first change on (for
  example both save a view of `rabi.lbd` within a minute): the sync tool decides. A tool that
  keeps both gives one a "conflict" name (`rabi_LAPTOP_…_Conflict.lbd`,
  `rabi (conflicted copy).lbd`); both copies hold the same measured data. Keep the one with the
  view you want and recycle the other. A tool that keeps only the newest drops the other change.
- *A network share* (the folder opened over the network, not synced): there is only one file,
  so the last save wins. Measure into a folder on the measuring computer (or a synced one), not
  over a share: writing while measuring there isn't tested, and a dropped connection can damage
  the file. **Move to Recycle Bin** on a network drive may delete the file for good (many shares
  have no Recycle Bin), so LBD Viewer asks first.
