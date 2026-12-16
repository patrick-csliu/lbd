# lbd-fit: an example plugin

Fits models to your data: one curve, every curve of a sweep, or a map as one image, with built-in
models or your own fit scripts. It is an example of a plugin for LBD and isn't part of LBD or
installed with it. LBD's developer docs (Plugins) say what each part is; this plugin uses them
together.

| Part (kind) | Where you find it | Code |
|---|---|---|
| Two analyses in a tab of their own, **Curve** (this curve, or every curve of a sweep) and **Map as an image**: the model's parameters, named by the model, with their errors, held and limited in the table; where the fit starts, before the first one; what to check; R², the reduced χ² and the points fitted | Explore → the Inspector's **Fit** tab | `explore.py: fit_curve, start_curve, curve` and `fit_map, start_map, map_of` |
| Random numbers with a saved seed: with **Refits for the errors**, the errors are the spread of fits of points drawn again at random (LBD records the seed) | **Fit** → **More settings** | `explore.py: refitted` (`ctx.rng`) |
| Results kept in the file: **Save in file…** keeps the parameters and their errors in `/plugins/lbd-fit/<value>_along_<axis>/`, one per direction fitted, after you confirm; the curves are drawn from them, never stored | the **Fit** tab | (LBD writes them) |
| An operation, **Subtract a fitted background** (a constant, a line or a polynomial, per trace) | Explore → Processing → **+ Add operation** | `explore.py: subtract_background` |
| A value form, **\|value\|² (magnitude squared)** | Explore → **Complex values** | `explore.py: magnitude_squared` |
| A drawing addition, **Saved fit**: the fit saved in the file drawn over the figure's data, from its parameters (one of complex values in any form, and on a scatter plot) | Figure → Data → **+ Add drawing…** | `drawing.py: saved_fit` |
| A drawing addition, **Model curve**: a built-in model drawn with the parameters you give (nothing is fitted) | a figure's view (`drawings`); the Styles page's **Show every part** | `drawing.py: model_curve` |
| A metadata proposal, **Propose fit metadata…**: the fit kept in the file as metadata the Library can search | a file's right-click menu; you tick the keys LBD writes | `files.py: propose_metadata` |
| A setting, **Your fit scripts**, each script a choice of the analyses' **Model** (by its file name), with its own settings as fields (`describe`) and complex values if it fits them, and a command, **Check your fit scripts** | Settings → Plugins → Fit; ☰ → Tools → Fit | `yours.py`; `x-lbd-choices-from = "scripts"` in `lbd-plugin.toml` |
| A status item, **Fit failed: N**: files whose saved fit has curves without a result (LBD counts them from the metadata above); not shown when there are none | the status bar | `lbd-plugin.toml`, `yours.py: status` |

It lists one package beyond LBD's own, `scipy` (`pyproject.toml`): when the plugin is added from a
wheel or a bundle, LBD installs scipy into the plugin's own folder.

## Try it

From LBD's repository, with a viewer that loads it from this folder (on for that run; scipy must
be installed in LBD's Python, as it is in LBD's development environment):

```bash
lbd-view --dev --plugin-dev examples/plugins/lbd-fit
```

## The fitting core

The fits themselves are plain Python on numpy arrays, with scipy (`least_squares`, on numbers scaled to about 1, so the units of x and of the values don't matter):

| Module | What it does |
|---|---|
| `lbd_fit/engine.py` | the fits: `fit_curve`, `fit_sweep`, `fit_image`, `fit` (any number of coordinates), `curve` (a model with given parameters) |
| `lbd_fit/solver.py` | the least squares, on scaled numbers |
| `lbd_fit/models.py` | what a model is (`Model`), the built-in models (`MODELS`, `model(name, **options)`), parameters' units (`unit_of`) |
| `lbd_fit/scripts.py` | your own models from a Python file (`load_script`) |

## Fitting

```python
import numpy as np
import lbd_fit

x = np.linspace(0, 10, 400)
y = 2 * np.exp(-0.5 * ((x - 4) / 0.7) ** 2) + 0.3 + 0.02 * np.random.default_rng(1).standard_normal(400)

r = lbd_fit.fit_curve("gaussian", x, y, units={"x": "s", "value": "V"})
for row in r.rows():
    print(row["name"], row["value"], "±", row["error"], row["unit"])
print(r.r_squared, r.reduced_chi_squared, r.n_points)
```

- **One curve** (`fit_curve`): the parameters and their errors (one standard deviation, from the
  fit's covariance), R², the reduced χ², the points fitted, the fitted curve on the data's x and the
  residuals (data − fit).
- **A sweep** (`fit_sweep(model, x, values, axis)`): each curve along `axis` is fitted on its own,
  over every other axis. Each parameter, its error, R², the reduced χ² and the points fitted come
  back as arrays over the swept axes (one number per curve), and the fitted curves as an array of
  the values' shape. A curve that can't be fitted is marked (`failed`), and `problems` says why
  and where (`a = 0.5, b = 0.33 (index (1, 2))`); the others are still fitted. `progress(done,
  total)` and `check()` (which may raise to stop) are called per curve.
- **A map as one image** (`fit_image(model, x, y, values)`, rows along y as in a heatmap): all
  points are fitted together by a model of two coordinates.
- **More coordinates** (`fit(model, coords, values)`): one array per coordinate; for your own
  models of three or more coordinates. Explore has no entry for them (a panel shows curves and
  maps): such a fit runs from Python, on the data read with `lbd.load`.

Every fit takes, as keywords: `units` (the data's units, for the parameters'), `fixed` (parameters
held at a value; their error is 0), `bounds` (`(lowest, highest)`, `None` for open; they replace
the model's own), `start` (starting values instead of the model's guess) and `sigma` (each point's
error: weights, and a reduced χ² without a unit, near 1 for a good fit). Without `sigma` the
reduced χ² is the residuals' variance, in the values' unit squared.

The errors are one standard deviation from the fit's covariance. Without `sigma` they are scaled
by how far the points scatter around the fit (the reduced χ² taken
as 1); with `sigma` they follow from the points' errors as given.

Missing (NaN) or infinite points are left out and counted (`left_out`, and a note). What can't be
fitted raises `FitError` saying why and what to try: no usable points, fewer points than free
parameters, complex values, a model that doesn't fit the data's coordinates, a fit that didn't
converge. A result's `settings` hold the model and its settings, enough to make the fit again:
`lbd_fit.model(r.model, **r.settings["options"])` is the model as fitted, and
`lbd_fit.curve(that_model, r.parameters, finer_x)` draws the fit on another x.

## Built-in models

Each guesses its starting values from the data, and each parameter can be held fixed or bounded.
A parameter's unit follows from the axis's and the values' units.

| Name | Model | Parameters |
|---|---|---|
| `line` | slope·x + intercept | slope, intercept |
| `polynomial` (`degree` 2–5) | c0 + c1·x + … + cN·x^N | c0 … cN |
| `exponential_decay` (`x_start`) | amplitude·exp(−(x − x_start)/tau) + offset | amplitude, tau (> 0), offset |
| `gaussian` | amplitude·exp(−(x − centre)²/(2·sigma²)) + offset | amplitude, centre, sigma (> 0), offset |
| `lorentzian` | amplitude·(fwhm/2)²/((x − centre)² + (fwhm/2)²) + offset | amplitude, centre, fwhm (> 0), offset |
| `damped_sine` (`x_start`) | amplitude·exp(−(x − x_start)/tau)·sin(2π·frequency·(x − x_start) + phase) + offset | amplitude, frequency, phase (rad), tau, offset |
| `gaussian_sum`, `lorentzian_sum` (`count` 1–20) | `count` peaks on one offset | amplitude_1, centre_1, sigma_1 (fwhm_1), …, offset |
| `gaussian_2d` (a map) | a 2-D Gaussian whose axes are turned by `angle` | amplitude, x0, y0, sigma_x ≥ sigma_y, angle (rad, 0 to π), offset |
| `plane` (a map) | slope_x·x + slope_y·y + offset | slope_x, slope_y, offset |

A decay and a damped sine are counted from `x_start`: by default the lowest x fitted (kept in the
result's `settings["options"]`, and said in a note), so amplitude (and phase) are those at the data's
start, and a decay far from x = 0 is fitted as well as one near it; give `x_start` to count from
another x (`lbd_fit.model("exponential_decay", x_start=0)`). A 2-D Gaussian can be written several
ways (the widths swapped and the angle turned by π/2, or turned by π); a fit gives one:
sigma_x ≥ sigma_y, sigma_x the width along the direction at `angle` from the x axis, and the angle in
[0, π). The widths are swapped only when x and y have the same unit, and nothing is changed when
the angle or a width is held fixed. When the widths are equal within their errors a note says
the spot is round, so its angle means little.

How they guess: a line and a polynomial by linear least squares; a peak from the data's largest
peak or dip above the level at the edges and its width at half height; a sum from the most
prominent peaks (`scipy.signal.find_peaks`); a decay from a straight line through the logarithm;
a damped sine from the strongest line of the spectrum, refined, and the oscillation's size in the
two halves; a 2-D Gaussian from the image's moments (centre, widths and angle of the points
standing out of the edge's level); a plane by linear least squares.

## Your own fit scripts

A fit script is a Python file with a function `model` of the coordinates and then the parameters.
It is not an LBD plugin: you list such files in the plugin's setting **Your fit scripts**
(Settings → Plugins → Fit, each with **Choose…**), and each is offered by its file name in the
**Model** list of the **Fit** tab, after the built-in models (the
manifest's `x-lbd-choices-from = "scripts"`: LBD fills the list from the setting, and the call
gets the script's path, which is kept with the results). A script taken out of the setting is no
longer offered, and a run asking for it is refused, saying so. ☰ → Tools → Fit → **Check your fit
scripts** says what each holds, or what is wrong with it (also in the plugin's log).
`lbd_fit.load_script(path)` reads one into a model:

```python
import numpy as np

title = "Exponential rise"             # optional: the name shown (else the file's name)

def model(x, amplitude, rate):         # the coordinates, then the parameters
    return amplitude * (1 - np.exp(-rate * x))

def guess(x, values):                  # optional: starting values (a dict or a list)
    return {"amplitude": values.max(), "rate": 1 / (x.max() - x.min())}

bounds = {"rate": (0, None)}           # optional: name -> (lowest, highest), None for open
units = {"amplitude": "value", "rate": "1/x"}   # optional
```

- `dimensions = 2` (a map): `model(x, y, a, ...)` and `guess(x, y, values)`; 3 or more:
  `model(coords, a, ...)` and `guess(coords, values)`, `coords` of shape (N, points). The guess
  gets the usable points as flat arrays. Without a guess, the parameters start at 1.
- **Units:** words joined by `*` and `/`, each with an optional power `^k`: `x`, `y` (`x1`, `x2`, …
  for more coordinates) and `value` stand for the data's units, `1` for none; any other word is a
  unit as written (`rad`). `/` divides by the next word only; brackets group (`value/(x*y)`,
  `(value/x)^2`).
- **A parameter's name** is a result's name in LBD: lowercase letters, digits and `_`, starting with a
  letter, at most 40 characters; a script with another name is refused, saying so.

### Its own fit, settings, complex values

Everything here is optional, and each part works without the others:

```python
import numpy as np

values = "complex"                     # the model gives complex numbers, fitted to complex values
titles = {"rate": "Rate", "turn": "Time of a turn"}         # what the table calls them
units = {"rate": "1/x", "size": "value", "turn": "x"}

settings = {                           # fields in the Fit tab, under Model
    "direction": {"title": "Direction", "choices": {"left": "Left", "right": "Right"}, "default": "left"},
    "tries": {"title": "Tries", "default": 20, "min": 1, "max": 200, "help": "Starts of the search"},
}

def model(x, size, rate, *, direction):                     # settings come after the *
    return size * np.exp((1j if direction == "left" else -1j) * rate * x)

def guess(x, values, *, direction):
    slope = np.polyfit(x, np.unwrap(np.angle(values)), 1)[0]
    return {"size": abs(values).mean(), "rate": slope if direction == "left" else -slope}

def derived(rate):                     # numbers worked out from the parameters it names
    return {"turn": 2 * np.pi / rate}

def check(x, values, parameters, errors):                   # its own warnings: a text, a list, or nothing
    if abs(parameters["turn"]) > np.ptp(x):
        return "less than one turn"
```

- **`settings`**: each has a `default`, whose kind is the field's (a number, `True`/`False`, a text), or
  `choices`; and may have `title`, `help`, `min` and `max`. A function gets the settings it names after the
  `*`. They are kept with the results, and the fit is drawn with them.
- **`values = "complex"`**: the script gets the complex values as stored, whatever form the plot shows. Its
  real and imaginary parts are fitted together. One fit is drawn in every form (magnitude, dB, phase …), and on a
  **Scatter** plot of the complex value (the I/Q plane) through its points. There the curves run along the axis
  chosen in **Fit along**. Such a script is for curves, not for maps as one image.
- **`fit(x, values, start)`**: the script's own fit, instead of least squares. It returns its results by name,
  `{"rate": (value, error), "size": value}`; one without an error has it shown as missing. It may return
  `(results, covariance)` instead, the covariance over the parameters in the model's order. After the `*` it may
  take `fixed` (name → value: what is held in the table), `limits` (name → (lowest, highest)), and `rng` (a
  random generator whose seed LBD keeps, so the same data gives the same result). Holding or limiting a
  parameter is refused, saying so, when `fit` doesn't take them. R², the reduced χ² and the warnings come from
  `model`, as for every fit.
- **`derived(a, b, …)`** names the parameters it needs and returns numbers by name. They are in the table, over
  the sweep and in the file. Their errors come from the fit's covariance (parameters depend on each other). When
  the script's own `fit` gives none, such an error is missing, unless the number depends on one parameter only or
  `fit` returns the error under its name.
- **`check(x, values, parameters, errors)`** returns warnings, which mark the curve **to check**, or
  `{"warnings": […], "notes": […]}`.
- **`at`**, after the `*` of any of them: where the curve is on the other axes, `at["power"]`, in stored units.
- **`places`, `widths`, `heights`, `scales`**: lists of parameters. A place (on x) is drawn over a map, and all of
  them give the warnings of the built-in models ("centre is outside the data", "width is smaller than its
  error").

In Python, `lbd_fit.scripts.with_settings(model, {"direction": "right"})` gives the model with other settings, and
`model.with_given(at=Place(power=-30.0))` (`lbd_fit.scripts.Place`) its place; `fit_sweep` gives each curve its own.

- **A script that can't be used says what and where** (`ScriptError`, with the file and the line):
  Python that can't be read, code that fails when the file is read, no `model`, a `model` without
  parameters or with `*args`, a `guess` that takes more than the coordinates and the values,
  `bounds` or `units` that name a parameter `model` doesn't take, a wrong setting; and, while fitting, a
  function that fails or returns something else than it should (in a sweep, with the curve's position).

Running a script runs its code, with the plugin's rights.

## Tests

`tests/test_lbd_fit.py`: every built-in model recovers known parameters from data with noise (a
fixed seed) within five times its reported errors; sweeps give the swept axes' shapes and mark a
curve that can't be fitted with its position; the 2-D Gaussian and the plane are fitted as images;
users' scripts (a curve, a map, three coordinates; broken, failing, of a wrong signature); held
parameters and bounds; bad input. Run them with `uv run pytest examples/plugins/lbd-fit/tests`.

`tests/test_lbd_fit_in_lbd.py`: the plugin's parts, called directly, in the plugin's own process as
LBD calls them, and in a viewer that loads the plugin from this folder: the background subtracted
(missing values kept, a trace too short said by name), |value|², the model curve on a figure (and
parameters that don't fit the model said), the metadata proposed from a kept fit and written only
after confirming, your fit scripts checked (one that can't be used said with its file and line),
and the status item's counts made by LBD.
