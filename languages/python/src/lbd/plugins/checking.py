"""`lbd plugin check`: a plugin checked as LBD will use it, with a plain report.

    lbd plugin check FOLDER|ID [--sample FILE]... [--timeout SECONDS] [--no-languages]

One line per check, each `ok`, `FAILED` or `skipped`, then a count; the exit status is 1 when a
check failed (0 otherwise), so a plugin's CI can run it. What is checked, in order:

1. **The manifest**: read and checked (every key known, the schemas, the references), and how LBD
   found it: a project folder's `pyproject.toml`, or an installed package's file list (`RECORD`)
   or its folder (an editable install whose file list doesn't name it).
2. **`requires_lbd`** against this LBD, and the package's id and version as LBD reads them.
3. **The package's files** the manifest names (icons, a page's HTML, style presets).
4. **Importing** each module the manifest's functions are in, in a fresh process of the plugin's,
   one by one: it must import without side effects (no printing, no files written, no
   connections, no programs or threads started) and within 20 s.
5. **Each contribution called** on LBD's sample data (`lbd.plugins.testing`: grids, an `.lbd`
   sample file, and for converters and readers a sample file of theirs found in the project's
   `tests/` folder or given with `--sample`), with its parameters' defaults, in the plugin's own
   process, as LBD's worker calls it (the kind's time limit; `--timeout` makes every limit
   shorter): the call must work and answer what its kind returns. Drawing parts draw a figure of
   the sample file with `lbd.plot`. A call LBD can't make with defaults alone (a parameter without
   a default) is skipped, saying why. Besides the answer:
   - operations and analyses must not read the plugin's settings (they get none: anything that
     changes a result is a parameter);
   - a file the call was given must be unchanged afterwards (a plugin never changes a measurement
     file: LBD Viewer refuses it);
   - a plugin that doesn't declare internet use must not connect to another computer.
6. **A converter's files read in every programming language** LBD has a module for: each
   language's reader (`[crosslang] read` in `languages/<id>/language.toml`, from an LBD source
   checkout) reads the `.lbd` files the converter's datasets became. A language whose program
   isn't installed is skipped, never failed (`--no-languages`: none).

The calls run in a Python process of the plugin's own, as in LBD Viewer, with the same trip of
JSON values and arrays between the processes (`lbd.plugins.testing`); LBD Viewer's worker itself
isn't started, so its file watcher isn't there (the check looks at the given files afterwards).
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

OK, FAILED, SKIPPED = "ok", "FAILED", "skipped"
IMPORT_LIMIT = 20.0              # seconds one module may take to import, as in LBD Viewer
DISPLAY_MAX = 256 * 1024         # the largest answer of a view, a Library section, a tab or a status item
DISPLAY_KINDS = ("views", "library_sections", "inspector_tabs", "status_items")
DRAWN_ON = ("curve", "heatmap")  # LBD's plot types a drawing part is tried on
CALLED_BY_LBD = ("converters", "readers", "operations", "analyses", "value_forms", "exporters", "commands",
                 "file_actions", "actions", "automations", "views", "library_sections", "inspector_tabs",
                 "status_items", "extractors")
DRAWING = ("plot_types", "drawing_additions", "axis_formats", "plot_options")
WORKER_NOTE = ("The calls ran in a process of the plugin's own, as LBD Viewer runs them; LBD Viewer's worker "
               "itself wasn't started (its file watcher isn't here: the files given were compared afterwards).")


@dataclass
class Line:
    """One line of the report: `status` (ok, FAILED or skipped), `what` was checked, `text`."""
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
        found = in_development_folder(path.resolve())[0]
        return found, "its project folder's pyproject.toml (as lbd-view --plugin-dev loads it)", path.resolve()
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
        for key in ("function", "probe", "fits", "projection"):
            ref = getattr(c, key, None)
            if isinstance(ref, str) and ":" in ref:
                module = ref.partition(":")[0]
                if module not in out:
                    out.append(module)
    return out


def _parameter(name: str, schema: Dict[str, Any], fill: Dict[str, Any]) -> Any:
    """The value check gives a parameter: LBD's own (a file, the files, a range), else its default."""
    kind = schema.get("x-lbd-kind")
    if kind in ("file", "files"):
        if kind not in fill:
            raise _Skip(f"its parameter {name!r} is a {kind} LBD fills, and check has no such file for it")
        return fill[kind]
    if "default" in schema:
        return schema["default"]
    if kind == "range":
        return None                                     # the whole data
    if kind == "point":
        return fill.get("point", 0.0)
    if "const" in schema:
        return schema["const"]
    if schema.get("enum"):
        return schema["enum"][0]
    for choice in schema.get("oneOf") or ():
        if isinstance(choice, dict) and "const" in choice:
            return choice["const"]
    raise _Skip(f"its parameter {name!r} has no default (check calls with the defaults only)")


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
            if kind in CALLED_BY_LBD:
                text = self._called_with_each_file(kind, c, what)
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
        from .testing import LIMITS

        limit = getattr(c, "seconds", None) or LIMITS.get(kind, 10.0)
        if self.timeout is not None:
            return self.timeout if limit is None else min(limit, self.timeout)
        return limit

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
            raise _Skip(f"it runs the converter {c.converter!r} (checked as converters/{c.converter})")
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
        if kind not in ("value_forms", "extractors", "readers", "views", "library_sections", "status_items"):
            args.update(_parameters(c, fill))
        before = {p: _digest(p) for p in given}
        seed = 1 if getattr(c, "random", False) else None
        called = self.plugin.call(what, seed=seed, limit=self._limit(kind, c), **args)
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
        text = self._answer(kind, c, called, args)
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

    def _answer(self, kind: str, c: Any, called: Any, args: Dict[str, Any]) -> str:
        """What the answer should be, by kind; raises _Wrong saying what it was instead."""
        import json

        import numpy as np

        from .api import Analysis, Grid

        v = called.value
        if kind == "operations":
            if not isinstance(v, Grid):
                raise _Wrong(f"an operation returns an lbd.plugins.Grid, not {_plain(v)}")
            return f"a Grid of {v.a.shape[0]} × {v.a.shape[1]}"
        if kind == "analyses":
            if not isinstance(v, Analysis):
                raise _Wrong(f"an analysis returns an lbd.plugins.Analysis, not {_plain(v)}")
            declared = _result_names(c, args)
            wrong = [n.name for n in v.numbers if n.name not in declared]
            if wrong:
                raise _Wrong(f"it returned numbers its manifest doesn't declare: {', '.join(wrong)} (declared: "
                             f"{', '.join(sorted(declared)) or 'none'}; add them to its results)")
            return f"an Analysis with {', '.join(n.name for n in v.numbers) or 'no numbers'}"
        if kind == "value_forms":
            z = args["z"]
            if not isinstance(v, np.ndarray) or v.shape != z.shape or np.iscomplexobj(v):
                raise _Wrong(f"a value form returns real numbers of the shape it was given {z.shape}, not "
                             f"{_plain(v) if not isinstance(v, np.ndarray) else f'an array {v.shape} of {v.dtype}'}")
            return f"real numbers of shape {v.shape}"
        if kind in ("converters", "readers"):
            text = f"{len(called.files)} dataset(s), written by LBD as .lbd files"
            if kind == "converters" and c.probe is not None:
                probe = self.plugin.call(f"{kind}/{c.name}", run="probe", path=args["path"]).value
                if probe is not True:
                    raise _Wrong(f"its probe {c.probe} said {probe!r} for its own sample file; it should say True")
                text += "; its probe says yes"
            if kind == "converters":
                self._converted = (f"{kind}/{c.name}", list(called.files))     # read after its own line
                self.lbd_files += [p for p in called.files if p not in self.lbd_files]
            return text
        if kind == "exporters":
            target = Path(args["target"])
            if not target.is_file() or target.stat().st_size == 0:
                raise _Wrong(f"it didn't write the file LBD gave it as `target` (an exporter writes there)")
            return f"wrote {target.stat().st_size} bytes"
        if kind == "extractors":
            if not isinstance(v, list) or len(v) != 1 or not (v[0] is None or isinstance(v[0], dict)):
                raise _Wrong(f"an extractor returns one dict (or None) per file it was given, not {_plain(v)}")
            columns = {col.name for col in c.columns}
            unknown = sorted(set(v[0] or {}) - columns)
            if unknown:
                raise _Wrong(f"it gave columns its manifest doesn't declare: {', '.join(unknown)}")
            return f"columns {', '.join(sorted(v[0] or {})) or 'none'} for the sample file"
        if kind in DISPLAY_KINDS:
            from .testing import encode

            size = len(json.dumps(encode(v, []), default=str))
            if size > DISPLAY_MAX:
                raise _Wrong(f"its answer is {size // 1024} KB as JSON; LBD shows at most {DISPLAY_MAX // 1024} KB")
        return f"answered {_plain(v)}"

    def _languages(self, what: str, files: Sequence[Path]) -> None:
        """A converter's files read by every language's reader (`[crosslang] read`)."""
        if not self.languages:
            return
        langs, why = _language_modules()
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
            for f in files:
                r = lang.run(cmd, file=str(f))
                if r.returncode != 0:
                    failed.append(f"{lang.id} couldn't read {f.name}: {(r.stderr or r.stdout).strip()[-400:]}")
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
    for r in c.results:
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


def _language_modules() -> Tuple[Optional[List[Any]], str]:
    """LBD's language modules (their manifests), from the LBD source checkout this `lbd` runs from;
    (None, why) when there is none."""
    import importlib.util

    repo = Path(__file__).resolve().parents[5]
    script = repo / "scripts" / "languages.py"
    if not script.is_file() or not (repo / "languages").is_dir():
        return None, ("the languages' readers come with LBD's source (its languages/ folder), and this lbd isn't "
                      "run from it: only Python read the files (as LBD itself)")
    module = sys.modules.get("lbd_languages")
    if module is None:
        spec = importlib.util.spec_from_file_location("lbd_languages", script)
        module = importlib.util.module_from_spec(spec)
        sys.modules["lbd_languages"] = module            # dataclasses look their module up there
        spec.loader.exec_module(module)
    return module.discover(), ""


def check(where: Union[str, Path], *, samples: Sequence[Path] = (), timeout: Optional[float] = None,
          languages: bool = True, say: Callable[[Line], None] = lambda line: None) -> List[Line]:
    """Check the plugin in the project folder (or installed with the id) `where`; the report's lines."""
    return Checker(where, samples=samples, timeout=timeout, languages=languages, say=say).run()


def summary(lines: Iterable[Line]) -> str:
    lines = list(lines)
    counts = {s: sum(1 for x in lines if x.status == s) for s in (FAILED, OK, SKIPPED)}
    return f"{counts[FAILED]} failed, {counts[OK]} ok, {counts[SKIPPED]} skipped."


def main_check(where: str, samples: Sequence[str], timeout: Optional[float], languages: bool) -> int:
    """`lbd plugin check`: the report printed; 0 when nothing failed, else 1."""
    started = time.monotonic()
    for stream in (sys.stdout, sys.stderr):              # a plugin's words in any console
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    print(f"lbd plugin check: {where}", flush=True)
    lines = check(where, samples=[Path(s) for s in samples], timeout=timeout, languages=languages,
                  say=lambda line: print(line, flush=True))
    print(WORKER_NOTE)
    print(f"{summary(lines)} ({time.monotonic() - started:.0f} s)")
    return 1 if any(x.status == FAILED for x in lines) else 0
