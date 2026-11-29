"""Plan 27: a special mock file carries its row (title, description, metadata `mock`) and keeps
its data and saved view."""

import numpy as np
import pytest

import lbd
from mock_cases import MockCase, stamp


def test_a_stamped_file_says_what_it_tests(tmp_path):
    d = lbd.Dataset(title="Voltage sweep")
    d.add_axis("x", np.arange(3.0), unit="V")
    d.add_value("y", np.arange(3.0), axes="x")
    d.plot = {"kind": "curve", "axes": {"title": "As saved"}}
    path = d.save(tmp_path / "a.lbd")
    c = MockCase(path, "S5", "preset changed since the save", "A view saved with an older lab.",
                 "read", "style", style={"name": "lab", "base": "lab, version 1 of 3", "set_with": "JSON only"},
                 view="curve")
    stamp(c)
    back = lbd.load(path)
    assert back.title == "S5 · Voltage sweep"
    assert back.description == "A view saved with an older lab. Expect: read."
    assert back.meta["mock"]["case"] == "S5" and back.meta["mock"]["style"]["base"] == "lab, version 1 of 3"
    assert back.plot["axes"]["title"] == "As saved" and list(back.values["y"].data) == [0.0, 1.0, 2.0]
    stamp(c)                                              # twice: the title doesn't grow
    assert lbd.load(path).title == "S5 · Voltage sweep"


def test_a_row_names_what_to_expect():
    with pytest.raises(ValueError, match="expect must be one of"):
        MockCase("x.lbd", "c", "w", "t", "maybe", "format")
    with pytest.raises(ValueError, match="kind must be one of"):
        MockCase("x.lbd", "c", "w", "t", "read", "other")
