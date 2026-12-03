"""What the Figure page offers is what the figure draws (plan 26): a matrix data point as curves
offers its entries together, not its row and column one by one (F-1413)."""

from playwright.sync_api import expect

import mock_values as mock
from pageui import row, section
from test_histogram_e2e import rendered


def test_a_matrix_as_curves_offers_only_choices_that_draw(viewer, new_page):
    d = mock.tomography(True)
    d.plot = {"kind": "curve", "values": ["cov"]}
    d.save(viewer.data / "tomo.lbd")
    page = new_page("Figure")
    rendered(page, lambda: row(page, "tomo.lbd").dblclick())
    fig = page.locator("main:not([hidden]) .tab-body:not([hidden])")
    data = section(fig, "Data")
    horizontal = data.get_by_label("Horizontal axis")
    choices = horizontal.locator("option").evaluate_all("os => os.map(o => o.value)")
    assert "cov[1·2]" in choices and len(choices) == 2, choices                    # amp, the entries
    for c in choices:
        rendered(page, lambda: horizontal.select_option(c))
        expect(fig.locator(".msg-problem")).to_have_count(0)
    per = data.get_by_label("One curve per")
    for c in per.locator("option").evaluate_all("os => os.map(o => o.value)") if per.count() else []:
        rendered(page, lambda: per.select_option(c))
        expect(fig.locator(".msg-problem")).to_have_count(0)
