"""lbd-textdata's tests, with fixed results: a given text table converts to a .lbd file with known
axes and values; the exporter writes back the same table; the Library column shows the row count;
and every other part works in a viewer that loads the plugin from this folder (the reader, the
action on several files, the automation, the plot type and axis format, the theme, the style
preset and its own page).

Run: uv run pytest examples/plugins/lbd-textdata/tests (scripts/test_all.py's plugins suite runs them)."""

import re
import sys
import time
from pathlib import Path

import numpy as np
import pytest

import lbd

PLUGIN = Path(__file__).resolve().parents[1]

# The fixed table (also the sample file `lbd plugin check` converts: tests/data/), and what its
# .lbd file holds.
TABLE = (PLUGIN / "tests" / "data" / "example.table.txt").read_text(encoding="utf-8")
TIME, LEVEL, COUNT = [0.0, 0.5, 1.0], [1.5, 2.5, 4.0], [3.0, 4.0, np.nan]


def write_table(folder: Path, name: str = "run 1.table.txt", text: str = TABLE) -> Path:
    path = folder / name
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def check_converted(d):
    """The converted table's fixed contents (the same in every language)."""
    assert (d.title, d.created) == ("Example table", "2026-01-02T03:04:05+00:00")
    assert list(d.axes) == ["time"] and sorted(d.values) == ["count", "level"]
    assert list(d.meta["text_table_columns"]) == ["time", "level", "count"]       # the table's order
    np.testing.assert_array_equal(d.axes["time"].data, TIME)
    np.testing.assert_array_equal(d.values["level"].data, LEVEL)
    np.testing.assert_array_equal(d.values["count"].data, COUNT)
    assert (d.axes["time"].unit, d.values["level"].unit, d.values["count"].unit) == ("s", "V", "")
    assert d.values["level"].axes == ["time"]


@pytest.fixture(autouse=True)
def plugin_code(monkeypatch):
    """The plugin's code imported from its folder for the tests that call it directly; forgotten after."""
    monkeypatch.setattr(sys, "path", [str(PLUGIN / "src"), *sys.path])
    before = set(sys.modules)
    yield
    for name in set(sys.modules) - before:
        if name.startswith("lbd_textdata"):
            del sys.modules[name]
    lbd.io.set_program_note("")


# ---- the plugin's code, and `lbd convert` --------------------------------------------------------

def test_the_manifest_is_usable():
    import lbd.plugins

    (found,) = lbd.plugins.discover(dev_folders=[PLUGIN], environment=False)
    assert found.id == "lbd-textdata" and found.error is None
    kinds = {kind for kind, _ in found.manifest.contributions.items()}
    assert kinds == {"converters", "readers", "file_actions", "exporters", "extractors", "plot_types", "axis_formats",
                     "themes", "style_presets", "automations", "actions", "pages"}


def test_lbd_converts_the_table_in_the_plugins_own_process(tmp_path):
    """The converter called as LBD calls it (lbd.plugins.testing): in the plugin's own process,
    its dataset written by LBD's writer and read back."""
    from lbd.plugins.testing import Plugin

    with Plugin(PLUGIN) as plugin:
        called = plugin.call("converters/text_table", path=str(write_table(tmp_path)))
        (d,) = called.value
        check_converted(d)
        assert [f.name for f in called.files] == ["run 1.lbd"] and called.progress == [(0.0, 1.0, "reading the table")]


def test_the_table_reads_and_writes_the_same_text():
    from lbd_textdata import table

    t = table.parse(TABLE)
    assert t.columns == [("time", "s"), ("level", "V"), ("count", "")] and t.title == "Example table"
    assert table.text(t) == TABLE
    assert table.number(3.0) == "3" and table.number(0.1) == "0.1" and table.number(1e20) == "1e+20"


@pytest.mark.parametrize("text, said", [
    ("# other 1\n", "doesn't start with '# text-table 1'"),
    ("# text-table 1\n0 1\n", "line 2: a row before the '# columns:' line"),
    ("# text-table 1\n# columns: t v\n0 1 2\n", "line 3: 3 numbers, but 2 columns are named"),
    ("# text-table 1\n# columns: t v\n0 x\n", "line 3: expected numbers"),
    ("# text-table 1\n# columns: t 2v\n", "'2v' isn't a column name"),
    ("# text-table 1\n# columns: t v\n", "has no rows of numbers"),
])
def test_a_wrong_table_is_said_with_its_line(text, said):
    from lbd.plugins import PluginError
    from lbd_textdata import table

    with pytest.raises(PluginError, match=re.escape(said)):
        table.parse(text, "x.table.txt")


def test_lbd_convert_makes_the_known_file_and_the_exporter_writes_back_the_same_table(tmp_path):
    from lbd import cli
    from lbd_textdata.formats import export

    source = write_table(tmp_path)
    assert cli.main(["convert", str(source), "--plugin-dev", str(PLUGIN)]) == 0
    d = lbd.load(tmp_path / "run 1.lbd")
    check_converted(d)
    note = d.meta["derived_from"]
    assert (note["plugin"], note["contribution"], note["files"]) == ("lbd-textdata", "converters/text_table",
                                                                     ["run 1.table.txt"])
    target = tmp_path / "back.table.txt"
    export(tmp_path / "run 1.lbd", target)
    assert target.read_text(encoding="utf-8") == TABLE


def test_the_library_column_is_the_row_count_of_a_one_axis_file():
    from lbd_textdata.library import rows

    headers = [{"axes": [{"name": "time", "length": 3}]}, {"axes": [{"name": "a", "length": 2}, {"name": "b", "length": 5}]}]
    assert rows(headers) == [{"rows": 3}, None]


# ---- in a viewer that loads the plugin from its folder -----------------------------------------

@pytest.fixture(scope="module")
def viewer(tmp_path_factory):
    from fastapi.testclient import TestClient

    from lbd_viewer.config import Config
    from lbd_viewer.server import AppState, create_app

    root = tmp_path_factory.mktemp("lbd_textdata")
    data = root / "data"
    data.mkdir()
    state = AppState(Config(root / "config"), token="t")
    state.preview_processes = False
    state.plugins.use_options(dev_folders=[PLUGIN])
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    client.state = state
    client.post("/api/roots", json={"path": str(data)}).raise_for_status()
    client.post("/api/plugins/lbd-textdata/on").raise_for_status()
    yield client, data
    state.close()


@pytest.fixture(scope="module")
def converted(viewer):
    """The fixed table converted by the viewer (Convert to .lbd…)."""
    client, data = viewer
    source = write_table(data, "table 1.table.txt")
    r = client.post("/api/convert", json={"paths": [str(source)], "converter": "lbd-textdata:text_table"})
    assert r.status_code == 200, r.text
    (row,) = r.json()["files"]
    assert row["state"] == "done", row
    (written,) = row["written"]
    return Path(written)


def test_in_the_viewer_the_table_converts_and_exports_back(viewer, converted, monkeypatch, tmp_path):
    from lbd_viewer import server

    client, _ = viewer
    assert converted.name == "table 1.lbd"
    check_converted(lbd.load(converted))
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.setattr(server, "native_save_dialog", lambda folder, name, fmt, title="", fallback="": str(out / name))
    r = client.post("/api/plugins/lbd-textdata/export", json={"name": "text_table", "path": str(converted)})
    assert r.status_code == 200, r.text
    assert Path(r.json()["path"]).read_text(encoding="utf-8") == TABLE
    assert [p.name for p in out.iterdir()] == ["table 1.table.txt"]


def test_in_the_viewer_the_library_column_shows_the_row_count(viewer, converted):
    client, _ = viewer
    column = "plugins.lbd-textdata.rows"
    client.post("/api/library/check").raise_for_status()
    client.put("/api/library/plugin-columns", json={"columns": [{"id": column, "width": None}]}).raise_for_status()
    end = time.monotonic() + 60
    while True:
        rows = client.get("/api/library/list", params={"limit": 50}).json()["rows"]
        mine = [r for r in rows if r["name"] == converted.name]
        if mine and column in mine[0].get("plugin_values", {}) or time.monotonic() > end:
            break
        time.sleep(0.1)
    assert mine[0]["plugin_values"][column]["number"] == 3.0


def test_in_the_viewer_the_reader_opens_a_table_read_only(viewer):
    client, data = viewer
    source = write_table(data, "read me.table.txt")
    before = source.read_bytes()
    r = client.post("/api/explore", json={"path": str(source), "width": 400, "height": 300})
    assert r.status_code == 200, r.text
    assert source.read_bytes() == before and sorted(p.name for p in data.glob("read me*")) == ["read me.table.txt"]


def test_in_the_viewer_the_action_on_several_files_and_the_description(viewer, converted):
    client, data = viewer
    other = lbd.Dataset(title="Map")
    other.add_axis("a", [0.0, 1.0])
    other.add_axis("b", [0.0, 1.0, 2.0])
    other.add_value("v", np.zeros((2, 3)), axes=["a", "b"])
    other_path = other.save(data / "map.lbd")
    r = client.post("/api/plugins/lbd-textdata/call", json={"kind": "actions", "name": "table_sizes",
                                                            "args": {"paths": [str(converted), str(other_path)]}})
    assert r.status_code == 200, r.text
    result = r.json()["result"]
    assert result["value"] == "1 of 2 files are tables" and result["saved"] == [str(data / "Table sizes.lbd")]
    sizes = lbd.load(data / "Table sizes.lbd")
    assert sizes.axes["file"].elements == ["table 1.lbd"] and list(sizes.values["rows"].data) == [3]
    r = client.post("/api/plugins/lbd-textdata/call", json={"kind": "file_actions", "name": "describe",
                                                            "args": {"path": str(data / "table 1.table.txt")}})
    assert r.json()["result"]["value"] == "Example table: 3 rows; columns time (s), level (V), count"


def test_in_the_viewer_the_automation_checks_each_new_table(viewer, tmp_path):
    from lbd_viewer.plugin_automation import Automations

    client, _ = viewer
    state = client.state
    watched, out = tmp_path / "watched", tmp_path / "checked"
    watched.mkdir()
    out.mkdir()
    autos = Automations(state.config, state.plugins, state.jobs, poll=None)
    try:
        autos.turn_on("lbd-textdata", "check_new_table", str(watched), str(out))
        autos.look()
        new = write_table(watched, "new.table.txt")
        for _ in range(3):
            autos.look()
            autos.run_queued()
        end = time.monotonic() + 30
        while not list(out.iterdir()) and time.monotonic() < end:
            time.sleep(0.1)
        (made,) = out.iterdir()
        assert made.name == "new.table.txt (checked).lbd"
        d = lbd.load(made)
        assert list(d.values["rows"].data) == [3] and list(d.values["columns"].data) == [3]
        assert new.read_text(encoding="utf-8") == TABLE                      # read, never changed
    finally:
        autos.close()


def test_in_the_viewer_the_plot_type_axis_format_theme_style_and_page(viewer, converted):
    client, data = viewer
    d = lbd.load(converted)
    d.plot = {"kind": "lbd-textdata:stacked", "values": ["level", "count"], "x": "time",
              "lbd": {"lbd-textdata:stacked": {"baseline": "zero"}}, "plugins": {"lbd-textdata": "0.1.0"}}
    path = d.save(data / "stacked.lbd")
    picture = client.post("/api/render", json={"path": str(path)}).json()
    assert not [w for w in picture["warnings"] if "lbd-textdata" in w], picture["warnings"]
    assert re.search(r'<g id="lbd-textdata-stacked', picture["svg"])

    big = lbd.Dataset(title="Large numbers")
    big.add_axis("t", [0.0, 1.0, 2.0], unit="s")
    big.add_value("n", [0.0, 5000.0, 12500.0], axes="t")
    big.plot = {"kind": "curve", "values": ["n"], "x": "t", "lbd": {"curve": {"axis_formats": {"y": "lbd-textdata:thousands"}}},
                "plugins": {"lbd-textdata": "0.1.0"}}
    picture = client.post("/api/render", json={"path": str(big.save(data / "large.lbd"))}).json()
    assert not [w for w in picture["warnings"] if "lbd-textdata" in w], picture["warnings"]
    assert "12,000" in picture["svg"], re.findall(r"<!-- (.*?) -->", picture["svg"])[:20]

    places = client.get("/api/places").json()
    assert {"name": "lbd-textdata:thousands", "title": "Thousands separated (12,500)", "kinds": None} in places["axis_formats"]
    theme = client.put("/api/settings", json={"plugin_theme": "lbd-textdata/paper"}).json()["plugin_theme"]["theme"]
    assert theme["colors"]["accent"] == "#2f6f4f"
    client.put("/api/settings", json={"plugin_theme": ""}).raise_for_status()      # LBD's own colours again
    styles = {s["name"]: s for s in client.get("/api/styles").json()}
    assert styles["lbd-textdata.table"]["plugin"] == "Text tables"
    preset = client.get("/api/styles/lbd-textdata.table").json()["preset"]
    assert preset["rcparams"]["axes.grid"] is True
    (listed,) = [p for p in client.get("/api/plugins").json()["plugins"] if p["id"] == "lbd-textdata"]
    (page,) = listed["manifest"]["contributions"]["pages"]
    assert page["file_kinds"] == ["lbd", ".table.txt"]
    assert page["files_list"] == "folders"                                         # opens on Folders (plan 35 §11)
    opening = client.post("/api/plugins/lbd-textdata/screen-opening").json()     # a key per opening
    shown = client.get(opening["screen"] + "ui/index.html")
    assert shown.status_code == 200 and "Text tables" in shown.text
