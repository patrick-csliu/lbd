"""Fit models: what a model is, and the built-in ones.

A model is a function of the coordinates and the parameters:

- a curve model (1 coordinate): `f(x, a, b, ...)`;
- a map model (2 coordinates): `f(x, y, a, b, ...)`;
- a model of N >= 3 coordinates: `f(coords, a, b, ...)`, where `coords` has shape (N, points).

Each model also has a `guess(...)` that works out starting values from the data (the same
coordinates, then the values), default bounds (a width is positive) and, where it says how, the unit
of each parameter from the units of the coordinates and the values (`unit_of`).

The built-in models are listed by `MODELS`; `model(name, **options)` gives one, with its options
(a polynomial's degree, how many peaks a sum has).
"""

import dataclasses
import functools
import math
import warnings
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np
from scipy.signal import find_peaks, peak_widths

Bounds = Tuple[Optional[float], Optional[float]]


@dataclass(frozen=True)
class Model:
    """A fit model.

    - `name`: its name in settings and saved results ("gaussian"; a script's file name);
    - `title`: the name shown;
    - `parameters`: the parameters' names, in the order `function` takes them;
    - `function`: the model (see the module's docstring for how it is called);
    - `dimensions`: how many coordinates it takes (1: curves, 2: maps, more);
    - `guess`: starting values from the data, called with the coordinates (as `function`) and then
      the values; returns a dict (name → value) or a sequence in the parameters' order. None: no
      guess (every parameter starts at 1, inside its bounds);
    - `bounds`: default bounds, name → (lowest, highest), None for open;
    - `units`: how each parameter's unit follows from the data's units (see `unit_of`);
    - `options`: what made it (a polynomial's degree, …), saved with a result to make it again;
    - `source`: the script's path for a user's model, None for a built-in one;
    - `settle`: what the model takes from the data it is fitted to or drawn on, or None: a
      function of the coordinates giving the model with it settled (a decay's x_start, the
      lowest x); `note` says what was taken, for the fit's notes;
    - `heights`, `places`, `widths`: its parameters that are a peak's height, its place on x and its
      width (one per peak, in the same order): what LBD draws over a map, and what tells a doubtful
      fit (`engine.doubts`);
    - `scales`: other parameters that must be clear of their error for the fit to mean anything (a decay's
      tau, an oscillation's frequency);
    - `tidy`: one way of writing parameters that can be written several ways (a 2-D Gaussian's
      angle and widths), or None: a function of (parameters, errors, held fixed, units) giving
      them tidied and notes.

    What a user's script may have besides (`scripts.py`; None or empty without it):

    - `is_complex`: the model gives complex numbers, and is fitted to complex values;
    - `titles`: what a parameter is called in the table, name → words;
    - `fit`: the script's own fit, used instead of least squares;
    - `derived`: numbers worked out from the parameters named in `derived_from`;
    - `check`: the script's own warnings and notes about a result;
    - `settings`: its settings, name → JSON Schema; `given`: their values now, and `at`, the curve's
      place on the other axes; `asks`: which of these each function takes, by the function's name.
    """
    name: str
    title: str
    parameters: Tuple[str, ...]
    function: Callable[..., Any]
    dimensions: int = 1
    guess: Optional[Callable[..., Any]] = None
    bounds: Mapping[str, Bounds] = field(default_factory=dict)
    units: Mapping[str, str] = field(default_factory=dict)
    options: Mapping[str, Any] = field(default_factory=dict)
    source: Optional[str] = None
    help: str = ""
    settle: Optional[Callable[[Sequence[np.ndarray]], "Model"]] = None
    note: str = ""
    tidy: Optional[Callable[..., Tuple[Dict[str, float], Dict[str, float], List[str]]]] = None
    heights: Tuple[str, ...] = ()
    places: Tuple[str, ...] = ()
    widths: Tuple[str, ...] = ()
    scales: Tuple[str, ...] = ()
    is_complex: bool = False
    titles: Mapping[str, str] = field(default_factory=dict)
    fit: Optional[Callable[..., Any]] = None
    derived: Optional[Callable[..., Any]] = None
    derived_from: Tuple[str, ...] = ()
    check: Optional[Callable[..., Any]] = None
    settings: Mapping[str, Any] = field(default_factory=dict)
    given: Mapping[str, Any] = field(default_factory=dict)
    asks: Mapping[str, Tuple[str, ...]] = field(default_factory=dict)

    def with_given(self, **given: Any) -> "Model":
        """The model with these settings (or `at`) for the functions that take them."""
        return dataclasses.replace(self, given={**self.given, **given})

    def use(self, what: str, function: Callable[..., Any], *args: Any, **more: Any) -> Any:
        """Call the script's `function` (named `what`) with the settings, `at` … it takes."""
        have = {**self.given, **more}
        return function(*args, **{n: have[n] for n in self.asks.get(what, ()) if n in have})

    def coords_as_given(self, coords: Sequence[np.ndarray]) -> Tuple[np.ndarray, ...]:
        """The coordinates as the functions take them: x; x, y; or one array of all of them."""
        return tuple(coords) if self.dimensions <= 2 else (np.stack([np.asarray(c) for c in coords]),)

    def coordinate_names(self) -> Tuple[str, ...]:
        """The words that stand for the coordinates in `units`: x; x, y; x1 … xN."""
        return coordinate_names(self.dimensions)

    def for_data(self, coords: Sequence[np.ndarray]) -> "Model":
        """The model with what it takes from these data settled (`settle`), else itself."""
        return self.settle(coords) if self.settle is not None else self

    def evaluate(self, coords: Sequence[np.ndarray], params: Sequence[float]) -> np.ndarray:
        """The model at `coords` (one array per coordinate, all the same shape) with `params`
        (what it takes from the data, from these coordinates when not settled yet)."""
        if self.settle is not None:
            return self.for_data(coords).evaluate(coords, params)
        return self.use("model", self.function, *self.coords_as_given(coords), *params)

    def start(self, coords: Sequence[np.ndarray], values: np.ndarray):
        """What `guess` gives for these data (None without a guess)."""
        if self.settle is not None:
            return self.for_data(coords).start(coords, values)
        if self.guess is None:
            return None
        return self.use("guess", self.guess, *self.coords_as_given(coords), values)


def coordinate_names(dimensions: int) -> Tuple[str, ...]:
    if dimensions == 1:
        return ("x",)
    if dimensions == 2:
        return ("x", "y")
    return tuple(f"x{i}" for i in range(1, dimensions + 1))


# ---- starting values ------------------------------------------------------------------------------

def _quiet_peaks(guess):
    """A guess without scipy's warnings about peaks of no height: a guess is a starting point, and whoever
    fits can do nothing about them."""
    @functools.wraps(guess)
    def quiet(x, y):
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", "some peaks have a (prominence|width) of 0", RuntimeWarning)
            return guess(x, y)
    return quiet


# ---- units --------------------------------------------------------------------------------------

def unit_of(rule: str, units: Mapping[str, str]) -> str:
    """A parameter's unit from a rule and the data's units.

    A rule is words joined by `*` and `/`, each word with an optional power `^k`: `x`, `y`,
    `x1` … (the coordinates' units), `value` (the values' unit) and `1` stand for those units; any
    other word is a unit written as it is (`rad`). Brackets group words: `/` divides by the next
    word or bracket only, and a bracket may have a power. Examples, with x in s, y in m and the
    values in V: `"value/x"` → `V/s`, `"1/x"` → `1/s`, `"value/x^2"` → `V/s^2`, `"rad"` → `rad`,
    `"value/(x*y)"` → `V/(s*m)`, `"(value/x)^2"` → `(V/s)^2`. A word whose unit is empty (a count,
    a number without a unit) drops out. Brackets that don't match raise ValueError."""
    tokens = list(_tokens(rule))
    top, bottom, at = _product(tokens, 0, units, rule)
    if at != len(tokens):
        raise ValueError(f"The unit rule {rule!r} has a ')' without its '('.")
    return _written(top, bottom)


def _written(top, bottom) -> str:
    if not top and not bottom:
        return ""
    above = "*".join(top) if top else "1"
    if not bottom:
        return above
    below = bottom[0] if len(bottom) == 1 else "(" + "*".join(bottom) + ")"
    return f"{above}/{below}"


def _product(tokens, at, units, rule):
    """Words and brackets joined by `*` and `/` from `tokens[at]` to a `)` or the end:
    (units above, units below, where it stopped)."""
    top, bottom = [], []
    side = top
    while at < len(tokens) and tokens[at] != ")":
        token = tokens[at]
        if token in ("*", "/"):
            side = top if token == "*" else bottom
            at += 1
            continue
        if token == "(":
            inner_top, inner_bottom, at = _product(tokens, at + 1, units, rule)
            if at >= len(tokens):
                raise ValueError(f"The unit rule {rule!r} has a '(' without its ')'.")
            at += 1                                          # past ")"
            power = tokens[at][1:] if at < len(tokens) and tokens[at].startswith("^") else ""
            at += 1 if power else 0
            if power and power != "1":                      # a bracket with a power: one unit
                inner = _written(inner_top, inner_bottom)
                if inner:
                    side.append(f"({inner})^{power}")
            else:                                            # merged, turned over below a `/`
                side += inner_top
                (bottom if side is top else top).extend(inner_bottom)
        else:
            word, _, power = token.partition("^")
            unit = units.get(word, word) if word != "1" else ""
            if unit:
                if power and power != "1":
                    unit = f"{_grouped(unit)}^{power}"
                side.append(unit)
            at += 1
        side = top
    return top, bottom, at


def _tokens(rule: str):
    """Words (with their power), `*`, `/`, brackets, and a bracket's power (`^2` after `)`)."""
    word = ""
    for ch in rule.replace(" ", ""):
        if ch in "*/()":
            if word:
                yield word
            yield ch
            word = ""
        else:
            word += ch
    if word:
        yield word


def _grouped(unit: str) -> str:
    """A unit made of several parts in brackets before a power (`(V/s)^2`)."""
    return f"({unit})" if any(c in unit for c in "*/^") else unit


# ---- helpers the guesses share ------------------------------------------------------------------

def _sorted(x, y):
    order = np.argsort(x, kind="stable")
    return np.asarray(x, float)[order], np.asarray(y, float)[order]


def _baseline(y) -> float:
    """The level around a peak: the median of the outer tenth of the points on each side."""
    n = max(1, len(y) // 10)
    return float(np.median(np.concatenate([y[:n], y[-n:]])))


def _peak_or_dip(y, level) -> float:
    """+1 when the data rise further above `level` than they fall below it, else -1."""
    return 1.0 if (np.max(y) - level) >= (level - np.min(y)) else -1.0


def _half_width(x, s, i) -> float:
    """The full width at half height of the peak at index `i` of `s` (already ≥ 0 around a
    level of 0), in x's units; the data's span / 10 when the peak has no clear half height."""
    try:
        w, _, left, right = peak_widths(s, [i], rel_height=0.5)
        index = np.arange(len(x), dtype=float)
        width = abs(float(np.interp(right[0], index, x) - np.interp(left[0], index, x)))
        if width > 0:
            return width
    except ValueError:
        pass
    return float(x[-1] - x[0]) / 10 or 1.0


# ---- curves -------------------------------------------------------------------------------------

def _line(x, slope, intercept):
    return slope * x + intercept


def _line_guess(x, y):
    slope, intercept = np.polyfit(x, y, 1)
    return [slope, intercept]


def polynomial(degree: int) -> Model:
    """c0 + c1·x + … + cN·x^N, for a degree of 2 to 5."""
    if not isinstance(degree, (int, np.integer)) or not 2 <= degree <= 5:
        raise ValueError(f"A polynomial's degree is 2 to 5, not {degree!r} (a line is the model 'line').")
    names = tuple(f"c{k}" for k in range(degree + 1))

    def function(x, *c):
        return np.polynomial.polynomial.polyval(x, c)

    def guess(x, y):
        return list(np.polyfit(x, y, degree)[::-1])

    units = {f"c{k}": "value" if k == 0 else ("value/x" if k == 1 else f"value/x^{k}") for k in range(degree + 1)}
    return Model("polynomial", f"Polynomial (degree {degree})", names, function, 1, guess,
                 units=units, options={"degree": int(degree)},
                 help=" + ".join(["c0", "c1·x"] + [f"c{k}·x^{k}" for k in range(2, degree + 1)]))


def lowest_x(coords: Sequence[Any]) -> float:
    """The lowest finite x of the coordinates (0 when there is none)."""
    x = np.asarray(coords[0], dtype=float)
    x = x[np.isfinite(x)]
    return float(x.min()) if x.size else 0.0


def _x_start(x_start: Optional[float]) -> Optional[float]:
    if x_start is None:
        return None
    if isinstance(x_start, bool) or not isinstance(x_start, (int, float, np.integer, np.floating)) \
            or not math.isfinite(x_start):
        raise ValueError(f"x_start is a finite number (where x is counted from) or None (the lowest x), not {x_start!r}.")
    return float(x_start)


def _counted_from(make: Callable[[float], Model], x_start: Optional[float]) -> Model:
    """A model counted from x_start; with None, settled from the data as their lowest x."""
    if x_start is not None:
        return make(x_start)

    def settle(coords):
        x0 = lowest_x(coords)
        return dataclasses.replace(make(x0), note=f"x is counted from x_start = {x0:.6g}, the lowest x fitted.")
    return dataclasses.replace(make(0.0), options={"x_start": None}, settle=settle)


def exponential_decay(x_start: Optional[float] = None) -> Model:
    """amplitude·exp(−(x − x_start)/tau) + offset. Counted from `x_start`, so amplitude is the
    height above the offset there, and a decay far from x = 0 is fitted as well as one near it
    (written from x = 0, the amplitude there could be astronomically large and its errors
    meaningless). None: the lowest x of the data it is fitted to or drawn on (kept in the
    result's settings, `options`)."""
    def make(x0: float) -> Model:
        def function(x, amplitude, tau, offset):
            return amplitude * np.exp(-(x - x0) / tau) + offset

        def guess(x, y):
            x, y = _sorted(x, y)
            n = max(1, len(y) // 10)
            offset = float(np.median(y[-n:]))
            span = float(x[-1] - x[0]) or 1.0
            d = y - offset
            sign = 1.0 if np.median(d[:n]) >= 0 else -1.0
            keep = sign * d > 0.1 * np.max(sign * d)
            tau = span / 3
            if keep.sum() >= 2:
                slope = np.polyfit(x[keep], np.log(sign * d[keep]), 1)[0]
                if slope < 0:
                    tau = -1.0 / slope
            # the height at the first tenth's middle, taken back to x_start
            first = float(np.median(d[:n])) * float(np.exp(np.clip((np.median(x[:n]) - x0) / tau, -700, 700)))
            return {"amplitude": first, "tau": tau, "offset": offset}

        return Model("exponential_decay", "Exponential decay", ("amplitude", "tau", "offset"), function, 1, guess,
                     bounds={"tau": (0.0, None)}, units={"amplitude": "value", "tau": "x", "offset": "value"},
                     options={"x_start": x0}, help="amplitude·exp(−(x − x_start)/tau) + offset")
    return _counted_from(make, _x_start(x_start))


def _gaussian(x, amplitude, centre, sigma, offset):
    return amplitude * np.exp(-0.5 * ((x - centre) / sigma) ** 2) + offset


def _lorentzian(x, amplitude, centre, fwhm, offset):
    half = fwhm / 2
    return amplitude * half ** 2 / ((x - centre) ** 2 + half ** 2) + offset


FWHM_PER_SIGMA = 2 * np.sqrt(2 * np.log(2))


def _one_peak_guess(x, y):
    """(amplitude, centre, full width at half height, offset) of the data's largest peak or dip."""
    x, y = _sorted(x, y)
    offset = _baseline(y)
    sign = _peak_or_dip(y, offset)
    s = sign * (y - offset)
    i = int(np.argmax(s))
    return sign * float(s[i]), float(x[i]), _half_width(x, np.clip(s, 0, None), i), offset


@_quiet_peaks
def _gaussian_guess(x, y):
    amplitude, centre, width, offset = _one_peak_guess(x, y)
    return [amplitude, centre, width / FWHM_PER_SIGMA, offset]


@_quiet_peaks
def _lorentzian_guess(x, y):
    amplitude, centre, width, offset = _one_peak_guess(x, y)
    return [amplitude, centre, width, offset]


def damped_sine(x_start: Optional[float] = None) -> Model:
    """amplitude·exp(−(x − x_start)/tau)·sin(2π·frequency·(x − x_start) + phase) + offset, counted
    from `x_start` as `exponential_decay` (amplitude and phase are those at x_start)."""
    def make(x0: float) -> Model:
        def function(x, amplitude, frequency, phase, tau, offset):
            return amplitude * np.exp(-(x - x0) / tau) * np.sin(2 * np.pi * frequency * (x - x0) + phase) + offset

        def guess(x, y):
            return _damped_sine_guess(x, y, x0)

        return Model("damped_sine", "Damped sine", ("amplitude", "frequency", "phase", "tau", "offset"), function, 1,
                     guess, bounds={"amplitude": (0.0, None), "frequency": (0.0, None), "tau": (0.0, None)},
                     units={"amplitude": "value", "frequency": "1/x", "phase": "rad", "tau": "x", "offset": "value"},
                     options={"x_start": x0},
                     help="amplitude·exp(−(x − x_start)/tau)·sin(2π·frequency·(x − x_start) + phase) + offset",
                     heights=("amplitude",), scales=("frequency", "tau"))
    return _counted_from(make, _x_start(x_start))


def _damped_sine_guess(x, y, x0):
    """The frequency from the strongest line of the spectrum (on an even grid), refined by trying
    frequencies near it; then amplitude and phase from a linear fit of sin and cos at that
    frequency; the decay time from how the oscillation's size falls between the two halves."""
    x, y = _sorted(x, y)
    offset = float(np.mean(y))
    span = float(x[-1] - x[0]) or 1.0
    grid = np.linspace(x[0], x[-1], len(x))
    even = np.interp(grid, x, y - offset)
    spectrum = np.abs(np.fft.rfft(even))
    freqs = np.fft.rfftfreq(len(grid), grid[1] - grid[0] if len(grid) > 1 else 1.0)
    k = int(np.argmax(spectrum[1:]) + 1) if len(spectrum) > 1 else 0
    f0 = float(freqs[k]) if k else 1.0 / span
    step = 1.0 / span

    def linear(f, xs, ys):
        a = np.column_stack([np.sin(2 * np.pi * f * xs), np.cos(2 * np.pi * f * xs)])
        coef, res, *_ = np.linalg.lstsq(a, ys, rcond=None)
        r = float(res[0]) if len(res) else float(np.sum((a @ coef - ys) ** 2))
        return coef, r

    tries = np.linspace(max(f0 - step, step / 10), f0 + step, 41)
    f0 = float(min(tries, key=lambda f: linear(f, x, y - offset)[1]))
    half = len(x) // 2
    (s1, c1), _ = linear(f0, x[:half], y[:half] - offset)
    (s2, c2), _ = linear(f0, x[half:], y[half:] - offset)
    a1, a2 = np.hypot(s1, c1), np.hypot(s2, c2)
    middle = (x[half - 1] + x[half]) / 2 if half else x[0]
    dt = float(np.mean(x[half:]) - np.mean(x[:half])) or span / 2
    tau = dt / np.log(a1 / a2) if a2 > 0 and a1 > a2 else 10 * span
    (s, c), _ = linear(f0, x - middle, y - offset)
    # the oscillation's size and phase at x_start, from those in the middle and the decay
    amplitude = float(np.hypot(s, c) * np.exp(np.clip((middle - x0) / tau, -700, 700)))
    phase = float(np.arctan2(c, s) - 2 * np.pi * f0 * (middle - x0))
    phase = float((phase + np.pi) % (2 * np.pi) - np.pi)
    return [amplitude, f0, phase, float(tau), offset]


def _peaks_guess(shape: str, count: int):
    """Starting values of a sum of `count` peaks: the most prominent peaks (or dips) the data have;
    when fewer are found, the rest spread evenly over the data with half the largest height."""
    @_quiet_peaks
    def guess(x, y):
        x, y = _sorted(x, y)
        offset = _baseline(y)
        sign = _peak_or_dip(y, offset)
        s = np.clip(sign * (y - offset), 0, None)
        found, props = find_peaks(s, prominence=0.05 * (float(s.max()) or 1.0))
        found = found[np.argsort(-props["prominences"], kind="stable")][:count]
        out = []
        for i in sorted(found, key=lambda i: x[i]):
            width = _half_width(x, s, i)
            out += [sign * float(s[i]), float(x[i]), width / FWHM_PER_SIGMA if shape == "gaussian" else width]
        missing = count - len(found)
        if missing:
            width = float(x[-1] - x[0]) / (2 * count) or 1.0
            for c in np.linspace(x[0], x[-1], missing + 2)[1:-1]:
                out += [sign * float(s.max()) / 2, float(c), width / FWHM_PER_SIGMA if shape == "gaussian" else width]
        return out + [offset]
    return guess


def peak_sum(shape: str, count: int) -> Model:
    """A sum of `count` Gaussians or Lorentzians on one offset: parameters amplitude_1, centre_1,
    sigma_1 (or fwhm_1), amplitude_2, …, offset."""
    if shape not in ("gaussian", "lorentzian"):
        raise ValueError(f"A sum of peaks is of 'gaussian' or 'lorentzian' peaks, not {shape!r}.")
    if not isinstance(count, (int, np.integer)) or not 1 <= count <= 20:
        raise ValueError(f"A sum of peaks has 1 to 20 peaks, not {count!r}.")
    width = "sigma" if shape == "gaussian" else "fwhm"
    one = _gaussian if shape == "gaussian" else _lorentzian
    names = tuple(f"{p}_{k}" for k in range(1, count + 1) for p in ("amplitude", "centre", width)) + ("offset",)

    def function(x, *p):
        total = np.zeros(np.shape(x)) + p[-1]
        for k in range(count):
            total = total + one(x, p[3 * k], p[3 * k + 1], p[3 * k + 2], 0.0)
        return total

    units = {"offset": "value"}
    bounds = {}
    for k in range(1, count + 1):
        units.update({f"amplitude_{k}": "value", f"centre_{k}": "x", f"{width}_{k}": "x"})
        bounds[f"{width}_{k}"] = (0.0, None)
    return Model(f"{shape}_sum", f"Sum of {count} {shape.capitalize()}s", names, function, 1,
                 _peaks_guess(shape, count), bounds=bounds, units=units,
                 options={"count": int(count)},
                 help=f"{count} {shape} peaks on one offset",
                 heights=tuple(f"amplitude_{k}" for k in range(1, count + 1)),
                 places=tuple(f"centre_{k}" for k in range(1, count + 1)),
                 widths=tuple(f"{width}_{k}" for k in range(1, count + 1)))


# ---- maps ---------------------------------------------------------------------------------------

def _gaussian_2d(x, y, amplitude, x0, y0, sigma_x, sigma_y, angle, offset):
    """A 2-D Gaussian whose axes (widths sigma_x and sigma_y) are turned by `angle` (radians,
    counter-clockwise from the x axis)."""
    c, s = np.cos(angle), np.sin(angle)
    u = (x - x0) * c + (y - y0) * s
    v = -(x - x0) * s + (y - y0) * c
    return amplitude * np.exp(-0.5 * ((u / sigma_x) ** 2 + (v / sigma_y) ** 2)) + offset


def _gaussian_2d_guess(x, y, z):
    """From the image's moments (an image-processing way): the background is the median of the
    image's edge (its outer tenth), the centre the weighted mean of the points standing out of it,
    the widths and the angle from their second moments."""
    x, y, z = (np.asarray(a, float).ravel() for a in (x, y, z))

    def outer(c):
        lo, hi = np.min(c), np.max(c)
        return (c <= lo + 0.1 * (hi - lo)) | (c >= hi - 0.1 * (hi - lo))

    edge = outer(x) | outer(y)
    offset = float(np.median(z[edge])) if edge.any() else float(np.median(z))
    sign = _peak_or_dip(z, offset)
    w = np.clip(sign * (z - offset), 0, None)
    w = np.where(w > 0.2 * w.max(), w, 0.0) if w.max() > 0 else np.ones_like(z)
    total = w.sum()
    x0, y0 = float((w * x).sum() / total), float((w * y).sum() / total)
    sxx = float((w * (x - x0) ** 2).sum() / total)
    syy = float((w * (y - y0) ** 2).sum() / total)
    sxy = float((w * (x - x0) * (y - y0)).sum() / total)
    angle = 0.5 * float(np.arctan2(2 * sxy, sxx - syy))
    c, s = np.cos(angle), np.sin(angle)
    su = c * c * sxx + 2 * c * s * sxy + s * s * syy
    sv = s * s * sxx - 2 * c * s * sxy + c * c * syy
    # points above a fifth of the height: their spread is smaller than the Gaussian's
    scale = 1.2
    span_x, span_y = float(np.ptp(x)) or 1.0, float(np.ptp(y)) or 1.0
    sigma_u = scale * np.sqrt(su) if su > 0 else span_x / 10
    sigma_v = scale * np.sqrt(sv) if sv > 0 else span_y / 10
    amplitude = sign * float(np.max(sign * (z - offset)))
    return [amplitude, x0, y0, float(sigma_u), float(sigma_v), angle, offset]


def _gaussian_2d_tidy(params, errors, fixed, units):
    """One way of writing the same spot: sigma_x ≥ sigma_y (sigma_x the width along the direction
    at `angle`) and angle in [0, π). The widths are swapped (and the angle turned by π/2) only when
    x and y have the same unit (else each width keeps its axis's unit), and nothing is changed when
    the angle or a width is held fixed. A spot whose widths are equal within their errors is
    round: its angle then means little, said in a note."""
    p, e, notes = dict(params), dict(errors), []
    if {"angle", "sigma_x", "sigma_y"} & set(fixed):
        return p, e, notes
    if p["sigma_x"] < p["sigma_y"] and units.get("x", "") == units.get("y", ""):
        p["sigma_x"], p["sigma_y"] = p["sigma_y"], p["sigma_x"]
        e["sigma_x"], e["sigma_y"] = e["sigma_y"], e["sigma_x"]
        p["angle"] += np.pi / 2
    p["angle"] = float(p["angle"] % np.pi)
    spread = e["sigma_x"] + e["sigma_y"] if np.isfinite(e["sigma_x"] + e["sigma_y"]) else 0.0
    if abs(p["sigma_x"] - p["sigma_y"]) <= max(spread, 1e-3 * max(abs(p["sigma_x"]), abs(p["sigma_y"]))):
        notes.append("sigma_x and sigma_y are equal within their errors: the spot is round, so its angle means little.")
    return p, e, notes


def _plane(x, y, slope_x, slope_y, offset):
    return slope_x * x + slope_y * y + offset


def _plane_guess(x, y, z):
    x, y, z = (np.asarray(a, float).ravel() for a in (x, y, z))
    a = np.column_stack([x, y, np.ones_like(x)])
    return list(np.linalg.lstsq(a, z, rcond=None)[0])


# ---- the list -----------------------------------------------------------------------------------

def _fixed_models() -> Dict[str, Model]:
    peak_units = {"amplitude": "value", "centre": "x", "offset": "value"}
    return {m.name: m for m in [
        Model("line", "Line", ("slope", "intercept"), _line, 1, _line_guess,
              units={"slope": "value/x", "intercept": "value"}, help="slope·x + intercept"),
        Model("gaussian", "Gaussian", ("amplitude", "centre", "sigma", "offset"), _gaussian, 1,
              _gaussian_guess, bounds={"sigma": (0.0, None)}, units={**peak_units, "sigma": "x"},
              help="amplitude·exp(−(x − centre)²/(2·sigma²)) + offset", heights=("amplitude",), places=("centre",),
              widths=("sigma",)),
        Model("lorentzian", "Lorentzian", ("amplitude", "centre", "fwhm", "offset"), _lorentzian, 1,
              _lorentzian_guess, bounds={"fwhm": (0.0, None)}, units={**peak_units, "fwhm": "x"},
              help="amplitude·(fwhm/2)²/((x − centre)² + (fwhm/2)²) + offset", heights=("amplitude",),
              places=("centre",), widths=("fwhm",)),
        Model("gaussian_2d", "2-D Gaussian (with rotation)",
              ("amplitude", "x0", "y0", "sigma_x", "sigma_y", "angle", "offset"), _gaussian_2d, 2,
              _gaussian_2d_guess, bounds={"sigma_x": (0.0, None), "sigma_y": (0.0, None)},
              units={"amplitude": "value", "x0": "x", "y0": "y", "sigma_x": "x", "sigma_y": "y",
                     "angle": "rad", "offset": "value"},
              help="a 2-D Gaussian whose axes are turned by angle, on an offset", tidy=_gaussian_2d_tidy,
              heights=("amplitude",), scales=("sigma_x", "sigma_y")),
        Model("plane", "Plane (background)", ("slope_x", "slope_y", "offset"), _plane, 2, _plane_guess,
              units={"slope_x": "value/x", "slope_y": "value/y", "offset": "value"},
              help="slope_x·x + slope_y·y + offset"),
    ]}


#: The built-in models' names, with the options a name takes (`model(name, **options)`).
MODELS: Dict[str, Dict[str, Any]] = {
    "line": {}, "polynomial": {"degree": 2}, "exponential_decay": {"x_start": None}, "gaussian": {},
    "lorentzian": {}, "damped_sine": {"x_start": None}, "gaussian_sum": {"count": 2}, "lorentzian_sum": {"count": 2},
    "gaussian_2d": {}, "plane": {},
}


def model(name: str, **options) -> Model:
    """A built-in model by its name (`MODELS`), with its options: `polynomial` takes `degree`
    (2–5), `gaussian_sum` and `lorentzian_sum` take `count` (how many peaks),
    `exponential_decay` and `damped_sine` take `x_start` (where x is counted from; None, the
    default: the lowest x of the data); the others none."""
    if name not in MODELS:
        raise ValueError(f"There is no built-in model {name!r}; the built-in models are: {', '.join(MODELS)}.")
    unknown = set(options) - set(MODELS[name])
    if unknown:
        allowed = ", ".join(MODELS[name]) or "none"
        raise ValueError(f"The model {name!r} has no option {', '.join(sorted(unknown))} (its options: {allowed}).")
    chosen = {**MODELS[name], **options}
    if name == "polynomial":
        return polynomial(chosen["degree"])
    if name in ("gaussian_sum", "lorentzian_sum"):
        return peak_sum(name.split("_")[0], chosen["count"])
    if name == "exponential_decay":
        return exponential_decay(chosen["x_start"])
    if name == "damped_sine":
        return damped_sine(chosen["x_start"])
    return _fixed_models()[name]
