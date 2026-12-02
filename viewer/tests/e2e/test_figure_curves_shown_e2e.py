"""The Figure page lists the curves of a series to choose which are drawn (plan 28, item 21;
F-1515's page part): a matrix drawn as Curves lists its entries by name, as Explore's "Curves
shown" does, and the choice is the plot setting `select`, kept by Save view."""

from playwright.sync_api import expect

import lbd
import mock_values as mock
from pageui import row, section
from test_histogram_e2e import rendered


def test_a_matrix_drawn_as_curves_lists_its_entries(viewer, new_page):
    d = mock.tomography(True)                                      # cov: a 2 × 2 I/Q covariance per amplitude
    d.plot = {"kind": "curve", "values": ["cov"]}
    path = viewer.data / "12 tomography.lbd"
    d.save(path)
    page = new_page("Figure")
    first = rendered(page, lambda: row(page, path.name).dblclick())
    assert [c["label"] for c in first["spec"]["drawn_curves"]] == ["I·I", "I·Q", "Q·I", "Q·Q"]
    fig = page.locator("main:not([hidden]) .tab-body:not([hidden])")
    shown = fig.locator(".axis-select")
    expect(shown.locator("legend")).to_contain_text("Curves shown")
    expect(shown.locator("legend")).to_contain_text("all 4")
    shown.locator(".fold").click()                                  # folded while all are shown
    expect(shown.locator(".axis-values span")).to_have_text(["I·I", "I·Q", "Q·I", "Q·Q"])

    rendered(page, lambda: shown.get_by_label("Covariance entry I·Q").uncheck())
    answer = rendered(page, lambda: shown.get_by_label("Covariance entry Q·I").uncheck())
    assert answer["spec"]["select"] == {"cov[1·2]": [0, 3]}
    assert [c["label"] for c in answer["spec"]["drawn_curves"]] == ["I·I", "Q·Q"]
    expect(shown.locator("legend")).to_contain_text("2 of 4")
    expect(section(fig, "Curves").locator(".curve-row")).to_have_count(2)   # the Curves section: the two drawn
    expect(fig.locator(".msg-problem")).to_have_count(0)

    page.get_by_role("group", name="View").get_by_role("button", name="Save view").click()
    page.wait_for_timeout(500)
    assert lbd.load(path).plot["select"] == {"cov[1·2]": [0, 3]}
    expect(shown.locator("legend")).to_contain_text("2 of 4")       # the saved view shows the choice

    answer = rendered(page, lambda: shown.get_by_role("button", name="All").click())
    assert "select" not in answer["spec"] and len(answer["spec"]["drawn_curves"]) == 4
