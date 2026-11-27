"""Settings a newer LBD wrote into a preset (plan 23, F-202, F-203, F-700, F-701): the Styles page
edits what it knows, the preview draws what it knows, and Save, Export and Import keep the rest
unchanged (rule 4). The styles round's ST1 oracle, with unknown keys."""

import json

import pytest

# a style of a newer LBD (style version 5): what this one knows, and what it keeps unchanged
NEWER = {"lbd_style": 5, "rcparams": {"font.size": 9, "xtick.major.pad": 2, "axes.newer_mpl_key": 5},
         "kwargs": {"scatter": {"s": 9}, "future_call": {"a": 1}},
         "lbd": {"legend": {"show": "on", "future_knob": 3}}, "future_section": {"a": 1}}
KEPT = {"rcparams": {"axes.newer_mpl_key": 5}, "kwargs": {"future_call": {"a": 1}},
        "lbd": {"legend": {"future_knob": 3}}, "future_section": {"a": 1}}
KNOWN = {"lbd_style": 5, "rcparams": {"font.size": 9, "xtick.major.pad": 2}, "kwargs": {"scatter": {"s": 9}},
         "lbd": {"legend": {"show": "on"}}}


@pytest.fixture
def newer(cfg):
    folder = cfg.store.dir
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "newer.lbd.json").write_text(json.dumps(NEWER), encoding="utf-8")
    return folder / "newer.lbd.json"


def get(client, name):
    r = client.get(f"/api/styles/{name}")
    assert r.status_code == 200, r.text
    return r.json()


def test_the_page_gets_what_it_can_edit_and_what_is_kept(client, newer):
    s = get(client, "newer")
    assert s["kept"] == KEPT
    assert s["known"] == KNOWN
    assert s["preset"]["future_section"] == {"a": 1}           # as stored, for scripts
    assert s["resolved"]["rcparams"]["font.size"] == 9 and s["resolved"]["kwargs"]["scatter"]["s"] == 9
    assert any("future_section" in w for w in s["warnings"])


def test_save_from_the_page_keeps_the_rest(client, newer):
    s = get(client, "newer")
    known = s["known"]
    known["rcparams"]["font.size"] = 12
    r = client.put("/api/styles/newer", json={"preset": known, "if_version": s["version"]})
    assert r.status_code == 200, r.text
    on_disk = json.loads(newer.read_text(encoding="utf-8"))
    assert on_disk["rcparams"]["font.size"] == 12 and on_disk["lbd"]["legend"]["future_knob"] == 3
    assert on_disk["future_section"] == {"a": 1} and on_disk["rcparams"]["axes.newer_mpl_key"] == 5
    assert on_disk["kwargs"]["future_call"] == {"a": 1}


def test_save_of_the_preset_as_stored_works_too(client, newer):
    """F-700 over HTTP: PUT with the preset as GET returned it (+ one change) was a 400."""
    preset = get(client, "newer")["preset"]
    preset["rcparams"]["font.size"] = 11
    r = client.put("/api/styles/newer", json={"preset": preset})
    assert r.status_code == 200, r.text
    assert r.json()["kept"] == KEPT


def test_the_preview_draws_what_this_lbd_knows(client, newer):
    s = get(client, "newer")
    r = client.post("/api/style-preview", json={"sample": "curves", "style": s["known"]})
    assert r.status_code == 200, r.text


def test_st1_export_then_import_keeps_everything(client, newer):
    """ST1 with unknown keys: reload, export, import as a new preset: the same style, the same kept part."""
    before = get(client, "newer")
    ex = client.get("/api/styles/newer/export")
    assert ex.status_code == 200
    content = ex.json()
    assert content["future_section"] == {"a": 1} and content["lbd"]["legend"]["future_knob"] == 3
    assert content["kwargs"]["future_call"] == {"a": 1} and content["rcparams"]["axes.newer_mpl_key"] == 5
    r = client.post("/api/styles/import", json={"name": "st1-import", "content": json.dumps(content)})
    assert r.status_code == 200, r.text
    assert any("future_section" in w for w in r.json()["warnings"])
    back = get(client, "st1-import")
    assert {**back["resolved"], "name": None} == {**before["resolved"], "name": None}
    assert back["kept"] == KEPT
    assert back["preset"]["future_section"] == {"a": 1}


def test_importing_the_stored_file_itself_works(client, newer):
    """F-701: a style file from a newer LBD imports, with a warning naming what is kept."""
    r = client.post("/api/styles/import", json={"name": "copy", "content": newer.read_text(encoding="utf-8")})
    assert r.status_code == 200, r.text
    assert r.json()["kept"] == KEPT
    r = client.post("/api/styles/import", json={"name": "copy", "content": {"lbd_style": 4, "rcparams": {"font.size": 7}},
                                                "overwrite": True})
    assert r.status_code == 200 and r.json()["kept"] == {}


def test_an_unknown_setting_typed_here_is_still_refused(client):
    for preset in ({"lbd": {"legend": {"future_knob": 3}}}, {"rcparams": {"axes.newer_mpl_key": 5}},
                   {"kwargs": {"future_call": {"a": 1}}}, {"future_section": {"a": 1}}):
        r = client.put("/api/styles/paper", json={"preset": preset})
        assert r.status_code == 400, preset
        assert [k for k in ("future_knob", "newer_mpl_key", "future_call", "future_section") if k in r.json()["detail"]]


def test_duplicate_keeps_the_settings_kept_from_a_newer_lbd(client, newer):
    """F-1701: Duplicate copied the form's known part only: the copy's kept part was {}."""
    before = get(client, "newer")
    r = client.post("/api/styles/newer/duplicate", json={"name": "newer dup"})
    assert r.status_code == 200, r.text
    copy = get(client, "newer dup")
    assert copy["kept"] == before["kept"] == KEPT
    assert copy["known"] == {**before["known"], "lbd_style": 4}               # written by this LBD


def test_duplicate_with_the_page_s_unsaved_changes_keeps_them_and_the_kept_part(client, newer):
    """Duplicate from the page: the form's settings (unsaved ones included) and the stored kept part."""
    known = get(client, "newer")["known"]
    known["rcparams"]["font.size"] = 12
    r = client.post("/api/styles/newer/duplicate", json={"name": "newer 2", "preset": known})
    assert r.status_code == 200, r.text
    copy = get(client, "newer 2")
    assert copy["kept"] == KEPT and copy["resolved"]["rcparams"]["font.size"] == 12
    assert get(client, "newer")["resolved"]["rcparams"]["font.size"] == 9       # the original unchanged


def test_a_fixed_scale_needs_a_value_name(client):
    """F-1708: PUT of quantities {"": …} was saved: a fixed scale that can never match."""
    for url, body in (("/api/styles/paper", {"preset": {"quantities": {"": {"vmin": 0}}}}),
                      ("/api/styles/default/duplicate", {"name": "copy", "preset": {"quantities": {" ": {"vmin": 0}}}})):
        r = client.request("PUT" if "duplicate" not in url else "POST", url, json=body)
        assert r.status_code == 400, r.text
        assert "a fixed scale needs a value name" in r.json()["detail"]
    assert "paper" not in [s["name"] for s in client.get("/api/styles").json()]


def test_duplicate_refusals(client, newer):
    assert client.post("/api/styles/nope/duplicate", json={"name": "x"}).status_code == 404
    assert client.post("/api/styles/newer/duplicate", json={"name": "NEWER"}).status_code == 409
    assert client.post("/api/styles/newer/duplicate", json={"name": "bad/name"}).status_code == 400
    assert client.post("/api/styles/newer/duplicate", json={}).status_code == 400
