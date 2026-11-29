"""Save view saves the look the page showed (plan 26, F-2004): the page sends the version of the
preset it drew with; when the preset was saved again meanwhile (another page, another tab), the
server answers 409 instead of saving a look the page never showed."""

import numpy as np

import lbd


def ramp(data_dir):
    d = lbd.Dataset("ramp")
    d.add_axis("t", np.linspace(0, 1, 10), unit="s")
    d.add_value("v", np.arange(10.0), axes="t", unit="V")
    p = data_dir / "ramp.lbd"
    d.save(p)
    return p


def test_the_render_names_the_preset_version_it_drew_with(client, cfg, data_dir):
    p = ramp(data_dir)
    cfg.store.save("lab", {"rcparams": {"savefig.dpi": 80}})
    r = client.post("/api/render", json={"path": str(p), "spec": {}, "preset": "lab", "whole": True})
    r.raise_for_status()
    assert r.json()["preset_version"] == cfg.store.version("lab")


def test_save_view_with_an_old_preset_version_is_refused(client, cfg, data_dir):
    p = ramp(data_dir)
    cfg.store.save("lab", {"rcparams": {"savefig.dpi": 80}})
    drawn = client.post("/api/render", json={"path": str(p), "spec": {}, "preset": "lab", "whole": True}).json()
    cfg.store.save("lab", {"rcparams": {"savefig.dpi": 123}})                 # another page saved it
    before = p.read_bytes()
    r = client.put("/api/file/plot", json={"path": str(p), "spec": {"kind": "curve"}, "style_name": "lab",
                                           "style_from": "computer", "preset_version": drawn["preset_version"]})
    assert r.status_code == 409 and "'lab' was changed" in r.json()["detail"]
    assert p.read_bytes() == before
    again = client.put("/api/file/plot", json={"path": str(p), "spec": {"kind": "curve"}, "style_name": "lab",
                                               "style_from": "computer", "preset_version": cfg.store.version("lab")})
    assert again.status_code == 200, again.json()
    assert lbd.info(p).style_base["rcparams"]["savefig.dpi"] == 123
