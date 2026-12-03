"""Format 1.2 (plan 6a): elements of an axis, and the shape of a data point; format 3.0 (plan 19,
19.16): a data point is stored on its value, files of the old form (role "point" axes) still read."""

import json

import h5py
import numpy as np
import pytest

import lbd
import lbd.plot as lp


@pytest.fixture()
def path(tmp_path):
    return tmp_path / "e.lbd"


def to_old_form(path, version="1.2"):
    """Rewrite a 3.0 file in the form LBD 1.2 – 2.1 wrote: each dimension of a data point an axis
    `<value>_dim<k>` (role "point", 0 … n−1, its elements), listed last in the value's `axes`."""
    with h5py.File(path, "a") as f:
        f.attrs["lbd_version"] = version
        for name, ds in f["values"].items():
            if "point_shape" not in ds.attrs:
                continue
            shape = [int(n) for n in np.atleast_1d(ds.attrs["point_shape"])]
            elements = json.loads(ds.attrs["point_elements"]) if "point_elements" in ds.attrs else [None] * len(shape)
            names = []
            for k, n in enumerate(shape):
                axis = f["axes"].create_dataset(f"{name}_dim{k + 1}", data=np.arange(n))
                axis.attrs["unit"], axis.attrs["label"], axis.attrs["role"] = "", f"{name} (dim{k + 1})", "point"
                if elements[k] is not None:
                    axis.attrs.create("elements", np.array(elements[k], dtype=object), dtype=h5py.string_dtype("utf-8"))
                names.append(f"{name}_dim{k + 1}")
            ds.attrs["axes"] = ",".join([a for a in str(ds.attrs["axes"]).split(",") if a] + names)
            for key in ("point_shape", "point_elements", "point_labels"):
                if key in ds.attrs:
                    del ds.attrs[key]


def test_an_axis_with_elements_is_written_and_read(path):
    d = lbd.Dataset()
    d.add_axis("state", elements=["ground", "excited"], label="Prepared state")
    d.add_axis("device", [1, 2, 5], elements=["Q1", "état 1", "量子"])
    d.add_axis("t", np.linspace(0, 1, 3))
    d.add_value("I", np.zeros((2, 3)), axes=["state", "t"])
    d.save(path)
    r = lbd.load(path)
    assert r.axes["state"].elements == ["ground", "excited"]
    assert list(r.axes["state"].data) == [0, 1]              # numbered itself
    assert r.axes["device"].elements == ["Q1", "état 1", "量子"]
    assert list(r.axes["device"].data) == [1, 2, 5]
    assert r.axes["t"].elements is None and r.axes["t"].point_of is None
    with h5py.File(path, "r") as f:
        assert f.attrs["lbd_version"] == "1.2"
        assert "role" not in f["axes/state"].attrs


def test_elements_may_repeat(path):
    d = lbd.Dataset()
    d.add_axis("step", elements=["ref", "sample", "ref", "sample"])
    d.save(path)
    assert lbd.load(path).axes["step"].elements == ["ref", "sample", "ref", "sample"]


def test_wrong_elements_are_refused_with_what_to_do():
    d = lbd.Dataset()
    with pytest.raises(lbd.LBDError, match="3 elements for 2 positions"):
        d.add_axis("x", [0, 1], elements=["a", "b", "c"])
    with pytest.raises(TypeError, match="elements must be texts"):
        d.add_axis("x", [0, 1], elements=["a", 2])
    with pytest.raises(TypeError, match="list of texts"):
        d.add_axis("x", [0, 1], elements="ab")
    with pytest.raises(lbd.LBDError, match="coordinates \\(data\\) or its elements"):
        d.add_axis("x")


def test_elements_changed_by_hand_are_checked_at_save(path):
    d = lbd.Dataset()
    d.add_axis("state", elements=["ground", "excited"])
    d.axes["state"].elements = ["ground"]
    with pytest.raises(lbd.LBDError, match="1 elements for 2 positions"):
        d.save(path)


def test_bad_elements_in_a_file_are_ignored_with_a_warning(path):
    d = lbd.Dataset()
    d.add_axis("state", elements=["ground", "excited"])
    d.save(path)
    with h5py.File(path, "a") as f:
        f["axes/state"].attrs.create("elements", np.array(["only one"], dtype=object), dtype=h5py.string_dtype())
        f["axes/state"].attrs["role"] = "nonsense"
    with pytest.warns(lbd.LBDWarning) as caught:
        r = lbd.load(path)
    assert r.axes["state"].elements is None and r.axes["state"].point_of is None
    text = " ".join(str(w.message) for w in caught)
    assert "elements" in text and "unknown role" in text


def test_a_vector_per_data_point(path):
    d = lbd.Dataset()
    d.add_axis("amp", np.linspace(0, 0.5, 4), unit="V")
    b = np.arange(12.0).reshape(4, 3)
    v = d.add_value("bloch", b, axes=["amp"], shape=(3,), elements=["x", "y", "z"])
    assert v.axes == ["amp"] and v.dims == [("amp",)] and v.point_shape == (3,)
    assert list(d.axes) == ["amp"]                     # the data point isn't a sweep axis
    d.save(path)
    r = lbd.load(path)
    assert np.array_equal(r.values["bloch"].data, b)
    assert r.values["bloch"].axes == ["amp"] and r.values["bloch"].point_shape == (3,)
    assert r.values["bloch"].elements == [["x", "y", "z"]]
    assert list(r.axes) == ["amp"]
    assert lbd.info(path).values["bloch"].point_shape == (3,)
    with h5py.File(path, "r") as f:                    # the file (3.0): on the value, only swept axes
        assert f.attrs["lbd_version"] == "3.0" and list(f["axes"]) == ["amp"]
        assert f["values/bloch"].attrs["axes"] == "amp" and list(f["values/bloch"].attrs["point_shape"]) == [3]
        assert json.loads(f["values/bloch"].attrs["point_elements"]) == [["x", "y", "z"]]
        assert "point_labels" not in f["values/bloch"].attrs


def test_a_matrix_per_data_point_with_one_dimension_numbered(path):
    d = lbd.Dataset()
    d.add_axis("amp", np.linspace(0, 0.5, 4))
    d.add_value("cov", np.zeros((4, 2, 2)), axes="amp", shape=(2, 2), elements=[["I", "Q"], None])
    d.save(path)
    r = lbd.load(path)
    assert r.values["cov"].point_shape == (2, 2)
    assert r.values["cov"].elements == [["I", "Q"], None]
    assert r.values["cov"].axes == ["amp"] and r.values["cov"].shape == (4, 2, 2)


def test_a_data_point_needs_its_shape_said():
    d = lbd.Dataset()
    d.add_axis("x", np.arange(5))
    with pytest.raises(lbd.LBDError, match=r"say so with shape=\(3,\)"):
        d.add_value("r", np.zeros((5, 3)), axes=["x"])


def test_the_value_axes_come_first():
    d = lbd.Dataset()
    d.add_axis("x", np.arange(5))
    with pytest.raises(lbd.LBDError, match="axes come first"):
        d.add_value("r", np.zeros((3, 5)), axes=["x"], shape=(3,))
    with pytest.raises(lbd.LBDError, match=r"not shape=\(4,\)"):
        d.add_value("r", np.zeros((5, 3)), axes=["x"], shape=(4,))


def test_elements_of_a_data_point_are_checked():
    d = lbd.Dataset()
    d.add_axis("x", np.arange(5))
    with pytest.raises(lbd.LBDError, match="2 elements for 3 positions"):
        d.add_value("r", np.zeros((5, 3)), axes=["x"], shape=(3,), elements=["u", "v"])
    with pytest.raises(lbd.LBDError, match="one list of elements per dimension"):
        d.add_value("c", np.zeros((5, 2, 2)), axes=["x"], shape=(2, 2), elements=[["I", "Q"]])
    with pytest.raises(lbd.LBDError, match="give shape= too"):
        d.add_value("s", np.zeros(5), axes=["x"], elements=["a"])
    with pytest.raises(TypeError, match="shape must be a tuple"):
        d.add_value("s", np.zeros((5, 3)), axes=["x"], shape="3")


def test_point_labels_are_written_and_read(path):
    d = lbd.Dataset()
    d.add_axis("amp", np.arange(4.0))
    d.add_value("cov", np.zeros((4, 2, 2)), axes="amp", shape=(2, 2), elements=[["I", "Q"], ["I", "Q"]],
                point_labels=["row", "column"])
    d.save(path)
    r = lbd.load(path).values["cov"]
    assert r.point_labels == ["row", "column"] and r.elements == [["I", "Q"], ["I", "Q"]]
    with pytest.raises(lbd.LBDError, match="point_labels must have one entry per dimension"):
        d.add_value("c2", np.zeros((4, 2, 2)), axes="amp", shape=(2, 2), point_labels=["row"])


def test_a_data_point_needs_no_name_of_its_own_in_the_file(path):
    """An axis may be called anything, also what a 2.0 file called a dimension (r_dim1)."""
    d = lbd.Dataset()
    d.add_axis("x", np.arange(5))
    d.add_axis("r_dim1", [0, 1, 2])
    d.add_value("r", np.zeros((5, 3)), axes=["x"], shape=(3,))
    d.save(path)
    assert set(lbd.load(path).axes) == {"x", "r_dim1"}


def test_a_file_without_data_points_keeps_its_lowest_version(path):
    d = lbd.Dataset()
    d.add_axis("x", np.arange(5))
    d.add_value("y", np.zeros(5), axes="x")
    d.save(path)
    assert lbd.load(path).lbd_version == "1.2"


def test_files_of_the_old_form_read_to_the_same_model(path):
    """LBD 1.2 – 2.1 stored a data point's dimensions as axes (role "point"): read into the same
    value as a 3.0 file, the axes gone from `d.axes`; the plot names stay those of the file."""
    from lbd.io import _flat_view

    d = lbd.Dataset()
    d.add_axis("amp", np.arange(4.0))
    d.add_value("bloch", np.arange(12.0).reshape(4, 3), axes="amp", shape=(3,), elements=["x", "y", "z"])
    d.add_value("cov", np.zeros((4, 2, 2)), axes="amp", shape=(2, 2), elements=[["I", "Q"], None])
    d.save(path)
    new = lbd.load(path)
    to_old_form(path, "2.1")
    old = lbd.load(path)
    assert list(old.axes) == ["amp"]
    for name in ("bloch", "cov"):
        a, b = new.values[name], old.values[name]
        assert (a.axes, a.point_shape, a.elements, a.point_labels) == (b.axes, b.point_shape, b.elements, b.point_labels)
        assert np.array_equal(a.data, b.data)
    assert _flat_view(old).values["cov"].axes == ["amp", "cov_dim1", "cov_dim2"]    # saved views name these
    assert _flat_view(new).values["cov"].axes == ["amp", "cov[1]", "cov[2]"]
    with pytest.warns(lbd.LBDWarning, match=r"saved as LBD format 3\.0 \(it was 2\.1\)"):
        old.save(path)                                               # written again: the new form
    with h5py.File(path, "r") as f:
        assert f.attrs["lbd_version"] == "3.0" and list(f["axes"]) == ["amp"]


def test_a_wrong_point_shape_is_a_clear_error(path):
    d = lbd.Dataset()
    d.add_axis("x", np.arange(5))
    d.add_value("r", np.zeros((5, 3)), axes=["x"], shape=(3,), elements=["u", "v", "w"])
    d.save(path)
    with h5py.File(path, "a") as f:
        f["values/r"].attrs["point_shape"] = np.array([4])
    with pytest.raises(lbd.LBDError, match=r"doesn't end with its point_shape \(4,\)"):
        lbd.load(path)
    with h5py.File(path, "a") as f:
        f["values/r"].attrs["point_shape"] = np.array([3])
        f["values/r"].attrs["point_elements"] = '[["u", "v"]]'
    with pytest.warns(lbd.LBDWarning, match="isn't one text per position"):
        assert lbd.load(path).values["r"].elements == [None]


def test_a_one_point_one_value_file_is_unchanged(path):
    d = lbd.Dataset()
    d.add_axis("x", np.arange(5))
    v = d.add_value("y", np.zeros(5), axes="x")
    assert v.point_shape == () and v.elements == [] and v.dims == [("x",)]


def test_a_data_point_changed_by_hand_is_checked_at_save(path):
    d = lbd.Dataset()
    d.add_axis("x", np.arange(5))
    v = d.add_value("r", np.zeros((5, 3)), axes=["x"], shape=(3,), elements=["u", "v", "w"])
    v.point_shape = (4,)
    with pytest.raises(lbd.LBDError, match=r"point_shape=\(4,\)"):
        d.save(path)
    v.point_shape = (3,)
    v.elements = [["u", "v"]]
    with pytest.raises(lbd.LBDError, match="2 elements for 3 positions"):
        d.save(path)
    v.elements = [None]
    d.save(path)
    assert lbd.load(path).values["r"].elements == [None]


def test_a_point_axis_no_value_uses_is_read_as_a_sweep_axis(path):
    d = lbd.Dataset()
    d.add_axis("x", np.arange(5))
    d.save(path)
    with h5py.File(path, "a") as f:
        f["axes/x"].attrs["role"] = "point"
    with pytest.warns(lbd.LBDWarning, match="read as a sweep axis"):
        r = lbd.load(path)
    assert r.axes["x"].point_of is None


def test_a_point_axis_also_swept_is_refused(path):
    d = lbd.Dataset()
    d.add_axis("x", np.arange(3))
    d.add_value("r", np.zeros((3, 3)), axes=["x"], shape=(3,))
    d.add_axis("x2", np.arange(3))
    d.add_value("s", np.zeros((3, 3)), axes=["x", "x2"])
    d.save(path)
    to_old_form(path)
    with h5py.File(path, "a") as f:
        f["values/s"].attrs["axes"] = "r_dim1,x"       # r_dim1 swept first: not s's data point
    with pytest.raises(lbd.LBDError, match="can't be both"):
        lbd.load(path)


def test_the_flat_view_has_an_axis_per_dimension():
    """Drawing code (lbd.plot, the viewer) sees an axis per dimension, a data point's marked."""
    from lbd.io import _flat_view

    d = lbd.Dataset()
    d.add_axis("x", np.arange(5))
    d.add_value("cov", np.zeros((5, 2, 2)), axes="x", shape=(2, 2), elements=[["I", "Q"], None])
    flat = _flat_view(d)
    assert flat.values["cov"].axes == ["x", "cov[1]", "cov[2]"]
    assert flat.axes["cov[1]"].point_of == "cov" and flat.axes["cov[1]"].elements == ["I", "Q"]
    assert flat.axes["cov[2]"].label == "cov dimension 2"
    assert flat.values["cov"].data is d.values["cov"].data          # shared, not copied
    assert _flat_view(flat) is flat and list(d.axes) == ["x"]


def tomography():
    d = lbd.Dataset()
    d.add_axis("amp", np.arange(4.0))
    d.add_value("bloch", np.arange(12.0).reshape(4, 3), axes="amp", shape=(3,), elements=["x", "y", "z"],
                label="Bloch vector")
    d.add_value("cov", np.arange(16.0).reshape(4, 2, 2), axes="amp", shape=(2, 2), elements=[["I", "Q"], ["I", "Q"]],
                label="Covariance")
    d.add_value("t3", np.zeros((4, 2, 2, 2)), axes="amp", shape=(2, 2, 2))
    return d


@pytest.mark.parametrize("value, offered", [("bloch", {"curve", "bars", "scatter"}),
                                            ("cov", {"matrix", "bars3d", "curve"}), ("t3", set())])
def test_each_data_point_offers_its_plot_types(value, offered):
    """Plan 19 (19.16): a vector Curves, Bars, Scatter; a matrix Matrix, 3D bars, Curves; three or
    more dimensions none. A type not offered says why and which are; lp.plot says the same."""
    from lbd.plot import render

    d = render.flat(tomography())
    for name, kind in render.kinds.KINDS.items():
        why = kind.fits(d, value)
        assert (why is None) == (name in offered), (name, why)
        if why and offered:
            assert "isn't offered for a value whose data point is" in why and "it can be shown as" in why
        elif why:
            assert "read them with lbd.load" in why
    with pytest.raises(render.RenderError, match="Heat map isn't offered"):
        lp.plot(tomography(), "heatmap", "bloch")


def test_curves_of_a_matrix_are_one_per_entry_all_named():
    from lbd.plot import render
    from lbd.plot.style import Style

    d = tomography()
    spec = render.resolve_spec(d, {"values": ["cov"], "kind": "curve"}, warn_unused=False)
    assert spec["series"] == "cov[1·2]" and spec["slices"] == []
    model = render.prepare_curves(render.for_kind(d, "curve"), spec, Style())
    assert [label for _, label in model.lines] == ["I·I", "I·Q", "Q·I", "Q·Q"]
    assert np.array_equal(render.for_kind(d, "curve").values["cov"].data[:, 1], d.values["cov"].data[:, 0, 1])


def test_select_draws_the_chosen_entries_of_a_matrix(tmp_path):
    """Plan 28 item 21: `select` {series axis: [positions]} draws those curves only, named by
    their entries; a saved view keeps it; typed wrong it is an error, saved wrong a warning."""
    from lbd.plot import render
    from lbd.plot.style import Style

    d = tomography()
    chosen = {"values": ["cov"], "kind": "curve", "select": {"cov[1·2]": [3, 0, 3]}}
    spec = render.resolve_spec(d, chosen)
    assert spec["select"] == {"cov[1·2]": [0, 3]}                   # in order, once each
    model = render.prepare_curves(render.for_kind(d, "curve"), spec, Style())
    assert [label for _, label in model.lines] == ["I·I", "Q·Q"] and model.ids == [("cov", 0), ("cov", 3)]
    ax = lp.plot(d, **{k: v for k, v in chosen.items() if k != "values"}, values="cov").axes[0]
    assert [t.get_text() for t in ax.get_legend().get_texts()] == ["I·I", "Q·Q"]
    looks = [{"value": "cov", "index": 1, "color": "red"}]          # a look of a curve not chosen waits for it
    lp.plot(d, "curve", "cov", select=chosen["select"], lines=looks)
    with pytest.warns(render.RenderWarning, match="matches no curve"):
        lp.plot(d, "curve", "cov", select=chosen["select"], lines=[{"value": "cov", "index": 7, "color": "red"}])

    d.plot = chosen
    d.save(tmp_path / "chosen.lbd")
    assert render.resolve_spec(lbd.load(tmp_path / "chosen.lbd"), {})["select"] == {"cov[1·2]": [0, 3]}

    for wrong, match in (({"amp": [0]}, "along the series axis"), ({"cov[1·2]": [4]}, "from 0 to 3"),
                         ({"cov[1·2]": []}, "choose at least one"), ([0, 1], "select must be")):
        with pytest.raises(render.RenderError, match=match):
            render.resolve_spec(d, {**chosen, "select": wrong})
    d.plot = {**chosen, "select": {"cov[1·2]": [9]}}
    with pytest.warns(render.RenderWarning, match="saved view: select: .* every curve is drawn instead"):
        assert "select" not in render.resolve_spec(d, {})


def test_scatter_of_a_vector_draws_one_element_against_another():
    from lbd.plot import render

    d = tomography()
    spec = render.resolve_spec(d, {"values": ["bloch"], "kind": "scatter"}, warn_unused=False)
    assert (spec["values"], spec["x"], spec["color"]) == (["bloch.y"], "bloch.x", "amp")    # by the sweep
    ax = lp.plot(d, "scatter", "bloch.z", x="bloch.x").axes[0]
    assert ax.get_xlabel() == "Bloch vector x" and ax.get_ylabel() == "Bloch vector z"
    xs, ys = np.concatenate([np.asarray(c.get_offsets()) for c in ax.collections]).T   # a collection per colour step
    assert np.array_equal(xs, d.values["bloch"].data[:, 0]) and np.array_equal(ys, d.values["bloch"].data[:, 2])
    assert render.needed_values(d, spec) == ["bloch"]                   # read from the file: the vector


def test_categories_name_a_values_numbers(path):
    """Plan 19 (19.6): number k of a value is `categories[k]`; written as the attribute categories;
    a file gets the minor version with them (1.4, 2.2; 3.0 has them)."""
    d = lbd.Dataset()
    d.add_axis("shot", np.arange(5.0))
    d.add_value("state", [0, 1, 1, np.nan, 0], axes="shot", categories=["ground", "excited"])
    d.save(path)
    r = lbd.load(path)
    assert r.values["state"].categories == ["ground", "excited"] and r.lbd_version == "1.4"
    with h5py.File(path, "r") as f:
        assert list(f["values/state"].attrs["categories"]) == ["ground", "excited"]
    with pytest.raises(lbd.LBDError, match=r"whole numbers 0 … 1"):
        d.add_value("bad", [0, 2, 1, 0, 0], axes="shot", categories=["ground", "excited"])
    with pytest.raises(lbd.LBDError, match=r"whole numbers 0 … 1"):
        d.add_value("half", [0, 0.5, 1, 0, 0], axes="shot", categories=["ground", "excited"])
    with h5py.File(path, "a") as f:
        f["values/state"].attrs["categories"] = np.array([1, 2])
    with pytest.warns(lbd.LBDWarning, match="categories that aren't a list of texts"):
        assert lbd.load(path).values["state"].categories is None
    with h5py.File(path, "a") as f:
        f.attrs["lbd_version"] = "1.4"
    d2 = lbd.Dataset()
    d2.add_axis("x", np.arange(3.0))
    d2.add_value("bloch", np.zeros((3, 3)), axes="x", shape=(3,))
    d2.add_value("n", [0, 1, 0], axes="x", categories=["a", "b"])
    d2.save(path, overwrite=True)                    # another file under the name (plan 31)
    assert lbd.load(path).lbd_version == "3.0"


def test_categories_name_the_ticks_the_colours_and_the_csv(path):
    d = lbd.Dataset()
    d.add_axis("p", np.arange(3.0))
    d.add_axis("shot", np.arange(6.0))
    d.add_value("state", np.array([[0, 1, 1, 0, 1, 0]] * 3, dtype=float), axes=["p", "shot"],
                categories=["ground", "excited"])
    ax = lp.plot(d, "curve", "state", x="shot").axes[0]
    assert [t.get_text() for t in ax.get_yticklabels()] == ["ground", "excited"]
    fig = lp.plot(d, "heatmap", "state", x="shot", y="p")
    assert [t.get_text() for t in fig.axes[1].get_yticklabels()] == ["ground", "excited"]    # the colour bar
    assert "state: 0 = ground, 1 = excited" in lp.table(d, "curve", "state", x="shot").comments
    d.save(path)
    with h5py.File(path, "a") as f:
        f["values/state"][0, 0] = 5                     # a number without a category
    with pytest.warns(lbd.LBDWarning, match="those numbers are shown as numbers"):
        lbd.load(path)
