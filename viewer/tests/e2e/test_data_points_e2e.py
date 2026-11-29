"""Plan 19 (19.16): which plot types a data point offers, in a real browser. A vector: Curves, Bars,
Scatter (one element against another, coloured by the sweep); a matrix: Matrix, 3D bars, Curves
(one per entry, every one named). The others are greyed with the reason."""

import mock_values as mock
from pageui import row
from playwright.sync_api import expect
from test_explore_e2e import explore, frames
from test_matrix_bars_e2e import files


def test_types_not_offered_are_greyed_with_their_reason(viewer, new_page):
    name, = files(viewer, mock.tomography)
    page = new_page("Explore")
    frames(page, lambda: row(page, name).dblclick())
    menu = explore(page).get_by_label("Plot type").first
    expect(menu.locator("option[value=heatmap]")).to_have_attribute("disabled", "")
    expect(menu.locator("option[value=heatmap]")).to_contain_text("isn't offered for a value whose data point is")
    expect(menu.locator("option[value=histogram]")).to_have_attribute("disabled", "")
    expect(menu.locator("option[value=scatter]")).not_to_have_attribute("disabled", "")


def test_a_vector_as_scatter_draws_one_element_against_another(viewer, new_page):
    name, = files(viewer, mock.tomography)
    page = new_page("Explore")
    frames(page, lambda: row(page, name).dblclick())
    panel = explore(page).locator(".panel").first
    panel.click(position={"x": 5, "y": 5})
    frames(page, lambda: explore(page).get_by_label("Plot type").first.select_option("scatter"))
    view = explore(page)
    expect(view.get_by_label("Horizontal element")).to_have_value("bloch.x")
    expect(view.get_by_label("Vertical element")).to_have_value("bloch.y")
    expect(view.get_by_label("Bloch vector", exact=True)).to_be_checked()          # its value, checked
    frames(page, lambda: view.get_by_label("Vertical element").select_option("bloch.z"))
    expect(view.get_by_label("Vertical element")).to_have_value("bloch.z")
    expect(view.locator(".panel-error, .explore-error")).to_have_count(0)
