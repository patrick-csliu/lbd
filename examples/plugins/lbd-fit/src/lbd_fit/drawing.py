"""lbd-fit on figures, two drawing additions: the fit saved in the file, drawn over the data from its
parameters, and a model curve drawn from parameters the user gives (nothing is fitted here: a fit is
made in Explore). LBD imports this module only where a figure is drawn (its
plugin drawing worker, or a script after `lbd.plugins.use("lbd-fit")`)."""

import hashlib
import itertools
import warnings
from pathlib import Path

import numpy as np

from lbd.plugins import PluginError, PluginWarning

try:
    from lbd.plugins import PluginNote   # a note shown in the drawing's own box (LBD 3.2)
except ImportError:                      # an older LBD: said as a warning
    PluginNote = PluginWarning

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
def saved_fit(ax, data, *, label="Fit", colour="auto", show_data=True):
    """A drawing addition: the fit that Explore's **Save in file** put in the file (`data.kept`), over each
    curve shown, whatever the sliders say (`data.places`); a map fitted as an image as contour lines. The
    curves come from the saved parameters; a fit of complex values is drawn in the form the figure shows them in, and
    on a scatter plot (Re against Im) through its points. What can't be drawn is said, and the data stays; without
    `show_data` the data of each value whose fit is drawn is hidden (the axes and their limits stay)."""
    from matplotlib import rcParams

    from lbd.plot import value_forms

    from . import explore                     # (the model's curves, as Explore draws them)

    if colour == "auto":
        colour = "axes" if show_data else "curve"
    lines = [line for line in ax.get_lines() if len(line.get_xdata()) > 1]
    maps = [*ax.collections, *ax.images] if data.kind in ("heatmap", "scatter") else []
    n_traces = sum(len(p) for name, p in data.places.items() if name not in data.right)       # (those on `ax`)
    drawn, k, without, said = 0, 0, [], False

    def say(text):
        """A warning about the figure: something drawn may mislead (an old fit over new data)."""
        warnings.warn(text, PluginWarning, stacklevel=3)

    def note(text):
        """Plain words in this drawing's box on the Figure page: what it doesn't draw here, and why."""
        warnings.warn(text, PluginNote, stacklevel=3)

    for name, grid in data.values.items():
        left = name not in data.right
        mine = lines[k:k + len(data.places[name])] if left and len(lines) == n_traces else []
        k += len(data.places[name]) if left else 0
        key = saved_of(data, name)
        if key is None:
            without.append(name)
            continue
        said = True
        fit = data.kept[key]
        made = fit["from"]
        why = cant_draw(data, name, grid, made)
        if why:
            note(f"The saved fit of {name} isn't drawn: {why}")
            continue
        if data.changed(key):
            say(f"the data of {name} changed since its fit was saved: the fit drawn is the old one. Fit it again in Explore.")
        params = {**made["parameters"]}
        low, high = params.pop("fit_range", None) or (np.nanmin(grid.x), np.nanmax(grid.x))
        names = [c["name"] for c in made["columns"] if not c.get("derived")]
        along = np.asarray(data.axes.get(made["along"], grid.x) if data.kind == "scatter" else grid.x, dtype=float)
        along = along[np.isfinite(along) & (along >= low) & (along <= high)] if data.kind == "scatter" or made.get("input") == "complex" else along
        xs = np.linspace(max(low, np.nanmin(along)), min(high, np.nanmax(along)), 500)
        if made.get("input") == "complex":    # (also at the data's points: a narrow circle is a few of them)
            xs = np.unique(np.concatenate([xs, along]))

        def at_of(place):
            """Where a curve is on the other axes, for a script whose model takes it."""
            return {"at": {a: [float(data.axes[a][j])] for a, j in place.items() if np.asarray(data.axes[a]).dtype.kind in "biuf"}} if made.get("takes_at") else {}
        new = failed = 0                      # curves the fit doesn't hold (points added to a swept axis since), or has no result for
        before = drawn
        for i, place in enumerate(places_of(data, name, made)):
            if made.get("across"):            # one fit of the whole map
                place = {a: j for a, j in place.items() if a != made["across"]}
            at = tuple(place.values())
            if any(np.ndim(fit[n]) != len(at) or any(j >= size for j, size in zip(at, np.shape(fit[n]))) for n in names):
                new += 1
                continue
            numbers = {n: np.atleast_1d(np.asarray(fit[n], dtype=float)[at]) for n in names}
            if not all(np.isfinite(v).all() for v in numbers.values()):
                failed += 1                   # no result for this curve
                continue
            if data.kind == "scatter":
                z = explore.curve(xs, numbers, **at_of(place), **params)[0]
                step = place.get(data.color)
                own = colour == "curve" and step is not None and len(maps) == len(data.axes[data.color])
                color = maps[step].get_facecolor()[0] if own else rcParams["axes.edgecolor"]
                ax.plot(z.real, z.imag, linestyle="--" if show_data else "-", color=color, label=label if label and not drawn else None,
                        zorder=3, gid="lbd-fit-saved-fit")
                drawn += 1
                continue
            own = colour == "curve" and len(mine) == len(data.places[name])
            text = label if label and not drawn else None
            if label and own and not show_data and not mine[i].get_label().startswith("_"):
                text = mine[i].get_label()    # (the legend tells the curves apart, as the data's did)
            if made.get("across"):
                z = explore.map_of(grid.x, numbers, t=grid.t, **at_of(place), **params)
                how = {"colors": "white"} if show_data or not maps else {"cmap": maps[0].get_cmap(), "norm": maps[0].norm}
                ax.contour(grid.x, grid.t, z, levels=5, linestyles="--", linewidths=1, **how)
                drawn += 1
                break
            y = explore.curve(xs, numbers, **at_of(place), **params)
            y = value_forms.curves(y, grid.form, xs, np.asarray(grid.x, dtype=float), [grid.a[i]])[0] if made.get("input") == "complex" else y[0]
            color = mine[i].get_color() if own else rcParams["axes.edgecolor"]     # seen on every curve
            ax.plot(xs, y, linestyle="--" if show_data else "-", color=color, label=text, zorder=3, gid="lbd-fit-saved-fit")
            drawn += 1
        if not show_data and drawn > before:
            for artist in mine or maps:
                artist.set_visible(False)
                artist.set_label("_hidden")   # (nor in the legend)
            if not (mine or maps):
                note(f"The data of {name} stays: which of the curves drawn are its own isn't known here")
            if failed:
                note(f"{failed} of the curves of {name} shown have no result, so nothing of them is drawn")
        if new:
            note(f"The saved fit of {name} has no result for {new} of the curves shown, added since: fit it again in Explore")
    if without and not said:
        note(f"This file has no saved fit of {', '.join(without)}: fit it in Explore (the Fit tab) and choose Save in file")


def places_of(data, name, made):
    """The place on each other axis of every curve the figure shows of `name`: on a scatter plot, each step of the axes drawn
    whole (the sliders' places as they are)."""
    if data.kind != "scatter":
        return data.places[name]
    (fixed,), order = data.places[name], [a for a in data.axes if a != made["along"]]
    steps = [[fixed[a]] if a in fixed else range(len(data.axes[a])) for a in order]
    return [dict(zip(order, at)) for at in itertools.product(*steps)]


def saved_of(data, name):
    """Which of the fits saved in the file is of the value `name`: of those in several directions, the one
    the figure can show (along its x; a map: over both its axes), else any. None: none."""
    mine = [k for k, g in data.kept.items() if isinstance(g, dict) and isinstance(g.get("from"), dict) and g["from"].get("value") == name]
    mine.sort(key=lambda k: str(data.kept[k].get("written", "")), reverse=True)           # the newest first
    if data.kind == "scatter":                # one along an axis whose points are all there
        good = [k for k in mine if data.kept[k]["from"].get("input") == "complex" and data.kept[k]["from"].get("along") in data.whole]
        return (good or mine or [None])[0]
    across = data.across if data.kind == "heatmap" else None
    return next((k for k in mine if (data.kept[k]["from"].get("along"), data.kept[k]["from"].get("across")) == (data.along, across)),
                mine[0] if mine else None)


def cant_draw(data, name, grid, made):
    """Why a saved fit doesn't belong on what the figure shows, or None."""
    if data.kind == "scatter":
        if grid.form != "iq" or made.get("input") != "complex":
            return "a scatter plot shows a fit of complex values, in the I/Q plane"
        if made.get("along") not in data.whole:
            return f"it was made along {made.get('along')}, and the figure doesn't show every point of it"
        if len(made.get("steps") or []) > 1:
            return "it was made after operations in Explore, which a figure doesn't apply"
        return changed_script(made)
    is_map = data.kind == "heatmap"
    if is_map != bool(made.get("across")):
        return ("it is a fit of curves, and the figure shows a map (plot one of its parameters instead)" if is_map
                else "it is a fit of a whole map, and the figure shows curves")
    if data.x != data.along:
        return f"the figure draws it against {data.x}, not along {made.get('along')}"
    if data.along != made.get("along"):
        return f"it was made along {made.get('along')}, and the figure shows {data.along}"
    if is_map and data.across != made["across"]:
        return f"it was made over {made.get('along')} and {made['across']}, and the figure shows {data.along} and {data.across}"
    if len(made.get("steps") or []) > 1:
        return "it was made after operations in Explore, which a figure doesn't apply"
    if grid.form != made.get("form") and made.get("input") != "complex":
        return f"it was made on another form of the complex values ({made.get('form')})"
    if name in data.right:
        return "its value is on the right-hand axis"
    return changed_script(made)


def changed_script(made):
    """Why a fit's script can't draw it any more (gone, or another one now), or None."""
    for param, was in (made.get("files") or {}).items():          # your fit script, as it was then
        script = Path(str(made["parameters"].get(param)))
        if not script.is_file() or hashlib.sha256(script.read_bytes()).hexdigest() != was:
            return f"{script.name}, the fit script it was made with, {'changed since' if script.is_file() else 'is gone'}"
    return None
# --8<-- [end:saved_fit]
