"""What a user does and sees in a viewer page, for the browser tests: find a file's row or tab,
open a file, pick a menu entry, switch to a page, double-click a file in Explorer / Finder."""

import re
import time

import httpx
from playwright.sync_api import Page, expect

#: The computed `cursor` of LBD's own pointer over a plot (`--plot-pointer` in styles.css).
LBDS_CROSS = re.compile(r'^url\("data:image/svg\+xml,.*"\) 12 12, crosshair$')


def exactly(name: str) -> re.Pattern:
    return re.compile(rf"^{re.escape(name)}$")


def as_another_program(action, seconds: float = 20.0):
    """Delete or write a data file as another program would, once the viewer has let go of it.

    On Windows a file can't be deleted or written while any program has it open, and the viewer
    opens a new or changed file by itself a moment later: the Library reads its details, a
    preview is drawn, labels are written into it. On a busy computer that moment comes later, so
    a plain delete could meet it (a test that failed under load, plan 20, 20.10). `lbd`'s own
    `save` waits the same way. Tries again until the file is free, then the error."""
    deadline = time.monotonic() + seconds
    while True:
        try:
            return action()
        except PermissionError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.1)


def settles(page: Page, check, timeout_ms: int = 10_000):
    """Run `check` (a function that asserts something about the page, e.g. a size or a place) until
    it holds, and return what it returns: what a page shows after a click, a key or a resize comes a
    frame or more later, later still on a busy computer, so a size read right away can be the old
    one. Fails with the last assertion when it never holds within `timeout_ms`."""
    deadline = time.monotonic() + timeout_ms / 1000
    while True:
        try:
            return check()
        except AssertionError:
            if time.monotonic() > deadline:
                raise
            page.wait_for_timeout(50)


def row(page: Page, name: str):
    """The Folders panel row of a file."""
    return page.get_by_role("treeitem").filter(has=page.locator(".row-label", has_text=exactly(name)))


def tab(page: Page, name: str):
    """The tab of a file: in the workspace shown, by its file name (a tab shows the file's title by
    default, 28.27); in any workspace, by the end of its text (which may start with a lock sign
    while it is being moved)."""
    by_text = page.locator(".tab").filter(has=page.locator(".tab-label", has_text=re.compile(rf"{re.escape(name)}$")))
    return page.locator(f'main:not([hidden]) .tab[data-file="{name}"]').or_(by_text)


def tab_names(page: Page) -> list:
    """The file names of the open tabs, in their order (whatever the tabs show: 28.27), read at
    one moment (tabs come and go while a test looks)."""
    return page.locator(".tab").evaluate_all("tabs => tabs.map(t => t.dataset.file)")


def open_file(page: Page, name: str):
    """Open a file as a figure: in the Figure workspace, double-click its row."""
    page.get_by_role("tab", name="Figure", exact=True).click()
    row(page, name).dblclick()
    expect(tab(page, name)).to_be_visible()


def plot_type(page: Page):
    """The Plot type choice of the tab on show."""
    return page.locator(".tab-body:not([hidden])").get_by_label("Plot type")


def save_view(page: Page, path) -> dict:
    """Press Save view, wait until the viewer answered that it is saved, and return the file's saved
    view. (A fixed wait read the file too early on a busy computer: a save waits for whoever has
    the file open.)"""
    with page.expect_response(lambda r: r.url.endswith("/api/file/plot") and r.request.method == "PUT") as answer:
        page.get_by_role("group", name="View").get_by_role("button", name="Save view").click()
    assert answer.value.ok, answer.value.text()
    return as_another_program(lambda: _plot_of(path))


def _plot_of(path) -> dict:
    import lbd

    try:
        return lbd.load(path).plot
    except PermissionError:
        raise
    except OSError as e:                           # Windows: held by the viewer for a moment (a preview, the Library)
        raise PermissionError(str(e)) from e


def toast(page: Page, text: str):
    return page.locator(".toast", has_text=text)


def menu(page: Page, label):
    return page.locator(".context-menu").get_by_role("menuitem", name=label)


def use(page: Page):
    """Switch to this browser tab. Headless Chromium doesn't fire the window's focus event on
    bring_to_front, so it is fired here, as a real browser does when the user switches tabs."""
    page.bring_to_front()
    page.evaluate("window.dispatchEvent(new Event('focus'))")


def deliver(viewer, *names) -> dict:
    """What a double-click in Explorer / Finder does: `lbd-view <file>` hands it to the viewer."""
    r = httpx.post(f"http://127.0.0.1:{viewer.port}/api/deliver", headers={"X-LBD-Token": viewer.state.token},
                   json={"files": [viewer.path(n) for n in names], "dirs": []}, timeout=15)
    r.raise_for_status()
    return r.json()


def open_settings(page: Page, section: str):
    """⚙ (top right) → the Settings dialog, on `section` (General, Library, Files sidebar, Memory,
    Measurements). Returns the dialog."""
    page.locator("button[aria-label=Settings]").click()                # ⚙ (not the Library notice's Settings)
    dialog = page.get_by_role("dialog", name="Settings")
    dialog.get_by_role("tab", name=re.compile(rf"^{re.escape(section)}")).click()
    return dialog


def plugin_page(page: Page, name: str):
    """Settings → the Plugins group → the plugin `name`: its own page (plan 35 §4), opening the
    Settings dialog first if it isn't open. Returns the page's group (its information, buttons,
    settings and automations)."""
    dialog = page.get_by_role("dialog", name="Settings")
    if not dialog.is_visible():
        page.locator("button[aria-label=Settings]").click()
    dialog.get_by_role("tablist", name="Plugins").get_by_role("tab", name=name, exact=True).click()
    return dialog.get_by_role("tabpanel", name=name).get_by_role("group", name=name)


def type_json(where, text):
    """Replace the text of a JSON box (CodeMirror, JsonEditor.tsx) by `text`: select all, then
    insert. (`fill` sometimes inserts at the cursor the editor just moved to a marked problem.)"""
    box = where if "cm-content" in (where.get_attribute("class") or "") else where.locator(".cm-content")
    box.click()
    box.press("ControlOrMeta+a")                   # ⌘A on macOS
    box.page.keyboard.insert_text(text)


def open_inspector(where):
    """The Inspector open: under several panels it starts folded, so that the plots keep their room."""
    show = where.get_by_role("button", name="Show the Inspector")
    if show.count():
        show.click()
    expect(where.get_by_role("button", name="Hide the Inspector")).to_be_visible()


def section(where, name: str):
    """A folding section of the Figure page (Data, Axes, Curves, Annotations, Style), opened."""
    d = where.locator("details.fold-card").filter(has=where.page.locator("summary", has_text=re.compile(rf"^{name}"))).first
    if d.get_attribute("open") is None:
        d.locator(":scope > summary .fold-title").click()
    expect(d.locator(".fold-body")).to_be_visible()
    return d


def open_in_figure(page, where=None, choose=()):
    """Open in Figure from Explore: the button (in `where`, else the Explore page), then the dialog
    (20.2 point 9), ticking `choose` (e.g. "3D angle"). Returns the dialog's text."""
    (where or page.locator("main:not([hidden])")).get_by_role("button", name="Open in Figure").first.click()
    dialog = page.get_by_role("dialog", name=re.compile("in the Figure page"))
    expect(dialog).to_be_visible()
    text = dialog.inner_text()
    for label in choose:
        dialog.get_by_role("checkbox", name=re.compile(re.escape(label))).check()
    dialog.get_by_role("button", name="Open in Figure").click()
    expect(page.get_by_role("tab", name="Figure", exact=True)).to_have_attribute("aria-selected", "true")
    return text


def app_menu(page: Page, *submenus: str):
    """Open ☰ and in it the submenus named, in turn (plan 35 §1: "Tools", "LBD Demo"); the box
    open last, whose entries a test then clicks."""
    page.get_by_role("button", name="App menu").click()
    box = page.get_by_role("menu", name="App menu")
    for name in submenus:
        box.get_by_role("menuitem", name=name, exact=True).click()
        box = page.get_by_role("menu", name=name, exact=True)
    return box
