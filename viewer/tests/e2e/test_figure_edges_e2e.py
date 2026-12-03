"""The Figure page's edges (plan 20d E8): every control reachable and nothing cut off at the
narrowest window; a saved histogram view (Explore only, 20.18) opens with a note, not an error."""

import numpy as np
from playwright.sync_api import expect

import lbd
from pageui import row, section
from test_histogram_e2e import rendered

NARROWEST = 360


def ramp(viewer, plot=None):
    d = lbd.Dataset("ramp")
    t = np.linspace(0, 1, 30)
    p = np.array([1.0, 2.0, 3.0])
    d.add_axis("p", p, unit="V", label="Bias")
    d.add_axis("t", t, unit="s", label="Time")
    d.add_value("v", np.outer(p, np.sin(6 * t)), axes=["p", "t"], unit="V", label="Voltage")
    d.add_value("w", np.outer(p, np.cos(6 * t)) * 1e-3, axes=["p", "t"], unit="A", label="Current")
    d.plot = plot or {"kind": "curve", "series": "p"}
    d.save(viewer.data / "ramp.lbd")


def test_every_control_fits_the_narrowest_window(viewer, new_page):
    ramp(viewer)
    page = new_page("Figure")
    rendered(page, lambda: row(page, "ramp.lbd").dblclick())
    page.set_viewport_size({"width": NARROWEST, "height": 800})       # the files list folds away
    fig = page.locator("main:not([hidden]) .tab-body:not([hidden])")
    for name in ("Data", "Axes", "Curves", "Annotations", "Style"):
        section(fig, name)
    page.wait_for_timeout(200)
    over = page.evaluate(
        """(w) => [...document.querySelectorAll('main:not([hidden]) .tab-body:not([hidden]) .file-view *')]
            .filter((e) => e.offsetParent !== null && e.getClientRects().length)
            .filter((e) => { const r = e.getBoundingClientRect(); return r.width > 0 && (r.right > w + 1 || r.left < -1); })
            .map((e) => e.tagName + '.' + e.className + ' ' + (e.getAttribute('aria-label') || e.textContent.slice(0, 30)))""",
        NARROWEST,
    )
    assert over == [], over
    scroll = page.evaluate("() => { const e = document.querySelector('main:not([hidden]) .tab-body:not([hidden])'); return [e.scrollWidth, e.clientWidth]; }")
    assert scroll[0] <= scroll[1] + 1, scroll


def test_a_saved_histogram_view_opens_with_a_note(viewer, new_page):
    ramp(viewer, plot={"kind": "histogram", "values": ["v"]})
    page = new_page("Figure")
    answer = rendered(page, lambda: row(page, "ramp.lbd").dblclick())
    assert answer["spec"]["kind"] != "histogram"
    fig = page.locator("main:not([hidden]) .tab-body:not([hidden])")
    expect(fig.get_by_role("list", name="Notes about this plot")).to_contain_text("histogram")
    expect(fig.locator(".msg-problem")).to_have_count(0)
