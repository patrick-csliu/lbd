"""What differs between two copies of one measurement, in words (plan 39 step 5): first whether the **measured data** is the same,
then what else isn't: the title, metadata, the saved view, and plugins' results by the names written in the file ("Fit of S21
along Frequency: Lorentzian"). LBD knows nothing of what those results are.

A file is read once per version, part by part, into checksums (`parts`). Measured data is what the spec says it is (§7.1): the
axes and values with their units and what gives their numbers a meaning, not their display names. Labels never count: they are
shared by copies (library_labels.py)."""

from __future__ import annotations

import hashlib
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from . import versions

DATA = ("axes", "values", "measured")          # the groups that hold measured data (spec §1.2, §1.3, §1.7, §1.8)
NOT_DATA = ("label",)                          # an attribute in them that is a display name
HEAD = {"title": "title", "description": "description", "created": "date (created)"}
KEPT = 64                                      # files whose parts are remembered

_lock = threading.Lock()
_seen: "OrderedDict[Tuple[str, str], Dict[str, Any]]" = OrderedDict()


def parts(path: Any) -> Dict[str, Any]:
    """{"data": {"values/S21": checksum, …}, "head": {title …}, "view": checksum or None, "meta": {key: text}, "results": {"<plugin>/<group>":
    (name, checksum)}, "other": checksum or None} of a data file."""
    key = (str(Path(path).resolve()), versions.content(path))
    with _lock:
        if key in _seen:
            _seen.move_to_end(key)
            return _seen[key]
    out = _read(path)
    with _lock:
        _seen[key] = out
        while len(_seen) > KEPT:
            _seen.popitem(last=False)
    return out


def _read(path: Any) -> Dict[str, Any]:
    import h5py
    from lbd import _safe_edit

    _safe_edit.undo_for(path)
    with h5py.File(path, "r") as f:
        data = {f"{group}/{n}": _sum(x, NOT_DATA) for group in DATA if isinstance(f.get(group), h5py.Group) for n, x in f[group].items()}
        meta: Dict[str, str] = {}
        if isinstance(f.get("meta"), h5py.Group):
            _meta(f["meta"], "", meta)
        results: Dict[str, Tuple[str, str]] = {}
        for plugin, g in (f["plugins"].items() if isinstance(f.get("plugins"), h5py.Group) else ()):
            sets = {n: x for n, x in g.items() if isinstance(x, h5py.Group)} if isinstance(g, h5py.Group) else {}
            for name, x in sets.items():
                results[f"{plugin}/{name}"] = (_text(x.attrs.get("label")) or f"results of the plugin {plugin}", _sum(x, ("written",)))
            if isinstance(g, h5py.Dataset) or any(n not in sets for n in g) or not sets:
                results[plugin] = (f"results of the plugin {plugin}", _sum(g, ("written", "from", "version"), leave=tuple(sets)))
        rest = [n for n in f if n not in (*DATA, "meta", "plot", "plugins", "labels")]
        other = hashlib.sha256()
        for n in sorted(rest):
            _add(other, f[n], n)
        return {"data": data, "head": {k: _text(f.attrs.get(k)) for k in HEAD},
                "view": _sum(f["plot"], ("matplotlib",)) if "plot" in f else None, "meta": meta, "results": results,
                "other": other.hexdigest() if rest else None}


def _text(v: Any) -> str:
    return v.decode("utf-8", "replace") if isinstance(v, bytes) else "" if v is None else str(v)


def _sum(obj: Any, without: Sequence[str] = (), leave: Sequence[str] = ()) -> str:
    h = hashlib.sha256()
    _add(h, obj, "", without, leave)
    return h.hexdigest()


def _add(h: Any, obj: Any, name: str, without: Sequence[str] = (), leave: Sequence[str] = ()) -> None:
    """Everything in `obj` (its attributes but `without`, its children but `leave`) into the checksum, in sorted order."""
    import h5py
    import numpy as np

    h.update(f"\n{name}:".encode())
    for key in sorted(obj.attrs):
        if key not in without:
            v = obj.attrs[key]
            h.update(f"@{key}={v.tolist() if isinstance(v, np.ndarray) else v!r}".encode("utf-8", "replace"))
    if isinstance(obj, h5py.Dataset):
        h.update(f"{obj.dtype}{obj.shape}".encode())
        if obj.ndim == 0:
            h.update(repr(obj[()]).encode("utf-8", "replace") if obj.dtype.kind == "O" else np.asarray(obj[()]).tobytes())
            return
        row = max(1, obj.dtype.itemsize * int(np.prod(obj.shape[1:], dtype=np.int64)))
        step = max(1, (1 << 20) // row)
        for i in range(0, obj.shape[0], step):
            block = obj[i:i + step]
            h.update(repr(block.tolist()).encode("utf-8", "replace") if obj.dtype.kind == "O" else np.ascontiguousarray(block).tobytes())
        return
    for child in sorted(obj):
        if child not in leave:
            _add(h, obj[child], f"{name}/{child}", without)


def _meta(g: Any, prefix: str, out: Dict[str, str]) -> None:
    """Every metadata entry: its key ("fridge/T_mxc") with its value's checksum."""
    import h5py
    import numpy as np

    for k in g.attrs:
        v = g.attrs[k]
        out[f"{prefix}{k}"] = repr(v.tolist() if isinstance(v, np.ndarray) else v)
    for k, x in g.items():
        if isinstance(x, h5py.Group):
            _meta(x, f"{prefix}{k}/", out)
        else:
            out[f"{prefix}{k}"] = _sum(x)


def compare(mine: Dict[str, Any], theirs: Dict[str, Any]) -> Dict[str, Any]:
    """{"data_same": bool, "differs": [what isn't the same, in words: which measured data, then the rest]}."""
    names = sorted(n for n in {*mine["data"], *theirs["data"]} if mine["data"].get(n) != theirs["data"].get(n))
    out = [_some(names)] if names else []
    out += [word for k, word in HEAD.items() if mine["head"][k] != theirs["head"][k]]
    keys = sorted(k for k in {*mine["meta"], *theirs["meta"]} if mine["meta"].get(k) != theirs["meta"].get(k))
    if keys:
        out.append(f"metadata ({_some(keys)})")
    if mine["view"] != theirs["view"]:
        out.append("the saved view")
    out += [_named(g, mine["results"].get(g) or theirs["results"].get(g)) for g in sorted({*mine["results"], *theirs["results"]})
            if (mine["results"].get(g) or ("", ""))[1] != (theirs["results"].get(g) or ("", ""))[1]]
    if mine["other"] != theirs["other"]:
        out.append("other contents")
    return {"data_same": not names, "differs": out}


def only_in(mine: Dict[str, Any], others: Sequence[Dict[str, Any]]) -> List[str]:
    """What this copy has and none of the others, in words: what goes with it."""
    out = []
    if all(mine["data"] != o["data"] for o in others):
        out.append("its measured data")
    keys = sorted(k for k, v in mine["meta"].items() if all(o["meta"].get(k) != v for o in others))
    if keys:
        out.append(f"metadata ({_some(keys)})")
    if mine["view"] is not None and all(mine["view"] != o["view"] for o in others):
        out.append("its saved view")
    out += [_named(g, r) for g, r in sorted(mine["results"].items()) if all((o["results"].get(g) or ("", ""))[1] != r[1] for o in others)]
    if mine["other"] is not None and all(mine["other"] != o["other"] for o in others):
        out.append("other contents")
    return out


def _named(group: str, result: Optional[Tuple[str, str]]) -> str:
    """A plugin's results by the name in the file, with the plugin's id; one without a name is named by the plugin alone."""
    name, plugin = result[0] if result else group, group.split("/", 1)[0]
    return name if name.startswith("results of the plugin ") else f"“{name}” ({plugin})"


def _some(keys: List[str]) -> str:
    return ", ".join(keys[:3]) + (f" and {len(keys) - 3} more" if len(keys) > 3 else "")
