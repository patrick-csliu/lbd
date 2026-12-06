"""lbd-fit on figures: a drawing addition, a model curve drawn from parameters the user gives (it
fits nothing: a fit is made in Explore). LBD imports this module only where a figure is drawn (its
plugin drawing worker, or a script after `lbd.plugins.use("lbd-fit")`)."""

import numpy as np

from lbd.plugins import PluginError

from .engine import FitError, curve
from . import models


def parameters_of(text: str, names) -> dict:
    """`"slope = 2, intercept = 0.5"` as {name: number}, each of the model's `names` given once."""
    given = {}
    for part in filter(None, (p.strip() for p in text.split(","))):
        name, sep, number = (s.strip() for s in part.partition("="))
        if not sep or not name:
            raise PluginError(f"write the parameters as name = value, separated by commas; {part!r} isn't")
        if name not in names:
            raise PluginError(f"this model has no parameter {name!r}; its parameters are {', '.join(names)}")
        if name in given:
            raise PluginError(f"{name} is given twice")
        try:
            given[name] = float(number)
        except ValueError:
            raise PluginError(f"{name} = {number!r} isn't a number") from None
    missing = [n for n in names if n not in given]
    if missing:
        raise PluginError(f"give {', '.join(missing)} too (this model's parameters: {', '.join(names)})")
    return given


# --8<-- [start:model_curve]
def model_curve(ax, data, *, model="line", parameters="slope = 1, intercept = 0", points=500, label="Model"):
    """A drawing addition: the built-in model `model` with `parameters` ("name = value, …", in the
    file's stored units), drawn across the first value's x with `points` points."""
    m = models.model(model)
    params = parameters_of(parameters, m.parameters)
    x = np.asarray(data.first.x, dtype=float)
    x = x[np.isfinite(x)]
    if x.size == 0:
        raise PluginError("the figure's x has no numbers to draw the model across")
    xs = np.linspace(x.min(), x.max(), int(points))
    try:
        ys = curve(m, params, xs)
    except FitError as e:
        raise PluginError(str(e)) from None
    ax.plot(xs, ys, linestyle="--", label=label or None, gid="lbd-fit-model-curve")
# --8<-- [end:model_curve]
