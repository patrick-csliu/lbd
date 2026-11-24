"""Decision 10 (plan 24, A4; spec §7): a heartbeat is judged by who wrote it, never by its file
time. Another computer, no computer, or a heartbeat that can't be read: the measurement may still
run there, so `recover` makes a copy and `Writer(mode="w")` refuses. This computer's own
heartbeat (as the writer names it, or as other programs do: "LAB-PC" is "lab-pc.local"): as before."""

import json
import os
import socket
import time

import numpy as np
import pytest

import lbd
from lbd import LBDError, LBDWarning
from lbd import live as live_module

OTHER = "OTHER-PC-THAT-IS-NOT-THIS-ONE"


def stopped(path):
    w = lbd.Writer(path)
    w.add_axis("x", np.arange(2.0))
    w.add_value("y", axes="x")
    w.write(x=0, y=1.0)
    w._beat_now(force=True)
    w._abandon()
    return w.writing_path


def set_beat(writing, text, old=True):
    beat = writing.with_name(writing.name[: -len(".writing")] + ".live")
    beat.write_text(text, encoding="utf-8")
    if old:                                          # changed a day ago, as this computer's clock sees it
        t = time.time() - 86400
        os.utime(beat, (t, t))
    return beat


CASES = {
    "another computer": (json.dumps({"lbd_live": 1, "computer": OTHER, "values": {}}), OTHER),
    "no computer": (json.dumps({"lbd_live": 1, "values": {}}), "another computer"),
    "an empty name": (json.dumps({"lbd_live": 1, "computer": "  ", "values": {}}), "another computer"),
    "can't be read": ('{"lbd_live": 1, "comp', "another computer"),
    "not an object": ("[1, 2]", "another computer"),
}


@pytest.mark.parametrize("case", sorted(CASES))
def test_an_old_heartbeat_from_elsewhere_still_keeps_the_file(tmp_path, case):
    text, who = CASES[case]
    p = stopped(tmp_path / "m.lbd")
    beat = set_beat(p, text)
    assert live_module.beat_from_elsewhere(p)["computer"] == who
    with pytest.warns(LBDWarning, match=f"may still be measured on {who}.*copy"):
        got = lbd.recover(p)
    assert got.name == "m (recovered).lbd" and p.exists() and beat.exists()


@pytest.mark.parametrize("case", sorted(CASES))
def test_mode_w_refuses_an_old_heartbeat_from_elsewhere(tmp_path, case):
    text, who = CASES[case]
    p = stopped(tmp_path / "m.lbd")
    beat = set_beat(p, text)
    with pytest.raises(LBDError) as e:
        lbd.Writer(tmp_path / "m.lbd", mode="w")
    assert str(e.value) == (f"m.lbd.writing may be measured now on {who}; it is never replaced from here. "
                            f"Remove it on {who}, or by hand once you know it stopped.")
    assert p.exists() and beat.exists()


@pytest.mark.parametrize("name", [socket.gethostname(), socket.gethostname().upper() + ".local",
                                  " " + socket.gethostname().lower() + " "])
def test_this_computers_heartbeat_is_as_before(tmp_path, name):
    p = stopped(tmp_path / "m.lbd")
    set_beat(p, json.dumps({"lbd_live": 1, "computer": name, "values": {}}), old=False)
    assert live_module.beat_from_elsewhere(p) is None
    assert lbd.recover(p).name == "m.lbd" and not p.exists()


def test_the_names_this_computer_goes_by(monkeypatch):
    monkeypatch.setenv("COMPUTERNAME", "LAB-PC")
    assert live_module.is_this_computer("lab-pc.example.org")
    assert live_module.is_this_computer(socket.gethostname())
    assert not live_module.is_this_computer(OTHER)


def test_a_stopped_measurement_of_this_computer_is_replaced_by_mode_w(tmp_path):
    p = stopped(tmp_path / "m.lbd")
    w = lbd.Writer(tmp_path / "m.lbd", mode="w")
    w.add_axis("x", np.arange(2.0))
    w.add_value("y", axes="x")
    w.write(x=0, y=5.0)
    assert w.close() == tmp_path / "m.lbd" and not p.exists()
