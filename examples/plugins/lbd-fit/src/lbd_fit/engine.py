"""The fitting engine: least squares (`solver.py`, scipy's `trf`) on LBD's arrays.

- `fit_curve(model, x, values)`: one curve;
- `fit_sweep(model, x, values, axis)`: along one axis, over every other axis (each curve on its
  own), giving each parameter, its error and the goodness of fit as arrays over the swept axes;
- `fit_image(model, x, y, values)`: a map as one image (a 2-D model, all points together);
- `fit(model, coords, values)`: any number of coordinates (what the three above use).

Each takes the model (a `Model`, or a built-in model's name), and as keywords:

- `units`: the data's units, {"x": "s", "value": "V"} (`y`, `x1` … for more coordinates), for the
  parameters' units;
- `fixed`: parameters held at a value, {"offset": 0.0};
- `bounds`: {"sigma": (0, None)}, None for open; they replace the model's own bounds of that name;
- `start`: starting values that replace the model's guess, {"centre": 3.2};
- `sigma`: each point's error (same shape as the values), for weights and an absolute reduced χ²;
- `rng`: the random generator for a script's own fit that takes one (without it, one of seed 0).

A user's script may bring its own fit (`Model.fit`): its numbers are used as they are, and everything
below is worked out from them the same way. A script for complex values is fitted to the real and
imaginary parts together (each point counts as two).

The parameters' errors are one standard deviation from the fit's covariance. Without `sigma` they
are scaled by how far the points scatter around the fit (the reduced χ² taken as 1); with `sigma`
they follow from the points' errors as given.

Points with a missing (NaN) or infinite value or coordinate are left out, and counted
(`left_out`). What can't be fitted raises `FitError` (too few points, a fit that doesn't converge,
…) saying what happened and what to try; in a sweep, a curve that can't be fitted is marked
(`failed`) with its position, and the others are fitted. A user's script that fails raises
`ScriptError` (its file and line).

Results are plain: dicts of floats or of numpy arrays, so they can be written as LBD data.
"""

import math
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple, Union

import numpy as np

from . import models as _models
from . import solver
from .models import Model, coordinate_names, unit_of
from .scripts import PARAMETER_NAME, Place, ScriptError, where_in


class FitError(Exception):
    """A fit that couldn't be made: the message says why and what to try."""


@dataclass
class FitResult:
    """One fit's result.

    - `parameters`, `errors`: name → value, in the model's order (a held parameter's error is 0);
    - `fixed`: the parameters held at a value; `units`: name → unit ("" when not known);
    - `r_squared`: 1 − (residual sum of squares)/(total sum of squares), NaN for constant data;
    - `reduced_chi_squared`: Σ residual² / (points − free parameters), in the values' unit
      squared; with `sigma`, Σ (residual/sigma)² / (points − free parameters), without a unit;
    - `n_points`: the points fitted; `left_out`: the points left out (NaN, infinite);
    - `fitted`: the model at the data's coordinates (the values' shape); `residuals`: values − fitted;
    - `settings`: the model and its settings (enough to make the fit again);
    - `notes`: what is worth knowing about this fit (errors that couldn't be estimated, …);
    - `derived`, `derived_errors`: numbers a script works out from the parameters (their units are in
      `units`); `warnings`: what a script's own check says against this fit.
    """
    model: str
    title: str
    parameters: Dict[str, float]
    errors: Dict[str, float]
    fixed: Tuple[str, ...]
    units: Dict[str, str]
    r_squared: float
    reduced_chi_squared: float
    n_points: int
    left_out: int
    fitted: np.ndarray
    residuals: np.ndarray
    settings: Dict[str, Any]
    notes: List[str] = field(default_factory=list)
    derived: Dict[str, float] = field(default_factory=dict)
    derived_errors: Dict[str, float] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)

    def rows(self) -> List[Dict[str, Any]]:
        """The parameters (then the derived numbers) as table rows: name, value, error, unit, held fixed."""
        values, errors = {**self.parameters, **self.derived}, {**self.errors, **self.derived_errors}
        return [{"name": n, "value": v, "error": errors[n], "unit": self.units.get(n, ""), "fixed": n in self.fixed}
                for n, v in values.items()]


@dataclass
class SweepResult:
    """A fit along one axis over every other axis: every array has the swept axes' shape
    (`shape`), except `fitted`, which has the values' shape.

    - `axis`: the fitted axis (its index in the values); `swept`: the swept axes' (name, values),
      in order, as given (None when not given);
    - `parameters`, `errors`: name → array; `r_squared`, `reduced_chi_squared`: arrays;
      `n_points`: points fitted per curve (0 for a failed one);
    - `fitted`: each curve's model on the fitted axis; NaN for a failed curve;
    - `failed`: True where a curve couldn't be fitted, and `problems` says why, one dict per such
      curve: {"index": (…), "at": "…", "message": "…"};
    - `fixed`, `units`, `settings`, `model`, `title`: as `FitResult`;
    - `notes`: notes of single curves, each with how many curves it concerns.
    """
    model: str
    title: str
    axis: int
    shape: Tuple[int, ...]
    swept: Optional[List[Tuple[str, np.ndarray]]]
    parameters: Dict[str, np.ndarray]
    errors: Dict[str, np.ndarray]
    fixed: Tuple[str, ...]
    units: Dict[str, str]
    r_squared: np.ndarray
    reduced_chi_squared: np.ndarray
    n_points: np.ndarray
    fitted: np.ndarray
    failed: np.ndarray
    problems: List[Dict[str, Any]]
    settings: Dict[str, Any]
    notes: List[str] = field(default_factory=list)

    def rows(self, index: Tuple[int, ...]) -> List[Dict[str, Any]]:
        """The parameters of the curve at `index` (of the swept axes) as table rows."""
        index = tuple(index)
        return [{"name": n, "value": float(self.parameters[n][index]), "error": float(self.errors[n][index]),
                 "unit": self.units.get(n, ""), "fixed": n in self.fixed} for n in self.parameters]


# ---- one fit ------------------------------------------------------------------------------------

def _model(model: Union[Model, str]) -> Model:
    if isinstance(model, Model):
        return model
    if isinstance(model, str):
        try:
            return _models.model(model)
        except ValueError as e:
            raise FitError(str(e)) from None
    raise FitError(f"A model is a Model or a built-in model's name, not {type(model).__name__}.")


class _ModelFailed(Exception):
    """A user's model or guess raised while the fit ran (carried out of scipy, then said)."""

    def __init__(self, error: BaseException, during: str):
        super().__init__(str(error))
        self.error, self.during = error, during


def _call(model: Model, during: str, function: Callable, *args):
    try:
        return function(*args)
    except Exception as e:   # noqa: BLE001 - said below with where it happened
        if model.source is None:
            raise
        raise _ModelFailed(e, during) from e


def _script_error(model: Model, failed: _ModelFailed) -> ScriptError:
    e = failed.error
    return ScriptError(model.source, where_in(model.source, e),
                       f"{failed.during} failed: {type(e).__name__}: {e}.")


def _checked_names(model: Model, what: str, given: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    given = dict(given or {})
    unknown = [k for k in given if k not in model.parameters]
    if unknown:
        raise FitError(f"{what} names {', '.join(map(repr, unknown))}, which the model {model.title!r} doesn't have "
                       f"(its parameters: {', '.join(model.parameters)}).")
    return given


def _bounds(model: Model, bounds) -> Dict[str, Tuple[float, float]]:
    out = {}
    for name in model.parameters:
        lo, hi = bounds.get(name, model.bounds.get(name, (None, None)))
        lo = -np.inf if lo is None else float(lo)
        hi = np.inf if hi is None else float(hi)
        if not lo < hi:
            raise FitError(f"The limits of {name} are {lo:.6g} and {hi:.6g}: the lowest must be below the highest "
                           "(to hold a parameter at a value, hold it fixed).")
        out[name] = (lo, hi)
    return out


def _inside(value: float, lo: float, hi: float) -> float:
    """A starting value moved inside its bounds (scipy needs it strictly inside)."""
    if lo < value < hi:
        return value
    if math.isfinite(lo) and math.isfinite(hi):
        return lo + (hi - lo) / 2 if not lo <= value <= hi else min(max(value, lo + (hi - lo) * 1e-3), hi - (hi - lo) * 1e-3)
    if math.isfinite(lo):
        step = abs(value - lo) or max(abs(lo), 1.0) * 1e-3
        return lo + step
    step = abs(hi - value) or max(abs(hi), 1.0) * 1e-3
    return hi - step


def _guess(model: Model, pts, y) -> Dict[str, float]:
    """What the model's guess gives for these points, by name ({}: the model has none)."""
    g = _call(model, "guess()", model.start, pts, y)
    if g is None:
        return {}
    if isinstance(g, Mapping):
        return {k: v for k, v in g.items() if k in model.parameters}
    g = list(np.ravel(g))
    if len(g) != len(model.parameters):
        raise FitError(f"The guess gives {len(g)} starting values; the model has "
                       f"{len(model.parameters)} parameters ({', '.join(model.parameters)}).")
    return dict(zip(model.parameters, g))


def start_values(model: Union[Model, str], coords: Sequence[np.ndarray], values: np.ndarray) -> Dict[str, float]:
    """Where a fit of these points (finite ones) would start: the model's guess, 1 where it has none."""
    model = _model(model)
    if np.size(values) == 0:
        raise FitError("There are no points with a value to start from.")
    try:
        with np.errstate(all="ignore"):
            guess = _guess(model.for_data(coords), coords, values)
    except _ModelFailed as failed:
        raise _script_error(model, failed) from failed.error
    out = {n: float(guess.get(n, 1.0)) for n in model.parameters}
    return {n: v if math.isfinite(v) else 1.0 for n, v in out.items()}


def _settings(model: Model, fixed, bounds, start, sigma) -> Dict[str, Any]:
    return {"model": model.name, "options": dict(model.options), "script": model.source,
            "fixed": {k: float(v) for k, v in fixed.items()},
            "bounds": {k: [None if lo is None else float(lo), None if hi is None else float(hi)]
                       for k, (lo, hi) in bounds.items()},
            "start": {k: float(v) for k, v in start.items()},
            "weighted": sigma is not None,
            **({"script_settings": {k: model.given[k] for k in model.settings}} if model.settings else {})}


def fit(model: Union[Model, str], coords: Sequence[Any], values, **keywords) -> FitResult:
    """Fit `model` to `values` at `coords` (one array per coordinate, each broadcast to the values'
    shape). See the module's docstring for the keywords."""
    # overflow and the like while scipy tries parameters are part of searching, not problems
    with np.errstate(all="ignore"):
        return _fit(model, coords, values, **keywords)


def _fit(model: Union[Model, str], coords: Sequence[Any], values, *, units: Optional[Mapping[str, str]] = None,
        fixed: Optional[Mapping[str, float]] = None, bounds: Optional[Mapping[str, Tuple]] = None,
        start: Optional[Mapping[str, float]] = None, sigma=None, rng=None) -> FitResult:
    model = _model(model)
    values = np.asarray(values)
    if np.iscomplexobj(values) and not model.is_complex:
        raise FitError("These values are complex numbers; this model fits real values (choose a value form first, "
                       "such as the magnitude or the phase).")
    if model.is_complex and not np.iscomplexobj(values):
        raise FitError(f"The model {model.title!r} fits complex values; these are real numbers.")
    try:
        values = values.astype(complex if model.is_complex else float)
    except (TypeError, ValueError):
        raise FitError("These values aren't numbers, so they can't be fitted.") from None
    if len(coords) != model.dimensions:
        what = {1: "curves (1 coordinate)", 2: "maps (2 coordinates)"}.get(model.dimensions,
                                                                          f"{model.dimensions} coordinates")
        raise FitError(f"The model {model.title!r} fits {what}; these data have {len(coords)} coordinate"
                       f"{'s' if len(coords) != 1 else ''}.")
    try:
        coords = [np.broadcast_to(np.asarray(c, dtype=float), values.shape) for c in coords]
    except ValueError:
        shapes = ", ".join(str(np.shape(c)) for c in coords)
        raise FitError(f"The coordinates' shapes ({shapes}) don't fit the values' shape {values.shape}.") from None
    weights = None
    if sigma is not None:
        try:
            weights = np.broadcast_to(np.asarray(sigma, dtype=float), values.shape)
        except ValueError:
            raise FitError(f"The points' errors (sigma) have the shape {np.shape(sigma)}, "
                           f"not the values' shape {values.shape}.") from None
    fixed = _checked_names(model, "Held fixed", fixed)
    user_bounds = _checked_names(model, "The bounds", bounds)
    start = _checked_names(model, "The starting values", start)
    limits = _bounds(model, user_bounds)
    free = [n for n in model.parameters if n not in fixed]
    if not free:
        raise FitError("Every parameter is held fixed, so there is nothing to fit; let at least one vary.")

    usable = np.isfinite(values)
    for c in coords:
        usable &= np.isfinite(c)
    if weights is not None:
        usable &= np.isfinite(weights) & (weights > 0)
    n, left_out = int(usable.sum()), int(values.size - usable.sum())
    if n == 0:
        raise FitError(f"There are no usable points ({left_out} missing or infinite), so nothing can be fitted.")
    if n * (2 if model.is_complex else 1) <= len(free):
        raise FitError(f"Too few points: {n} usable{f' ({left_out} missing or infinite)' if left_out else ''}, "
                       f"and the model has {len(free)} free parameters; a fit needs more points than free "
                       "parameters (hold some fixed, or fit more points).")
    pts = [c[usable] for c in coords]
    y = values[usable]
    s = weights[usable] if weights is not None else None
    notes: List[str] = []
    model = model.for_data(pts)                  # what it takes from the data (a decay's x_start)
    if model.note:
        notes.append(model.note)
    words = dict(units or {})
    known = {w: words.get(w, "") for w in coordinate_names(model.dimensions) + ("value",)}

    try:
        # starting values: given, else the model's guess, else 1 (inside the bounds)
        guess: Dict[str, float] = {}
        if any(name not in start for name in free):
            guess = _guess(model, pts, y)
            if not guess and model.fit is None:
                notes.append("No guess: the parameters without a starting value started at 1.")
        p0 = []
        for name in free:
            v = start.get(name, guess.get(name, 1.0))
            try:
                v = float(v)
            except (TypeError, ValueError):
                raise FitError(f"The starting value of {name!r} is {v!r}, not a number.") from None
            if not math.isfinite(v):
                raise FitError(f"The starting value of {name!r} is {v}; give one (start) or hold it fixed.")
            p0.append(_inside(v, *limits[name]))
        held = {k: float(v) for k, v in fixed.items()}
        own: Dict[str, float] = {}                   # errors a script's own fit gives of derived numbers

        def full(free_values):
            given = dict(zip(free, free_values))
            return [given[n] if n in given else held[n] for n in model.parameters]

        def f(free_values):
            out = _call(model, "model()", model.evaluate, pts, full(free_values))
            return np.broadcast_to(_numbers(model, out), y.shape)

        # (a script's own fit may need no start: only its results are looked at)
        first = _numbers(model, _call(model, "model()", model.evaluate, pts, full(p0))) if model.fit is None else np.zeros(1)
        try:
            np.broadcast_to(first, y.shape)
        except ValueError:
            raise FitError(f"The model gives values of the shape {first.shape}, not one per point "
                           f"({y.shape}).") from None
        if not np.all(np.isfinite(first)):
            raise FitError("The model gives missing or infinite values at the starting values "
                           f"({', '.join(f'{k} = {v:.4g}' for k, v in zip(free, p0))}); "
                           "give other starting values or bounds.")
        lo = [limits[n][0] for n in free]
        hi = [limits[n][1] for n in free]
        weight = 1.0 if s is None else 1.0 / s

        def residuals_of(free_values):
            r = (f(free_values) - y) * weight
            return np.concatenate([r.real, r.imag]) if model.is_complex else r

        try:
            if model.fit is not None:
                popt, pcov, errs, own = _own_fit(model, pts, y, dict(zip(free, p0)), held, limits, bool(user_bounds), rng)
            else:
                popt, pcov = solver.least(residuals_of, p0, lo, hi,
                                      size=float(np.linalg.norm((y - y.mean()) * weight)) or float(np.linalg.norm(y * weight)),
                                      level=float(np.linalg.norm(y * weight)))
        except RuntimeError as e:
            raise FitError("The fit didn't settle on a result: this may not be a model of these data. Try another "
                           "model or a simpler one, other starting values or limits, or hold a parameter.") from e
        except (ValueError, np.linalg.LinAlgError) as e:
            raise FitError(f"The fit couldn't start: {e}.") from None
        if model.fit is None:
            if pcov is not None and s is None:       # the points' scatter says how large their errors are
                pcov = pcov * float(np.sum(residuals_of(popt) ** 2)) / (n * (2 if model.is_complex else 1) - len(free))
            errs = np.sqrt(np.diag(pcov)) if pcov is not None else np.full(len(free), np.nan)
            if pcov is None:
                notes.append("The parameters' errors couldn't be estimated (the data don't settle every parameter, "
                             "or two parameters do the same); they are shown as missing.")
    except _ModelFailed as failed:
        raise _script_error(model, failed) from failed.error

    params = dict(zip(model.parameters, full(popt)))
    errors = {name: 0.0 for name in model.parameters}
    errors.update(dict(zip(free, (float(e) for e in errs))))
    if model.tidy is not None:                   # one way of writing what can be written several ways
        params, errors, more = model.tidy(params, errors, tuple(fixed), known)
        notes += more

    fitted = _numbers(model, model.evaluate(coords, list(params.values())))
    fitted = np.array(np.broadcast_to(fitted, values.shape))
    fitted[~np.all([np.isfinite(c) for c in coords], axis=0)] = np.nan
    residuals = values - fitted
    r = residuals[usable]
    ss_res = float(np.sum(np.abs(r) ** 2))
    ss_tot = float(np.sum(np.abs(y - y.mean()) ** 2))
    dof = n * (2 if model.is_complex else 1) - len(free)
    chi = float(np.sum(np.abs(r / s) ** 2)) / dof if s is not None else ss_res / dof
    # An error far below the precision of its own number, on data the model doesn't follow exactly, is
    # rounding in the covariance, not certainty (a decay fitted to noise): missing, and said.
    if ss_res > 1e-20 * ss_tot and model.fit is None:
        false = [k for k in free if math.isfinite(errors[k]) and errors[k] < 1e-13 * abs(params[k])]
        if false:
            errors.update({k: math.nan for k in false})
            notes.append(f"The error of {', '.join(false)} couldn't be estimated (the data don't settle it); "
                         "it is shown as missing.")
    if left_out:
        notes.append(f"{left_out} point{'s' if left_out != 1 else ''} with a missing or infinite value "
                     "or coordinate left out.")
    try:
        derived, derived_errors = _derived(model, params, errors, free, pcov, own)
        said, more = _checked(model, pts, y, {**params, **derived}, {**errors, **derived_errors})
    except _ModelFailed as failed:
        raise _script_error(model, failed) from failed.error

    return FitResult(
        model=model.name, title=model.title,
        parameters={k: float(v) for k, v in params.items()}, errors=errors,
        fixed=tuple(n for n in model.parameters if n in fixed),
        units={n: unit_of(model.units[n], known) if n in model.units else "" for n in (*model.parameters, *derived)},
        derived=derived, derived_errors=derived_errors, warnings=said,
        r_squared=1.0 - ss_res / ss_tot if ss_tot > 0 else float("nan"),
        reduced_chi_squared=chi, n_points=n, left_out=left_out,
        fitted=fitted, residuals=residuals,
        settings=_settings(model, fixed, user_bounds, start, sigma), notes=notes + more)


# ---- what a user's script brings ------------------------------------------------------------------

def _numbers(model: Model, out: Any) -> np.ndarray:
    """What a model gave, as numbers of its kind; a real one that gives complex numbers is said."""
    out = np.asarray(out)
    if np.iscomplexobj(out) and not model.is_complex:
        raise FitError(f"The model {model.title!r} gives complex numbers; to fit complex values, write "
                       "values = \"complex\" in the script.")
    return out.astype(complex if model.is_complex else float)


def _wrong(model: Model, what: str) -> ScriptError:
    return ScriptError(model.source, None, what)


def _value(model: Model, name: str, given: Any, what: str) -> float:
    try:
        return float(given)
    except (TypeError, ValueError):
        raise _wrong(model, f"{what} gives {given!r} for {name}, not a number.") from None


def _own_fit(model: Model, pts, y, start: Dict[str, float], held: Dict[str, float], limits, limited: bool, rng):
    """The script's own fit: (its values and covariance over the free parameters, their errors, the errors it gives of
    derived numbers). What can't be used is said: a parameter left out, no number, outside its limits, or
    a parameter held or limited by the user that the script's fit doesn't know of."""
    asks = model.asks.get("fit", ())
    for word, doing in (("fixed", held), ("limits", limited)):
        if doing and word not in asks:
            raise FitError(f"The fit of this script can't {'hold' if word == 'fixed' else 'limit'} a parameter: let it "
                           f"change again, or write the script's fit as fit(..., *, {word}).")
    given = _call(model, "fit()", lambda: model.use("fit", model.fit, *model.coords_as_given(pts), y, {**start, **held},
                                                    fixed=dict(held), limits={n: tuple(None if np.isinf(v) else v for v in b) for n, b in limits.items()},
                                                    rng=np.random.default_rng(0) if rng is None else rng))
    found, cov = given if isinstance(given, tuple) and len(given) == 2 and isinstance(given[0], Mapping) else (given, None)
    if not isinstance(found, Mapping):
        raise _wrong(model, "fit() returns its results by name, {\"rate\": (value, error), ...}, not " f"{type(found).__name__}.")
    free = list(start)
    if cov is not None:
        cov = np.asarray(cov, dtype=float)
        size = len(model.parameters)
        if cov.shape != (size, size):
            raise _wrong(model, f"fit()'s covariance has the shape {cov.shape}, not {(size, size)}: one row and column per "
                                "parameter of model(), in its order.")
        at = [model.parameters.index(n) for n in free]
        cov = cov[np.ix_(at, at)]
        cov = cov if np.isfinite(cov).all() and (np.diag(cov) >= 0).all() else None
    values, errors, own = [], [], {}
    for name, v in found.items():
        v, e = v if isinstance(v, (tuple, list)) and len(v) == 2 else (v, None)
        if name not in model.parameters:
            own[name] = math.nan if e is None else _value(model, name, e, "fit()")
            continue
        v = _value(model, name, v, "fit()")
        if name in held and abs(v - held[name]) > 1e-9 * max(abs(v), abs(held[name])):
            raise FitError(f"{name} is held at {held[name]:.6g}, and the script's fit changed it to {v:.6g}.")
    for k, name in enumerate(free):
        if name not in found:
            raise _wrong(model, f"fit() gives no {name} (it gives {', '.join(map(str, found)) or 'nothing'}).")
        v, e = found[name] if isinstance(found[name], (tuple, list)) and len(found[name]) == 2 else (found[name], None)
        v = _value(model, name, v, "fit()")
        if not math.isfinite(v):
            raise FitError(f"The script's fit found no number for {name}.")
        lo, hi = limits[name]
        if v < lo - 1e-9 * abs(lo) or v > hi + 1e-9 * abs(hi):
            raise FitError(f"The script's fit gives {name} = {v:.6g}, outside its limits ({lo:.6g} to {hi:.6g}).")
        e = (math.sqrt(cov[k, k]) if cov is not None else math.nan) if e is None else _value(model, name, e, "fit()")
        if e < 0:
            raise _wrong(model, f"fit() gives the error {e:.6g} for {name}; an error isn't negative.")
        values.append(v)
        errors.append(e)
    return np.array(values), cov, np.array(errors), own


def _derived(model: Model, params: Dict[str, float], errors: Dict[str, float], free: List[str], cov,
             own: Mapping[str, float]) -> Tuple[Dict[str, float], Dict[str, float]]:
    """The numbers the script works out from the parameters, and their errors: from the covariance, since the
    parameters' errors aren't independent. Without one (a script's own fit that gives none), only a number
    that depends on one parameter has an error, unless the script's fit gives it."""
    if model.derived is None:
        if own:
            raise _wrong(model, f"fit() gives {', '.join(own)}, which model() doesn't take (its parameters: "
                                f"{', '.join(model.parameters)}).")
        return {}, {}
    values = derived_of(model, params)
    stray = [n for n in own if n not in values]
    if stray:
        raise _wrong(model, f"fit() gives {', '.join(stray)}, which neither model() takes nor derived() gives.")
    stray = [n for n in (*model.units, *model.titles) if n not in values and n not in model.parameters]
    if stray and not any(n in model.settings for n in model.asks.get("derived", ())):     # (a setting may leave one out)
        raise _wrong(model, f"units or titles name {stray[0]!r}, which neither model() takes nor derived() gives.")
    slopes = {n: np.zeros(len(free)) for n in values}
    for k, name in enumerate(free):
        if name not in model.derived_from:
            continue
        e = errors[name] if math.isfinite(errors[name]) else 0.0
        h = max(1e-3 * e, 1e-7 * abs(params[name])) or 1e-7
        up, down = (derived_of(model, {**params, name: params[name] + d}) for d in (h, -h))
        for n in values:
            slopes[n][k] = (up.get(n, math.nan) - down.get(n, math.nan)) / (2 * h)
    out = {}
    for n, g in slopes.items():
        of = np.flatnonzero(g)                           # (a slope that isn't a number: missing)
        if own.get(n) is not None and math.isfinite(own[n]):
            out[n] = float(own[n])
        elif not of.size:
            out[n] = 0.0
        elif cov is not None:
            out[n] = float(math.sqrt(max(g @ cov @ g, 0.0))) if np.isfinite(g).all() else math.nan
        else:
            out[n] = float(abs(g[of[0]]) * errors[free[of[0]]]) if of.size == 1 else math.nan
    return values, out


def derived_of(model: Model, params: Mapping[str, float]) -> Dict[str, float]:
    """What the script's derived() gives for these parameters ({}: it has none), checked."""
    if model.derived is None:
        return {}
    given = _call(model, "derived()", lambda: model.use("derived", model.derived, *(params[n] for n in model.derived_from)))
    if not isinstance(given, Mapping) or not given:
        raise _wrong(model, "derived() returns numbers by name, {\"name\": number, ...}" f", not {given!r}.")
    for n in given:
        if not isinstance(n, str) or not PARAMETER_NAME.match(n) or n in model.parameters:
            raise _wrong(model, f"derived() gives {n!r}, which can't be a result's name: a name is lowercase letters, digits "
                                "and _, starting with a letter, and not a parameter's.")
    return {n: _value(model, n, v, "derived()") for n, v in given.items()}


def derived_values(model: Model, params: Mapping[str, float]) -> Dict[str, float]:
    """`derived_of`, a script that fails said as everywhere (`ScriptError`)."""
    try:
        return derived_of(model, params)
    except _ModelFailed as failed:
        raise _script_error(model, failed) from failed.error


def _checked(model: Model, pts, y, values: Dict[str, float], errors: Dict[str, float]) -> Tuple[List[str], List[str]]:
    """(The warnings, the notes) of the script's own check."""
    if model.check is None:
        return [], []
    said = _call(model, "check()", lambda: model.use("check", model.check, *model.coords_as_given(pts), y, dict(values), dict(errors)))
    said = said if isinstance(said, Mapping) else {"warnings": said}
    out = []
    for what in ("warnings", "notes"):
        texts = said.get(what) or []
        texts = [texts] if isinstance(texts, str) else texts
        if set(said) - {"warnings", "notes"} or not isinstance(texts, (list, tuple)) or not all(isinstance(t, str) for t in texts):
            raise _wrong(model, "check() returns warnings (a text, a list of texts, or nothing), or {\"warnings\": [...], \"notes\": [...]}"
                                f", not {said.get(what)!r}.")
        out.append([t for t in texts if t.strip()])
    return out[0], out[1]


def fit_curve(model: Union[Model, str], x, values, **keywords) -> FitResult:
    """Fit one curve: `values` over `x` (the same length)."""
    x, values = np.asarray(x), np.asarray(values)
    if x.ndim != 1 or values.ndim != 1 or len(x) != len(values):
        raise FitError(f"A curve is values over x of the same length (here x {x.shape}, values {values.shape}); "
                       "for more axes use a sweep.")
    return fit(model, [x], values, **keywords)


def fit_image(model: Union[Model, str], x, y, values, **keywords) -> FitResult:
    """Fit a map as one image: `values` of shape (len(y), len(x)) (rows along y, as a heatmap),
    or `x` and `y` of the values' shape. The model takes two coordinates (`gaussian_2d`, `plane`,
    a user's map model)."""
    x, y, values = np.asarray(x, dtype=float), np.asarray(y, dtype=float), np.asarray(values)
    if values.ndim != 2:
        raise FitError(f"A map is a 2-D array of values; these have the shape {values.shape}.")
    if x.ndim == 1 and y.ndim == 1:
        if values.shape != (len(y), len(x)):
            raise FitError(f"A map's values have the shape (len(y), len(x)) = ({len(y)}, {len(x)}); "
                           f"these have {values.shape}.")
        x, y = np.meshgrid(x, y)
    return fit(model, [x, y], values, **keywords)


def curve(model: Union[Model, str], parameters: Mapping[str, float], *coords) -> np.ndarray:
    """The model with `parameters` (name → value) at `coords`, e.g. a fitted curve on a finer x.
    For a fit's parameters, give the model as fitted, `model(r.model, **r.settings["options"])`:
    a decay is counted from the x_start it was fitted with (a model left to settle it takes the
    lowest of these coords)."""
    model = _model(model)
    missing = [n for n in model.parameters if n not in parameters]
    if missing:
        raise FitError(f"The parameters {', '.join(missing)} of the model {model.title!r} aren't given.")
    try:
        return _numbers(model, _call(model, "model()", model.evaluate, [np.asarray(c, dtype=float) for c in coords],
                                     [float(parameters[n]) for n in model.parameters]))
    except _ModelFailed as failed:
        raise _script_error(model, failed) from failed.error


# ---- a sweep: one curve after the other ---------------------------------------------------------

def _position(index, swept) -> str:
    if not swept:
        return f"index {tuple(int(i) for i in index)}"
    parts = []
    for i, (name, vals) in zip(index, swept):
        vals = np.asarray(vals)
        parts.append(f"{name} = {vals[i]:.6g}" if vals.ndim == 1 and i < len(vals) else f"{name} index {i}")
    return ", ".join(parts) + f" (index {tuple(int(i) for i in index)})"


def fit_sweep(model: Union[Model, str], x, values, axis: int = -1, *,
              swept: Optional[Sequence[Tuple[str, Any]]] = None,
              progress: Optional[Callable[[int, int], None]] = None,
              check: Optional[Callable[[], None]] = None, **keywords) -> SweepResult:
    """Fit along `axis` of `values`, each curve on its own, over every other axis.

    `x`: the fitted axis's coordinate, of length values.shape[axis], or of the values' shape (a
    coordinate that differs from curve to curve). `swept`: the other axes' (name, values), in order,
    to say where a curve that can't be fitted is. `progress(done, total)` is called after each
    curve and `check()` before each (it may raise to stop). The other keywords: as `fit`; each
    curve gets its own guess unless `start` is given."""
    model = _model(model)
    if model.dimensions != 1:
        raise FitError(f"A sweep fits curves; the model {model.title!r} fits {model.dimensions} coordinates "
                       "(fit a map as an image).")
    values = np.asarray(values)
    if values.ndim < 2:
        raise FitError("A sweep needs values over two or more axes; for one curve, fit the curve.")
    if not -values.ndim <= axis < values.ndim:
        raise FitError(f"There is no axis {axis} in values of {values.ndim} axes.")
    axis = axis % values.ndim
    x = np.asarray(x, dtype=float)
    model = model.for_data([x])                  # one x_start (a decay's) for every curve: the lowest x
    v = np.moveaxis(values, axis, -1)
    if x.ndim == 1:
        if len(x) != v.shape[-1]:
            raise FitError(f"The fitted axis has {v.shape[-1]} points, but x has {len(x)}.")
        xs = np.broadcast_to(x, v.shape)
    elif x.shape == values.shape:
        xs = np.moveaxis(x, axis, -1)
    else:
        raise FitError(f"x has the shape {x.shape}; it is 1-D (length {v.shape[-1]}) or the values' shape {values.shape}.")
    shape = v.shape[:-1]
    if swept is not None:
        swept = [(str(name), np.asarray(vals)) for name, vals in swept]
        if len(swept) != len(shape):
            raise FitError(f"swept names {len(swept)} axes; the values have {len(shape)} swept axes.")
    sigma = keywords.pop("sigma", None)
    if sigma is not None:
        try:
            sigma = np.moveaxis(np.broadcast_to(np.asarray(sigma, dtype=float), values.shape), axis, -1)
        except ValueError:
            raise FitError(f"The points' errors (sigma) have the shape {np.shape(sigma)}, "
                           f"not the values' shape {values.shape}.") from None
    params = {n: np.full(shape, np.nan) for n in model.parameters}
    errors = {n: np.full(shape, np.nan) for n in model.parameters}
    r2, chi = np.full(shape, np.nan), np.full(shape, np.nan)
    count = np.zeros(shape, dtype=int)
    fitted = np.full(v.shape, np.nan, dtype=complex if model.is_complex else float)
    failed = np.zeros(shape, dtype=bool)
    problems: List[Dict[str, Any]] = []
    notes: Dict[str, int] = {}
    total = int(np.prod(shape))
    last: Optional[FitResult] = None
    for done, index in enumerate(np.ndindex(*shape), 1):
        if check is not None:
            check()
        try:
            here = model.with_given(at=Place({name: float(vals[i]) for i, (name, vals) in zip(index, swept)
                                              if vals.ndim == 1 and vals.dtype.kind in "biuf"})) if swept else model
            r = fit(here, [xs[index]], v[index], sigma=None if sigma is None else sigma[index], **keywords)
        except FitError as e:
            failed[index] = True
            problems.append({"index": tuple(int(i) for i in index), "at": _position(index, swept), "message": str(e)})
        except ScriptError as e:
            raise ScriptError(e.path, e.line, f"{e.what[:-1] if e.what.endswith('.') else e.what} "
                                              f"(fitting the curve at {_position(index, swept)}).") from e
        else:
            last = r
            for n, value in {**r.parameters, **r.derived}.items():
                params.setdefault(n, np.full(shape, np.nan))[index] = value
                errors.setdefault(n, np.full(shape, np.nan))[index] = {**r.errors, **r.derived_errors}[n]
            for w in r.warnings:
                notes[w] = notes.get(w, 0) + 1
            r2[index], chi[index], count[index] = r.r_squared, r.reduced_chi_squared, r.n_points
            fitted[index] = r.fitted
            for note in r.notes:
                notes[note] = notes.get(note, 0) + 1
        if progress is not None:
            progress(done, total)
    fixed = _checked_names(model, "Held fixed", keywords.get("fixed"))
    words = dict(keywords.get("units") or {})
    known = {w: words.get(w, "") for w in ("x", "value")}
    return SweepResult(
        model=model.name, title=model.title, axis=axis, shape=tuple(shape), swept=swept,
        parameters=params, errors=errors, fixed=tuple(n for n in model.parameters if n in fixed),
        units={n: unit_of(model.units[n], known) if n in model.units else "" for n in params},
        r_squared=r2, reduced_chi_squared=chi, n_points=count,
        fitted=np.moveaxis(fitted, -1, axis), failed=failed, problems=problems,
        settings=last.settings if last else _settings(model, fixed, keywords.get("bounds") or {},
                                                      keywords.get("start") or {}, sigma),
        notes=[f"{note} ({k} of {total} curves)" for note, k in notes.items()])


def doubts(model: Model, result: FitResult, coords: Sequence[np.ndarray],
           bounds: Optional[Mapping[str, Any]] = None) -> List[str]:
    """Why a fit should be looked at before its numbers are used, in a few words each; none where nothing
    speaks against it. It looks at what makes a fit's numbers mean nothing although they were worked out: a
    model that explains little of the data, a height, a width, a decay time or a frequency that isn't clear of
    its error, a peak outside the data or narrower than the points, a parameter that ran into its limit,
    errors that couldn't be estimated."""
    out: List[str] = []
    p, e = result.parameters, result.errors
    free = [n for n in p if n not in result.fixed]
    if math.isfinite(result.r_squared) and result.r_squared < 0.5:
        out.append(f"the model explains little of the data (R² {result.r_squared:.2f})")
    if any(not math.isfinite(e[n]) for n in free):
        out.append("the errors couldn't be worked out")
    out += result.warnings
    for n in model.heights:
        if n in free and math.isfinite(e[n]) and abs(p[n]) < 2 * e[n]:
            out.append(f"{n} isn't clear of its error")
    x = np.asarray(coords[0], dtype=float)
    x = np.unique(x[np.isfinite(x)])
    if len(x) > 1:
        span, step = float(x[-1] - x[0]), float(np.median(np.diff(x)))
        for n in model.places:
            if not x[0] <= p[n] <= x[-1]:
                out.append(f"{n} is outside the data")
        for n in model.widths:
            if p[n] > span:
                out.append(f"{n} is wider than the data")
            elif p[n] < step:
                out.append(f"{n} is narrower than the step between the points")
    said = {t.split(" ")[0] for t in out}                     # (one reason per width is enough)
    for n in (*model.widths, *model.scales):
        if n in free and n not in said and math.isfinite(e[n]) and abs(p[n]) < e[n]:
            out.append(f"{n} is smaller than its error")
    for n in free:
        low, high = {**model.bounds, **(bounds or {})}.get(n, (None, None))
        for limit in (low, high):
            if limit is not None and abs(p[n] - limit) <= 1e-6 * max(abs(limit), abs(p[n]), 1e-300):
                out.append(f"{n} is at its limit ({with_unit(limit, result.units.get(n, ''))})")
    return out


def with_unit(v: float, unit: str) -> str:
    """A number with its unit, as LBD writes it: "1 MHz" for 1e6 Hz."""
    if not unit:
        return f"{v:.6g}"
    from lbd.plot.units import prefix_scale

    factor, shown = prefix_scale(np.array([v], dtype=float), unit, warn=False) if v else (1.0, unit)
    return f"{v * factor:.6g} {shown}"
