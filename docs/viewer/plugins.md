# Plugins

A plugin adds to LBD Viewer: a command, a list beside the page, a tab in the file panel, an item
in the status bar, and so on. LBD draws every part of a plugin in its own look, in fixed places,
after LBD's own items; the plugin only says what goes there. With no plugin on, every page looks as
it does without plugins.

A plugin is a program: it runs with your rights on this computer. Add plugins only from people
you trust. Writing one: [Plugins for developers](../developers/plugins/index.md).

## Settings → Plugins

⚙ Settings → **Plugins** (also ☰ → Plugins → **Manage plugins…**) has one card per plugin:

- **On**: turns the plugin on or off. Off, all its parts leave every page at once, in every
  browser tab, and its process ends. A plugin you add is off until you turn it on.
- Its name, id and version (*development* for a plugin given with `lbd-view --plugin-dev`), and
  where it comes from: a project folder, LBD's plugin folder or LBD's Python.
- **What it adds**: each part and where it shows (the ☰ menu's **Tools**, a side bar, the Library,
  a file's right-click menu, the file panel, the status bar…).
- **What it declares**: whether it uses the internet, reads files besides those LBD gives it, and
  asks LBD to save results into data files. These are the author's statements; LBD checks some of
  them, not all.
- **Its settings**, when it has some: a form like LBD's own. A value you set is marked; emptied,
  the setting goes back to the plugin's default. The plugin gets the new value at its next call.
- **Check** reads the plugin again from disk and says whether this LBD and its Python can use it,
  or what is wrong.
- **Report…** shows a text for the plugin's author: its version and where it comes from, LBD's
  version, your system and the last lines of its log. Nothing is sent: copy it into your report.
- **Remove…** asks first. A project folder is only forgotten (the folder stays); a plugin in LBD's
  plugin folder is deleted from it. Its settings are kept. A plugin given with `--plugin-dev` or
  installed in LBD's Python is removed where it came from instead.
- When a plugin was turned off because its files changed since you turned it on, the card lists
  the files; turn it on again to use it as it is now.

The ☰ menu's **Plugins** group also turns each plugin on or off, and **Tools** has one submenu per
plugin that is on, with its commands.

## Adding a plugin

**Add a plugin…** (Settings → Plugins, or ☰ → Plugins) asks for the plugin's project folder, the
folder with its `pyproject.toml`: **Browse…**, or paste its path and **Read it**. Before anything
is added, the dialog lists what each plugin in the folder adds and declares, read from its
manifest; nothing of it runs. **Add** adds it, off. Turn it on in its card when you are ready.

A folder inside one of your data folders is never added: data can't bring code with it. A plugin
packed as a single file can't be added by this version yet.

## When a plugin stops working

When a plugin's process ends unexpectedly or a call takes far too long, every open browser tab
asks: *(the plugin) stopped working*. **Keep it on** (it starts again at its next use), or
**Turn it off**. **Don't ask again for this plugin** stops the question for that plugin; its card
still counts how often it stopped, and **Ask again** turns the question back on. Answered in one
browser tab, the question leaves the others. **Show in Output** opens the plugin's log in the
[Output panel](output.md#a-plugins-view).

Any failure of a plugin is said as the plugin's, with its name, never as a bug in LBD, and has
**Show in Output** for that call's lines.

## Start without plugins

**Start without plugins…** (Settings → Plugins, or ☰ → Plugins) turns every plugin off until LBD is
started again, as `lbd-view --no-plugins` does: their parts leave every page and their processes
end, while your open files stay open. Which plugins are on is kept, so the next start brings
them back. Use it to see whether a problem comes from a plugin.

<!-- lane p30-3e -->
## Long work, exports, automation and a plugin's own page

- *Long work:* a plugin's command or action that runs long is listed in the status bar's
  **Jobs**, with its progress and **Stop**. Work on several files lists each file and how it
  ended: done, skipped (with the reason) or failed (with the error). **Stop** keeps the files
  done; the others stay as they were.
- *Export formats:* a plugin's formats are buttons after LBD's own in Figure → **Export**, and
  under **Other formats** in Explore's Save as CSV dialog. You choose where in the system's Save
  dialog. A data file is never replaced by an export, and a failed or stopped export leaves
  nothing behind.
- *Summary files:* an action on several files may make a summary: a new `.lbd` file beside the
  first file, never over another file, with one row per file and, in its metadata, which plugin
  made it and from which files. Its path is said when it is saved.
- *Background automation:* a plugin's automation is off until you turn it on for a folder, on
  the plugin's card under **Background automation** (**Turn on for a folder…**): you choose the
  folder to watch and the folder its results go into. Each new file in the watched folder (not
  its subfolders) is then acted on once, as a job in **Jobs**; a file still being measured or
  copied waits. The files there before are left alone. The file is only read; what the plugin
  makes is saved as new files in the folder you chose. The card shows the last file and how it
  ended; **Turn off** stops it for that folder. The automation runs only while the viewer runs,
  only on this computer.
- *A plugin's own page:* a page a plugin adds in the top bar (or as a floating window, from the
  ☰ menu's **Tools**) shows the plugin's own content, closed off from LBD: it can't read your
  session or other pages, and it can't connect anywhere. It asks LBD for what it needs (running one
  of the plugin's parts, the selected files, a message, the colours).
- *Random numbers:* a part that uses random numbers gets them from a seed LBD records with its
  result, so the same data, settings and seed give the same numbers again.
- *Internet:* a plugin that uses the internet says so under **What it declares**; one that
  connects without declaring it is let through, and each connection is written in its log as a
  warning.
<!-- end p30-3e -->

## What a plugin can and can't do

- It runs in a process of its own, never inside LBD's server or LBD's own drawing, so a plugin
  that crashes doesn't take LBD with it.
- It can't change your measured data: it can't open a data file or anything in your data
  folders for writing, nor delete, move or overwrite them.
- It can read the files LBD gives it. Reading other files or using the internet is declared in
  its manifest (**What it declares**); internet use it didn't declare is written in its log.
- It shows nothing of its own design, except on a page of its own: LBD draws its parts, so they
  look like LBD's.
