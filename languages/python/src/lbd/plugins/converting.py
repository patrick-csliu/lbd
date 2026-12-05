"""Converters and readers: a plugin reads a foreign file, LBD writes (plan 30e, 3b).

A converter turns a foreign file (another program's data, a text table) into new `.lbd` files; a
reader opens one read-only, without converting it. Either way the plugin only hands LBD datasets
(`lbd.Dataset`, or `lbd.plugins.Output(dataset, name=...)` to suggest a name); **LBD writes every
file**, and never changes, moves or renames the source.

What is here is shared by LBD Viewer (Library → Convert to .lbd…, opening in Explore) and the
command `lbd convert`:

- **Recognising a file without running the plugin** (05-A12): `suffix_of` (its ending, the
  longest declared one, case doesn't matter) and `signature_fits` (the manifest's optional
  `signature`: the first bytes as text, `starts_with`, or the paths an HDF5 file holds, `hdf5_has`).
  `matching(plugins, path, kind)` gives every converter (or reader) of the given plugins that
  takes a file.
- **What a plugin may hand back** (`outputs_of`, `check_dataset`): datasets without an id, a
  parent id or a writer (LBD gives them), without their own `/meta/derived_from` (LBD writes
  it), and with a saved view of LBD's own plot types only.
- **Writing** (`write_outputs`): each dataset gets the note of where it came from
  (`/meta/derived_from`, `converted_note`), is saved under a temporary name (05-A10:
  `<name>.lbd.tmp-convert-<n>.lbd`, which ends in `.lbd`, so the writer takes it, and which the
  Library treats as left behind, so it is never listed as data), **read back** with `lbd.load`,
  and only then renamed to `<name>.lbd`; a name in use gets ` (2)`, ` (3)` …: **nothing is ever
  overwritten**. A file that doesn't read back is deleted, and the failure says so.
- **Converted before** (05-A13, `converted_before`): earlier outputs of the same source are found
  by the source's SHA-256 (*the same file*) and by its name (*an earlier version of it, changed
  since*); the caller asks before converting again, and old outputs are never updated.

**The note of where a file came from** is `/meta/derived_from`, the one layout of every file LBD
writes for a plugin (`lbd.plugins.derived`): the converter as `contribution`
(`"converters/<name>"`), its parameters, and the source as `files`, `ids` (`""`: it has no LBD
id), `sha256`, `size` and `modified`. A converted file is a new measurement: a new `id`, no
`parent_id` (the source has no LBD id).
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import os
import re
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from lbd.io import A_PLUGIN, THE_COMPUTER, LBDError

from . import derived

META_KEY = derived.META_KEY            # /meta/derived_from: where a converted file came from
TEMP_MARK = ".tmp-convert-"            # <name>.lbd.tmp-convert-<n>.lbd: a converted file not yet checked
HEAD_BYTES = 4096                      # at most this much of a file is read for `starts_with`
_UNSAFE = re.compile(r'[\\/:*?"<>|\x00-\x1f]+')
# Windows' reserved names (also with the superscript digits ¹ ² ³, which Windows reserves too): a
# file "CON.lbd" is the console there; and the characters a name may not have: control and format
# characters (a right-to-left mark makes "x‮txt.exe" look like "xexe.txt"), line and paragraph
# separators. One rule for converters' names and summaries' names (plugin_outputs, review 30h #11)
RESERVED_NAMES = frozenset({"con", "prn", "aux", "nul",
                            *(f"{d}{i}" for d in ("com", "lpt") for i in (*range(1, 10), "¹", "²", "³"))})
HIDDEN_CATEGORIES = ("Cc", "Cf", "Zl", "Zp")


class ConvertFailed(LBDError):
    """A conversion (or reading) that didn't give a file: the words say which source, which
    plugin and why, and what to do. `cause`: a plugin (its output couldn't be used) or the
    computer (the file couldn't be written)."""

    cause = A_PLUGIN             # the usual one; a file that couldn't be written says cause=THE_COMPUTER


# ---- recognising a plugin's files, without running it --------------------------------------------


def suffix_of(name: str, suffixes: Sequence[str]) -> Optional[str]:
    """The longest of `suffixes` that `name` ends with (case doesn't matter), or None."""
    low = name.lower()
    hits = [s for s in suffixes if s and low.endswith(s.lower()) and len(low) > len(s)]
    return max(hits, key=len) if hits else None


def signature_fits(path: Path, signature: Any) -> bool:
    """Whether the file fits the manifest's `signature` (None: every file does). Reads at most
    `HEAD_BYTES` of a file for `starts_with`, and only the root of an HDF5 file's paths for
    `hdf5_has`; a file that can't be read doesn't fit. An HDF5 file is opened without HDF5's file
    lock, as LBD opens every file it only reads: the Library checks files while another program
    may be writing them, and a lock taken here would make that program's next write fail."""
    if signature is None:
        return True
    starts = getattr(signature, "starts_with", None)
    if starts:
        want = starts.encode("utf-8")
        try:
            with open(path, "rb") as f:
                head = f.read(min(len(want), HEAD_BYTES))
        except OSError:
            return False
        if head != want[:HEAD_BYTES]:
            return False
    has = list(getattr(signature, "hdf5_has", None) or ())
    if has:
        import h5py

        try:
            with h5py.File(path, "r", locking=False) as f:
                return all(p in f for p in has)
        except (OSError, ValueError):
            return False
    return True


@dataclass(frozen=True)
class Match:
    """A converter (or reader) of a plugin that takes a file: the plugin (lbd.plugins.Found), the
    contribution (its manifest part) and the ending it matched."""
    plugin: Any
    part: Any
    suffix: str

    @property
    def ref(self) -> str:
        """`"<plugin id>:<name>"`, as `lbd convert --with` names it."""
        return f"{self.plugin.id}:{self.part.name}"


def matching(plugins: Iterable[Any], path: Path, kind: str = "converters", signature: bool = True) -> List[Match]:
    """The `kind` ("converters" or "readers") of `plugins` (usable lbd.plugins.Found) that take
    `path`: its ending is one they declare and (with `signature`) it fits their signature. No
    plugin code runs."""
    path = Path(path)
    out = []
    for p in plugins:
        if p.manifest is None or getattr(p, "error", None) is not None:
            continue
        for part in getattr(p.manifest.contributions, kind):
            s = suffix_of(path.name, part.suffixes)
            if s is not None and (not signature or signature_fits(path, part.signature)):
                out.append(Match(p, part, s))
    return out


# ---- the source: what is recorded about it ------------------------------------------------------------


def source_record(path: Path) -> Dict[str, Any]:
    """What the note of a converted file says about its source: name, size, SHA-256 and time."""
    path = Path(path)
    st = path.stat()
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    modified = _dt.datetime.fromtimestamp(st.st_mtime, _dt.timezone.utc).astimezone()
    return {"file": path.name, "size": int(st.st_size), "sha256": digest.hexdigest(),
            "modified": modified.isoformat(timespec="seconds")}


def converted_note(record: Dict[str, Any], converter: str, version: str, parameters: Dict[str, Any]) -> Dict[str, Any]:
    """`/meta/derived_from` of a new converted file (`lbd.plugins.derived`): the converter
    (`"<plugin id>:<name>"`) and its version, its parameters, and the source's `record`."""
    plugin, _, name = converter.partition(":")
    return derived.note(plugin=plugin, plugin_version=version, contribution=f"converters/{name}",
                        parameters=parameters, sources=[{**record, "id": ""}])


def modified_of(note: Dict[str, Any]) -> str:
    """The source's time a converted file's note gives (its first source's)."""
    return derived.sources_of(note)[0]["modified"]


# ---- what a plugin hands back ---------------------------------------------------------------------


_ADVICE = "; it is a problem in the plugin: tell its author"


def outputs_of(value: Any, who: str, advice: bool = True) -> List[Tuple[Any, Optional[str]]]:
    """A converter's (or reader's) answer as [(dataset, suggested name)]: one `lbd.Dataset` or
    `Output`, or a list (or generator) of them. Anything else is refused, naming the plugin
    (`advice`: with what to do; LBD Viewer's plugin host adds its own)."""
    import lbd
    from .api import Output

    tell = _ADVICE if advice else ""

    def one(v: Any, k: int) -> Tuple[Any, Optional[str]]:
        if isinstance(v, Output):
            if not isinstance(v.dataset, lbd.Dataset):
                raise ConvertFailed(f"{who} handed back an Output whose dataset is a {type(v.dataset).__name__}, "
                                    f"not an lbd.Dataset{tell}", cause=A_PLUGIN)
            if v.name is not None and not isinstance(v.name, str):
                raise ConvertFailed(f"{who}: an Output's name should be text, not {type(v.name).__name__}",
                                    cause=A_PLUGIN)
            return v.dataset, v.name
        if isinstance(v, lbd.Dataset):
            return v, None
        raise ConvertFailed(f"{who} handed back a {type(v).__name__} (item {k + 1}); a converter returns "
                            f"lbd.Dataset objects (or lbd.plugins.Output){tell}", cause=A_PLUGIN)

    if isinstance(value, (lbd.Dataset, Output)):
        return [one(value, 0)]
    if value is None or isinstance(value, (str, bytes, dict)) or not hasattr(value, "__iter__"):
        raise ConvertFailed(f"{who} handed back {'nothing' if value is None else 'a ' + type(value).__name__}; a "
                            f"converter returns lbd.Dataset objects (or lbd.plugins.Output){tell}", cause=A_PLUGIN)
    return [one(v, k) for k, v in enumerate(value)]


def check_dataset(d: Any, who: str, advice: bool = True) -> None:
    """Refuse a dataset a plugin may not hand LBD this way: one with an id, parent id or writer of
    its own (LBD gives them), its own `/meta/derived_from` (LBD writes it), or a saved view
    with a plugin's plot type (a converted file must draw without plugins)."""
    problems = []
    if d.id is not None or d.parent_id is not None:
        problems.append("it has an id of its own (LBD gives a converted file a new one: build a new "
                        "lbd.Dataset, don't load or save one)")
    if d.writer is not None:
        problems.append("it says which program wrote it (LBD sets `writer` when it saves)")
    if META_KEY in d.meta:
        problems.append(f"its metadata has '{META_KEY}' (LBD writes that note itself)")
    kind = (d.plot or {}).get("kind") if isinstance(d.plot, dict) else None
    if isinstance(kind, str) and ":" in kind:
        problems.append(f"its saved view uses the plot type {kind!r} of a plugin (a converted file's view "
                        f"uses LBD's own plot types, so it draws everywhere)")
    if problems:
        raise ConvertFailed(f"{who} handed back a dataset LBD can't save: " + "; ".join(problems)
                            + (_ADVICE if advice else ""), cause=A_PLUGIN)


def fresh(d: Any) -> Any:
    """A dataset read from LBD's own scratch copy, made new again: no id, no parent id, no file,
    so its first save gives it a new id (a converted file is a new measurement)."""
    d._id = None
    d._parent_id = None
    d.path = None
    d._seen = None
    d._saved_as = None
    d.writer = None
    return d


# ---- writing: a temporary name, read back, renamed, never overwriting ----------------------------------


def clean_name(name: str) -> str:
    """A name usable as a file name: no folder separators, characters Windows refuses or hidden
    characters (each replaced by "-"), and not one of Windows' reserved names ("CON" → "CON-file")."""
    import unicodedata

    name = "".join("-" if unicodedata.category(c) in HIDDEN_CATEGORIES else c for c in name)
    name = _UNSAFE.sub("-", name).strip(" .-")[:150].strip(" .-")
    if name.split(".")[0].strip(" ").lower() in RESERVED_NAMES:
        first, dot, rest = name.partition(".")
        name = f"{first}-file{dot}{rest}"
    return name or "converted"


def stem_of(source: Path, suffix: Optional[str]) -> str:
    """The source's name without its matched ending (`run 1.demo.txt` → `run 1`)."""
    name = Path(source).name
    if suffix and name.lower().endswith(suffix.lower()) and len(name) > len(suffix):
        return name[: -len(suffix)]
    return Path(name).stem


def is_temporary(name: str) -> bool:
    """A converted file not yet checked and renamed (`<name>.lbd.tmp-convert-<n>.lbd`)."""
    return f".lbd{TEMP_MARK}" in name.lower()


_counter = 0


def _temporary(folder: Path, base: str) -> Path:
    global _counter
    _counter += 1
    return folder / f"{base}.lbd{TEMP_MARK}{os.getpid()}-{_counter}.lbd"


def _rename_new(tmp: Path, target: Path) -> bool:
    """Rename `tmp` to `target` unless `target` exists (False then): never over another file."""
    if os.name == "nt":
        try:
            os.rename(tmp, target)                 # Windows refuses a name in use
            return True
        except FileExistsError:
            return False
    try:
        os.link(tmp, target)                       # fails if the name is in use, also in a race
    except FileExistsError:
        return False
    except OSError:                                # a file system without hard links
        if target.exists():
            return False
        os.rename(tmp, target)
        return True
    os.unlink(tmp)
    return True


def save_new(d: Any, path: Path) -> bool:
    """Save the dataset `d` as the new file `path` (an `.lbd` name), never over another file: under
    a temporary name in the same folder, then renamed without replacing. False when `path` is
    taken (nothing is kept then); a save that fails leaves nothing behind."""
    path = Path(path)
    tmp = _temporary(path.parent, path.name[: -len(".lbd")] if path.name.lower().endswith(".lbd") else path.name)
    try:
        d.save(tmp)
    except BaseException:
        _remove(tmp)
        raise
    if _rename_new(tmp, path):
        return True
    _remove(tmp)
    return False


def place(tmp: Path, folder: Path, base: str) -> Path:
    """Rename the checked temporary file `tmp` to `<base>.lbd` in `folder`, or `<base> (2).lbd` …
    when that name is in use. Returns the name it got."""
    k = 1
    while True:
        target = folder / (f"{base}.lbd" if k == 1 else f"{base} ({k}).lbd")
        if not target.exists() and _rename_new(tmp, target):
            return target
        k += 1


@dataclass
class Written:
    """What `write_outputs` wrote: the new files, and its notes (e.g. the time LBD set)."""
    paths: List[Path] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)


def write_outputs(outputs: Sequence[Tuple[Any, Optional[str]]], *, source: Path, folder: Path, suffix: Optional[str],
                  note: Dict[str, Any], who: str, check: bool = True,
                  on_written: Optional[Callable[[Path], None]] = None) -> Written:
    """Write each (dataset, suggested name) of a conversion into `folder` as a new `.lbd` file,
    with `note` as its `/meta/derived_from`: under a temporary name, read back, then renamed to
    a free name (never over another file). `check`: refuse what `check_dataset` refuses (LBD Viewer
    checks a dataset read back from its scratch copy again, after `fresh`: the check in the
    plugin's own process ran beside its code). A dataset without
    a `created` time gets the source's (said in `notes`). Raises ConvertFailed for the first
    output that can't be written; those written before stay (they are complete files)."""
    import lbd

    folder = Path(folder)
    out = Written()
    if not outputs:
        raise ConvertFailed(f"{who} gave no data for {Path(source).name}: nothing was written. It is a problem "
                            f"in the plugin, or the file holds nothing it can read.", cause=A_PLUGIN)
    stem = clean_name(stem_of(source, suffix))
    for k, (d, name) in enumerate(outputs):
        if check:
            check_dataset(d, who)
        base = clean_name(name) if name else (stem if k == 0 else f"{stem} - {k + 1}")
        if d.created is None:
            d.created = modified_of(note)
            if not out.notes:
                out.notes.append(f"{who} didn't say when the data of {Path(source).name} was made: the new "
                                 f"file's date is the source file's ({modified_of(note)}).")
        meta = dict(d.meta)
        meta[META_KEY] = dict(note)
        d.meta = meta
        tmp = _temporary(folder, base)
        try:
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                d.save(tmp)
                lbd.load(tmp)                      # read back: a file that doesn't read is never kept
            for w in caught:
                out.notes.append(f"{tmp.name.split(TEMP_MARK)[0]}: {w.message}")
        except Exception as e:                     # noqa: BLE001 - said with the source and the plugin
            _remove(tmp)
            cause = getattr(e, "cause", None) or A_PLUGIN
            raise ConvertFailed(f"{Path(source).name}: the file {who} gave couldn't be written as .lbd ({e}); "
                                f"nothing of it was kept" + (f" ({len(out.paths)} written before it stay)"
                                                             if out.paths else ""),
                                cause=THE_COMPUTER if isinstance(e, OSError) else cause) from e
        target = place(tmp, folder, base)
        out.paths.append(target)
        if on_written is not None:
            on_written(target)
    return out


def _remove(path: Path) -> None:
    try:
        os.unlink(path)
    except OSError:
        pass


# ---- converted before ---------------------------------------------------------------------------------


@dataclass
class Before:
    """Earlier outputs of a source: `same` (the same file: equal SHA-256) and `changed` (a file of
    the same name since changed: another SHA-256)."""
    same: List[Path] = field(default_factory=list)
    changed: List[Path] = field(default_factory=list)

    def __bool__(self) -> bool:
        return bool(self.same or self.changed)

    def words(self, source_name: str) -> str:
        """What the user is told before converting again (05-A13)."""
        def names(ps: List[Path]) -> str:
            shown = ", ".join(f"'{p.name}'" for p in ps[:3])
            return shown + (f" and {len(ps) - 3} more" if len(ps) > 3 else "")

        if self.same:
            said = f"{source_name} was converted before, as {names(self.same)}."
        else:
            said = (f"{source_name} was converted before, as {names(self.changed)}, from an earlier version of this "
                    f"file (it has changed since).")
        return (said + " Converting again makes new files; the earlier ones stay as they are, and labels set on them "
                       "aren't carried over.")


def note_of(path: Path) -> Optional[Dict[str, Any]]:
    """The `/meta/derived_from` of a converted `.lbd` file (its sources have a SHA-256), or None (no
    such note, or the file can't be read)."""
    found = derived.note_of(path)
    return found if found is not None and "sha256" in found else None


def converted_before(record: Dict[str, Any], candidates: Iterable[Tuple[Path, Optional[Dict[str, Any]]]],
                     near: Optional[Iterable[Path]] = None) -> Before:
    """Which `candidates` ([(an .lbd file, its note, `{}` for none, or None to read it)]) were
    converted from the source `record` describes: by SHA-256 (the same file, wherever it is) or by
    name (an earlier version). A name match counts only for a file in one of the folders `near`
    (the source's and the destination's; None: anywhere): another folder's file of the same name
    is another file (review 30e #11)."""
    out = Before()
    seen = set()
    folders = None if near is None else {os.path.normcase(str(Path(f))) for f in near}
    for path, note in candidates:
        key = os.path.normcase(str(path))
        if key in seen:
            continue
        seen.add(key)
        if note is None:
            note = note_of(path)
        if not note:
            continue
        sources = derived.sources_of(note)
        if any(src.get("sha256") == record["sha256"] for src in sources):
            out.same.append(Path(path))
        elif any(src["file"] == record["file"] for src in sources) and (
                folders is None or os.path.normcase(str(Path(path).parent)) in folders):
            out.changed.append(Path(path))
    return out


def folder_candidates(folder: Path) -> List[Tuple[Path, None]]:
    """The `.lbd` files of a folder (not its subfolders), to look for earlier outputs."""
    try:
        return [(Path(e.path), None) for e in os.scandir(folder)
                if e.is_file() and e.name.lower().endswith(".lbd") and not is_temporary(e.name)]
    except OSError:
        return []


class FolderNotes:
    """The notes of where the `.lbd` files of folders came from, each folder read once (review 30e
    #17): converting many sources into one folder reads each file's header once, not once per
    source. A file written meanwhile is added with `add`."""

    def __init__(self) -> None:
        self._by_folder: Dict[str, List[Tuple[Path, Dict[str, Any]]]] = {}

    def of(self, folder: Path) -> List[Tuple[Path, Dict[str, Any]]]:
        """[(an .lbd file of `folder`, its note or `{}`)], as `converted_before` takes them."""
        key = os.path.normcase(str(Path(folder)))
        if key not in self._by_folder:
            self._by_folder[key] = [(p, note_of(p) or {}) for p, _ in folder_candidates(folder)]
        return self._by_folder[key]

    def add(self, path: Path) -> None:
        """A file written into a folder already read."""
        key = os.path.normcase(str(Path(path).parent))
        if key in self._by_folder:
            self._by_folder[key].append((Path(path), note_of(path) or {}))


# ---- converting in this Python (`lbd convert`, scripts) ---------------------------------------------------

PROBE_LIMIT = 2.0          # seconds a converter's probe may take per file


def _import(found: Any, ref: str) -> Callable[..., Any]:
    """A plugin's function `module:name`, imported in this process (its folder put on `sys.path`,
    after LBD's own packages, for a development or plugin-folder plugin: as its own process does)."""
    import importlib
    import sys

    if found.path_entry is not None and str(found.path_entry) not in sys.path:
        sys.path.append(str(found.path_entry))
    module, _, attr = ref.partition(":")
    try:
        obj: Any = importlib.import_module(module)
        for part in attr.split("."):
            obj = getattr(obj, part)
    except Exception as e:  # noqa: BLE001 - the plugin's failure to load, named
        raise ConvertFailed(f"{found}: importing {ref} failed ({type(e).__name__}: {e}); it is a problem in the "
                            f"plugin: reinstall it or tell its author", cause=A_PLUGIN) from e
    return obj


def _takes_ctx(function: Callable[..., Any]) -> bool:
    """Whether a plugin's function takes `ctx` (it is passed only then, as in LBD Viewer)."""
    import inspect

    try:
        params = inspect.signature(function).parameters.values()
    except (TypeError, ValueError):
        return False
    return any(p.name == "ctx" or p.kind is inspect.Parameter.VAR_KEYWORD for p in params)


def _probe_here(found: Any, part: Any, path: Path) -> Optional[str]:
    """The converter's probe on `path`, at most PROBE_LIMIT s: None when it says yes, else why not."""
    import threading

    if part.probe is None:
        return None
    probe = _import(found, part.probe)
    answer: Dict[str, Any] = {}

    def run() -> None:
        try:
            answer["yes"] = probe(path=path)
        except Exception as e:  # noqa: BLE001 - said as the probe's answer
            answer["error"] = f"{type(e).__name__}: {e}"

    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(PROBE_LIMIT)
    if t.is_alive():
        return f"{found.name} can't convert it: its check of the file took longer than {PROBE_LIMIT:g} s"
    if "error" in answer:
        return f"{found.name} can't convert it: its check failed ({answer['error']})"
    return None if answer.get("yes") is True else f"it isn't a file {found.name} ({part.title}) reads (its check says no)"


def parameters_of(found: Any, part: Any, given: Dict[str, Any]) -> Dict[str, Any]:
    """`given` checked against the converter's parameters (JSON Schema): unknown ones and wrong
    values refused, each named; a parameter not given gets its default."""
    from .schema import validate

    problems, out = [], {}
    for key, value in given.items():
        if key not in part.parameters:
            problems.append(f"'{key}' isn't a parameter of {part.title} ({', '.join(sorted(part.parameters)) or 'it takes none'})")
        else:
            problems += validate(value, part.parameters[key], key)
            out[key] = value
    for key, schema in part.parameters.items():
        if key not in given:
            if "default" in schema:
                out[key] = schema["default"]
            else:
                problems.append(f"'{key}' is needed ({schema.get('title', key)})")
    if problems:
        raise ConvertFailed(f"{found} ({part.title}) wasn't run: " + "; ".join(problems), cause="your action")
    return out


@dataclass
class Converted:
    """One source converted (or not) by `convert_here`: what was written, or why not."""
    source: Path
    paths: List[Path] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    skipped: Optional[str] = None


def convert_here(source: Path, match: Match, *, to: Optional[Path] = None, parameters: Optional[Dict[str, Any]] = None,
                 again: bool = False, on_progress: Optional[Callable[[float, float, str], None]] = None,
                 notes: Optional[FolderNotes] = None) -> Converted:
    """Convert `source` with `match` (a converter found by `matching`) in this Python: the plugin's
    code runs here (as `lbd.plugins.use` does for drawing), LBD writes the files as LBD Viewer does.
    A source converted before (in the destination folder) is skipped unless `again`. `notes`: the
    folders' notes, shared by the sources of one command (each folder read once)."""
    import tempfile

    from lbd import __version__
    from .api import Context

    source = Path(source)
    found, part = match.plugin, match.part
    folder = Path(to) if to is not None else source.parent
    out = Converted(source)
    if part.max_source_mb is not None and source.stat().st_size / 1e6 > part.max_source_mb:
        out.skipped = (f"it is {source.stat().st_size / 1e6:,.0f} MB; {found.name} ({part.title}) takes files of at "
                       f"most {part.max_source_mb:g} MB")
        return out
    no = _probe_here(found, part, source)
    if no:
        out.skipped = no
        return out
    params = parameters_of(found, part, parameters or {})
    record = source_record(source)
    notes = notes if notes is not None else FolderNotes()
    before = converted_before(record, notes.of(folder))
    if before and not again:
        out.skipped = before.words(source.name)
        return out
    function = _import(found, part.function)
    from .calling import who as _who

    who = _who(found.name, found.version, part.title)
    with tempfile.TemporaryDirectory(prefix="lbd-convert-") as temp:
        ctx = Context(plugin_id=found.id, plugin_version=found.version, lbd_version=__version__,
                      settings=found.manifest.default_settings(), temp_dir=Path(temp), on_progress=on_progress)
        try:
            value = function(path=source, **params, **({"ctx": ctx} if _takes_ctx(function) else {}))
            outputs = outputs_of(value, who)              # a generator runs here
        except ConvertFailed:
            raise
        except Exception as e:  # noqa: BLE001 - the plugin's failure, named
            from .api import PluginError

            words = str(e) if isinstance(e, PluginError) else f"{type(e).__name__}: {e} (a problem in the plugin)"
            raise ConvertFailed(f"{who} couldn't convert {source.name}: {words}", cause=A_PLUGIN) from e
        note = converted_note(record, match.ref, found.version, params)
        written = write_outputs(outputs, source=source, folder=folder, suffix=match.suffix, note=note, who=who,
                                on_written=notes.add)
    out.paths, out.notes = written.paths, written.notes
    return out
