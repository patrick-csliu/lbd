"""Check every <root>/*/fixture.lbd (and the other fixtures) against the definitions in README.md;
then resave every <root>/*/*.lbd on a scratch copy (README.md, "Resaving every file")."""

import json
import sys
from pathlib import Path

import tempfile

import numpy as np

import lbd


def plot_attrs(path: Path) -> dict:
    """The saved view's attributes as written (JSON ones parsed; `matplotlib` left out: a writer
    records its own version)."""
    import h5py
    with h5py.File(path, "r") as f:
        g = f.get("plot")
        out = {}
        for k, v in (g.attrs.items() if g is not None else []):
            v = v.decode() if isinstance(v, bytes) else str(v)
            if k != "matplotlib":
                out[k] = json.loads(v) if k in ("spec", "style", "style_base") else v
        return out


# What every module says reading plotkeep/'s view (names a view doesn't have: kept, not used)
PLOT_KEEP_WORDS = ("fixture.lbd: the saved view has setting(s) this LBD doesn't know: 'annotations', 'title' (did you mean "
                   "'axes.title'?), 'y_label' (did you mean 'axes.ylabel'?), 'zzz'. They are kept in the file but not used. If "
                   "a program wrote them, see Plot settings for the names LBD reads; if a newer LBD wrote them, update LBD. "
                   "(the file format's rule: §1.5)")      # Python's words end with the rule the file breaks


def check(path: Path) -> None:
    if path.parent.name == "plotkeep":
        import warnings
        with warnings.catch_warnings(record=True) as rec:
            warnings.simplefilter("always")
            lbd.load(path)
        said = [str(w.message) for w in rec]
        assert said == [PLOT_KEEP_WORDS], said
    d = lbd.load(path)
    assert d.title == "Fixture – ünïcode", d.title
    assert d.created == "2025-03-01T23:30:00+08:00", d.created
    import shutil
    import uuid

    u = uuid.UUID(d.id)
    assert str(u) == d.id and u.version == 7 and u.variant == uuid.RFC_4122, f"id {d.id!r}"
    with tempfile.TemporaryDirectory() as tmp:          # copied as a file, saved in place: same id
        shutil.copy(path, Path(tmp) / "copy.lbd")
        lbd.load(Path(tmp) / "copy.lbd").save(Path(tmp) / "copy.lbd")
        assert lbd.info(Path(tmp) / "copy.lbd").id == d.id, "id after saving a copy in place"
    with tempfile.TemporaryDirectory() as tmp:          # loaded and saved again: created kept
        d2 = lbd.load(path)
        d2.save(Path(tmp) / "again.lbd")
        again = lbd.load(Path(tmp) / "again.lbd")
        assert again.created == "2025-03-01T23:30:00+08:00", "created after saving again"
        assert plot_attrs(Path(tmp) / "again.lbd") == plot_attrs(path), "/plot kept as written after saving again"
        assert again.id != d.id and again.parent_id == d.id, "saved to another file: a new id, parent_id"
        check_plugin_data(Path(tmp) / "again.lbd", path.parent.name == "plugins")   # kept by the save
    check_plugin_data(path, path.parent.name == "plugins")
    np.testing.assert_array_equal(d["x"].data, np.arange(10.0))
    assert d["x"].unit == "s" and d["a"].unit == "V" and d["b"].unit == "A" and d["c"].unit == "Hz"
    np.testing.assert_array_equal(d["y"].data, np.arange(10.0) ** 2)
    assert d["y"].unit == "s^2"
    assert d["k"].data.dtype == np.int32
    np.testing.assert_array_equal(d["k"].data, [(i + 1) * (-1) ** i for i in range(10)])
    assert d["mask"].data.dtype == np.bool_
    np.testing.assert_array_equal(d["mask"].data, np.arange(10) % 2 == 0)
    i, j, k = np.ogrid[0:3, 0:4, 0:2]
    assert d["M"].axes == ["a", "b"] and d["M"].data.shape == (3, 4)
    np.testing.assert_array_equal(d["M"].data, (10 * i + j)[:, :, 0])
    assert d["Z"].data.dtype == np.complex128
    np.testing.assert_array_equal(d["Z"].data, ((i + 1) + 1j * (j + 1))[:, :, 0])
    assert d["T"].axes == ["a", "b", "c"]
    np.testing.assert_array_equal(d["T"].data, 100 * i + 10 * j + k)
    assert d["q"].axes == [] and float(d["q"].data) == 42.5
    assert d["state"].elements == ["ground", "état 1", "量子"], d["state"].elements
    np.testing.assert_array_equal(d["state"].data, [0, 1, 2])
    np.testing.assert_array_equal(d["S"].data, [0.5, 1.5, 2.5])
    assert d["K"].categories == ["off", "on"] and list(d["K"].data) == [1, 0, 1], (d["K"].categories, d["K"].data)
    assert d["C"].axes == ["a"] and d["C"].point_shape == (2, 2), (d["C"].axes, d["C"].point_shape)
    assert d["C"].elements == [["I", "Q"], None], d["C"].elements
    assert "C_dim1" not in d.axes and list(d["C"].point_labels) == [None, None]   # a data point isn't a sweep axis
    if path.parent.name != "oldform":                    # the file (3.0): on the value, only swept axes
        import h5py
        with h5py.File(path, "r") as f:
            assert f.attrs["lbd_version"] == "3.0" and "C_dim1" not in f["axes"], (f.attrs["lbd_version"], list(f["axes"]))
            assert f["values/C"].attrs["axes"] == "a" and list(f["values/C"].attrs["point_shape"]) == [2, 2]
    r, c = np.ogrid[0:2, 0:2]
    np.testing.assert_array_equal(d["C"].data, 100 * np.arange(3)[:, None, None] + 10 * r + c)
    m = d.meta
    assert m["sample"] == "chip – é"
    assert m["T_mK"] == 12
    assert list(m["names"]) == ["a", "b"]
    np.testing.assert_array_equal(np.ravel(m["vec"]), [1, 2, 3])
    np.testing.assert_array_equal(m["mat"], [[0, 1, 2], [3, 4, 5]])
    assert m["vna"]["ifbw_Hz"] == 1000.0 and m["vna"]["averages"] == 4
    assert d.style_name == "thesis"
    assert isinstance(d.matplotlib, str) and d.matplotlib, "plot matplotlib version"
    if path.parent.name == "plotolder":                  # an older LBD's view and styles: not read (spec §1.5)
        assert d.plot is None and d.plot_older, "an older view is not read"
        assert d.style is None and d.style_older and d.style_base is None and d.style_base_older, "older styles"
        return
    # the writer's view and style, with their versions (spec §1.5), read and drawn by lbd.plot
    places = path.parent.name != "plotkeep"              # (plotkeep/ has a view of its own: run_all.PLOT_KEEP)
    assert d.plot == {"lbd_view": 2, "kind": "heatmap", "values": ["M"], "plugins": {"lbd-demo": "1.2.0"},
                      "steps": [{"op": "subtract_mean", "along": "x"}], **({
        "drawings": [{"type": "crosslang_mark", "options": {"x": 1}}],
        "lbd": {"heatmap": {"axis_formats": {"x": "number"}, "plugins": {"crosslang": {"on": True}}}}} if places else {})}         and not d.plot_older, d.plot
    assert d.style["lbd_style"] == 4 and d.style["rcparams"]["font.size"] == 9, d.style
    drawn(d, places)


def check_plugin_data(path: Path, there: bool) -> None:
    """A plugin's results (spec §1.10), in plugins/ only (README.md, "Plugins fixture definition")."""
    got = lbd.plugin_data(path, "lbd-demo")
    if not there:
        assert got is None, f"plugin_data of a file without /plugins: {got}"
        return
    assert (got["plugin"], got["version"], got["written"]) == ("lbd-demo", "1.2.0", "2026-12-04T09:30:00.125Z"), got
    assert got["from"] == {"contribution": "find-peaks", "parameters": {"height": 0.5}}, got["from"]
    assert got["count"] == 2, got["count"]
    np.testing.assert_array_equal(got["positions"], [1.0, 3.0])
    np.testing.assert_array_equal(got["table"], [[0, 1, 2], [10, 11, 12]])
    assert list(got["names"]) == ["first", "zweite – ü"], got["names"]
    assert got["details"]["method"] == "local maxima", got["details"]
    np.testing.assert_array_equal(got["details"]["widths"], [0.1, 0.2])


def drawn(d: lbd.Dataset, places: bool = False) -> None:
    """`d` drawn by lbd.plot with its saved view and style, without a single warning (an older or
    unreadable view or style would warn). The preset "thesis" isn't on every computer: the
    built-in style is chosen."""
    import warnings

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import lbd.plot as lp

    from lbd.plot import additions, kinds

    # the view's drawing addition and plot options, as a plugin would register them (plan 30, 0f)
    drawn_by = []
    additions.register(additions.Addition("crosslang_mark", "Mark", lambda o: o,
                                          lambda fig, ax, model, d, spec, style, o: drawn_by.append("mark")))
    kinds.register_option(kinds.PlotOption("crosslang", "heatmap", "Options", lambda o: o,
                                           lambda fig, ax, model, d, spec, style, o: drawn_by.append("option")))
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            fig = lp.plot(d, style="default")
        plt.close(fig)
    finally:
        additions.ADDITIONS.pop("crosslang_mark")
        kinds.PLOT_OPTIONS.pop(("heatmap", "crosslang"))
    assert drawn_by == (["option", "mark"] if places else []), drawn_by


def check_live(path: Path) -> None:
    assert not Path(str(path) + ".writing").exists(), "the .writing file is left"
    d = lbd.load(path)
    assert d.title == "Live – ü", d.title
    s = d["S21"].data
    assert s.dtype == np.complex128 and s.shape == (3, 3), s.shape
    np.testing.assert_array_equal(s[:2], np.arange(1, 3)[:, None] + 1j * np.arange(1, 4)[None, :])
    assert np.all(np.isnan(s[2])), "power 3 is not measured"
    np.testing.assert_array_equal(d["time"].data, [0, 1, 2, 3])
    np.testing.assert_array_equal(d["T"].data, [0, 10, 20, 30])
    assert d["T"].measured is None and d["S21"].measured is None
    assert d["n"].data.dtype == np.int32
    np.testing.assert_array_equal(d["n"].data, [[0, 3, 0], [7, 0, 0]])
    np.testing.assert_array_equal(d["n"].measured, [[False, True, False], [True, False, False]])
    assert d["state"].elements == ["ground", "excited"]
    assert d.lbd_version == "1.3" and d.labels.tags == ["live"] and d.labels.star, (d.lbd_version, d.labels)


def check_groups(path: Path) -> None:
    d = lbd.load(path)
    # a group, labels and a data point (cov): 3.0; as LBD 2.0 wrote it (oldform/): 2.1
    assert d.lbd_version == ("2.1" if path.parent.name == "oldform" else "3.0"), d.lbd_version
    assert d.labels.tags == ["groups"], d.labels
    assert d.groups["AB"].order == ["A", "B"] and d.groups["PQR"].order == ["P", "Q", "R"]
    np.testing.assert_array_equal(d["A"].data, [1, 2, 3])
    np.testing.assert_array_equal(d["B"].data, [10, 10, 20, 15, 25, 35])
    np.testing.assert_array_equal(d["B"].parent, [0, 1, 1, 2, 2, 2])
    assert d["A"].unit == "V" and d["B"].group == "AB" and d["C"].group is None
    assert d["f"].dims == [("A", "B")] and d["h"].dims == [("A", "B"), ("C",)]
    np.testing.assert_array_equal(d["f"].data, [110, 210, 220, 315, 325, 335])
    np.testing.assert_array_equal(d["q"].data, [1.5, 3.0, 4.5])
    assert d["h"].shape == (6, 3)
    np.testing.assert_array_equal(d["h"].data[5], [3, 35, 38])
    assert d["cov"].point_shape == (2, 2) and d["cov"].shape == (6, 2, 2)
    np.testing.assert_array_equal(d["cov"].data[4], [[3, 25], [25, -3]])
    assert d["n"].data.dtype == np.int16
    np.testing.assert_array_equal(d["n"].data, [1, 0, 0, 0, 2, 0])
    np.testing.assert_array_equal(d["n"].measured, [True, False, False, False, True, False])
    np.testing.assert_array_equal(d["Q"].data, [0, 0, 1, 0, 1, 2])
    np.testing.assert_array_equal(d["R"].parent, [2, 4, 5, 5])
    np.testing.assert_array_equal(d["u"].data, [10, 20, 21, 30, 31, 32])
    np.testing.assert_array_equal(d["w"].data, [210, 310, 320, 321])
    m = d.to_dense("f")
    np.testing.assert_array_equal(m["B"].data, [10, 15, 20, 25, 35])
    assert np.isnan(m["f"].data[0, 1]) and m["f"].data[2, 3] == 325


def check_open(path: Path) -> None:
    """lbd.open reads the same parts as lbd.load (plan 6d)."""
    whole = lbd.load(path)
    with lbd.open(path) as d:
        for name, v in whole.values.items():
            o = d.values[name]
            assert o.shape == v.shape, name
            if v.data.ndim:
                np.testing.assert_array_equal(o.data[-1], v.data[-1], err_msg=name)
                np.testing.assert_array_equal(o.data[0], v.data[0], err_msg=name)
            np.testing.assert_array_equal(np.asarray(o.data), v.data, err_msg=name)
        if d.groups:
            np.testing.assert_array_equal(d.to_dense("f")["f"].data, whole.to_dense("f")["f"].data)
            assert [r["w"].data.tolist() for _, r in d.rows("w", by="P")] == \
                [r["w"].data.tolist() for _, r in whole.rows("w", by="P")]


def check_rplus(path: Path) -> None:
    d = lbd.load(path)
    np.testing.assert_array_equal(d["y"].data, [0, 0, 7, 0, 0])
    assert d.meta["edit_count"] == 1 and d.title == "R plus"
    assert d.labels.tags == ["kept"], d.labels
    assert [e["changed"] for e in d.edited] == [["values/y"]], d.edited     # plan 31: the edit is noted
    assert d.edited[0]["when"] and d.edited[0]["by"], d.edited


def check_rfill(path: Path) -> None:
    d = lbd.load(path)
    np.testing.assert_array_equal(d["y"].data, [1, 2, 3, 4, 5])
    assert d.title == "R fill", d.title
    assert d.edited == [], f"filling points never measured is not an edit: {d.edited}"


def first_measured(d: lbd.Dataset):
    """The first measured float point of `d`: (value name, index), or None."""
    for name, v in d.values.items():
        data = np.asarray(v.data)
        if data.dtype.kind != "f" or not data.size:
            continue
        measured = ~np.isnan(data)
        if v.measured is not None:
            if np.shape(v.measured) != data.shape:
                continue
            measured &= np.asarray(v.measured, bool)
        if measured.any():
            return name, tuple(np.argwhere(measured)[0])
    return None


def check_resave(path: Path) -> None:
    """The file loaded and saved back over a copy of itself with only the title changed, without
    overwrite: allowed, its data and `edited` kept. Then a save over a fresh copy that changes one
    measured number, without overwrite: refused, the copy byte-identical, nothing left beside it."""
    import shutil
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", lbd.LBDWarning)     # an older view, a setting not saved: said elsewhere
        original = lbd.load(path)
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / path.name
            shutil.copy2(path, copy)
            d = lbd.load(copy)
            d.title = "resaved by python"
            d.save(copy)
            again = lbd.load(copy)
            assert again.title == "resaved by python", again.title
            for name, v in original.values.items():
                np.testing.assert_array_equal(np.asarray(again[name].data), np.asarray(v.data), err_msg=name)
            assert again.edited == original.edited, (again.edited, original.edited)
            shutil.copy2(path, copy)
            before = copy.read_bytes()
            d = lbd.load(copy)
            where = first_measured(d)
            assert where is not None, "no measured float point to change"
            name, index = where
            d[name].data[index] += 1
            try:
                d.save(copy)
            except lbd.LBDError as e:
                assert "already holds measured data" in str(e) and f"values/{name}" in str(e), str(e)
            else:
                raise AssertionError(f"a save changing measured {name} without overwrite was not refused")
            assert copy.read_bytes() == before, "the refused save changed the file"
            left = sorted(q.name for q in Path(tmp).iterdir())
            assert left == [path.name], f"the refused save left {left}"


def check_notsaved(path: Path) -> None:
    d = lbd.load(path)
    np.testing.assert_array_equal(d["y"].data, [1.0, 2.0])
    assert dict(d.meta) == {"ok": 1}, d.meta


def check_labels(path: Path) -> None:
    import re

    d = lbd.load(path)
    assert d.lbd_version == "1.3", d.lbd_version
    assert d.labels == {"star": True, "project": "Chip – é/Run 1", "users": ["Ana", "Bo"], "tags": ["checked"],
                        "comment": "ü – note"}, d.labels
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z", d.labels.written or ""), d.labels.written
    with tempfile.TemporaryDirectory() as tmp:          # saved to another file: the same labels, the same time
        d.save(Path(tmp) / "copy.lbd")
        c = lbd.labels(Path(tmp) / "copy.lbd")
        assert c == d.labels and c.written == d.labels.written, c


def check_derived(path: Path) -> None:
    """A plugin's analysis saved from Explore (README.md, "Derived result fixture definition")."""
    import re

    d = lbd.load(path)
    assert d.title == "Sweep – Demo peak fit" and d.parent_id == "01936d2a-7e10-7000-8000-00000000c0de", (d.title, d.parent_id)
    np.testing.assert_array_equal(d["f"].data, [4e9, 5e9, 6e9])
    np.testing.assert_array_equal(d["power"].data, [-30.0, -20.0])
    assert d["f"].unit == "Hz" and d["power"].unit == "dBm" and d["data"].unit == "dB"
    np.testing.assert_array_equal(d["data"].data, [[1, 5, 2], [11, 15, 12]])
    np.testing.assert_array_equal(d["centre"].data, [5e9, np.nan])
    np.testing.assert_array_equal(d["width"].data, [2e8, np.nan])
    np.testing.assert_array_equal(d["centre_error"].data, [1e8, np.nan])
    np.testing.assert_array_equal(d["width_error"].data, [2e6, np.nan])
    assert d["centre"].unit == "Hz" and d["centre"].axes == ["power"]
    np.testing.assert_array_equal(d["curve"].data, [[0.5, 5, 0.5], [np.nan] * 3])
    df = d.meta["derived_from"]
    assert set(df) == {"layout", "plugin", "plugin_version", "contribution", "parameters", "files", "ids", "steps",
                       "errors", "seed", "made", "lbd"}, sorted(df)
    assert df["seed"] == 2 ** 53 - 1, df["seed"]
    assert df["layout"] == 1 and df["files"] == ["sweep.lbd"] and df["ids"] == [d.parent_id], df
    assert (df["plugin"], df["plugin_version"], df["contribution"]) == ("lbd-demo", "0.1.0", "analyses/peak_fit"), df
    assert json.loads(df["parameters"]) == {"background": "constant"}, df["parameters"]
    assert df["lbd"].startswith("python lbd ") and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z", df["made"]), df
    assert df["errors"] == {"centre": "centre_error", "width": "width_error"}, df["errors"]
    steps = json.loads(df["steps"])
    assert len(steps) == 3 and steps[0] == {"value": "S21", "form": None}, steps
    assert steps[1]["op"] == "lbd-demo:add_offset" and steps[1]["params"]["offset"] == 2, steps[1]
    assert steps[2]["analysis"] == "lbd-demo:peak_fit" and steps[2]["version"] == "0.1.0", steps[2]
    rows = steps[2]["rows"]   # one entry per row, in order; a failed row has its error's text
    assert len(rows) == 2 and [r["error"] is not None for r in rows] == [False, True], rows
    assert steps[2]["stopped"] is False and steps[2]["seed"] == 2 ** 53 - 1, steps[2]
    assert d.meta["source_meta"] == {"sample": "chip – é"}, d.meta


def check_converted(path: Path) -> None:
    """A demo table converted by LBD's test plugin (README.md, "Converted file definition")."""
    import re

    d = lbd.load(path)
    assert d.title == "Demo table" and d.created == "2026-01-02T03:04:05+00:00", (d.title, d.created)
    np.testing.assert_array_equal(d["time"].data, [0.0, 1.0, 2.0])
    np.testing.assert_array_equal(d["signal"].data, [1.5, 2.5, 4.0])
    assert (d["time"].unit, d["time"].label, d["signal"].unit, d["signal"].label) == ("s", "Time", "V", "Signal")
    assert d.meta["rows"] == 3 and d.id is not None and d.parent_id is None
    note = dict(d.meta["derived_from"])
    assert set(note) == {"layout", "plugin", "plugin_version", "contribution", "parameters", "files", "ids",
                         "sha256", "size", "modified", "made", "lbd"}, sorted(note)
    assert (note["layout"], note["plugin"], note["plugin_version"], note["contribution"], note["parameters"]) == (
        1, "lbd-demo", "0.1.0", "converters/demo_table", "{}"), note
    assert note["files"] == ["converted.demo.txt"] and note["ids"] == [""] and list(note["size"]) == [69], note
    assert len(note["sha256"]) == 1 and re.fullmatch(r"[0-9a-f]{64}", note["sha256"][0]), note
    assert len(note["modified"]) == 1 and note["lbd"].startswith("python lbd"), note


root = Path(sys.argv[1])
failed = False
for name, test in (("fixture.lbd", check), ("live.lbd", check_live), ("groups.lbd", check_groups),
                   ("fixture.lbd", check_open), ("groups.lbd", check_open), ("rplus.lbd", check_rplus),
                   ("labels.lbd", check_labels), ("notsaved.lbd", check_notsaved), ("rfill.lbd", check_rfill),
                   ("derived.lbd", check_derived),
                   ("converted.lbd", check_converted),
                   ("*.lbd", check_resave)):
    for p in sorted(root.glob(f"*/{name}")):
        if test is check_resave and not (p.parent / "fixture.lbd").is_file():
            continue                                    # only the fixtures' folders (not a later step's)
        what = {check_open: "(opened) ", check_resave: "(resaved) "}.get(test, "")
        try:
            test(p)
            print(f"  python reads {p.parent.name:7s} {p.name:11s} {what}OK")
        except Exception as e:  # noqa: BLE001 - report every failure, then exit non-zero
            failed = True
            print(f"  python reads {p.parent.name:7s} {p.name:11s} {what}FAILED: {type(e).__name__}: {e}")
sys.exit(1 if failed else 0)
