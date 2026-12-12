# The side bars

The **work pages**, Library, Explore and Figure, have a narrow bar of icons at the left edge of the
window: the *left bar*. Each icon opens a *view* beside or over the page; a click on the open
view's icon closes it again. Styles and Language modules are settings pages and have no bar.

- On **Explore** and **Figure** the left bar holds **Files**: its icon opens and closes the
  [Files sidebar](files-sidebar.md). Switching to Explore or Figure with no file open there opens
  Files, so you can choose one.
- On the **Library** the left bar shows only when a plugin has a view for it. Without plugins
  the Library has no bar.
- [Plugins](../developers/plugins/index.md) can add views of their own, below a line. Each one
  is on the pages its plugin names, and starts closed until you open it. One view is open at a
  time: a plugin's view takes the place of Files, and the Files icon brings Files back.
- A plugin can also have views in a *right bar*, at the right edge of the window. It shows only
  when a plugin has a view for the page. A view there always lies over the page. On Explore and
  Figure, the Inspector then sits just inside the right bar's icons.

The tooltip of each icon names its view and, for a plugin's view, the plugin.

## Beside the page or over it

A view opens either *beside the page* (the page makes room for it) or *over the page* (the page
keeps its place under it, dimmed). Each view says which it prefers. In a window narrower than
1280 pixels every view lies over the page.

In a wider window, the pin button in a view's header switches it: pressed, the view is beside
the page; not pressed, it lies over the page. LBD remembers this for each view in this browser.

**Files** prefers to be beside the page, as it always was. To have it over the page in a wide
window too, choose *Over the page* in [Settings → Display → Files view](settings.md#side-bars-files-view),
or use the pin in its header, which changes that setting.

A view over the page closes when you click the page beside it, or press Esc.

## A plugin's own pages

A plugin can add a page of its own to the top bar, behind a thin line after LBD's pages: a work
page after Figure, a settings-like page after Styles and Language modules (where the bar has no room for them, in
the **⋯** menu); it is also in ☰ → Tools. A work page has the left bar too; when it works
with files, its bar holds **Files**, listing the kinds of file the page uses, and it has a row of
file tabs. Those tabs work as Figure's: a click shows a file in a preview tab, a double-click keeps
it open, and a tab's right-click menu closes it or moves it to another browser tab. A file is open
in one browser tab at a time. Right-click a file anywhere (**Open in …**) to open it on such a page.
