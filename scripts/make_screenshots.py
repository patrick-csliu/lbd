"""Make the screenshots of LBD Viewer in the documentation, with numbered callouts.

    uv run python scripts/make_screenshots.py                 # all shots
    uv run python scripts/make_screenshots.py overview folders # only these

Run it when the viewer's look changed (see docs/developers/releases.md). It starts the viewer from
this checkout with a scratch settings folder and example files, opens it in headless Chromium
(Playwright) in the light theme, and for each shot:

1. puts the viewer in the state to show (a file open, a menu open, ...);
2. draws numbered round markers and dashed outlines over the parts the page describes. They are
   an overlay added to the page for the picture, not part of the viewer;
3. saves a PNG into docs/.../img/.

The plugin shots (`plugin_*`) show where a plugin's parts are, with LBD's test plugin
(tests/plugins/lbd-demo) loaded as with `lbd-view --plugin-dev`: it is on only for them, so every
other shot shows LBD without plugins.

Each page's text has a numbered list matching the markers. The images are committed, so the docs
build without Chromium. tests/scripts/test_screenshots.py checks that every shot is used in the
docs and every image the docs use exists.
"""

from __future__ import annotations

import os
import shutil
import socket
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from typing import Callable, Dict, List, Tuple

REPO = Path(__file__).resolve().parents[1]
SCRATCH = Path(tempfile.mkdtemp(prefix="lbd-screenshots-"))
# Before importing lbd: its presets live in the settings folder.
os.environ["LBD_CONFIG_DIR"] = str(SCRATCH / "config")
os.environ["LBD_RUNTIME_DIR"] = str(SCRATCH / "runtime")

import lbd  # noqa: E402
import numpy as np  # noqa: E402
import uvicorn  # noqa: E402
from playwright.sync_api import Page, sync_playwright  # noqa: E402

from lbd_viewer import server  # noqa: E402
from lbd_viewer.config import Config  # noqa: E402
from lbd_viewer.server import AppState, create_app  # noqa: E402

sys.path.append(str(REPO / "examples"))
from make_examples import ensure_examples  # noqa: E402

VIEWER_IMG = REPO / "docs" / "viewer" / "img"
QUICKSTART_IMG = REPO / "docs" / "getting-started" / "img"
PLUGINS_IMG = REPO / "docs" / "developers" / "plugins" / "img"
DEMO_PLUGIN = REPO / "tests" / "plugins" / "lbd-demo"
PLUGIN_CALL_MS = 40_000          # a plugin's first call starts its process
TOKEN = "screenshots"
SIZE = {"width": 1280, "height": 800}

# A mark: (number, CSS selector, which match (0 = first), where the number sits): "tl" / "tr" the
# top left / right corner, "l" / "r" the middle of the left / right edge, "L" just outside the
# left edge (in the margin, covering nothing), "t" / "b" the middle of the top / bottom edge.
Mark = Tuple[int, str, int, str]

MARK_JS = r"""
(marks) => {
  // a neutral example path instead of the scratch folder's (first: a shorter path can move the page)
  for (const el of document.querySelectorAll(".path, .path-line .path-folder"))
    el.textContent = el.textContent.replace(/^.*[\\/]Lab data/, String.raw`C:\Users\me\Documents\Lab data`);
  document.getElementById("doc-marks")?.remove();
  const layer = document.createElement("div");
  layer.id = "doc-marks";
  layer.style.cssText = "position:fixed;inset:0;pointer-events:none;z-index:2147483000";
  for (const [n, selector, nth, where] of marks) {
    const el = document.querySelectorAll(selector)[nth];
    if (!el) throw new Error(`mark ${n}: nothing matches ${selector} [${nth}]`);
    const r = el.getBoundingClientRect();
    const box = document.createElement("div");
    box.style.cssText = `position:fixed;left:${r.left - 2}px;top:${r.top - 2}px;width:${r.width + 4}px;` +
      `height:${r.height + 4}px;border:2px dashed #e8590c;border-radius:6px;box-sizing:border-box`;
    const dot = document.createElement("div");
    const x = where === "L" ? r.left - 16 : where === "t" || where === "b" ? r.left + r.width / 2
      : where.includes("r") ? r.right : r.left;
    const y = where === "b" ? r.bottom : where === "l" || where === "r" || where === "L" ? r.top + r.height / 2 : r.top;
    dot.textContent = String(n);
    dot.style.cssText = `position:fixed;left:${x - 12}px;top:${y - 12}px;width:24px;height:24px;` +
      "border-radius:50%;background:#e8590c;color:#fff;font:bold 13px/24px system-ui,sans-serif;" +
      "text-align:center;border:2px solid #fff;box-shadow:0 1px 4px rgb(0 0 0/.4);box-sizing:content-box";
    layer.append(box, dot);
  }
  (document.querySelector("dialog[open]") || document.body).append(layer);   // above an open dialog
}
"""


INSTALLED_JS = r"""
([source, installed]) => {
  const forms = [[source, installed], [source.replaceAll("\\", "/"), installed.replaceAll("\\", "/")]];
  const walk = document.createTreeWalker(document.querySelector(".sdk-page"), NodeFilter.SHOW_TEXT);
  for (let n = walk.nextNode(); n; n = walk.nextNode())
    for (const [a, b] of forms) n.textContent = n.textContent.replaceAll(a, b);
  for (const note of document.querySelectorAll(".sdk-page .note"))
    if (note.textContent.includes("source folder")) note.remove();
}
"""


# ---- the example files -------------------------------------------------------------------------


def make_files(folder: Path) -> None:
    """The Quick start's sweep, the repository's example files, and two small cases."""
    folder.mkdir(parents=True)
    # the Quick start's code (docs/getting-started/quickstart.md, Python tab)
    f = np.linspace(6.99e9, 7.01e9, 401)
    v = np.linspace(0, 1.2, 13)
    f0 = 7e9 - 1.5e6 * v ** 2                         # the dip moves down as the voltage rises
    signal = 1 - 0.8 / (1 + 2j * (f[None, :] - f0[:, None]) / 0.6e6)
    d = lbd.Dataset(title="Voltage sweep")
    d.add_axis("voltage", v, unit="V", label="Voltage")
    d.add_axis("freq", f, unit="Hz", label="Frequency")
    d.add_value("signal", signal, axes=["voltage", "freq"])
    d.meta["temperature_K"] = 4.2
    d.save(folder / "sweep.lbd")
    # (one_power.lbd, below, keeps the earlier power sweep's numbers)
    p = np.arange(-60, 1, 5.0)
    s21 = 1 - 0.8 / (1 + 2j * (f[None, :] - (7e9 - 2e6 * 10 ** (p / 20))[:, None]) / 0.6e6)

    ensure_examples(folder / "examples")             # examples/make_examples.py

    # values on two different axes, and a single number
    delay = np.logspace(-7, -3.5, 60)
    freq = np.logspace(0, 5, 300)
    rng = np.random.default_rng(3)
    d = lbd.Dataset(title="T1 and noise")
    d.add_axis("delay", delay, unit="s", label="Delay")
    d.add_axis("f", freq, unit="Hz", label="Frequency")
    d.add_value("P1", np.exp(-delay / 21e-6) + rng.normal(0, 0.01, delay.size), axes="delay", label="P1")
    d.add_value("S_V", 1e-15 * (1 / freq ** 0.92 + 3e-4), axes="f", unit="V²/Hz", label="S_V")
    d.add_value("T1", 21e-6, unit="s", label="T1")
    d.save(folder / "t1_noise.lbd")

    # several recorded values (panels): the Rabi mock file of the viewer's tests
    sys.path.insert(0, str(REPO / "viewer" / "tests"))
    import mock_values

    mock_values.rabi(small=False).save(folder / "rabi_readout.lbd")
    mock_values.density_matrix(small=False).save(folder / "density_matrix.lbd")
    mock_values.single_shot_iq(small=False).save(folder / "single_shot_iq.lbd")
    mock_values.variable_sweep(small=False).save(folder / "variable_sweep.lbd")

    # a library of measurements over two years (the Library's list): the viewer tests' mock library
    import mock_library

    mock_library.write_library(folder / "Lab library", 120)

    # a parameter that wasn't swept: an axis with one point
    d = lbd.Dataset(title="Resonator at one power")
    d.add_axis("power", [-40.0], unit="dBm", label="Power")
    d.add_axis("freq", f, unit="Hz", label="Frequency")
    d.add_value("S21", s21[8:9], axes=["power", "freq"])
    d.save(folder / "one_power.lbd")


# ---- the viewer --------------------------------------------------------------------------------


def start_viewer(data: Path) -> Tuple[str, uvicorn.Server]:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    cfg = Config(SCRATCH / "config")
    cfg.add_root(str(data))
    # the Files sidebar offers every list; most shots open files from its folder tree (see main)
    cfg.set_library({"sidebar_scopes": ["library", "folders", "starred", "recent"]})
    # the pictures show files with several values in several panels (a new file opens with one, 16.45)
    cfg.set_explore({"new_panels": 4})
    # past the first start's questions (18.8), never online
    cfg.set_first_start_done(True)
    cfg.set_check_updates(False)
    state = AppState(cfg, token=TOKEN, port=port)
    state.plugins.use_options(dev_folders=[DEMO_PLUGIN])   # as --plugin-dev; on only for the plugin shots (main)
    srv = uvicorn.Server(uvicorn.Config(create_app(state), host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=srv.run, daemon=True).start()
    deadline = time.monotonic() + 15
    while not srv.started:
        if time.monotonic() > deadline:
            raise RuntimeError("the viewer didn't start")
        time.sleep(0.05)
    return f"http://127.0.0.1:{port}/?token={TOKEN}", srv


# ---- helpers for the shots ---------------------------------------------------------------------


def settle(page: Page) -> None:
    """Wait until no figure is being drawn."""
    page.wait_for_timeout(300)
    page.locator(".drawing-badge").wait_for(state="hidden", timeout=15_000)
    page.wait_for_timeout(200)


def tab_label(page: Page, name: str):
    """A file's tab by its file name: tabs show the title by default (plan 28 item 27), so the
    tab's `data-file` names the file."""
    return page.locator(f'.tab[data-file="{name}"] .tab-label').first


def open_file(page: Page, name: str) -> None:
    """Double-click a file in the folder panel (it may be inside a folder: open that first)."""
    row = page.locator(".row-label", has_text=name).first
    row.dblclick()
    tab_label(page, name).wait_for()
    page.locator(".tab-body:not([hidden]) .figure img, .tab-body:not([hidden]) .numbers-only").first.wait_for()
    settle(page)


def expand(page: Page, folder: str) -> None:
    page.locator(".row-label", has_text=folder).first.click()
    page.wait_for_timeout(300)


def body(page: Page):
    return page.locator(".tab-body:not([hidden])")


def choose(page: Page, label: str, value: str) -> None:
    body(page).get_by_label(label).select_option(value)
    settle(page)


def mark(page: Page, marks: List[Mark]) -> None:
    page.evaluate(MARK_JS, [list(m) for m in marks])


def clean(page: Page, name: str) -> None:
    """The same view without numbers, for the README and *How LBD works* (one per page)."""
    mark(page, [])
    save(page, VIEWER_IMG / name)


def save(page: Page, path: Path, clip: Dict[str, float] = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(path), clip=clip)
    print(f"  {path.relative_to(REPO)}")


def region(page: Page, selector: str, pad: int = 12, nth: int = 0, extra_right: int = 0, extra_bottom: int = 0,
           extra_top: int = 0):
    """A clip around an element, with some margin."""
    box = page.locator(selector).nth(nth).bounding_box()
    x, y = max(0, box["x"] - pad), max(0, box["y"] - pad - extra_top)
    size = page.viewport_size
    return {"x": x, "y": y, "width": min(size["width"] - x, box["width"] + 2 * pad + extra_right),
            "height": min(size["height"] - y, box["height"] + 2 * pad + extra_bottom + extra_top)}


def fresh(page: Page, url: str, workspace: str = "Figure") -> None:
    """A new page with nothing open (tabs are not restored), showing a workspace (most shots are
    of Figure)."""
    page.goto(url)
    page.locator(".page-badge").wait_for()
    page.get_by_role("tab", name=workspace, exact=True).click()
    page.wait_for_timeout(500)


# ---- the shots ---------------------------------------------------------------------------------

SHOTS: Dict[str, Callable] = {}


def shot(fn: Callable) -> Callable:
    SHOTS[fn.__name__] = fn
    return fn


@shot
def overview(page: Page, url: str, ctx) -> None:
    fresh(page, url)
    open_file(page, "sweep.lbd")
    clean(page, "page-figure.png")
    mark(page, [
        (1, ".pages", 0, "b"),
        (2, ".page-badge", 0, "b"),
        (3, ".settings", 0, "b"),
        (4, ".help-button", 0, "b"),
        (5, ".sidebar", 0, "r"),
        (6, "main:not([hidden]) .tabs .tab", 0, "b"),
        (7, ".tab-body:not([hidden]) .file-head-bar", 0, "r"),
        (8, ".tab-body:not([hidden]) .figure-controls", 0, "tr"),
        (9, ".tab-body:not([hidden]) .figure-toolbar", 0, "b"),
        (10, ".tab-body:not([hidden]) .figure", 0, "tr"),
        (11, ".tab-body:not([hidden]) .view-line", 0, "r"),
        (12, ".tab-body:not([hidden]) .side-panel.closed", 0, "L"),   # the inspector, closed (one file open)
    ])
    save(page, VIEWER_IMG / "overview.png")


@shot
def explore(page: Page, url: str, ctx) -> None:
    fresh(page, url, "Explore")
    page.locator(".row-label", has_text="sweep.lbd").first.dblclick()
    host = page.locator("main:not([hidden]) .explore-overlay")
    page.locator("main:not([hidden]) .explore-note").first.wait_for()
    page.wait_for_timeout(800)
    box = host.bounding_box()
    page.mouse.click(box["x"] + box["width"] * 0.45, box["y"] + box["height"] * 0.5)   # read a cell
    page.locator("main:not([hidden]) .explore-pick").wait_for()
    page.keyboard.press("c")                    # without the cuts (shown in reading.png): all fits
    page.wait_for_timeout(1500)
    clean(page, "page-explore.png")
    mark(page, [                                # the numbers of the list in explore.md
        (1, ".pages", 0, "b"),
        (2, "main:not([hidden]) .tabs .tab", 0, "b"),
        (3, "main:not([hidden]) .fold-card", 0, "r"),
        (4, "main:not([hidden]) .explore-toolbar .ib", 0, "b"),
        (5, "main:not([hidden]) .explore-readout", 0, "b"),
        (6, "main:not([hidden]) .explore-host", 0, "tr"),
        (7, "main:not([hidden]) .side-panel-tabs", 0, "l"),
    ])
    save(page, VIEWER_IMG / "explore.png")


@shot
def explore_reading(page: Page, url: str, ctx) -> None:
    fresh(page, url, "Explore")
    page.locator(".row-label", has_text="sweep.lbd").first.dblclick()
    host = page.locator("main:not([hidden]) .explore-overlay")
    page.locator("main:not([hidden]) .explore-note").first.wait_for()
    explore_area = page.locator("main:not([hidden])")
    explore_area.get_by_label("Plot type").select_option("heatmap")               # the sweep as a map
    page.wait_for_timeout(1200)
    explore_area.get_by_label("Complex values").select_option("db")
    page.wait_for_timeout(1500)
    box = host.bounding_box()
    page.mouse.click(box["x"] + box["width"] * 0.35, box["y"] + box["height"] * 0.45)      # cursor 1
    page.locator("main:not([hidden]) .explore-pick").first.wait_for()
    page.keyboard.down("Shift")
    page.mouse.click(box["x"] + box["width"] * 0.6, box["y"] + box["height"] * 0.7)        # cursor 2
    page.keyboard.up("Shift")
    page.locator("main:not([hidden]) .explore-pick").nth(1).wait_for()
    cuts = explore_area.get_by_role("button", name="Cuts")             # the explore shot left them off
    if cuts.get_attribute("aria-pressed") != "true":
        cuts.click()
    page.locator("main:not([hidden]) .explore-cut-top").first.wait_for()
    page.wait_for_timeout(600)
    mark(page, [
        (1, "main:not([hidden]) .explore-cut-top", 0, "l"),
        (2, "main:not([hidden]) .explore-cut-right", 0, "t"),
        (3, "main:not([hidden]) .explore-host", 0, "tr"),
    ])
    save(page, VIEWER_IMG / "reading.png")


@shot
def explore_operations(page: Page, url: str, ctx) -> None:
    fresh(page, url, "Explore")
    page.locator(".row-label", has_text="sweep.lbd").first.dblclick()
    area = page.locator("main:not([hidden])")
    page.locator("main:not([hidden]) .explore-note").first.wait_for()
    area.get_by_label("Plot type").select_option("heatmap")
    page.wait_for_timeout(1200)
    area.get_by_label("Complex values").select_option("db")
    page.wait_for_timeout(1200)
    summary = area.locator(".fold-card > summary", has_text="Processing")
    if summary.locator("xpath=..").get_attribute("open") is None:
        summary.locator(".fold-title").click()
    area.locator(".operations").get_by_role("button", name="+ Add operation ▾").click()
    page.locator(".context-menu").get_by_role("menuitem", name="Subtract the mean", exact=True).click()
    page.wait_for_timeout(1000)
    area.get_by_label("Subtract the mean: along").select_option("traces")      # along Power: the background
    page.wait_for_timeout(2000)
    mark(page, [
        (1, "main:not([hidden]) .operations", 0, "r"),
        (2, "main:not([hidden]) .explore-host", 0, "tr"),
    ])
    save(page, VIEWER_IMG / "operations.png")


@shot
def bars3d(page: Page, url: str, ctx) -> None:
    """A density matrix as 3D bars, Re and Im side by side."""
    fresh(page, url, "Explore")
    page.locator(".row-label", has_text="density_matrix.lbd").first.dblclick()
    plot = page.locator("main:not([hidden])").get_by_label("Plot type")
    plot.wait_for()
    page.wait_for_timeout(800)
    plot.select_option("bars3d")
    page.wait_for_timeout(1500)
    page.locator("main:not([hidden]) .controls input[type=range]").fill("7")      # a step with an imaginary part
    page.wait_for_timeout(2000)
    save(page, VIEWER_IMG / "bars3d.png", region(page, "main:not([hidden]) .explore-stage", pad=0))


@shot
def explore_group_map(page: Page, url: str, ctx) -> None:
    fresh(page, url, "Explore")
    page.locator(".row-label", has_text="variable_sweep.lbd").first.dblclick()
    area = page.locator("main:not([hidden])")
    area.get_by_label("Plot type").select_option("heatmap")
    page.wait_for_timeout(2000)
    save(page, VIEWER_IMG / "explore_group_map.png", region(page, "main:not([hidden]) .explore-stage", pad=0))


@shot
def explore_histogram(page: Page, url: str, ctx) -> None:
    fresh(page, url, "Explore")
    page.locator(".row-label", has_text="single_shot_iq.lbd").first.dblclick()
    area = page.locator("main:not([hidden])")
    area.get_by_label("Plot type").select_option("histogram")
    page.wait_for_timeout(1200)
    area.get_by_role("checkbox", name="I (V)", exact=True).check()
    page.wait_for_timeout(1500)
    mark(page, [
        (1, "main:not([hidden]) .axes-choice", 0, "r"),
        (2, "main:not([hidden]) .explore-host", 0, "tr"),
    ])
    save(page, VIEWER_IMG / "explore_histogram.png")


@shot
def explore_scatter(page: Page, url: str, ctx) -> None:
    fresh(page, url, "Explore")
    page.locator(".row-label", has_text="single_shot_iq.lbd").first.dblclick()
    area = page.locator("main:not([hidden])")
    area.get_by_label("Plot type").select_option("scatter")
    page.wait_for_timeout(1500)
    mark(page, [
        (1, "main:not([hidden]) .axes-choice", 0, "r"),
        (2, "main:not([hidden]) .explore-cut-top", 0, "tr"),
    ])
    save(page, VIEWER_IMG / "explore_scatter.png")


@shot
def explore_equations(page: Page, url: str, ctx) -> None:
    fresh(page, url, "Explore")
    page.locator(".row-label", has_text="sweep.lbd").first.dblclick()
    area = page.locator("main:not([hidden])")
    page.locator("main:not([hidden]) .explore-note").first.wait_for()
    area.get_by_label("Complex values").select_option("db")
    page.wait_for_timeout(1200)
    for section in ("Processing",):             # folded at first
        summary = area.locator(".fold-card > summary", has_text=section)
        if summary.locator("xpath=..").get_attribute("open") is None:
            summary.locator(".fold-title").click()
    area.locator(".equations > summary").click()
    area.locator(".eq-names > summary").click()
    box = area.get_by_label("Equation for z")
    box.fill("z - max(z)")                      # each power's row against its own maximum
    box.press("Enter")
    page.wait_for_timeout(1500)
    area.locator(".equations").scroll_into_view_if_needed()
    page.wait_for_timeout(300)
    mark(page, [
        (1, "main:not([hidden]) .eq-legend", 0, "r"),
        (2, "main:not([hidden]) .eq-field", 2, "r"),
    ])
    save(page, VIEWER_IMG / "equations.png", clip=region(page, "main:not([hidden]) .operations", pad=16, extra_right=40))


@shot
def explore_panels(page: Page, url: str, ctx) -> None:
    page.set_viewport_size({"width": SIZE["width"], "height": 1420})   # the panels and the Cursors section
    fresh(page, url, "Explore")
    page.locator(".row-label", has_text="rabi_readout.lbd").first.dblclick()
    area = page.locator("main:not([hidden])")
    expect_pictures = area.locator(".panel .explore-picture")
    for k in range(4):
        expect_pictures.nth(k).wait_for()
    page.wait_for_timeout(1500)
    box = area.locator(".panel .explore-overlay").nth(0).bounding_box()
    page.mouse.click(box["x"] + box["width"] * 0.42, box["y"] + box["height"] * 0.5)   # one cursor in every panel
    if not area.locator(".side-panel-body").is_visible():
        area.get_by_role("tab", name="Cursors").click()       # the inspector folded at this width
    area.locator(".cursor-others").wait_for()
    page.mouse.move(5, 400)                     # no mouse position over the plots
    page.wait_for_timeout(1500)
    mark(page, [                                # the numbers of the list in explore.md
        (1, "main:not([hidden]) .panel-bar button", 0, "L"),
        (2, "main:not([hidden]) .panel.active", 0, "L"),
        (3, "main:not([hidden]) .panel-title", 1, "t"),
        (4, "main:not([hidden]) .controls fieldset", 0, "r"),
        (5, "main:not([hidden]) .panel-sync", 0, "b"),
    ])
    save(page, VIEWER_IMG / "panels.png")
    page.set_viewport_size(SIZE)


LABEL_JS = r"""
async () => {
  // a few labels, as people give them, so the label trees on the left aren't empty
  const h = { "x-lbd-token": sessionStorage.getItem("lbd-token"), "content-type": "application/json" };
  const r = await (await fetch("/api/library/list?q=&date=&sort=date&order=desc&offset=0&limit=60", { headers: h })).json();
  const paths = r.rows.filter((x) => !x.error && !x.writing).map((x) => x.path);
  const post = (ps, c) => fetch("/api/library/labels", { method: "POST", headers: h, body: JSON.stringify({ paths: ps, ...c }) });
  await post(paths.filter((_, i) => i % 3 === 0), { project: "Qubit A/Device 3", add_users: ["Alice"], add_tags: ["cooldown-7"] });
  await post(paths.filter((_, i) => i % 3 === 1), { project: "Resonator B", add_users: ["Bob"], add_tags: ["calibration"] });
  await post(paths.filter((_, i) => i % 7 === 2), { star: true, add_tags: ["good fit"] });
}
"""


def give_labels(page: Page) -> None:
    page.evaluate(LABEL_JS)
    page.locator(".library-tree[aria-label='Tags']").wait_for(timeout=15_000)


@shot
def library(page: Page, url: str, ctx) -> None:
    fresh(page, url, "Library")
    page.locator(".library-row").first.wait_for(timeout=60_000)   # the index reads the files first
    give_labels(page)
    page.get_by_label("Search the files").fill("resonator")       # a search, shown as it is used
    rows = page.locator(".library-row", has_text="Late resonator sweep")
    rows.first.wait_for()
    rows.first.click()
    page.locator(".library-detail h1", has_text="Late resonator sweep").wait_for()
    page.locator(".library-detail .library-preview img").wait_for(timeout=60_000)   # drawn by the server
    page.mouse.move(5, 400)
    page.wait_for_timeout(800)
    clean(page, "page-library.png")
    mark(page, [                                # the numbers of the list in library.md
        (1, ".library-tree[aria-label='Folders']", 0, "r"),
        (2, ".library-tree[aria-label='Dates']", 0, "r"),
        (3, ".library-search", 0, "r"),
        (4, ".library-head", 0, "b"),
        (5, ".library-detail .file-head-bar", 0, "L"),
    ])
    save(page, VIEWER_IMG / "library.png")


@shot
def library_pictures(page: Page, url: str, ctx) -> None:
    fresh(page, url, "Library")
    page.locator(".library-row").first.wait_for(timeout=60_000)
    page.get_by_role("button", name="Pictures", exact=True).click()
    cards = page.locator(".library-card:not(.loading)")
    cards.nth(1).click()
    page.wait_for_function(                             # the pictures in view, drawn (or why not)
        "() => [...document.querySelectorAll('.library-card:not(.loading)')].every(c => !c.textContent.includes('Drawing'))",
        timeout=60_000)
    page.locator(".library-detail .file-head-bar").wait_for()   # (no second preview on the right)
    page.mouse.move(5, 400)
    page.wait_for_timeout(800)
    mark(page, [])                                      # no numbers; the path as on the other shots
    save(page, VIEWER_IMG / "library-pictures.png")
    page.get_by_role("button", name="List", exact=True).click()   # as the other shots expect


@shot
def folders(page: Page, url: str, ctx) -> None:
    fresh(page, url)
    expand(page, "examples")
    page.locator(".row-label", has_text="sweep.lbd").first.click(button="right")
    page.locator(".context-menu").wait_for()
    mark(page, [
        (1, ".sidebar .filter", 0, "r"),
        (2, ".sidebar .filter-row .icon", 0, "r"),
        (3, ".sidebar .root-row", 0, "r"),
        (4, ".sidebar .dir-row", 0, "r"),
        (5, ".sidebar .file-row", 0, "r"),
        (6, ".context-menu", 0, "tr"),
    ])
    save(page, VIEWER_IMG / "folders.png", clip={"x": 0, "y": 0, "width": 640, "height": 520})


@shot
def files_sidebar(page: Page, url: str, ctx) -> None:
    fresh(page, url, "Library")
    page.locator(".library-row").first.wait_for(timeout=60_000)
    page.get_by_label("Search the files").fill("resonator")
    page.locator(".library-row", has_text="Late resonator sweep").first.wait_for()
    page.get_by_role("tab", name="Figure", exact=True).click()
    page.locator(".files-scope").select_option("library")
    # narrows the sidebar only (labels match "resonator" too, so the list is long)
    page.locator(".sidebar").get_by_label("Search in these files").fill("late")
    row = page.locator(".files-row", has_text="Late resonator sweep").first
    row.dblclick()                                       # in Figure: plotted (a click shows what is inside)
    page.locator(".tab-body:not([hidden]) .figure img").first.wait_for()
    settle(page)
    page.locator(".sidebar .files-row.active").wait_for()
    page.wait_for_timeout(400)
    mark(page, [
        (1, ".sidebar .files-scope", 0, "L"),
        (2, ".sidebar .files-filters", 0, "r"),
        (3, ".sidebar .filter", 0, "r"),
        (4, ".sidebar .files-row.active", 0, "r"),
        (5, ".sidebar .sidebar-toggle", 0, "r"),
    ])
    save(page, VIEWER_IMG / "files-sidebar.png", clip={"x": 0, "y": 0, "width": 720, "height": 560})


@shot
def plot_controls(page: Page, url: str, ctx) -> None:
    fresh(page, url)
    open_file(page, "t1_noise.lbd")
    controls = ".tab-body:not([hidden]) .figure-controls"
    body(page).locator(".fold-card > summary", has_text="Axes").locator(".fold-title").click()   # folded: every section shows
    page.wait_for_timeout(200)
    mark(page, [
        (1, f"{controls} select", 0, "L"),
        (2, f"{controls} fieldset.field", 0, "L"),
        (3, f"{controls} .value-group", 0, "L"),
        (4, f"{controls} .axes-field", 0, "L"),
        (5, f"{controls} .field.inline", 0, "L"),
        (6, f"{controls} .fold-card > summary", 1, "L"),
        (7, f"{controls} .fold-card > summary", 2, "L"),
        (8, f"{controls} .fold-card > summary", 3, "L"),
        (9, f"{controls} .fold-card > summary", 4, "L"),
    ])
    page.set_viewport_size({"width": SIZE["width"], "height": 900})    # every section head in the picture
    save(page, VIEWER_IMG / "plot-controls.png", clip=region(page, controls, pad=34))
    page.set_viewport_size(SIZE)


@shot
def slider(page: Page, url: str, ctx) -> None:
    fresh(page, url)
    open_file(page, "sweep.lbd")
    choose(page, "Plot type", "curve")
    body(page).locator("label.field", has_text="One curve per").locator("select").select_option("none")
    settle(page)
    controls = ".tab-body:not([hidden]) .figure-controls"
    mark(page, [
        (1, f"{controls} input[type=range]", 0, "L"),
        (2, f"{controls} .slice-value input", 0, "t"),
    ])
    save(page, VIEWER_IMG / "slider.png", clip=region(page, f"{controls} .fold-card", pad=34))


@shot
def fixed_parameter(page: Page, url: str, ctx) -> None:
    fresh(page, url)
    open_file(page, "one_power.lbd")
    controls = ".tab-body:not([hidden]) .figure-controls"
    fixed = body(page).locator(".field", has_text="(fixed)").first.evaluate("e => [...document.querySelectorAll('.tab-body:not([hidden]) .figure-controls .field')].indexOf(e)")
    mark(page, [(1, f"{controls} .field", fixed, "L")])
    save(page, VIEWER_IMG / "fixed-parameter.png", clip=region(page, f"{controls} .fold-card", pad=34))


@shot
def save_export(page: Page, url: str, ctx) -> None:
    fresh(page, url)
    open_file(page, "sweep.lbd")
    choose(page, "Complex values", "db")
    figure_col = ".tab-body:not([hidden]) .figure-col"
    mark(page, [
        (1, f"{figure_col} .figure-toolbar select", 0, "tl"),
        (2, f"{figure_col} .figure-toolbar button", 0, "tl"),
        (3, ".tab-body:not([hidden]) .view-line button.primary", 0, "tl"),
        (4, ".tab-body:not([hidden]) .view-line button.icon", 0, "tl"),   # undo (no saved view: no Back to saved view)
    ])
    save(page, VIEWER_IMG / "save-export.png", clip=region(page, ".tab-body:not([hidden]) .plot-area", pad=16, extra_top=50))


@shot
def file_contents(page: Page, url: str, ctx) -> None:
    page.set_viewport_size({"width": 1720, "height": 800})   # room for the panel beside the figure
    fresh(page, url)
    open_file(page, "sweep.lbd")
    page.get_by_role("button", name="Show the inspector").click()
    page.locator(".side-panel.side.open").wait_for()
    settle(page)
    mark(page, [                                # the numbers of the inspector in plotting.md
        (1, ".side-panel.side.open .side-panel-tabs", 0, "b"),
        (2, ".side-panel.side.open .side-panel-toggle", 0, "L"),
    ])
    save(page, VIEWER_IMG / "file-contents.png")


@shot
def tabs_menu(page: Page, url: str, ctx) -> None:
    fresh(page, url)
    other = ctx.new_page()
    fresh(other, url)                        # Page 2
    page.bring_to_front()
    open_file(page, "sweep.lbd")
    open_file(page, "t1_noise.lbd")
    tab_label(page, "sweep.lbd").click(button="right")
    menu = page.locator(".context-menu")
    menu.wait_for()
    # Entries: Close, Close others, Move to Page 2, Move to a new page | Show in folder,
    # Copy path, Rename… | Close all, Move all tabs to Page 2, Move all tabs to a new page.
    mark(page, [
        (1, ".page-badge", 0, "tr"),
        (2, ".tabs .tab", 0, "l"),
        (3, ".context-menu [role=menuitem]", 2, "r"),
        (4, ".context-menu [role=menuitem]", 3, "r"),
        (5, ".context-menu [role=menuitem]", 4, "r"),
        (6, ".context-menu [role=menuitem]", 7, "r"),
    ])
    box = menu.bounding_box()
    save(page, VIEWER_IMG / "tabs-menu.png", clip={"x": 0, "y": 0, "width": 900, "height": box["y"] + box["height"] + 16})



@shot
def settings(page: Page, url: str, ctx) -> None:
    fresh(page, url)
    page.get_by_role("button", name="Settings").click()
    dialog = page.locator("dialog.settings-dialog")
    dialog.wait_for()
    dialog.get_by_role("tab", name="Library").click()
    page.wait_for_timeout(300)
    mark(page, [
        (1, ".settings-sections", 0, "r"),
        (2, ".settings-find", 0, "b"),
        (3, ".setting-row", 0, "l"),
    ])
    box = dialog.bounding_box()
    save(page, VIEWER_IMG / "settings.png", clip={"x": box["x"] - 40, "y": box["y"] - 16, "width": box["width"] + 80,
                                                  "height": box["height"] + 32})


@shot
def styles_page(page: Page, url: str, ctx) -> None:
    fresh(page, url)
    open_file(page, "sweep.lbd")               # the preview shows the open file
    page.get_by_role("button", name="Styles", exact=True).click()
    page.locator(".style-editor").wait_for()
    page.locator(".styles-preview img").wait_for()
    page.wait_for_timeout(800)
    mark(page, [
        (1, ".style-list ul", 0, "r"),
        (2, ".style-list .panel-head .actions", 0, "b"),
        (3, ".editor-head .actions", 0, "tl"),
        (4, ".style-editor .style-group", 0, "tl"),
        (5, ".styles-preview", 0, "tl"),
    ])
    save(page, VIEWER_IMG / "styles-page.png")


@shot
def language_modules(page: Page, url: str, ctx) -> None:
    fresh(page, url)
    page.get_by_role("button", name="Language modules", exact=True).click()
    page.locator(".sdk-page").wait_for()
    page.wait_for_timeout(500)
    # Shown as an installed viewer shows it: its module folder, not this checkout's.
    installed = r"C:\Users\me\AppData\Local\Programs\LBDViewer\sdk"
    page.evaluate(INSTALLED_JS, [str(REPO / "languages"), installed])
    mark(page, [
        (1, ".lang-tabs", 0, "l"),
        (2, ".lang-body .code", 0, "L"),
        (3, ".lang-body .copy", 0, "r"),
    ])
    save(page, VIEWER_IMG / "language-modules.png")


# -- Getting started: the first start and the Quick start


FIRST_START_JS = r"""
async (done) => {
  // the first start's questions again (the shots run past them), and back afterwards
  const h = { "x-lbd-token": sessionStorage.getItem("lbd-token"), "content-type": "application/json" };
  await fetch("/api/settings", { method: "PUT", headers: h, body: JSON.stringify({ first_start_done: done }) });
}
"""


@shot
def first_start(page: Page, url: str, ctx) -> None:
    fresh(page, url, "Library")
    page.evaluate(FIRST_START_JS, False)
    try:
        page.goto(url)
        dialog = page.locator("dialog.first-start")
        dialog.wait_for()
        page.wait_for_timeout(500)
        kept = page.locator(".first-start-folders li button.link").first     # its question opens and closes in its row
        if kept.get_attribute("aria-expanded") == "true":
            kept.click()
        page.evaluate(r"""() => { for (const el of document.querySelectorAll('.first-start-folder > span'))
            el.textContent = String.raw`C:\Users\me\Documents\Lab data`; }""")
        page.locator(".folder-add .row input").fill(r"D:\Simulations")
        mark(page, [
            (1, ".folder-add form > button", 0, "L"),
            (2, ".folder-add .row", 0, "L"),
            (3, ".first-start-folders li", 0, "L"),
            (4, ".first-start-buttons button.primary", 0, "L"),
        ])
        box = dialog.bounding_box()
        save(page, QUICKSTART_IMG / "first-start.png", clip={"x": box["x"] - 40, "y": box["y"] - 20, "width": box["width"] + 80,
                                                           "height": box["height"] + 40})
        # where a folder is kept, asked in the same place
        page.reload()
        dialog.wait_for()
        if kept.get_attribute("aria-expanded") != "true":
            kept.click()
        page.evaluate(r"""() => { for (const el of document.querySelectorAll('.first-start-folder > span'))
            el.textContent = String.raw`C:\Users\me\Documents\Lab data`; }""")
        dialog.get_by_role("radio").nth(1).check()
        page.wait_for_timeout(300)
        box = dialog.bounding_box()
        save(page, QUICKSTART_IMG / "first-start-kept.png", clip={"x": box["x"] - 20, "y": box["y"] - 20, "width": box["width"] + 40,
                                                                "height": box["height"] + 40})
    finally:
        page.evaluate(FIRST_START_JS, True)


@shot
def quickstart_explore(page: Page, url: str, ctx) -> None:
    fresh(page, url, "Explore")
    page.locator(".row-label", has_text="sweep.lbd").first.dblclick()
    page.locator("main:not([hidden]) .explore-note").first.wait_for()
    page.wait_for_timeout(1500)
    page.mouse.move(5, 400)
    mark(page, [
        (1, "main:not([hidden]) .fold-card", 0, "r"),
        (2, "main:not([hidden]) .explore-host", 0, "tr"),
        (3, "main:not([hidden]) .file-head-actions button.primary", 0, "b"),
    ])
    save(page, QUICKSTART_IMG / "quickstart-explore.png")


@shot
def quickstart_open(page: Page, url: str, ctx) -> None:
    fresh(page, url, "Explore")                 # as in the Quick start: Explore, then Open in Figure
    page.locator(".row-label", has_text="sweep.lbd").first.dblclick()
    page.locator("main:not([hidden]) .explore-note").first.wait_for()
    page.wait_for_timeout(800)
    page.locator("main:not([hidden]) .file-head-actions button.primary").click()
    page.locator("dialog.open-in-figure").get_by_role("button", name="Open in Figure").click()
    page.locator(".tab-body:not([hidden]) .figure img").first.wait_for()
    settle(page)
    page.mouse.move(5, 400)
    mark(page, [
        (1, ".sidebar .file-row.active", 0, "r"),
        (2, ".tab-body:not([hidden]) .figure-controls", 0, "tl"),
        (3, ".tab-body:not([hidden]) .figure", 0, "tl"),
    ])
    save(page, QUICKSTART_IMG / "quickstart-open.png")


@shot
def quickstart_curves(page: Page, url: str, ctx) -> None:
    fresh(page, url)
    open_file(page, "sweep.lbd")
    choose(page, "Complex values", "db")
    choose(page, "Plot type", "curve")
    controls = ".tab-body:not([hidden]) .figure-controls"
    index = "(t) => [...document.querySelectorAll('.tab-body:not([hidden]) .figure-controls label.field')].findIndex(e => e.querySelector('span')?.textContent === t)"
    mark(page, [
        (1, f"{controls} label.field", page.evaluate(index, "Plot"), "l"),
        (2, f"{controls} label.field", page.evaluate(index, "One curve per"), "l"),
        (3, f"{controls} label.field", page.evaluate(index, "Complex values"), "l"),
    ])
    save(page, QUICKSTART_IMG / "quickstart-curves.png", clip=region(page, ".tab-body:not([hidden]) .plot-area", pad=8))


@shot
def quickstart_save(page: Page, url: str, ctx) -> None:
    fresh(page, url)
    open_file(page, "sweep.lbd")
    choose(page, "Complex values", "db")
    mark(page, [
        (1, ".tab-body:not([hidden]) .view-line button.primary", 0, "tl"),
        (2, ".tab-body:not([hidden]) .figure-toolbar button", 0, "tl"),
    ])
    save(page, QUICKSTART_IMG / "quickstart-save.png", clip=region(page, ".tab-body:not([hidden]) .plot-area", pad=16, extra_top=50))


# ---- the places of a plugin (docs/developers/plugins/places.md), with LBD's test plugin --------

PLUGIN_SHOTS: set = set()


def plugin_shot(fn: Callable) -> Callable:
    """A shot of a plugin's place: made with the test plugin on (main turns it on for these only)."""
    PLUGIN_SHOTS.add(fn.__name__)
    return shot(fn)


def set_plugin(url: str, on: bool) -> None:
    """Turn the test plugin on or off in the viewer (for this run, as --plugin-dev does)."""
    base = url.split("/?", 1)[0]
    req = urllib.request.Request(f"{base}/api/plugins/lbd-demo/{'on' if on else 'off'}", data=b"", method="POST",
                                 headers={"X-LBD-Token": TOKEN})
    urllib.request.urlopen(req, timeout=30).read()


@plugin_shot
def plugin_library(page: Page, url: str, ctx) -> None:
    fresh(page, url, "Library")
    page.locator(".library-row").first.wait_for(timeout=60_000)
    page.locator(".library-row", has_text="Voltage sweep").first.click()
    page.locator(".library-detail .plugin-actions").wait_for()
    page.locator(".library-detail .library-preview img").wait_for(timeout=60_000)   # drawn by the server
    page.mouse.move(5, 400)
    page.wait_for_timeout(800)
    mark(page, [
        (1, ".library-detail .plugin-actions", 0, "L"),
    ])
    save(page, PLUGINS_IMG / "plugin-library.png")


@plugin_shot
def plugin_file_menu(page: Page, url: str, ctx) -> None:
    fresh(page, url, "Explore")
    expand(page, "examples")
    page.locator(".row-label", has_text="sweep.lbd").first.click(button="right")
    menu = page.locator(".context-menu")
    menu.wait_for()
    entries = menu.locator("[role=menuitem]")
    first = next(i for i in range(entries.count()) if entries.nth(i).get_attribute("title") == "LBD Demo"
                 or (entries.nth(i).get_attribute("title") or "").endswith("(LBD Demo)"))
    mark(page, [(1, ".context-menu [role=menuitem]", first, "L")])
    box = menu.bounding_box()
    save(page, PLUGINS_IMG / "plugin-file-menu.png",
         clip={"x": 0, "y": 0, "width": min(900, box["x"] + box["width"] + 60), "height": box["y"] + box["height"] + 16})


@plugin_shot
def plugin_side_bars(page: Page, url: str, ctx) -> None:
    fresh(page, url, "Explore")
    page.locator(".row-label", has_text="sweep.lbd").first.dblclick()
    page.locator("main:not([hidden]) .explore-note").first.wait_for()
    page.get_by_role("navigation", name="Left side bar views").get_by_role("button", name="Demo runs").click()
    page.get_by_role("complementary", name="Demo runs").locator(".plugin-items").wait_for(timeout=PLUGIN_CALL_MS)
    page.locator(".status-bar .plugin-status").wait_for(timeout=PLUGIN_CALL_MS)
    page.mouse.move(640, 400)
    page.wait_for_timeout(800)
    mark(page, [
        (1, ".activity-bar.left .activity-sep", 0, "r"),
        (2, ".side-bar.left", 0, "r"),
        (3, ".status-bar .plugin-status", 0, "t"),
    ])
    save(page, PLUGINS_IMG / "plugin-side-bars.png")


@plugin_shot
def plugin_panel_tab(page: Page, url: str, ctx) -> None:
    fresh(page, url, "Explore")
    page.locator(".row-label", has_text="sweep.lbd").first.dblclick()
    page.locator("main:not([hidden]) .explore-note").first.wait_for()
    tabs = page.locator("main:not([hidden]) .explore-inspector").get_by_role("tab")
    tabs.last.click()
    page.locator("main:not([hidden]) .plugin-facts").wait_for(timeout=PLUGIN_CALL_MS)
    page.wait_for_timeout(600)
    mark(page, [
        (1, "main:not([hidden]) .explore-inspector [role=tab][data-tab^='plugin:']", 0, "b"),
        (2, "main:not([hidden]) .plugin-inspector", 0, "L"),
    ])
    save(page, PLUGINS_IMG / "plugin-panel-tab.png")


@plugin_shot
def plugin_tools_and_jobs(page: Page, url: str, ctx) -> None:
    fresh(page, url, "Explore")
    page.get_by_role("button", name="App menu").click()                # ☰ → Tools ▸ LBD Demo ▸ (plan 35 §1)
    boxes = [page.get_by_role("menu", name="App menu")]
    for name in ("Tools", "LBD Demo"):
        boxes[-1].get_by_role("menuitem", name=name, exact=True).click()
        boxes.append(page.get_by_role("menu", name=name, exact=True))
    menu = boxes[-1]
    menu.wait_for()
    mark(page, [(1, ".context-menu[aria-label='LBD Demo']", 0, "tr")])
    rects = [b.bounding_box() for b in boxes]
    left = max(0, min(r["x"] for r in rects) - 16)
    right = min(1280, max(r["x"] + r["width"] for r in rects) + 64)
    bottom = min(800, max(r["y"] + r["height"] for r in rects) + 16)
    save(page, PLUGINS_IMG / "plugin-tools.png", clip={"x": left, "y": 0, "width": right - left, "height": bottom})
    mark(page, [])
    menu.get_by_role("menuitem", name="Count slowly").click()       # long work: listed in Jobs
    jobs = page.locator(".status-bar .jobs-item button").first
    jobs.wait_for(timeout=PLUGIN_CALL_MS)
    jobs.click()
    page.locator(".jobs-popover .job progress").wait_for(timeout=PLUGIN_CALL_MS)
    page.wait_for_timeout(300)
    mark(page, [(1, ".jobs-popover .job", 0, "L")])
    pop = page.locator(".jobs-popover").bounding_box()
    save(page, PLUGINS_IMG / "plugin-jobs.png",
         clip={"x": max(0, pop["x"] - 48), "y": max(0, pop["y"] - 16), "width": min(1280 - max(0, pop["x"] - 48), pop["width"] + 96),
               "height": 800 - max(0, pop["y"] - 16)})
    mark(page, [])
    page.locator(".jobs-popover .job").get_by_role("button", name="Stop").click()   # not left running for the next shots
    page.locator(".jobs-popover .job .job-state.stopped").wait_for(timeout=PLUGIN_CALL_MS)
    page.keyboard.press("Escape")


@plugin_shot
def plugin_page(page: Page, url: str, ctx) -> None:
    fresh(page, url, "Library")
    page.get_by_role("navigation", name="Plugin pages").get_by_role("button", name="Demo page").click()
    page.locator(".plugin-page-body h2", has_text="Demo page").wait_for()
    expand(page, "examples")
    page.locator(".row-label", has_text="sweep.lbd").first.dblclick()
    page.get_by_role("tablist", name="Files in Demo page").locator('.tab[data-file="sweep.lbd"]').wait_for()
    page.mouse.move(640, 600)
    page.wait_for_timeout(600)
    mark(page, [
        (1, "nav.plugin-pages button.active", 0, "b"),
        (2, ".sidebar", 0, "r"),
        (3, "[aria-label='Files in Demo page'] .tab", 0, "b"),
        (4, ".plugin-page-body", 0, "tr"),
    ])
    save(page, PLUGINS_IMG / "plugin-page.png")


# ---- run ---------------------------------------------------------------------------------------


def main(names: List[str]) -> int:
    unknown = [n for n in names if n.replace("-", "_") not in SHOTS]
    if unknown:
        print(f"unknown shot(s) {unknown}; the shots are: {', '.join(SHOTS)}", file=sys.stderr)
        return 2
    if not (server.STATIC_DIR / "index.html").is_file():
        print("the web UI is not built: npm run build in viewer/web", file=sys.stderr)
        return 2
    make_files(SCRATCH / "Lab data")
    url, srv = start_viewer(SCRATCH / "Lab data")
    print("Screenshots:")
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            for name in [n.replace("-", "_") for n in names] or list(SHOTS):
                # a fresh browser window per shot: one page, nothing left from the shot before
                ctx = browser.new_context(viewport=SIZE, color_scheme="light")
                ctx.add_init_script("try { if (!sessionStorage.getItem('lbd-sidebar-scope')) "
                                    "sessionStorage.setItem('lbd-sidebar-scope', 'folders') } catch (e) {}")
                ctx.set_default_timeout(15_000)
                page = ctx.new_page()
                set_plugin(url, name in PLUGIN_SHOTS)        # the test plugin: on for its shots only
                SHOTS[name](page, url, ctx)
                # close the pages saying goodbye, so the viewer frees their files at once
                for open_page in ctx.pages:
                    if not open_page.is_closed():
                        open_page.close(run_before_unload=True)
                time.sleep(0.5)
                ctx.close()
            browser.close()
    finally:
        srv.should_exit = True
        shutil.rmtree(SCRATCH, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
