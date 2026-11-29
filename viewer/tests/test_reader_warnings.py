"""Plan 28, item 22: the reader's warnings reach the viewer's pages, in the reader's words.

LBD's reader says some things only when a value's data is read: a value's numbers outside its
categories, a measured mask of the wrong shape. The viewer reads such values when it shows a file
(server.reader_checks), so the file's summary (also the Library's, from its index) and Explore's
note say them, not only a picture of that value.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import h5py
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests" / "crosslang"))
import broken  # noqa: E402  (the broken-file cases of the cross-language tests)

# the case, and words of the reader's warning
CASES = {"categories_value_out": "categories", "mask_wrong_shape": "the measured mask of 'n'"}


def _case(folder: Path, name: str) -> Path:
    valid = folder / "valid.lbd"
    if not valid.exists():
        broken.base(valid)
    p = folder / f"{name}.lbd"
    shutil.copyfile(valid, p)
    with h5py.File(p, "r+") as f:
        broken.CASES[name].change(f)
    return p


@pytest.mark.parametrize("name", list(CASES))
def test_the_summary_says_the_readers_warning(client, data_dir, name):
    p = _case(data_dir, name)
    words = CASES[name]
    said = client.get("/api/file", params={"path": str(p)}).json()["warnings"]
    assert len(said) == 1 and words in said[0] and said[0].startswith(p.name), said
    # the Library's summary: kept with it in the index, said again when it is shown from there
    client.app.state.lbd.library.scan()
    for _ in range(2):
        r = client.get("/api/library/file", params={"path": str(p)})
        assert r.status_code == 200 and r.json()["warnings"] == said
    # Explore's note, though it draws another value first
    e = client.post("/api/explore", json={"path": str(p), "width": 400, "height": 300})
    assert e.status_code == 200, e.text
    assert e.json()["spec"]["values"] != ["n"] and said[0] in e.json()["warnings"]


def test_a_file_without_such_problems_says_nothing(client, data_dir):
    p = broken.base(data_dir / "valid.lbd")
    assert client.get("/api/file", params={"path": str(p)}).json()["warnings"] == []
