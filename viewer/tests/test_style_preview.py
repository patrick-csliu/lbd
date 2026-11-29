"""The Styles page's sample figures over HTTP (plan 21.4): GET lists them, POST draws one with the
style as edited; an unknown sample or an invalid style is refused with the reason."""

import pytest

from lbd.plot import samples


def test_the_samples_are_listed(client):
    r = client.get("/api/style-preview")
    r.raise_for_status()
    assert [s["name"] for s in r.json()["samples"]] == samples.names()
    assert all(s["title"] and s["shows"] for s in r.json()["samples"])


@pytest.mark.parametrize("name", samples.names())
def test_each_sample_is_drawn_as_svg(client, name):
    r = client.post("/api/style-preview", json={"sample": name, "style": {"rcparams": {"figure.figsize": [120 / 25.4, 64 / 25.4]}}})
    r.raise_for_status()
    answer = r.json()
    assert answer["svg"].lstrip().startswith("<?xml") and "<svg" in answer["svg"]
    assert answer["size_mm"][0] == 120
    assert answer["warnings"] == []


def test_without_a_style_the_built_in_one(client):
    r = client.post("/api/style-preview", json={"sample": "curves"})
    r.raise_for_status()
    assert r.json()["size_mm"] == [85, 64]


def test_an_invalid_style_is_refused_with_the_reason(client):
    r = client.post("/api/style-preview", json={"sample": "curves", "style": {"rcparams": {"font.size": -3}}})
    assert r.status_code == 400
    assert "rcparams.font.size" in r.text
    r = client.post("/api/style-preview", json={"sample": "curves", "style": {"lbd_style": 3, "figure": {"width_mm": 9}}})
    assert r.status_code == 400 and "older LBD" in r.json()["detail"]


def test_an_unknown_sample_is_refused_with_the_samples(client):
    r = client.post("/api/style-preview", json={"sample": "nothing"})
    assert r.status_code == 400
    assert "curves, map, scatter, two_axes" in r.json()["detail"]


def test_the_token_is_needed(client):
    r = client.post("/api/style-preview", json={"sample": "curves"}, headers={"X-LBD-Token": "wrong"})
    assert r.status_code in (401, 403)
