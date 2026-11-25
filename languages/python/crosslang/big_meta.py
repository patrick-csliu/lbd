"""The large-metadata check (tests/crosslang/README.md, "Metadata over 64 KB"): a 100 000-number
metadata array refused when set, on a dataset and on the Writer (each message printed after
"refused: "); FILE, an older writer's file holding one, loaded, changed and saved to
OUT/bigmeta.lbd."""

import sys
from pathlib import Path

import numpy as np

import lbd

file, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
big = np.arange(100000.0)
for target in (lbd.Dataset(), lbd.Writer(out / "refused.lbd")):
    try:
        target.meta["big_array"] = big
    except lbd.LBDError as e:
        print(f"refused: {e}")
d = lbd.load(file)
d.title = "edited by python"
d.save(out / "bigmeta.lbd")
