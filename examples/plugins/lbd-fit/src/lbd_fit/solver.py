"""Least squares whose answer doesn't depend on the units: scipy's `least_squares` (`trf`) on numbers of
about 1.

A parameter may be 5e9 (a frequency in Hz) beside one of 0.3, or 2e-9 (a time in s): scipy's steps and its
tests for "close enough" are made for numbers of about 1, so it would stop too early beside the first and
step far too widely on the second. So each parameter is written as `start + scale · u`, where `scale` is the
change that alters the model about as much as the data vary, and the residuals are divided by that too.
"""

import math
from typing import Callable, Optional, Sequence, Tuple

import numpy as np
from scipy.optimize import least_squares

EPS = np.finfo(float).eps
STEPS = (1e-7, 1e-4)        # of a parameter's scale: the step its derivative is worked out with, at least and at most
ROUNDS = 4                  # starts again from where it ended, while the scales there are others
SAME_SCALE = 100.0          # … by more than this factor
FLAT = 1e-9                 # relative to the largest: a direction in which the data say nothing


def least(residuals: Callable[[np.ndarray], np.ndarray], start: Sequence[float], low: Sequence[float],
          high: Sequence[float], size: float, level: float = 0.0) -> Tuple[np.ndarray, Optional[np.ndarray]]:
    """The parameters with the least Σ residuals², from `start` (inside `low` … `high`), and their covariance for
    residuals of size 1 (None: the data don't settle every parameter). `size`: how much the data vary;
    `level`: how large they are (their last digits limit what a small step shows). Raises RuntimeError when it doesn't settle."""
    p, low, high = (np.asarray(a, dtype=float) for a in (start, low, high))
    size = size if math.isfinite(size) and size > 0 else 1.0
    digits = EPS * max(level / size, 1.0)
    step = float(np.clip(math.sqrt(digits), *STEPS))

    def r(q):
        return residuals(q) / size

    scale = _scales(r, p, low, high)
    for _ in range(ROUNDS):
        centre, s = p, scale

        def at(u, centre=centre, s=s):
            return np.clip(centre + s * u, low, high)

        found = least_squares(lambda u: r(at(u)), np.zeros(p.size), jac=lambda u: _derivatives(r, at(u), s * step, low, high) * s,
                              bounds=((low - centre) / s, (high - centre) / s), method="trf", x_scale="jac")
        if found.status <= 0:
            raise RuntimeError(found.message)
        p = at(found.x)
        scale = _scales(r, p, low, high)
        if np.all((scale < s * SAME_SCALE) & (scale > s / SAME_SCALE)):
            break
    return p, _covariance(_derivatives(r, p, scale * step, low, high) * scale, scale, size, max(FLAT, 10 * digits / step))


def _step(p: float, h: float, low: float, high: float) -> float:
    """A step of about `h` from `p` that stays inside the limits, as the numbers can hold it."""
    h = max(h, 1e-13 * abs(p))
    if p + h > high:
        h = -h if p - h >= low else (high - p if high - p >= p - low else low - p)
    return (p + h) - p


def _scales(r, p: np.ndarray, low: np.ndarray, high: np.ndarray) -> np.ndarray:
    """For each parameter, the change that alters the residuals by about 1 (by about the data's size)."""
    first = r(p)
    out = np.empty(p.size)
    for j in range(p.size):
        # A value that is zero but for rounding (an angle of 4e-16) says nothing about the parameter's size:
        # when steps of its own size do nothing, it is looked at as a zero is, from steps of about 1.
        found = _scale(r, first, p, j, abs(p[j]) or 1.0, low, high)
        if found is None and 0 < abs(p[j]) < 1:
            found = _scale(r, first, p, j, 1.0, low, high)
        out[j] = found or abs(p[j]) or 1.0
    return out


def _scale(r, first: np.ndarray, p: np.ndarray, j: int, about: float, low: np.ndarray, high: np.ndarray) -> Optional[float]:
    """The scale of parameter `j`, looked for from steps of `about`'s size; None when no step changes anything."""
    h, best = 1e-6 * about, None
    for _ in range(60):
        q = p.copy()
        step = _step(p[j], h, low[j], high[j])
        q[j] += step
        d = float(np.linalg.norm(r(q) - first)) if step else 0.0
        if not math.isfinite(d):
            h /= 100
            continue
        if d > 1e-3:                                       # too wide to say how it changes here
            best, h = abs(step) / d, h * 1e-5 / d
            continue
        if d > 1e-9:
            return abs(step) / d
        if best is not None or h > 1e6 * about:
            break                                          # nothing between too small and too wide, or it does nothing
        h *= 1000
    return best


def _derivatives(r, p: np.ndarray, steps: np.ndarray, low: np.ndarray, high: np.ndarray) -> np.ndarray:
    """∂residuals/∂parameter, a column each, from a step of `steps` in each."""
    first = r(p)
    out = np.empty((first.size, p.size))
    for j in range(p.size):
        step = _step(p[j], steps[j], low[j], high[j])
        for h in (step, -step, step / 1000):               # the other way where the model gives no number
            q = p.copy()
            q[j] += h
            h = q[j] - p[j]
            if h and low[j] <= q[j] <= high[j]:
                out[:, j] = (r(q) - first) / h
                if np.isfinite(out[:, j]).all():
                    break
        else:
            out[:, j] = 0.0
    return out


def _covariance(jacobian: np.ndarray, scale: np.ndarray, size: float, flat: float) -> Optional[np.ndarray]:
    """The covariance from the derivatives by `u`, or None when the data don't settle a direction
    (its part is below `flat` of the largest)."""
    length = np.linalg.norm(jacobian, axis=0)
    if not np.isfinite(length).all() or (length == 0).any():
        return None
    _, sv, vt = np.linalg.svd(jacobian / length, full_matrices=False)
    if sv.size < scale.size or sv[-1] <= flat * sv[0]:
        return None
    unit = scale / length / size
    return (vt.T / sv ** 2) @ vt * np.outer(unit, unit)
