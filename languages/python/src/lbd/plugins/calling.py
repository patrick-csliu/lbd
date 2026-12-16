"""A plugin's call, one way everywhere: what crosses between LBD and the plugin's process, and what
LBD does to a call before the plugin's function runs.

LBD Viewer's plugin host and worker (`lbd_viewer.plugin_host`, `lbd_viewer.plugin_worker`), its
Explore panel, and the authors' tools (`lbd.plugins.testing`, `lbd plugin check`) all use this
module, so a plugin's own tests see what it sees in LBD Viewer (review 30g #1, #7, #15):

- **The kinds' rules**: `LIMITS` (a call's time limit by kind), `IMPORT_LIMIT` (the first import of
  a module), `START_LIMIT`, `QUIET`, `NO_SETTINGS`, `SUMMARY_KINDS`, `FILE_KINDS`, `DISPLAY_KINDS`
  and `DISPLAY_MAX`.
- **Values across the pipe**: `encode`/`decode` (JSON values, numpy arrays named `{"$array": i}`,
  complex numbers, lbd.plugins' types; anything else is `Unsendable`, saying where it was), and
  `send`/`receive` (one JSON frame, then each array's bytes, or shared memory for big ones).
  Arrays arrive in the plugin's process read-only (`receive(readonly=True)`): a plugin that changes
  its input in place fails in its tests as in LBD.
- **Paths**: an argument may be a `pathlib.Path`; it is sent as text (`paths_as_text`), and a
  converter's or reader's `path` arrives as a `Path` again (`arrived`). A plugin's answer can't
  be a path (it is refused, saying to return text).
- **LBD's preparation** of a call (`prepare`): its parameters checked against the manifest's JSON
  Schemas, each one not given its default (`check_parameters`); an analysis's data cut to each
  range with `x-lbd-crop` (`crop`) and refused when too few or too many points are left
  (`points_problem`).
- **In the plugin's process**: `import_function`, `takes_ctx`, `as_lbd_files` (a converter's or
  reader's datasets, saved by LBD's writer) and `plugin_traceback`.

It imports nothing beyond Python's own modules at the top; numpy is taken from `sys.modules` (a
value can only hold an array once numpy is loaded).
"""

from __future__ import annotations

import os
import sys
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from lbd.io import A_PLUGIN, YOUR_ACTION

# ---- the kinds' rules ----------------------------------------------------------------------------

# The time limit of a call by its contribution's kind (seconds; None: no limit: long work, which
# reports progress with ctx.progress, and LBD notes when it hasn't for QUIET seconds). Operations
# and analyses may declare their own (`seconds`, at most 60 / 300).
LIMITS: Dict[str, Optional[float]] = {
    "operations": 10.0, "analyses": 30.0, "plot_types": 60.0, "converters": None, "exporters": None,
    "actions": None, "commands": None, "file_actions": None, "automations": None, "readers": 60.0,
    "views": 10.0, "inspector_tabs": 10.0, "status_items": 10.0,
    "extractors": 10.0, "value_forms": 10.0, "drawing_additions": 60.0, "axis_formats": 60.0,
    "plot_options": 60.0,
}
IMPORT_LIMIT = 20.0      # seconds the first import of a call's module may take (before its own limit starts)
START_LIMIT = 60.0       # seconds a plugin's process may take to start (warming included)
QUIET = 30.0             # long work says how far it is at least this often (LBD notes it otherwise)
NO_SETTINGS = ("operations", "analyses")       # anything that changes a result is a parameter (05-A5)
SUMMARY_KINDS = ("commands", "file_actions", "actions", "automations")     # may ask for a summary file
FILE_KINDS = ("converters", "readers")         # their datasets come back as .lbd files LBD's writer made
# What the page only shows (a list, a status text, a panel's facts): an answer larger than
# DISPLAY_MAX bytes as JSON (`display_size`) is refused as the plugin's failure.
DISPLAY_KINDS = ("views", "inspector_tabs", "status_items")
DISPLAY_MAX = 256 * 1024
# The data types of lbd.plugins that cross the pipe as {"$type": name, "fields": {...}}
TYPES = ("Grid", "Quantity", "Number", "Curve", "Mark", "Analysis", "Described", "FileResults", "DataValue", "MetaProposal",
         "Count", "OpenWindow")
SMALL = 1 << 20          # arrays up to 1 MB go through the pipe; bigger ones by shared memory


def who(name: str, version: str, title: Optional[str]) -> str:
    """A contribution as messages name it: "<plugin> <version> (<title>)", the title left out when
    it is the plugin's name (usability test #5)."""
    if not title or title == name:
        return f"{name} {version}"
    return f"{name} {version} ({title})"


def limit_of(kind: str, contribution: Any) -> Optional[float]:
    """The time limit of a call of `contribution` (of `kind`): its own `seconds`, else its kind's."""
    return getattr(contribution, "seconds", None) or LIMITS.get(kind, 10.0)


def display_size(value: Any) -> int:
    """An answer's size as the page would get it: bytes of its JSON (arrays as their repr)."""
    import json

    return len(json.dumps(value, default=repr).encode("utf-8"))


# ---- values <-> JSON and arrays ------------------------------------------------------------------


class Unsendable(TypeError):
    """A value that can't cross between LBD and the plugin's process: only JSON values (numbers,
    text, lists, dicts with text keys), numpy arrays and lbd.plugins' types."""

    cause = A_PLUGIN


def encode(value: Any, arrays: List[Any], where: str = "the value") -> Any:
    """`value` as JSON values, its numpy arrays appended to `arrays` and named {"$array": i}.
    Raises Unsendable naming where the value was found."""
    if value is None or isinstance(value, (bool, str, int, float)):
        return value
    if isinstance(value, complex):
        return {"$complex": [value.real, value.imag]}
    np = sys.modules.get("numpy")
    if np is not None:
        if isinstance(value, np.ndarray):
            if isinstance(value, np.ma.MaskedArray):
                raise Unsendable(f"{where} is a masked array, whose mask LBD can't take: fill it "
                                 f"(a.filled(np.nan)) or pass the mask as an array of its own")
            if value.dtype.hasobject:
                raise Unsendable(f"{where} is an array of Python objects; only arrays of numbers, "
                                 f"booleans or text can be passed")
            arrays.append(value)
            return {"$array": len(arrays) - 1}
        if isinstance(value, np.generic):
            return encode(value.item(), arrays, where)
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if not isinstance(k, str):
                raise Unsendable(f"{where} has the key {k!r}; keys must be text")
            out[k] = encode(v, arrays, f"{where}[{k!r}]")
        if any(k.startswith("$") for k in out):
            return {"$dict": out}           # a plugin's own key starting with $ stays its own
        return out
    if isinstance(value, (list, tuple)):
        return [encode(v, arrays, f"{where}[{i}]") for i, v in enumerate(value)]
    name = type(value).__name__
    if name in TYPES and type(value).__module__ == "lbd.plugins.api":
        import dataclasses

        fields = {f.name: encode(getattr(value, f.name), arrays, f"{where}.{f.name}")
                  for f in dataclasses.fields(value)}
        return {"$type": name, "fields": fields}
    if isinstance(value, os.PathLike):
        raise Unsendable(f"{where} is a path ({os.fspath(value)}); LBD takes paths as text: str(path)")
    raise Unsendable(f"{where} is a {type(value).__module__}.{name}, which LBD can't take: "
                     f"use JSON values (numbers, text, lists, dicts), numpy arrays or lbd.plugins' types")


def decode(value: Any, arrays: List[Any]) -> Any:
    """The value `encode` made, with its arrays put back."""
    if isinstance(value, list):
        return [decode(v, arrays) for v in value]
    if not isinstance(value, dict):
        return value
    if "$array" in value and len(value) == 1:
        return arrays[value["$array"]]
    if "$complex" in value and len(value) == 1:
        re, im = value["$complex"]
        return complex(re, im)
    if "$dict" in value and len(value) == 1:
        return {k: decode(v, arrays) for k, v in value["$dict"].items()}
    if "$type" in value and set(value) == {"$type", "fields"}:
        if value["$type"] not in TYPES:
            raise Unsendable(f"unknown type {value['$type']!r}")
        from . import api

        fields = {k: decode(v, arrays) for k, v in value["fields"].items()}
        if isinstance(fields.get("labels"), list):
            fields["labels"] = tuple(fields["labels"])
        return getattr(api, value["$type"])(**fields)
    return {k: decode(v, arrays) for k, v in value.items()}


def paths_as_text(value: Any) -> Any:
    """`value` with every path (`os.PathLike`, in lists and dicts too) as its text: how LBD sends a
    file to a plugin."""
    if isinstance(value, os.PathLike):
        return os.fspath(value)
    if isinstance(value, dict):
        return {k: paths_as_text(v) for k, v in value.items()}
    if isinstance(value, list):
        return [paths_as_text(v) for v in value]
    if isinstance(value, tuple):
        return tuple(paths_as_text(v) for v in value)
    return value


def arrived(kind: str, kwargs: Dict[str, Any]) -> Dict[str, Any]:
    """The arguments as the plugin's function gets them: a converter's or reader's `path` as a
    `pathlib.Path` (plan 30e); every other file stays text."""
    if kind in FILE_KINDS and isinstance(kwargs.get("path"), str):
        from pathlib import Path

        kwargs["path"] = Path(kwargs["path"])
    return kwargs


def attach(name: str) -> Any:
    """Open the shared memory `name` the other side made. Python 3.13+: without tracking it here
    (`track=False`): its maker removes it. Before 3.13 (POSIX) opening it registers it with the
    resource tracker once more; that is harmless, because the plugin's process (spawned) shares the
    viewer's tracker, which holds each name once: the maker's `unlink` unregisters it, and a block
    whose maker was ended before freeing it is removed by the tracker when the viewer ends.
    Unregistering it here would take the maker's registration away (a KeyError on its unlink, and
    a block left in /dev/shm if the viewer is killed)."""
    from multiprocessing import shared_memory

    if sys.version_info >= (3, 13):
        return shared_memory.SharedMemory(name=name, track=False)
    return shared_memory.SharedMemory(name=name)


def dtype_text(dtype: Any) -> Any:
    """A dtype as JSON: its text (`<f8`), or for a structured dtype its fields as numpy's .npy
    files keep them, so the field names come back."""
    np = sys.modules["numpy"]
    return np.lib.format.dtype_to_descr(dtype) if dtype.fields else dtype.str


def dtype_of(text: Any) -> Any:
    """The dtype `dtype_text` wrote (JSON made its tuples lists)."""
    import numpy as np

    if isinstance(text, str):
        return np.dtype(text)

    def field(f: List[Any]) -> Tuple[Any, ...]:     # [name or [title, name], descr, shape?]
        name, descr, *shape = f
        name = tuple(name) if isinstance(name, list) else name
        descr = descr if isinstance(descr, str) else [field(x) for x in descr]
        return (name, descr, tuple(shape[0])) if shape else (name, descr)

    return np.lib.format.descr_to_dtype([field(f) for f in text])


def free(blocks: List[Any]) -> None:
    """Close and remove shared memory this process made (the other side has its copy)."""
    for shm in blocks:
        try:
            shm.close()
            shm.unlink()
        except (FileNotFoundError, OSError, BufferError):
            pass
    blocks.clear()


def _body(message: Dict[str, Any]) -> Any:
    """Where a message's arrays are described: a JSON-RPC message's `params` or `result`, else the
    message itself."""
    if "params" in message:
        return message.get("params")
    if "result" in message:
        return message.get("result")
    return message


def send(conn: Any, message: Dict[str, Any], arrays: Sequence[Any], kept: Optional[List[Any]] = None) -> None:
    """Send one message with its arrays: their descriptions go into its body (key `arrays`), small
    ones follow as raw frames, big ones go into shared memory, appended to `kept` (freed by the
    sender once the other side has copied them). `kept` None: every array through the pipe."""
    import json

    descs, frames = [], []
    for a in arrays:
        np = sys.modules["numpy"]
        a = np.ascontiguousarray(a).reshape(np.shape(a))     # ascontiguousarray makes a 0-d array 1-d
        desc = {"dtype": dtype_text(a.dtype), "shape": list(a.shape)}
        if kept is not None and a.nbytes > SMALL:
            from multiprocessing import shared_memory

            shm = shared_memory.SharedMemory(create=True, size=a.nbytes)
            kept.append(shm)
            np.ndarray(a.shape, a.dtype, buffer=shm.buf)[...] = a
            desc["shm"] = shm.name
        else:
            frames.append(a)
        descs.append(desc)
    if descs:
        _body(message)["arrays"] = descs
    data = json.dumps(message, allow_nan=True).encode("utf-8")
    conn.send_bytes(data)
    for a in frames:                                         # as bytes: also a structured dtype's
        conn.send_bytes(memoryview(a.reshape(-1).view(sys.modules["numpy"].uint8)) if a.nbytes else b"")


def receive(conn: Any, readonly: bool = False) -> Tuple[Dict[str, Any], List[Any], List[str]]:
    """One message, its arrays (copies: the sender may free its memory; `readonly`: as the plugin
    gets them, read-only) and the names of the shared memory they came from (to tell the sender it
    may free them)."""
    import json

    message = json.loads(conn.recv_bytes().decode("utf-8"))
    body = _body(message)
    descs = body.pop("arrays", []) if isinstance(body, dict) else []
    arrays, names = [], []
    if descs:
        import numpy as np
    for desc in descs:
        dtype, shape = dtype_of(desc["dtype"]), tuple(desc["shape"])
        if "shm" in desc:
            shm = attach(desc["shm"])
            try:
                a = np.ndarray(shape, dtype, buffer=shm.buf).copy()
            finally:
                shm.close()
            names.append(desc["shm"])
        else:
            a = np.frombuffer(conn.recv_bytes(), dtype=dtype).reshape(shape)
            a = a.copy() if not readonly else a
        if readonly:
            a.setflags(write=False)
        arrays.append(a)
    return message, arrays, names


# ---- LBD's preparation of a call -----------------------------------------------------------------


class Refused(ValueError):
    """A call LBD doesn't make as asked (a parameter that doesn't fit, too few points left in the
    range): `problems`, each in words."""

    cause = YOUR_ACTION

    def __init__(self, text: str, problems: Sequence[str] = ()):
        super().__init__(text)
        self.problems = list(problems) or [text]


def check_parameters(contribution: Any, given: Mapping[str, Any], settings: Optional[Mapping[str, Any]] = None,
                     setting_schemas: Optional[Mapping[str, Any]] = None) -> Tuple[Dict[str, Any], List[str]]:
    """The parameters LBD hands the contribution's function, and the problems: each one given
    checked against its JSON Schema (one it doesn't declare is a problem), each one not given its
    default (a range: None, all of the data; one without a default is a problem). A choice with
    `x-lbd-choices-from` is checked against its own choices and the items of that setting in
    `settings` (the plugin's values now; none given: its own choices only)."""
    from .schema import validate, with_setting_choices

    declared = with_setting_choices(getattr(contribution, "parameters", None) or {}, settings or {},
                                    setting_schemas or {})
    title = getattr(contribution, "title", None) or getattr(contribution, "name", "it")
    problems: List[str] = []
    out: Dict[str, Any] = {}
    for key, value in given.items():
        if key not in declared:
            known = ", ".join(sorted(declared)) or "it takes none"
            problems.append(f"'{key}' isn't a parameter of {title} ({known})")
        else:
            wrong = validate(value, declared[key], key)
            source = declared[key].get("x-lbd-choices-from")
            if wrong and isinstance(source, str) and isinstance(value, str):
                wrong = [f"'{key}' = {value!r} isn't one of its choices now: its own, and the items of the plugin's "
                         f"setting '{source}' (was it taken out of that setting?)"]
            problems += wrong
            out[key] = value
    for key, schema in declared.items():
        if key not in given:
            if "default" in schema:
                out[key] = schema["default"]
            elif schema.get("x-lbd-kind") == "range":
                out[key] = None                        # a range not given: all
            else:
                problems.append(f"'{key}' is needed ({schema.get('title', key)})")
    return out, problems


def crop(grid: Any, contribution: Any, params: Mapping[str, Any]) -> Any:
    """The grid cut to each range parameter with `x-lbd-crop` (05-A4): only its points from the
    range's low to its high end (both kept)."""
    import dataclasses

    keep = crop_mask(grid.x, contribution, params)
    if keep is not None:
        grid = dataclasses.replace(grid, a=grid.a[:, keep], x=grid.x[keep])
    return grid


def crop_mask(x: Any, contribution: Any, params: Mapping[str, Any]) -> Any:
    """Which points of `x` `crop` keeps (a boolean array), or None when it keeps them all."""
    keep = None
    for key, schema in (getattr(contribution, "parameters", None) or {}).items():
        if schema.get("x-lbd-kind") == "range" and schema.get("x-lbd-crop") and params.get(key) is not None:
            lo, hi = sorted(float(v) for v in params[key])
            here = (x >= lo) & (x <= hi)
            keep = here if keep is None else keep & here
    return keep


NAMED_RESULTS_MAX = 100      # results an analysis with results = "from_function" may name
SUMMARY_MAX = 20             # numbers of an answer's summary


def named_numbers_problem(numbers: Any, what: str = "results", most: int = NAMED_RESULTS_MAX) -> Optional[str]:
    """Why numbers an analysis named itself (`results = "from_function"`, or an answer's
    `summary`) are refused, or None: each an `lbd.plugins.Number` named as a manifest name is
    (lowercase letters, digits and '_', starting with a letter, at most 40 characters), each name
    once, at most `most` of them, `fixed` true or false. Shared by `lbd plugin check` and LBD Viewer."""
    from .api import Number
    from .manifest import NAME_PATTERN

    numbers = list(numbers or ())
    if len(numbers) > most:
        return f"named {len(numbers)} {what}; at most {most}"
    seen = set()
    for n in numbers:
        if not isinstance(n, Number):
            return f"returned {type(n).__name__} among its {what}, not an lbd.plugins.Number"
        if not isinstance(n.name, str) or not NAME_PATTERN.match(n.name):
            return (f"named one of its {what} {n.name!r}: a name is lowercase letters, digits and '_', starting with "
                    f"a letter, at most 40 characters (e.g. 'center')")
        if n.name in seen:
            return f"named two of its {what} {n.name!r}: each name once"
        seen.add(n.name)
        if not isinstance(n.derived, bool):
            return f"gave {n.name} derived = {n.derived!r}; derived is True or False"
        if not isinstance(n.fixed, bool):
            return f"gave {n.name} fixed = {n.fixed!r}; fixed is True or False"
        if not isinstance(n.unit, str):
            return f"gave {n.name} the unit {n.unit!r}; a unit is a text"
    return None


KEPT_WORDS = ("state", "label", "from", "written", "plugin", "version", "value", "curves", "to_check", "failed", "not_done")


def described_problem(answer: Any, contribution: Any) -> Optional[str]:
    """What is wrong with an analysis's `describe` answer, or None: a `Described`, its fields schemas as the
    manifest's (each with a default, and none of LBD's own kinds), for the parameter that takes them."""
    from .api import Described
    from .manifest import NAME_PATTERN
    from .schema import check_schema

    if not isinstance(answer, Described):
        return f"returned {type(answer).__name__}, not an lbd.plugins.Described"
    if answer.input not in ("shown", "complex"):
        return f"gave input = {answer.input!r}; it is \"shown\" or \"complex\""
    if not isinstance(answer.at, bool):
        return f"gave at = {answer.at!r}; it is True or False"
    if not isinstance(answer.fields, Mapping):
        return f"gave fields as {type(answer.fields).__name__}, not a dict {{name: schema}}"
    if answer.fields and described_parameter(contribution) is None:
        return "gave fields, but the analysis has no parameter with x-lbd-kind = \"described\" to take them"
    for name, schema in answer.fields.items():
        if not isinstance(name, str) or not NAME_PATTERN.match(name):
            return f"named a field {name!r}: a name is lowercase letters, digits and '_', starting with a letter"
        problems = check_schema(schema, f"its field {name}")
        if problems:
            return f"gave a field LBD can't show: {problems[0]}"
        if "default" not in schema or any(k in schema for k in ("x-lbd-kind", "x-lbd-choices-from", "x-lbd-show-when")):
            return (f"gave a field LBD can't show: its field {name} needs a 'default', and can't have x-lbd-kind, "
                    "x-lbd-choices-from or x-lbd-show-when")
    return None


def described_parameter(contribution: Any) -> Optional[str]:
    """The name of the analysis's parameter that takes the described fields, if it has one."""
    return next((k for k, s in (getattr(contribution, "parameters", None) or {}).items()
                 if isinstance(s, Mapping) and s.get("x-lbd-kind") == "described"), None)


def described_values_problem(answer: Any, contribution: Any, params: Mapping[str, Any]) -> Optional[str]:
    """What doesn't fit the described fields in what was set for them, or None. A name that isn't a field
    (one of another choice's) is left to the plugin, which leaves it out."""
    from .schema import validate

    given = params.get(described_parameter(contribution) or "") or {}
    for name, schema in answer.fields.items():
        if name in given:
            wrong = validate(given[name], schema, str(schema.get("title") or name))
            if wrong:
                return wrong[0]
    return None


def kept_names_problem(answer: Any) -> Optional[str]:
    """Why the numbers of an analysis with a tab can't be kept in a file under their names, or None: a name
    LBD writes beside them, a summary number's or an `about` word's, or another number's `<name>_error`."""
    names = [n.name for n in answer.numbers]
    summary = [n.name for n in getattr(answer, "summary", ()) or ()]
    about = dict(getattr(answer, "about", None) or {})
    errors = {f"{n}_error" for n in names}
    for n in names:
        if n in KEPT_WORDS or n in about or n in summary or n in errors:
            return f"named a number {n!r}, a name LBD uses for something else beside it in the file: give it another name"
    clash = sorted(set(summary) & ({*KEPT_WORDS, *about} | errors))
    return f"named a summary number {clash[0]!r}, a name LBD uses in the file: give it another name" if clash else None


def same_names_problem(first: Sequence[Tuple[str, str]], numbers: Any) -> Optional[str]:
    """Why an answer's self-named results differ from the run's first answer (`first`: its names
    and units, in order), or None: every answer of a run names the same results in the same units."""
    mine = [(n.name, n.unit) for n in numbers]
    if sorted(x for x, _ in mine) != sorted(x for x, _ in first):
        return (f"named its results {', '.join(x for x, _ in mine) or 'none'}; its first answer named "
                f"{', '.join(x for x, _ in first) or 'none'} (every answer of a run names the same results)")
    units = dict(first)
    for name, unit in mine:
        if unit != units[name]:
            return (f"gave {name} in {unit or 'no unit'!r}; its first answer gave it in {units[name] or 'no unit'!r} "
                    f"(every answer of a run gives a result in the same unit)")
    return None


def points_problem(contribution: Any, grid: Any) -> Tuple[int, Optional[str]]:
    """(the points an analysis gets to work on, why LBD doesn't call it with them or None): fewer
    than its `min_points` with a value, or more than its `max_points`."""
    import numpy as np

    per_trace = getattr(contribution, "per_trace", False)
    points = int(np.isfinite(grid.a[0]).sum()) if per_trace else int(np.isfinite(grid.a).sum())
    title = contribution.title
    if contribution.min_points is not None and points < contribution.min_points:
        return points, (f"{points or 'no'} point{'s' if points != 1 else ''} to work on; {title} needs at least "
                        f"{contribution.min_points}")
    if contribution.max_points is not None and grid.a.shape[1] > contribution.max_points:
        return points, f"{grid.a.shape[1]} points; {title} takes at most {contribution.max_points}: crop the range"
    return points, None


def prepare(kind: str, contribution: Any, args: Mapping[str, Any], settings: Optional[Mapping[str, Any]] = None,
            setting_schemas: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """The arguments of a call as LBD hands them to the plugin's function: paths as text; the
    contribution's parameters among `args` checked (a choice from a setting against `settings`, as
    `check_parameters`) and the missing ones given their defaults (the
    other arguments are LBD's own: a grid, a file, a target); an analysis's grid cut to its
    `x-lbd-crop` ranges, and refused with too few or too many points left. Raises Refused saying
    why the call isn't made (as LBD Viewer refuses it before the plugin runs)."""
    args = paths_as_text(dict(args))
    declared = getattr(contribution, "parameters", None) or {}
    title = getattr(contribution, "title", None) or contribution.name
    params, problems = check_parameters(contribution, {k: v for k, v in args.items() if k in declared},
                                        settings, setting_schemas)
    if problems:
        raise Refused(f"{title} wasn't called: " + "; ".join(problems), problems)
    out = {**args, **params}
    grid = out.get("grid")
    if kind == "analyses" and grid is not None and hasattr(grid, "x"):
        grid = crop(grid, contribution, params)
        _, problem = points_problem(contribution, grid)
        if problem:
            raise Refused(f"{title} wasn't called: {problem}")
        out["grid"] = grid
    return out


# ---- in the plugin's process ---------------------------------------------------------------------


def takes_ctx(function: Any) -> bool:
    """The function takes `ctx` (by name, or **kwargs)."""
    import inspect

    try:
        params = inspect.signature(function).parameters.values()
    except (TypeError, ValueError):
        return False
    return any(p.name == "ctx" or p.kind is inspect.Parameter.VAR_KEYWORD for p in params)


def import_function(ref: str) -> Any:
    """The plugin's function `module:name` (`name` may be dotted), its module imported."""
    import importlib

    module, _, attr = ref.partition(":")
    obj: Any = importlib.import_module(module)
    for part in attr.split("."):
        obj = getattr(obj, part)
    if not callable(obj):
        raise TypeError(f"{ref} is not a function")
    return obj


def plugin_traceback(e: BaseException, *own_files: str) -> str:
    """The traceback without LBD's own frames at its start (`own_files`, and this module's): they
    say nothing about the plugin."""
    import traceback

    own = {__file__, *own_files}
    tb = e.__traceback__
    while tb is not None and tb.tb_frame.f_code.co_filename in own:
        tb = tb.tb_next
    return "".join(traceback.format_exception(type(e), e, tb)).rstrip()


class BadOutput(Exception):
    """A converter's or reader's answer LBD can't save (not datasets, an id of its own, …)."""

    cause = A_PLUGIN


def as_lbd_files(value: Any, temp: str, source: Any, kind: str) -> List[Dict[str, Any]]:
    """A converter's or reader's datasets (lbd.Dataset or Output, or a list or generator of them),
    each saved by LBD's writer into this call's own temporary folder and handed to LBD as the
    file's bytes: [{"name": suggested name or None, "lbd": bytes as a uint8 array, "dated": True
    when the plugin gave no `created` and LBD set the source file's time}]. Only data crosses to
    LBD, never an object of the plugin; LBD reads each file back, adds the note of where it came
    from and writes the new file itself (lbd.plugins.converting). Iterating a generator runs the
    plugin's code: its PluginError, Cancelled and faults are the call's, as for `function()`."""
    import datetime

    import numpy as np

    from . import converting as cv

    try:
        outputs = cv.outputs_of(value, "it", advice=False)
        if kind == "readers" and len(outputs) != 1:
            raise cv.ConvertFailed(f"a reader hands back one dataset, not {len(outputs)}")
        for d, _ in outputs:
            cv.check_dataset(d, "it", advice=False)
    except cv.ConvertFailed as e:
        raise BadOutput(str(e)) from None
    out = []
    for k, (d, name) in enumerate(outputs):
        dated = d.created is None
        if dated and source is not None and os.path.isfile(source):
            d.created = datetime.datetime.fromtimestamp(os.stat(source).st_mtime, datetime.timezone.utc).astimezone()
        path = os.path.join(temp, f"output-{k + 1}.lbd")
        try:
            d.save(path)
        except Exception as e:                           # noqa: BLE001 - the plugin's dataset that can't make a file
            raise BadOutput(f"its dataset {k + 1} can't be saved as an .lbd file: {e}") from None
        with open(path, "rb") as f:
            data = np.frombuffer(f.read(), dtype=np.uint8)
        os.unlink(path)
        out.append({"name": name, "lbd": data, "dated": dated})
    return out
