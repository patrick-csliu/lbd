"""Testing a plugin: the data LBD hands a plugin, and its calls made the way LBD makes them.

A plugin's own tests (and `lbd plugin check`) use this module, so they see what the plugin sees in
LBD Viewer:

    from lbd.plugins.testing import Plugin, context, curve

    def test_the_mean():                               # the function called directly
        from lbd_fit.analysis import mean
        result = mean(curve(), ctx=context())
        assert result.numbers[0].name == "mean"

    def test_the_mean_as_lbd_calls_it():               # in the plugin's own process
        with Plugin("path/to/lbd-fit") as plugin:
            result = plugin.call("analyses/mean", grid=curve())
        assert result.value.numbers[0].name == "mean"

**The data** (`curve`, `traces`, `heatmap`, `complex_traces`, `sample_file`) is made with fixed
numbers: the same every time. Each grid is what Explore hands an operation or analysis (traces ×
points, with their labels and units); `sample_file` writes an `.lbd` file holding such values (for
file actions, exporters, drawing).

**`context`** makes the `Context` a call gets (settings, a temporary and a cache folder, a seed);
outside LBD its progress reports and rows do nothing and its warnings are Python warnings.

**`Plugin(...).call(...)`** runs one contribution as LBD's worker does: in a Python process of its
own (one per `Plugin`, started on the first call and started again after a crash or a time limit),
the arguments and the answer crossing between the processes as JSON values and arrays (so an answer
LBD can't take fails here too), the plugin's settings (its defaults, or those given) in the
context, except for operations and analyses, which get none (anything that changes a result is a
parameter). Its parameters are checked against the manifest as LBD checks them (a wrong value is a
ValueError; one not given gets the manifest's default). The kind's time limit applies (`LIMITS`;
work without a limit must report progress at least every 30 s). A `PluginError` the plugin raises is raised again here with its words; any other
failure raises `CallFailed`, saying what went wrong. A converter's or reader's datasets come back
as `.lbd` files LBD's writer made (`Called.files`) and the datasets read back from them.

What LBD Viewer adds that this doesn't: its file watcher (a plugin may not change a measurement
file; `lbd plugin check` looks at the files it gave instead), its log and its Jobs. The call's own
log lines and printed lines come back in `Called.lines`.

This module imports nothing heavy until it is used; a plugin's process imports `lbd.plugins.api`,
numpy and matplotlib before the plugin, as LBD's worker does.
"""

from __future__ import annotations

import json
import os
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple, Union

from lbd.io import A_PLUGIN

from .api import Context, Grid, PluginError, Quantity

# The time limit of a call by its contribution's kind, in seconds, as LBD Viewer's (None: no limit,
# but the call must report progress at least every QUIET seconds). An operation or analysis may
# declare its own (`seconds`).
LIMITS: Dict[str, Optional[float]] = {
    "operations": 10.0, "analyses": 30.0, "plot_types": 60.0, "converters": None, "exporters": None,
    "actions": None, "commands": None, "file_actions": None, "automations": None, "readers": 60.0,
    "views": 10.0, "library_sections": 10.0, "inspector_tabs": 10.0, "status_items": 10.0,
    "extractors": 10.0, "value_forms": 10.0, "drawing_additions": 60.0, "axis_formats": 60.0,
    "plot_options": 60.0,
}
QUIET = 30.0                    # seconds a call without a limit may go without reporting progress
START_LIMIT = 60.0              # seconds the plugin's process may take to start
NO_SETTINGS = ("operations", "analyses")       # they never read settings (05-A5)
SUMMARY_KINDS = ("commands", "file_actions", "actions", "automations")   # may ask for a summary file
FILE_KINDS = ("converters", "readers")         # their datasets come back as .lbd files
TYPES = ("Grid", "Quantity", "Number", "Curve", "Mark", "Analysis", "FileResults", "MetaProposal")
LOCAL_NAMES = ("localhost", "127.0.0.1", "::1", "0.0.0.0")

__all__ = ["Plugin", "Called", "CallFailed", "context", "curve", "traces", "heatmap", "complex_traces",
           "sample_file", "LIMITS"]


# ---- the data a plugin is handed -----------------------------------------------------------------

POINTS = 201                     # points per trace of the grids below


def _bell(x, centre: float, width: float, height: float = 2.0, level: float = 0.5, noise: float = 0.01,
          seed: int = 1):
    import numpy as np

    sigma = width / (2 * np.sqrt(2 * np.log(2)))
    y = level + height * np.exp(-0.5 * ((x - centre) / sigma) ** 2)
    return y + noise * np.random.default_rng(seed).standard_normal(np.shape(x))


def curve() -> Grid:
    """One trace: a bell 0.5 s wide at half its height, 2 V above a level of 0.5 V, at 3 s of a time
    from 0 to 6 s (201 points), with a little noise. What a per-trace analysis is handed."""
    import numpy as np

    x = np.linspace(0.0, 6.0, POINTS)
    return Grid(a=_bell(x, 3.0, 0.5)[None, :], x=x, value=Quantity("Signal", "V"), xq=Quantity("Time", "s"),
                labels=("Signal",))


def traces(n: int = 3) -> Grid:
    """`n` traces of the bell of `curve`, its centre moving by 0.25 s from trace to trace, over a
    repeat number 1…n: what an operation is handed on a curve plot of a series."""
    import numpy as np

    x = np.linspace(0.0, 6.0, POINTS)
    a = np.array([_bell(x, 2.75 + 0.25 * k, 0.5, seed=k + 1) for k in range(n)])
    return Grid(a=a, x=x, value=Quantity("Signal", "V"), xq=Quantity("Time", "s"),
                t=np.arange(1.0, n + 1.0), tq=Quantity("Repeat"), labels=tuple(f"Repeat = {k + 1}" for k in range(n)))


def heatmap() -> Grid:
    """A map: 21 traces over a field from 0 to 1 T, each a bell over time whose centre moves with
    the field: what a heat map's operation or analysis is handed."""
    import numpy as np

    x = np.linspace(0.0, 6.0, POINTS)
    t = np.linspace(0.0, 1.0, 21)
    a = np.array([_bell(x, 2.0 + 2.0 * b, 0.5, seed=k + 1) for k, b in enumerate(t)])
    return Grid(a=a, x=x, value=Quantity("Signal", "V"), xq=Quantity("Time", "s"), t=t, tq=Quantity("Field", "T"),
                labels=tuple(f"Field = {b:g} T" for b in t), kind="heatmap")


def complex_traces(n: int = 3, form: str = "abs") -> Grid:
    """`n` traces of complex values (a circle in the complex plane, its radius the bell of
    `traces`), as stored: what a contribution with `input = "complex"` is handed; `form` is the
    form Explore shows them in."""
    import numpy as np

    g = traces(n)
    phase = np.linspace(0.0, 2 * np.pi, POINTS)
    return Grid(a=g.a * np.exp(1j * phase)[None, :], x=g.x, value=Quantity("Response", "V"), xq=g.xq, t=g.t,
                tq=g.tq, labels=g.labels, form=form)


def sample_file(folder: Union[str, Path], name: str = "sample.lbd") -> Path:
    """Write an `.lbd` file with values of each common shape into `folder` and return its path:
    `signal` (repeat × time, V: the traces of `traces`), `trace` (time, V: the bell of `curve`),
    `response` (repeat × time, complex), `map` (field × time, V: `heatmap`'s) and `temperature`
    (a single number, K)."""
    import lbd

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    g, m, z = traces(), heatmap(), complex_traces()
    d = lbd.Dataset(title="LBD's sample file for plugin tests", description="Made by lbd.plugins.testing.")
    d.add_axis("repeat", g.t, label="Repeat")
    d.add_axis("time", g.x, unit="s", label="Time")
    d.add_axis("field", m.t, unit="T", label="Field")
    d.add_value("signal", g.a, axes=["repeat", "time"], unit="V", label="Signal")
    d.add_value("trace", curve().a[0], axes="time", unit="V", label="Trace")
    d.add_value("response", z.a, axes=["repeat", "time"], unit="V", label="Response")
    d.add_value("map", m.a, axes=["field", "time"], unit="V", label="Map")
    d.add_value("temperature", 0.02, unit="K", label="Temperature")
    return Path(d.save(folder / name))


def context(plugin_id: str = "lbd-test", plugin_version: str = "0.0.0", *, settings: Optional[Mapping[str, Any]] = None,
            seed: Optional[int] = None, temp_dir: Optional[Union[str, Path]] = None,
            cache_dir: Optional[Union[str, Path]] = None) -> Context:
    """A `Context` as LBD makes one for a call: the plugin's id and version, this LBD's version,
    its `settings` (read-only), `seed` (for `ctx.rng`), a temporary and a cache folder. Progress
    reports and rows do nothing; `ctx.warn` gives a Python warning (a `PluginWarning`)."""
    from .version import lbd_version

    return Context(plugin_id=plugin_id, plugin_version=plugin_version, lbd_version=lbd_version(),
                   settings=settings, seed=seed, temp_dir=None if temp_dir is None else Path(temp_dir),
                   cache_dir=None if cache_dir is None else Path(cache_dir))


# ---- values across the pipe: JSON values and arrays, as LBD's worker sends them -------------------


class Unsendable(TypeError):
    """A value that can't cross between LBD and the plugin's process: only JSON values (numbers,
    text, lists, dicts with text keys), numpy arrays and lbd.plugins' types."""
    cause = A_PLUGIN


def encode(value: Any, arrays: List[Any], where: str = "the value") -> Any:
    """`value` as JSON values, its numpy arrays appended to `arrays` (named {"$array": i}), as LBD's
    worker does it. Raises Unsendable naming where the value was found."""
    import dataclasses

    import numpy as np

    if value is None or isinstance(value, (bool, str, int, float)):
        return value
    if isinstance(value, complex):
        return {"$complex": [value.real, value.imag]}
    if isinstance(value, np.ndarray):
        if isinstance(value, np.ma.MaskedArray):
            raise Unsendable(f"{where} is a masked array, whose mask LBD can't take: fill it (a.filled(np.nan)) "
                             f"or pass the mask as an array of its own")
        if value.dtype.hasobject:
            raise Unsendable(f"{where} is an array of Python objects; only arrays of numbers, booleans or text can "
                             f"be passed")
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
        return {"$dict": out} if any(k.startswith("$") for k in out) else out
    if isinstance(value, (list, tuple)):
        return [encode(v, arrays, f"{where}[{i}]") for i, v in enumerate(value)]
    name = type(value).__name__
    if name in TYPES and type(value).__module__ == "lbd.plugins.api":
        return {"$type": name, "fields": {f.name: encode(getattr(value, f.name), arrays, f"{where}.{f.name}")
                                          for f in dataclasses.fields(value)}}
    if isinstance(value, Path):
        raise Unsendable(f"{where} is a path ({value}); pass it as text: str(path)")
    raise Unsendable(f"{where} is a {type(value).__module__}.{name}, which LBD can't take: use JSON values "
                     f"(numbers, text, lists, dicts), numpy arrays or lbd.plugins' types")


def decode(value: Any, arrays: List[Any]) -> Any:
    """The value `encode` made, with its arrays put back."""
    from . import api

    if isinstance(value, list):
        return [decode(v, arrays) for v in value]
    if not isinstance(value, dict):
        return value
    if set(value) == {"$array"}:
        return arrays[value["$array"]]
    if set(value) == {"$complex"}:
        return complex(*value["$complex"])
    if set(value) == {"$dict"}:
        return {k: decode(v, arrays) for k, v in value["$dict"].items()}
    if set(value) == {"$type", "fields"}:
        if value["$type"] not in TYPES:
            raise Unsendable(f"unknown type {value['$type']!r}")
        fields = {k: decode(v, arrays) for k, v in value["fields"].items()}
        if isinstance(fields.get("labels"), list):
            fields["labels"] = tuple(fields["labels"])
        return getattr(api, value["$type"])(**fields)
    return {k: decode(v, arrays) for k, v in value.items()}


def _send(conn: Any, message: Dict[str, Any], arrays: Sequence[Any] = ()) -> None:
    """One message as a JSON frame, then each array's bytes (its dtype and shape in the message)."""
    import numpy as np

    plain = [np.ascontiguousarray(a).reshape(np.shape(a)) for a in arrays]
    message = dict(message, arrays=[{"dtype": np.lib.format.dtype_to_descr(a.dtype), "shape": list(a.shape)}
                                    for a in plain])
    conn.send_bytes(json.dumps(message, allow_nan=True).encode("utf-8"))
    for a in plain:
        conn.send_bytes(a.reshape(-1).view(np.uint8).tobytes() if a.nbytes else b"")


def _receive(conn: Any) -> Tuple[Dict[str, Any], List[Any]]:
    import numpy as np

    message = json.loads(conn.recv_bytes().decode("utf-8"))
    arrays = []
    for desc in message.pop("arrays", []):
        descr = desc["dtype"]
        if isinstance(descr, list):                      # a structured dtype: JSON made its tuples lists
            descr = [tuple(tuple(x) if isinstance(x, list) and i == 0 else x for i, x in enumerate(f)) for f in descr]
        dtype = np.lib.format.descr_to_dtype(descr)
        arrays.append(np.frombuffer(conn.recv_bytes(), dtype=dtype).reshape(desc["shape"]).copy())
    return message, arrays


# ---- inside the plugin's process -----------------------------------------------------------------


def _local(host: Any) -> bool:
    """This computer (loopback, localhost): never the internet."""
    import ipaddress

    name = str(host).lower().strip("[]")
    if name in LOCAL_NAMES or name.endswith(".localhost"):
        return True
    try:
        address = ipaddress.ip_address(name.split("%", 1)[0])
    except ValueError:
        return False
    return address.is_loopback or address.is_unspecified


class _Seen:
    """What the plugin's code did that LBD looks at, noted by an audit hook: files opened for
    writing, files opened at all (a plugin's settings file), connections to other computers,
    programs started. `on` is off while LBD's own code runs (warming up, sending)."""

    def __init__(self) -> None:
        self.on = False
        self.clear()

    def clear(self) -> None:
        self.written: List[str] = []
        self.opened: List[str] = []
        self.hosts: List[str] = []
        self.programs: List[str] = []

    def audit(self, event: str, args: tuple) -> None:
        if not self.on:
            return
        try:
            if event == "open" and args and isinstance(args[0], (str, bytes, os.PathLike)):
                path = os.fsdecode(args[0])
                mode, flags = (args[1] if len(args) > 1 else "r"), (args[2] if len(args) > 2 else 0)
                writes = (isinstance(mode, str) and any(c in mode for c in "wax+")) or \
                         bool((flags or 0) & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC))
                self.opened.append(path)
                if writes and "__pycache__" not in path:
                    self.written.append(path)
            elif event == "socket.connect" and len(args) > 1 and isinstance(args[1], tuple) and args[1]:
                if not _local(args[1][0]):
                    self.hosts.append(str(args[1][0]))
            elif event == "socket.getaddrinfo" and args and args[0] is not None:
                host = os.fsdecode(args[0]) if isinstance(args[0], bytes) else str(args[0])
                if not _local(host):
                    self.hosts.append(host)
            elif event in ("subprocess.Popen", "os.system", "os.posix_spawn", "os.spawn", "os.startfile", "os.exec"):
                self.programs.append(str(args[1] if event == "subprocess.Popen" and len(args) > 1 else args[0])[:200])
        except Exception:                                # noqa: BLE001 - noting must never break the plugin
            pass


class _WatchedSettings(Mapping):
    """The settings an operation or analysis gets: none, and every look at them noted (05-A5)."""

    def __init__(self, seen: List[str]):
        self._seen = seen

    def __getitem__(self, key: str) -> Any:
        self._seen.append(str(key))
        raise KeyError(key)

    def get(self, key: str, default: Any = None) -> Any:
        self._seen.append(str(key))
        return default

    def __contains__(self, key: object) -> bool:
        self._seen.append(str(key))
        return False

    def __iter__(self):
        self._seen.append("(every setting)")
        return iter(())

    def __len__(self) -> int:
        self._seen.append("(how many settings)")
        return 0


class _Lines:
    """Printed text, line by line, into the call's lines."""

    def __init__(self, lines: List[str], name: str):
        self.lines, self.name, self.part = lines, name, ""

    def write(self, text: str) -> int:
        self.part += text
        while "\n" in self.part:
            line, self.part = self.part.split("\n", 1)
            self.lines.append(f"{self.name}: {line}")
        return len(text)

    def flush(self) -> None:
        if self.part:
            self.lines.append(f"{self.name}: {self.part}")
            self.part = ""

    def isatty(self) -> bool:
        return False


def _takes_ctx(function: Any) -> bool:
    import inspect

    try:
        params = inspect.signature(function).parameters.values()
    except (TypeError, ValueError):
        return False
    return any(p.name == "ctx" or p.kind is inspect.Parameter.VAR_KEYWORD for p in params)


def _import(ref: str) -> Any:
    import importlib

    module, _, attr = ref.partition(":")
    obj: Any = importlib.import_module(module)
    for part in attr.split("."):
        obj = getattr(obj, part)
    if not callable(obj):
        raise TypeError(f"{ref} is not a function")
    return obj


def _traceback(e: BaseException) -> str:
    """The traceback without this module's own frames."""
    import traceback

    tb = e.__traceback__
    while tb is not None and tb.tb_frame.f_code.co_filename == __file__:
        tb = tb.tb_next
    return "".join(traceback.format_exception(type(e), e, tb)).rstrip()


def _found_in_child(setup: Dict[str, Any]) -> Any:
    from .discovery import in_development_folder, in_environment

    if setup["source"] == "development":
        return next(f for f in in_development_folder(setup["folder"]) if f.id == setup["id"])
    return next(f for f in in_environment() if f.id == setup["id"])


def _serve(conn: Any, setup: Dict[str, Any]) -> None:
    """The plugin's process: LBD's usual modules loaded first (as the worker's warm-up), then each
    request answered: "call" (a contribution's function), "import" (the modules its manifest names,
    one by one, noting what each did when imported) and "draw" (a figure using one of its drawing
    parts, drawn with lbd.plot)."""
    import logging
    import warnings

    import matplotlib

    matplotlib.use("Agg")
    import numpy  # noqa: F401

    import lbd.plot.render  # noqa: F401

    seen = _Seen()
    sys.addaudithook(seen.audit)
    if setup.get("path_entry"):
        sys.path.insert(0, setup["path_entry"])
    try:
        os.chdir(setup["scratch"])                       # never the folder `lbd plugin check` was started in
    except OSError:
        pass
    lines: List[str] = []
    handler = logging.Handler()
    handler.emit = lambda r: lines.append(f"{r.levelname.capitalize()}: {r.getMessage()}")   # type: ignore[method-assign]
    logger = logging.getLogger("lbd.plugins")
    logger.addHandler(handler)
    logger.setLevel(1)
    out, err = sys.stdout, sys.stderr
    _send(conn, {"ready": True})
    while True:
        try:
            request, arrays = _receive(conn)
        except (EOFError, OSError):
            return
        if request.get("end"):
            return
        lines.clear()
        seen.clear()
        settings_read: List[str] = []
        caught: List[Any] = []
        sys.stdout, sys.stderr = _Lines(lines, "printed"), _Lines(lines, "printed to stderr")
        answer: Dict[str, Any] = {}
        answer_arrays: List[Any] = []
        try:
            what = request["what"]
            if what == "import":
                answer = _import_modules(request["modules"], seen, lines)
            elif what == "draw":
                with warnings.catch_warnings(record=True) as caught:
                    warnings.simplefilter("always")
                    seen.on = True
                    try:
                        answer = _draw(setup, request)
                    finally:
                        seen.on = False
            else:
                answer, answer_arrays, caught = _call(conn, setup, request, arrays, seen, settings_read)
        except BaseException as e:                       # noqa: BLE001 - said to the caller, named
            answer = {"error": "fault", "message": f"{type(e).__name__}: {e}", "traceback": _traceback(e)}
        finally:
            seen.on = False
            for s in (sys.stdout, sys.stderr):
                if isinstance(s, _Lines):
                    s.flush()
            sys.stdout, sys.stderr = out, err
        from .api import PluginWarning

        answer.update(lines=list(lines), written=seen.written, hosts=sorted(set(seen.hosts)),
                      programs=seen.programs, settings_read=settings_read,
                      settings_file=[p for p in seen.opened if _is_settings_file(p, setup["id"])],
                      warnings=[str(w.message) if issubclass(w.category, PluginWarning)
                                else f"{w.category.__name__}: {w.message}" for w in caught]
                      + answer.get("warnings", []), done=True)
        try:
            _send(conn, answer, answer_arrays)
        except Unsendable as e:
            _send(conn, {"error": "bad result", "message": str(e), "done": True})


def _is_settings_file(path: str, plugin_id: str) -> bool:
    """A plugin's settings file as LBD Viewer keeps it: `<settings folder>/plugins/<id>.json`."""
    p = Path(path)
    return p.name == f"{plugin_id}.json" and p.parent.name == "plugins"


def _call(conn: Any, setup: Dict[str, Any], request: Dict[str, Any], arrays: List[Any], seen: _Seen,
          settings_read: List[str]) -> Tuple[Dict[str, Any], List[Any], List[Any]]:
    import shutil
    import tempfile
    import warnings

    from . import api

    kind = request["kind"]
    try:
        function = _import(request["function"])
    except BaseException as e:                           # noqa: BLE001 - its failure to load, named
        return ({"error": "load", "message": f"importing {request['function']} failed: {type(e).__name__}: {e}",
                 "traceback": _traceback(e)}, [], [])
    temp = tempfile.mkdtemp(prefix="call-", dir=setup["scratch"])

    def progress(done: float, total: float, text: str) -> None:
        _send(conn, {"progress": [done, total, text]})

    rows: List[List[str]] = []
    summaries: List[Dict[str, Any]] = []
    warned: List[str] = []                               # ctx.warn: shown with the plugin's name in LBD
    ctx = api.Context(plugin_id=setup["id"], plugin_version=setup["version"], lbd_version=setup["lbd_version"],
                      settings=request.get("settings") or {}, temp_dir=Path(temp), cache_dir=Path(setup["cache"]),
                      on_progress=progress, on_warn=warned.append, cancelled=None,
                      on_row=lambda item, status, text: rows.append([item, status, text]),
                      on_summary=(lambda r, name: summaries.append({"name": name, "rows": r}))
                      if kind in SUMMARY_KINDS else None,
                      seed=request.get("seed"))
    if kind in NO_SETTINGS:
        ctx.settings = _WatchedSettings(settings_read)
    kwargs = decode(request.get("args") or {}, arrays)
    if kind in FILE_KINDS and isinstance(kwargs.get("path"), str):
        kwargs["path"] = Path(kwargs["path"])
    if _takes_ctx(function):
        kwargs["ctx"] = ctx
    out_arrays: List[Any] = []
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        seen.on = True
        try:
            value = function(**kwargs)
            if kind in FILE_KINDS and request.get("files", True):
                value = _as_lbd_files(value, temp, kwargs.get("path"), kind)
            answer: Dict[str, Any] = {"value": encode(value, out_arrays, "its answer")}
        except Unsendable as e:
            answer = {"error": "bad result", "message": str(e)}
        except _BadOutput as e:
            answer = {"error": "bad result", "message": str(e)}
        except api.PluginError as e:
            answer = {"error": "error", "message": str(e)}
        except api.Cancelled as e:
            answer = {"error": "cancelled", "message": str(e) or "stopped"}
        except BaseException as e:                       # noqa: BLE001 - a fault in the plugin, named
            answer = {"error": "fault", "message": f"{type(e).__name__}: {e}", "traceback": _traceback(e)}
        finally:
            seen.on = False
            shutil.rmtree(temp, ignore_errors=True)
    if "error" not in answer:
        try:
            answer["summaries"] = encode(summaries, out_arrays, "ctx.save_summary's rows")
        except Unsendable as e:
            answer = {"error": "bad result", "message": str(e)}
    answer.update(rows=rows, warnings=warned)
    return answer, out_arrays, list(caught)


class _BadOutput(Exception):
    """A converter's or reader's answer LBD can't save."""
    cause = A_PLUGIN


def _as_lbd_files(value: Any, temp: str, source: Any, kind: str) -> List[Dict[str, Any]]:
    """A converter's or reader's datasets, each saved by LBD's writer and handed back as the file's
    bytes, as LBD's worker does: [{"name": suggested name or None, "lbd": bytes as a uint8 array}]."""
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
        raise _BadOutput(str(e)) from None
    out = []
    for k, (d, name) in enumerate(outputs):
        if d.created is None and source is not None and os.path.isfile(source):
            d.created = datetime.datetime.fromtimestamp(os.stat(source).st_mtime, datetime.timezone.utc).astimezone()
        path = os.path.join(temp, f"output-{k + 1}.lbd")
        try:
            d.save(path)
        except Exception as e:                           # noqa: BLE001 - the plugin's dataset that can't make a file
            raise _BadOutput(f"its dataset {k + 1} can't be saved as an .lbd file: {e}") from None
        with open(path, "rb") as f:
            out.append({"name": name, "lbd": np.frombuffer(f.read(), dtype=np.uint8)})
        os.unlink(path)
    return out


def _import_modules(modules: Sequence[str], seen: _Seen, lines: List[str]) -> Dict[str, Any]:
    """Each module imported in turn, noting what it did while importing: printed lines, files
    written, connections, programs and threads it started, and how long it took."""
    import importlib
    import threading

    report = []
    for module in modules:
        before_threads = set(threading.enumerate())
        lines.clear()
        seen.clear()
        started = time.perf_counter()
        error = None
        seen.on = True
        try:
            importlib.import_module(module)
        except BaseException as e:                       # noqa: BLE001 - the plugin's own failure, named
            error = {"message": f"{type(e).__name__}: {e}", "traceback": _traceback(e)}
        finally:
            seen.on = False
        for s in (sys.stdout, sys.stderr):
            if isinstance(s, _Lines):
                s.flush()
        threads = [t.name for t in threading.enumerate() if t not in before_threads and t.is_alive()]
        report.append({"module": module, "seconds": time.perf_counter() - started, "error": error,
                       "printed": list(lines), "written": list(seen.written), "hosts": sorted(set(seen.hosts)),
                       "programs": list(seen.programs), "threads": threads})
    lines.clear()
    seen.clear()
    return {"value": report}


def _draw(setup: Dict[str, Any], request: Dict[str, Any]) -> Dict[str, Any]:
    """A figure of the sample file whose view uses the plugin's drawing part `request["name"]` of
    kind `request["kind"]`, drawn with lbd.plot as a script does after `lbd.plugins.use`."""
    import io

    import matplotlib.pyplot as plt

    import lbd
    import lbd.plot as lp

    from . import using

    if setup["id"] not in using._USED:                   # as lbd.plugins.use, for any place the plugin is in
        found = _found_in_child(setup)
        from .manifest import DRAWING_KINDS

        for kind in DRAWING_KINDS:
            for c in getattr(found.manifest.contributions, kind):
                using._HOOKS[f"{kind}/{found.id}:{c.name}"] = using._load(found, c.function)
        using._USED[found.id] = found
        using.register_parts(found)
    d = lbd.load(request["file"])
    d.plot = request["view"]
    fig = lp.plot(d)
    try:
        svg = io.BytesIO()
        fig.savefig(svg, format="svg")
    finally:
        plt.close(fig)
    return {"value": {"svg_bytes": len(svg.getvalue())}}


# ---- in the caller's process ---------------------------------------------------------------------


def _parameters(contribution: Any, args: Mapping[str, Any]) -> Dict[str, Any]:
    """The contribution's parameters (its manifest's `parameters`) as LBD Viewer hands them: each
    given one checked against its JSON Schema, one not given its default (a range: None, all);
    ValueError naming every problem. Other arguments (the grid, a path) are LBD's own."""
    from .schema import validate

    problems, out = [], {}
    for key, schema in (getattr(contribution, "parameters", None) or {}).items():
        if key in args:
            problems += validate(args[key], schema, key)
        elif "default" in schema:
            out[key] = schema["default"]
        elif schema.get("x-lbd-kind") == "range":
            out[key] = None
        else:
            problems.append(f"'{key}' is needed ({schema.get('title', key)})")
    if problems:
        raise ValueError(f"{contribution.title} wasn't called: " + "; ".join(problems))
    return out


class CallFailed(Exception):
    """A call that didn't give an answer, other than the plugin's own `PluginError`: `kind` says
    how ("fault": an exception in the plugin, with its `traceback`; "load": importing its module
    failed; "timeout"; "crash": its process ended; "bad result": an answer LBD can't take;
    "cancelled"), the message says what happened."""
    cause = A_PLUGIN

    def __init__(self, kind: str, message: str, traceback: str = "", lines: Sequence[str] = ()):
        super().__init__(message)
        self.kind = kind
        self.traceback = traceback
        self.lines = list(lines)


@dataclass
class Called:
    """A call's answer and what was seen while it ran.

    - `value`: what the function returned, after the trip between the processes (a converter's or
      reader's: the datasets read back from `files`);
    - `files`: a converter's or reader's `.lbd` files, written by LBD's writer (kept until the
      `Plugin` is closed);
    - `warnings`: its `ctx.warn` texts and the warnings raised while it ran;
    - `lines`: its log lines (`log.info(...)`, as "Info: …") and what it printed;
    - `progress`: its progress reports `(done, total, text)`; `rows`: its `ctx.row` items;
    - `summaries`: the summary files it asked for (`ctx.save_summary`), not written;
    - `seconds`: how long it took;
    - what LBD looks at: `settings_read` (settings an operation or analysis looked at: it gets none),
      `settings_file` (a settings file it opened), `hosts` (other computers it connected to),
      `programs` (programs it started), `written` (files it opened for writing).
    """
    value: Any = None
    files: List[Path] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    lines: List[str] = field(default_factory=list)
    progress: List[Tuple[float, float, str]] = field(default_factory=list)
    rows: List[Tuple[str, str, str]] = field(default_factory=list)
    summaries: List[Dict[str, Any]] = field(default_factory=list)
    seconds: float = 0.0
    settings_read: List[str] = field(default_factory=list)
    settings_file: List[str] = field(default_factory=list)
    hosts: List[str] = field(default_factory=list)
    programs: List[str] = field(default_factory=list)
    written: List[str] = field(default_factory=list)


def _file_name(name: Any) -> str:
    """A converter's suggested name as a file name here (`converted` without one)."""
    text = "".join("_" if c in r'\/:*?"<>|' else c for c in str(name or "")).strip(" .")
    return text or "converted"


class Plugin:
    """A plugin to call as LBD calls it: `where` is its project folder (with `pyproject.toml`, the
    way `lbd-view --plugin-dev` loads it) or the id of a plugin installed in this Python. Its calls
    run in a process of its own, started on the first call; close it (or use `with`) to end it.

    `found` is what LBD found (`lbd.plugins.Found`: id, version, manifest, and `error` when it
    can't be used: then `call` raises CallFailed with that reason)."""

    def __init__(self, where: Union[str, Path], *, cache_dir: Optional[Union[str, Path]] = None):
        import tempfile

        from .discovery import in_development_folder, in_environment

        if isinstance(where, Path) or os.path.isdir(str(where)) or not str(where).startswith("lbd-"):
            folder = Path(where).resolve()
            candidates = in_development_folder(folder)
            self.source, self.folder = "development", folder
        else:
            candidates = [f for f in in_environment() if f.id == str(where)]
            if not candidates:
                raise LookupError(f"{where} isn't installed in this Python ({sys.executable}); give its project "
                                  f"folder instead, or install it")
            self.source, self.folder = "environment", None
        self.found = candidates[0]
        self._scratch = Path(tempfile.mkdtemp(prefix=f"lbd-plugin-test-{self.found.id}-"))
        self._cache = Path(cache_dir) if cache_dir is not None else self._scratch / "cache"
        self._cache.mkdir(parents=True, exist_ok=True)
        self._process: Any = None
        self._conn: Any = None
        self._outputs = 0

    def __enter__(self) -> "Plugin":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    def __repr__(self) -> str:
        return f"Plugin({self.found})"

    @property
    def manifest(self) -> Any:
        """Its manifest (`lbd.plugins.Manifest`)."""
        if self.found.manifest is None:
            raise CallFailed("load", self.found.error or f"{self.found}: its manifest can't be read")
        return self.found.manifest

    # -- its process

    def _start(self) -> None:
        import multiprocessing

        from .version import lbd_version

        if self.found.error is not None:
            raise CallFailed("load", self.found.error)
        setup = {"id": self.found.id, "version": self.found.version, "lbd_version": lbd_version(),
                 "path_entry": str(self.found.path_entry) if self.found.path_entry else None,
                 "source": self.source, "folder": str(self.folder) if self.folder else None,
                 "scratch": str(self._scratch), "cache": str(self._cache)}
        ctx = multiprocessing.get_context("spawn")
        parent, child = ctx.Pipe()
        self._process = ctx.Process(target=_serve, args=(child, setup), daemon=True,
                                    name=f"lbd-plugin-test-{self.found.id}")
        self._process.start()
        child.close()
        self._conn = parent
        if not parent.poll(START_LIMIT):
            self._end()
            raise CallFailed("crash", f"{self.found}: its process didn't start within {START_LIMIT:g} s")
        try:
            _receive(parent)
        except (EOFError, OSError):
            code = self._end()
            raise CallFailed("crash", f"{self.found}: its process ended while starting (exit code {code})") from None

    def _end(self) -> Optional[int]:
        """End its process (at once: a call that ran over its time, or a crash). Its exit code."""
        p, self._process = self._process, None
        if self._conn is not None:
            self._conn.close()
            self._conn = None
        if p is None:
            return None
        if p.is_alive():
            p.terminate()
        p.join(5)
        if p.is_alive():
            p.kill()
            p.join(5)
        return p.exitcode

    def close(self) -> None:
        """End its process and delete what its calls left (a converter's files included)."""
        import shutil

        if self._conn is not None and self._process is not None and self._process.is_alive():
            try:
                _send(self._conn, {"end": True})
                self._process.join(5)
            except (OSError, ValueError):
                pass
        self._end()
        shutil.rmtree(self._scratch, ignore_errors=True)

    def _ask(self, request: Dict[str, Any], arrays: Sequence[Any], limit: Optional[float], what: str,
             on_progress: Any = None) -> Tuple[Dict[str, Any], List[Any]]:
        """Send a request and wait for its answer: at most `limit` seconds (None: as long as it
        reports progress at least every QUIET seconds)."""
        if self._process is None or not self._process.is_alive():
            self._end()
            self._start()
        _send(self._conn, request, arrays)
        deadline = None if limit is None else time.monotonic() + limit
        last = time.monotonic()
        while True:
            left = (deadline if deadline is not None else last + QUIET) - time.monotonic()
            if not self._conn.poll(max(0.0, left)):
                self._end()
                if limit is None:
                    raise CallFailed("timeout", f"{what}: said nothing for {QUIET:g} s (long work reports progress with "
                                                f"ctx.progress at least every {QUIET:g} s); its process was ended")
                raise CallFailed("timeout", f"{what}: took longer than its time limit of {limit:g} s; its process was "
                                            f"ended")
            try:
                message, answer_arrays = _receive(self._conn)
            except (EOFError, OSError):
                code = self._end()
                raise CallFailed("crash", f"{what}: the plugin's process ended unexpectedly (exit code {code})") from None
            if "progress" in message:
                last = time.monotonic()
                if on_progress is not None:
                    on_progress(tuple(message["progress"]))
                continue
            return message, answer_arrays

    # -- calls

    def call(self, contribution: str, *, settings: Optional[Mapping[str, Any]] = None, seed: Optional[int] = None,
             limit: Any = "kind", run: str = "function", **args: Any) -> Called:
        """Run the contribution `"<kind>/<name>"` (e.g. `"analyses/peak_fit"`) with `args` as its
        keyword arguments, in the plugin's own process, and return what it answered (`Called`).

        - `settings`: the plugin's settings (default: its manifest's defaults); operations and
          analyses get none, as in LBD;
        - `seed`: for a contribution that declares `random = true` (default: 1);
        - `limit`: seconds (default: the kind's, `LIMITS`, or the contribution's `seconds`; None:
          as long as it reports progress at least every 30 s);
        - `run`: `"probe"` runs a converter's probe instead of its function (with `path`).

        Raises the plugin's `PluginError` (its words) or `CallFailed`."""
        kind, _, name = contribution.partition("/")
        try:
            c = self.manifest.contribution(kind, name)
        except (KeyError, AttributeError):
            raise LookupError(f"{self.found} has no contribution {contribution!r} (give \"<kind>/<name>\", e.g. "
                              f"\"analyses/peak_fit\")") from None
        function = getattr(c, run, None) if run in ("function", "probe") else None
        if not function:
            raise LookupError(f"{self.found} {contribution} runs no {run} of its own")
        if limit == "kind":
            limit = getattr(c, "seconds", None) or LIMITS.get(kind, 10.0)
        if getattr(c, "random", False):
            seed = 1 if seed is None else seed
        elif seed is not None:
            raise ValueError(f"{self.found} {contribution} doesn't declare random = true, so it takes no seed")
        if kind in NO_SETTINGS:
            settings = {}
        elif settings is None:
            settings = self.manifest.default_settings()
        args = {**args, **_parameters(c, args)} if run == "function" else args
        arrays: List[Any] = []
        encoded = encode(dict(args), arrays, "the arguments")
        request = {"what": "call", "kind": kind, "function": function, "args": encoded,
                   "settings": dict(settings), "seed": seed, "files": run == "function"}
        progress: List[Tuple[float, float, str]] = []
        what = f"{self.found} {contribution}"
        started = time.monotonic()
        message, answer_arrays = self._ask(request, arrays, limit, what, progress.append)
        called = Called(seconds=time.monotonic() - started, progress=progress,
                        warnings=list(message.get("warnings", [])), lines=list(message.get("lines", [])),
                        rows=[tuple(r) for r in message.get("rows", [])], summaries=decode(message.get("summaries", []), answer_arrays),
                        settings_read=message.get("settings_read", []), settings_file=message.get("settings_file", []),
                        hosts=message.get("hosts", []), programs=message.get("programs", []),
                        written=message.get("written", []))
        error = message.get("error")
        if error == "error":
            raise PluginError(message["message"])
        if error is not None:
            raise CallFailed(error, f"{what}: {message['message']}", message.get("traceback", ""), called.lines)
        try:
            value = decode(message.get("value"), answer_arrays)
        except Unsendable as e:
            raise CallFailed("bad result", f"{what}: {e}") from None
        if kind in FILE_KINDS and run == "function":
            value = self._files(value, called)
        called.value = value
        return called

    def _files(self, outputs: Any, called: Called) -> List[Any]:
        import lbd

        datasets = []
        for item in outputs:
            self._outputs += 1
            folder = self._scratch / "outputs" / str(self._outputs)        # a folder each: names may repeat
            folder.mkdir(parents=True)
            path = folder / f"{_file_name(item['name'])}.lbd"
            path.write_bytes(item["lbd"].tobytes())
            called.files.append(path)
            datasets.append(lbd.load(path))
        return datasets

    def import_modules(self, modules: Sequence[str]) -> List[Dict[str, Any]]:
        """Import each module in the plugin's fresh process, one after another, and say what each
        did while importing: [{"module", "seconds", "error", "printed", "written", "hosts",
        "programs", "threads"}]. Used by `lbd plugin check`."""
        self._end()                                      # a fresh process: nothing of the plugin imported yet
        message, _ = self._ask({"what": "import", "modules": list(modules)}, [], 20.0 * max(1, len(modules)),
                               f"{self.found}: importing its modules")
        if message.get("error"):
            raise CallFailed(message["error"], message["message"], message.get("traceback", ""))
        return message["value"]

    def draw(self, view: Mapping[str, Any], file: Union[str, Path], what: str) -> Called:
        """Draw the `.lbd` file `file` with the saved view `view` (which uses the plugin's drawing
        parts) as `lp.plot` does after `lbd.plugins.use`, in the plugin's process. Raises
        CallFailed when drawing fails; the warnings said while drawing are in the answer."""
        started = time.monotonic()
        message, _ = self._ask({"what": "draw", "view": dict(view), "file": str(file)}, [], LIMITS["plot_types"],
                               what)
        called = Called(seconds=time.monotonic() - started, warnings=list(message.get("warnings", [])),
                        lines=list(message.get("lines", [])), hosts=message.get("hosts", []),
                        programs=message.get("programs", []), written=message.get("written", []))
        if message.get("error"):
            raise CallFailed(message["error"], f"{what}: {message['message']}", message.get("traceback", ""),
                             called.lines)
        called.value = message.get("value")
        return called

