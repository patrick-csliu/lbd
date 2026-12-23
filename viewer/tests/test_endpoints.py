"""Every HTTP endpoint of the viewer, with its error statuses and the warnings it passes on."""

import json
import re
from pathlib import Path

import h5py
import numpy as np
import pytest
from fastapi.testclient import TestClient

import lbd
from lbd.plot.units import AUTO_UNITS
from lbd_viewer import server
from lbd_viewer.server import AppState, collect_warnings, create_app, jsonable


# ---- app ------------------------------------------------------------------------------------


def test_ping_and_heartbeat(client):
    pong = client.get("/api/ping").json()
    assert pong["app"] == "lbd-viewer" and isinstance(pong["pid"], int)
    state = client.app.state.lbd
    assert state.last_heartbeat is None
    assert client.post("/api/heartbeat").json() == {"ok": True}
    assert state.last_heartbeat is not None


def test_state_reports_problems(client, cfg, tmp_path):
    body = client.get("/api/state").json()
    assert body["warnings"] == [] and body["default_style"] == "default"
    gone = tmp_path / "gone"
    gone.mkdir()
    client.post("/api/roots", json={"path": str(gone)}).raise_for_status()
    gone.rmdir()
    settings = json.loads(cfg.settings_path.read_text())
    settings["default_style"] = "deleted-style"
    cfg.settings_path.write_text(json.dumps(settings))
    warnings = client.get("/api/state").json()["warnings"]
    assert any("no longer exists" in w and "gone" in w for w in warnings)
    assert any("deleted-style" in w for w in warnings)


def test_state_sends_the_plots_prefix_units(client):
    """The page writes its numbers with the plots' list of units that get a prefix (16.1)."""
    assert client.get("/api/state").json()["auto_units"] == sorted(AUTO_UNITS)
    # the page's own test (viewer/web/tests/units.test.mjs) uses a copy of the list: the same one
    page_test = (Path(__file__).parents[1] / "web/tests/units.test.mjs").read_text(encoding="utf-8")
    copy = re.search(r"^setAutoUnits\((\[.*\])\);$", page_test, re.MULTILINE)
    assert copy, "units.test.mjs no longer sets the list in one line"
    assert set(json.loads(copy.group(1))) == AUTO_UNITS


def test_broken_settings_file_is_an_error_not_a_reset(client, cfg):
    cfg.settings_path.write_text("{broken")
    r = client.get("/api/state")
    assert r.status_code == 400 and "settings.json" in r.json()["detail"]
    assert cfg.settings_path.read_text() == "{broken"          # not overwritten


def test_auto_token():
    assert len(AppState(config=None).token) > 20


def test_host_check_can_be_disabled(cfg):
    c = TestClient(create_app(AppState(cfg, token="t", check_host=False)), base_url="http://anything:1")
    assert c.get("/api/ping", headers={"X-LBD-Token": "t"}).status_code == 200


def test_unknown_body_fields_are_rejected(client, data_dir):
    r = client.post("/api/render", json={"path": str(data_dir / "curve.lbd"), "styleFile": "x"})
    assert r.status_code == 422
    r = client.post("/api/open", json={"path": str(data_dir / "curve.lbd"), "extra": 1})
    assert r.status_code == 422


# ---- folders ----------------------------------------------------------------------------------


def test_open_missing_file(client, tmp_path):
    assert client.post("/api/open", json={"path": str(tmp_path / "nope.lbd")}).status_code == 404


def test_remove_unknown_root(client, tmp_path):
    r = client.delete("/api/roots", params={"path": str(tmp_path / "never-added")})
    assert r.status_code == 404


def test_list_and_search_errors(client, data_dir):
    assert client.get("/api/list", params={"path": ""}).status_code == 400
    assert client.get("/api/list", params={"path": str(data_dir / "curve.lbd")}).status_code == 404
    assert client.get("/api/search", params={"root": str(data_dir / "curve.lbd"), "q": "x"}).status_code == 404
    body = client.get("/api/search", params={"root": str(data_dir), "q": ""}).json()
    assert body["truncated"] is False and body["errors"] == [] and len(body["results"]) == 3


def test_changes_reports_versions_and_signatures(client, data_dir, tmp_path):
    """What the pages ask every few seconds: a rewritten file gets a new version, a folder a new
    signature when a file is added or rewritten, a removed one None; a path outside the folders is
    an error entry, never left out."""
    curve, sub = data_dir / "curve.lbd", data_dir / "sub"
    outside = tmp_path / "elsewhere.lbd"
    ask = lambda: client.post("/api/changes", json={  # noqa: E731
        "files": [str(curve), str(data_dir / "gone.lbd"), str(outside)], "dirs": [str(data_dir), str(sub)]}).json()

    before = ask()
    assert before["files"][str(curve)] == client.get("/api/file", params={"path": str(curve)}).json()["version"]
    assert before["files"][str(data_dir / "gone.lbd")] is None
    assert before["dirs"][str(data_dir)] == client.get("/api/list", params={"path": str(data_dir)}).json()["signature"]
    assert "not inside one of your folders" in before["errors"][str(outside)]
    assert str(outside) not in before["files"]

    d = lbd.load(curve)
    d.title = "rewritten"
    d.save(curve)                                   # rewritten: new version, its folder changes too
    lbd.load(curve).save(sub / "new.lbd")           # a new file in a subfolder
    after = ask()
    assert after["files"][str(curve)] != before["files"][str(curve)]
    assert after["dirs"][str(data_dir)] != before["dirs"][str(data_dir)]
    assert after["dirs"][str(sub)] != before["dirs"][str(sub)]
    assert ask() == after                           # nothing changed: the same answer

    curve.unlink()
    assert ask()["files"][str(curve)] is None


@pytest.fixture()
def no_tkinter(monkeypatch):
    """The tkinter dialogs (Windows, Linux) on a system without tkinter."""
    import builtins

    real_import = builtins.__import__

    def no_tk(name, *a, **k):
        if name == "tkinter":
            raise ImportError("no tk")
        return real_import(name, *a, **k)

    monkeypatch.setattr(server, "_dialog_backend", lambda: "tk")
    monkeypatch.setattr(builtins, "__import__", no_tk)


def test_pick_folder_without_tkinter(client, no_tkinter):
    assert client.post("/api/pick-folder").status_code == 501


def test_pick_folder_busy(client):
    assert server._DIALOG_LOCK.acquire(blocking=False)
    try:
        assert client.post("/api/pick-folder").status_code in (409, 501)
    finally:
        server._DIALOG_LOCK.release()


# ---- files --------------------------------------------------------------------------------------


def test_file_errors_and_warnings(client, data_dir):
    assert client.get("/api/file", params={"path": str(data_dir / "missing.lbd")}).status_code == 404
    (data_dir / "fake.lbd").write_text("not hdf5")
    r = client.get("/api/file", params={"path": str(data_dir / "fake.lbd")})
    assert r.status_code == 400 and "not an LBD file" in r.json()["detail"]
    p = data_dir / "curve.lbd"
    with h5py.File(p, "r+") as f:
        f["meta"].create_dataset("table", data=[1, 2])
    body = client.get("/api/file", params={"path": str(p)}).json()
    assert any("/meta/table" in w for w in body["warnings"])


def test_file_summary_details(client, data_dir):
    d = lbd.load(data_dir / "curve.lbd")
    d.meta = {"c": 1 + 2j, "big": np.arange(100.0), "nan": float("nan"), "n": {"x": np.int32(3)}}
    d.save(data_dir / "curve.lbd")
    body = client.get("/api/file", params={"path": str(data_dir / "curve.lbd")}).json()
    assert body["meta"]["c"] == "1+2j" and body["meta"]["nan"] is None and body["meta"]["n"]["x"] == 3
    assert body["meta"]["big"]["\x00array"] is True and body["meta"]["big"]["shape"] == [100]   # F-1302
    t = next(a for a in body["axes"] if a["name"] == "t")
    assert t["min"] == 0.0 and t["max"] == pytest.approx(1e-6)
    # F-1224: File contents' Format line names the file's format, this viewer and the newest format
    assert body["lbd_version"] == "1.2"
    assert body["read_by"] == {"version": server.VERSION_SHOWN, "format": lbd.FORMAT_VERSION}


def test_file_summary_shows_single_numbers_with_a_prefix(client, data_dir):
    d = lbd.load(data_dir / "curve.lbd")
    d.add_value("T1", 21e-6, unit="s", label="$T_1$")
    d.save(data_dir / "curve.lbd")
    body = client.get("/api/file", params={"path": str(data_dir / "curve.lbd")}).json()
    values = {v["name"]: v for v in body["values"]}
    assert values["T1"]["text"] == "21 µs"
    assert "text" not in values["a"]                       # only single numbers have one
    cube = client.get("/api/file", params={"path": str(data_dir / "sub" / "deeper" / "cube.lbd")}).json()
    assert {v["name"]: v.get("text") for v in cube["values"]}["q"] == "3.5"


def test_axis_values_in_full(client, data_dir):
    body = client.get("/api/axis", params={"path": str(data_dir / "sub" / "sweep.lbd"), "name": "power"}).json()
    sweep = lbd.load(data_dir / "sub" / "sweep.lbd")
    assert body["unit"] == "dBm" and body["values"] == pytest.approx(list(sweep.axes["power"].data))
    r = client.get("/api/axis", params={"path": str(data_dir / "sub" / "sweep.lbd"), "name": "nope"})
    assert r.status_code == 404 and "its axes" in r.json()["detail"]
    assert client.get("/api/axis", params={"path": str(data_dir / "gone.lbd"), "name": "t"}).status_code == 404


def test_an_axis_of_named_points_answers_its_names(client, data_dir):
    """Plan 45: the list of curves showed 0, 1, 2 … for an axis with elements."""
    d = lbd.Dataset(title="named")
    d.add_axis("model", [0, 1], elements=["a", "b"])
    d.add_axis("t", [0.0, 1.0])
    d.add_value("v", [[1.0, 2.0], [3.0, 4.0]], axes=["model", "t"])
    d.save(data_dir / "named.lbd")
    named, plain = (client.get("/api/axis", params={"path": str(data_dir / "named.lbd"), "name": n}).json() for n in ("model", "t"))
    assert named["elements"] == ["a", "b"] and named["values"] == [0.0, 1.0] and "made" not in named
    assert "elements" not in plain


def test_put_file_plot_checks(client, data_dir):
    p = str(data_dir / "curve.lbd")
    assert client.put("/api/file/plot", json={"path": p}).status_code == 400
    r = client.put("/api/file/plot", json={"path": p, "spec": {"knd": "curve"}})
    assert r.status_code == 400 and "unknown plot setting" in r.json()["detail"]
    r = client.put("/api/file/plot", json={"path": p, "style_name": "thesis"})
    assert r.status_code == 200 and r.json()["style_name"] == "thesis"



def test_save_view_keeps_settings_this_lbd_does_not_know(client, data_dir):
    """A view saved by a newer LBD keeps its settings when this viewer saves the view (plan 20.17)."""
    p = data_dir / "curve.lbd"
    with h5py.File(p, "r+") as f:
        f.require_group("plot").attrs["spec"] = json.dumps({"lbd_view": 2, "kind": "curve", "later_setting": {"x": [0, 1]}})
    client.put("/api/file/plot", json={"path": str(p), "spec": {"kind": "curve", "axes": {"title": "T"}}}).raise_for_status()
    with h5py.File(p, "r") as f:
        assert json.loads(f["plot"].attrs["spec"]) == {"lbd_view": 2, "kind": "curve", "axes": {"title": "T"},
                                                       "later_setting": {"x": [0, 1]}}


def test_save_view_replaces_an_older_view_whole(client, data_dir):
    """An older LBD's view (no lbd_view 2) isn't read: File contents says so in words, the figure
    draws as for a file without a saved view and says so too, and Save view replaces it whole
    (plan 28a, D3)."""
    p = data_dir / "curve.lbd"
    with h5py.File(p, "r+") as f:
        f.require_group("plot").attrs["spec"] = json.dumps({"kind": "curve", "title": "old", "x_scale": "log"})
    info = client.get("/api/file", params={"path": str(p)}).json()
    assert info["plot"] is None and "made by an older LBD" in info["plot_older"]
    body = client.post("/api/render", json={"path": str(p)}).json()
    assert any("made by an older LBD" in w for w in body["warnings"])
    client.put("/api/file/plot", json={"path": str(p), "spec": {"kind": "curve", "axes": {"title": "T"}}}).raise_for_status()
    with h5py.File(p, "r") as f:
        assert json.loads(f["plot"].attrs["spec"]) == {"lbd_view": 2, "kind": "curve", "axes": {"title": "T"}}
    assert client.get("/api/file", params={"path": str(p)}).json()["plot_older"] is None


# ---- render / export --------------------------------------------------------------------------


def test_render_returns_warnings(client, data_dir):
    p = data_dir / "sub" / "sweep.lbd"
    lbd.set_plot(p, style_name="from-elsewhere")
    body = client.post("/api/render", json={"path": str(p)}).json()
    assert any("from-elsewhere" in w for w in body["warnings"])
    assert body["preset"] == "default"


def test_render_ignores_leftover_ui_settings_quietly(client, data_dir):
    body = client.post("/api/render", json={"path": str(data_dir / "sub" / "sweep.lbd"),
                                            "spec": {"kind": "heatmap", "series": "power", "color": "freq"}}).json()
    assert body["warnings"] == []


def test_render_errors_are_400(client, data_dir):
    p = str(data_dir / "sub" / "sweep.lbd")
    for spec in ({"values": ["S12"]}, {"kind": "pie"}, {"knd": 1}, {"kind": "curve", "series": "none", "index": {"power": 99}}):
        r = client.post("/api/render", json={"path": p, "spec": spec})
        assert r.status_code == 400, spec
    r = client.post("/api/render", json={"path": p, "preset": "no-such-style"})
    assert r.status_code == 400 and "no style named" in r.json()["detail"]
    r = client.post("/api/render", json={"path": p, "style": {"rcparams": {"font.sise": 5}}})
    assert r.status_code == 400 and "did you mean" in r.json()["detail"]
    r = client.post("/api/render", json={"path": p, "spec": {"title": "old key"}})
    assert r.status_code == 400 and "unknown plot setting" in r.json()["detail"]
    r = client.post("/api/render", json={"path": p, "format": "png"})
    assert r.status_code == 400 and "/api/export" in r.json()["detail"]
    r = client.post("/api/render", json={"path": p, "style": {"rcparams": {"font.family": ["NoSuchFont123"]}}})
    assert r.status_code == 400 and "not installed" in r.json()["detail"] and "DejaVu Sans" in r.json()["detail"]


def test_render_and_save_calls(client, data_dir):
    p = str(data_dir / "sub" / "sweep.lbd")
    calls = [{"method": "axhline", "args": [-10], "kwargs": {"ls": ":"}},
             {"patch": "Rectangle", "args": [[7e9, -20], 1e6, 5], "kwargs": {"fill": False}}]
    body = client.post("/api/render", json={"path": p, "spec": {"kind": "curve", "calls": calls}}).json()
    assert body["spec"]["calls"] == calls and body["svg"].startswith("<?xml")
    r = client.post("/api/render", json={"path": p, "spec": {"calls": [{"method": "axvlin"}]}})
    assert r.status_code == 400 and "calls[0]" in r.json()["detail"] and "axvline" in r.json()["detail"]
    r = client.post("/api/render", json={"path": p, "spec": {"calls": [{"method": "axhline", "kwargs": {"nope": 1}}]}})
    assert r.status_code == 400 and "calls[0]" in r.json()["detail"] and "nope" in r.json()["detail"]
    client.put("/api/file/plot", json={"path": p, "spec": {"kind": "curve", "calls": calls}}).raise_for_status()
    d = lbd.load(p)
    assert d.plot["calls"] == calls and d.plot["lbd_view"] == 2 and d.matplotlib


def test_render_with_preset_and_ui_style(client, data_dir):
    client.put("/api/styles/talk", json={"preset": {"rcparams": {"figure.figsize": [160 / 25.4, 64 / 25.4]}}}
               ).raise_for_status()
    body = client.post("/api/render", json={"path": str(data_dir / "curve.lbd"), "preset": "talk"}).json()
    assert body["preset"] == "talk" and body["size_mm"] == [160, 64]
    body = client.post("/api/render", json={"path": str(data_dir / "curve.lbd"), "preset": "talk",
                                            "style": {"rcparams": {"figure.figsize": [160 / 25.4, 70 / 25.4]}}}).json()
    assert body["preset"] == "talk" and body["size_mm"] == [160, 70]


def test_png_export_uses_the_dpi_set_next_to_width_and_height(client, data_dir):
    import io

    from PIL import Image

    style = {"rcparams": {"figure.figsize": [2, 1], "savefig.dpi": 150}}     # 2 × 1 inch
    r = client.post("/api/export", json={"path": str(data_dir / "curve.lbd"), "format": "png", "style": style})
    img = Image.open(io.BytesIO(r.content))
    assert img.size == (300, 150) and round(img.info["dpi"][0]) == 150


def test_export_errors_and_warning_header(client, data_dir):
    p = data_dir / "sub" / "sweep.lbd"
    assert client.post("/api/export", json={"path": str(p), "format": "gif"}).status_code == 400
    lbd.set_plot(p, style_name="elsewhere")
    r = client.post("/api/export", json={"path": str(p), "format": "PDF"})
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert "elsewhere" in json.loads(r.headers["X-LBD-Warnings"])[0]


# ---- styles -------------------------------------------------------------------------------------


def test_style_endpoints_statuses(client):
    assert client.get("/api/styles/nope").status_code == 404
    assert client.get("/api/styles/nope/export").status_code == 404
    assert client.get("/api/styles/default/export", params={"format": "pdf"}).status_code == 400
    assert client.delete("/api/styles/nope").status_code == 404
    r = client.put("/api/styles/paper", json={"preset": {"rcparams": {"font.sise": 9}}})
    assert r.status_code == 400 and "font.sise" in r.json()["detail"]
    r = client.put("/api/styles/paper", json={"preset": {"rcparams": {"font.size": 9}}})
    assert r.status_code == 200 and r.json()["warnings"] == []
    assert client.put("/api/settings", json={"default_style": "nope"}).status_code == 400



def test_a_save_from_an_outdated_copy_is_refused(client):
    """The Styles page sends the version it loaded; a save after another tab saved is a 409
    (plan 20.21, bug 3). Without a version (a new preset, Overwrite) there is no check."""
    client.put("/api/styles/paper", json={"preset": {"rcparams": {"font.size": 9}}}).raise_for_status()
    loaded = client.get("/api/styles/paper").json()["version"]
    assert loaded
    client.put("/api/styles/paper", json={"preset": {"rcparams": {"font.size": 10}},
                                          "if_version": loaded}).raise_for_status()
    r = client.put("/api/styles/paper", json={"preset": {"rcparams": {"font.size": 11}}, "if_version": loaded})
    assert r.status_code == 409 and "changed since this page loaded it" in r.json()["detail"]
    r = client.put("/api/styles/paper", json={"preset": {"rcparams": {"font.size": 11}}})
    assert r.status_code == 200 and r.json()["resolved"]["rcparams"]["font.size"] == 11

def test_style_defaults_endpoint(client):
    body = client.get("/api/style-defaults").json()
    assert body["defaults"]["lbd_style"] == 4
    assert [round(x * 25.4, 6) for x in body["defaults"]["rcparams"]["figure.figsize"]] == [85, 64]
    q = body["schema"]["$defs"]["QuantityStyle"]["properties"]
    assert "prefix" in q
    label = body["schema"]["$defs"]["LabelChoices"]["properties"]
    assert "auto_prefix" in label and "unit_format" in label


def test_the_style_catalogue_for_the_forms(client):
    """Plan 28a §6: every rcParam with its kind, matplotlib's default, its class and help; the
    calls' arguments; LBD's own parts' schema."""
    import matplotlib

    body = client.get("/api/style-catalogue").json()
    rc = {e["key"]: e for e in body["rcparams"]}
    assert set(rc) == set(matplotlib.rcParams) and body["version"] == 4
    assert rc["font.size"]["common"] == "Font size" and rc["font.size"]["kind"] == "number"
    assert rc["font.size"]["bounds"] == [3.0, 60.0] and rc["font.size"]["builtin"] == 10
    assert rc["figure.hooks"]["class"] == "refused" and rc["figure.hooks"]["why"]
    assert rc["svg.fonttype"]["class"] == "set_by_lbd"
    assert rc["lines.linewidth"]["default"] == matplotlib.rcParamsDefault["lines.linewidth"]
    calls = {c["call"]: c for c in body["kwargs"]}
    assert "s" in calls["scatter"]["arguments"] and "fontsize" not in calls["legend"]["arguments"]
    assert calls["legend"]["rc_groups"] == ["legend"]
    assert "LegendChoices" in body["lbd_schema"]["$defs"] and body["builtin"]["lbd_style"] == 4


def test_the_style_catalogue_says_what_each_plot_type_sets_itself(client):
    """Plan 28a fix X1: every plot type with Kind.set_by_lbd (view paths) and style_set_by_lbd
    (style paths), each with why, so the forms mark such a field "set by LBD for <type>"."""
    from lbd.plot import kinds

    body = client.get("/api/style-catalogue").json()
    by_name = {k["name"]: k for k in body["kinds"]}
    assert set(by_name) == set(kinds.KINDS)
    matrix = by_name["matrix"]
    assert matrix["title"] == "Matrix"
    assert matrix["set_by_lbd"] == dict(kinds.KINDS["matrix"].set_by_lbd) and matrix["set_by_lbd"]["axes.xlim"]
    assert matrix["style_set_by_lbd"]["rcparams.axes.grid"]
    assert by_name["bars"]["style_set_by_lbd"]["kwargs.legend.loc"]
    assert by_name["curve"]["set_by_lbd"] == {} and by_name["curve"]["style_set_by_lbd"] == {}


def test_older_presets_are_listed_not_used(client, cfg):
    """A version-3 preset file isn't read: not among the styles, listed with what to do, and it can
    be deleted (plan 28a, D3)."""
    (cfg.dir / "styles").mkdir(parents=True, exist_ok=True)
    (cfg.dir / "styles" / "old.lbd.json").write_text(json.dumps({"lbd_style": 3, "figure": {"width_mm": 90}}))
    assert "old" not in [s["name"] for s in client.get("/api/styles").json()]
    older = client.get("/api/older-styles").json()["older"]
    assert [o["name"] for o in older] == ["old"] and "older LBD" in older[0]["text"]
    r = client.get("/api/styles/old")
    assert r.status_code == 400 and "older LBD" in r.json()["detail"]
    client.delete("/api/styles/old").raise_for_status()
    assert client.get("/api/older-styles").json()["older"] == []


def test_import_variants(client):
    r = client.post("/api/styles/import", json={"name": "a", "content": "[1, 2]"})
    assert r.status_code == 400 and "JSON object" in r.json()["detail"]
    r = client.post("/api/styles/import", json={"name": "a", "content": '{"lbd_style": 4, "rcparams": {"font.size": 7}}'})
    assert r.status_code == 200
    r = client.post("/api/styles/import", json={"name": "A", "content": {"lbd_style": 4}})
    assert r.status_code == 400                                   # names ignore case
    r = client.post("/api/styles/import", json={"name": "a", "content": {"lbd_style": 4, "rcparams": {"font.size": 8}},
                                                "overwrite": True})
    assert r.status_code == 200 and r.json()["resolved"]["rcparams"]["font.size"] == 8
    r = client.post("/api/styles/import", json={"name": "../evil", "content": {"lbd_style": 4}})
    assert r.status_code == 400
    # a style file of an older LBD (no lbd_style 4) isn't read: refused, in words (plan 28a, D3)
    r = client.post("/api/styles/import", json={"name": "b", "content": {"figure": {"width_mm": 70}}})
    assert r.status_code == 400 and "older LBD" in r.json()["detail"]


HAND_WRITTEN = 'If it was written by hand for this LBD, add "lbd_style": 4 to it'


def test_a_style_file_without_its_version_says_what_to_do_when_imported(client):
    """A style file without lbd_style is taken as an older LBD's (not read); the refusal also says
    to add "lbd_style": 4 if it was written by hand for this LBD (plan 28a)."""
    r = client.post("/api/styles/import", json={"name": "hand", "content": {"rcparams": {"font.size": 9}}})
    assert r.status_code == 400 and "older LBD" in r.json()["detail"] and HAND_WRITTEN in r.json()["detail"]
    r = client.post("/api/styles/import", json={"name": "old", "content": {"lbd_style": 3, "figure": {}}})
    assert r.status_code == 400 and "style version 3" in r.json()["detail"] and HAND_WRITTEN not in r.json()["detail"]


def test_a_style_file_without_its_version_says_what_to_do_when_previewed(client, data_dir):
    p = data_dir / "hand.lbd.json"
    p.write_text(json.dumps({"rcparams": {"font.size": 9}}))
    r = client.get("/api/stylefile", params={"path": str(p)})
    assert r.status_code == 400 and "older LBD" in r.json()["detail"] and HAND_WRITTEN in r.json()["detail"]


def test_a_style_file_without_its_version_says_what_to_do_when_drawn_with(client, data_dir):
    p = data_dir / "hand.lbd.json"
    p.write_text(json.dumps({"rcparams": {"font.size": 9}}))
    r = client.post("/api/render", json={"path": str(data_dir / "curve.lbd"), "style_file": str(p)})
    assert r.status_code == 400 and "older LBD" in r.json()["detail"] and HAND_WRITTEN in r.json()["detail"]
    p.write_text(json.dumps({"lbd_style": 4, "rcparams": {"font.size": 9}}))       # as the hint says: drawn
    assert client.post("/api/render", json={"path": str(data_dir / "curve.lbd"), "style_file": str(p)}).status_code == 200


def test_mplstyle_import_and_export(client):
    """An .mplstyle file imports as a preset's rcParams, the lines that can't be used said by name;
    a preset exports as .mplstyle (plan 28a §3)."""
    text = "font.size: 9\nlines.linewidth : 1.5  # thicker\naxes.grid: True\nbackend: TkAgg\nfont.sise: 3\n"
    r = client.post("/api/styles/import", json={"name": "mpl", "content": text, "format": "mpl"})
    assert r.status_code == 200, r.text
    rc = r.json()["resolved"]["rcparams"]
    assert rc["font.size"] == 9 and rc["lines.linewidth"] == 1.5 and rc["axes.grid"] is True
    said = " ".join(r.json()["warnings"])
    assert "backend" in said and "font.sise" in said
    out = client.get("/api/styles/mpl/export", params={"format": "mpl"})
    assert out.status_code == 200 and "font.size" in out.text and "lines.linewidth" in out.text
    assert client.post("/api/styles/import", json={"name": "x", "content": {"a": 1}, "format": "mpl"}).status_code == 400


def test_style_file_preview_warns_about_unknown_keys(client, data_dir):
    p = data_dir / "future.lbd.json"
    p.write_text(json.dumps({"lbd_style": 4, "rcparams": {"font.size": 9}, "lbd": {"hologram": True}}))
    body = client.get("/api/stylefile", params={"path": str(p)}).json()
    assert body["resolved"]["rcparams"]["font.size"] == 9 and any("hologram" in w for w in body["warnings"])
    # Import as preset sends the file as written, so a newer LBD's setting is kept (rule 4)
    assert body["content"]["lbd"]["hologram"] is True
    # a style file of an older LBD isn't read: said in words (plan 28a, D3)
    (data_dir / "old.lbd.json").write_text(json.dumps({"figure": {"width_mm": 99}}))
    r = client.get("/api/stylefile", params={"path": str(data_dir / "old.lbd.json")})
    assert r.status_code == 400 and "older LBD" in r.json()["detail"]
    (data_dir / "bad.lbd.json").write_text("{nope")
    assert client.get("/api/stylefile", params={"path": str(data_dir / "bad.lbd.json")}).status_code == 400


# ---- sdk / reveal -------------------------------------------------------------------------------


def test_sdk_endpoints(client, data_dir, monkeypatch):
    opened = []
    monkeypatch.setattr(server.sdk, "open_folder", lambda p: opened.append(p))
    body = client.get("/api/sdk").json()
    ids = [lang["id"] for lang in body["languages"]]
    assert ids[:3] == ["python", "matlab", "julia"]
    assert all(lang["error"] is None for lang in body["languages"])
    assert client.post("/api/sdk/reveal", params={"lang": "python"}).status_code == 200
    assert client.post("/api/sdk/reveal", params={"lang": "cobol"}).status_code == 404
    shown = []
    monkeypatch.setattr(server.files, "show_in_file_manager", lambda p: shown.append(p))
    assert client.post("/api/reveal", json={"path": str(data_dir / "curve.lbd")}).json() == {"ok": True}
    assert shown[-1] == data_dir / "curve.lbd"  # the file itself, so it is selected
    assert client.post("/api/reveal", json={"path": "C:/Windows"}).status_code == 403


# ---- rename and trash ----------------------------------------------------------------------------


def test_rename_file(client, data_dir):
    r = client.post("/api/file/rename", json={"path": str(data_dir / "curve.lbd"), "name": "renamed.lbd"})
    assert r.status_code == 200
    assert r.json()["path"] == str(data_dir / "renamed.lbd")
    assert (data_dir / "renamed.lbd").is_file() and not (data_dir / "curve.lbd").exists()
    # only the letter case changes: the same file, allowed
    r = client.post("/api/file/rename", json={"path": str(data_dir / "renamed.lbd"), "name": "Renamed.lbd"})
    assert r.status_code == 200


@pytest.mark.parametrize("name, status", [
    ("curve.h5", 400),           # the file type would change
    ("curve", 400),
    (".lbd", 400),               # no name before the extension
    ("", 400),
    ("sub/curve.lbd", 400),      # renaming can't move it
    (r"..\curve.lbd", 400),
])
def test_rename_refuses_bad_names(client, data_dir, name, status):
    r = client.post("/api/file/rename", json={"path": str(data_dir / "curve.lbd"), "name": name})
    assert r.status_code == status, r.text
    assert (data_dir / "curve.lbd").is_file()


def test_rename_refuses_existing_folders_and_other_files(client, data_dir, tmp_path):
    (data_dir / "other.lbd").write_bytes(b"x")
    r = client.post("/api/file/rename", json={"path": str(data_dir / "curve.lbd"), "name": "other.lbd"})
    assert r.status_code == 409 and "already exists" in r.json()["detail"]
    r = client.post("/api/file/rename", json={"path": str(data_dir / "sub"), "name": "sub2"})
    assert r.status_code == 400 and "folder" in r.json()["detail"]
    r = client.post("/api/file/rename", json={"path": str(data_dir / "sub" / "notes.txt"), "name": "n.txt"})
    assert r.status_code == 400
    r = client.post("/api/file/rename", json={"path": str(data_dir / "gone.lbd"), "name": "x.lbd"})
    assert r.status_code == 404
    (tmp_path / "outside.lbd").write_bytes(b"x")
    r = client.post("/api/file/rename", json={"path": str(tmp_path / "outside.lbd"), "name": "y.lbd"})
    assert r.status_code == 403


def test_renamed_opened_file_stays_readable(client, data_dir, tmp_path):
    f = tmp_path / "single.lbd"
    (data_dir / "curve.lbd").rename(f)
    client.post("/api/open", json={"path": str(f)}).raise_for_status()
    new = client.post("/api/file/rename", json={"path": str(f), "name": "single2.lbd"}).json()["path"]
    assert client.get("/api/file", params={"path": new}).status_code == 200


def test_trash_file(client, data_dir, monkeypatch):
    trashed = []
    monkeypatch.setattr(server.files.send2trash, "send2trash", lambda p: trashed.append(p))
    assert client.post("/api/file/trash", json={"path": str(data_dir / "curve.lbd")}).json() == {"ok": True}
    assert trashed == [str(data_dir / "curve.lbd")]
    assert client.post("/api/file/trash", json={"path": str(data_dir / "sub")}).status_code == 400
    assert client.post("/api/file/trash", json={"path": str(data_dir / "sub" / "notes.txt")}).status_code == 400
    assert client.post("/api/file/trash", json={"path": str(data_dir / "gone.lbd")}).status_code == 404
    assert client.post("/api/file/trash", json={"path": "C:/Windows/win.ini"}).status_code == 403
    assert len(trashed) == 1


def test_trash_failure_keeps_the_file(client, data_dir, monkeypatch):
    def no_trash(p):
        raise OSError("no recycle bin on this drive")
    monkeypatch.setattr(server.files.send2trash, "send2trash", no_trash)
    r = client.post("/api/file/trash", json={"path": str(data_dir / "curve.lbd")})
    assert r.status_code == 409 and "not deleted" in r.json()["detail"]      # said, not "a bug" (F-401)
    assert (data_dir / "curve.lbd").is_file()


# ---- web UI and helpers --------------------------------------------------------------------------


def test_root_page(client, monkeypatch, cfg, tmp_path):
    r = client.get("/")
    assert r.status_code == 200
    monkeypatch.setattr(server, "STATIC_DIR", tmp_path / "no-ui")
    c = TestClient(create_app(AppState(cfg, token="t")), base_url="http://127.0.0.1:8000")
    assert "npm run build" in c.get("/").text


def test_collect_warnings_only_lbd_warnings():
    import warnings

    with collect_warnings() as found:
        lbd.io._warn("a", lbd.LBDWarning)
        lbd.io._warn("a")                           # duplicates are shown once
        warnings.warn("other", DeprecationWarning)
    assert found == ["a"]


def test_jsonable():
    assert jsonable({"a": np.float32(1.5), "b": (1, 2), "c": float("inf")}) == {"a": 1.5, "b": [1, 2], "c": None}


def test_fonts_lists_installed_families(client):
    body = client.get("/api/fonts").json()
    assert "DejaVu Sans" in body["installed"] and body["generic"] == ["sans-serif", "serif", "monospace"]
    assert body["installed"] == sorted(set(body["installed"]), key=str.lower)


def test_export_jpg(client, data_dir):
    r = client.post("/api/export", json={"path": str(data_dir / "curve.lbd"), "format": "jpg"})
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    assert r.content[:2] == b"\xff\xd8" and r.headers["content-disposition"].endswith('.jpg"')


def test_export_save_uses_the_save_dialog(client, data_dir, tmp_path, monkeypatch):
    asked = []

    def dialog(folder, name, fmt):
        asked.append((folder, name, fmt))
        return str(tmp_path / "chosen.pdf")

    monkeypatch.setattr(server, "native_save_dialog", dialog)
    r = client.post("/api/export/save", json={"path": str(data_dir / "curve.lbd"), "format": "pdf"})
    assert r.json() == {"path": str(tmp_path / "chosen.pdf"), "warnings": []}
    assert (tmp_path / "chosen.pdf").read_bytes()[:4] == b"%PDF"
    # starts in the data file's folder, with the default name filled in
    assert asked == [(data_dir, "curve_a.pdf", "pdf")]


def test_export_save_cancel_and_wrong_extension(client, data_dir, tmp_path, monkeypatch):
    body = {"path": str(data_dir / "curve.lbd"), "format": "png"}
    monkeypatch.setattr(server, "native_save_dialog", lambda *a: None)
    assert client.post("/api/export/save", json=body).json()["path"] is None
    monkeypatch.setattr(server, "native_save_dialog", lambda *a: str(tmp_path / "fig.pdf"))
    r = client.post("/api/export/save", json=body)
    assert r.status_code == 400 and "must end in .png" in r.json()["detail"]
    assert not (tmp_path / "fig.pdf").exists()
    monkeypatch.setattr(server, "native_save_dialog", lambda *a: str(tmp_path / "fig.PNG"))
    assert client.post("/api/export/save", json=body).status_code == 200


def test_export_save_render_errors_come_before_the_dialog(client, data_dir, monkeypatch):
    monkeypatch.setattr(server, "native_save_dialog", lambda *a: pytest.fail("dialog shown for a broken plot"))
    r = client.post("/api/export/save", json={"path": str(data_dir / "curve.lbd"), "format": "pdf",
                                              "spec": {"values": ["nope"]}})
    assert r.status_code == 400


def test_export_save_without_a_dialog(client, data_dir, no_tkinter):
    r = client.post("/api/export/save", json={"path": str(data_dir / "curve.lbd"), "format": "pdf"})
    assert r.status_code == 501 and "download folder" in r.json()["detail"]


# ---- macOS dialogs (AppleScript; tested with a stand-in for osascript) -------------------------


@pytest.fixture()
def osascript(monkeypatch):
    """Use the macOS dialogs; `osascript.answer` is what the stand-in returns, `.scripts` what it got."""

    class Fake:
        answer = (0, "", "")
        scripts = []

        def __call__(self, cmd, **kwargs):
            assert cmd[:2] == ["osascript", "-e"]
            self.scripts.append(cmd[2])
            code, out, err = self.answer
            return type("Result", (), {"returncode": code, "stdout": out, "stderr": err})()

    fake = Fake()
    monkeypatch.setattr(server, "_dialog_backend", lambda: "osascript")
    monkeypatch.setattr(server.subprocess, "run", fake)
    return fake


def test_mac_folder_dialog(client, osascript):
    osascript.answer = (0, "/Users/me/data/\n", "")
    assert client.post("/api/pick-folder").json() == {"path": "/Users/me/data"}
    assert "choose folder" in osascript.scripts[-1]


def test_mac_save_dialog_adds_the_extension(client, data_dir, tmp_path, osascript):
    osascript.answer = (0, f"{tmp_path / 'figure'}\n", "")
    r = client.post("/api/export/save", json={"path": str(data_dir / "curve.lbd"), "format": "pdf"})
    assert r.json()["path"] == str(tmp_path / "figure.pdf")
    assert (tmp_path / "figure.pdf").read_bytes()[:4] == b"%PDF"
    script = osascript.scripts[-1]
    # starts in the data file's folder, with the default name filled in
    assert 'default name "curve_a.pdf"' in script
    assert f"POSIX file {server._applescript_string(str(data_dir))}" in script


def test_mac_dialog_cancel_and_failure(client, data_dir, osascript):
    osascript.answer = (1, "", "execution error: User canceled. (-128)")
    assert client.post("/api/pick-folder").json() == {"path": None}
    osascript.answer = (1, "", "execution error: something broke (-1700)")
    r = client.post("/api/export/save", json={"path": str(data_dir / "curve.lbd"), "format": "png"})
    assert r.status_code == 501 and "something broke" in r.json()["detail"] and "download folder" in r.json()["detail"]


def test_mac_dialog_without_osascript(client, monkeypatch):
    def missing(cmd, **kwargs):
        raise FileNotFoundError(cmd[0])

    monkeypatch.setattr(server, "_dialog_backend", lambda: "osascript")
    monkeypatch.setattr(server.subprocess, "run", missing)
    r = client.post("/api/pick-folder")
    assert r.status_code == 501 and "osascript" in r.json()["detail"]
    assert server._DIALOG_LOCK.acquire(blocking=False)   # released again after the failure
    server._DIALOG_LOCK.release()


def test_applescript_strings_are_escaped():
    assert server._applescript_string(r'a "b" \c') == r'"a \"b\" \\c"'


def test_file_summary_has_the_matplotlib_version(client, data_dir):
    p = str(data_dir / "curve.lbd")
    assert client.get("/api/file", params={"path": p}).json()["matplotlib"] is None
    client.put("/api/file/plot", json={"path": p, "spec": {"kind": "curve"}}).raise_for_status()
    assert client.get("/api/file", params={"path": p}).json()["matplotlib"]


def test_the_page_is_never_kept_stale_by_the_browser(client):
    """After an update, the browser must load the new page (its scripts have hashed names)."""
    from lbd_viewer.server import STATIC_DIR

    if not (STATIC_DIR / "index.html").is_file():
        pytest.skip("the web UI is not built")
    r = client.get("/")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-cache"
    script = next(p.name for p in (STATIC_DIR / "assets").glob("*.js"))
    assert "no-cache" not in client.get(f"/assets/{script}").headers.get("cache-control", "")


def test_the_page_has_its_security_header(client):
    """The page runs only the viewer's own scripts and talks only to this server (plan 30, 0e2.1);
    the documentation (Help) is the built site, served as it is."""
    from lbd_viewer.server import STATIC_DIR, UI_CSP

    if not (STATIC_DIR / "index.html").is_file():
        pytest.skip("the web UI is not built")
    for url in ("/", "/index.html"):
        assert client.get(url).headers["content-security-policy"] == UI_CSP, url
    rules = dict(part.strip().split(" ", 1) for part in UI_CSP.split(";"))
    assert rules["script-src"] == "'self'" and rules["connect-src"] == "'self'" and rules["object-src"] == "'none'"


def test_the_browsers_favicon_request_is_answered(client):
    """A browser asks for /favicon.ico even when the page names its icon: answered (the page's
    icon), so it is never a refused request in the log or a ⚠ in the Output panel (plan 30d)."""
    r = client.get("/favicon.ico")
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml")
    assert r.content.startswith(b"<svg")


def test_a_settings_section_is_reset(client):
    client.put("/api/settings", json={"theme": "dark", "measurements": {"notify": True}}).raise_for_status()
    state = client.post("/api/settings/reset", json={"section": "general"}).json()
    assert state["theme"] == "light" and state["measurements"]["notify"] is True
    assert state["defaults"]["measurements"]["measurements.notify"] is False
    assert client.post("/api/settings/reset", json={"section": "nope"}).status_code == 400


def test_figure_refuses_a_histogram_and_a_saved_one_says_so(client, data_dir):
    """Plan 20.18: histograms are Explore only. Asked for on the Figure page: a 400 saying what to do;
    a saved histogram view: the automatic plot type, with a warning."""
    d = lbd.Dataset()
    d.add_axis("t", np.arange(5.0))
    d.add_value("x", np.arange(5.0), axes="t", unit="V")
    d.save(data_dir / "h.lbd")
    r = client.post("/api/render", json={"path": str(data_dir / "h.lbd"), "spec": {"kind": "histogram", "options": {"bins": 3}}})
    assert r.status_code == 400 and "histograms aren't drawn in figures" in r.text and "Explore" in r.text
    lbd.set_plot(data_dir / "h.lbd", spec={"kind": "histogram"})
    body = client.post("/api/render", json={"path": str(data_dir / "h.lbd")}).json()
    assert body["spec"]["kind"] == "curve" and any("saved view is a histogram" in w for w in body["warnings"])


def test_refused_settings_come_with_their_paths(client, data_dir):
    """Plan 20a §11.12: a 400 for a setting says which one, so the JSON editor marks its line."""
    p = str(data_dir / "curve.lbd")
    r = client.post("/api/render", json={"path": p, "spec": {"calls": [{"method": "axvline", "args": [1.0]},
                                                                      {"method": "set_title", "args": ["x"]}]}})
    assert r.status_code == 400 and r.json()["problems"] == [{"path": "calls[1]", "message": r.json()["detail"]}]
    r = client.post("/api/render", json={"path": p, "style": {"rcparams": {"font.size": 400}}})
    assert r.status_code == 400 and r.json()["problems"][0]["path"] == "rcparams.font.size"
    r = client.put("/api/styles/paper", json={"preset": {"kwargs": {"scatter": {"sise": 9}}}})
    assert r.status_code == 400 and r.json()["problems"][0]["path"] == "kwargs.scatter.sise"

