"""`lbd plugin check`: a plugin checked as LBD will use it, with a plain report.

    lbd plugin check FOLDER|ID [--sample FILE]... [--timeout SECONDS] [--no-languages]

One line per check, each `ok`, `FAILED`, `skipped` or `warning` (an installed copy of the
project's package, `discovery.stale_copy`), then a count; the exit status is 1 when a check failed
(0 otherwise), so a plugin's CI can run it. What is checked, in order:

1. **The manifest**: read and checked (every key known, the schemas, the references), and how LBD
   found it: a project folder's `pyproject.toml`, or an installed package's file list (`RECORD`)
   or its folder (an editable install whose file list doesn't name it).
2. **`requires_lbd`** against this LBD, and the package's id and version as LBD reads them.
3. **The packages it lists** (`[project] dependencies`, or the installed package's), read as LBD
   Viewer reads them when the plugin is added (`lbd.plugins.packages`): each must be readable and
   given by name (not by its address), and a package LBD itself has must accept LBD's version
   (the installed LBD Viewer app's, when it is installed here; else this Python's).
4. **The package's files** the manifest names (icons, a page's HTML, style presets).
5. **Importing** each module the manifest's functions are in, in a fresh process of the plugin's,
   one by one: it must import without side effects (no printing, no files written, no
   connections, no programs or threads started) and within LBD's limit for a first import (20 s).
6. **Each contribution called** on LBD's sample data (`lbd.plugins.testing`: grids, an `.lbd`
   sample file, and for converters and readers a sample file of theirs found in the project's
   `tests/` folder or given with `--sample`), with its parameters' defaults, in the plugin's own
   process, as LBD's worker calls it: prepared as LBD prepares a call, with the kind's time limit
   (long work has none, as in LBD; `--timeout` is a cap of your own, said when it ends a call).
   The call must work and answer what its kind returns. Drawing parts draw a figure of the
   sample file with `lbd.plot`. A part with a parameter that has no default (`default`, or for a
   range or point `x-lbd-default`) is skipped, saying which: check never fills one in, not even a
   choice's first value, so nothing runs with values its author didn't give. Besides the answer:
   - operations and analyses must not read the plugin's settings (they get none: anything that
     changes a result is a parameter);
   - LBD's file watcher must not refuse it anything: the files a call is given and their folder
     are read-only (a plugin never changes a measurement file, nor writes beside it), and the
     given files must be unchanged afterwards (a converter's probe included);
   - a plugin that doesn't declare internet use must not connect to another computer.
7. **A converter's files read in every programming language** LBD has a module for: each
   language's reader (`[crosslang] read` in `languages/<id>/language.toml`, from an LBD source
   checkout) reads the `.lbd` files the converter's datasets became, at most `READ_LIMIT` seconds
   each. A language whose program isn't installed, or whose reader can't read even LBD's own
   sample file here (not set up, too slow), is skipped with the reason, never failed
   (`--no-languages`: none).

The calls run in a Python process of the plugin's own, as in LBD Viewer, with the same code for the
trip of JSON values and arrays, LBD's preparation of a call and the file watcher
(`lbd.plugins.calling`, `lbd.plugins.watch`, used by `lbd.plugins.testing`); LBD Viewer itself
isn't started.
"""

from __future__ import annotations

import hashlib
import shutil
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple, Union

from lbd.io import A_PLUGIN

from .calling import DISPLAY_KINDS, DISPLAY_MAX, IMPORT_LIMIT, display_size, limit_of

OK, FAILED, SKIPPED, WARNING = "ok", "FAILED", "skipped", "warning"   # a warning doesn't fail the check
READ_LIMIT = 60.0                # seconds a language's reader may take for one file
DRAWN_ON = ("curve", "heatmap")  # LBD's plot types a drawing part is tried on
CALLED_BY_LBD = ("converters", "readers", "operations", "analyses", "value_forms", "exporters", "commands",
                 "file_actions", "actions", "automations", "views", "inspector_tabs",
                 "status_items", "extractors")
DRAWING = ("plot_types", "drawing_additions", "axis_formats", "plot_options")
WORKER_NOTE = ("The calls ran in a process of the plugin's own, as LBD Viewer runs them, with LBD's file watcher; "
               "LBD Viewer itself wasn't started.")


@dataclass
class Line:
    """One line of the report: `status` (ok, FAILED, skipped or warning), `what` was checked, `text`."""
    status: str
    what: str
    text: str = ""

    def __str__(self) -> str:
        return f"  {self.status:<8}{self.what}" + (f": {self.text}" if self.text else "")


class _Skip(Exception):
    """A call that can't be made here (said in the report as skipped, with the reason)."""
    cause = A_PLUGIN


def _digest(path: Path) -> Optional[str]:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def _find(where: Union[str, Path]) -> Tuple[Any, str, Optional[Path]]:
    """(Found, how it was found, the project folder or None) of a project folder or an installed id."""
    from .discovery import in_development_folder, in_environment

    path = Path(where)
    if path.is_dir():
        found = in_development_folder(path.resolve())
        if len(found) > 1:
            raise LookupError(f"{path.resolve()} holds {len(found)} plugins ({', '.join(f.id for f in found)}); check "
                              f"checks a project with one (as bundle makes a bundle of one)")
        return found[0], "its project folder's pyproject.toml (as lbd-view --plugin-dev loads it)", path.resolve()
    if not str(where).startswith("lbd-"):
        raise LookupError(f"{where}: not a folder, nor a plugin's id; give a plugin's project folder (with its "
                          f"pyproject.toml) or the id of a plugin installed in this Python")
    found = [f for f in in_environment() if f.id == str(where)]
    if not found:
        raise LookupError(f"{where} isn't installed in this Python ({sys.executable}); give its project folder, "
                          f"or install it here")
    how = {"RECORD": "the package's file list (RECORD)",
           "package folder": "the package's folder (its file list doesn't name the manifest: an editable install)"}
    return found[0], how.get(found[0].found_by, found[0].found_by), None


def _samples(project: Optional[Path], given: Sequence[Path]) -> List[Path]:
    """Sample files of the plugin's own formats: those given, then those in the project's tests/."""
    out = [Path(p).resolve() for p in given]
    if project is not None and (project / "tests").is_dir():
        out += sorted(p for p in (project / "tests").rglob("*")
                      if p.is_file() and "__pycache__" not in p.parts and p.suffix not in (".py", ".pyc"))
    return out


def _sample_for(samples: Sequence[Path], suffixes: Sequence[str], signature: Any = None) -> Optional[Path]:
    from .converting import signature_fits, suffix_of

    for p in samples:
        if suffix_of(p.name, suffixes) is not None and (signature is None or signature_fits(p, signature)):
            return p
    return None


def _modules(manifest: Any) -> List[str]:
    """The modules the manifest's functions are in, in the manifest's order."""
    out: List[str] = []
    for _, c in manifest.contributions.items():
        for key in ("function", "probe", "projection"):
            ref = getattr(c, key, None)
            if isinstance(ref, str) and ":" in ref:
                module = ref.partition(":")[0]
                if module not in out:
                    out.append(module)
    return out


def _parameter(name: str, schema: Dict[str, Any], fill: Dict[str, Any]) -> Any:
    """The value check gives a parameter: the file or files LBD fills, else its default: `default`,
    or for a range or a point where LBD's form starts it (`x-lbd-default`: a range the whole sample,
    as its view; a point the sample's cursor). Nothing else is filled in, not even a choice's first
    value or a `const`: a part with a parameter that has no default is skipped, so check never runs
    something its author didn't give values for (a command that deletes, say)."""
    kind = schema.get("x-lbd-kind")
    if kind in ("file", "files"):
        if kind not in fill and "default" in schema:
            return schema["default"]                    # a file typed in a form (an analysis's), with its default
        if kind not in fill:
            raise _Skip(f"its parameter {name!r} is a {kind} LBD fills, and check has no such file for it")
        return fill[kind]
    if "default" in schema:
        return schema["default"]
    if kind == "range" and "x-lbd-default" in schema:
        return None                                     # the whole data: the sample's view, or no cursors
    if kind == "point" and "x-lbd-default" in schema:
        return fill.get("point", 0.0)
    raise _Skip(f"needs {name!r}: it has no default, and check never fills one in (it calls with the defaults "
                f"only)")


def _parameters(c: Any, fill: Dict[str, Any]) -> Dict[str, Any]:
    return {name: _parameter(name, schema, fill) for name, schema in (getattr(c, "parameters", None) or {}).items()}


def _plain(value: Any) -> str:
    """A few words for an answer: itself when short, else what it is."""
    if value is None:
        return "nothing"
    if isinstance(value, (list, tuple)):
        return f"a list of {len(value)}"
    text = repr(value)
    return text if len(text) <= 60 else f"a {type(value).__name__}"


class Checker:
    """One plugin checked: `run()` gives the report's lines (also handed to `say` as they come)."""

    def __init__(self, where: Union[str, Path], *, samples: Sequence[Path] = (), timeout: Optional[float] = None,
                 languages: bool = True, say: Callable[[Line], None] = lambda line: None):
        self.where = where
        self.given_samples = list(samples)
        self.timeout = timeout
        self.languages = languages
        self.say = say
        self.lines: List[Line] = []
        self.scratch = Path(tempfile.mkdtemp(prefix="lbd-plugin-check-"))
        self.calls = 0
        self.plugin: Any = None
        self._svg: Optional[str] = None
        self._converted: Optional[Tuple[str, List[Path]]] = None
        self._readers: Dict[str, Optional[str]] = {}     # language id -> why its reader can't run here

    def add(self, status: str, what: str, text: str = "") -> Line:
        line = Line(status, what, text)
        self.lines.append(line)
        self.say(line)
        return line

    # -- the order of the checks

    def run(self) -> List[Line]:
        from .testing import Plugin, sample_file

        try:
            try:
                found, how, project = _find(self.where)
            except LookupError as e:
                self.add(FAILED, "find", str(e))
                return self.lines
            self.found, self.project = found, project
            if found.manifest is None:
                self.add(FAILED, "manifest", found.error or "it can't be read")
                return self.lines
            self.add(OK, "manifest", f"{found.where.name} read and checked; found through {how}")
            if not self._usable(found):
                return self.lines
            from .discovery import stale_copy

            stale = stale_copy(found)
            if stale:
                self.add(WARNING, "installed copy", stale)
            self._packages(found, project)
            self._package_files(found)
            self.samples = _samples(project, self.given_samples)
            self.sample = sample_file(self.scratch / "lbd")
            # the .lbd files a call is given: LBD's sample, then the plugin's own (its converters' files)
            self.lbd_files = [self.sample] + [p for p in self.samples if p.name.endswith(".lbd")]
            self._lbd, self._lbd_used = self.sample, False
            with Plugin(project if project is not None else found.id, cache_dir=self.scratch / "cache") as plugin:
                self.plugin = plugin
                if self._imports():
                    for kind, c in found.manifest.contributions.items():
                        self._contribution(kind, c)
            return self.lines
        finally:
            shutil.rmtree(self.scratch, ignore_errors=True)

    def _usable(self, found: Any) -> bool:
        from .version import lbd_version, requires_lbd_problem

        m = found.manifest
        problem = requires_lbd_problem(f"{found.id} {found.version}", m.requires_lbd)
        if problem:
            self.add(FAILED, "requires_lbd", problem)
        else:
            self.add(OK, "requires_lbd", f"needs LBD {m.requires_lbd}; this is LBD {lbd_version()}")
        if found.error is not None and not problem:
            self.add(FAILED, "package", found.error)
        elif found.error is None:
            self.add(OK, "package", f"{found.id} {found.version}, plugin API {m.lbd_plugin_api}")
        return found.error is None

    def _packages(self, found: Any, project: Optional[Path]) -> None:
        """The packages it lists, by LBD Viewer's rules (lbd.plugins.packages)."""
        try:
            from . import packages as pk
        except ImportError as e:                         # pragma: no cover - packaging is in lbd[plugins]
            self.add(SKIPPED, "packages", f"reading them needs the packaging module ({e}): pip install packaging")
            return
        listed = _listed_packages(found, project)
        try:
            reqs = pk.requirements(listed)
        except ImportError as e:
            self.add(SKIPPED, "packages", f"reading them needs the packaging module ({e}): pip install packaging")
            return
        except pk.PackageRefused as e:
            self.add(FAILED, "packages", f"{e}; LBD Viewer refuses to add it")
            return
        if not reqs:
            self.add(OK, "packages", "it lists none" if not listed else "none of those it lists applies here")
            return
        pins, where = pk.app_pins()
        whose = f"the installed LBD Viewer's ({where})" if pins is not None else \
            "this Python's (LBD Viewer's app may hold other versions)"
        if pins is None:
            pins = pk.lbd_versions()
        clashes = [said for r in reqs for said in [pk.clash(r, pins, f"{found.id} {found.version}")] if said]
        if clashes:
            self.add(FAILED, "packages", "; ".join(clashes) + f" (LBD's versions: {whose}). LBD's own packages are "
                     f"never replaced: accept LBD's version")
            return
        own = sorted(r.name for r in reqs if pk.canonical(r.name) in pins)
        self.add(OK, "packages", f"{', '.join(str(r) for r in reqs)}"
                 + (f"; LBD has {', '.join(own)} (versions: {whose})" if own else ""))

    def _package_files(self, found: Any) -> None:
        """The files of the package the manifest names: they must be there."""
        folder = found.where.parent
        named = [("icon", found.manifest.icon)]
        for kind, c in found.manifest.contributions.items():
            for key in ("icon", "ui", "file"):
                if isinstance(getattr(c, key, None), str):
                    named.append((f"{kind}/{c.name}, {key}", getattr(c, key)))
        named = [(what, rel) for what, rel in named if rel]
        missing = [f"{what}: {rel}" for what, rel in named if not (folder / rel).is_file()]
        if missing:
            self.add(FAILED, "package files", f"not in the package ({folder}): " + "; ".join(missing))
        elif named:
            self.add(OK, "package files", f"{len(named)} named in the manifest, each in the package")

    def _imports(self) -> bool:
        from .testing import CallFailed

        modules = _modules(self.found.manifest)
        if not modules:
            return True
        try:
            report = self.plugin.import_modules(modules)
        except CallFailed as e:
            self.add(FAILED, "import", str(e))
            return False
        ok = True
        for r in report:
            what = f"import {r['module']}"
            if r["error"]:
                ok = False
                self.add(FAILED, what, r["error"]["message"] + "\n" + _indent(r["error"]["traceback"]))
                continue
            effects = []
            if r["printed"]:
                effects.append(f"it printed {len(r['printed'])} line(s) ({r['printed'][0]!r}…)")
            if r["written"]:
                effects.append(f"it opened files for writing ({', '.join(r['written'][:3])})")
            if r["hosts"]:
                effects.append(f"it connected to {', '.join(r['hosts'])}")
            if r["programs"]:
                effects.append(f"it started programs ({', '.join(r['programs'][:3])})")
            if r["threads"]:
                effects.append(f"it started threads ({', '.join(r['threads'])})")
            if r["seconds"] > IMPORT_LIMIT:
                effects.append(f"it took {r['seconds']:.1f} s (at most {IMPORT_LIMIT:g} s)")
            if effects:
                self.add(FAILED, what, "importing it should do nothing but define its names, and " + "; ".join(effects)
                         + ". Do such work inside the functions LBD calls.")
            else:
                self.add(OK, what, f"{r['seconds']:.2f} s, no side effects")
        return ok

    # -- one contribution

    def _contribution(self, kind: str, c: Any) -> None:
        from .api import PluginError
        from .testing import CallFailed

        what = f"{kind}/{c.name}"
        try:
            searches = _count_searches(c) if kind == "status_items" else ""
            if kind == "status_items" and c.function is None:
                text = "its text is made from its counts, which LBD counts (nothing to call)" + searches
            elif kind in CALLED_BY_LBD:
                text = self._called_with_each_file(kind, c, what) + searches
            elif kind in DRAWING:
                text = self._drawn(kind, c, what)
            elif kind == "style_presets":
                text = self._preset(c)
            elif kind == "pages":
                text = f"its screen {c.ui} is in the package (a page's script is tried in LBD Viewer)"
            else:                                       # themes: colours, read with the manifest
                text = "checked with the manifest (nothing to call)"
        except _Skip as e:
            self.add(SKIPPED, what, str(e))
        except PluginError as e:
            self.add(FAILED, what, f"it raised PluginError: {e} (with LBD's sample data and the parameters' "
                                   f"defaults)")
        except CallFailed as e:
            self.add(FAILED, what, _failure(e))
        except _Wrong as e:
            self.add(FAILED, what, str(e))
        else:
            self.add(OK, what, text)
            if self._converted is not None:
                self._languages(*self._converted)
        finally:
            self._converted = None

    def _called_with_each_file(self, kind: str, c: Any, what: str) -> str:
        """A call that is given an .lbd file: with LBD's sample file, and when the plugin refuses it
        (a PluginError: not a file it takes), with the plugin's own (its converters' files, the
        .lbd files in its project's tests/) until one is taken."""
        from .api import PluginError

        refused = []
        for k, lbd_file in enumerate(self.lbd_files):
            self._lbd = lbd_file
            try:
                text = self._called(kind, c, what)
            except PluginError as e:
                if not self._lbd_used:
                    raise                                # no file was given: its own failure
                refused.append(f"{lbd_file.name}: {e}")
                continue
            return text + (f"; with {lbd_file.name} (it refused LBD's sample file)" if k else "")
        raise PluginError("with each .lbd file it was given: " + "; ".join(refused))

    def _limit(self, kind: str, c: Any) -> Any:
        """The call's time limit: LBD's (`limit_of`: None for long work), or `--timeout` when it is
        shorter (a cap the author chose)."""
        limit = limit_of(kind, c)
        if self.timeout is not None and (limit is None or self.timeout < limit):
            return self.timeout
        return limit

    def _capped(self, kind: str, c: Any) -> bool:
        """`--timeout` is the call's limit, not LBD's own."""
        limit = limit_of(kind, c)
        return self.timeout is not None and (limit is None or self.timeout < limit)

    def _copies(self, *paths: Path) -> List[Path]:
        """Each file copied into a folder of this call's own (a data folder to the plugin)."""
        self.calls += 1
        folder = self.scratch / f"call-{self.calls}" / "data"
        folder.mkdir(parents=True)
        out = []
        for k, p in enumerate(paths):
            target = folder / (p.name if len(paths) == 1 else f"{k + 1}-{p.name}")
            shutil.copy2(p, target)
            out.append(target)
        return out

    def _called(self, kind: str, c: Any, what: str) -> str:
        """Call a contribution LBD calls with data, and check its answer."""
        from . import testing as t

        m = self.found.manifest
        self._lbd_used = False
        given: List[Path] = []
        fill: Dict[str, Any] = {"point": 3.0}
        args: Dict[str, Any] = {}
        if kind in ("converters", "readers"):
            sample = _sample_for(self.samples, c.suffixes, c.signature)
            if sample is None:
                raise _Skip(f"no sample file ending {' or '.join(c.suffixes)} (put one in the project's tests/ "
                            f"folder, or give it with --sample)")
            given = self._copies(sample)
            args = {"path": str(given[0])}
        elif kind == "file_actions" and c.converter is not None:
            # plan 35 §13: LBD offers Convert to .lbd… itself on every file a converter takes
            raise _Skip(f"it runs the converter {c.converter!r} (checked as converters/{c.converter}); it is no longer "
                        f"needed: LBD offers Convert to .lbd… by itself on every file a converter takes, so you can "
                        f"remove it (LBD shows it once either way)")
        elif kind in ("file_actions", "automations", "inspector_tabs", "commands"):
            suffixes = list(getattr(c, "suffixes", None) or [".lbd"])
            sample = self._lbd if ".lbd" in suffixes else _sample_for(self.samples, suffixes)
            self._lbd_used = sample is self._lbd
            if sample is not None:
                given = self._copies(sample)
                fill["file"] = str(given[0])
        if kind in ("actions", "commands"):
            given += self._copies(self._lbd, self._lbd)
            self._lbd_used = True
            fill["files"] = [str(p) for p in given[-2:]]
            if kind == "commands" and "file" not in fill:
                fill["file"] = str(given[-1])
        if kind in ("operations", "analyses"):
            args["grid"] = _grid_for(c, kind)
        elif kind == "value_forms":
            args = {"z": t.complex_traces().a, "axis": 1}
        elif kind == "extractors":
            args = {"files": [_header(self._lbd)]}
            self._lbd_used = True
        elif kind == "exporters":
            args = self._export_args(c)
        if kind not in ("value_forms", "extractors", "readers", "views", "status_items"):
            args.update(_parameters(c, fill))
        before = {p: _digest(p) for p in given}
        seed = 1 if getattr(c, "random", False) else None
        try:
            called = self.plugin.call(what, seed=seed, limit=self._limit(kind, c), **args)
        except t.CallFailed as e:
            if e.kind == "timeout" and self._capped(kind, c):
                limit = limit_of(kind, c)
                raise _Wrong(f"stopped by --timeout {self.timeout:g} s (LBD's own limit: "
                             f"{'none, long work' if limit is None else f'{limit:g} s'}); give a longer --timeout, or "
                             f"none") from None
            raise
        probe = None
        if kind == "converters" and c.probe is not None:  # on the same file: a probe mustn't change it either
            probe = self.plugin.call(f"{kind}/{c.name}", run="probe", path=args["path"])
        refused = called.refused + (probe.refused if probe is not None else [])
        if refused:
            raise _Wrong(f"LBD's file watcher refused it: {refused[0]} (a plugin never changes a file it is given, "
                         f"nor writes beside it; LBD Viewer refuses it the same way)")
        changed = [p.name for p, d in before.items() if _digest(p) != d]
        if changed:
            raise _Wrong(f"it changed or removed the file it was given ({', '.join(changed)}); a plugin never changes a "
                         f"measurement file (LBD Viewer refuses it)")
        if kind in ("operations", "analyses") and (called.settings_read or called.settings_file):
            looked = ", ".join(called.settings_read) or ", ".join(called.settings_file)
            raise _Wrong(f"it looked at the plugin's settings ({looked}); {kind} get none: anything that changes a "
                         f"result is a parameter, recorded with the result")
        if called.hosts and not m.declares.network.uses:
            raise _Wrong(f"it connected to {', '.join(called.hosts)}, but the manifest declares no internet use "
                         f"([declares] network = {{ uses = false }})")
        text = self._answer(kind, c, called, args, probe)
        if kind == "analyses" and c.curve is not None:
            text += self._curves(what, c, called.value, args)
        if called.warnings:
            text += f"; warned: {'; '.join(called.warnings[:3])}"
        return f"{text} ({called.seconds:.2f} s)"

    def _export_args(self, c: Any) -> Dict[str, Any]:
        self.calls += 1
        out = self.scratch / f"call-{self.calls}" / "export"
        out.mkdir(parents=True)
        args: Dict[str, Any] = {"target": str(out / f"export{c.suffix}")}
        if c.takes == "file":
            args["source"] = str(self._copies(self._lbd)[0])
            self._lbd_used = True
        elif c.takes == "table":
            args["table"] = _table()
        else:
            args["figure"] = self._figure()
        return args

    def _figure(self) -> str:
        if self._svg is None:
            import io

            import matplotlib

            matplotlib.use("Agg")
            import matplotlib.pyplot as plt

            import lbd.plot as lp

            fig = lp.plot(self.sample, values="signal")
            buf = io.StringIO()
            fig.savefig(buf, format="svg")
            plt.close(fig)
            self._svg = buf.getvalue()
        return self._svg

    def _answer(self, kind: str, c: Any, called: Any, args: Dict[str, Any], probe: Any = None) -> str:
        """What the answer should be, by kind; raises _Wrong saying what it was instead."""
        import numpy as np

        from .api import Analysis, Grid, Number

        v = called.value
        if kind == "operations":
            if not isinstance(v, Grid):
                raise _Wrong(f"an operation returns an lbd.plugins.Grid, not {_plain(v)}")
            return f"a Grid of {v.a.shape[0]} × {v.a.shape[1]}"
        if kind == "analyses":
            if not isinstance(v, Analysis):
                raise _Wrong(f"an analysis returns an lbd.plugins.Analysis, not {_plain(v)}")
            from .calling import SUMMARY_MAX, kept_names_problem, named_numbers_problem

            if c.results_from_function:                  # its function names them: their shape is checked
                problem = named_numbers_problem(v.numbers)
                clash = sorted({n.name for n in v.numbers if isinstance(n, Number)} & {x.name for x in c.values})
                if problem or clash:
                    raise _Wrong(f"it {problem}" if problem else
                                 f"it named results as its values: {', '.join(clash)} (each needs its own name)")
            else:
                declared = _result_names(c, args)
                wrong = [n.name for n in v.numbers if n.name not in declared]
                if wrong:
                    raise _Wrong(f"it returned numbers its manifest doesn't declare: {', '.join(wrong)} (declared: "
                                 f"{', '.join(sorted(declared)) or 'none'}; add them to its results)")
            problem = named_numbers_problem(v.summary, "summary numbers", SUMMARY_MAX)
            if problem:
                raise _Wrong(f"its summary: it {problem}")
            problem = kept_names_problem(v) if c.tab is not None else None
            if problem:
                raise _Wrong(f"it {problem}")
            named = {x.name for x in c.values}
            wrong = [n for n in v.values if n not in named]
            if wrong:
                raise _Wrong(f"it returned values its manifest doesn't declare: {', '.join(wrong)} (declared: "
                             f"{', '.join(sorted(named)) or 'none'}; add them to its values)")
            values = f" and the values {', '.join(v.values)}" if v.values else ""
            return f"an Analysis with {', '.join(n.name for n in v.numbers) or 'no numbers'}{values}"
        if kind == "value_forms":
            z = args["z"]
            if not isinstance(v, np.ndarray) or v.shape != z.shape or np.iscomplexobj(v):
                raise _Wrong(f"a value form returns real numbers of the shape it was given {z.shape}, not "
                             f"{_plain(v) if not isinstance(v, np.ndarray) else f'an array {v.shape} of {v.dtype}'}")
            return f"real numbers of shape {v.shape}"
        if kind in ("converters", "readers"):
            text = f"{len(called.files)} dataset(s), written by LBD as .lbd files"
            if probe is not None:
                if probe.value is not True:
                    raise _Wrong(f"its probe {c.probe} said {probe.value!r} for its own sample file; it should say True")
                text += "; its probe says yes"
            if kind == "converters":
                self._converted = (f"{kind}/{c.name}", list(called.files))     # read after its own line
                self.lbd_files += [p for p in called.files if p not in self.lbd_files]
            return text
        if kind == "exporters":
            target = Path(args["target"])
            if not target.is_file() or target.stat().st_size == 0:
                raise _Wrong("it didn't write the file LBD gave it as `target` (an exporter writes there)")
            return f"wrote {target.stat().st_size} bytes"
        if kind == "extractors":
            if not isinstance(v, list) or len(v) != 1 or not (v[0] is None or isinstance(v[0], dict)):
                raise _Wrong(f"an extractor returns one dict (or None) per file it was given, not {_plain(v)}")
            columns = {col.name for col in c.columns}
            unknown = sorted(set(v[0] or {}) - columns)
            if unknown:
                raise _Wrong(f"it gave columns its manifest doesn't declare: {', '.join(unknown)}")
            return f"columns {', '.join(sorted(v[0] or {})) or 'none'} for the sample file"
        if kind == "status_items":                       # its Count rules: Library searches LBD can run
            from .api import Count

            for item in v if isinstance(v, (list, tuple)) else []:
                why = _search_refused(item.search) if isinstance(item, Count) else None
                if why:
                    raise _Wrong(f"its Count “{item.title}” has the search {item.search!r}, which LBD Viewer refuses: "
                                 f"{why}. Write it as in the Library's search box.")
        if kind in DISPLAY_KINDS:
            size = display_size(v)                       # as LBD Viewer measures it
            if size > DISPLAY_MAX:
                raise _Wrong(f"its answer is {size // 1024} KB as JSON; LBD shows at most {DISPLAY_MAX // 1024} KB")
        return f"answered {_plain(v)}"

    def _curves(self, what: str, c: Any, answer: Any, args: Dict[str, Any]) -> str:
        """An analysis with a tab: its `start` and `curve` on the sample it was just called with, as
        LBD calls them to draw its curves (the numbers it gave, one per trace)."""
        import numpy as np

        grid = args["grid"]
        rest = {k: v for k, v in args.items() if k != "grid"}
        numbers = [answer.numbers]
        if c.describe is not None:
            from .calling import described_problem

            problem = described_problem(self.plugin.call(what, run="describe", **rest).value, c)
            if problem:
                raise _Wrong(f"its describe {c.describe} {problem}")
        if c.start is not None:
            first = self.plugin.call(what, run="start", grid=grid, **rest).value
            if type(first).__name__ != "Analysis" or [n.name for n in first.numbers] != [n.name for n in answer.numbers]:
                raise _Wrong(f"its start {c.start} should return an Analysis with the numbers it works out "
                             f"({', '.join(n.name for n in answer.numbers)})")
            numbers.append(first.numbers)
        want = (1 if c.per_trace else len(grid.t), len(grid.x))
        for given in numbers:
            y = self.plugin.call(what, run="curve", x=np.asarray(grid.x), t=None if c.per_trace else np.asarray(grid.t),
                                 numbers={n.name: np.array([n.value], dtype=float) for n in given}, **rest).value
            if not isinstance(y, np.ndarray) or y.shape != want or np.iscomplexobj(y):
                raise _Wrong(f"its curve {c.curve} should return real numbers of shape {want} (a line per curve, a number "
                             f"per x), not {_plain(y) if not isinstance(y, np.ndarray) else f'an array {y.shape} of {y.dtype}'}")
        return "; its curve from them"

    def _languages(self, what: str, files: Sequence[Path]) -> None:
        """A converter's files read by every language's reader (`[crosslang] read`), at most
        READ_LIMIT seconds each. A reader that can't read LBD's own sample file here isn't set up
        (or too slow) on this computer: skipped, saying why, never the plugin's failure."""
        if not self.languages:
            return
        try:
            langs, why = _language_modules()
        except Exception as e:                           # noqa: BLE001 - a checkout's manifests that can't be read
            langs, why = None, f"LBD's language modules couldn't be listed: {type(e).__name__}: {e}"
        if langs is None:
            self.add(SKIPPED, f"{what}, read in every language", why)
            return
        read, skipped, failed = [], [], []
        for lang in langs:
            cmd = lang.section("crosslang").get("read")
            if not cmd:
                skipped.append(f"{lang.id} (no reader in its language.toml)")
                continue
            missing = lang.missing_tool("crosslang")
            if missing:
                skipped.append(f"{lang.id} ({missing} isn't installed)")
                continue
            cant = self._reader_works(lang, cmd)
            if cant:
                skipped.append(f"{lang.id} ({cant})")
                continue
            for f in files:
                problem = _read(lang, cmd, f)
                if problem:
                    failed.append(f"{lang.id} couldn't read {f.name}: {problem}")
                    break
            else:
                read.append(lang.id)
        text = f"read by {', '.join(read) or 'no language'}" + (f"; skipped {', '.join(skipped)}" if skipped else "")
        if failed:
            self.add(FAILED, f"{what}, read in every language", "; ".join(failed) + f" ({text})")
        elif read:
            self.add(OK, f"{what}, read in every language", text)
        else:
            self.add(SKIPPED, f"{what}, read in every language", text)

    def _reader_works(self, lang: Any, cmd: Any) -> Optional[str]:
        """None when the language's reader reads LBD's own sample file here, else why it can't (said
        once per check: the answer is kept)."""
        if lang.id not in self._readers:
            problem = _read(lang, cmd, self.sample)
            self._readers[lang.id] = None if problem is None else f"its reader can't read LBD's own sample file here: {problem}"
        return self._readers[lang.id]

    def _drawn(self, kind: str, c: Any, what: str) -> str:
        """A drawing part: the sample file drawn with a view that uses it, with lbd.plot."""
        from .testing import CallFailed

        ref = f"{self.found.id}:{c.name}"
        tries: List[Dict[str, Any]] = []
        if kind == "plot_types":
            names = {"required": ["response"], "allowed": ["signal", "response", "trace", "map"]}.get(
                c.values.complex, ["signal", "trace", "map"])
            tries = [{"kind": ref, "values": [n]} for n in names]
        elif kind == "drawing_additions":
            for base in [k for k in c.offered_on if k in DRAWN_ON] or ["curve"]:
                tries.append({"kind": base, "values": ["signal" if base == "curve" else "map"],
                              "drawings": [{"type": ref, "options": {}}]})
        elif kind == "axis_formats":
            tries = [{"kind": "curve", "values": ["signal"], "lbd": {"curve": {"axis_formats": {"x": ref}}}}]
        else:
            for base in [k for k in c.kinds if k in DRAWN_ON] or c.kinds[:1]:
                tries.append({"kind": base, "values": ["signal" if base == "curve" else "map"],
                              "lbd": {base: {"plugins": {ref: {}}}}})
        last = ""
        for view in tries:
            view = {**view, "plugins": {self.found.id: self.found.version}}
            try:
                called = self.plugin.draw(view, self.sample, what)
            except CallFailed as e:
                if e.kind == "fault" and str(e).split(": ", 1)[-1].startswith("RenderError"):
                    last = str(e).split(": ", 1)[-1]     # the sample's value doesn't fit: the next one
                    continue
                raise
            said = [w for w in called.warnings if self.found.id in w]
            if said:
                raise _Wrong(f"drawn with a view that uses it, LBD said: {said[0]}")
            if called.hosts and not self.found.manifest.declares.network.uses:
                raise _Wrong(f"it connected to {', '.join(called.hosts)}, but the manifest declares no internet use")
            values = ", ".join(view.get("values", []))
            return f"drew the sample file's {values} as {view['kind']} with it ({called.seconds:.2f} s)"
        raise _Skip(f"none of the sample file's values fits it ({last})")

    def _preset(self, c: Any) -> str:
        from lbd.plot import plugin_parts

        _, problem = plugin_parts._preset(self.found.id, self.found.where.parent, c)
        if problem:
            raise _Wrong(problem)
        return f"{c.file} is a style LBD can use"


class _Wrong(Exception):
    """An answer that isn't what its kind returns (a failed check, said in words)."""
    cause = A_PLUGIN


def _search_refused(q: str) -> Optional[str]:
    """Why LBD Viewer refuses `q` as a counting rule's Library search (plan 35 §18), or None. Its
    search rules live in LBD Viewer (lbd_viewer.search); without it here, None ("" from
    `_count_searches` says so)."""
    try:
        from lbd_viewer.search import refused
    except ImportError:
        return None
    return refused(q)


def _count_searches(c: Any) -> str:
    """A status item's counting rules in the manifest, their searches checked as LBD Viewer
    reads them; a refused one fails the check (_Wrong). The words added to the item's line."""
    if not c.counts:
        return ""
    try:
        import lbd_viewer.search  # noqa: F401
    except ImportError:
        return f"; its {len(c.counts)} count(s)' searches not checked (LBD Viewer isn't installed here)"
    for r in c.counts:
        why = _search_refused(r.search)
        if why:
            raise _Wrong(f"its count {r.name!r} has the search {r.search!r}, which LBD Viewer refuses: {why}. "
                         f"Write it as in the Library's search box.")
    return f"; its {len(c.counts)} count(s)' searches are valid"


def _indent(text: str) -> str:
    return "\n".join("          " + line for line in text.splitlines())


def _failure(e: Any) -> str:
    words = {"fault": "a fault in the plugin", "load": "its module couldn't be imported", "timeout": "too slow",
             "crash": "its process ended", "bad result": "an answer LBD can't take", "cancelled": "it stopped"}
    text = f"{words.get(e.kind, e.kind)}: {str(e).split(': ', 1)[-1]}"
    if e.traceback:
        text += "\n" + _indent(e.traceback)
    return text


def _grid_for(c: Any, kind: str) -> Any:
    """The grid LBD would hand the operation or analysis `c` (its plot type, complex input, per trace)."""
    from . import testing as t

    if c.input == "complex":
        accepts = getattr(c, "accepts", None) or ["abs"]
        g = t.complex_traces(form=accepts[0])
    elif "curve" in c.offered_on or "heatmap" not in c.offered_on:
        g = t.traces()
    else:
        g = t.heatmap()
    if kind == "analyses" and c.per_trace:
        from dataclasses import replace

        g = replace(g, a=g.a[:1], t=None if g.t is None else g.t[:1], labels=g.labels[:1])
    return g


def _result_names(c: Any, args: Dict[str, Any]) -> set:
    names = set()
    for r in ([] if c.results_from_function else c.results):
        if r.count_from is None:
            names.add(r.name)
        else:
            n = args.get(r.count_from)
            n = n if isinstance(n, int) else 1
            names.update(r.name.replace("{k}", str(k)) for k in range(1, n + 1))
    return names


def _table() -> Dict[str, Any]:
    """The numbers as shown, as an exporter with `takes = "table"` gets them."""
    import numpy as np

    from .testing import traces

    g = traces()
    rows = np.vstack([np.column_stack([np.full(g.x.size, g.t[j]), g.x, g.a[j]]) for j in range(g.traces)])
    return {"columns": [{"name": "repeat", "label": "Repeat", "unit": ""}, {"name": "time", "label": "Time", "unit": "s"},
                        {"name": "signal", "label": "Signal", "unit": "V"}],
            "rows": np.ascontiguousarray(rows), "comments": []}


def _header(path: Path) -> Dict[str, Any]:
    """What an extractor gets of a file: its header as the Library keeps it (JSON values)."""
    import lbd

    d = lbd.info(path)
    try:
        return {"path": str(path), "name": path.name, "title": d.title or "", "description": d.description or "",
                "created": str(d.created) if d.created else None, "id": d.id, "meta": dict(d.meta),
                "axes": [{"name": n, "label": a.label or "", "unit": a.unit or "", "length": len(a.data)}
                         for n, a in d.axes.items()],
                "values": [{"name": n, "label": v.label or "", "unit": v.unit or "", "axes": list(v.axes),
                            "shape": list(v.shape), "complex": bool(str(v.dtype).startswith("complex"))}
                           for n, v in d.values.items()]}
    finally:
        d.close()


def _read(lang: Any, cmd: Any, path: Path) -> Optional[str]:
    """Why the language's reader couldn't read `path` (None: it read it), at most READ_LIMIT s."""
    try:
        code, said = run_limited(lang.command(cmd, file=str(path)), lang.dir, lang.env(file=str(path)), READ_LIMIT)
    except OSError as e:
        return f"it didn't start ({e})"
    if code is None:
        return f"it took longer than {READ_LIMIT:g} s"
    if code != 0:
        return (said or f"exit code {code}").strip()[-400:]
    return None


def run_limited(command: Sequence[str], cwd: Any, env: Dict[str, str], seconds: float) -> Tuple[Optional[int], str]:
    """Run a program for at most `seconds`: (its exit code, or None when it was ended at the limit,
    what it printed). Its output goes to a file (a program it starts can't hold a pipe open), and
    at the limit it is ended with every program it started."""
    import os
    import signal
    import subprocess

    with tempfile.TemporaryFile() as out:
        kw: Dict[str, Any] = {"start_new_session": True} if os.name != "nt" else {
            "creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}
        process = subprocess.Popen(list(command), cwd=cwd, env=env, stdout=out, stderr=subprocess.STDOUT,
                                   stdin=subprocess.DEVNULL, **kw)
        try:
            code: Optional[int] = process.wait(timeout=seconds)
        except subprocess.TimeoutExpired:
            if os.name == "nt":                          # the program and every one it started
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
            else:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except OSError:
                    pass
            process.kill()
            process.wait()
            code = None
        out.seek(0)
        return code, out.read().decode("utf-8", "replace")


def _language_modules() -> Tuple[Optional[List[Any]], str]:
    """LBD's language modules (their manifests), from the LBD source checkout this `lbd` runs from
    (this file is that checkout's languages/python/src/lbd); (None, why) when there is none."""
    import importlib.util

    here = Path(__file__).resolve()
    repo = here.parents[5]
    script = repo / "scripts" / "languages.py"
    in_checkout = [p.name for p in here.parents[1:5]] == ["lbd", "src", "python", "languages"]
    if not in_checkout or not script.is_file() or not (repo / "languages").is_dir():
        return None, ("the languages' readers come with LBD's source (its languages/ folder), and this lbd isn't "
                      "run from it: only Python read the files (as LBD itself)")
    module = sys.modules.get("lbd_languages")
    if module is None:
        spec = importlib.util.spec_from_file_location("lbd_languages", script)
        module = importlib.util.module_from_spec(spec)
        sys.modules["lbd_languages"] = module            # dataclasses look their module up there
        spec.loader.exec_module(module)
    return module.discover(), ""


def _listed_packages(found: Any, project: Optional[Path]) -> List[str]:
    """The packages the plugin lists: its project's `[project] dependencies`, or the installed
    package's (`Requires-Dist`)."""
    if project is not None:
        try:
            import tomllib
        except ImportError:                              # Python before 3.11
            import tomli as tomllib                      # type: ignore[no-redef]

        data = tomllib.loads((project / "pyproject.toml").read_text(encoding="utf-8"))
        return list((data.get("project") or {}).get("dependencies") or [])
    import importlib.metadata as md

    try:
        return list(md.distribution(found.id).requires or [])
    except md.PackageNotFoundError:
        return []


def check(where: Union[str, Path], *, samples: Sequence[Path] = (), timeout: Optional[float] = None,
          languages: bool = True, say: Callable[[Line], None] = lambda line: None) -> List[Line]:
    """Check the plugin in the project folder (or installed with the id) `where`; the report's lines."""
    return Checker(where, samples=samples, timeout=timeout, languages=languages, say=say).run()


def summary(lines: Iterable[Line]) -> str:
    lines = list(lines)
    counts = {s: sum(1 for x in lines if x.status == s) for s in (FAILED, OK, SKIPPED, WARNING)}
    warned = counts[WARNING]
    return (f"{counts[FAILED]} failed, {counts[OK]} ok, {counts[SKIPPED]} skipped"
            + (f", {warned} warning{'s' if warned != 1 else ''}." if warned else "."))


def main_check(where: str, samples: Sequence[str], timeout: Optional[float], languages: bool) -> int:
    """`lbd plugin check`: the report printed; 0 when nothing failed, else 1."""
    started = time.monotonic()
    print(f"lbd plugin check: {where}", flush=True)
    lines = check(where, samples=[Path(s) for s in samples], timeout=timeout, languages=languages,
                  say=lambda line: print(line, flush=True))
    print(WORKER_NOTE)
    print(f"{summary(lines)} ({time.monotonic() - started:.0f} s)")
    return 1 if any(x.status == FAILED for x in lines) else 0
