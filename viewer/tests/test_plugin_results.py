"""Plan 30e steps 3d.10–11: a plugin's results kept in a data file (`/plugins/<plugin-id>/`) and its
metadata proposals (plugin_results.py), with LBD's test plugin (tests/plugins/lbd-demo: its file
actions `keep_results` and `propose_meta`).

Data safety is what these prove: nothing is written before the user confirms; then only
`/plugins/<plugin-id>` (or the ticked `/meta` entries) changes, and every other byte of the
file's content (axes, values, masks, labels, saved views, other metadata) is untouched, compared by
checksums; a file changed meanwhile is refused; a file being measured is never written."""

import hashlib
import json
import re

import h5py
import lbd
import numpy as np
import pytest
from fastapi.testclient import TestClient

from lbd_viewer.server import AppState, create_app

from plugin_helpers import TEST_PLUGINS, make_plugin

DEMO = TEST_PLUGINS / "lbd-demo"


def _file(path):
    d = lbd.Dataset(title="Sweep")
    d.meta.update({"sample": "A1", "fridge": {"T_mxc": 0.012}})
    d.add_axis("x", np.arange(5.0), unit="V")
    d.add_value("y", np.arange(5.0) ** 2, axes="x")
    d.add_value("z", np.arange(5.0) + 1j, axes="x")
    d.add_value("ok", np.array([True, True, False, True, True]), axes="x")
    d.save(path)
    lbd.set_plot(path, spec={"kind": "curve", "values": ["y"]})          # a saved view
    lbd.set_labels(path, tags=["kept"], comment="labels stay as they are")
    return path


def checksums(path, leave_out=()):
    """{object or attribute: sha256 of its contents} for everything in the file except the
    groups `leave_out` (e.g. "plugins", "meta") and what is under them."""
    out = {}

    def attrs(name, obj):
        for k, v in obj.attrs.items():
            out[f"{name}@{k}"] = hashlib.sha256(np.asarray(v).tobytes() + repr(np.asarray(v).dtype).encode()).hexdigest()

    def visit(name, obj):
        if name.split("/")[0] in leave_out:
            return
        attrs(name, obj)
        if isinstance(obj, h5py.Dataset):
            out[name] = hashlib.sha256(np.asarray(obj[()]).tobytes() + repr(obj.dtype).encode()).hexdigest()
        else:
            out[name] = "group"

    with h5py.File(path, "r") as f:
        attrs("/", f)
        f.visititems(visit)
    return out


@pytest.fixture()
def folder(tmp_path):
    root = tmp_path / "data"
    root.mkdir()
    _file(root / "a.lbd")
    return root


def _viewer(cfg, folder, dev_folders):
    state = AppState(cfg, token="t")
    state.preview_processes = False
    state.plugins.use_options(dev_folders=dev_folders)
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    client.post("/api/roots", json={"path": str(folder)}).raise_for_status()
    return client, state


@pytest.fixture()
def viewer(cfg, folder):
    client, state = _viewer(cfg, folder, [DEMO])
    yield client, state
    state.close()


def call(client, name, path, plugin="lbd-demo"):
    r = client.post(f"/api/plugins/{plugin}/call", json={"kind": "file_actions", "name": name, "args": {"path": str(path)}})
    assert r.status_code == 200, r.text
    return r.json()


def log_of(state, plugin="lbd-demo"):
    return (state.plugins.logs.folder / plugin / "plugin.log").read_text(encoding="utf-8")


# ---- results kept in the file (step 10)

def test_results_are_written_only_after_the_user_confirms(viewer, folder):
    client, state = viewer
    path = folder / "a.lbd"
    before_bytes = path.read_bytes()
    before = checksums(path)
    got = call(client, "keep_results", path)
    (p,) = got["proposals"]
    assert p["kind"] == "results" and p["plugin"] == "lbd-demo" and p["name"] == "a.lbd"
    assert p["text"] == "the names of its 3 values" and p["replaces"] is False
    assert p["contents"] == "2 numbers, 1 list, 1 group, 1 array of 3 numbers"
    assert got["result"]["value"] is None                 # the proposal isn't the page's result
    assert path.read_bytes() == before_bytes              # asked, nothing written
    assert "proposal" in log_of(state)

    r = client.post(f"/api/plugins/proposals/{p['id']}", json={})
    assert r.status_code == 200, r.text
    assert r.json()["written"] == ["/plugins/lbd-demo"]
    assert checksums(path, leave_out=("plugins",)) == before          # nothing else touched
    with h5py.File(path, "r") as f:
        g = f["plugins/lbd-demo"]
        assert g.attrs["plugin"] == "lbd-demo" and g.attrs["version"] == "0.1.0"
        assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z", g.attrs["written"])
        assert json.loads(g.attrs["from"]) == {"kind": "file_actions", "contribution": "keep_results", "parameters": {}}
        assert g.attrs["values"] == 3 and list(g.attrs["names"]) == ["ok", "y", "z"]
        assert g["steps"][()].tolist() == [0.0, 1.0, 2.0] and bool(g["check"].attrs["passed"])
    # the Python module reads it back as the format says (lbd.plugin_data)
    kept = lbd.plugin_data(path, "lbd-demo")
    assert kept["from"]["contribution"] == "keep_results" and kept["steps"].tolist() == [0.0, 1.0, 2.0]
    # the file still reads as before, with its data, labels and view
    d = lbd.load(path)
    assert d.values["y"].data.tolist() == [0, 1, 4, 9, 16] and lbd.labels(path).comment == "labels stay as they are"
    assert "kept in" in log_of(state) or "wrote its results" in log_of(state)
    # an answer is given once
    assert client.post(f"/api/plugins/proposals/{p['id']}", json={}).status_code == 404


def test_the_files_details_list_a_part_and_remove_deletes_only_it(viewer, folder):
    client, _ = viewer
    path = folder / "a.lbd"
    before = checksums(path)
    (p,) = call(client, "keep_results", path)["proposals"]
    client.post(f"/api/plugins/proposals/{p['id']}", json={}).raise_for_status()
    got = client.get("/api/file/plugin-parts", params={"path": str(path)}).json()
    (part,) = got["parts"]
    assert part["plugin"] == "lbd-demo" and part["version"] == "0.1.0" and part["from"]["contribution"] == "keep_results"
    assert part["contents"] == "2 numbers, 1 list, 1 group, 1 array of 3 numbers"
    # a second run replaces the part whole, and says so when asking
    (again,) = call(client, "keep_results", path)["proposals"]
    assert again["replaces"] is True
    client.delete(f"/api/plugins/proposals/{again['id']}").raise_for_status()

    r = client.post("/api/file/plugin-parts/remove", json={"path": str(path), "plugin": "lbd-demo",
                                                           "version": got["version"]})
    assert r.status_code == 200, r.text
    assert r.json()["parts"] == []
    assert checksums(path) == before                     # /plugins gone with its last part: as before
    with h5py.File(path, "r") as f:
        assert "plugins" not in f


def test_a_file_without_plugin_parts_has_none(viewer, folder):
    client, _ = viewer
    got = client.get("/api/file/plugin-parts", params={"path": str(folder / "a.lbd")}).json()
    assert got["parts"] == [] and got["version"]


def test_a_dropped_proposal_writes_nothing(viewer, folder):
    client, _ = viewer
    path = folder / "a.lbd"
    before_bytes = path.read_bytes()
    (p,) = call(client, "keep_results", path)["proposals"]
    assert client.delete(f"/api/plugins/proposals/{p['id']}").json() == {"dropped": True}
    assert client.post(f"/api/plugins/proposals/{p['id']}", json={}).status_code == 404
    assert path.read_bytes() == before_bytes


def test_a_file_changed_meanwhile_is_refused(viewer, folder):
    client, _ = viewer
    path = folder / "a.lbd"
    (p,) = call(client, "keep_results", path)["proposals"]
    lbd.set_labels(path, comment="changed by someone else")
    before_bytes = path.read_bytes()
    r = client.post(f"/api/plugins/proposals/{p['id']}", json={})
    assert r.status_code == 409 and "changed since it was shown; nothing was written" in r.json()["detail"]
    assert path.read_bytes() == before_bytes


def test_what_lbd_doesnt_take_is_said_and_never_written(cfg, folder, tmp_path):
    """A plugin that doesn't declare writes, a file the call wasn't given, a file being measured:
    each refused with the plugin's name, in its log too, and nothing written."""
    other = _file(folder / "b.lbd")
    writing = folder / "c.lbd.writing"
    writing.write_bytes(b"being measured")
    plugin = make_plugin(tmp_path / "plugins", "lbd-keeper", f"""\
        from lbd.plugins import FileResults

        def keep(path, ctx=None):
            return FileResults(path, {{"n": 1}})

        def other(path, ctx=None):
            return [FileResults({str(other)!r}, {{"n": 1}}), "the rest"]
        """, """
        [[contributions.file_actions]]
        name = "keep"
        title = "Keep"
        function = "PACKAGE.calls:keep"
          [contributions.file_actions.parameters.path]
          x-lbd-kind = "file"
          title = "The file"

        [[contributions.file_actions]]
        name = "other"
        title = "Other"
        function = "PACKAGE.calls:other"
          [contributions.file_actions.parameters.path]
          x-lbd-kind = "file"
          title = "The file"
        """, name="Keeper")
    client, state = _viewer(cfg, folder, [plugin])
    try:
        sums = {p: p.read_bytes() for p in (folder / "a.lbd", other, writing)}
        (r,) = call(client, "keep", folder / "a.lbd", plugin="lbd-keeper")["proposals"]
        assert r["kind"] == "refused" and "Keeper 0.1.0 (Keep)" in r["text"] and "writes = false" in r["text"]
        got = call(client, "other", folder / "a.lbd", plugin="lbd-keeper")
        assert got["result"]["value"] == "the rest"
        assert "a file this call wasn't given" in got["proposals"][0]["text"]
        (r,) = call(client, "keep", writing, plugin="lbd-keeper")["proposals"]
        assert "being measured" in r["text"]
        assert {p: p.read_bytes() for p in sums} == sums
        assert "didn't take what it handed back" in log_of(state, "lbd-keeper")
    finally:
        state.close()


# ---- metadata proposals (step 11)

def test_only_the_ticked_metadata_is_written(viewer, folder):
    client, state = viewer
    path = folder / "a.lbd"
    before = checksums(path, leave_out=("meta",))
    with h5py.File(path, "r") as f:
        meta_before = {k: v for k, v in f["meta"].attrs.items()}
    (p,) = call(client, "propose_meta", path)["proposals"]
    assert p["kind"] == "meta" and p["why"] == "the number of values, counted by LBD Demo"
    assert p["changes"] == [{"key": "value_count", "old_text": None, "new_text": "3"},
                            {"key": "demo/checked", "old_text": None, "new_text": "yes"}]
    assert checksums(path, leave_out=("meta",)) == before

    r = client.post(f"/api/plugins/proposals/{p['id']}", json={"keys": ["value_count"]})
    assert r.status_code == 200, r.text
    assert r.json()["written"] == ["/meta/value_count"]
    assert checksums(path, leave_out=("meta",)) == before          # data, labels, view: untouched
    with h5py.File(path, "r") as f:
        assert f["meta"].attrs["value_count"] == 3
        assert "demo" not in f["meta"]                               # not ticked: not written
        assert {k: v for k, v in f["meta"].attrs.items() if k != "value_count"} == meta_before
        assert f["meta/fridge"].attrs["T_mxc"] == 0.012
    assert lbd.info(path).edited == []                                # no `edited` entry: not measured data
    assert "value_count: (none) → 3" in log_of(state)
    # proposing it again: what the file holds already isn't asked
    (again,) = call(client, "propose_meta", path)["proposals"]
    assert [c["key"] for c in again["changes"]] == ["demo/checked"]
    client.post(f"/api/plugins/proposals/{again['id']}", json={"keys": ["demo/checked"]}).raise_for_status()
    with h5py.File(path, "r") as f:
        assert f["meta/demo"].attrs["checked"] == "yes"


def test_a_metadata_proposal_for_a_changed_file_is_refused(viewer, folder):
    client, _ = viewer
    path = folder / "a.lbd"
    (p,) = call(client, "propose_meta", path)["proposals"]
    lbd.set_labels(path, comment="changed meanwhile")
    before_bytes = path.read_bytes()
    r = client.post(f"/api/plugins/proposals/{p['id']}", json={"keys": ["value_count"]})
    assert r.status_code == 409 and "changed since it was shown" in r.json()["detail"]
    assert path.read_bytes() == before_bytes


def test_nothing_ticked_or_a_key_not_proposed_is_refused(viewer, folder):
    client, _ = viewer
    path = folder / "a.lbd"
    before_bytes = path.read_bytes()
    (p,) = call(client, "propose_meta", path)["proposals"]
    r = client.post(f"/api/plugins/proposals/{p['id']}", json={"keys": []})
    assert r.status_code == 400 and "no change is ticked" in r.json()["detail"]
    (p,) = call(client, "propose_meta", path)["proposals"]
    r = client.post(f"/api/plugins/proposals/{p['id']}", json={"keys": ["sample"]})
    assert r.status_code == 400 and "isn't one of the proposed keys" in r.json()["detail"]
    assert path.read_bytes() == before_bytes


# ---- review 30e (#7, #9, #10)

PROPOSER = """\
from lbd.plugins import MetaProposal


def provenance(path, ctx=None):
    return MetaProposal(path, {"derived_from/sha256": "0" * 64, "derived_from/files": "other.csv"})


def note(path, ctx=None):
    return [MetaProposal(path, {"checked": True}, why="checked"), "the rest"]
"""


def _proposer(tmp_path):
    actions = "".join(f"""
        [[contributions.file_actions]]
        name = "{n}"
        title = "{n.title()}"
        function = "PACKAGE.calls:{n}"
          [contributions.file_actions.parameters.path]
          x-lbd-kind = "file"
          title = "The file"
        """ for n in ("provenance", "note"))
    return make_plugin(tmp_path / "plugins", "lbd-proposer", PROPOSER, actions, name="Proposer")


def test_lbds_own_note_of_where_a_file_came_from_cant_be_proposed(cfg, folder, tmp_path):
    """#7: /meta/derived_from is LBD's own note: a proposal for a key under it is refused, saying
    why, and nothing is asked or written."""
    path = folder / "a.lbd"
    client, state = _viewer(cfg, folder, [_proposer(tmp_path)])
    try:
        before_bytes = path.read_bytes()
        (r,) = call(client, "provenance", path, plugin="lbd-proposer")["proposals"]
        assert r["kind"] == "refused" and "Proposer 0.1.0 (Provenance)" in r["text"]
        assert "'derived_from/sha256' is part of 'derived_from', LBD's own note of where the file came from; " \
               "a plugin can't change it" in r["text"]
        assert path.read_bytes() == before_bytes
    finally:
        state.close()


def test_a_file_that_cant_be_read_is_one_refused_proposal_not_a_failed_call(cfg, folder, tmp_path):
    """#10: the file a proposal is for can't be read (damaged, locked, gone): that proposal is
    refused with the reason, the call's other results are still answered."""
    damaged = folder / "damaged.lbd"
    damaged.write_bytes(b"not an HDF5 file at all")
    client, state = _viewer(cfg, folder, [_proposer(tmp_path)])
    try:
        got = call(client, "note", damaged, plugin="lbd-proposer")
        assert got["result"]["value"] == "the rest"
        (r,) = got["proposals"]
        assert r["kind"] == "refused" and "damaged.lbd couldn't be read" in r["text"]
    finally:
        state.close()


def test_a_proposal_refused_for_now_can_be_answered_again(viewer, folder, monkeypatch):
    """#9: a refusal that may pass (nothing ticked, the file open in another program) keeps the
    proposal waiting, so the same dialog can write it; one for a file changed since it was shown
    can never be written: no longer waiting."""
    from lbd_viewer import files

    client, _ = viewer
    path = folder / "a.lbd"
    (p,) = call(client, "propose_meta", path)["proposals"]
    assert client.post(f"/api/plugins/proposals/{p['id']}", json={"keys": []}).status_code == 400
    real = files.edit_data_file

    def open_elsewhere(path, *args, **kwargs):
        raise files.DataEditError(f"{path.name} couldn't be changed; it may be open in another program. Close it there "
                                  "and try again")

    monkeypatch.setattr(files, "edit_data_file", open_elsewhere)
    r = client.post(f"/api/plugins/proposals/{p['id']}", json={"keys": ["value_count"]})
    assert r.status_code == 409 and "open in another program" in r.json()["detail"]
    monkeypatch.setattr(files, "edit_data_file", real)
    r = client.post(f"/api/plugins/proposals/{p['id']}", json={"keys": ["value_count"]})       # closed there: again
    assert r.status_code == 200, r.text
    assert r.json()["written"] == ["/meta/value_count"]
    assert client.post(f"/api/plugins/proposals/{p['id']}", json={}).status_code == 404       # answered once

    (p,) = call(client, "propose_meta", path)["proposals"]
    lbd.set_labels(path, comment="changed meanwhile")
    assert client.post(f"/api/plugins/proposals/{p['id']}", json={"keys": ["demo/checked"]}).status_code == 409
    assert client.post(f"/api/plugins/proposals/{p['id']}", json={"keys": ["demo/checked"]}).status_code == 404
