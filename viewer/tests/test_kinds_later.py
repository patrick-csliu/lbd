"""A plot type registered after LBD's own (plan 30, 0a: plot-type lists that can grow, as a plugin's
will be): listed by `/api/kinds` with its page row, shown in Explore through its own class, drawn
by the Figure page's drawing."""

import numpy as np
import pytest

import lbd
import lbd.plot as lp
from lbd.plot import kinds as plot_kinds
from lbd_viewer import explore, kinds, workers
from lbd_viewer.explore import ExploreSession


class Later(kinds.Interaction):
    """Explore's class of the test type: drawn once by the type itself, no cursors."""

    name = kind = "later"
    cursor_types = ()
    log_x = False

    def setup(self):
        s = self.s
        plot_kinds.KINDS["later"].draw(s.fig, s.ax, s.model, s.data, s.spec, s.style)

    def limits(self):
        box = self.s.ax.dataLim
        return (box.x0, box.x1), (box.y0, box.y1)

    def picture(self, pxe, pye, stat, draft, w, h):
        return "", False


@pytest.fixture()
def later():
    curve = plot_kinds.KINDS["curve"]
    plot_kinds.register(plot_kinds.Kind("later", "Later", curve.fits, curve.resolve, curve.prepare, curve.draw,
                                        curve.applies))
    kinds.register(Later)
    yield
    plot_kinds.KINDS.pop("later", None)
    kinds.REGISTERED.remove(Later)


@pytest.fixture()
def path(data_dir):
    d = lbd.Dataset(title="t")
    d.add_axis("a", [1.0, 2.0, 3.0])
    d.add_axis("b", [1.0, 2.0])
    d.add_value("v", np.arange(6.0).reshape(3, 2), axes=["a", "b"])
    return d.save(data_dir / "later.lbd")


def test_it_is_listed_with_its_page_row(later, client, path):
    by_name = {k["name"]: k for k in client.post("/api/kinds", json={"path": str(path), "spec": {}}).json()["kinds"]}
    k = by_name["later"]
    assert k["title"] == "Later" and k["explore"] and k["figure"] and k["values"] == ["v"]
    assert k["row"] == {"cursor_types": [], "strips": None, "syncs": True, "axes": "2d", "scales": ["y"], "find": False}
    assert "later" in explore.KINDS
    # LBD's own: as before, with their rows
    assert by_name["histogram"]["explore"] and not by_name["histogram"]["figure"]
    assert by_name["curve"]["row"]["cursor_types"] == ["cross", "vertical", "horizontal"]
    assert by_name["heatmap"]["row"]["strips"] == "cuts" and by_name["bars3d"]["row"]["axes"] == "3d"


def test_without_an_explore_class_explore_says_so(client, path):
    curve = plot_kinds.KINDS["curve"]
    plot_kinds.register(plot_kinds.Kind("later", "Later", curve.fits, curve.resolve, curve.prepare, curve.draw,
                                        curve.applies))
    try:
        k = next(k for k in client.post("/api/kinds", json={"path": str(path)}).json()["kinds"] if k["name"] == "later")
        assert not k["explore"] and k["row"] is None
        with pytest.raises(explore.ExploreError, match="Explore can't show Later plots yet"):
            ExploreSession(path, "v", {"kind": "later", "x": "a"}, lp.load_style(), 400, 300, 1)
    finally:
        plot_kinds.KINDS.pop("later", None)


def test_explore_shows_it_through_its_class(later, path):
    s = ExploreSession(path, "v", {"kind": "later", "x": "a"}, lp.load_style(), 400, 300, 1)
    try:
        assert isinstance(s.view, Later) and s.base_kind == "later"
        picture, meta = s.render(None, None)
        assert picture and len(s.ax.lines) == 2
    finally:
        s.close()


def test_the_figure_drawing_draws_it(later, path):
    """What the Figure page's worker runs (here in this process, where the type is registered)."""
    svg, resolved = workers.draw_figure(str(path), {"kind": "later", "x": "a"}, lp.load_style(), "svg", True,
                                        "test", True, True, {})
    assert resolved["kind"] == "later" and svg.startswith(b"<?xml")


def test_a_class_is_registered_once(later):
    with pytest.raises(ValueError, match="twice"):
        kinds.register(Later)
