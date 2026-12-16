"""lbd-fit in Explore: two analyses in the Inspector's **Fit** tab (a curve, or every curve of a sweep;
a map fitted as one image), an operation (subtracting a fitted background) and a value form
(|value|²). Each runs in the plugin's own process on what Explore hands it, and hands numbers back.
LBD shows them, asks for the fitted curves to draw them, and writes the numbers into the file only
when you choose **Save in file**."""

from pathlib import Path
from typing import Dict, Tuple

import numpy as np

from lbd.plugins import Analysis, Described, Number, PluginError, log

from . import engine, models
from .engine import FitError
from .scripts import Place, ScriptError, load_script, with_settings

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


def chosen(model: str, dimensions: int, *, degree: int = 2, peaks: int = 2, script_settings=None, at=None) -> models.Model:
    """The model the form chose: a built-in one by its name (with its degree or number of peaks),
    else one of your fit scripts by its path (the form offers each script of the setting **Your fit
    scripts** beside the built-in models: `x-lbd-choices-from = "scripts"` in the manifest), with its settings
    and the curve's place on the other axes (`at`)."""
    if not model:
        raise PluginError("no model is chosen: choose one in Model")
    if model not in models.MODELS:
        m = script_model(model, dimensions)
        return _fit(lambda: with_settings(m, script_settings)).with_given(at=Place(at or {}))
    options = {"degree": degree} if model == "polynomial" else {"count": peaks} if model.endswith("_sum") else {}
    return models.model(model, **options)


def describe_curve(*, model="gaussian", **settings) -> Described:
    """What the model chosen needs (LBD asks when it is chosen): a script's settings as fields of the form, and
    the complex values for a script of complex numbers."""
    return _described(model, 1)


def describe_map(*, model="gaussian_2d", **settings) -> Described:
    """The same for a map fitted as one image."""
    return _described(model, 2)


def _described(model: str, dimensions: int) -> Described:
    if model in models.MODELS or not model:
        return Described()
    m = script_model(model, dimensions)
    return Described(fields=dict(m.settings), input="complex" if m.is_complex else "shown", at="at" in m.asks.get("model", ()))


def squared(unit: str) -> str:
    return "" if not unit else f"({unit})²" if any(c in unit for c in "/*^ ") else f"{unit}²"


def held(m: models.Model, constraints: dict) -> Tuple[dict, dict, dict]:
    """(start values, held values, limits) from what the table's rows say (`x-lbd-kind =
    "constraints"`): {name: {"start" or "fixed": value, "low": …, "high": …}}. A row of another model
    (the table keeps what you typed while you try models) is left out."""
    start, fixed, limits = {}, {}, {}
    for name, c in (constraints or {}).items():
        if name not in m.parameters:
            continue
        if "fixed" in c:
            fixed[name] = float(c["fixed"])
            continue
        if "start" in c:
            start[name] = float(c["start"])
        if "low" in c or "high" in c:
            low, high = m.bounds.get(name, (None, None))
            limits[name] = (c.get("low", low), c.get("high", high))
    return start, fixed, limits


def settled(m: models.Model, constraints: dict, x) -> models.Model:
    """The model with what it counts from settled: a decay's `x_start`, held in the table, else the
    lowest x of the data."""
    if m.settle is None:
        return m
    given = (constraints or {}).get("x_start", {}).get("fixed")
    return m.for_data([x]) if given is None else models.model(m.name, x_start=given)


def numbers(m: models.Model, parameters: dict, units: dict, errors=None, fixed=(), titles=None, derived=None) -> list:
    """The parameters as LBD's numbers, named by the model, held ones marked, a peak's place on x
    said so (LBD draws it over a map); then `x_start`, what a decay is counted from. `titles`: other words
    for some (a map model's, with the names of the file's axes). `derived`: what a script works out from them."""
    titles = {**m.titles, **(titles or {})}
    out = [Number(n, v, error=None if errors is None or n in fixed else errors[n], unit=units.get(n, ""),
                  fixed=n in fixed, on="x" if n in m.places else None, **({"title": titles[n]} if n in titles else {}))
           for n, v in parameters.items()]
    if "x_start" in m.options:
        out.append(Number("x_start", float(m.options["x_start"]), unit=units.get("tau", ""), fixed=True, title="counted from"))
    return out + [Number(n, v, error=None if errors is None else errors.get(n), unit=units.get(n, ""), derived=True,
                         **({"title": titles[n]} if n in titles else {})) for n, v in (derived or {}).items()]


def map_titles(grid) -> dict:
    """The words of a map model's parameters that belong to one axis, with that axis's name: x0 is the
    centre along the horizontal axis, whatever the file calls it."""
    x, y = grid.xq.label or "x", grid.tq.label or "y"
    return {"x0": f"centre along {x}", "y0": f"centre along {y}", "slope_x": f"slope along {x}", "slope_y": f"slope along {y}"}


def about(m: models.Model) -> dict:
    """What LBD shows and keeps beside the numbers: the model and its formula."""
    return {"model": m.title, **({"formula": m.help} if m.help else {})}


def answer(m: models.Model, r, value_unit: str, coords, *, errors=None, notes=(), limits=None, titles=None) -> Analysis:
    """A fit's result as LBD's answer: each parameter a result named by the model, how well it fits
    below the table, and why it should be looked at, if so."""
    summary = [Number("r_squared", r.r_squared, title="R²"),
               Number("reduced_chi_squared", r.reduced_chi_squared, title="reduced χ²",
                      unit="" if r.settings.get("weighted") else squared(value_unit)),
               Number("points", r.n_points)]
    return Analysis(numbers=numbers(m, r.parameters, r.units, errors or {**r.errors, **r.derived_errors}, r.fixed, titles, r.derived), summary=summary,
                    notes=[*(n for n in r.notes if not n.startswith("x is counted from")), *notes],
                    about=about(m), doubts=engine.doubts(m, r, coords, limits))


def _fit(do):
    try:
        return do()
    except FitError as e:
        raise PluginError(str(e)) from None
    except ScriptError as e:
        log.warning("%s", e)
        raise PluginError(str(e)) from None


def _rng(m: models.Model, ctx):
    """LBD's random generator, for a script whose own fit takes one (LBD keeps the seed with the results)."""
    return ctx.rng if ctx is not None and "rng" in m.asks.get("fit", ()) else None


def units_of(m: models.Model, units: dict) -> dict:
    return {n: models.unit_of(rule, units) for n, rule in m.units.items()}


# --8<-- [start:fit_curve]
def fit_curve(grid, *, fit_range=None, model="gaussian", script_settings=None, degree=2, peaks=2, constraints=None, refits=0, ctx=None):
    """An analysis (one call per curve): the model fitted to the curve by least squares. Its results
    are the model's parameters, named by the model (a script's by the script), with their errors from
    the fit's covariance, or, with `refits`, the spread of as many fits of points drawn again at random
    (`ctx.rng`: LBD records the seed). Only numbers are returned: LBD asks `curve` for the curve.
    (`fit_range` is LBD's: it cuts the curve to the range before the call, `x-lbd-crop`.)"""
    x, y = np.asarray(grid.x, dtype=float), np.asarray(grid.a[0])
    m = settled(chosen(model, 1, degree=degree, peaks=peaks, script_settings=script_settings, at=grid.at), constraints, x[np.isfinite(x) & np.isfinite(y)])
    start, fixed, limits = held(m, constraints)
    units = {"x": grid.xq.unit, "value": grid.value.unit}
    r = _fit(lambda: engine.fit_curve(m, x, y, units=units, start=start, fixed=fixed, bounds=limits, rng=_rng(m, ctx)))
    notes, errors = [], None
    if refits:
        errors, note = refitted(m, x, y, r, refits, ctx, units=units, fixed=fixed, bounds=limits)
        notes.append(note)
    return answer(m, r, grid.value.unit, [x], errors=errors, notes=notes, limits=limits)


def start_curve(grid, *, fit_range=None, model="gaussian", script_settings=None, degree=2, peaks=2, constraints=None, refits=0):
    """Where the fit of this curve would start: the model's guess from the data, and what the table
    says. LBD shows the numbers and their curve before the first fit."""
    x, y = np.asarray(grid.x, dtype=float), np.asarray(grid.a[0])
    ok = np.isfinite(x) & np.isfinite(y)
    m = settled(chosen(model, 1, degree=degree, peaks=peaks, script_settings=script_settings, at=grid.at), constraints, x[ok])
    return _start(m, [x[ok]], y[ok], constraints, {"x": grid.xq.unit, "value": grid.value.unit})


def curve(x, numbers, *, t=None, at=None, model="gaussian", script_settings=None, degree=2, peaks=2, **settings):
    """The fitted curves from their numbers: a line per curve (`numbers`: {name: one per curve}) at
    each `x`. LBD draws them, also for a fit kept in a file, so no curve is ever stored. `at`:
    {axis: one number per curve}, where each is on the other axes (for a script whose model takes it).
    A script of complex numbers gives complex curves: LBD draws them as the plot shows its values."""
    m = chosen(model, 1, degree=degree, peaks=peaks, script_settings=script_settings)
    count = len(next(iter(numbers.values())))
    out = np.empty((count, len(x)), dtype=complex if m.is_complex else float)
    for i in range(count):
        one = models.model(m.name, x_start=float(numbers["x_start"][i])) if m.settle is not None else \
            m.with_given(at=Place({a: float(v[i]) for a, v in (at or {}).items()}))
        out[i] = _fit(lambda one=one, i=i: engine.curve(one, {n: float(numbers[n][i]) for n in one.parameters}, x))
    return out
# --8<-- [end:fit_curve]


def _start(m, coords, values, constraints, units, titles=None) -> Analysis:
    """A model's starting values: its guess, with what the table holds or starts from in its place."""
    start, fixed, _ = held(m, constraints)
    first = {**_fit(lambda: engine.start_values(m, coords, values)), **start, **fixed}
    return Analysis(numbers=numbers(m, first, units_of(m, units), fixed=tuple(fixed), titles=titles,
                                    derived=_fit(lambda: engine.derived_values(m, first))),
                    about=about(m))


def refitted(m, x, y, r, refits: int, ctx, **keywords):
    """The parameters' errors as the spread (one standard deviation) of `refits` fits of the
    usable points drawn again at random with replacement (a bootstrap), from the fitted values.
    The points are drawn with LBD's seed (`ctx.rng`), so the same seed gives the same errors."""
    if ctx is None:
        raise PluginError("refits draw points at random with LBD's seed (ctx.rng); call it with ctx, or with refits = 0")
    ok = np.flatnonzero(np.isfinite(x) & np.isfinite(y))
    free = [n for n in m.parameters if n not in r.fixed]
    found = []
    for _ in range(int(refits)):
        ctx.check_cancel()
        pick = ctx.rng.choice(ok, size=ok.size, replace=True)
        try:
            again = engine.fit_curve(m, x[pick], y[pick], start={n: r.parameters[n] for n in free}, rng=_rng(m, ctx), **keywords)
        except FitError:
            continue                                        # a draw that can't be fitted counts as not made
        found.append([*(again.parameters[n] for n in free), *again.derived.values()])
    if len(found) < 2:
        return None, f"the errors are the fit's own: only {len(found)} of {refits} refits could be made"
    spread = np.std(np.array(found), axis=0, ddof=1)
    errors = {n: 0.0 for n in m.parameters}
    errors.update(dict(zip([*free, *r.derived], (float(s) for s in spread))))
    return errors, f"errors from {len(found)} refits of points drawn again at random"


# --8<-- [start:fit_map]
def fit_map(grid, *, model="gaussian_2d", script_settings=None, constraints=None, ctx=None):
    """An analysis (one call with every trace): the map fitted as one image, all its points
    together, by a model of x (the horizontal axis) and y (the traces' coordinate)."""
    m = _map_model(grid, model, script_settings)
    start, fixed, limits = held(m, constraints)
    units = {"x": grid.xq.unit, "y": grid.tq.unit, "value": grid.value.unit}
    r = _fit(lambda: engine.fit_image(m, grid.x, grid.t, grid.a, units=units, start=start, fixed=fixed, bounds=limits, rng=_rng(m, ctx)))
    notes = []
    if m.name == "gaussian_2d" and units["x"] != units["y"] and "angle" not in r.fixed:
        notes.append("x and y have different units: sigma_x and sigma_y are given in each axis's unit, "
                     "the rotation mixes them")
    return answer(m, r, grid.value.unit, [grid.x], notes=notes, limits=limits, titles=map_titles(grid))


def start_map(grid, *, model="gaussian_2d", script_settings=None, constraints=None):
    """Where the fit of this map would start (as `start_curve`)."""
    m = _map_model(grid, model, script_settings)
    x, y = np.meshgrid(np.asarray(grid.x, dtype=float), np.asarray(grid.t, dtype=float))
    z = np.asarray(grid.a, dtype=float)
    ok = np.isfinite(x) & np.isfinite(y) & np.isfinite(z)
    return _start(m, [x[ok], y[ok]], z[ok], constraints, {"x": grid.xq.unit, "y": grid.tq.unit, "value": grid.value.unit},
                  map_titles(grid))


def map_of(x, numbers, *, t, at=None, model="gaussian_2d", script_settings=None, **settings):
    """The fitted map from its numbers: a line per `t`, a number per `x` (LBD draws its contours)."""
    m = chosen(model, 2, script_settings=script_settings, at={a: float(v[0]) for a, v in (at or {}).items()})
    xs, ys = np.meshgrid(np.asarray(x, dtype=float), np.asarray(t, dtype=float))
    return np.asarray(m.evaluate([xs, ys], [float(numbers[n][0]) for n in m.parameters]), dtype=float)
# --8<-- [end:fit_map]


def _map_model(grid, model: str, script_settings=None) -> models.Model:
    if grid.t is None or grid.tq is None:
        raise PluginError("a map is fitted over its two axes; these traces have no coordinate of their own")
    return chosen(model, 2, script_settings=script_settings, at=grid.at)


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
