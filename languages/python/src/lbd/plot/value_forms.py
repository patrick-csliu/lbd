"""Value forms: what a complex value is shown as (the Complex values list; the view's `complex`).

One `ValueForm` each, in a registry, LBD's own registered here; one registered later (e.g. by a
plugin) is listed and drawn like these. A form turns the stored numbers into the numbers drawn,
with their label and unit (`apply`); real numbers are drawn as they are, whatever the form.

The view keeps the form's name, never the numbers it gives: a calculation on what is shown (an
analysis) gets the stored numbers and the form shown (`spec["complex"]`), and can make the same
numbers with `apply`. A view naming a form that isn't registered (its plugin is missing) is drawn
with the magnitude, said once by the drawing (lbd.plot.render).
"""

from dataclasses import dataclass
from typing import Callable, Dict, Optional, Sequence, Tuple

import numpy as np


@dataclass(frozen=True)
class ValueForm:
    """A form of a complex value.

    `numbers(z, axis)`: the numbers drawn for complex numbers `z`; `axis` is the direction of the
    plot's horizontal axis (the traces). `label(text)`: the drawn quantity's label from the value's
    (`|S21|`); `unit(unit)`: its unit from the value's. `along`: the numbers of a point depend on
    the whole trace along `axis` (an unwrapped phase), so it is worked out on whole traces only.
    `kinds`: the plot types it is offered for (None: every type that has the Complex values list),
    `only`: the words for those (in the message when it is asked for elsewhere).
    """

    name: str
    title: str
    numbers: Callable[[np.ndarray, int], np.ndarray]
    label: Callable[[str], str]
    unit: Callable[[str], str] = lambda unit: unit
    along: bool = False
    kinds: Optional[Tuple[str, ...]] = None
    only: str = ""


FORMS: Dict[str, ValueForm] = {}


def register(form: ValueForm) -> None:
    """Add a value form (a name can be registered once)."""
    if form.name in FORMS:
        raise ValueError(f"the value form {form.name!r} is registered twice")
    FORMS[form.name] = form


def apply(z: np.ndarray, label: str, unit: str, name: str, axis: int = 0) -> Tuple[np.ndarray, str, str]:
    """What form `name` (registered) shows of complex numbers `z`: (numbers, label, unit)."""
    form = FORMS[name]
    return form.numbers(z, axis), form.label(label), form.unit(unit)


TURNS = {"phase_unwrap": 2 * np.pi, "phase_deg_unwrap": 360.0}


def curves(z: np.ndarray, name: str, x: np.ndarray, data_x: np.ndarray, data: Sequence[np.ndarray]) -> np.ndarray:
    """Complex curves `z` (a line each, over `x`), worked out from something else than the data (a model), as form
    `name` shows them. An unwrapped phase is known but for whole turns: each curve gets its data's (`data`, the numbers
    shown, a line per curve over `data_x`)."""
    y = np.asarray(apply(z, "", "", name, 1)[0], dtype=float)
    for k, row in enumerate(data if name in TURNS else []):
        off = np.asarray(row, dtype=float) - np.interp(data_x, x, y[k], left=np.nan, right=np.nan)
        if np.isfinite(off).any():
            y[k] += TURNS[name] * np.round(np.nanmedian(off) / TURNS[name])
    return y


def listed() -> list:
    """The forms for the page: name, title and the plot types each is offered for (None: all)."""
    return [{"name": f.name, "title": f.title, "kinds": list(f.kinds) if f.kinds is not None else None}
            for f in FORMS.values()]


def _unwrap(phase: np.ndarray, axis: int) -> np.ndarray:
    """np.unwrap along `axis`, skipping missing points (np.unwrap would make everything after a
    NaN missing too). One number has nothing to unwrap (plan 23, F-214)."""
    if np.ndim(phase) == 0:
        return np.array(phase, dtype=float)
    p = np.moveaxis(np.array(phase, dtype=float), axis, -1)
    flat = p.reshape(-1, p.shape[-1]) if p.ndim else p.reshape(1, 1)
    for row in flat:
        ok = np.isfinite(row)
        if ok.sum() > 1:
            row[ok] = np.unwrap(row[ok])
    return np.moveaxis(flat.reshape(p.shape), -1, axis)


def _db(z: np.ndarray, axis: int) -> np.ndarray:
    with np.errstate(divide="ignore"):
        return 20 * np.log10(np.abs(z))


def _magnitude(text: str) -> str:
    return f"|{text}|"


def _phase(text: str) -> str:
    return f"arg {text}"


# LBD's own, in the order of the list
for _form in (
    ValueForm("abs", "Magnitude", lambda z, axis: np.abs(z), _magnitude),
    ValueForm("db", "Magnitude (dB)", _db, _magnitude, lambda unit: "dB"),
    ValueForm("phase", "Phase (rad)", lambda z, axis: np.angle(z), _phase, lambda unit: "rad"),
    ValueForm("phase_deg", "Phase (°)", lambda z, axis: np.degrees(np.angle(z)), _phase, lambda unit: "°"),
    ValueForm("phase_unwrap", "Phase, unwrapped (rad)", lambda z, axis: _unwrap(np.angle(z), axis), _phase,
              lambda unit: "rad", along=True),
    ValueForm("phase_deg_unwrap", "Phase, unwrapped (°)", lambda z, axis: np.degrees(_unwrap(np.angle(z), axis)),
              _phase, lambda unit: "°", along=True),
    ValueForm("real", "Real part", lambda z, axis: z.real, lambda text: f"Re {text}"),
    ValueForm("imag", "Imaginary part", lambda z, axis: z.imag, lambda text: f"Im {text}"),
    # the I/Q plane: scatter draws the real part against the imaginary part; its numbers, where
    # one number is asked for, are the magnitude
    ValueForm("iq", "I/Q plane (real vs imaginary)", lambda z, axis: np.abs(z), _magnitude,
              kinds=("scatter",), only="the I/Q plane"),
):
    register(_form)
