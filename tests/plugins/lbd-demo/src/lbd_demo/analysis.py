"""The demo's analysis (Explore → Processing → Analysis): a made-up "peak fit" with results a test
can know exactly, per trace (`per_trace = true`: one call per shown trace, with a one-trace grid).

- `centre`: the x of the trace's largest value (an x of the data: exact), error a tenth of the step;
- `width`: a tenth of the x range, error 1 % of it;
- a curve over the trace's points (a bell at the centre, as high as the largest value) and a mark
  at the centre.

LBD cuts the data to the fit range before the call (`x-lbd-crop`) and refuses a row with fewer than
`min_points` points itself, so a failed row shows how LBD says it.
"""

import numpy as np

from lbd.plugins import Analysis, Curve, Grid, Mark, Number, PluginError


def peak_fit(grid: Grid, fit_range=None, background="constant") -> Analysis:
    x, y = grid.x, grid.a[0]
    ok = np.isfinite(y)
    if ok.sum() < 6:                       # (LBD checks min_points first: never called so)
        raise PluginError(f"{int(ok.sum())} points in the fit range; this fit needs at least 6")
    k = int(np.argmax(np.where(ok, y, -np.inf)))
    centre, top = float(x[k]), float(y[k])
    span = float(np.max(x) - np.min(x))
    width = span / 10
    step = span / max(len(x) - 1, 1)
    bell = top * np.exp(-(((x - centre) / width) ** 2))
    return Analysis(numbers=[Number("centre", centre, error=step / 10, unit=grid.xq.unit),
                             Number("width", width, error=width / 100, unit=grid.xq.unit)],
                    curves=[Curve(x, bell, label="peak")],
                    marks=[Mark(x=centre, label="centre")])
