"""lbd-fit: an example plugin for LBD that fits models to data (curves, sweeps of curves, maps).

Its core is plain Python on numpy arrays, with scipy for the fitting:

- `lbd_fit.models`: the built-in models (`MODELS`, `model(name, **options)`) and what a model is;
- `lbd_fit.scripts`: users' own models from a Python file (`load_script`);
- `lbd_fit.engine`: the fits (`fit_curve`, `fit_sweep`, `fit_image`, `fit`, `curve`).

What it adds to LBD is in its manifest (lbd-plugin.toml), each part in its own module, which LBD
imports on first use: `lbd_fit.explore` (Explore), `lbd_fit.drawing` (figures), `lbd_fit.files`
(a file's actions), `lbd_fit.yours` (your fit scripts, the status item). Importing the package
loads only the core.
"""

from .engine import FitError, FitResult, SweepResult, curve, fit, fit_curve, fit_image, fit_sweep
from .models import MODELS, Model, model, unit_of
from .scripts import ScriptError, load_script

__all__ = ["FitError", "FitResult", "SweepResult", "curve", "fit", "fit_curve", "fit_image", "fit_sweep",
           "MODELS", "Model", "model", "unit_of", "ScriptError", "load_script"]
