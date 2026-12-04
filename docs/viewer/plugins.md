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

## Columns from plugins

A plugin may offer columns for the Library's list, made from what the Library knows of each file
(its title, date, metadata, axes and values; nothing is read from the file for them). Right-click
the column titles: they are listed under **From plugins**, each with the plugin's name; tick one
to show it after LBD's own columns. It sorts, can be moved among the other plugin columns and made
wider like any column, and the search finds by it (`plugins.<plugin-id>.<column>:`, see
[Searching the Library](search.md#columns-from-plugins)).

- Its values are made in the background while it is shown, and made again only when a file
  changes or the plugin is updated.
- A cell with ⚠ is a file the plugin couldn't give a value for; its tooltip says why, and the
  plugin's log in the Output panel has more.
- When the plugin is off or removed, its columns aren't shown and the Library says so once; they
  come back when the plugin is on again.

## Results and metadata from plugins

A plugin's file action may offer to keep its results in the file, or propose changes to the
file's metadata. LBD asks first, and writes nothing unless you confirm:

- **Results:** the dialog names the plugin, the file and what will be kept; **Keep** writes them
  into the file's part for that plugin (replacing its earlier results there). The file's details
  list them under **Plugins' results**, with **Remove**.
- **Metadata:** each key is shown with its value now and the proposed one, each with a tick box;
  **Write ticked** writes only the ticked ones.

Your data, labels and saved views are never changed, and a file being measured is never written.
If the file changed after the plugin looked at it, nothing is written and LBD says so: run the
action again. The plugin's log in the Output panel records what was written.

## What a plugin can and can't do

- It runs in a process of its own, never inside LBD's server or LBD's own drawing, so a plugin
  that crashes doesn't take LBD with it.
- It can't change your measured data: it can't open a data file or anything in your data
  folders for writing, nor delete, move or overwrite them.
- It can read the files LBD gives it. Reading other files or using the internet is declared in
  its manifest (**What it declares**); internet use it didn't declare is written in its log.
- It shows nothing of its own design: LBD draws its parts, so they look like LBD's.
