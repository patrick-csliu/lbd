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
  plugin folder is deleted from it, with the packages it installed there and its log. **Its
  settings**: *Keep them* (adding the plugin again brings them back) or *Remove them too*. A
  plugin given with `--plugin-dev` or installed in LBD's Python is removed where it came from
  instead.
- When a plugin was turned off because its files changed since you turned it on, the card lists
  the files; turn it on again to use it as it is now.

The ☰ menu's **Plugins** group also turns each plugin on or off, and **Tools** has one submenu per
plugin that is on, with its commands.

## Adding a plugin

**Add a plugin…** (Settings → Plugins, or ☰ → Plugins) adds a plugin from what its author gives
you:

- a plugin file: a `.whl` file (a Python wheel), or a `.lbdplugin` file (a plugin bundle,
  which can also hold the packages the plugin needs, and even several plugins);
- a folder: a plugin's project folder (the folder with its `pyproject.toml`, for a plugin
  you are writing), or a folder holding a plugin's `.whl` files.

**Choose file…** or **Choose folder…**, or paste its path and **Read it**. Before anything is
added, the dialog lists for each plugin what it adds, what it declares and the packages it
installs: each with its version and size, and whether it comes in the plugin's file or is
downloaded when you add it. Nothing of the plugin runs. **Add** adds it; **Cancel** adds and
installs nothing.

- A plugin is off until you turn it on in its card.
- Its packages go into its own folder only, in LBD's plugin folder. LBD's own packages are
  never replaced: a plugin that needs another version of one (for example another numpy) isn't
  added, and the dialog says which package and which versions. A plugin made for another Python
  or system is refused with the reason too.
- A file holding several plugins (a pack) adds each of them on its own: each has its own card
  and is turned on on its own. One that can't be added says why; the others are added.
- Updates come only from you: LBD never updates a plugin by itself. Adding a newer version of
  a plugin replaces the older one (the dialog says *Updates … to …*): its settings are kept, and
  it is off until you turn it on again. The older version stays until the newer one is in place,
  so a newer version that can't be used leaves the older one working. The same or an older
  version is refused; to go back to an older one, remove the plugin first.
- A project folder inside one of your data folders is never added: data can't bring code with
  it. A plugin file can be added from anywhere: it is copied into LBD's plugin folder.

A plugin is a program: it runs with your rights on this computer, and LBD can't fence it
in. What LBD does: a plugin stays off until you turn it on, runs in its own process, is turned
off when its files change, and shows what it declares before you add it. Add a plugin only if
you trust where it comes from.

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

## What a plugin can and can't do

- It runs in a process of its own, never inside LBD's server or LBD's own drawing, so a plugin
  that crashes doesn't take LBD with it.
- It can't change your measured data: it can't open a data file or anything in your data
  folders for writing, nor delete, move or overwrite them.
- It can read the files LBD gives it. Reading other files or using the internet is declared in
  its manifest (**What it declares**); internet use it didn't declare is written in its log.
- It shows nothing of its own design: LBD draws its parts, so they look like LBD's.
