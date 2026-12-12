"""lbd-fit on figures, two drawing additions: the fit saved in the file, drawn over the data from its
parameters, and a model curve drawn from parameters the user gives (nothing is fitted here: a fit is
made in Explore). LBD imports this module only where a figure is drawn (its
plugin drawing worker, or a script after `lbd.plugins.use("lbd-fit")`)."""

import warnings

import numpy as np

from lbd.plugins import PluginError, PluginWarning

from . import forms, models
from .engine import FitError, curve


def parameters_of(text: str, names) -> dict:
    """`"slope = 2, intercept = 0.5"` as {name: number}, every one of the model's `names` given."""
    given = forms.numbers(text, names, "Parameters")
    missing = [n for n in names if n not in given]
    if missing:
        raise PluginError(f"Parameters: give {', '.join(missing)} too (this model's parameters: {', '.join(names)})")
    return given


# --8<-- [start:model_curve]
def model_curve(ax, data, *, model="line", parameters="slope = 1, intercept = 0", points=500, label="Model"):
    """A drawing addition: the built-in model `model` with `parameters` ("name = value, …", in the
    file's stored units), drawn across the first value's x with `points` points (a decay counted
    from that x's lowest point, as a fit counts it)."""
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


# --8<-- [start:saved_fit]
def saved_fit(ax, data, *, label="Fit", colour="axes"):
    """A drawing addition: the fit that Explore's **Save in file** put in the file (`data.kept`), over each
    curve shown, whatever the sliders say (`data.places`); a map fitted as an image as contour lines. The
    curves come from the saved parameters. What can't be drawn is said, and the data stays."""
    from matplotlib import rcParams

    from . import explore                     # (the model's curves, as Explore draws them)

    lines = [line for line in ax.get_lines() if len(line.get_xdata()) > 1]
    n_traces = sum(len(p) for p in data.places.values())
    drawn, k, first = 0, 0, data.first.value.unit
    for name, grid in data.values.items():
        mine = lines[k:k + len(data.places[name])] if len(lines) == n_traces else []
        k += len(data.places[name])
        fit = data.kept.get(name.replace(".", "_"))
        made = fit.get("from") if isinstance(fit, dict) else None
        if not isinstance(made, dict) or made.get("value") != name:
            continue                          # this value has no saved fit
        why = cant_draw(data, grid, made, first)
        if why:
            warnings.warn(f"the saved fit of {name} isn't drawn: {why}", PluginWarning, stacklevel=2)
            continue
        params = {**made["parameters"]}
        low, high = params.pop("fit_range", None) or (np.nanmin(grid.x), np.nanmax(grid.x))
        xs = np.linspace(max(low, np.nanmin(grid.x)), min(high, np.nanmax(grid.x)), 500)
        names = [c["name"] for c in made["columns"]]
        for i, place in enumerate(data.places[name]):
            if made.get("across"):            # one fit of the whole map
                place = {a: j for a, j in place.items() if a != made["across"]}
            numbers = {n: np.atleast_1d(np.asarray(fit[n], dtype=float)[tuple(place.values())]) for n in names}
            if not all(np.isfinite(v).all() for v in numbers.values()):
                continue                      # no result for this curve
            text = label if label and not drawn else None
            if made.get("across"):
                z = explore.map_of(grid.x, numbers, t=grid.t, **params)
                ax.contour(grid.x, grid.t, z, levels=5, colors="white", linestyles="--", linewidths=1)
                drawn += 1
                break
            y = explore.curve(xs, numbers, **params)[0]
            own = colour == "curve" and len(mine) == len(data.places[name])
            color = mine[i].get_color() if own else rcParams["axes.edgecolor"]     # seen on every curve
            ax.plot(xs, y, linestyle="--", color=color, label=text, zorder=3, gid="lbd-fit-saved-fit")
            drawn += 1
    if not drawn and not any(isinstance(v, dict) for v in data.kept.values()):
        warnings.warn("this file has no saved fit: fit it in Explore (the Fit tab) and choose Save in file", PluginWarning, stacklevel=2)


def cant_draw(data, grid, made, unit):
    """Why a saved fit doesn't belong on what the figure shows, or None."""
    is_map = data.kind == "heatmap"
    if is_map != bool(made.get("across")):
        return ("it is a fit of curves, and the figure shows a map (plot one of its parameters instead)" if is_map
                else "it is a fit of a whole map, and the figure shows curves")
    if data.along != made.get("along") or (is_map and grid.tq is not None and made["across"] not in data.places[next(iter(data.places))][0]):
        return f"it was made along {made.get('along')}, and the figure shows {data.along}"
    if len(made.get("steps") or []) > 1:
        return "it was made after operations in Explore, which a figure doesn't apply"
    if grid.form != made.get("form"):
        return f"it was made on another form of the complex values ({made.get('form')})"
    if grid.value.unit != unit:
        return "its value is on the right-hand axis"
    return None
# --8<-- [end:saved_fit]
