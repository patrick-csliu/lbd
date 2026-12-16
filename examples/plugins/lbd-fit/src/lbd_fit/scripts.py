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

More, all optional:

```python
titles = {"rate": "Rate"}              # what a parameter is called in the table
values = "complex"                     # the model gives complex numbers and is fitted to complex values
places, widths, heights, scales = ["centre"], ["width"], ["height"], ["tau"]   # what a parameter is

settings = {                           # fields in the Fit tab
    "order": {"title": "Order", "default": 2, "min": 1, "max": 5},
    "shape": {"title": "Shape", "choices": {"round": "Round", "flat": "Flat"}, "default": "round"},
}

def model(x, amplitude, rate, *, order, at):      # settings, and `at`, come after the *
    ...

def fit(x, values, start, *, fixed, limits, rng): # the script's own fit, instead of least squares
    return {"amplitude": (2.0, 0.1), "rate": (0.5, 0.02)}       # name -> number, or (number, error)

def derived(rate):                     # numbers worked out from the parameters it names
    return {"lifetime": 1 / rate}

def check(x, values, parameters, errors):         # its own warnings
    return ["the rate is faster than the points"] if ... else []
```

- `at` is the curve's place on the other axes: `at["power"]`, in the file's stored units.
- `fit` gets the starting values by name. `fixed` (name -> number) and `limits` (name -> (lowest, highest)) are
  what the user held and limited; `rng` is a random generator whose seed LBD keeps. It may return
  (results, covariance), the covariance over the parameters in the model's order.
- `check` returns warnings (a text or a list), or {"warnings": [...], "notes": [...]}.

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
from typing import Any, Dict, Mapping, Optional, Union

from .models import Model, coordinate_names, unit_of


#: A parameter's name as LBD takes a result's name (lowercase letters, digits and _, from a letter).
PARAMETER_NAME = re.compile(r"^[a-z][a-z0-9_]{0,39}$")


#: What a script's function may take after the `*` besides its settings, by the function's name.
KEYWORDS = {"model": ("at",), "guess": ("at",), "derived": ("at",), "check": ("at",),
            "fit": ("at", "fixed", "limits", "rng")}
RESERVED = ("at", "fixed", "limits", "rng")


class NoSuchAxis(LookupError):
    """`at[...]` names an axis the curve has no place on."""


class Place(dict):
    """A curve's place on the axes it doesn't run along: {axis name: its number there}, in stored units."""

    def __missing__(self, name):
        there = f"it has {', '.join(self)}" if self else "it has none here"
        raise NoSuchAxis(f"the curve has no place on an axis called {name!r} ({there})")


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

    settings = _settings(path, ns.get("settings", {}))
    asks = {}
    parameters, asks["model"] = _parameters(path, function, first, len(takes), "model", takes, settings)
    for name in parameters:          # each becomes a result of LBD's (and a value kept in the file) by its name
        if not PARAMETER_NAME.match(name):
            raise ScriptError(path, first, f"the parameter {name!r} of model() can't be a fit result's name: a name is "
                                           "lowercase letters, digits and _, starting with a letter, at most 40 "
                                           "characters (e.g. 'rate', 'sigma_1'). Rename it in the script.")
    if not parameters:
        given = ", ".join(inspect.signature(function).parameters)
        raise ScriptError(path, first, f"model() takes {', '.join(takes)} and then at least one parameter; "
                                       f"it takes only {given}.")

    more = {}
    for what, needs in (("guess", ("values",)), ("fit", ("values", "start")), ("check", ("values", "parameters", "errors"))):
        more[what] = f = ns.get(what)
        if f is None:
            continue
        line = _first_line(path, f, what)
        extra, asks[what] = _parameters(path, f, line, len(takes + needs), what, takes + needs, settings)
        if extra:
            raise ScriptError(path, line, f"{what}() takes {', '.join(takes + needs)} only; "
                                          f"it also takes {', '.join(extra)}.")
    derived, derived_from = ns.get("derived"), ()
    if derived is not None:
        line = _first_line(path, derived, "derived")
        derived_from, asks["derived"] = _parameters(path, derived, line, 0, "derived", (), settings)
        unknown = [n for n in derived_from if n not in parameters]
        if unknown or not derived_from:
            raise ScriptError(path, line, f"derived() takes parameters of model() by their names ({', '.join(parameters)})"
                                          + (f", not {', '.join(unknown)}." if unknown else "."))

    of = ns.get("values", "real")
    if of not in ("real", "complex"):
        raise ScriptError(path, _line_of(source_lines(path), "values"), f"values is \"real\" or \"complex\", not {of!r}.")
    if of == "complex" and dimensions != 1:
        raise ScriptError(path, _line_of(source_lines(path), "values"), "values = \"complex\" is for curves (dimensions = 1).")
    roles = {what: _names(path, what, ns.get(what, ()), parameters) for what in ("places", "widths", "heights", "scales")}

    titles = ns.get("titles", {})
    bounds = ns.get("bounds", {})
    units = ns.get("units", {})
    for name, given in (("bounds", bounds), ("units", units), ("titles", titles)):
        if not isinstance(given, dict):
            raise ScriptError(path, _line_of(source_lines(path), name), f"{name} is a dict (name -> ...), not {type(given).__name__}.")
        unknown = [k for k in given if k not in parameters]
        if unknown and (name == "bounds" or derived is None):        # (what derived() names is known once it is called)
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

    for name, text in titles.items():
        if not isinstance(text, str) or not text.strip():
            raise ScriptError(path, _line_of(source_lines(path), "titles"), f"the title of {name!r} is a text, not {text!r}.")

    doc = (module.__doc__ or "").strip().splitlines()
    title = ns.get("title") or (doc[0].strip() if doc else "") or path.stem
    return Model(name=path.stem, title=str(title), parameters=tuple(parameters), function=function,
                 dimensions=dimensions, guess=more["guess"], bounds=clean_bounds, units=dict(units),
                 source=str(path), help=(function.__doc__ or "").strip(), is_complex=of == "complex", titles=dict(titles),
                 fit=more["fit"], check=more["check"], derived=derived, derived_from=tuple(derived_from),
                 settings=settings, given={"at": Place(), **{k: s["default"] for k, s in settings.items()}}, asks=asks, **roles)


def _first_line(path, function, what: str) -> Optional[int]:
    """Where a function of the script starts (None: not a Python function); one that isn't callable is said."""
    if not callable(function):
        raise ScriptError(path, _line_of(source_lines(path), what), f"{what} is not a function.")
    return function.__code__.co_firstlineno if hasattr(function, "__code__") else None


def _names(path, what: str, given: Any, parameters) -> tuple:
    """`places`, `widths` …: names of parameters, as a list (one name: also as a text)."""
    given = (given,) if isinstance(given, str) else given
    if not isinstance(given, (list, tuple)) or any(n not in parameters for n in given):
        raise ScriptError(path, _line_of(source_lines(path), what),
                          f"{what} is a list of parameters of model() ({', '.join(parameters)}), not {given!r}.")
    return tuple(given)


SETTING_KEYS = ("title", "help", "default", "choices", "min", "max")


def _settings(path, given: Any) -> Dict[str, Dict[str, Any]]:
    """The script's `settings` as JSON Schemas (what LBD makes a form of), name -> schema."""
    line = _line_of(source_lines(path), "settings")
    if not isinstance(given, dict):
        raise ScriptError(path, line, f"settings is a dict (name -> {{\"title\": ..., \"default\": ...}}), not {type(given).__name__}.")
    out = {}
    for name, s in given.items():
        def wrong(what, name=name):
            return ScriptError(path, line, f"the setting {name!r}: {what}")

        if not isinstance(name, str) or not PARAMETER_NAME.match(name):
            raise wrong("a name is lowercase letters, digits and _, starting with a letter.")
        if name in RESERVED:
            raise wrong(f"{', '.join(RESERVED)} are names of the plugin's own; give it another.")
        if not isinstance(s, dict) or "default" not in s:
            raise wrong("write {\"title\": ..., \"default\": ...}; the default says what kind of field it is.")
        unknown = [k for k in s if k not in SETTING_KEYS]
        if unknown:
            raise wrong(f"it has no {', '.join(map(repr, unknown))} (it may have {', '.join(SETTING_KEYS)}).")
        default = s["default"]
        schema: Dict[str, Any] = {"title": str(s.get("title") or name), "default": default}
        if s.get("help"):
            schema["description"] = str(s["help"])
        if "choices" in s:
            choices = s["choices"]
            choices = choices if isinstance(choices, dict) else {c: c for c in choices} if isinstance(choices, (list, tuple)) else {}
            if not choices or not all(isinstance(k, str) for k in choices):
                raise wrong("choices is a list of texts, or a dict (text -> the words shown).")
            if default not in choices:
                raise wrong(f"the default {default!r} isn't one of its choices ({', '.join(map(repr, choices))}).")
            schema.update(type="string", oneOf=[{"const": k, "title": str(v)} for k, v in choices.items()])
        elif isinstance(default, bool):
            schema["type"] = "boolean"
        elif isinstance(default, (int, float)):
            schema["type"] = "integer" if isinstance(default, int) else "number"
        elif isinstance(default, str):
            schema["type"] = "string"
        else:
            raise wrong(f"the default is a number, True or False, or a text, not {default!r}.")
        for key, word in (("min", "minimum"), ("max", "maximum")):
            if key in s:
                if schema["type"] not in ("integer", "number") or isinstance(s[key], bool) or not isinstance(s[key], (int, float)):
                    raise wrong(f"{key} is a number, for a setting that is a number.")
                schema[word] = s[key]
        out[name] = schema
        why = setting_problem(schema, default)
        if why:
            raise wrong(f"the default {why}.")
    return out


def setting_problem(schema: Mapping[str, Any], value: Any) -> Optional[str]:
    """Why `value` isn't one the setting takes, or None."""
    kind = schema["type"]
    if "oneOf" in schema:
        known = [c["const"] for c in schema["oneOf"]]
        return None if value in known else f"{value!r} isn't one of {', '.join(map(repr, known))}"
    if kind in ("integer", "number"):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
            return f"{value!r} isn't a number"
        if kind == "integer" and value != int(value):
            return f"{value!r} isn't a whole number"
        if "minimum" in schema and value < schema["minimum"]:
            return f"{value!r} is below {schema['minimum']}"
        if "maximum" in schema and value > schema["maximum"]:
            return f"{value!r} is above {schema['maximum']}"
        return None
    if kind == "boolean":
        return None if isinstance(value, bool) else f"{value!r} isn't True or False"
    return None if isinstance(value, str) else f"{value!r} isn't a text"


def with_settings(model: Model, values: Optional[Mapping[str, Any]]) -> Model:
    """The script's model with its settings as chosen: those not given keep their defaults; a name of another
    script's (the form keeps what was chosen while models are tried) is left out."""
    chosen = {}
    for name, value in (values or {}).items():
        if name not in model.settings:
            continue
        why = setting_problem(model.settings[name], value)
        if why:
            raise ScriptError(model.source, None, f"its setting {model.settings[name]['title']!r}: {why}.")
        chosen[name] = int(value) if model.settings[name]["type"] == "integer" else value
    return model.with_given(**chosen) if chosen else model


def _parameters(path, function, line, coordinates: int, what: str, takes, settings=()):
    """The names `function` takes after its first `coordinates` arguments, and those after its `*` (settings, `at` …);
    a signature that can't be called that way is said."""
    try:
        signature = inspect.signature(function)
    except (TypeError, ValueError):
        raise ScriptError(path, line, f"{what}()'s arguments can't be read.") from None
    names, asks = [], []
    known = (*settings, *KEYWORDS[what])
    for p in signature.parameters.values():
        if p.kind in (p.VAR_POSITIONAL, p.VAR_KEYWORD):
            raise ScriptError(path, line, f"{what}() takes *{p.name} or **{p.name}; name each parameter instead "
                                          f"({what}({', '.join(takes)}, a, b, ...)), so the fit can show them.")
        if p.kind == p.KEYWORD_ONLY and p.name in known:
            asks.append(p.name)
        elif p.kind == p.KEYWORD_ONLY and p.default is p.empty:
            raise ScriptError(path, line, f"{what}() takes {p.name} after the *, which isn't one of the script's settings "
                                          f"(after the * it may take {', '.join(known)}).")
        elif p.name in settings:
            raise ScriptError(path, line, f"{what}() takes the setting {p.name} as a parameter; write it after a *: "
                                          f"{what}(..., *, {p.name}).")
        if p.kind != p.KEYWORD_ONLY:
            names.append(p.name)
    if len(names) < coordinates:
        raise ScriptError(path, line, f"{what}() takes {', '.join(takes)} first; it takes only "
                                      f"{', '.join(names) or 'nothing'}.")
    return names[coordinates:], tuple(asks)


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
