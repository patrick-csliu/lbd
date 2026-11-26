# LBD for a lab

Setting LBD up for a group of people: who installs what, one version for everyone, shared data
and shared styles. Each part links the page with the details.

## Several users: install for each person

LBD Viewer installs for one user, without administrator rights; there is no install for all
users. On a computer several people use, each installs it for themselves ([Install](install.md));
on a Mac, the app in Applications serves everyone, and each person has their own settings. Each
person installs the [language module](language-modules.md) into every environment their programs
use.

## One version everywhere

Update all computers together, the language modules with the viewer: why, and how, is in
[Versions](updates.md#versions). With **Check for new versions online** on, each viewer says
when a new version is out.

## Shared data: a NAS, a network drive or a synced folder

1. Keep the data in one place: a folder on a NAS or network drive (`\\server\share`, a mapped
   drive), or a folder a sync tool copies to every computer.
2. Each person adds that folder in their Library (**+ Add folder** under **Folders**). Labels are
   kept in each folder and in the data files, so everyone sees the same stars, projects, users and
   tags.
3. Measure into a folder on the measuring computer, and copy the finished file to the shared
   folder. Writing while measuring over a network isn't tested, and a dropped connection can damage
   the file.
4. On a network drive, the Library looks through the folder every 60 seconds, so another
   computer's new files appear within a minute; while the drive can't be reached its files stay
   listed ([Library](../viewer/library.md)).
5. On a network drive there is only one copy of each file: when two people change the same file
   (a saved view, labels at the same moment), the last save wins. **Move to Recycle Bin** there may
   delete the file for good, so LBD asks first.
6. With a synced folder instead, use a sync tool that keeps both copies of a file two computers
   changed (Synology Drive, OneDrive, Dropbox, Syncthing).

The details, and what else to watch out for: [Several computers](several-computers.md).

## Shared styles

A preset lives on one person's computer. To give the group one look, one person keeps the group's
style as a style file (`.lbd.json`, **Export .lbd.json** on the Styles page) in a shared folder,
and everyone adds it with **Import…** ([Style files and export](../styles/files-and-export.md)).
Keep a paper's style file next to its data. A file with a saved view carries its complete style,
so it draws the same figure for everyone.

## Where settings live

Each person's settings and presets are in `%APPDATA%\lbd` on Windows, `~/.config/lbd` on Linux
and `~/Library/Application Support/lbd` on macOS; LBD's database (the Library's index, previews,
remembered Explore views) is in `%LOCALAPPDATA%\lbd` on Windows and `~/.local/share/lbd` on
Linux ([Settings](../viewer/settings.md)). Never put these folders into a synced folder: a
database copied while in use gets damaged.
