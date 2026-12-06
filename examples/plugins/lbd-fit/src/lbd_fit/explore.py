"""lbd-fit in Explore: two analyses (a curve fitted trace by trace, a map fitted as one image), an
operation (subtracting a fitted background) and a value form (|value|²). Each runs in the plugin's
own process on what Explore hands it, and hands numbers back; LBD draws them, places them over the
file's axes and keeps the file as it is (until you choose Keep in file…)."""

from pathlib import Path
from typing import Dict, Tuple

import numpy as np

from lbd.plugins import Analysis, Number, PluginError, log

from . import engine, forms, models
from .engine import FitError
from .scripts import ScriptError, load_script

_SCRIPTS: Dict[str, Tuple[float, models.Model]] = {}      # a script read once per change, not once per trace


def script_model(path: str, dimensions: int) -> models.Model:
    """Your fit script at `path`, read again only when it changed. A script that can't be used, or
    that fits another number of coordinates, is said (and written in the plugin's log)."""
    p = Path(path)
    try:
        stamp = p.stat().st_mtime
    except OSError:
        raise PluginError(f"your fit script {path} isn't there (moved or deleted?); choose it again") from None
    kept = _SCRIPTS.get(str(p))
    if kept is None or kept[0] != stamp:
        try:
            kept = (stamp, load_script(p))
        except ScriptError as e:
            log.warning("%s", e)
            raise PluginError(str(e)) from None
        _SCRIPTS[str(p)] = kept
    m = kept[1]
    if m.dimensions != dimensions:
        what = {1: "curves", 2: "maps"}
        raise PluginError(f"your fit script {p.name} fits {what.get(m.dimensions, f'{m.dimensions} coordinates')}; "
                          f"this analysis fits {what[dimensions]} (dimensions = {dimensions} in the script)")
    return m


def chosen(model: str, dimensions: int, *, degree: int = 2, peaks: int = 2) -> models.Model:
    """The model the form chose: a built-in one by its name (with its degree or number of peaks),
    else one of your fit scripts by its path (the form offers each script of the setting **Your fit
    scripts** beside the built-in models: `x-lbd-choices-from = "scripts"` in the manifest)."""
    if not model:
        raise PluginError("no model is chosen: choose one in Model")
    if model not in models.MODELS:
        return script_model(model, dimensions)
    options = {"degree": degree} if model == "polynomial" else {"count": peaks} if model.endswith("_sum") else {}
    return models.model(model, **options)


def squared(unit: str) -> str:
    return "" if not unit else f"({unit})²" if any(c in unit for c in "/*^ ") else f"{unit}²"


def answer(r, value_unit: str, *, errors=None, notes=()) -> Analysis:
    """A fit's result as LBD's answer: each parameter a result named by the model (held ones marked),
    the goodness of fit and the points fitted (missing ones left out) below the table, the model
    and the residuals as values on the data's points."""
    errors = errors or r.errors
    numbers = [Number(n, r.parameters[n], error=None if n in r.fixed else errors[n], unit=r.units.get(n, ""),
                      fixed=n in r.fixed) for n in r.parameters]
    summary = [Number("r_squared", r.r_squared),
               Number("reduced_chi_squared", r.reduced_chi_squared,
                      unit="" if r.settings.get("weighted") else squared(value_unit)),
               Number("n_points", r.n_points)]
    return Analysis(numbers=numbers, summary=summary, notes=[*r.notes, *notes],
                    values={"fit": r.fitted, "residuals": r.residuals})


def _fit(do):
    try:
        return do()
    except FitError as e:
        raise PluginError(str(e)) from None
    except ScriptError as e:
        log.warning("%s", e)
        raise PluginError(str(e)) from None


# --8<-- [start:fit_curve]
def fit_curve(grid, *, fit_range=None, model="gaussian", degree=2, peaks=2, fixed="", bounds="",
              refits=0, ctx=None):
    """An analysis (one call per trace): the model fitted to the trace by least squares. Its
    results are the model's parameters, named by the model (a script's by the script), with their
    errors from the fit's covariance, or, with `refits`, the spread of as many fits of points drawn
    again at random (`ctx.rng`: LBD records the seed). Below the table R² and the reduced χ²; the
    model on the trace's points (`fit`, drawn dashed over the data) and the residuals are values.
    (`fit_range` is LBD's: it cuts the trace to the range before the call, `x-lbd-crop`.)"""
    m = chosen(model, 1, degree=degree, peaks=peaks)
    keep = forms.numbers(fixed, m.parameters, "Held fixed")
    limits = forms.bounds(bounds, m.parameters)
    x, y = np.asarray(grid.x, dtype=float), np.asarray(grid.a[0], dtype=float)
    units = {"x": grid.xq.unit, "value": grid.value.unit}
    r = _fit(lambda: engine.fit_curve(m, x, y, units=units, fixed=keep, bounds=limits))
    notes, errors = [], None
    if refits:
        errors, note = refitted(m, x, y, r, refits, ctx, units=units, fixed=keep, bounds=limits)
        notes.append(note)
    elif ctx is not None:                          # random = true: LBD records a seed for every run
        notes.append("errors from the fit's covariance (no refits: the run's seed is unused)")
    return answer(r, grid.value.unit, errors=errors, notes=notes)
# --8<-- [end:fit_curve]


def refitted(m, x, y, r, refits: int, ctx, **keywords):
    """The parameters' errors as the spread (one standard deviation) of `refits` fits of the
    usable points drawn again at random with replacement (a bootstrap), from the fitted values.
    The points are drawn with LBD's seed (`ctx.rng`), so the same seed gives the same errors."""
    if ctx is None:
        raise PluginError("refits draw points at random with LBD's seed (ctx.rng); call it with ctx, or with refits = 0")
    ok = np.flatnonzero(np.isfinite(x) & np.isfinite(y))
    m = m.for_data([x[ok]])                         # counted from the same x_start as the fit (a decay)
    free = [n for n in m.parameters if n not in r.fixed]
    found = []
    for _ in range(int(refits)):
        ctx.check_cancel()
        pick = ctx.rng.choice(ok, size=ok.size, replace=True)
        try:
            again = engine.fit_curve(m, x[pick], y[pick], start={n: r.parameters[n] for n in free}, **keywords)
        except FitError:
            continue                                        # a draw that can't be fitted counts as not made
        found.append([again.parameters[n] for n in free])
    if len(found) < 2:
        return None, f"the errors are the fit's own: only {len(found)} of {refits} refits could be made"
    spread = np.std(np.array(found), axis=0, ddof=1)
    errors = {n: 0.0 for n in m.parameters}
    errors.update(dict(zip(free, (float(s) for s in spread))))
    return errors, f"errors from {len(found)} refits of points drawn again at random"


# --8<-- [start:fit_map]
def fit_map(grid, *, model="gaussian_2d", fixed="", bounds="", ctx=None):
    """An analysis (one call with every trace): the map fitted as one image, all its points
    together, by a model of x (the horizontal axis) and y (the traces' coordinate)."""
    if grid.t is None or grid.tq is None:
        raise PluginError("a map is fitted over its two axes; these traces have no coordinate of their own")
    m = chosen(model, 2)
    keep = forms.numbers(fixed, m.parameters, "Held fixed")
    limits = forms.bounds(bounds, m.parameters)
    units = {"x": grid.xq.unit, "y": grid.tq.unit, "value": grid.value.unit}
    r = _fit(lambda: engine.fit_image(m, grid.x, grid.t, grid.a, units=units, fixed=keep, bounds=limits))
    notes = []
    if m.name == "gaussian_2d" and units["x"] != units["y"] and "angle" not in r.fixed:
        notes.append("x and y have different units: sigma_x and sigma_y are given in each axis's unit, "
                     "the rotation mixes them")
    return answer(r, grid.value.unit, notes=notes)
# --8<-- [end:fit_map]


# --8<-- [start:subtract_background]
def subtract_background(grid, *, degree=1):
    """An operation: each trace minus a polynomial of `degree` fitted to it by least squares
    (0: its mean, 1: a line, 2 to 5: a polynomial). Missing values stay missing and are left out
    of the fit."""
    out = np.array(grid.a, dtype=float)
    for i, row in enumerate(out):
        ok = np.isfinite(row) & np.isfinite(grid.x)
        if not ok.any():
            continue                                               # nothing to fit: left as it is
        if degree == 0:
            out[i] = row - np.mean(row[ok])
            continue
        background = models.model("line") if degree == 1 else models.model("polynomial", degree=degree)
        try:
            fitted = engine.fit_curve(background, grid.x, row).fitted
        except FitError as e:
            where = f"trace {grid.labels[i]}" if grid.labels else f"trace {i + 1}"
            raise PluginError(f"{where}: {e}") from None
        out[i] = row - fitted
    return grid.with_values(out, label=f"{grid.value.label} − background")
# --8<-- [end:subtract_background]


# --8<-- [start:magnitude_squared]
def magnitude_squared(z, *, axis=0):
    """A value form: |z|² of complex numbers (each number on its own: `axis` isn't needed)."""
    return np.abs(z) ** 2
# --8<-- [end:magnitude_squared]
