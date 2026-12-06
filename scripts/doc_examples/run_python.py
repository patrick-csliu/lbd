"""Run the Python documentation blocks listed in $LBD_DOC_BLOCKS (see check_doc_examples.py).

Each block runs in a fresh namespace after PRELUDE, in the current (temporary) folder. A block
that fails is retried without the empty `d` the prelude ends with, for blocks that use the
prelude's sample dataset.
"""

import json
import os
import sys
import tempfile
import traceback
from pathlib import Path
import warnings

PRELUDE = '''
from pathlib import Path
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np, lbd
import lbd.plot as lp
lp.PresetStore().save("thesis", {"lbd_style": 4, "rcparams": {"figure.figsize": [120 / 25.4, 64 / 25.4],
                                                              "font.family": ["DejaVu Serif"]}})
lp.PresetStore().save("paper", {"lbd_style": 4, "rcparams": {"figure.figsize": [90 / 25.4, 64 / 25.4]}})
Path("figs").mkdir(exist_ok=True); lp.load_style("thesis").save("figs/thesis.lbd.json"); lp.load_style("thesis").save("thesis.lbd.json")
Path("thesis.mplstyle").write_text(lp.load_style("thesis").to_mplstyle())
x = np.linspace(0, 1, 20); y = x ** 2; dy = 0.05 * np.ones_like(x)
i, q = np.random.default_rng(0).normal(size=(2, 300)); power = np.linspace(-60, 0, 300)
v_fit = np.sin(2e7 * np.linspace(0, 1e-6, 201)); t1 = np.linspace(1e-5, 2e-5, 401)
Z = np.ones((11, 401))
f = np.linspace(4e9, 8e9, 401); p = np.arange(-40, 1, 4.0)
s21 = np.exp(1j * np.outer(p, f) * 1e-10)
t = np.linspace(0, 1e-6, 201); v = np.sin(2e7 * t); counts = np.arange(201)
d = lbd.Dataset(title="prelude")
d.add_axis("power", p, unit="dBm"); d.add_axis("freq", f, unit="Hz"); d.add_axis("t", t, unit="s")
d.add_value("S21", s21, axes=["power", "freq"]); d.add_value("trace", v, axes="t")
d.add_value("signal", s21, axes=["power", "freq"])   # the Quick start's value name
d.save("sweep.lbd", overwrite=True); d.save("run.lbd", overwrite=True)   # the prelude owns these files
# a file in general words (plan 25): voltage x freq, value "signal"
e = lbd.Dataset(title="Voltage sweep"); e.add_axis("voltage", np.linspace(-1, 1, 11), unit="V"); e.add_axis("freq", f, unit="Hz")
e.add_value("signal", np.exp(1j * np.outer(np.linspace(-1, 1, 11), f) * 1e-9), axes=["voltage", "freq"])
e.save("signal.lbd", overwrite=True); e.save("big.lbd", overwrite=True); del e
Path("data").mkdir(exist_ok=True); d.save("data/a.lbd", overwrite=True)
temperatures = [10, 20]; out = Path("out"); out.mkdir(exist_ok=True)
measure = lambda T: np.ones(401)
d = lbd.Dataset(title="fresh")
'''


def is_signature(code: str) -> bool:
    try:
        compile(code, "<doc>", "exec")
        return False
    except SyntaxError:
        return "->" in code or ": str" in code or "=..." in code


def made_here(code: str) -> list:
    """The prelude's files a block makes itself: the first call that names the file saves it. On a
    reader's computer they are new files, so the block starts without the prelude's copy (a save
    over different measured data is refused: plan 31)."""
    import re

    made = []
    for name in dict.fromkeys(re.findall(r"""save\(\s*["']([^"']+\.lbd)["']""", code)):
        first = re.search(r"""(\w+)\(\s*["']""" + re.escape(name) + """["']""", code)
        if first and first.group(1) == "save":
            made.append(name)
    return made


def main() -> int:
    blocks = json.load(open(os.environ["LBD_DOC_BLOCKS"], encoding="utf-8"))
    import lbd

    warnings.simplefilter("ignore")                    # third-party noise (e.g. deprecations)
    warnings.simplefilter("error", lbd.LBDWarning)     # an LBD warning in an example is a doc bug
    fails = 0
    for b in blocks:
        if is_signature(b["code"]):
            print("sig  ", b["where"])
            continue
        last = None
        home = os.getcwd()
        sys.path[:0] = b.get("path", [])               # an example plugin's code (its README's blocks)
        for prelude in (PRELUDE, PRELUDE.replace('d = lbd.Dataset(title="fresh")', "")):
            if b.get("own_folder"):                    # an example file: an empty folder of its own
                os.chdir(tempfile.mkdtemp(dir=home))
            try:
                ns = {}
                exec(prelude, ns)
                for name in made_here(b["code"]):          # a file the block makes itself: new to a reader
                    Path(name).unlink(missing_ok=True)
                exec(compile(b["code"], b["where"], "exec"), ns)
                last = None
                break
            except Exception:
                last = traceback.format_exc().strip().splitlines()[-1]
            finally:
                __import__("matplotlib.pyplot").pyplot.close("all")
                os.chdir(home)
        del sys.path[:len(b.get("path", []))]
        if last:
            fails += 1
            print("FAIL", b["where"], last)
        else:
            print("ok  ", b["where"])
    print(f"{len(blocks) - fails}/{len(blocks)} ok")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
