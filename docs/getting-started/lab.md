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

Use the same LBD version on every computer that changes the same files: an older version can
drop what it doesn't know when it saves a file. Update all computers together, and the language
modules with the viewer ([Updates and older versions](updates.md)). With **Check for new
versions online** on, each viewer says when a new version is out.

## Shared data

Keep the data on a NAS or in a synced folder, and let each person add that folder in the Library
(**+ Add folder** under **Folders**). Labels are kept in each folder and in the data files, so
everyone sees the same stars, projects, users and tags. Measure into a folder on the measuring
computer, not over a network share. What is safe and what to watch out for:
[Several computers](several-computers.md).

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
