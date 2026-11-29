"""What a plot type sets itself, marked in the forms (plan 28a fix X1): Kind.set_by_lbd (view
paths) and Kind.style_set_by_lbd (style paths), from the style catalogue. On the Figure page, for
the plot type in view, such a field reads "set by LBD for <type>: <why>" and has no input; on the
Styles page (a style is for every plot type) the field keeps its input and says which types set it."""

import mock_values as mock
from pageui import open_file, plot_type, section
from playwright.sync_api import Page, expect

from test_styles_page_e2e import open_styles


def figure_as(viewer, new_page, make, name: str, kind: str) -> Page:
    make(True).save(viewer.data / name)
    page = new_page("Figure")
    open_file(page, name)
    with page.expect_response(lambda r: "/api/render" in r.url and r.ok):
        plot_type(page).select_option(kind)
    return page


def test_a_matrix_s_limits_ticks_and_grid_are_set_by_lbd_on_the_figure_page(viewer, new_page):
    page = figure_as(viewer, new_page, mock.assignment_matrix, "17 assignment matrix.lbd", "matrix")
    body = page.locator(".tab-body:not([hidden])")
    axes = section(body, "Axes")
    limits_x = axes.get_by_role("group", name="Limits x")
    expect(limits_x).to_contain_text("set by LBD for Matrix:")
    expect(limits_x.locator("input")).to_have_count(0)
    ticks_x = axes.get_by_role("group", name="Ticks x")
    expect(ticks_x).to_contain_text("set by LBD for Matrix:")
    expect(ticks_x.locator("input")).to_have_count(0)
    grid = section(body, "Style").locator("[data-common=grid]")
    expect(grid).to_contain_text("set by LBD for Matrix: a grid would run through the cells")
    expect(grid.locator("select, input")).to_have_count(0)


def test_a_curve_s_fields_keep_their_inputs(viewer, new_page):
    page = figure_as(viewer, new_page, mock.rabi, "6 rabi.lbd", "curve")
    body = page.locator(".tab-body:not([hidden])")
    expect(section(body, "Axes").get_by_role("group", name="Limits x").locator("input")).to_have_count(2)
    grid = section(body, "Style").locator("[data-common=grid]")
    expect(grid.locator("select")).to_have_count(1)
    expect(body.locator("[data-set-by-lbd]")).to_have_count(0)


def test_the_bars_legend_place_is_set_by_lbd_on_the_figure_page(viewer, new_page):
    page = figure_as(viewer, new_page, mock.bars, "18 bars.lbd", "bars")
    body = page.locator(".tab-body:not([hidden])")
    axes = section(body, "Axes")                         # recheck R-6: the x limits and ticks the server refuses
    for row in ("Limits x", "Ticks x"):
        expect(axes.get_by_role("group", name=row)).to_contain_text("set by LBD for Bars:")
        expect(axes.get_by_role("group", name=row).locator("input")).to_have_count(0)
    expect(axes.get_by_role("group", name="Limits y").locator("input")).to_have_count(2)
    where = section(body, "Style").locator("[data-common=legend-where]")
    expect(where).to_contain_text("set by LBD for Bars:")
    expect(where.locator("select")).to_have_count(0)


def test_the_styles_page_says_which_plot_types_set_a_setting_and_keeps_its_input(cfg, viewer, new_page):
    page = new_page()
    open_styles(page)
    page.get_by_label("Search settings").fill("axes.grid")
    rc = page.locator(".style-form [data-rcparam='axes.grid']")
    expect(rc).to_contain_text("set by LBD for Matrix: a grid would run through the cells")
    expect(rc.locator("select")).to_have_count(1)
    common = page.locator(".style-form [data-common=grid]")
    expect(common).to_contain_text("set by LBD for Matrix:")
    expect(common.locator("select")).to_have_count(1)


def test_3d_bars_limits_and_ticks_are_set_by_lbd_on_the_figure_page(viewer, new_page):
    """Recheck R-6: the Figure page offered 3D bars' limits and ticks, which the server refuses."""
    page = figure_as(viewer, new_page, mock.density_matrix, "16 density matrix.lbd", "bars3d")
    axes = section(page.locator(".tab-body:not([hidden])"), "Axes")
    for row in ("Limits x", "Limits y", "Ticks x", "Ticks y"):
        expect(axes.get_by_role("group", name=row)).to_contain_text("set by LBD for 3D bars:")
        expect(axes.get_by_role("group", name=row).locator("input")).to_have_count(0)