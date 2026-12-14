"""Earlier versions of what LBD Viewer replaces or removes in a data file (plan 39 step 6): its saved view, its metadata, its labels
and plugins' results, so each can be brought back. Never its measured data, which the viewer doesn't change.

Every change of a data file goes through `files.edit_data_file`. With `done` (the change in words) it looks at these parts before and
after (`Before`), and what was there and isn't any more goes into LBD's database on this computer (`kept.Kept`, set as `keep_in`). A
change that is refused keeps nothing. Each part is kept as a small HDF5 file of its own; labels, which live in the folder's label
file, as JSON (`labels_replaced`).

Bringing one back is a change as any other, so what it replaces becomes an earlier version too."""

from __future__ import annotations

import io
import json
import time
from typing import Any, Dict, List, Optional, Tuple

from . import copies

MOST = 50 * 2**20            # bytes of a part: a larger one isn't kept
SOON = 600.0                 # labels changed again within this time are one change: the version before the first is kept
KINDS = {"view": "Saved view", "meta": "Metadata", "labels": "Labels", "results": "Results"}

_keep: Any = None            # kept.Kept


def keep_in(kept: Any) -> None:
    global _keep
    _keep = kept


def _parts(f: Any) -> Dict[Tuple[str, str], Any]:
    """{(kind, name): group} of what can have an earlier version, as it is in the open file."""
    import h5py

    out: Dict[Tuple[str, str], Any] = {}
    for kind, where in (("view", "plot"), ("meta", "meta")):
        if isinstance(f.get(where), h5py.Group) and (len(f[where]) or len(f[where].attrs)):
            out[(kind, "")] = f[where]
    for plugin, g in (f["plugins"].items() if isinstance(f.get("plugins"), h5py.Group) else ()):
        if not isinstance(g, h5py.Group):
            continue
        if any(isinstance(x, h5py.Dataset) for x in g.values()) or not len(g):
            out[("results", plugin)] = g
        else:
            out.update({("results", f"{plugin}/{n}"): x for n, x in g.items() if not n.startswith(".")})
    return out


def _size(g: Any) -> int:
    import h5py

    total = [0]
    g.visititems(lambda _, o: total.__setitem__(0, total[0] + o.id.get_storage_size()) if isinstance(o, h5py.Dataset) else None)
    return total[0]


class Before:
    """The parts of a file as they are before a change."""

    def __init__(self, f: Any) -> None:
        import h5py

        self.parts: Dict[Tuple[str, str], Tuple[str, bytes, str]] = {}
        for key, g in _parts(f).items():
            if _size(g) > MOST:
                continue
            with h5py.File("part", "w", driver="core", backing_store=False) as own:
                f.copy(g, own, name="part")
                if key[0] == "results" and "/" in key[1]:    # what says whose part it is in (spec §1.10), should that go too
                    for k, v in g.parent.attrs.items():
                        own.attrs[k] = v
                own.flush()
                self.parts[key] = (copies._sum(g), own.id.get_file_image(), _words(key[0], g))

    def gone(self, f: Any) -> List[Tuple[str, str, str, bytes]]:
        """(kind, name, in words, its bytes) of each part that isn't there any more as it was."""
        now = {key: copies._sum(g) for key, g in _parts(f).items()}
        return [(kind, name, text, body) for (kind, name), (digest, body, text) in self.parts.items() if now.get((kind, name)) != digest]


def _words(kind: str, g: Any) -> str:
    if kind == "view":
        try:
            spec = json.loads(copies._text(g.attrs.get("spec")) or "{}")
            return ", ".join([str(spec.get("kind") or "a view"), *map(str, spec.get("values") or [])]) if spec else "a style"
        except ValueError:
            return "a view"
    if kind == "results":
        return copies._text(g.attrs.get("label")) or f"results of the plugin {g.name.split('/')[2]}"
    keys: Dict[str, str] = {}
    copies._meta(g, "", keys)
    return f"{len(keys)} entr{'y' if len(keys) == 1 else 'ies'}: {copies._some(sorted(keys))}"


def keep(path: Any, ident: Optional[str], done: str, parts: List[Tuple[str, str, str, bytes]]) -> None:
    if _keep is not None:
        _keep.put_versions(path, ident, done, parts)


def labels_replaced(path: Any, ident: Optional[str], entry: Optional[Dict[str, Any]]) -> None:
    """The labels of a file before the user changed them in LBD Viewer."""
    from . import labels

    if _keep is None or entry is None or not labels.has_labels(entry):
        return
    last = next((v for v in _keep.versions(path, ident) if v["kind"] == "labels"), None)
    if last is not None and time.time() - last["kept"] < SOON:
        return
    mine = {k: entry.get(k) for k in (*labels.SCALARS, *labels.LISTS)}
    words = [*(["star"] if mine["star"] else []), *([mine["project"]] if mine["project"] else []), *(mine["users"] or []), *(mine["tags"] or []),
             *([f"“{mine['comment'][:40]}”"] if mine["comment"] else [])]
    keep(path, ident, "labels changed", [("labels", "", ", ".join(words), json.dumps(mine, ensure_ascii=False).encode())])


def listed(path: Any, ident: Optional[str]) -> List[Dict[str, Any]]:
    """A file's earlier versions for the page, the newest first."""
    return [] if _keep is None else [{**v, "title": KINDS.get(v["kind"], v["kind"])} for v in _keep.versions(path, ident)]


def labels_of(body: bytes) -> Dict[str, Any]:
    return json.loads(body.decode())


def put_back(kind: str, name: str, body: bytes) -> Any:
    """The change (for `files.edit_data_file`) that puts a part back as it was."""
    import h5py

    where = {"view": "plot", "meta": "meta"}.get(kind) or f"plugins/{name}"

    def change(f: Any) -> None:
        with h5py.File(io.BytesIO(body), "r") as own:
            if where in f:
                del f[where]
            parent, _, last = where.rpartition("/")
            new = bool(parent) and parent not in f
            g = f.require_group(parent) if parent else f
            own.copy(own["part"], g, name=last)
            if new:
                for k, v in own.attrs.items():
                    g.attrs[k] = v
    return change
