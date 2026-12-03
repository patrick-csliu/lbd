"""Plan 31: the viewer shows a file's `edited` note and who recovered it, and never changes
measured data itself (spec §7.1).

Every way the viewer writes into an existing finished file (labels, an id, Save view, a style
given to files) goes through files.edit_data_file; for each, in place and by copy and swap, the
axes, values and measured masks are byte for byte as before."""

import hashlib

import h5py
import numpy as np
import pytest

import lbd
from lbd import io as lbd_io
from lbd_viewer import files


def measured_parts(path) -> str:
    """A digest of a file's measured data: every dataset and its attributes under /axes, /values,
    /measured, in name order."""
    h = hashlib.sha256()
    with h5py.File(path, "r") as f:
        for top in ("axes", "values", "measured"):
            if top not in f:
                continue

            def add(name, obj, top=top):
                h.update(f"{top}/{name}".encode())
                for k in sorted(obj.attrs):
                    h.update(k.encode() + repr(obj.attrs[k]).encode())
                if isinstance(obj, h5py.Dataset):
                    h.update(np.ascontiguousarray(obj[()]).tobytes())

            f[top].visititems(add)
    return h.hexdigest()


def test_the_summary_has_the_edited_note_and_who_recovered(client, data_dir):
    p = data_dir / "curve.lbd"
    body = client.get("/api/file", params={"path": str(p)}).json()
    assert body["edited"] is None and body["recovered_by"] is None          # as measured
    d = lbd.load(p)
    d.values["a"].data = d.values["a"].data * 2
    d.save(p, overwrite=True)
    with h5py.File(p, "r+") as f:
        f.attrs["recovered_by"] = "python lbd 3.0.0"                       # as recover writes it
    body = client.get("/api/file", params={"path": str(p)}).json()
    assert [e["changed"] for e in body["edited"]] == [["values/a"]]
    assert body["edited"][0]["by"].startswith("python lbd ")
    assert body["recovered_by"] == "python lbd 3.0.0"


@pytest.mark.parametrize("method", files.EDIT_METHODS)
def test_no_viewer_edit_changes_measured_data(data_dir, method):
    p = data_dir / "sub" / "sweep.lbd"
    before = measured_parts(p)
    labels = lbd.Labels(star=True, tags=["checked"])
    edits = {
        "labels": lambda f: lbd_io._apply_labels(f, labels, p),
        "id": lambda f: f.attrs.__setitem__("id", "0192d4e2-7b3a-7c1e-9f2a-1c2b3d4e5f60"),
        "view": lambda f: lbd_io._apply_plot(f, lbd_io._plot_changes(spec={"kind": "curve"})),
        "style": lambda f: lbd_io._apply_plot(f, lbd_io._plot_changes(style_name="thesis")),
    }
    for name, change in edits.items():
        files.edit_data_file(p, change, method)
        assert measured_parts(p) == before, name


def test_what_the_viewer_saves_names_it(client, data_dir):
    """Plan 33 item 4: a file the viewer saves says the module and the viewer that saved it."""
    import lbd

    from lbd_viewer import VERSION_SHOWN

    assert lbd.io.program_name() == f"python lbd {lbd.version()['package']} (LBD Viewer {VERSION_SHOWN})"
