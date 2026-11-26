"""Settings a newer LBD wrote into a preset (plan 23, F-202, F-203, F-700, F-701): the Styles page
edits what it knows, the preview draws what it knows, and Save, Export and Import keep the rest
unchanged (rule 4). The styles round's ST1 oracle, with unknown keys."""

import json

import pytest

NEWER = {"lbd_style": 2, "figure": {"width_mm": 90, "future_knob": 3,
                                    "axes": {"legend": {"location": "outside left"}}},
         "future_section": {"a": 1},
         "rcparams": {"xtick.major.pad": 2, "axes.newer_mpl_key": 5}}
KEPT = {"figure": {"future_knob": 3, "axes": {"legend": {"location": "outside left"}}},
        "future_section": {"a": 1}, "rcparams": {"axes.newer_mpl_key": 5}}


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
    assert s["known"] == {"lbd_style": 2, "figure": {"width_mm": 90}, "rcparams": {"xtick.major.pad": 2}}
    assert s["preset"]["future_section"] == {"a": 1}           # as stored, for scripts
    assert s["resolved"]["figure"]["width_mm"] == 90
    assert any("future_section" in w for w in s["warnings"])


def test_save_from_the_page_keeps_the_rest(client, newer):
    s = get(client, "newer")
    known = s["known"]
    known["figure"]["width_mm"] = 120
    r = client.put("/api/styles/newer", json={"preset": known, "if_version": s["version"]})
    assert r.status_code == 200, r.text
    on_disk = json.loads(newer.read_text(encoding="utf-8"))
    assert on_disk["figure"]["width_mm"] == 120 and on_disk["figure"]["future_knob"] == 3
    assert on_disk["future_section"] == {"a": 1} and on_disk["rcparams"]["axes.newer_mpl_key"] == 5
    assert on_disk["figure"]["axes"]["legend"]["location"] == "outside left"


def test_save_of_the_preset_as_stored_works_too(client, newer):
    """F-700 over HTTP: PUT with the preset as GET returned it (+ one change) was a 400."""
    preset = get(client, "newer")["preset"]
    preset["figure"]["width_mm"] = 100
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
    assert content["future_section"] == {"a": 1} and content["figure"]["future_knob"] == 3
    assert content["figure"]["axes"]["legend"]["location"] == "outside left"
    assert content["rcparams"]["axes.newer_mpl_key"] == 5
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
    r = client.post("/api/styles/import", json={"name": "copy", "content": {"figure": {"width_mm": 50}},
                                                "overwrite": True})
    assert r.status_code == 200 and r.json()["kept"] == {}


def test_an_unknown_setting_typed_here_is_still_refused(client):
    r = client.put("/api/styles/paper", json={"preset": {"figure": {"future_knob": 3}}})
    assert r.status_code == 400 and "future_knob" in r.json()["detail"]


def test_duplicate_keeps_the_settings_kept_from_a_newer_lbd(client, newer):
    """F-1701: Duplicate copied the form's known part only: the copy's kept part was {}."""
    before = get(client, "newer")
    r = client.post("/api/styles/newer/duplicate", json={"name": "newer dup"})
    assert r.status_code == 200, r.text
    copy = get(client, "newer dup")
    assert copy["kept"] == before["kept"] == KEPT
    assert copy["known"] == before["known"]


def test_duplicate_with_the_page_s_unsaved_changes_keeps_them_and_the_kept_part(client, newer):
    """Duplicate from the page: the form's settings (unsaved ones included) and the stored kept part."""
    known = get(client, "newer")["known"]
    known["figure"]["width_mm"] = 120
    r = client.post("/api/styles/newer/duplicate", json={"name": "newer 2", "preset": known})
    assert r.status_code == 200, r.text
    copy = get(client, "newer 2")
    assert copy["kept"] == KEPT and copy["resolved"]["figure"]["width_mm"] == 120
    assert get(client, "newer")["resolved"]["figure"]["width_mm"] == 90       # the original unchanged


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
