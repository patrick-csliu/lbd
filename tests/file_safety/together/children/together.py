"""One step of LBD in a child Python, for the tests that run every language together (plan 24).

    python together.py KIND FOLDER

The same KINDs, with the same files and words, as together.m (MATLAB) and together.jl (Julia):
see together_helpers.py. LBD_CRASH_AT names a step where the child is killed.
"""

import json
import math
import sys
import warnings
from pathlib import Path

import numpy as np

import lbd

kind, folder = sys.argv[1], Path(sys.argv[2])
p = folder / "f.lbd"


def writer(copy, change, mode):
    w = lbd.Writer(p, finish_on_copy=copy, mode=mode)
    w.add_axis("x", np.array([1.0, 2.0, 3.0]))
    w.add_value("y", axes="x")
    w.labels.tags.add("together")
    for i in (1, 2, 3):
        w.write(x=i - 1, y=i + 0.5)          # x: the index of the position
    if change:
        w.description = "set after the start"
    w.close()


def plain(values):
    return [None if isinstance(v, float) and math.isnan(v) else v for v in np.asarray(values, float).tolist()]


def check_one(path):
    """Load the file; a .writing file, or a finished one with HDF5's mark, recovered first."""
    how = "loaded"
    try:
        if path.name.endswith(".writing"):
            how, path = "recovered", Path(lbd.recover(path))
        else:
            try:
                d = lbd.load(path)
            except lbd.LBDError as e:
                if "still marks it as open for writing" not in str(e):
                    raise
                how, path = "repaired", Path(lbd.recover(path))
        d = lbd.load(path)
    except Exception as e:  # noqa: BLE001  (every failure is reported to the test)
        return {"how": "error", "error": str(e)}
    return {"how": how, "file": path.name, "y": plain(d["y"].data), "id": d.id,
            "tags": sorted(d.labels.tags), "star": bool(d.labels.star), "title": d.title,
            "edited": [e.get("changed") for e in d.edited]}


def check(root):
    """Every case folder in ROOT: each .lbd and .lbd.writing file read or recovered;
    the answers in <case>/python.json."""
    for case in sorted(q for q in root.iterdir() if q.is_dir()):
        names = sorted(q.name for q in case.iterdir() if q.name.endswith((".lbd", ".lbd.writing")))
        out = {}
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            for name in names:
                out[name] = check_one(case / name)
        (case / "python.json").write_text(json.dumps(out), encoding="utf-8")


if kind == "writer":
    import os
    writer(os.environ.get("LBD_TEST_COPY") == "1", os.environ.get("LBD_TEST_CHANGE") == "1",
           os.environ.get("LBD_TEST_MODE") or "x")
elif kind == "save":
    d = lbd.load(p)
    d.title = "saved again"
    d.save(p)
elif kind == "edit":
    lbd.set_labels(p, star=True)
elif kind == "tag":
    import os
    lbd.set_labels(p, tags=[os.environ["LBD_TEST_TAG"]])
elif kind == "save_after":
    import time
    d = lbd.load(p)
    (folder / "loaded").write_text("")
    end = time.monotonic() + 300
    while not (folder / "go").exists() and time.monotonic() < end:
        time.sleep(0.05)
    d.title = "saved by the script"
    print("saved as", Path(d.save(p)).name, flush=True)
elif kind == "edit_open":
    o = lbd.open(p, mode="r+")
    o.title = "in place"
    o.save()
    o.close()
elif kind == "overwrite":
    d = lbd.load(p)
    d["y"].data[1] = 9.5
    d.save(p, overwrite=True)
elif kind == "edit_data":
    with lbd.open(p, mode="r+", overwrite=True) as o:
        o.write(x=1, y=9.5)                  # x: the index of the position
elif kind == "recover":
    lbd.recover(str(p) + ".writing")
elif kind == "repair":
    lbd.recover(p)
elif kind == "check":
    check(folder)
else:
    sys.exit(f"unknown kind {kind!r}")
print("done", flush=True)
