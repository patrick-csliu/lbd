"""Plugins' drawing parts in the viewer (plan 30, 3c), with LBD's test plugin loaded for development:
a figure whose view uses the demo's plot type is drawn by the plugin drawing worker, and the picture,
the export and `lp.plot` (after `lbd.plugins.use`) are the same figure; the server lists the parts
of the plugins that are on (plot type menu, places) from their manifests, without their code; a
plugin turned off: its parts are said and not drawn, its drawing worker ended; previews never load
a plugin."""

import json
import re
import sys
import time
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
RECORD = {"lbd-demo": {"version": "0.1.0", "name": "LBD Demo", "homepage": "https://example.org/lbd-demo",
                       "parts": {"lbd-demo:polar": {"title": "Polar (demo)", "fallback": "curve"}}}}
POLAR = {"kind": "lbd-demo:polar", "values": ["z"], "x": "f", "lbd": {"lbd-demo:polar": {"unit_circle": True}},
         "plugins": RECORD}


def no_demo_code() -> bool:
    """Nothing of the demo's code is imported in this process (its package or any module of it)."""
    return not any(m == "lbd_demo" or m.startswith("lbd_demo.") for m in sys.modules)


@pytest.fixture()
def viewer(cfg, data_dir):
    for m in [m for m in sys.modules if m == "lbd_demo" or m.startswith("lbd_demo.")]:
        del sys.modules[m]                                # a fresh start: another test's script may have used it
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


def test_a_plugin_whose_parts_cant_be_registered_breaks_nothing(viewer, polar_file, monkeypatch):
    """Review 30e #1: registering one plugin's drawing parts fails (here its plot options): every
    page still loads, that plugin's drawing parts are left out (none half registered) and said in
    its log and LBD's, the plugin stays on; once it registers, its parts are offered."""
    client, state = viewer
    from lbd.plot import kinds, plugin_parts
    from lbd_viewer import plugin_log

    def refuse(option):
        raise ValueError(f"options of {option.owner!r} on plot type {option.kind!r} are registered twice")

    monkeypatch.setattr(kinds, "register_option", refuse)
    for route in ("/api/state", "/api/places", "/api/styles"):
        assert client.get(route).status_code == 200, route
    places = client.get("/api/places").json()
    assert not [p for key in ("additions", "axis_formats", "plot_options") for p in places[key]
                if isinstance(p, dict) and str(p.get("name", "")).startswith("lbd-demo")]
    assert "lbd-demo:polar" not in rnd_kinds() and "lbd-demo" not in plugin_parts.PLUGINS
    assert "lbd-demo.print" not in {s["name"] for s in client.get("/api/styles").json()}
    r = client.post("/api/render", json={"path": str(polar_file)})
    assert r.status_code == 200 and any("(not here)" in w for w in r.json()["warnings"])
    assert [p["on"] for p in client.get("/api/plugins").json()["plugins"] if p["id"] == "lbd-demo"] == [True]
    lines = [line["text"] for line in plugin_log.read(plugin_log.path_of(state.plugins.folder, "lbd-demo"))]
    said = [t for t in lines if "its drawing parts can't be offered" in t]
    assert len(said) == 1 and "registered twice" in said[0] and "It is a problem in the plugin" in said[0]
    everything = client.get("/api/output", params={"view": "all"}).json()["lines"]
    assert len([x for x in everything if "its drawing parts can't be offered" in x["text"]]) == 1   # LBD's copy: a record
    monkeypatch.undo()
    client.post("/api/plugins/lbd-demo/off").raise_for_status()
    client.post("/api/plugins/lbd-demo/on").raise_for_status()
    assert client.get("/api/places").status_code == 200
    assert "lbd-demo:polar" in rnd_kinds() and ("curve", "lbd-demo:baseline") in kinds.PLOT_OPTIONS


def rnd_kinds():
    from lbd.plot import kinds

    return set(kinds.KINDS)


DAMAGED = [{"lbd_view": 2, "kind": "curve", "values": ["v"], "drawings": 5},
           {"lbd_view": 2, "kind": "curve", "values": ["v"], "drawings": "lbd-demo:mean_line"},
           {"lbd_view": 2, "kind": "curve", "values": ["v"], "lbd": 5},
           {"lbd_view": 2, "kind": "curve", "values": ["v"], "lbd": {"curve": {"axis_formats": [1], "plugins": 3}}}]


@pytest.mark.parametrize("no_plugins", [False, True])
def test_a_damaged_saved_view_draws_as_before_plugins(cfg, data_dir, tmp_path, no_plugins):
    """Review 30e #2, the global rule: a damaged saved view (and every saved view of the mock data's
    Broken/) draws on the Figure page and previews as before plan 30, with or without plugins
    (--no-plugins): a note, never a failure of LBD."""
    import mock_broken
    from lbd_viewer import previews

    state = AppState(cfg, token="t")
    state.preview_processes = False
    state.plugins.use_options(no_plugins=no_plugins)
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    client.post("/api/roots", json={"path": str(data_dir)}).raise_for_status()
    try:
        files = []
        for i, spec in enumerate(DAMAGED):
            d = lbd.Dataset(title=f"damaged {i}")
            d.add_axis("t", np.linspace(0, 1, 10), unit="s")
            d.add_value("v", np.arange(10.0), axes="t", unit="V")
            d.plot = spec
            files.append(d.save(data_dir / f"damaged{i}.lbd"))
        r = client.post("/api/render", json={"path": str(files[0])})
        assert r.status_code == 200 and any("drawings must be a list" in w for w in r.json()["warnings"]), r.text
        if not no_plugins:
            mock_broken.write_saved_views(data_dir)
            files += sorted((data_dir / "saved-views").glob("*.lbd"))
        for p in files:
            r = client.post("/api/render", json={"path": str(p)})
            assert r.status_code < 500, (p.name, r.text)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                header = lbd.info(p)
                previews.uses_saved_view(header)              # never raises
                if len([v for v in header.values.values() if len(v.shape) > 0]):
                    assert previews.draw_automatic(p, lp.default_style())[:4] == b"RIFF", p.name
    finally:
        state.close()


def test_the_picture_the_export_and_lp_plot_are_one_figure(viewer, polar_file, tmp_path, monkeypatch):
    client, _ = viewer
    r = client.post("/api/render", json={"path": str(polar_file)})
    r.raise_for_status()
    picture = r.json()
    assert picture["spec"]["kind"] == "lbd-demo:polar" and picture["spec"]["plugins"] == RECORD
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
    assert polar["title"] == "Polar (demo)" and polar["figure"] and polar["explore"] and polar["why"] is None
    places = client.get("/api/places").json()
    assert {"name": "lbd-demo:mean_line", "title": "Mean line (demo)", "kinds": ["curve"]} in places["additions"]
    assert {"name": "lbd-demo:degrees", "title": "Degrees (demo)", "kinds": None} in places["axis_formats"]
    assert {"name": "lbd-demo:baseline", "title": "Baseline (demo)", "kinds": ["curve"]} in places["plot_options"]
    assert no_demo_code()                 # from its manifest: none of its code here


def test_a_plugin_turned_off_is_said_and_its_type_drawn_as_its_fallback(viewer, polar_file):
    """Plan 35 §19a.1-2: the figure is drawn as the plot type's fallback with the view's settings,
    the words say what is missing and where to get it, and `drawn_as` gives the page its mark."""
    client, _ = viewer
    client.post("/api/render", json={"path": str(polar_file)}).raise_for_status()
    client.post("/api/plugins/lbd-demo/off").raise_for_status()
    assert plugin_draw.shared().processes() == []                  # its drawing worker ended
    r = client.post("/api/render", json={"path": str(polar_file)}).json()
    said = [w for w in r["warnings"] if "Polar (demo)" in w]
    words = ("This view uses the plot type 'Polar (demo)' of the plugin LBD Demo 0.1.0, which is turned off. "     # F-3219
             "Drawn as Curves instead (turn it on in Settings → Plugins to draw it).")
    assert len(said) == 1 and words in said[0]
    assert r["spec"]["kind"] == "curve" and drawn(r["svg"], "lbd-demo-polar") == 0 and r["svg"].startswith("<?xml")
    assert r["spec"]["drawn_as"] == {"kind": "curve", "title": "Curves", "type": "lbd-demo:polar", "type_title": "Polar (demo)",
                                     "needs": "LBD Demo 0.1.0", "words": words, "off": "lbd-demo"}
    again = client.post("/api/render", json={"path": str(polar_file), "spec": r["spec"]}).json()      # the page sends it back
    assert again["spec"]["kind"] == "curve" and again["spec"]["drawn_as"]["needs"] == "LBD Demo 0.1.0"
    title = {**again["spec"], "axes": {**again["spec"].get("axes", {}), "title": "Changed here"}}
    client.put("/api/file/plot", json={"path": str(polar_file), "spec": title,                       # Save view, as
                                       "drawn_as": again["spec"]["drawn_as"]["type"]}).raise_for_status()  # the page marks it
    saved = lbd.load(polar_file).plot
    assert saved["kind"] == "lbd-demo:polar" and saved["axes"]["title"] == "Changed here"     # still the plugin's type
    assert saved["plugins"] == RECORD and saved["lbd"]["lbd-demo:polar"] == {"unit_circle": True}
    assert "lbd-demo:polar" not in {k["name"] for k in client.post("/api/kinds", json={"path": str(polar_file)}).json()["kinds"]}
    assert lbd.load(polar_file).plot["kind"] == "lbd-demo:polar"            # the file is not changed


def test_save_view_keeps_the_plugins_type_only_as_the_page_says(viewer, polar_file):
    """Safety review 8: Save view saves a plugin's plot type drawn as its fallback as that type only
    when the page says the figure is drawn so (`drawn_as`); a view of the fallback type sent without
    it is saved as given, plain, its record without the plot type (it draws unmarked after). A
    `drawn_as` the view isn't drawn as is refused."""
    client, _ = viewer
    client.post("/api/plugins/lbd-demo/off").raise_for_status()
    spec = client.post("/api/render", json={"path": str(polar_file)}).json()["spec"]
    assert spec["drawn_as"]["type"] == "lbd-demo:polar"
    r = client.put("/api/file/plot", json={"path": str(polar_file), "spec": spec, "drawn_as": "lbd-demo:other"})
    assert r.status_code == 400 and "isn't a plot type this view is drawn as" in r.json()["detail"]
    assert lbd.load(polar_file).plot["kind"] == "lbd-demo:polar"                    # nothing written
    client.put("/api/file/plot", json={"path": str(polar_file), "spec": spec}).raise_for_status()
    saved = lbd.load(polar_file).plot
    assert saved["kind"] == "curve" and "lbd-demo:polar" not in str(saved.get("plugins"))
    again = client.post("/api/render", json={"path": str(polar_file)}).json()["spec"]
    assert again["kind"] == "curve" and "drawn_as" not in again


def test_a_preview_never_loads_a_plugin(viewer, polar_file):
    client, state = viewer
    state.preview_processes = False
    from lbd_viewer import previews

    assert not previews.uses_saved_view(lbd.info(polar_file))       # previewed without its saved view
    picture = previews.draw_automatic(polar_file, lp.default_style())
    assert picture[:4] == b"RIFF"
    assert plugin_draw._shared is None or plugin_draw.shared().processes() == []
    assert no_demo_code()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        assert lbd.load(polar_file).plot["kind"] == "lbd-demo:polar"


def test_explore_opens_a_file_whose_saved_view_is_a_plugins_plot_type(viewer, polar_file):
    """With the plugin on, such a file opens in Explore with the plugin's plot type, drawn by the
    plugin drawing worker: nothing of a plugin runs in the server."""
    client, _ = viewer
    r = client.post("/api/explore", json={"path": str(polar_file), "width": 300, "height": 200})
    assert r.status_code == 200, r.text
    assert r.json()["spec"]["kind"] == "lbd-demo:polar"
    assert no_demo_code()


def test_the_styles_page_lists_the_demos_preset_and_previews_its_drawing(viewer):
    """The demo's preset is listed with the plugin's name where "built-in" shows; Show every part
    draws a sample with the demo's drawing addition and plot options, in its drawing worker."""
    client, _ = viewer
    listed = {s["name"]: s for s in client.get("/api/styles").json()}
    assert listed["lbd-demo.print"]["builtin"] and listed["lbd-demo.print"]["plugin"] == "LBD Demo"
    assert listed["lbd-demo.print"]["title"] == "Demo print"            # shown in place of the name (plan 35 §16)
    assert "plugin" not in listed["default"] and "title" not in listed["default"]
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


def test_a_plugin_plot_type_keeps_the_curves_plot_options(viewer, polar_file):
    """Plan 30h, finding 4 (Figure's plugin options): a view with a plot option on LBD's curves
    (lbd.curve.plugins) changed to a plugin plot type drawn as curves is drawn, the curves' own
    choices kept for when it goes back, not refused as the plot type's."""
    client, _ = viewer
    spec = {**POLAR, "lbd": {**POLAR["lbd"], "curve": {"plugins": {"lbd-demo:baseline": {"level": 0.5}}}}}
    r = client.post("/api/render", json={"path": str(polar_file), "spec": spec, "whole": True})
    assert r.status_code == 200, r.text
    picture = r.json()
    assert picture["spec"]["kind"] == "lbd-demo:polar"
    assert picture["spec"]["lbd"]["curve"] == {"plugins": {"lbd-demo:baseline": {"level": 0.5}}}
    assert drawn(picture["svg"], "lbd-demo-polar") == 3 and drawn(picture["svg"], "lbd-demo-baseline") == 0


def test_a_preview_without_its_saved_view_says_which_plugin_it_needs(viewer, polar_file, data_dir):
    """Plan 30h, finding 12: the Library's preview of a file whose saved view uses a plugin is
    drawn without it, and says so: `needs` in its description, the plugins' ids."""
    client, state = viewer
    state.preview_processes = False
    plain = data_dir / "curve.lbd"
    for path, needs in ((polar_file, ["lbd-demo"]), (plain, None)):
        end = time.monotonic() + 30
        while True:
            r = client.get("/api/library/preview", params={"path": str(path)})
            if r.headers["content-type"] == "image/webp" or time.monotonic() > end:
                break
            time.sleep(0.05)
        about = json.loads(r.headers["X-LBD-Preview"])
        assert about["source"] == "automatic" and about.get("needs") == needs
    assert no_demo_code()


def test_the_style_catalogue_follows_the_plugins_plot_types(viewer):
    """Plan 41, B2: the Styles forms' catalogue lists what each plot type sets itself, and a
    plugin's plot type comes and goes with the plugin (it was made once: a type turned on later
    was missing until LBD started again)."""
    client, _ = viewer

    def types():
        return {k["name"] for k in client.get("/api/style-catalogue").json()["kinds"]}

    assert "lbd-demo:polar" in types()
    client.post("/api/plugins/lbd-demo/off").raise_for_status()
    assert "lbd-demo:polar" not in types()
    client.post("/api/plugins/lbd-demo/on").raise_for_status()
    assert "lbd-demo:polar" in types()
