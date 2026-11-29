# First start

The questions LBD Viewer asks the first time it starts, and what each answer does. It takes two
minutes; every answer can be changed later in ⚙ Settings.

![The first start: Which folders hold your data?](img/first-start.png)

1. **Add a folder…** opens the system's folder dialog.
2. Or type a folder's path and press **Add**.
3. The folders chosen so far; **×** takes one out of the list.
4. **Next** goes on to the following question; **Back** returns.

It asks only what matters for your data. The first question needs at least one folder before
**Next**; the others start with their first answer chosen. Nothing is saved, and no folder is
read, until **Start** on the last question. Closing the page half-way asks again next time.
After an upgrade, with folders already set, only the last question is asked.

## Your data folders

*Which folders hold your data?* The Library lists the data files in them. Add at least one, for
example the folder of the file you want to look at; more can be added later in the Library
(**+ Add folder** under **Folders**).

## Where each folder is kept

*Where is each folder kept?* For each folder:

- **On this computer only**: not copied to other computers by a sync tool.
- **Synced with other computers**: a sync tool (Synology Drive, OneDrive, Dropbox, …) keeps a
  copy here and on other computers. Read [Several computers](several-computers.md) before you
  sync.
- **In the cloud, files kept online only**: a file is downloaded when it is opened. LBD then
  doesn't read the details of any file, in every folder (one setting for all folders; reading
  them would download every file); the Library lists names, sizes and dates. Settings → Library →
  **Read each file's details** changes it.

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
  read for them. Not offered while a folder is kept online only.
- **The selected file and rows near it**.
- **Only when I click Show preview**.

Settings → Library → **Draw previews of** changes it.

## New versions

*Should LBD check online for new versions?* **Yes, check for new versions** or **No, never go
online**. What it sends and when: [Updates](updates.md#updates). Settings → About changes it.

## Next

[Quick start](quickstart.md): write a file, explore it, make a figure (25 minutes).
