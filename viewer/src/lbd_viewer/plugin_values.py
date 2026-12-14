"""Values a plugin made for a file, shown beside the file's own values (plan 35 §9).

Two kinds, both named `<plugin-id>/<name>` (a name no value of a file can have, so they never
clash with the file's):

- **Kept in the file**: the datasets of a plugin's part `/plugins/<id>/` with the value attributes
  of spec §1.3 over the file's fixed axes (spec §1.10). Every page reads them, the Figure page
  too, and `lbd.plot` draws them (`lbd.plot.render.file_header` / `file_values`).
- **Made in Explore, not kept**: an analysis's values (its declared `values`, each result and its
  error), placed on the file's axes when its run ends (`plugin_explore.computed_values`). They are
  held here, in this viewer's memory, per file, until the viewer stops, a newer run of the same
  analysis replaces them or the file changes (a run is kept with the file's version it was made
  for: values made for another version of the file are never shown on it), and only Explore shows them (the Figure page draws the file). Where a
  value of the same name is kept in the file, the one made here is shown in Explore: the newer.
  **Keep in file** writes them into the plugin's part (asked first).

Explore reads its files through `header` and `with_values`, so its panels, cursors, cuts and
read-outs work on these values as on any other.
"""

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

import lbd

from . import versions

MOST_BYTES = 512 * 2**20       # values made in Explore kept at most, all files together (the oldest go first)


def _key(path: Any) -> str:
    return os.path.normcase(str(Path(path).resolve()))


class Made:
    """The values made in Explore, not kept in their file: per file, per (plugin, analysis), each
    run with the file's version (`versions.content`) it was made for."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        # file key -> (plugin id, analysis name) -> (file version, {value name: lbd.Value}); insertion order = age
        self._by_file: Dict[str, Dict[Tuple[str, str], Tuple[str, Dict[str, Any]]]] = {}

    def put(self, path: Any, plugin: str, analysis: str, values: Dict[str, Any], version: str) -> None:
        """The values of a run of `analysis` on the file's `version` (replacing the last run's)."""
        with self._lock:
            runs = self._by_file.setdefault(_key(path), {})
            runs.pop((plugin, analysis), None)
            runs[(plugin, analysis)] = (version, dict(values))
            self._trim()

    def _trim(self) -> None:
        def size() -> int:
            return sum(int(np.asarray(v.data).nbytes) for runs in self._by_file.values()
                       for _, vs in runs.values() for v in vs.values())

        while size() > MOST_BYTES:
            for k, runs in list(self._by_file.items()):
                if runs:
                    runs.pop(next(iter(runs)))
                    break
            else:
                return

    def of(self, path: Any) -> Dict[str, Any]:
        """{name: lbd.Value} made for the file at `path` as it is now (the newest run's last). A
        run made for another version of the file (rewritten, measured again) is dropped."""
        from . import analysis_tab

        analysis_tab.store().look(path)            # (those kept from before: still of this data?)
        try:
            now: Optional[str] = versions.content(path)
        except OSError:                            # gone: nothing of it is shown
            now = None
        with self._lock:
            runs = self._by_file.get(_key(path), {})
            for k, (version, vs) in list(runs.items()):
                if version == now:
                    continue
                if now is not None and versions.same_data(path, version, now):
                    runs[k] = (now, vs)             # only LBD wrote into the file since, never its data
                else:
                    runs.pop(k)
            out: Dict[str, Any] = {}
            for _, vs in runs.values():
                out.update(vs)
            return out

    def drop(self, path: Any, plugin: str, analysis: str) -> None:
        """A run's values are in the file now: the file's are listed, not these as well ("not saved")."""
        with self._lock:
            self._by_file.get(_key(path), {}).pop((plugin, analysis), None)

    def renamed(self, old: Any, new: Any) -> None:
        with self._lock:
            runs = self._by_file.pop(_key(old), None)
            if runs is not None:
                self._by_file[_key(new)] = runs

    def forget_all(self) -> None:
        with self._lock:
            self._by_file.clear()

    def forget(self, path: Any, plugin: Optional[str] = None) -> None:
        with self._lock:
            runs = self._by_file.get(_key(path), {})
            for k in [k for k in runs if plugin is None or k[0] == plugin]:
                runs.pop(k)


_MADE = Made()


def made() -> Made:
    """The viewer's one store of values made in Explore."""
    return _MADE


def _add_made(d: Any, path: Any, data: Any) -> Any:
    for name, v in made().of(path).items():
        want = data is True or (not isinstance(data, bool) and name in data)
        v2 = lbd.Value(name, v.data if want else None, list(v.axes), unit=v.unit, label=v.label,
                       shape=tuple(v.shape), dtype=v.dtype)
        v2._owner = d
        d.values[name] = v2
    return d


def _finished(path: Any) -> bool:
    """A finished .lbd file: one being measured (`.lbd.writing`) holds no plugin's values (LBD
    never writes into it) and is read as it grows."""
    return not str(path).lower().endswith(".writing")


def header(path: Any, header_only: Any) -> Any:
    """`header_only` (the file's `lbd.info`) with the values plugins keep in the file and those made
    in Explore, without their data."""
    if not _finished(path):
        return header_only
    lbd.io.with_plugin_values(header_only, path, data=False)
    return _add_made(header_only, path, False)


def with_values(d: Any, path: Any, names: Sequence[str]) -> Any:
    """`d` (the file read with its own values of `names`) with the plugins' values of `names` read:
    from the file's part, or made in Explore."""
    if not _finished(path):
        return d
    theirs = [n for n in names if "/" in n]
    lbd.io.with_plugin_values(d, path, data=theirs)
    return _add_made(d, path, theirs)


def own(names: Sequence[str]) -> List[str]:
    """The file's own of `names` (what the reader reads)."""
    return [n for n in names if "/" not in n]


def listed(path: Any, summary_values: List[Dict[str, Any]], explore: bool) -> List[Dict[str, Any]]:
    """The page's value list entries for the plugins' values of a file (as `file_summary` lists the
    file's): those kept in it (each marked `plugin`, `kept`), and with `explore` those made in
    Explore (marked `kept` False). Their warnings go to the request's collected warnings."""
    out: List[Dict[str, Any]] = []
    if not _finished(path):
        return out
    kept = lbd.io._plugin_values(path, data=False)
    mine = made().of(path) if explore else {}
    for name, v in {**kept, **mine}.items():
        of = getattr(v, "_kept", None) or {}
        if of.get("role") in ("error", "state"):        # drawn as error bars, shown in the analysis's tab: no values to plot
            continue
        out.append({**({"group": {"id": name.rsplit("/", 1)[0], "title": of["title"], "of": of.get("of")}} if "group" in of else {}),
                    "name": name, "unit": v.unit, "label": v.label, "axes": list(v.axes), "shape": list(v.shape),
                    "point": None, "dtype": v.dtype, "complex": v.dtype.startswith("complex"), "categories": None,
                    "plugin": name.split("/", 1)[0], "kept": name not in mine})
    taken = {v["name"] for v in summary_values}
    return [v for v in out if v["name"] not in taken]

