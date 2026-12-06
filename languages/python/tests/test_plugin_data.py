"""A plugin's results in the file (plan 30, 0e2.2; spec §1.10): `/plugins/<plugin-id>/`, read with
lbd.plugin_data; kept by every save, never counted as measured data."""

import json

import h5py
import numpy as np
import pytest

import lbd
from lbd import LBDError, LBDWarning

FROM = {"contribution": "find-peaks", "parameters": {"height": 0.5, "values": ["y"]}}


def measured(path):
    d = lbd.Dataset("measured")
    d.add_axis("x", np.arange(4.0), unit="s")
    d.add_value("y", np.arange(4.0) ** 2, axes="x")
    d.save(path)
    return path


def add_results(path, plugin_id="lbd-demo", **attrs):
    """What LBD Viewer writes after the user confirms (spec §1.10): the four attributes, then results."""
    with h5py.File(path, "r+") as f:
        g = f.require_group("plugins").create_group(plugin_id)
        g.attrs["plugin"] = plugin_id
        g.attrs["version"] = "1.2.0"
        g.attrs["written"] = "2026-12-04T09:30:00.125Z"
        g.attrs["from"] = json.dumps(FROM)
        for k, v in attrs.items():
            g.attrs[k] = v
        g.attrs["count"] = np.int64(2)
        g["positions"] = np.array([1.0, 3.0])
        g["table"] = np.arange(6.0).reshape(2, 3)
        g["fit"] = np.array([1 + 2j, 3 - 1j])
        g["names"] = np.array(["first", "second"], dtype=h5py.string_dtype())
        g["best"] = 2.5
        g.create_group("details").attrs["method"] = "local maxima"
        g["details/widths"] = np.array([0.1, 0.2])
    return path


def test_a_plugins_results_are_read_whole(tmp_path):
    p = add_results(measured(tmp_path / "a.lbd"))
    got = lbd.plugin_data(p, "lbd-demo")
    assert (got["plugin"], got["version"], got["written"]) == ("lbd-demo", "1.2.0", "2026-12-04T09:30:00.125Z")
    assert got["from"] == FROM                                          # the JSON object, read
    assert got["count"] == 2 and got["best"] == 2.5
    np.testing.assert_array_equal(got["positions"], [1.0, 3.0])
    np.testing.assert_array_equal(got["table"], [[0, 1, 2], [3, 4, 5]])   # in the file's order (spec §2)
    assert got["fit"].dtype == np.complex128 and list(got["fit"]) == [1 + 2j, 3 - 1j]
    assert list(got["names"]) == ["first", "second"]
    assert got["details"]["method"] == "local maxima"
    np.testing.assert_array_equal(got["details"]["widths"], [0.1, 0.2])


def test_no_results_from_that_plugin_is_none(tmp_path):
    p = measured(tmp_path / "a.lbd")
    assert lbd.plugin_data(p, "lbd-demo") is None                     # no /plugins at all
    add_results(p)
    assert lbd.plugin_data(p, "lbd-other") is None                    # another plugin's only


@pytest.mark.parametrize("bad", ["", "a/b", "..", 3, None])
def test_a_plugin_id_is_checked(tmp_path, bad):
    with pytest.raises(LBDError, match="plugin_id must be a plugin's id"):
        lbd.plugin_data(measured(tmp_path / "a.lbd"), bad)


def test_unreadable_parts_are_said(tmp_path):
    p = measured(tmp_path / "a.lbd")
    with h5py.File(p, "r+") as f:
        f.create_group("plugins")["lbd-flat"] = np.zeros(2)
        g = f["plugins"].create_group("lbd-demo")
        g.attrs["from"] = "{not json"
    with pytest.warns(LBDWarning, match=r"/plugins/lbd-demo@from is not valid JSON; it is given as its text"):
        assert lbd.plugin_data(p, "lbd-demo") == {"from": "{not json"}
    with pytest.raises(LBDError, match=r"/plugins/lbd-flat is a dataset, not a group"):
        lbd.plugin_data(p, "lbd-flat")


def test_every_save_keeps_the_results_and_they_are_not_measured_data(tmp_path):
    """Writers keep /plugins (spec §6), in place without overwrite and to another file; it is not
    measured data (spec §7.1): no `edited` entry."""
    p = measured(tmp_path / "a.lbd")
    add_results(p)
    want = lbd.plugin_data(p, "lbd-demo")
    d = lbd.load(p)
    d.title = "changed"
    d.save(p)                                                         # in place, without overwrite
    d.save(tmp_path / "b.lbd")                                        # to another file
    for q in (p, tmp_path / "b.lbd"):
        got = lbd.plugin_data(q, "lbd-demo")
        assert got.keys() == want.keys() and got["from"] == want["from"] and got["version"] == "1.2.0", q
        np.testing.assert_array_equal(got["table"], want["table"])
        assert lbd.load(q).edited == [] and lbd.info(q).lbd_version == "1.2", q   # no version needed for it


def test_a_view_records_the_plugins_its_parts_come_from(tmp_path):
    """The view key `plugins` ({plugin id: version}, plan 30, 0e2.3): accepted when a program sets a
    view, written and read back; every plot type takes it, so drawing says nothing about it."""
    import warnings

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import lbd.plot as lp

    d = lbd.load(measured(tmp_path / "a.lbd"))
    d.plot = {"kind": "curve", "plugins": {"lbd-demo": "1.2.0"}}
    d.save(tmp_path / "a.lbd")
    again = lbd.load(tmp_path / "a.lbd")
    assert again.plot == {"lbd_view": 2, "kind": "curve", "plugins": {"lbd-demo": "1.2.0"}}
    assert "plugins" in lbd.PLOT_SPEC_KEYS
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        plt.close(lp.plot(again, style="default"))
        plt.close(lp.plot(again, kind="scatter", plugins={"lbd-demo": "1.2.0"}, style="default"))


def add_value(path, name, data, axes, plugin_id="lbd-demo", unit="", label=None):
    """A value over the file's axes in a plugin's part (plan 35 §9, spec §1.10: §1.3's attributes)."""
    with h5py.File(path, "r+") as f:
        g = f.require_group("plugins").require_group(plugin_id)
        ds = g.create_dataset(name, data=data)
        ds.attrs["axes"] = axes
        ds.attrs["unit"] = unit
        ds.attrs["label"] = label or name


def test_values_a_plugin_keeps_are_plotted_like_the_files_own(tmp_path):
    import lbd.plot as lp
    from lbd.plot import render

    p = measured(tmp_path / "m.lbd")
    add_value(p, "fit", np.arange(4.0) ** 2 + 0.5, "x", label="Fit")
    add_value(p, "mean", np.float64(3.5), "", label="Mean")
    header = render.file_header(p)
    assert list(header.values) == ["y", "lbd-demo/fit", "lbd-demo/mean"]
    assert header.values["lbd-demo/fit"].data is None and header.values["lbd-demo/fit"].label == "Fit"
    d = render.file_values(p, ["y", "lbd-demo/fit"])
    assert d.values["lbd-demo/fit"].data == pytest.approx(np.arange(4.0) ** 2 + 0.5)
    fig = lp.plot(str(p), values=["y", "lbd-demo/fit"])
    assert len(fig.axes[0].lines) == 2
    # a reader loading the file leaves them out (spec §6); plugin_data reads them as arrays
    assert list(lbd.load(p).values) == ["y"] and lbd.plugin_data(p, "lbd-demo")["fit"].shape == (4,)
    # the default plot is still the file's first value
    assert lp.plot(str(p)).axes[0].get_ylabel().startswith("y")


def test_a_kept_value_that_doesnt_fit_the_files_axes_is_said_and_left_out(tmp_path):
    from lbd.plot import render

    p = measured(tmp_path / "m.lbd")
    add_value(p, "short", np.arange(3.0), "x")
    add_value(p, "elsewhere", np.arange(4.0), "t")
    with pytest.warns(LBDWarning, match="isn't one number per point") as said:
        header = render.file_header(p)
    assert len(said) == 2 and list(header.values) == ["y"]
