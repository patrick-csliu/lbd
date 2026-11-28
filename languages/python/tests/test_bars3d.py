"""3D bars (lbd.plot.bars3d): the data of Matrix, a bar per cell."""

import matplotlib
import numpy as np
import pytest

import lbd
import lbd.plot as lp
from lbd.plot import bars3d, matrix, render
from matplotlib.backends.backend_agg import FigureCanvasAgg
from mpl_toolkits.mplot3d import proj3d


def grid(values, name="v", elements=None):
    values = np.asarray(values)
    d = lbd.Dataset(title="t")
    d.add_axis("a", np.arange(float(values.shape[0])), elements=elements)
    d.add_axis("b", np.arange(float(values.shape[1])), elements=elements)
    d.add_value(name, values, axes=["a", "b"])
    return d


def model_of(d, **spec):
    resolved = render.resolve_spec(d, {"kind": "bars3d", **spec})
    return bars3d.prepare(d, resolved, lp.load_style()), resolved


def drawn(d, **spec):
    fig = lp.plot(d, "bars3d", **spec)
    fig.canvas.draw()
    return fig, fig.axes[0]


def test_a_matrix_gives_one_bar_per_cell():
    d = grid(np.arange(6.0).reshape(2, 3))
    m, spec = model_of(d, x="b", y="a")
    assert np.array_equal(m.z, matrix.read_grid(d, spec, lp.load_style()).blocks[0].z)
    points = lbd.Dataset(title="t")
    points.add_axis("s", [0.0, 1.0])
    points.add_value("c", np.arange(8.0).reshape(2, 2, 2), axes="s", shape=(2, 2), elements=[["I", "Q"], ["I", "Q"]])
    m2, _ = model_of(points, values="c", index={"s": 1})
    assert m2.z.tolist() == [[4.0, 5.0], [6.0, 7.0]]
    fig = lp.plot(d, "bars3d", x="b", y="a")
    assert len(fig.axes[0].collections) >= 6


def test_labels_are_the_elements_at_the_bar_centres():
    _, ax = drawn(grid(np.ones((3, 3)), elements=["g", "e", "f"]), x="b", y="a")
    assert ax.get_xticks().tolist() == [0.0, 1.0, 2.0]
    assert [t.get_text() for t in ax.get_xticklabels()] == ["g", "e", "f"]
    labels = dict(zip(ax.get_yticks(), (t.get_text() for t in ax.get_yticklabels())))
    assert labels[2.0] == "g"                               # row 0 at the back: far along y


def test_negative_bars_go_down_and_zero_is_in_the_limits():
    m, _ = model_of(grid([[1.0, 2.0], [3.0, 4.0]]))
    assert m.zlim[0] == 0.0
    m, _ = model_of(grid([[-1.0, -2.0], [-3.0, -4.0]]))
    assert m.zlim == (-4.0, 0.0)
    _, ax = drawn(grid([[-1.0, 2.0], [3.0, 4.0]]))
    assert ax.get_zlim()[0] < 0 < ax.get_zlim()[1]


def test_empty_cells_have_no_bar():
    d = grid([[1.0, np.nan], [np.nan, np.nan]])
    with pytest.warns(render.RenderWarning, match="3 cells are empty"):
        fig = lp.plot(d, "bars3d")
    m, _ = model_of(d)
    assert m.note == "3 cells are empty"
    assert len(fig.axes[0].collections) == 1


def test_above_64_is_refused_with_the_reason():
    d = grid(np.ones((65, 2)))
    text = "3D bars show at most 64 × 64 cells; this has 65 × 2. Use Matrix."
    assert bars3d.fits(render.flat(d), "v") == text
    with pytest.raises(render.RenderError, match="at most 64 × 64"):
        render.resolve_spec(d, {"kind": "bars3d"})
    assert bars3d.fits(render.flat(grid(np.ones((64, 64)))), "v") is None


ANGLES = [(35, -50), (35, 130), (20, 40), (60, -140)]


def drawn_model(d, **spec):
    resolved = render.resolve_spec(d, {"kind": "bars3d", **spec})
    style = lp.load_style()
    m = bars3d.prepare(d, resolved, style)
    fig = render.new_figure(style)
    FigureCanvasAgg(fig)
    bars3d.draw(fig, bars3d.make_axes(fig, m), m, d, resolved, style)
    fig.canvas.draw()
    return fig, m


@pytest.mark.parametrize("elev,azim", ANGLES)
def test_bars_are_drawn_far_to_near(elev, azim):
    _, m = drawn_model(grid(np.arange(16.0).reshape(4, 4) + 1), kwargs={"view_init": {"elev": elev, "azim": azim}})
    a = m.axes[0]
    x, y = (v.ravel() for v in np.meshgrid(m.x, m.y))
    depth = proj3d.proj_transform(x, y, np.zeros(16), a.get_proj())[2]
    ranks = [bar.get_zorder() for bar in m.bars[0]]
    assert sorted(ranks) == list(range(1, 17))
    assert [depth[k] for k in np.argsort(ranks)] == sorted(depth, reverse=True)


def test_the_order_follows_a_new_angle():
    fig, m = drawn_model(grid(np.ones((3, 3))))
    before = [bar.get_zorder() for bar in m.bars[0]]
    bars3d.set_angle(fig, 35, 130, 1.0)
    fig.canvas.draw()
    assert [bar.get_zorder() for bar in m.bars[0]] != before


def test_a_near_tall_bar_hides_a_far_one():
    """Seen from the front, a tall bar near the viewer covers the low bar behind it."""
    fig, m = drawn_model(grid([[1.0, 1.0], [10.0, 1.0]]), kwargs={"view_init": {"elev": 15, "azim": -90}})
    a = m.axes[0]
    picture = np.asarray(fig.canvas.buffer_rgba())
    x, y, _ = proj3d.proj_transform(0.0, 1.0, 1.0, a.get_proj())       # the far bar's top
    px, py = a.transData.transform((x, y))
    got = picture[picture.shape[0] - 1 - int(py), int(px), :3] / 255
    tall, low = (m.bars[0][k].get_facecolor()[0][:3] for k in (2, 0))
    assert np.abs(got - tall).sum() < np.abs(got - low).sum()


def test_the_quick_picture_is_the_same_bars():
    _, m = drawn_model(grid(np.arange(33.0 * 33).reshape(33, 33)))
    a = m.axes[0]
    assert m.quick[0] is not None and not m.quick[0].get_visible()
    limits = a.get_xlim(), a.get_ylim(), a.get_zlim()
    bars3d.set_draft(m, True)
    assert m.quick[0].get_visible() and not m.bars[0][0].get_visible()
    assert (a.get_xlim(), a.get_ylim(), a.get_zlim()) == limits
    bars3d.set_draft(m, False)
    assert m.bars[0][0].get_visible()
    assert drawn_model(grid(np.ones((4, 4))))[1].quick == [None]        # few bars are quick anyway


def complex_grid():
    d = lbd.Dataset(title="t")
    d.add_axis("a", [0.0, 1.0])
    d.add_axis("b", [0.0, 1.0])
    d.add_value("rho", [[1 + 0j, 1j], [-1 + 0j, -1j]], axes=["a", "b"], label="ρ")
    return d


def test_complex_starts_as_re_and_im_with_one_scale():
    fig, m = drawn_model(complex_grid(), values="rho")
    assert [p.title for p in m.panels] == ["Re", "Im"] and len(m.axes) == 2
    assert m.axes[0].get_zlim() == m.axes[1].get_zlim()
    assert m.zlim == (-1.0, 1.0)
    assert sum(hasattr(a, "get_proj") for a in fig.axes) == 2


def test_both_panels_share_the_angle():
    fig, m = drawn_model(complex_grid(), values="rho")
    bars3d.set_angle(fig, 20, 70, 1.5)
    assert [(a.elev, a.azim) for a in m.axes] == [(20, 70), (20, 70)]


def test_phase_colours_cover_minus_pi_to_pi():
    _, m = drawn_model(complex_grid(), values="rho", complex="abs_phase")
    assert len(m.panels) == 1 and np.allclose(m.panels[0].height, 1)
    assert (m.norm.vmin, m.norm.vmax) == (-np.pi, np.pi) and m.cmap == "twilight"
    got = bars3d._bar_colours(m, m.panels[0])
    twilight = matplotlib.colormaps["twilight"]
    for (i, j), phase in {(0, 0): 0.0, (0, 1): np.pi / 2, (1, 1): -np.pi / 2}.items():
        assert np.allclose(got[i, j], twilight((phase + np.pi) / (2 * np.pi)), atol=0.01)
    assert np.allclose(got[1, 0], twilight(1.0), atol=0.01)


def test_a_usual_complex_choice_gives_one_panel():
    _, m = drawn_model(complex_grid(), values="rho", complex="real")
    assert len(m.panels) == 1 and m.panels[0].height.tolist() == [[1.0, 0.0], [-1.0, 0.0]]


def test_the_plot_stays_in_the_middle_of_its_box():
    _, m = drawn_model(grid(np.ones((3, 3))))
    assert m.axes[0].get_anchor() == "C"


def test_a_script_draws_3d_bars(tmp_path):
    grid(np.arange(9.0).reshape(3, 3) + 1).save(tmp_path / "m.lbd")
    style = lp.load_style()
    spec = {"kind": "bars3d", "kwargs": {"view_init": {"elev": 20, "azim": 10}}}
    svg, resolved = render.render_file(tmp_path / "m.lbd", spec, style, "svg")
    png, _ = render.render_file(tmp_path / "m.lbd", spec, style, "png")
    assert b"<svg" in svg[:400] and png[:4] == b"\x89PNG"
    assert resolved["kwargs"] == {"view_init": {"elev": 20, "azim": 10}}


def test_the_saved_view_keeps_the_angle(tmp_path):
    d = grid(np.ones((3, 3)))
    d.plot = {"kind": "bars3d", "kwargs": {"view_init": {"elev": 12, "azim": 34}, "set_box_aspect": {"zoom": 1.5}}}
    d.save(tmp_path / "m.lbd")
    back = lbd.load(tmp_path / "m.lbd")
    fig = lp.plot(back)
    assert (fig.axes[0].elev, fig.axes[0].azim) == (12, 34)


def test_a_figure_is_always_the_ordered_picture():
    fig = lp.plot(grid(np.ones((33, 33))), "bars3d")
    ax = fig.axes[0]
    shown = [c for c in ax.collections if c.get_visible()]
    assert len(shown) == 33 * 33                            # never the quick one


def test_an_axes_of_your_own_is_refused_with_the_reason():
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots()
    with pytest.raises(render.RenderError, match="figure of their own"):
        lp.plot(grid(np.ones((2, 2))), "bars3d", ax=ax)
    plt.close(fig)


def test_a_wrong_angle_says_what_is_wrong():
    with pytest.raises(render.RenderError, match=r"kwargs.view_init.elev: a number up to 360, not 400"):
        render.resolve_spec(grid(np.ones((2, 2))), {"kind": "bars3d", "kwargs": {"view_init": {"elev": 400}}})


SMALL = {"rcparams": {"figure.figsize": [85 / 25.4, 64 / 25.4]}}


def drawn_texts(fig):
    """The window boxes of every text the figure really draws (a 3D axes keeps tick labels it skips)."""
    from matplotlib.text import Text

    shown, draw = [], Text.draw

    def recording(self, renderer):
        draw(self, renderer)
        if self.get_visible() and self.get_text().strip():
            shown.append((self.get_text(), self.get_window_extent(renderer)))

    Text.draw = recording
    try:
        fig.canvas.draw()
    finally:
        Text.draw = draw
    return shown


def overlapping(shown):
    return [(a, b) for k, (a, ba) in enumerate(shown) for b, bb in shown[k + 1:] if ba.overlaps(bb)]


def labelled_grid(n=8):
    d = lbd.Dataset(title="t")
    d.add_axis("rows", np.arange(float(n)), unit="V", label="Gate voltage")
    d.add_axis("cols", np.arange(float(n)), unit="Hz", label="Drive frequency")
    d.add_value("v", np.arange(float(n * n)).reshape(n, n), axes=["rows", "cols"], unit="A", label="Current")
    return d


def complex_labelled(n=8):
    d = lbd.Dataset(title="t")
    names = [f"s{k:03b}" for k in range(n)]
    d.add_axis("a", np.arange(float(n)), elements=names)
    d.add_axis("b", np.arange(float(n)), elements=names)
    rho = np.exp(1j * np.add.outer(np.arange(n), np.arange(n))) / n
    d.add_value("rho", rho, axes=["a", "b"], label="ρ")
    return d


@pytest.mark.parametrize("data,complex_", [(labelled_grid, None), (complex_labelled, "re_im"),
                                           (complex_labelled, "abs_phase")])
def test_no_texts_overlap_at_a_small_size(data, complex_):
    spec = {"complex": complex_} if complex_ else {}
    fig = lp.plot(data(), "bars3d", style=SMALL, **spec)
    shown = drawn_texts(fig)
    assert len(shown) > 6
    assert overlapping(shown) == []


def plots(fig):
    return [a for a in fig.axes if hasattr(a, "get_proj")]


def test_re_and_im_are_stacked_in_a_narrow_figure():
    fig = lp.plot(complex_labelled(), "bars3d", style=SMALL, complex="re_im")
    fig.canvas.draw()
    top, bottom = (a.get_position() for a in plots(fig))
    assert top.y0 >= bottom.y1 - 1e-9
    wide = lp.plot(complex_labelled(), "bars3d", style={"rcparams": {"figure.figsize": [200 / 25.4, 64 / 25.4]}})
    wide.canvas.draw()
    left, right = (a.get_position() for a in plots(wide))
    assert right.x0 >= left.x1 - 1e-9


def test_the_colour_bar_is_beside_the_plots():
    fig = lp.plot(complex_labelled(), "bars3d", style=SMALL, complex="abs_phase")
    fig.canvas.draw()
    plot, = plots(fig)
    bar, = (a for a in fig.axes if not hasattr(a, "get_proj"))
    assert bar.get_window_extent().x0 >= plot.get_tightbbox().x1 - 1


def test_the_heights_colour_map_is_image_cmap_and_bars3d_has_none_of_its_own():
    """D9 (28a recheck R-7): one home for the heights' colour map, image.cmap (for one figure, the
    file's own style's); lbd.bars3d.cmap is an unknown setting like any other."""
    from lbd.plot.style import StyleError, from_dict

    d = grid(np.arange(6.0).reshape(2, 3))
    resolved = render.resolve_spec(d, {"kind": "bars3d"})
    assert bars3d.prepare(d, resolved, from_dict({"rcparams": {"image.cmap": "magma"}})).cmap == "magma"
    with pytest.raises(StyleError, match=r"lbd\.bars3d\.cmap"):
        from_dict({"lbd_style": 4, "lbd": {"bars3d": {"cmap": "magma"}}})
    with pytest.warns(lbd.LBDWarning, match=r"lbd\.bars3d\.cmap"):
        stored = from_dict({"lbd_style": 4, "lbd": {"bars3d": {"cmap": "magma"}}}, unknown="warn")
    assert stored.lbd.bars3d.phase_cmap == "twilight"
