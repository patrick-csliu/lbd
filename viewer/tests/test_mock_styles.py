"""Plan 27 §3b.4: the mock files of every style_name / style_base / style combination (S1–S18), the
presets they name in the mock data's config folder, and what LBD does with each, read from its row."""

import json
import time
import warnings
from collections import Counter

import h5py
import matplotlib.pyplot as plt
import pytest
from fastapi.testclient import TestClient

import lbd
import lbd.plot as lp
import lbd.plot.api as plot_api
import mock_styles
from lbd.plot.presets import PresetStore
from lbd_viewer.config import Config
from lbd_viewer.server import AppState, create_app

ALL = {f"S{i}" for i in range(1, 20)}


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    folder = tmp_path_factory.mktemp("mock")
    config = folder / "_config"
    return folder, config, mock_styles.write_all(folder, config)


@pytest.fixture()
def presets_here(made, monkeypatch):
    """lp.plot finds the mock presets, as the viewer does with LBD_CONFIG_DIR=config."""
    monkeypatch.setenv("LBD_CONFIG_DIR", str(made[1]))
    return made


def plot_attrs(path):
    with h5py.File(path, "r") as f:
        return {k: (v.decode() if isinstance(v, bytes) else str(v)) for k, v in f["plot"].attrs.items()} if "plot" in f else {}


def flat(v, at=""):
    if isinstance(v, dict) and v:
        out = {}
        for k, x in v.items():
            out.update(flat(x, f"{at}.{k}" if at else k))
        return out
    return {at: v}


def test_every_combination_is_there_with_two_files_per_name(made):
    folder, config, rows = made
    assert {r.case for r in rows} == ALL
    assert all(r.kind == "style" and r.path.parent == folder / "Styles" and r.path.is_file() for r in rows)
    assert len({r.path for r in rows}) == len(rows)
    names = Counter(r.style["name"] for r in rows)
    assert all(n >= 2 for n in names.values()), names
    assert {"none", "default", "lab", "talk", "old-lab", "lab-2025", "paper"} <= set(names)
    assert {r.case for r in rows if r.style["name"] == "lab"} >= {"S5", "S6", "S7"}


def test_the_presets_are_in_the_mock_config_as_the_styles_page_stores_them(made):
    folder, config, rows = made
    store = PresetStore(config / "styles")
    assert {"lab", "talk", "group"} <= set(store.names()) and "lab-2025" not in store.names()
    assert store.renamed_from("group") == ["lab-2025"]
    assert store.preset("lab")["rcparams"] == mock_styles.LAB[-1]["rcparams"]
    assert store.older_names() == ["older-look"]                    # an older LBD's preset, not read
    assert (folder / "Styles" / mock_styles.STYLE_FILE).is_file()


def test_the_users_own_settings_folder_is_refused():
    import platformdirs
    from pathlib import Path

    own = Path(platformdirs.user_config_dir("lbd", appauthor=False, roaming=True))
    with pytest.raises(ValueError, match="your own LBD settings folder"):
        mock_styles.write_presets(own)


def test_healthy_leaves_out_the_cases_that_warn(tmp_path):
    rows = mock_styles.write_all(tmp_path, tmp_path / "_config", healthy=True)
    assert {r.case for r in rows} == ALL - set(mock_styles.WARNS)
    assert not any(r.expect == "warn" for r in rows)


def test_each_files_attributes_are_as_its_row_says(made):
    folder, config, rows = made
    by_case = {}
    for r in rows:
        by_case.setdefault(r.case, []).append(r)
    s4_base = json.loads(plot_attrs(by_case["S4"][0].path)["style_base"])
    for r in rows:
        a = plot_attrs(r.path)
        name, base, own = r.style["name"], r.style["base"], r.style["own"]
        assert a.get("style_name", "none") == name, r.case
        # the base: none, not JSON, or the version of the preset the row names
        if base.startswith("none"):
            assert "style_base" not in a, r.case
        elif base == "not valid JSON":
            with pytest.raises(ValueError):
                json.loads(a["style_base"])
        else:
            saved = json.loads(a["style_base"])
            for v in (1, 2, 3):
                if f"lab, version {v} of 3" in base:
                    assert saved == mock_styles._whole(mock_styles.LAB[v - 1]), r.case
            if "the same base as S4" in base:
                assert saved == s4_base, r.case
            if "newer LBD" in base:
                assert "shadow" in saved["lbd"] and "animation" in saved
            if "bad value" in base:
                assert saved["rcparams"]["font.size"] == "huge"
        # its own changes: the settings the row lists, and no others
        if own == "none":
            assert "style" not in a, r.case
            assert r.style["settings"] == "none" and r.style["set_with"].startswith("none")
        else:
            assert set(flat(json.loads(a["style"]))) - {"lbd_style"} == set(r.style["settings"]) - {"lbd_style"}, r.case
            assert r.style["set_with"] in ("Style section", "All style settings", "JSON only", "an older LBD")
        # stamped: the title and the metadata say the case
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", lbd.LBDWarning)          # S18's base, said in the next test
            d = lbd.info(r.path)
        assert d.title == f"{r.case} · {r.words}" and d.title.endswith(r.path.stem)
        assert d.meta["mock"]["case"] == r.case and d.meta["mock"]["expect"] == r.expect
        assert d.meta["mock"]["style"]["base"] == base and d.description == r.description()


def test_each_file_draws_with_the_note_its_case_expects(presets_here):
    folder, config, rows = presets_here
    for r in rows:
        plot_api._WARNED_DIFFERENT.clear()                  # lp.plot says a difference once per name and run
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            fig = lp.plot(r.path)
        plt.close(fig)
        said = [str(w.message) for w in caught if issubclass(w.category, lbd.LBDWarning)]
        if not r.message:
            assert said == [], (r.case, said)
        else:
            text = "\n".join(said)
            assert all(m in text for m in r.message), (r.case, r.message, said)
        assert (r.expect == "warn") == any(mock_styles.DIFFERS not in s for s in said), (r.case, said)


def wait_listed(client, name, n):
    for _ in range(150):
        files = client.get(f"/api/styles/{name}/files").json()["files"]
        if len(files) >= n:
            return files
        time.sleep(0.1)
    raise AssertionError(f"{name}: {files}")


# the Library reads S18 and S19 in its own thread: their notes (LBDWarning) are notes there, as in the viewer, not
# the error pytest makes of it (pyproject's filterwarnings)
@pytest.mark.filterwarnings(f"ignore:.*{mock_styles.NOT_JSON}:lbd.LBDWarning")
@pytest.mark.filterwarnings(f"ignore:.*{mock_styles.OLDER}:lbd.LBDWarning")
def test_the_styles_page_lists_the_files_and_updates_the_old_ones(tmp_path):
    rows = mock_styles.write_all(tmp_path, tmp_path / "_config")
    state = AppState(Config(tmp_path / "_config"), token="t0k")
    state.preview_processes = False
    try:
        c = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
        c.headers["X-LBD-Token"] = "t0k"
        c.post("/api/roots", json={"path": str(tmp_path / "Styles")}).raise_for_status()
        listed = {s["name"]: s for s in c.get("/api/styles").json()}
        assert {"lab", "talk", "group"} <= set(listed) and listed["group"]["renamed_from"] == ["lab-2025"]

        lab = [r for r in rows if r.style["name"] == "lab"]
        files = wait_listed(c, "lab", len(lab))
        assert {f["path"] for f in files} == {str(r.path) for r in lab}
        talk = [r for r in rows if r.style["name"] == "talk"]
        assert {f["path"] for f in wait_listed(c, "talk", len(talk))} == {str(r.path) for r in talk}
        renamed = [r for r in rows if r.style["name"] == "lab-2025"]      # through group's renamed_from
        files = wait_listed(c, "group", len(renamed))
        assert {(f["path"], f["style_name"]) for f in files} == {(str(r.path), "lab-2025") for r in renamed}

        def differences(r):
            body = c.post("/api/render", json={"path": str(r.path)})
            body.raise_for_status()
            return body.json()["style_differences"]

        # the Figure page's "preset changed": exactly the files with an old base of lab
        old = [r for r in lab if mock_styles.DIFFERS in r.message]
        assert {r.case for r in old} >= {"S5", "S6", "S7", "S10"}
        for r in lab:
            assert bool(differences(r)) == (r in old), r.case
        # Update files saved with it: they take lab as it is now, and keep their own changes
        own10 = next(r for r in old if r.case == "S10")
        before = lbd.load(own10.path).style
        done = c.post("/api/styles/lab/files", json={"paths": [str(r.path) for r in old]}).json()
        assert sorted(done["updated"]) == sorted(str(r.path) for r in old) and done["skipped"] == []
        assert not any(differences(r) for r in old)
        assert lbd.load(own10.path).style == before
    finally:
        state.close()
