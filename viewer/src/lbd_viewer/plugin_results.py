"""A plugin's results kept in a data file, and its metadata proposals (plan 30e, steps 3d.10–11).

**Plugins hand results, LBD writes** (plan 30 §2), and only after you confirm. A call that was
given a file (a file action, an action on selected files) may return, alone or in a list:

- `lbd.plugins.FileResults(file, results, text)`: results to keep in that file's part
  `/plugins/<plugin-id>/` (spec §1.10). Only a plugin whose manifest declares
  `extra = { writes = true }`. LBD writes the group whole (replacing the plugin's earlier one),
  with the attributes `plugin`, `version`, `written` (UTC, milliseconds, `Z`) and `from` (JSON:
  the contribution and its parameters).
- `lbd.plugins.MetaProposal(file, changes, why)`: changes to the file's `/meta`. LBD shows each
  key old → new with a tick box and writes only the ticked keys.

`Proposals.collect` takes them out of the call's answer (the page gets the rest of the value as
before) and checks each before anything is shown: the file is one the call was given, in the open
folders, a finished `.lbd` (never `.lbd.writing`), every value storable (as metadata is, or an
array). Each is kept here, with the file's version at that moment, until the page answers
(`apply` with the ticked keys, or `drop`), at most `KEEP_FOR` seconds.

`apply` writes through `files.edit_data_file` (in place or copy and swap, by the setting; one
writer per file; a file being written refused), with `expect` = that version: a file changed since
it was shown is refused with the reason and nothing is written. Neither is measured data (spec
§7.1): no request to change measured data is needed and no `edited` entry is added. Measured data,
labels, saved views and every other part of the file are never touched: the change opens only
`/plugins/<plugin-id>` or the ticked `/meta` entries. The plugin's log records what was written.

`parts(path)` lists the plugin parts a file has (the file's details show them, with Remove);
`remove(path, plugin_id, version, group)` deletes one, or one set of results in it, the same careful way.
"""

from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, Sequence

import numpy as np

import lbd.io

KEEP_FOR = 3600.0          # seconds a proposal waits for the page's answer
KEEP_MOST = 50             # proposals kept at most (the oldest dropped first)
NEW = ".new"               # what is being written, before it takes its place
ATTRIBUTES = ("plugin", "version", "written", "from")   # spec §1.10: LBD's own, never a result's name
TEXT_MAX = 200             # characters of a value shown old → new
# the calls the user starts and whose answer the page says (runAndSay): only their answers are asked
ASKING_KINDS = ("commands", "file_actions", "actions")


class Refused(ValueError):
    """What LBD couldn't take from a plugin, or can't write now: the words say why and what to do."""

    cause = lbd.io.A_PLUGIN         # plan 30 §3d.2: mostly a plugin's answer LBD can't take


@dataclass
class Proposal:
    id: int
    kind: str                       # "results" or "meta"
    plugin: str
    plugin_name: str
    version: str
    call_id: Optional[int]
    path: Path
    file_version: str
    made: float
    payload: Dict[str, Any]         # results: {name: value}; meta: {key: new value}
    text: str                       # the plugin's words (FileResults.text, MetaProposal.why)
    origin: Dict[str, Any] = field(default_factory=dict)       # `from`: what made the results
    olds: Dict[str, Any] = field(default_factory=dict)         # meta: each key's value now (or absent)
    writing: bool = False           # an answer is being written now (a second one waits its turn)
    screen: bool = False            # asked by the plugin's own screen (lbd.call), not by a menu: said so (30h #10)
    groups: bool = False            # results: only the groups named replace the part's, the others stay (plan 36)
    meta: Dict[str, Any] = field(default_factory=dict)         # results: metadata offered in the same question
    after: Optional[Callable[[], None]] = None                 # called once it is written
    meta_gone: List[str] = field(default_factory=list)         # entries of earlier results taken out with it
    title: str = ""                 # results: what they are, by name ("Fit of S21 along Frequency: Lorentzian")
    waiting: List[str] = field(default_factory=list)           # others like it that aren't in the file yet, by name

    def page(self) -> Dict[str, Any]:
        out = {"id": self.id, "kind": self.kind, "plugin": self.plugin, "plugin_name": self.plugin_name,
               "version": self.version, "path": str(self.path), "name": self.path.name,
               **({"screen": True} if self.screen else {})}
        if self.kind == "results":
            return {**out, "text": self.text, "contents": contents_text(self.payload),
                    "replaces": bool(self.olds.get("replaces")), "replaced": self.olds.get("replaced", ""),
                    "title": self.title, "waiting": list(self.waiting), "groups": self.groups, "gone": list(self.meta_gone),
                    **({"changes": self._changes(self.meta, self.olds["meta"])} if self.meta else {})}
        return {**out, "why": self.text, "changes": self._changes(self.payload, self.olds)}

    @staticmethod
    def _changes(new: Dict[str, Any], olds: Dict[str, Any]) -> List[Dict[str, Any]]:
        return [{"key": k, "old_text": value_text(olds[k]) if k in olds else None, "new_text": value_text(v)}
                for k, v in new.items()]


# ---- what a value is, in words

def value_text(v: Any) -> str:
    """A metadata value as the dialog shows it (cut at TEXT_MAX characters)."""
    if isinstance(v, np.ndarray):
        v = v.tolist()
    if isinstance(v, (list, tuple)):
        text = ", ".join(str(x) for x in v)
    elif isinstance(v, bool):
        text = "true" if v else "false"
    else:
        text = str(v)
    return text if len(text) <= TEXT_MAX else text[:TEXT_MAX - 1] + "…"


def contents_text(results: Dict[str, Any]) -> str:
    """What results hold, in words: "2 numbers, 1 text, 1 array of 401 numbers" (true and false are kept as the numbers 1 and 0,
    as metadata keeps them)."""
    counts: Dict[str, int] = {}
    arrays: List[int] = []

    def walk(d: Dict[str, Any]) -> None:
        for v in d.values():
            if _is_data_value(v):
                counts["value over the file's axes"] = counts.get("value over the file's axes", 0) + 1
            elif isinstance(v, dict):
                counts["group"] = counts.get("group", 0) + 1
                walk(v)
            elif isinstance(v, np.ndarray):
                arrays.append(int(v.size))
            elif isinstance(v, str):
                counts["text"] = counts.get("text", 0) + 1
            elif isinstance(v, (list, tuple)):
                counts["list"] = counts.get("list", 0) + 1
            else:
                counts["number"] = counts.get("number", 0) + 1

    walk(results)
    parts = [f"{n} {word}{'s' if n != 1 else ''}" for word, n in
             (("number", counts.get("number", 0)), ("text", counts.get("text", 0)), ("list", counts.get("list", 0)),
              ("group", counts.get("group", 0))) if n]
    n = counts.get("value over the file's axes", 0)
    if n:
        parts.insert(0, f"{n} value{'s' if n != 1 else ''} over the file's axes")
    if arrays:
        size = f"{arrays[0]} numbers" if len(arrays) == 1 else f"{sum(arrays)} numbers in all"
        parts.append(f"{len(arrays)} array{'s' if len(arrays) != 1 else ''} of {size}")
    return ", ".join(parts) or "nothing"


# ---- checking what a plugin handed back

def _is_data_value(v: Any) -> bool:
    return type(v).__name__ == "DataValue" and type(v).__module__ == "lbd.plugins.api"


def check_data_values(path: Path, results: Dict[str, Any]) -> None:
    """Each `DataValue` of the results over the file's fixed axes, one number per point (plan 35
    §9); Refused naming the first that isn't."""
    import h5py

    mine = {k: v for k, v in results.items() if _is_data_value(v)}
    for name, v in results.items():                  # the groups directly below may hold them too
        if isinstance(v, dict):
            mine.update({f"{name}/{k}": x for k, x in v.items() if _is_data_value(x)})
    if not mine:
        return
    with h5py.File(path, "r") as f:
        g = f.get("axes")
        lengths = {n: int(a.shape[0]) for n, a in g.items()
                   if isinstance(a, h5py.Dataset) and a.ndim == 1} if isinstance(g, h5py.Group) else {}
    for name, v in mine.items():
        unknown = [a for a in v.axes if a not in lengths]
        if unknown:
            raise Refused(f"results/{name}: {path.name} has no fixed axis {unknown[0]!r} (its fixed axes: "
                          f"{', '.join(lengths) or 'none'})")
        want = tuple(lengths[a] for a in v.axes)
        if tuple(v.data.shape) != want:
            raise Refused(f"results/{name}: its data has the shape {tuple(v.data.shape)}; over "
                          f"{', '.join(v.axes) or 'no axes'} it needs one number per point, {want}")

def _name_problem(name: Any, top: bool) -> Optional[str]:
    from lbd.io import _NAME_RE

    if not isinstance(name, str) or not _NAME_RE.match(name):
        return (f"{name!r} isn't a name the file format allows (spec §4: a letter, then letters, digits or _, "
                "at most 63)")
    if top and name in ATTRIBUTES:
        return f"'{name}' is LBD's own attribute of the part ({', '.join(ATTRIBUTES)}); use another name"
    return None


def checked_results(results: Any, where: str = "results", top: bool = True, level: int = 0) -> Dict[str, Any]:
    """The results as they will be written: arrays as numpy arrays of numbers, attributes as
    metadata holds them (checked as metadata is, at most 64 KB each), groups as dicts. Raises
    Refused naming the first problem."""
    import lbd
    from lbd.io import _meta_to_attr, _normalize_dtype

    if not isinstance(results, dict):
        raise Refused(f"{where} should be a dict {{name: value}}, not a {type(results).__name__}")
    out: Dict[str, Any] = {}
    for name, v in results.items():
        problem = _name_problem(name, top)
        if problem:
            raise Refused(f"{where}: {problem}")
        here = f"{where}/{name}"
        if _is_data_value(v):
            if level > 1:
                raise Refused(f"{here}: a DataValue is kept at the top of the results or in a group there, not deeper")
            data = np.asarray(v.data)
            if data.dtype.kind == "b":
                raise Refused(f"{here}: a DataValue holds numbers, not true and false")
            if v.role not in ("", "summary", "state"):
                raise Refused(f"{here}: a DataValue's role is \"summary\" or \"state\" (or left out), not {v.role!r}")
            if v.error_of and not _is_data_value(results.get(v.error_of)):
                raise Refused(f"{here}: it is the error of {v.error_of!r}, which isn't a DataValue beside it")
            out[name] = type(v)(_normalize_dtype(data, here, quiet=True), list(v.axes), unit=str(v.unit),
                                label=str(v.label), error_of=str(v.error_of), role=str(v.role))
        elif isinstance(v, dict):
            out[name] = checked_results(v, here, top=False, level=level + 1)
        elif isinstance(v, np.ndarray) and v.ndim > 0:
            if v.dtype.kind not in "biufc":
                raise Refused(f"{here}: an array of {v.dtype} can't be kept; arrays hold numbers (texts go in a list)")
            out[name] = _normalize_dtype(v.astype(np.uint8) if v.dtype.kind == "b" else v, here, quiet=True)
            if v.dtype.kind == "b":
                out[name] = (out[name], "bool")
        else:
            try:
                _meta_to_attr(v.item() if isinstance(v, np.ndarray) else v, here)
            except lbd.LBDError as e:
                raise Refused(str(e)) from None
            out[name] = v.item() if isinstance(v, np.ndarray) else v
    return out


def _read(path: Path, read: Any) -> Any:
    """`read(path)`, a file that can't be read (locked by another program, damaged, deleted since
    the call) refused with the reason: the call's other results are still shown."""
    try:
        return read(path)
    except (OSError, lbd.LBDError) as e:
        refused = Refused(f"{path.name} couldn't be read ({e}); nothing is proposed for it. Check that it exists and "
                          "isn't open in another program, then run the action again")
        refused.cause = lbd.io.YOUR_FILE if isinstance(e, lbd.LBDError) else lbd.io.THE_COMPUTER
        raise refused from None


def _meta_key_problem(key: Any) -> Optional[str]:
    if not isinstance(key, str) or not key or any(p in ("", ".", "..") for p in key.split("/")):
        return f"{key!r} isn't a metadata key (text; a nested key's parts joined by '/', e.g. \"fridge/T_mxc\")"
    import unicodedata

    hidden = next((c for c in key if unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp")), None)
    if hidden is not None:                           # HDF5 cuts a name at NUL: it would write another key (review 30h #3)
        return (f"the metadata key {key!r} has a control or hidden character (U+{ord(hidden):04X}); a key is "
                "plain text")
    from lbd.plugins.derived import META_KEY

    if key.split("/")[0] == META_KEY:                # LBD's own note (lbd/plugins/derived.py)
        return (f"'{key}' is part of '{META_KEY}', LBD's own note of where the file came from; a plugin can't "
                "change it")
    return None


def _old_value(meta: Dict[str, Any], key: str) -> Tuple[bool, Any]:
    """(whether the file has the entry, its value); Refused when the key can't hold a value: a
    group of entries there, or a value where a group of entries would be."""
    node: Any = meta
    parts = key.split("/")
    for i, part in enumerate(parts):
        if not isinstance(node, dict):
            raise Refused(f"metadata '{'/'.join(parts[:i])}' is a value, not a group of entries, so '{key}' can't be "
                          "made under it")
        if part not in node:
            return False, None
        node = node[part]
    if isinstance(node, dict):
        raise Refused(f"metadata '{key}' is a group of entries; propose its entries one by one ('{key}/<entry>')")
    return True, node


def _same(a: Any, b: Any) -> bool:
    """Whether a proposed value is what the file holds already (then nothing is asked)."""
    a = a.tolist() if isinstance(a, np.ndarray) else a
    b = b.tolist() if isinstance(b, np.ndarray) else b
    if isinstance(a, (list, tuple)) or isinstance(b, (list, tuple)):
        return isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)) and len(a) == len(b)             and all(_same(x, y) for x, y in zip(a, b))
    if isinstance(a, str) or isinstance(b, str):
        return isinstance(a, str) and isinstance(b, str) and a == b
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    try:
        x, y = np.asarray(a), np.asarray(b)
        return x.shape == y.shape and x.dtype.kind not in "OUS" and y.dtype.kind not in "OUS"             and bool(np.array_equal(x, y))
    except Exception:                                  # noqa: BLE001 - different kinds: not the same
        return False


# ---- the proposals waiting for the page

class Proposals:
    """The proposals waiting for the user's answer (one store per viewer; `for_state`)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._items: Dict[int, Proposal] = {}
        self._next = 1

    def _keep(self, p: Proposal) -> None:
        with self._lock:
            now = time.monotonic()
            for k in [k for k, q in self._items.items() if now - q.made > KEEP_FOR]:
                del self._items[k]
            while len(self._items) >= KEEP_MOST:
                del self._items[min(self._items)]
            p.id = self._next
            self._next += 1
            self._items[p.id] = p

    def hold(self, proposal_id: int) -> Proposal:
        """The proposal, held while its answer is written (`release`): it stays waiting until it is
        written, so an answer refused for now (the file open in another program, being moved
        between pages) can be given again."""
        with self._lock:
            p = self._items.get(proposal_id)
            if p is not None and time.monotonic() - p.made > KEEP_FOR:
                del self._items[proposal_id]
                p = None
            if p is None:
                raise LookupError(f"there is no proposal {proposal_id} waiting: it was answered already, or it waited "
                                  "over an hour. Run the plugin's action again.")
            if p.writing:
                raise Refused("this proposal is being written now; wait for it")
            p.writing = True
        return p

    def release(self, p: Proposal, done: bool) -> None:
        """After an answer: `done` (written, or it can never be: the file changed since it was
        shown) no longer waiting; else waiting again, to be answered again."""
        with self._lock:
            p.writing = False
            if done:
                self._items.pop(p.id, None)

    def drop(self, proposal_id: int) -> bool:
        with self._lock:
            return self._items.pop(proposal_id, None) is not None

    # -- from a call's answer

    @staticmethod
    def refuse_from_display(state: Any, result: Any, plugin_id: str, kind: str, name: str) -> None:
        """A display part (a view, status item, panel tab, …: any kind but `ASKING_KINDS`) that hands
        back results to keep or metadata changes: refused, naming the plugin and its version, and
        written in its log; nothing is proposed or written (only what the user starts can propose)."""
        from lbd.plugins.api import FileResults, MetaProposal

        value = getattr(result, "value", None)
        handed = isinstance(value, (FileResults, MetaProposal)) or             (isinstance(value, list) and any(isinstance(v, (FileResults, MetaProposal)) for v in value))
        if kind in ASKING_KINDS or not handed:
            return
        found = state.plugins.get(plugin_id)
        try:
            title = found.manifest.contribution(kind, name).title or name
        except (KeyError, AttributeError):
            title = name
        from lbd.plugins.calling import who
        text = (f"{who(found.name, found.version, title)} handed back results to keep in a file or metadata changes; "
                f"only commands, file actions and actions can propose them, so nothing was proposed or written. "
                f"Tell the plugin's author.")
        _log(state, found, getattr(result, "call_id", None), "Warning", text)
        from .plugin_state import PluginRefused

        raise PluginRefused(text, cause=lbd.io.A_PLUGIN)

    def collect(self, state: Any, result: Any, plugin_id: str, kind: str, name: str,
                args: Dict[str, Any], screen: bool = False) -> Tuple[Any, List[Dict[str, Any]]]:
        """(the call's value without its FileResults and MetaProposals, the page's entries: each
        proposal kept, or `{"kind": "refused", text}` for one LBD couldn't take, said with the
        plugin's name, also in its log). `screen`: the call was the plugin's own screen's (lbd.call):
        each proposal says so, as the dialog does (review 30h #10)."""
        from lbd.plugins.api import FileResults, MetaProposal

        value = result.value
        items = [value] if isinstance(value, (FileResults, MetaProposal)) else \
            [v for v in value if isinstance(v, (FileResults, MetaProposal))] if isinstance(value, list) else []
        if not items:
            return value, []
        rest = None if not isinstance(value, list) else [v for v in value if not isinstance(v, (FileResults, MetaProposal))]
        if isinstance(rest, list) and len(rest) == 1:
            rest = rest[0]
        elif rest == []:
            rest = None
        found = state.plugins.get(plugin_id)
        contribution = found.manifest.contribution(kind, name)
        title = getattr(contribution, "title", name)
        given = _given_files(contribution, args)
        out = []
        for item in items:
            try:
                p = self._proposal(state, found, item, given, kind, name, args, contribution, result.call_id)
            except Refused as e:
                from lbd.plugins.calling import who
                text = f"{who(found.name, found.version, title)}: {e}"
                _log(state, found, result.call_id, "Warning", f"LBD didn't take what it handed back: {e}")
                out.append({"kind": "refused", "plugin": found.id, "version": found.version, "text": text,
                            "call": result.call_id})
                continue
            if p is None:
                continue
            p.screen = bool(screen)
            self._keep(p)
            _log(state, found, result.call_id, "Info",
                 f"handed back {'results to keep in' if p.kind == 'results' else 'metadata changes for'} "
                 f"{p.path}{' from its screen' if screen else ''}: shown to the user (proposal {p.id})")
            out.append(p.page())
        return rest, out

    def _proposal(self, state: Any, found: Any, item: Any, given: List[str], kind: str, name: str,
                  args: Dict[str, Any], contribution: Any, call_id: Optional[int]) -> Optional[Proposal]:
        from lbd.plugins.api import FileResults

        from . import versions

        what = "results to keep in" if isinstance(item, FileResults) else "metadata changes for"
        if not isinstance(item.file, str) or not item.file:
            raise Refused(f"its {what} a file name no file: give the path of the file it was given")
        path = Path(item.file).resolve()
        if os.path.normcase(str(path)) not in given:
            raise Refused(f"it handed back {what} {path.name}, a file this call wasn't given; LBD writes only into "
                          "a file the call was given (its parameter with x-lbd-kind \"file\" or \"files\")")
        try:
            state.check_allowed(str(path))
        except Exception as e:                         # noqa: BLE001 - the HTTP refusal's words
            raise Refused(f"{path.name}: {getattr(e, 'detail', e)}") from None
        if path.name.lower().endswith(".writing"):
            raise Refused(f"{path.name} is being measured: LBD never writes into a file being measured")
        if path.suffix.lower() != ".lbd" or not path.is_file():
            raise Refused(f"{path.name} isn't a finished .lbd data file: only those keep results and metadata")
        version = _read(path, versions.content)
        origin = {"kind": kind, "contribution": name,
                  "parameters": {k: v for k, v in args.items() if k not in _file_parameters(contribution)}}
        common = dict(id=0, plugin=found.id, plugin_name=found.name, version=found.version, call_id=call_id,
                      path=path, file_version=version, made=time.monotonic(), origin=origin)
        if isinstance(item, FileResults):
            if not found.manifest.declares.extra.writes:
                raise Refused("it handed back results to keep in the file, but its manifest declares "
                              "extra = { writes = false }; its author can declare writes = true")
            results = checked_results(dict(item.results) if hasattr(item.results, "items") else item.results)
            if not results:
                raise Refused("it handed back no results to keep (an empty dict)")
            _read(path, lambda q: check_data_values(q, results))
            return Proposal(kind="results", payload=results, text=str(item.text or ""),
                            olds={"replaces": found.id in {p["plugin"] for p in _read(path, parts)}}, **common)
        import lbd
        from lbd.io import _meta_to_attr

        changes = dict(item.changes) if hasattr(item.changes, "items") else None
        if not changes:
            raise Refused("it proposed no metadata change (give {key: new value})")
        meta = _read(path, _file_meta)
        olds, new = {}, {}
        for key, v in changes.items():
            problem = _meta_key_problem(key)
            if problem:
                raise Refused(problem)
            try:
                _meta_to_attr(v.item() if isinstance(v, np.ndarray) and v.ndim == 0 else v, f"meta/{key}")
            except lbd.LBDError as e:
                raise Refused(str(e)) from None
            has, old = _old_value(meta, key)
            if has and _same(old, v):
                continue                                # already so: nothing to ask
            if has:
                olds[key] = old
            new[key] = v
        if not new:
            _log(state, found, call_id, "Info", f"proposed metadata for {path} that it has already: nothing to ask")
            return None
        return Proposal(kind="meta", payload=new, text=str(item.why or ""), olds=olds, **common)

    def propose(self, state: Any, plugin_id: str, path: Path, results: Dict[str, Any], origin: Dict[str, Any],
                text: str, groups: bool = False, meta: Optional[Dict[str, Any]] = None,
                after: Optional[Callable[[], None]] = None, replaced: str = "",
                meta_gone: Optional[List[str]] = None, title: str = "", waiting: Sequence[str] = ()) -> Dict[str, Any]:
        """A proposal LBD makes itself from what a plugin worked out in Explore (Keep in file, plan
        35 §9): results to keep in the file's part for the plugin, checked as a plugin's would
        be, asked as every proposal; its page entry. `groups`: `results` are groups, each replacing
        the one of its name; the part's others stay. `meta`: metadata offered with it, each key a tick
        of the same question, written in the same change of the file. `after`: called once written.
        `replaced`: the results it takes the place of, in words. `meta_gone`: entries LBD wrote with
        earlier results, taken out when the new ones are written. `title`: what they are, by name (the question and
        the log say it); `waiting`: others like it not in the file yet, by name."""
        from . import versions

        found = state.plugins.get_on(plugin_id)
        if not found.manifest.declares.extra.writes:
            raise Refused(f"{found.name} {found.version} doesn't ask LBD to keep its results in data files "
                          "(its manifest declares extra = { writes = false })")
        path = Path(path).resolve()
        try:
            state.check_allowed(str(path))
        except Exception as e:                         # noqa: BLE001 - the HTTP refusal's words
            raise Refused(f"{path.name}: {getattr(e, 'detail', e)}") from None
        if path.name.lower().endswith(".writing") or path.suffix.lower() != ".lbd" or not path.is_file():
            raise Refused(f"{path.name} isn't a finished .lbd data file: only those keep results")
        results = checked_results(results)
        _read(path, lambda q: check_data_values(q, results))
        p = Proposal(id=0, kind="results", plugin=found.id, plugin_name=found.name, version=found.version, call_id=None,
                     path=path, file_version=_read(path, versions.content), made=time.monotonic(), payload=results,
                     text=text, origin=origin, groups=groups, after=after, meta_gone=list(meta_gone or []), title=title, waiting=list(waiting),
                     olds={"replaced": replaced, "replaces": bool(set(results) & set(_read(path, lambda q: _groups(q, found.id)))) if groups
                           else found.id in {q["plugin"] for q in _read(path, parts)}})
        if meta:
            now, p.olds["meta"] = _read(path, _file_meta), {}
            for key, v in meta.items():
                try:
                    has, old = _old_value(now, key)
                except Refused:
                    continue                            # the file uses this place for something else: not offered
                if has and _same(old, v):
                    continue
                if has:
                    p.olds["meta"][key] = old
                p.meta[key] = v
        self._keep(p)
        what = f"“{title}”" if title else f"the results of {origin.get('contribution')}"
        _log(state, found, None, "Info", f"LBD proposed keeping {what} in {path}: "
                                         f"shown to the user (proposal {p.id})")
        return p.page()

    # -- the page's answer

    def apply(self, state: Any, proposal_id: int, keys: Optional[List[str]] = None) -> Dict[str, Any]:
        """Write the proposal (a metadata proposal: only `keys`, the ticked ones) through
        `files.edit_data_file`, expecting the version it was shown with. Raises LookupError (no
        such proposal), Refused (nothing ticked, a key not proposed), files.DataEditError (the
        file changed since, is being written, can't be written: nothing was written) or
        PageError (the file is being moved between pages). The proposal waits until it is written,
        or until the file has changed since it was shown (then it can never be): a refusal for now
        can be answered again."""
        from . import versions

        p = self.hold(proposal_id)
        done = False
        try:
            out = self._write(state, p, keys)
            done = True
            return out
        finally:
            if not done:
                try:
                    done = versions.content(p.path) != p.file_version     # changed since: never writable
                except OSError:
                    done = not p.path.exists()                           # gone: never writable
            self.release(p, done)

    def _write(self, state: Any, p: Proposal, keys: Optional[List[str]]) -> Dict[str, Any]:
        from . import files

        offered = p.payload if p.kind == "meta" else p.meta
        keys = list(offered) if keys is None else list(keys)
        unknown = [k for k in keys if k not in offered]
        if unknown:
            raise Refused(f"'{unknown[0]}' isn't one of the proposed keys ({', '.join(offered) or 'none'})")
        if p.kind == "meta" and not keys:
            raise Refused("no change is ticked: nothing was written")
        state.pages.check_unlocked(str(p.path))
        found_name = f"{p.plugin_name} {p.version}"
        if p.kind == "results":
            results, meta = _results_change(p), _meta_change(p, keys, p.meta, p.meta_gone) if keys else None

            def change(f: Any) -> None:                 # one change of the file: both or neither
                if meta is not None:
                    meta(f, check=True)                 # refused before anything is written
                results(f)
                if meta is not None:
                    meta(f)
        else:
            change = _meta_change(p, keys, p.payload)
        files.edit_data_file(p.path, change, state.config.settings()["library"]["data_file_edits"],
                             expect=p.file_version,
                             done=f"“{p.title}” saved" if p.title else "results saved" if p.kind == "results" else "metadata changed")
        if p.kind == "results":
            _log_by_id(state, p, "Info", f"LBD wrote {f'“{p.title}”' if p.title else 'its results'} into {p.path} (/plugins/{p.plugin}: "
                                         f"{contents_text(p.payload)}), as the user confirmed", record=True)
            written = [f"/plugins/{p.plugin}"] + [f"/meta/{k}" for k in keys]
        else:
            lines = [f"{k}: {value_text(p.olds[k]) if k in p.olds else '(none)'} → {value_text(p.payload[k])}"
                     for k in keys]
            _log_by_id(state, p, "Info", f"LBD wrote {len(keys)} metadata change{'s' if len(keys) != 1 else ''} "
                                         f"into {p.path}, as the user ticked them", "\n".join(lines),
                       record=f" ({', '.join(keys)})")
            written = [f"/meta/{k}" for k in keys]
        if p.after is not None:
            p.after()
        _refresh(state, p.path)
        return {"path": str(p.path), "written": written, "plugin": found_name}


# ---- writing (inside files.edit_data_file: the file open for writing)

def _now_text() -> str:
    t = datetime.now(timezone.utc)
    return t.strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.microsecond // 1000:03d}Z"


def _results_change(p: Proposal):
    import h5py

    def write(group: Any, results: Dict[str, Any]) -> None:
        for name, v in results.items():
            if _is_data_value(v):                       # a value over the file's axes (spec §1.3 attributes)
                ds = group.create_dataset(name, data=v.data)
                ds.attrs.create("axes", ",".join(v.axes), dtype=h5py.string_dtype("utf-8"))
                ds.attrs.create("unit", v.unit, dtype=h5py.string_dtype("utf-8"))
                ds.attrs.create("label", v.label or name, dtype=h5py.string_dtype("utf-8"))
                for key in ("error_of", "role"):
                    if getattr(v, key):
                        ds.attrs.create(key, getattr(v, key), dtype=h5py.string_dtype("utf-8"))
            elif isinstance(v, dict):
                write(group.create_group(name), v)
            elif isinstance(v, tuple):                  # a boolean array: uint8 with lbd_bool (spec §3)
                ds = group.create_dataset(name, data=v[0])
                ds.attrs["lbd_bool"] = np.int64(1)
            elif isinstance(v, np.ndarray):
                group.create_dataset(name, data=v)
            else:
                from lbd.io import _meta_to_attr

                group.attrs[name] = _meta_to_attr(v, f"/plugins/{p.plugin}/{name}")

    def change(f: Any) -> None:
        import h5py
        from lbd.io import _check_editable

        _check_editable(f, p.path)
        top = f.get("plugins")
        if top is not None and not isinstance(top, h5py.Group):
            raise Refused(f"{p.path.name} has /plugins as a dataset, not a group (spec §1.10): LBD leaves it as it "
                          "is and writes nothing")
        if top is not None and p.plugin in top and not isinstance(top[p.plugin], h5py.Group):
            raise Refused(f"{p.path.name} has /plugins/{p.plugin} as a dataset, not a group: LBD writes nothing")
        top = f.require_group("plugins")
        # these groups of it, the others left as they are
        if p.groups and p.plugin in top:
            flat = [n for n in p.payload if n in top[p.plugin] and not isinstance(top[p.plugin][n], h5py.Group)]
            if flat:
                raise Refused(f"{p.path.name} has results of another kind called {flat[0]} from {p.plugin_name}: LBD writes "
                              "nothing")
        now = _now_text()
        # The new results are written whole beside the old ones, which go only then: a write that fails half-way
        # (a full disk) leaves what was there.
        for holder in (top, *([top[p.plugin]] if p.plugin in top else [])):
            if NEW in holder:                           # left by a write that was cut off
                del holder[NEW]
        old = p.plugin in top
        g = top.require_group(p.plugin) if p.groups else top.create_group(NEW)
        part = g.create_group(NEW) if p.groups else g
        try:
            write(part, p.payload)
        except Exception:
            try:
                del part.parent[NEW]
                if p.groups and not old:
                    del top[p.plugin]
            except Exception:                           # noqa: BLE001 - the disk is full: the next write clears it
                pass
            raise
        if p.groups:
            for name in p.payload:
                if name in g:
                    del g[name]
                g.move(f"{NEW}/{name}", name)
            del g[NEW]
        else:                                           # replaced whole (spec §1.10)
            if old:
                del top[p.plugin]
            top.move(NEW, p.plugin)
            g = top[p.plugin]
        g.attrs["plugin"] = p.plugin
        # results kept beside the groups have the part's own words for what made them: those stay theirs
        if not (p.groups and "from" in g.attrs and any(isinstance(g[n], h5py.Dataset) for n in g)):
            g.attrs["version"] = p.version
            g.attrs["written"] = now
            g.attrs["from"] = json.dumps(p.origin, ensure_ascii=False, default=str)
        for name in (p.payload if p.groups else ()):
            g[name].attrs["written"] = now
    return change


def _groups(path: Path, plugin: str) -> List[str]:
    """The names of the groups in a file's part for `plugin`."""
    import h5py

    with h5py.File(path, "r") as f:
        g = f.get(f"plugins/{plugin}")
        return [n for n in g if n != NEW and isinstance(g[n], h5py.Group)] if isinstance(g, h5py.Group) else []


def _meta_change(p: Proposal, keys: List[str], values: Dict[str, Any], gone: Optional[List[str]] = None):
    """The change writing `keys` (`check`: only look whether it can be) and taking out `gone`."""
    def change(f: Any, check: bool = False) -> None:
        import h5py
        from lbd.io import _check_editable, _meta_to_attr

        _check_editable(f, p.path)
        meta = f.get("meta")
        if meta is not None and not isinstance(meta, h5py.Group):
            raise Refused(f"{p.path.name} has /meta as a dataset: LBD writes nothing")
        # every key checked before anything is written: a refusal leaves the file as it was
        for key in keys:
            parts = key.split("/")
            node = meta
            for i, part in enumerate(parts[:-1]):
                if node is None:
                    break
                if part in node.attrs:
                    raise Refused(f"metadata '{'/'.join(parts[:i + 1])}' became a value since it was shown: nothing "
                                  "was written")
                sub = node.get(part)
                if sub is not None and not isinstance(sub, h5py.Group):
                    raise Refused(f"{p.path.name} has meta/{'/'.join(parts[:i + 1])} as a dataset: nothing was written")
                node = sub
            if node is not None and node.get(parts[-1]) is not None:
                raise Refused(f"metadata '{key}' became a group of entries since it was shown: nothing was written")
        if check:
            return
        meta = f.require_group("meta")
        for key in gone or ():
            where, _, last = key.rpartition("/")
            node = meta.get(where) if where else meta
            if isinstance(node, h5py.Group) and last in node.attrs:
                del node.attrs[last]
        for key in keys:
            parts = key.split("/")
            g = meta
            for part in parts[:-1]:
                g = g.require_group(part)
            g.attrs[parts[-1]] = _meta_to_attr(values[key], f"meta/{key}")
    return change


def _file_meta(path: Path) -> Dict[str, Any]:
    """The file's metadata now ({} without /meta), nested as dicts; nothing else is read."""
    import h5py
    from lbd.io import _read_meta

    import warnings

    import lbd

    with h5py.File(path, "r") as f, warnings.catch_warnings():
        # a problem of the file's own metadata is said where the file is read (Explore, Library)
        warnings.simplefilter("ignore", lbd.LBDWarning)
        g = f.get("meta")
        return dict(_read_meta(g, path, "meta")) if isinstance(g, h5py.Group) else {}


# ---- a file's plugin parts

def parts(path: Path) -> List[Dict[str, Any]]:
    """The plugin parts of a data file (`/plugins/<plugin-id>/`), read without their data:
    [{plugin, version, written, from, contents, sets}]. `sets`: the groups in it that are a set of results of
    their own (spec §1.10: a `label` and a `from`), [{group, label, written, curves}]. A part that isn't a
    group is listed with what it is."""
    import h5py

    out: List[Dict[str, Any]] = []
    with h5py.File(path, "r") as f:
        top = f.get("plugins")
        if not isinstance(top, h5py.Group):
            return out
        for pid in sorted(top):
            g = top[pid]
            if not isinstance(g, h5py.Group):
                out.append({"plugin": pid, "version": "", "written": "", "from": None, "sets": [],
                            "contents": "a dataset, not a group (spec §1.10): it is left as it is"})
                continue

            def attr(name: str, g: Any = g) -> str:
                v = g.attrs.get(name)
                return v.decode("utf-8", "replace") if isinstance(v, bytes) else "" if v is None else str(v)

            origin: Any = attr("from")
            try:
                origin = json.loads(origin) if origin else None
            except json.JSONDecodeError:
                pass                                     # shown as its text
            sets = [{"group": n, "label": attr("label", s), "written": attr("written", s),
                     "curves": int(s["state"].size) if isinstance(s.get("state"), h5py.Dataset) else None}
                    for n, s in sorted(g.items()) if n != NEW and isinstance(s, h5py.Group) and "label" in s.attrs and "from" in s.attrs]
            out.append({"plugin": pid, "version": attr("version"), "written": attr("written"), "from": origin, "sets": sets,
                        "contents": contents_text(_shape_of(g))})
    return out


def parts_named(state: Any, path: Path) -> List[Dict[str, Any]]:
    """`parts(path)`, each with `plugin_name`: the plugin's name when it is in this viewer, else None
    (a part stays in the file whether or not its plugin is here)."""
    from . import analysis_tab

    out = parts(path)
    for part in out:
        for s in part["sets"]:                         # the metadata that would go with it
            s["meta"] = analysis_tab.metadata_there(state, path, part["plugin"], s["group"])
        try:
            part["plugin_name"] = state.plugins.get(part["plugin"]).name if state.plugins.enabled else None
        except Exception:                              # noqa: BLE001 - not in this viewer: shown by its id
            part["plugin_name"] = None
    return out


def _shape_of(g: Any, top: bool = True) -> Dict[str, Any]:
    """A group's contents for `contents_text`, without reading its datasets' data."""
    import h5py

    out: Dict[str, Any] = {k: v for k, v in g.attrs.items() if not (top and k in ATTRIBUTES)}
    out = {k: (v.tolist() if isinstance(v, np.ndarray) else v) for k, v in out.items()}
    for k, sub in g.items():
        out[k] = _shape_of(sub, False) if isinstance(sub, h5py.Group) else np.empty(sub.shape or (1,), dtype=np.uint8)
    return out


def _out_of_meta(f: Any, keys: List[str]) -> None:
    import h5py

    meta = f.get("meta")
    for key in keys:
        where, _, last = key.rpartition("/")
        node = (meta.get(where) if where else meta) if isinstance(meta, h5py.Group) else None
        if isinstance(node, h5py.Group) and last in node.attrs:
            del node.attrs[last]


def remove(state: Any, path: Path, plugin_id: str, version: Optional[str], group: Optional[str] = None) -> None:
    """Delete one plugin's part of a data file (the file's details: Remove), or only the set of results
    `group` in it, through `files.edit_data_file` expecting `version`; what is left empty goes too (the
    plugin's part, `/plugins`). With a set go the metadata LBD wrote with it, as long as they are still its
    (analysis_tab.metadata_there). Nothing else in the file is touched."""
    import h5py

    from . import analysis_tab, files

    meta = analysis_tab.metadata_there(state, path, plugin_id, group) if group else []

    def change(f: Any) -> None:
        from lbd.io import _check_editable

        _check_editable(f, path)
        top = f.get("plugins")
        if not isinstance(top, h5py.Group) or plugin_id not in top:
            raise Refused(f"{path.name} has no results of {plugin_id} (any more): nothing was removed")
        part = top[plugin_id]
        if group is not None:
            if not isinstance(part, h5py.Group) or not isinstance(part.get(group), h5py.Group):
                raise Refused(f"{path.name} has no results called {group} of {plugin_id} (any more): nothing was removed")
            del part[group]
        if group is None or (len(part) == 0 and not set(part.attrs) - set(ATTRIBUTES)):
            del top[plugin_id]
        if len(top) == 0 and len(top.attrs) == 0:
            del f["plugins"]
        _out_of_meta(f, meta)

    state.pages.check_unlocked(str(path))
    files.edit_data_file(path, change, state.config.settings()["library"]["data_file_edits"], expect=version,
                         done="removed")
    try:
        found = state.plugins.get(plugin_id) if state.plugins.enabled else None
    except Exception:                                  # noqa: BLE001 - a plugin not in this viewer: LBD's log only
        found = None
    where = f"/plugins/{plugin_id}" + (f"/{group}" if group else "")
    in_its_log = found is not None and _log(state, found, None, "Info",
                                            f"LBD removed its results from {path} ({where}), as the user asked")
    _record(None, plugin_id, f"LBD removed the results of the plugin {plugin_id} from {path} ({where}), "
                             f"as the user asked", record=in_its_log)     # its log has it: said once
    _refresh(state, path)


# ---- helpers

def _file_parameters(contribution: Any) -> List[str]:
    return [k for k, s in (getattr(contribution, "parameters", None) or {}).items()
            if isinstance(s, dict) and s.get("x-lbd-kind") in ("file", "files")]


def _given_files(contribution: Any, args: Dict[str, Any]) -> List[str]:
    """The files a call was given (its parameters LBD fills), as normalized full paths."""
    out: List[str] = []
    for k in _file_parameters(contribution):
        v = args.get(k)
        for p in (v if isinstance(v, list) else [v]):
            if isinstance(p, str) and p:
                out.append(os.path.normcase(str(Path(p).resolve())))
    return out


def _log(state: Any, found: Any, call_id: Optional[int], level: str, text: str, detail: str = "") -> bool:
    """A line in the plugin's log; False when it couldn't be written (said in LBD's log)."""
    try:
        state.plugins.logs.lbd_line(found.id, found.version, call_id, level, text, detail)
        return True
    except Exception:                                  # noqa: BLE001 - a log that fails mustn't stop the write
        import logging

        logging.getLogger("lbd_viewer.plugins").warning("%s: %s", found.id, text)
        return False


def _log_by_id(state: Any, p: Proposal, level: str, text: str, detail: str = "", record: Any = False) -> None:
    """A line in the plugin's log; `record`: LBD wrote into a data file for it, so the line goes
    into LBD's own log too (a string: added there, e.g. the keys without their values)."""
    class _Named:
        id, version = p.plugin, p.version
    in_its_log = _log(state, _Named, p.call_id, level, text, detail)
    if record:
        _record(lbd.io.A_PLUGIN, p.plugin,
                f"{p.plugin_name} {p.version}: {text}{record if isinstance(record, str) else ''}", record=in_its_log)


def _record(cause: Optional[str], plugin_id: str, text: str, record: Optional[bool] = None) -> None:
    """What LBD wrote into (or removed from) a data file for a plugin, in LBD's own log as well
    (review 30h #6): the plugin's own log is the plugin's to fill, and a flood rotates it away in
    seconds; LBD's log never holds a plugin's lines. `cause`: a plugin's results (A_PLUGIN), or
    None: LBD's own act, as the user asked. `record` (default: a plugin's results): a copy of a
    line the plugin's log holds, written as LBD's record (log.RECORD), said and counted once."""
    from . import log

    try:
        held = cause == lbd.io.A_PLUGIN if record is None else record
        log.write("Info", text, cause=cause, record=plugin_id if held else None)
    except Exception:                                  # noqa: BLE001 - the plugin's log has it; the write is done
        import logging

        logging.getLogger("lbd_viewer.plugins").warning("%s: %s", plugin_id, text)


def _refresh(state: Any, path: Path) -> None:
    """The Library reads the file again now (its metadata changed), when it runs."""
    lib = getattr(state, "_library", None)
    if lib is not None:
        try:
            lib.refresh(str(path))
        except Exception:                              # noqa: BLE001 - the next scan reads it anyway
            pass


def for_state(state: Any) -> Proposals:
    """The viewer's one store of proposals (made on first use)."""
    p = getattr(state, "_plugin_proposals", None)
    if p is None:
        p = Proposals()
        state._plugin_proposals = p
    return p
