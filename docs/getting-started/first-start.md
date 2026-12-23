# First start

The questions LBD Viewer asks the first time it starts, and what each answer does. It takes two
minutes; every answer can be changed later in ⚙ Settings.

![The first start: Which folders hold your data?](img/first-start.png)

1. **Choose a folder…** opens the system's folder dialog. Then say where the folder is kept, in the same place.
2. Or type a folder's path and press **Add…**.
3. The folders chosen so far, each with where it is kept: click that to change it. **×** takes a folder out of the list.
4. **Next** goes on to the following question; **Back** returns.

It asks only what matters for your data. The first question needs at least one folder, and where
each is kept, before **Next** (a folder given at the start, `lbd-view <folder>`, has that question
open in its row at once); the others start with their first answer chosen. Nothing is saved, and no folder is
read, until **Start** on the last question. Closing the page half-way asks again next time.
After an upgrade, with folders already set, only the last question is asked.

## Your data folders

*Which folders hold your data?* The Library lists the data files in them. Add at least one, for
example the folder of the file you want to look at; more can be added later in the Library
(**+ Add folder** under **Folders**).

## Where each folder is kept

*Where is this folder kept?* is asked for each folder as you add it, here and in the Library. LBD reads your files to list and
search them, and writes labels and saved views into them; how it should do that depends on where the folder is.

![Where is this folder kept? with the three answers](img/first-start-kept.png)

| Answer | What it is | What LBD does |
|---|---|---|
| **Only on this computer** | No other computer gets these files. | Reads every file, so you can search in all of them. |
| **Synced with other computers** | Synology Drive, OneDrive, Dropbox … copy the files to other computers; they are on this disk too. Read [Several computers](several-computers.md) before you sync. | Reads every file. Before it changes many files, it says how much will be sent again. |
| **Online only** | The files are in the cloud; opening one downloads it. | Doesn't open files by itself: search finds only their names until you open one. Other folders are read as usual. |

Not sure? Choose **Synced with other computers**. When Windows or macOS names the program that syncs the folder, that answer is
chosen already, with the reason beside it; not every sync tool can be seen this way. **Add this folder** waits for an answer.
[Settings → Library](../viewer/settings.md#library) changes it later, as does a right-click on the folder in the Library.

## How LBD edits data files

Asked only for a synced folder: how LBD changes a finished data file (its labels, a saved view,
its id).

- **In place**: LBD changes only what changes, inside the file: fast at any size, and a sync tool
  sends only a little. A power cut at that moment can damage the file.
- **Copy and swap**: LBD writes a complete copy and puts it in the file's place, so a power cut
  leaves the old file or the new one, both whole. It needs room for the copy, and a sync tool
  sends the whole file each time.

Settings → Library → **Edit data files** changes it.

## Draw previews of

*Which files should the Library draw a preview of?*

- **Every file (in the background)**: previews show at once, but every file in your folders is
  read for them. Files in a folder kept online only are drawn only when you select them.
- **The selected file and rows near it**.
- **Only when I click Show preview**.

Settings → Library → **Draw previews of** changes it.

## New versions

*Should LBD check online for new versions?* **Yes, check for new versions** or **No, never go
online**. What it sends and when: [Updates](updates.md#updates). Settings → About changes it.

## Next

[Quick start](quickstart.md): write a file, explore it, make a figure (25 minutes).
