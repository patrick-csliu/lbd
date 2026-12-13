"""A saved or unsaved fit is never lost, misplaced, mixed up or replaced without being named (plan 37: the
13 findings of the independent review of the results kept per value and direction). Values are a sum of a slope
along each axis, so every fit's answer is known (test_fit_combinations.py)."""

import json

import h5py
import numpy as np
import pytest
from test_analysis_tab import saved
from test_fit_combinations import AXES, SLOPE, client, made, panel  # noqa: F401 - the fixture

import lbd
from lbd_viewer import analysis_tab, files, plugin_results, plugin_values

NAME = "lbd-fit"


def run(p, at=None, scope="all", **params):
    return p.run(scope, at, **{"model": "line", **params})


def sets(path):
    return {k: v for k, v in (lbd.plugin_data(path, NAME) or {}).items() if isinstance(v, dict) and "state" in v}


def test_the_sliders_are_the_plots_whatever_place_is_asked(client):  # noqa: F811
    """1: a place chosen earlier, along an axis that is a slider now, was fitted at one place and filed at another."""
    path = made(client, 3, "sliders")
    p, _ = panel(client, path, 3, "t", "curve")                          # traces along B, A a slider at 1
    got = p.ask("shown", {"A": 2, "B": 3})
    assert got["at"] == {"A": 1, "B": 3}
    run(p, {"A": 2, "B": 3}, scope="one")
    row = p.ask("shown", {"A": 2, "B": 3})
    assert row["row"]["numbers"]["intercept"][0] == pytest.approx(7 + SLOPE["A"] * 1 + SLOPE["B"] * AXES["B"][0][3])


def test_a_save_that_fails_half_way_leaves_the_earlier_fit(client, monkeypatch):  # noqa: F811
    """3: the old group was deleted before the new one was written."""
    path = made(client, 2, "half way")
    p, _ = panel(client, path, 2, "t", "curve")
    run(p)
    saved(client, p)
    before = sets(path)["v_along_t"]
    run(p, model="polynomial")
    (asked,) = p.ask("save")["proposals"]
    real, n = h5py.Group.create_dataset, []

    def full(self, *a, **k):
        n.append(1)
        if len(n) > 3:
            raise OSError(28, "No space left on device")
        return real(self, *a, **k)

    monkeypatch.setattr(h5py.Group, "create_dataset", full)
    assert client.post(f"/api/plugins/proposals/{asked['id']}", json={}).status_code != 200
    monkeypatch.undo()
    after = sets(path)["v_along_t"]
    assert after["model"] == "Line" and np.array_equal(after["slope"], before["slope"])
    with h5py.File(path) as f:
        assert plugin_results.NEW not in f["plugins"] and plugin_results.NEW not in f["plugins/lbd-fit"]
    assert client.post(f"/api/plugins/proposals/{p.ask('save')['proposals'][0]['id']}", json={}).status_code == 200
    assert sets(path)["v_along_t"]["model"].startswith("Polynomial")


@pytest.mark.parametrize("method", files.EDIT_METHODS)
def test_what_lbd_writes_never_drops_a_fit_not_saved_yet(client, method):  # noqa: F811
    """4, 5: metadata, a view, another fit saved or removed: the file's version changes, its data doesn't."""
    path = made(client, 2, f"writes {method}")
    p, _ = panel(client, path, 2, "t", "curve")
    q, _ = panel(client, path, 2, "B", "curve")
    run(p), run(q)
    saved(client, q)                                                     # the other direction is saved
    assert p.ask("shown")["all"]["kept"] is False

    def names():
        return {v["name"] for v in client.get("/api/file", params={"path": str(path), "explore": True}).json()["values"]}

    assert "lbd-fit/v_along_t/slope" in names()
    for k in range(3):
        files.edit_data_file(path, lambda f, k=k: f.require_group("meta").attrs.__setitem__("note", k), method)
        assert p.ask("shown")["row"]["numbers"]["slope"][0] == pytest.approx(SLOPE["t"]) and "lbd-fit/v_along_t/slope" in names()
    part = client.get("/api/file/plugin-parts", params={"path": str(path)}).json()
    client.post("/api/file/plugin-parts/remove", json={"path": str(path), "plugin": NAME, "group": "v_along_B", "version": part["version"]}).raise_for_status()
    assert p.ask("shown")["all"]["kept"] is False
    saved(client, p)                                                     # … and it can still be saved
    assert list(sets(path)) == ["v_along_t"]


def test_a_write_of_another_program_does_drop_it(client):  # noqa: F811
    """… while anything else may have changed the data."""
    path = made(client, 2, "another program")
    p, _ = panel(client, path, 2, "t", "curve")
    run(p)
    files.edit_data_file(path, lambda f: f.require_group("meta").attrs.__setitem__("note", 1))
    with h5py.File(path, "a") as f:
        f["values/v"][...] = f["values/v"][...] * 2
    files.edit_data_file(path, lambda f: f["meta"].attrs.__setitem__("note", 2))
    assert panel(client, path, 2, "t", "curve")[0].ask("shown")["all"] is None


def test_a_run_that_ends_after_lbd_wrote_is_kept(client, monkeypatch):  # noqa: F811
    path = made(client, 2, "during a save")
    p, _ = panel(client, path, 2, "t", "curve")
    real = analysis_tab.results_of

    def meanwhile(r, at):
        files.edit_data_file(path, lambda f: f.require_group("meta").attrs.__setitem__("note", 1))
        return real(r, at)

    monkeypatch.setattr(analysis_tab, "results_of", meanwhile)
    assert run(p)["made_note"] is None
    assert p.ask("shown")["all"] is not None


@pytest.mark.filterwarnings("ignore:unreadable.lbd")
def test_a_set_that_cant_be_read_any_more_is_replaced_and_named_not_left_beside(client):  # noqa: F811
    """6: points were added since; the new fit went beside the old one, and a figure drew the old."""
    path = made(client, 2, "unreadable")
    p, _ = panel(client, path, 2, "t", "curve")
    run(p)
    saved(client, p)
    with h5py.File(path, "a") as f:
        f["plugins/lbd-fit"].move("v_along_t", "v")                      # (the name of plan 36's test build)
        for name, data in (("axes/B", np.append(AXES["B"][0], 9.0)), ("values/v", np.vstack([f["values/v"][...], f["values/v"][:1]]))):
            kept = dict(f[name].attrs)
            del f[name]
            f.create_dataset(name, data=data).attrs.update(kept)
    q, _ = panel(client, path, 2, "t", "curve")
    run(q)
    asked = saved(client, q)
    assert asked["replaced"].startswith("Fit of v along t: Line") and list(sets(path)) == ["v"]
    assert sets(path)["v"]["slope"].shape == (5,)


def test_a_stopped_run_takes_the_place_of_nothing_it_didnt_reach(client, monkeypatch):  # noqa: F811
    """7: the curves' own fits and the whole earlier run were gone."""
    path = made(client, 2, "stopped")
    p, _ = panel(client, path, 2, "t", "curve")
    run(p, {"B": 3}, scope="one")
    real = analysis_tab.results_of

    def cut(r, at):
        r.rows[:], r.state = r.rows[:1], "stopped"
        return real(r, at)

    def stop():
        monkeypatch.setattr(analysis_tab, "results_of", cut)
        page = p.ask("run", params={"model": "polynomial"}, scope="all")
        for _ in range(400):
            page = client.get(f"/api/explore/{p.id}/analyses/{page['run']}").json()
            if page["state"] != "running":
                break
            __import__("time").sleep(0.02)
        monkeypatch.undo()
        return page

    stop()
    assert p.ask("shown", {"B": 3})["from"]["scope"] == "one"            # not reached: its own fit stays
    assert p.ask("shown", {"B": 3})["all"]["not_done"] == 3
    run(p)
    assert "earlier results of every curve stay" in stop()["made_note"]
    assert p.ask("shown")["from"]["params"]["model"] == "line" and p.ask("shown")["all"]["not_done"] == 0


def test_a_fit_of_a_fits_parameter_goes_when_that_is_made_again(client):  # noqa: F811
    """8: its old line stayed over the new numbers."""
    path = made(client, 2, "fit of a fit")
    p, _ = panel(client, path, 2, "t", "curve")
    run(p)
    name = "lbd-fit/v_along_t/intercept"

    def second():
        from test_analysis_tab import Panel

        return Panel(client, path, {"kind": "curve", "x": "B", "values": [name]}, value=name)

    q = second()
    run(q)
    assert q.ask("shown")["row"]["numbers"]["slope"][0] == pytest.approx(SLOPE["B"])
    run(p, constraints={"slope": {"fixed": 50.0}})
    assert second().ask("shown")["all"] is None


def test_two_things_never_share_a_name(client):  # noqa: F811
    """9: value `a` along `b_along_c`, and value `a_along_b` along `c`; a dataset of that name."""
    d = lbd.Dataset(title="names")
    d.add_axis("b_along_c", np.arange(5.0))
    d.add_axis("c", np.arange(4.0))
    grid = np.arange(5.0)[:, None] * 2 + np.arange(4.0)[None] * 3
    d.add_value("a", grid, axes=["b_along_c", "c"])
    d.add_value("a_along_b", grid * 10, axes=["b_along_c", "c"])
    path = d.save(client.data / "names.lbd")
    from test_analysis_tab import Panel

    one = Panel(client, path, {"kind": "curve", "x": "b_along_c", "series": "c", "values": ["a"]}, value="a")
    two = Panel(client, path, {"kind": "curve", "x": "c", "series": "b_along_c", "values": ["a_along_b"]}, value="a_along_b")
    run(one), run(two)
    slopes = {v["name"]: v["shape"] for v in client.get("/api/file", params={"path": str(path), "explore": True}).json()["values"] if v["name"].endswith("/slope")}
    assert sorted(slopes.values()) == [[4], [5]]
    saved(client, one), saved(client, two)
    of = {json.dumps([g["from"]["value"], g["from"]["along"]]): float(np.mean(g["slope"])) for g in sets(path).values()}
    assert of == {'["a", "b_along_c"]': pytest.approx(2), '["a_along_b", "c"]': pytest.approx(30)}
    analysis_tab.store().forget_all(), plugin_values.made().forget_all()
    assert Panel(client, path, {"kind": "curve", "x": "c", "series": "b_along_c", "values": ["a_along_b"]},
                 value="a_along_b").ask("shown")["row"]["numbers"]["slope"][0] == pytest.approx(30)


def test_long_names_and_long_reasons_can_be_saved(client):  # noqa: F811
    """10: 63 characters for a name, 64 KB for an attribute, whatever the alphabet."""
    long = "a_value_with_a_name_of_almost_the_longest_there_may_be_here"
    d = lbd.Dataset(title="long")
    d.add_axis("another_rather_long_name_of_an_axis", np.arange(5.0))
    d.add_value(long, np.arange(5.0) * 2, axes="another_rather_long_name_of_an_axis")
    path = d.save(client.data / "long.lbd")
    from test_analysis_tab import Panel

    p = Panel(client, path, {"kind": "curve", "x": "another_rather_long_name_of_an_axis", "values": [long]}, value=long)
    run(p)
    saved(client, p)
    (name,) = sets(path)
    assert len(name) <= 63 and name.startswith("a_value_with_a_name")
    r = analysis_tab.Results(plugin="p", version="1", name="n", tab="Fit", value="v", form=None, along="x", across=None, axes=["a"], params={},
                             steps=[], columns=[], numbers={}, errors={}, state=np.ones(5000, dtype=np.uint8), notes=["ö" * 400] * 50,
                             doubts={(i,): ["振幅が誤差より小さい " * 5] for i in range(5000)})
    size = len(json.dumps([analysis_tab.why_to_keep(r), analysis_tab._few(r.notes)], ensure_ascii=False).encode("utf-8"))
    assert 20_000 < size < 50_000


def test_the_metadata_are_of_the_fit_they_name(client):  # noqa: F811
    """11: after Remove, and after Propose fit metadata…, one fit's numbers stood beside another's words."""
    path = made(client, 2, "metadata")
    p, _ = panel(client, path, 2, "t", "curve")
    run(p, model="polynomial")
    saved(client, p, None)
    lbd_meta = lbd.load(path).meta["fit"]
    assert lbd_meta["along"] == "t" and "c0_min" in lbd_meta
    got = client.get("/api/file/plugin-parts", params={"path": str(path)}).json()
    assert "fit/c0_min" in got["parts"][0]["sets"][0]["meta"]
    client.post("/api/file/plugin-parts/remove", json={"path": str(path), "plugin": NAME, "group": "v_along_t", "version": got["version"]}).raise_for_status()
    assert "c0_min" not in lbd.load(path).meta.get("fit", {})
    # another fit's metadata aren't taken out with this one
    q, _ = panel(client, path, 2, "B", "curve")
    run(p), saved(client, p, None)
    run(q), saved(client, q, None)
    got = client.get("/api/file/plugin-parts", params={"path": str(path)}).json()
    of = {s["group"]: s["meta"] for s in got["parts"][0]["sets"]}
    assert of["v_along_t"] == [] and "fit/slope_min" in of["v_along_B"]
    import sys

    from test_analysis_tab import PLUGIN

    sys.path.insert(0, str(PLUGIN / "src"))
    try:
        from lbd_fit.files import propose_metadata
    finally:
        sys.path.pop(0)
    said = propose_metadata(str(path)).changes
    assert said["fit/along"] == "B" and said["fit/slope_min"] == pytest.approx(SLOPE["B"])


def test_save_is_of_the_run_the_page_shows(client):  # noqa: F811
    """12: another browser tab had fitted again: its run was saved."""
    path = made(client, 2, "two tabs")
    p, _ = panel(client, path, 2, "t", "curve")
    run(p)
    shown = p.ask("shown")["all"]["run"]
    run(p, constraints={"slope": {"fixed": 9.0}})
    body = {**p.of, "run": shown}
    r = client.post(f"/api/explore/{p.id}/analysis-tab/save", json=body)
    assert r.status_code != 200 and "another run of these curves" in r.json()["detail"]
    body["run"] = p.ask("shown")["all"]["run"]
    assert client.post(f"/api/explore/{p.id}/analysis-tab/save", json=body).status_code == 200


def test_the_question_names_the_operations(client):  # noqa: F811
    """13: "Line" after an operation took the place of "Line" without one, in the same words."""
    path = made(client, 2, "operations")
    p, _ = panel(client, path, 2, "t", "curve")
    run(p)
    saved(client, p)
    client.post(f"/api/explore/{p.id}/render", json={"settings": {"ops": [{"op": "subtract_mean", "along": "x"}]}}).raise_for_status()
    run(p)
    asked = saved(client, p)
    assert asked["text"].startswith("Fit of v along t after Subtract the mean: Line") and asked["replaced"].startswith("Fit of v along t: Line")


def test_one_curve_against_another_value_is_fitted_over_its_own_x(client):  # noqa: F811
    """Found by the random runs: curves drawn against a value have an x each; the start was a server error."""
    b, t = np.arange(3.0), np.linspace(0, 4, 21)
    d = lbd.Dataset(title="against")
    d.add_axis("B", b)
    d.add_axis("t", t)
    w = t[None] * (1 + b[:, None])
    d.add_value("w", w, axes=["B", "t"])
    d.add_value("v", 2 + 3 * w, axes=["B", "t"])
    path = d.save(client.data / "against.lbd")
    from test_analysis_tab import Panel

    p = Panel(client, path, {"kind": "curve", "x": "w", "series": "B", "values": ["v"]}, value="v")
    assert p.ask("start", {"B": 2}, {"model": "line"})["numbers"]["slope"] == pytest.approx(3)
    assert p.ask("shown")["cant_every"]
    run(p, {"B": 2}, scope="one")
    got = p.ask("shown", {"B": 2})
    assert got["row"]["numbers"]["slope"][0] == pytest.approx(3) and max(got["curves"][0]["x"]) == pytest.approx(12)
