"""The places a figure's look can grow by (plan 30, 0f), as the page learns them: GET /api/places
lists LBD's own entries and any registered later; Explore draws a value form registered later."""

import numpy as np
import pytest

import lbd
import lbd.plot as lp
from lbd.plot import value_forms
from lbd_viewer.explore import ExploreSession


@pytest.fixture()
def squared():
    value_forms.register(value_forms.ValueForm("test_squared", "Magnitude squared (test)",
                                               lambda z, axis: np.abs(z) ** 2, lambda text: f"|{text}|²"))
    yield
    value_forms.FORMS.pop("test_squared", None)


def test_the_places_list_lbds_own(client):
    places = client.get("/api/places").json()
    assert [f["name"] for f in places["value_forms"]] == list(lp.COMPLEX_MODES)
    assert next(f for f in places["value_forms"] if f["name"] == "iq")["kinds"] == ["scatter"]
    assert places["axis_formats"] == [{"name": "number", "title": "Number with unit prefix", "kinds": None}]
    assert places["additions"] == [] and places["plot_options"] == []


def test_a_value_form_registered_later_is_listed_and_shown_in_explore(squared, client, data_dir):
    assert {"name": "test_squared", "title": "Magnitude squared (test)", "kinds": None} in \
        client.get("/api/places").json()["value_forms"]
    d = lbd.Dataset(title="t")
    d.add_axis("f", [1.0, 2.0, 3.0])
    d.add_value("z", np.array([1 + 1j, 2 - 1j, 0.5j]), axes="f")
    path = d.save(data_dir / "z.lbd")
    s = ExploreSession(path, "z", {"complex": "test_squared"}, lp.load_style(), 400, 300, 1)
    try:
        s.render(None, None)
        assert np.allclose(s.ax.lines[0].get_ydata(), [2.0, 5.0, 0.25])
    finally:
        s.close()


def test_a_drawing_addition_registered_later_is_listed_and_drawn_by_the_figure(client, data_dir):
    from lbd.plot import additions
    from lbd_viewer import workers

    assert client.get("/api/places").json()["additions"] == []          # LBD has none of its own
    additions.register(additions.Addition("test_band", "Band (test)", lambda o: {"y": float(o["y"])},
                                          lambda fig, ax, model, d, spec, style, o: ax.axhline(o["y"], gid="band")))
    try:
        assert client.get("/api/places").json()["additions"] == [{"name": "test_band", "title": "Band (test)", "kinds": None}]
        d = lbd.Dataset(title="t")
        d.add_axis("f", [1.0, 2.0, 3.0])
        d.add_value("v", [1.0, 4.0, 2.0], axes="f")
        path = d.save(data_dir / "v.lbd")
        # what the Figure page's worker runs (here in this process, where the addition is registered)
        svg, resolved = workers.draw_figure(str(path), {"drawings": [{"type": "test_band", "options": {"y": 3}}]},
                                            lp.load_style(), "svg", True, "test", True, True, {})
        assert resolved["drawings"] == [{"type": "test_band", "options": {"y": 3.0}}] and b'id="band' in svg
    finally:
        additions.ADDITIONS.pop("test_band", None)
