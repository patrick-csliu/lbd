"""Plugins' drawing parts in the viewer (plan 30, 3c), with LBD's test plugin loaded for development:
a figure whose view uses the demo's plot type is drawn by the plugin drawing worker, and the picture,
the export and `lp.plot` (after `lbd.plugins.use`) are the same figure; the server lists the parts
of the plugins that are on (plot type menu, places) from their manifests, without their code; a
plugin turned off: its parts are said and not drawn, its drawing worker ended; previews never load
a plugin."""

import re
import sys
import warnings

import numpy as np
import pytest
from fastapi.testclient import TestClient

import lbd
import lbd.plot as lp
from lbd_viewer import plugin_draw
from lbd_viewer.server import AppState, create_app

from plugin_helpers import REPO, TEST_PLUGINS

DEMO = TEST_PLUGINS / "lbd-demo"
POLAR = {"kind": "lbd-demo:polar", "values": ["z"], "x": "f", "lbd": {"lbd-demo:polar": {"unit_circle": True}},
         "plugins": {"lbd-demo": "0.1.0"}}


@pytest.fixture()
def viewer(cfg, data_dir):
    state = AppState(cfg, token="t")
    state.plugins.use_options(dev_folders=[DEMO])
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    client.post("/api/roots", json={"path": str(data_dir)}).raise_for_status()
    yield client, state
    state.close()
    assert plugin_draw._shared is None                    # the drawing workers ended with the viewer
    from lbd.plot import plugin_parts

    assert plugin_parts.PLUGINS == {}                    # and the parts declared here taken out


@pytest.fixture()
def polar_file(data_dir):
    d = lbd.Dataset(title="polar")
    d.add_axis("f", np.linspace(1.0, 2.0, 5), unit="Hz", label="Frequency")
    d.add_axis("p", [0.0, 1.0, 2.0], unit="dBm", label="Power")
    d.add_value("z", (np.arange(15.0) + 1j * np.arange(15.0)[::-1]).reshape(5, 3), axes=["f", "p"], unit="V")
    d.plot = POLAR
    return d.save(data_dir / "polar.lbd")


def drawn(svg: str, gid: str) -> int:
    return len(re.findall(rf'<g id="{gid}(_\d+)?"', svg))


def test_the_picture_the_export_and_lp_plot_are_one_figure(viewer, polar_file, tmp_path, monkeypatch):
    client, _ = viewer
    r = client.post("/api/render", json={"path": str(polar_file)})
    r.raise_for_status()
    picture = r.json()
    assert picture["spec"]["kind"] == "lbd-demo:polar" and picture["spec"]["plugins"] == {"lbd-demo": "0.1.0"}
    assert not [w for w in picture["warnings"] if "lbd-demo" in w]
    assert drawn(picture["svg"], "lbd-demo-polar") == 3 and drawn(picture["svg"], "lbd-demo-unit-circle") == 1
    assert [p[0] for p in plugin_draw.shared().processes()] == ["lbd-demo"]     # its drawing worker drew it
    export = client.post("/api/export", json={"path": str(polar_file), "format": "svg"})
    export.raise_for_status()
    assert drawn(export.text, "lbd-demo-polar") == 3 and drawn(export.text, "lbd-demo-unit-circle") == 1

    # a script: lbd.plugins.use, then lp.plot draws the same figure
    sys.path.insert(0, str(REPO / "languages" / "python" / "tests"))
    try:
        from plugins_helpers import install_copy
    finally:
        sys.path.pop(0)
    monkeypatch.syspath_prepend(str(install_copy(DEMO, tmp_path / "site")))
    from lbd.plot import plugin_parts
    from lbd.plugins import using

    monkeypatch.setattr(using, "_USED", {})
    monkeypatch.setattr(using, "_HOOKS", {})
    declared = dict(plugin_parts.PLUGINS)
    import lbd.plugins

    lbd.plugins.use("lbd-demo")
    try:
        fig = lp.plot(lbd.load(polar_file))
        from lbd.plot import render

        script = render.figure_bytes(fig, lp.default_style(), "svg", False, {}).decode()
        assert fig.axes[0].name == "polar"
        assert drawn(script, "lbd-demo-polar") == 3 and drawn(script, "lbd-demo-unit-circle") == 1
        same = [re.findall(r'<g id="lbd-demo-polar(?:_\d+)?">\s*<path d="([^"]*)"', svg)
                for svg in (export.text, script)]
        assert same[0] == same[1] and len(same[0]) == 3          # the same lines, point for point
    finally:
        plugin_parts.remove("lbd-demo")
        for pid, (name, version) in declared.items():     # the viewer's own declaration, as it was
            plugin_parts.PLUGINS[pid] = (name, version)
        for m in [m for m in sys.modules if m.startswith("lbd_demo")]:
            del sys.modules[m]


def test_the_server_lists_the_parts_of_plugins_that_are_on(viewer, polar_file):
    client, _ = viewer
    kinds = {k["name"]: k for k in client.post("/api/kinds", json={"path": str(polar_file)}).json()["kinds"]}
    polar = kinds["lbd-demo:polar"]
    assert polar["title"] == "Polar (demo)" and polar["figure"] and not polar["explore"] and polar["why"] is None
    places = client.get("/api/places").json()
    assert {"name": "lbd-demo:mean_line", "title": "Mean line (demo)", "kinds": ["curve"]} in places["additions"]
    assert {"name": "lbd-demo:degrees", "title": "Degrees (demo)", "kinds": None} in places["axis_formats"]
    assert {"name": "lbd-demo:baseline", "title": "Baseline (demo)", "kinds": ["curve"]} in places["plot_options"]
    assert "lbd_demo.drawing" not in sys.modules                 # from its manifest: none of its code here


def test_a_plugin_turned_off_is_said_and_its_parts_not_drawn(viewer, polar_file):
    client, _ = viewer
    client.post("/api/render", json={"path": str(polar_file)}).raise_for_status()
    client.post("/api/plugins/lbd-demo/off").raise_for_status()
    assert plugin_draw.shared().processes() == []                  # its drawing worker ended
    r = client.post("/api/render", json={"path": str(polar_file)}).json()
    said = [w for w in r["warnings"] if "lbd-demo:polar" in w]
    assert len(said) == 1 and ("the plot type 'lbd-demo:polar' comes from lbd-demo 0.1.0, which isn't loaded here; "
                               "the figure is drawn without the saved view (add it or turn it on in Settings → "
                               "Plugins to draw it)") in said[0]
    assert r["spec"]["kind"] != "lbd-demo:polar" and drawn(r["svg"], "lbd-demo-polar") == 0
    assert "lbd-demo:polar" not in {k["name"] for k in client.post("/api/kinds", json={"path": str(polar_file)}).json()["kinds"]}
    assert lbd.load(polar_file).plot["kind"] == "lbd-demo:polar"            # the file is not changed


def test_a_preview_never_loads_a_plugin(viewer, polar_file):
    client, state = viewer
    state.preview_processes = False
    from lbd_viewer import previews

    assert not previews.uses_saved_view(lbd.info(polar_file))       # previewed without its saved view
    picture = previews.draw_automatic(polar_file, lp.default_style())
    assert picture[:4] == b"RIFF"
    assert plugin_draw._shared is None or plugin_draw.shared().processes() == []
    assert "lbd_demo.drawing" not in sys.modules
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        assert lbd.load(polar_file).plot["kind"] == "lbd-demo:polar"


def test_explore_opens_a_file_whose_saved_view_is_a_plugins_plot_type(viewer, polar_file):
    """Explore shows LBD's own plot types only: such a file opens with one of them, never with the
    plugin's code (nothing of a plugin runs in the server)."""
    client, _ = viewer
    r = client.post("/api/explore", json={"path": str(polar_file), "width": 300, "height": 200})
    assert r.status_code == 200, r.text
    assert r.json()["spec"]["kind"] in ("curve", "heatmap")
    assert "lbd_demo.drawing" not in sys.modules


def test_the_styles_page_lists_the_demos_preset_and_previews_its_drawing(viewer):
    """The demo's preset is listed with the plugin's name where "built-in" shows; Show every part
    draws a sample with the demo's drawing addition and plot options, in its drawing worker."""
    client, _ = viewer
    listed = {s["name"]: s for s in client.get("/api/styles").json()}
    assert listed["lbd-demo.print"]["builtin"] and listed["lbd-demo.print"]["plugin"] == "LBD Demo"
    assert "plugin" not in listed["default"]
    detail = client.get("/api/styles/lbd-demo.print").json()
    assert detail["plugin"] == "LBD Demo" and detail["preset"]["rcparams"]["font.size"] == 7
    view = {"drawings": [{"type": "lbd-demo:mean_line", "options": {}}],
            "lbd": {"curve": {"plugins": {"lbd-demo:baseline": {}}}}}
    r = client.post("/api/style-preview", json={"sample": "curves", "style": {}, "view": view})
    assert r.status_code == 200, r.text
    svg = r.json()["svg"]
    assert drawn(svg, "lbd-demo-mean") == 1 and drawn(svg, "lbd-demo-baseline") == 1
    assert [p[0] for p in plugin_draw.shared().processes()] == ["lbd-demo"]
    plain = client.post("/api/style-preview", json={"sample": "curves", "style": {}}).json()["svg"]
    assert drawn(plain, "lbd-demo-mean") == 0
    client.post("/api/plugins/lbd-demo/off").raise_for_status()
    assert "lbd-demo.print" not in {s["name"] for s in client.get("/api/styles").json()}
