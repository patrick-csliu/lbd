"""Finding peaks in one trace, without fitting: shared by the analysis (Explore) and the file actions.

A peak is found by `scipy.signal.find_peaks` and described from the data alone:

- **position**: the middle of the peak at half its height (between the two points where the
  width is measured): for a symmetric peak its top, and less affected by noise than the highest
  point;
- **height**: the value at the highest point;
- **width**: the peak's width at half its height above the level around it (half its
  *prominence*, `scipy.signal.peak_widths` with `rel_height=0.5`), in the units of x.

Dips (`look_for="dips"`) are peaks of the negated trace; their height is still the value there.
"""

from dataclasses import dataclass
from typing import List, Optional

import numpy as np


@dataclass(frozen=True)
class Peak:
    position: float          # in x's unit
    height: float            # in the value's unit
    width: float             # in x's unit
    prominence: float        # how far it stands out of the level around it (value's unit)
    left: float              # x where the width is measured, left and right
    right: float
    level: float             # the value where the width is measured


def find(x, y, *, prominence: float = 0.1, look_for: str = "peaks", count: Optional[int] = None) -> List[Peak]:
    """The peaks of one trace `y` over `x`, the most prominent first (at most `count`).

    `prominence`: the smallest prominence a peak needs, as a fraction of the trace's span
    (largest − smallest value). Missing values (NaN) are bridged by a straight line before the
    search; a trace with fewer than 3 values, or with one value everywhere, has no peaks."""
    from scipy.signal import find_peaks, peak_widths

    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    sign = -1.0 if look_for == "dips" else 1.0
    ok = np.isfinite(y) & np.isfinite(x)
    if ok.sum() < 3:
        return []
    index = np.arange(len(y), dtype=float)
    s = sign * np.interp(index, index[ok], y[ok])            # missing values bridged
    span = float(s.max() - s.min())
    if span == 0:
        return []
    found, props = find_peaks(s, prominence=prominence * span)
    order = np.argsort(-props["prominences"], kind="stable")[:count]
    found = found[order]
    if len(found) == 0:
        return []
    widths, levels, left_ips, right_ips = peak_widths(s, found, rel_height=0.5)
    out = []
    for k, i in enumerate(found):
        left, right = float(np.interp(left_ips[k], index, x)), float(np.interp(right_ips[k], index, x))
        out.append(Peak(position=(left + right) / 2,
                        height=float(y[i]) if np.isfinite(y[i]) else sign * float(s[i]),
                        width=abs(right - left),
                        prominence=float(props["prominences"][order[k]]),
                        left=left, right=right,
                        level=sign * float(levels[k])))
    return out


def noise_level(y) -> float:
    """A trace's noise, from the differences of neighbouring points (robust: their median), as one
    standard deviation of a point. Zero for a smooth trace."""
    d = np.diff(np.asarray(y, dtype=float))
    d = d[np.isfinite(d)]
    if len(d) == 0:
        return 0.0
    return float(np.median(np.abs(d - np.median(d))) / 0.6745 / np.sqrt(2))


def spread(x, y, peaks: List[Peak], rng, *, resamples: int, prominence: float, look_for: str, check=None):
    """How much each peak's position, height and width would vary with other noise of the same
    size: the trace is searched again `resamples` times with random noise added (from `rng`, so a
    seed gives the same numbers), and each found peak is matched to the nearest one of the first
    search (within its width). Returns one (position, height, width) error per peak, each None
    when fewer than two searches found it. `check()` is called before each search (for Stop)."""
    if resamples < 2 or not peaks:
        return [(None, None, None) for _ in peaks]
    y = np.asarray(y, dtype=float)
    sigma = noise_level(y)
    found = [[] for _ in peaks]
    for _ in range(resamples):
        if check is not None:
            check()
        again = find(x, y + sigma * rng.standard_normal(y.shape), prominence=prominence, look_for=look_for)
        for k, p in enumerate(peaks):
            near = [q for q in again if abs(q.position - p.position) <= max(p.width, 1e-300)]
            if near:
                q = min(near, key=lambda q: abs(q.position - p.position))
                found[k].append((q.position, q.height, q.width))
    out = []
    for rows in found:
        if len(rows) < 2:
            out.append((None, None, None))
        else:
            out.append(tuple(float(v) for v in np.std(np.array(rows), axis=0, ddof=1)))
    return out
