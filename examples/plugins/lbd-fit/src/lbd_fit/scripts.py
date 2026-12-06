"""Users' own fit models: a Python file with a model function, read into a `Model`.

A fit script is not an LBD plugin: it is a file the user keeps in this plugin's settings, and its
model is offered beside the built-in ones. What a script holds:

```python
import numpy as np

title = "Exponential rise"             # optional: the name shown (else the docstring's first
                                       # line, else the file's name)

dimensions = 1                         # optional: 1 (curves, the default), 2 (maps), 3 or more

def model(x, amplitude, rate):         # the coordinates, then the parameters
    return amplitude * (1 - np.exp(-rate * x))

def guess(x, values):                  # optional: starting values (a dict or a list)
    return {"amplitude": values.max(), "rate": 1 / (x.max() - x.min())}

bounds = {"rate": (0, None)}           # optional: name -> (lowest, highest), None for open
units = {"amplitude": "value", "rate": "1/x"}   # optional: as `lbd_fit.models.unit_of`
```

With `dimensions = 2` the model is `model(x, y, a, ...)` and the guess `guess(x, y, values)`; with
3 or more, `model(coords, a, ...)` and `guess(coords, values)`, `coords` of shape (N, points).

A script that can't be used says what is wrong and where (`ScriptError`: the file and the line).
Running a script runs its code, with the plugin's rights.
"""

import inspect
import re
import sys
import traceback
import types
from pathlib import Path
from typing import Optional, Union

from .models import Model, coordinate_names, unit_of


#: A parameter's name as LBD takes a result's name (lowercase letters, digits and _, from a letter).
PARAMETER_NAME = re.compile(r"^[a-z][a-z0-9_]{0,39}$")


class ScriptError(Exception):
    """A fit script that can't be used, or that failed while running: `path` and `line` say where
    (`line` None when no line is to blame), `what` what happened."""

    def __init__(self, path, line: Optional[int], what: str):
        self.path, self.line, self.what = str(path), line, what
        where = f"{self.path}, line {line}" if line else self.path
        super().__init__(f"The fit script {where}: {what}")


def where_in(path, error: BaseException) -> Optional[int]:
    """The line of `path` an error came from: the deepest frame of its traceback in that file."""
    if isinstance(error, SyntaxError) and error.filename == str(path):
        return error.lineno
    line = None
    for frame in traceback.extract_tb(error.__traceback__):
        if frame.filename == str(path):
            line = frame.lineno
    return line


def _described(error: BaseException) -> str:
    if isinstance(error, SyntaxError):
        return f"its Python can't be read ({error.msg})"
    return f"{type(error).__name__}: {error}"


def load_script(path: Union[str, Path]) -> Model:
    """The model of the fit script at `path` (see the module's docstring). Raises `ScriptError`
    when the file can't be read, its code fails, or what it holds isn't a usable model."""
    path = Path(path).resolve()
    try:
        source = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise ScriptError(path, None, f"it can't be read ({e}).") from e
    module = types.ModuleType(f"lbd_fit_script_{abs(hash(str(path)))}")
    module.__file__ = str(path)
    try:
        code = compile(source, str(path), "exec")
        # registered while it runs, so dataclasses and the like in the script work
        sys.modules[module.__name__] = module
        try:
            exec(code, module.__dict__)
        finally:
            sys.modules.pop(module.__name__, None)
    except Exception as e:   # noqa: BLE001 - every failure of a user's script is said
        raise ScriptError(path, where_in(path, e), _described(e) + ".") from e
    return _model_of(path, module)


def _model_of(path: Path, module) -> Model:
    ns = module.__dict__
    function = ns.get("model")
    if not callable(function):
        raise ScriptError(path, None, "it has no function named model (def model(x, a, b, ...): ...).")
    first = function.__code__.co_firstlineno if hasattr(function, "__code__") else None

    dimensions = ns.get("dimensions", 1)
    if isinstance(dimensions, bool) or not isinstance(dimensions, int) or dimensions < 1:
        raise ScriptError(path, _line_of(source_lines(path), "dimensions"),
                          f"dimensions is a whole number of 1 or more (how many coordinates), not {dimensions!r}.")
    takes = coordinate_names(dimensions) if dimensions <= 2 else ("coords",)

    parameters = _parameters(path, function, first, len(takes), "model", takes)
    for name in parameters:          # each becomes a result of LBD's (and a value kept in the file) by its name
        if not PARAMETER_NAME.match(name):
            raise ScriptError(path, first, f"the parameter {name!r} of model() can't be a fit result's name: a name is "
                                           "lowercase letters, digits and _, starting with a letter, at most 40 "
                                           "characters (e.g. 'rate', 'sigma_1'). Rename it in the script.")
    if not parameters:
        given = ", ".join(inspect.signature(function).parameters)
        raise ScriptError(path, first, f"model() takes {', '.join(takes)} and then at least one parameter; "
                                       f"it takes only {given}.")

    guess = ns.get("guess")
    if guess is not None:
        if not callable(guess):
            raise ScriptError(path, None, "guess is not a function.")
        g_first = guess.__code__.co_firstlineno if hasattr(guess, "__code__") else None
        extra = _parameters(path, guess, g_first, len(takes) + 1, "guess", takes + ("values",))
        if extra:
            raise ScriptError(path, g_first, f"guess() takes {', '.join(takes + ('values',))} only; "
                                             f"it also takes {', '.join(extra)}.")

    bounds = ns.get("bounds", {})
    units = ns.get("units", {})
    for name, given in (("bounds", bounds), ("units", units)):
        if not isinstance(given, dict):
            raise ScriptError(path, _line_of(source_lines(path), name), f"{name} is a dict (name -> ...), not {type(given).__name__}.")
        unknown = [k for k in given if k not in parameters]
        if unknown:
            raise ScriptError(path, _line_of(source_lines(path), name),
                              f"{name} names {', '.join(map(repr, unknown))}, which model() doesn't take "
                              f"(its parameters: {', '.join(parameters)}).")
    clean_bounds = {}
    for name, b in bounds.items():
        try:
            lo, hi = b
            lo = None if lo is None else float(lo)
            hi = None if hi is None else float(hi)
        except (TypeError, ValueError):
            raise ScriptError(path, _line_of(source_lines(path), "bounds"),
                              f"the bounds of {name!r} are (lowest, highest), None for open; not {b!r}.") from None
        if lo is not None and hi is not None and not lo < hi:
            raise ScriptError(path, _line_of(source_lines(path), "bounds"),
                              f"the bounds of {name!r}: the lowest ({lo}) must be below the highest ({hi}).")
        clean_bounds[name] = (lo, hi)
    for name, rule in units.items():
        if not isinstance(rule, str):
            raise ScriptError(path, _line_of(source_lines(path), "units"),
                              f"the unit of {name!r} is a text (\"value/x\"), not {rule!r}.")
        try:
            unit_of(rule, {})
        except ValueError as e:
            raise ScriptError(path, _line_of(source_lines(path), "units"), f"the unit of {name!r}: {e}") from None

    doc = (module.__doc__ or "").strip().splitlines()
    title = ns.get("title") or (doc[0].strip() if doc else "") or path.stem
    return Model(name=path.stem, title=str(title), parameters=tuple(parameters), function=function,
                 dimensions=dimensions, guess=guess, bounds=clean_bounds, units=dict(units),
                 source=str(path), help=(function.__doc__ or "").strip())


def _parameters(path, function, line, coordinates: int, what: str, takes):
    """The names `function` takes after its first `coordinates` arguments; a signature that can't be
    called that way is said."""
    try:
        signature = inspect.signature(function)
    except (TypeError, ValueError):
        raise ScriptError(path, line, f"{what}()'s arguments can't be read.") from None
    names = []
    for p in signature.parameters.values():
        if p.kind in (p.VAR_POSITIONAL, p.VAR_KEYWORD):
            raise ScriptError(path, line, f"{what}() takes *{p.name} or **{p.name}; name each parameter instead "
                                          f"({what}({', '.join(takes)}, a, b, ...)), so the fit can show them.")
        if p.kind == p.KEYWORD_ONLY and p.default is p.empty:
            raise ScriptError(path, line, f"{what}() has the keyword-only argument {p.name}; "
                                          "every parameter must be given by position.")
        if p.kind != p.KEYWORD_ONLY:
            names.append(p.name)
    if len(names) < coordinates:
        raise ScriptError(path, line, f"{what}() takes {', '.join(takes)} first; it takes only "
                                      f"{', '.join(names) or 'nothing'}.")
    return names[coordinates:]


def source_lines(path):
    try:
        return Path(path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []


def _line_of(lines, name: str) -> Optional[int]:
    """The line where `name` is set at the top level (`name = ...`), for messages."""
    for i, text in enumerate(lines, 1):
        if text.startswith(name) and text[len(name):].lstrip().startswith("="):
            return i
    return None
