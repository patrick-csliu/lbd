"""Seeded random runs on Explore with the Fit tab open (random_walk.py, plan 37): fits made and stopped, models,
limits, ranges and directions changed, curves chosen, the parameters shown beside, saved and opened again, between
any other change of the plot. After every step the shared oracles hold, and:

- F1 a choice the page offers is never refused (an answer 400 to a change of the plot or of the tab);
- F2 a plot that can't be shown says why, and so does every line of the tab;
- F3 what the tab says is of the plot now: as many curves as it says come out, along the plot's axis;
- F4 nothing that is in the list of values is said to be gone;
- F5 the data is hidden only while **Show data** can be pressed and is off, so with fits drawn (plan 38).

Replay a failing seed with the command its message prints; LBD_RANDOM_SEEDS tries others.
"""

import json
import re
from pathlib import Path

import lbd
import numpy as np
import pytest
from pageui import row
from random_walk import Walk, change_a_control, plot_point, seeds, steps, type_in_a_field, visible_one

pytestmark = pytest.mark.slow
FIT = Path(__file__).resolve().parents[3] / "examples" / "plugins" / "lbd-fit"
EXPLORE = "main:not([hidden])"
TAB = f"{EXPLORE} .analysis-tab"


def write(folder):
    """A map of a spot, a sweep of peaks with one of noise, data over four axes, complex data with a real
    value beside it, and one curve."""
    rng = np.random.default_rng(1)
    x = np.linspace(-5, 5, 41)

    def peak(c, w=1.0):
        return np.exp(-0.5 * ((x - c) / w) ** 2)

    def save(name, axes, values, plot):
        d = lbd.Dataset(title=name)
        for a, data, unit in axes:
            d.add_axis(a, data, unit=unit)
        for v, data, over, unit in values:
            d.add_value(v, data, axes=over, unit=unit)
        d.plot = plot
        d.save(folder / f"{name}.lbd")

    y = np.linspace(-4, 4, 17)
    save("spot", [("y", y, "mm"), ("x", x, "mm")], [("T", 300 + 40 * np.exp(-0.5 * (y[:, None] / 1.5) ** 2) * peak(0)[None], ["y", "x"], "K")],
         {"kind": "heatmap", "x": "x", "y": "y"})
    v = np.stack([peak(c) for c in np.linspace(-2, 2, 9)]) + 0.02 * rng.standard_normal((9, 41))
    v[4] = 0.02 * rng.standard_normal(41)
    save("sweep", [("B", np.arange(9.0), "T"), ("x", x, "Hz")], [("v", v, ["B", "x"], "V"), ("w", 2 * v, ["B", "x"], "V")],
         {"kind": "curve", "x": "x", "series": "B", "values": ["v"]})
    c = np.arange(2.0)[:, None, None] + 0.5 * np.arange(3.0)[None, :, None] - 0.3 * np.arange(4.0)[None, None, :]
    save("four", [("A", np.arange(2.0), "V"), ("B", np.arange(3.0), "T"), ("C", np.arange(4.0), "K"), ("x", x, "s")],
         [("s", np.exp(-0.5 * (x - c[..., None]) ** 2) + 0.02 * rng.standard_normal((2, 3, 4, 41)), ["A", "B", "C", "x"], "V")],
         {"kind": "curve", "x": "x", "series": "C"})
    z = 1 - 0.8 / (1 + 2j * (x[None] - np.arange(5.0)[:, None] + 2))
    save("complex", [("p", np.arange(5.0), "dBm"), ("f", x, "GHz")], [("S21", z, ["p", "f"], "")], {"kind": "curve", "x": "f", "series": "p"})
    save("one", [("t", np.linspace(0, 10, 61), "s")], [("P", np.exp(-np.linspace(0, 10, 61) / 3) + 0.01 * rng.standard_normal(61), ["t"], "")],
         {"kind": "curve", "x": "t"})
    return ["spot.lbd", "sweep.lbd", "four.lbd", "complex.lbd", "one.lbd"]


def open_a_file(walk):
    name = walk.pick(walk.names)
    row(walk.page, name).dblclick()
    walk.page.locator(f"{EXPLORE} .explore-overlay").first.wait_for(timeout=15_000)
    return name


def look_at_the_fit_tab(walk):
    tab = walk.page.locator(EXPLORE).get_by_role("tab", name="Fit", exact=True)
    if not tab.count() or not tab.first.is_visible():
        return None
    tab.first.click()
    return "Fit"


def fit(walk):
    button = visible_one(walk, walk.page.locator(f"{TAB} .tab-run button"))
    if button is None or not button.is_enabled():
        return None
    name = button.inner_text()
    button.click()
    walk.page.wait_for_timeout(walk.pick([50, 600, 2500]))              # sometimes the next step comes while it runs
    return name


def change_the_tab(walk):
    look_at_the_fit_tab(walk)
    return change_a_control(walk, TAB)


def press_in_the_tab(walk):
    button = visible_one(walk, walk.page.locator(f"{TAB} button:enabled:not(.tab-run button), {TAB} summary"))
    if button is None:
        return None
    name = (button.get_attribute("aria-label") or button.inner_text() or "?").strip()
    if "Copy" in name:                                                  # (the clipboard is the computer's)
        return None
    button.click()
    return name


def type_in_the_tab(walk):
    return type_in_a_field(walk, TAB, ["1", "-2", "0.5", "3 s", "abc", "", "1e9"])


def click_the_small_plot(walk):
    chart = visible_one(walk, walk.page.locator(f"{TAB} .tab-chart"))
    if chart is None:
        return None
    box = chart.bounding_box()
    walk.page.mouse.click(box["x"] + box["width"] * walk.rng.uniform(0.2, 0.95), box["y"] + box["height"] / 2)
    return "a point"


def click_a_plot(walk):
    plot = visible_one(walk, walk.page.locator(f"{EXPLORE} .explore-overlay"))
    if plot is None:
        return None
    walk.page.mouse.click(*plot_point(walk, plot))
    return "a place"


def change_the_plot(walk):
    return change_a_control(walk, f"{EXPLORE} .explore-controls", skip_labels=["Follow"])


def show_or_hide(walk):
    """Show fit, Show data: above the plots."""
    box = visible_one(walk, walk.page.locator(f"{EXPLORE} .draw-results input:enabled"))
    if box is None:
        return None
    box.click()
    return f"{box.evaluate('e => e.parentElement.innerText')} {box.is_checked()}"


def choose_curves(walk):
    button = visible_one(walk, walk.page.locator(f"{EXPLORE} .axis-select").get_by_role("button"))
    if button is None or not button.is_enabled():
        return None
    name = button.inner_text()
    button.click()
    return name


def answer_a_question(walk):
    dialog = visible_one(walk, walk.page.locator("dialog[open], [aria-modal=true]"))
    if dialog is None:
        return None
    buttons = [b for b in dialog.get_by_role("button").all() if b.is_visible() and b.is_enabled() and b.inner_text() in ("Save", "Keep", "Cancel", "Remove")]
    button = walk.pick(buttons)
    if button is None:
        walk.page.keyboard.press("Escape")
        return "Esc"
    name = button.inner_text()
    button.click()
    return name


def open_again(walk):
    walk.page.wait_for_timeout(900)                                     # (the view is remembered a moment later)
    walk.page.reload()
    walk.hidden.clear()
    return open_a_file(walk)


def right_about_the_fit(walk):
    out = [f"F1 refused: {t}" for t in walk.refused]
    walk.refused.clear()
    page = walk.page
    for e in page.locator(f"{EXPLORE} .explore-error").all():
        if e.is_visible() and len(e.inner_text()) < len("This plot can't be shown.") + 8:
            out.append(f"F2 no reason: {e.inner_text()!r}")
    for t in page.locator(f"{TAB} p, {TAB} .field-error").all():
        if t.is_visible() and re.search(r":\s*\.?$", t.inner_text().strip()):
            out.append(f"F2 a line that ends before its reason: {t.inner_text()!r}")
    for t in page.locator(".toast").all():
        if t.is_visible() and re.search(r"is gone|no longer fit", t.inner_text()):
            out.append(f"F4 {t.inner_text()!r}")
    boxes = page.locator(EXPLORE).get_by_label("Show data", exact=True).all()      # one per file open
    if any(not b.is_enabled() and not b.is_checked() for b in boxes):
        out.append("F5 Show data is grey and off")
    if all(b.is_checked() for b in boxes) and any(hidden for hidden in walk.hidden.values()):
        out.append("F5 a picture without its data, and Show data isn't off")
    tab = page.locator(TAB)
    if tab.count() and tab.first.is_visible():
        said = tab.locator(".tab-direction .muted")
        every = tab.get_by_role("button", name=re.compile(r"^All \d+ curves$"))
        if said.count() and every.count():
            n, m = re.search(r"(\d+)$", said.first.inner_text().strip())[1], re.search(r"\d+", every.first.inner_text())[0]
            if n != m:
                out.append(f"F3 {said.first.inner_text()!r}, and {every.first.inner_text()!r}")
    return out


ACTIONS = [(1, open_a_file), (2, look_at_the_fit_tab), (5, fit), (4, change_the_tab), (5, press_in_the_tab), (2, type_in_the_tab),
           (3, click_the_small_plot), (3, click_a_plot), (4, change_the_plot), (2, choose_curves), (3, show_or_hide), (1, open_again), (1, answer_a_question)]


@pytest.mark.parametrize("seed", seeds([1, 2, 3, 4, 5, 6, 9]))
def test_fit(seed, viewer, new_page, request):
    viewer.state.plugins.use_options(dev_folders=[FIT])
    names = write(viewer.data)
    page = new_page("Explore")
    walk = Walk(page, seed, steps(25), request.node.nodeid)
    walk.names, walk.refused = names, []

    def said_no(r):
        if r.status in range(400, 500) and re.search(r"/api/explore/[^/]+/(spec|analysis-tab/\w+|render)$", r.url) and r.status != 404:
            walk.refused.append(f"{r.status} {r.url.split('/api/')[1]}: {r.text()[:300]} (sent {(r.request.post_data or '')[:300]})")

    walk.hidden = {}                                                    # each plot's last picture: without its data?

    def seen(r):
        if r.url.endswith("/render") and "/api/explore/" in r.url and r.ok:
            walk.hidden[r.url.split("/")[-2]] = json.loads(r.headers["x-lbd-frame"]).get("data") is False

    page.on("response", said_no)
    page.on("response", seen)
    page.on("request", lambda r: walk.hidden.pop(r.url.split("/")[-1], None) if r.method == "DELETE" else None)      # (a plot closed)
    open_a_file(walk)
    walk.settle()
    look_at_the_fit_tab(walk)
    walk.settle()
    walk.run(ACTIONS, [right_about_the_fit])
