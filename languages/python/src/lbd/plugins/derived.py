"""Where a file LBD writes for a plugin came from: `/meta/derived_from` (plan 30e).

Every file LBD writes from a plugin's results carries one note of where it came from, in one
layout, whatever made it: a converted file (Library → Convert to .lbd…, `lbd convert`), an
analysis's results (Explore → Analysis → Save as .lbd), a summary of several files
(`ctx.save_summary`: actions, commands, automations). It is ordinary metadata (spec §1.4), so every
language module reads it as it reads any metadata; the layout is documented on the developer
pages (docs/developers/plugins/derived-from.md).

`/meta/derived_from` (layout 1):

| Key | Holds |
|---|---|
| `layout` | `1`: this layout |
| `plugin`, `plugin_version` | the plugin that made the results, and its version |
| `contribution` | which of its parts: `"<kind>/<name>"` as in its manifest (`analyses/peak_fit`) |
| `parameters` | the parameters it was called with, as JSON text |
| `files`, `ids` | the sources: each one's file name (never its folder) and LBD id (`""` for a file that isn't `.lbd`), one entry per source, in order |
| `sha256`, `size`, `modified` | a converter's source only (LBD tells a file converted before by them): each one's SHA-256, size in bytes and time (ISO-8601 with its UTC offset), in the order of `files` |
| `steps` | Explore's analyses only: what made the numbers analysed, as JSON text (the value form, the operations and equations that applied, then the analysis) |
| `errors` | when results have errors: a group `{result value: its error value}` |
| `seed` | for a plugin part that declares `random = true`: the seed of its random numbers |
| `made` | when the file was made (UTC, ISO-8601 with milliseconds and `Z`) |
| `lbd` | the program that wrote it (`python lbd 3.1.1 (LBD Viewer 3.1.1)`) |

`note(...)` makes it (LBD's own writers all use it); `sources_of(note)` gives the sources back one
by one; `note_of(path)` reads it from a file.
"""

from __future__ import annotations

import datetime as _dt
import json
import warnings
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

META_KEY = "derived_from"           # /meta/derived_from
LAYOUT = 1                          # this layout
SOURCE_KEYS = ("files", "ids")      # every source has these
FOREIGN_KEYS = ("sha256", "size", "modified")    # a source that isn't an .lbd file (a converter's) also these


def now() -> str:
    """The time now as the note says it: UTC, ISO-8601 with milliseconds and `Z`."""
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def parameters_text(parameters: Mapping[str, Any]) -> str:
    """Parameters as the note keeps them: JSON text, keys sorted (numpy numbers and arrays as
    plain numbers and lists; anything else as its text)."""
    return json.dumps(_plain(dict(parameters or {})), sort_keys=True, ensure_ascii=False, default=str)


def _plain(v: Any) -> Any:
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    if hasattr(v, "tolist") and callable(v.tolist):        # a numpy number or array
        return v.tolist()
    return v


def lbd_source(path: Path, file_id: Optional[str] = None) -> Dict[str, Any]:
    """A source that is an `.lbd` file (or another LBD can read for an id): its name and id
    (`file_id` given, or read from the file; `""` when it has none or can't be read)."""
    path = Path(path)
    if file_id is None:
        try:
            import lbd

            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                file_id = lbd.info(path).id or ""
        except Exception:                                   # noqa: BLE001 - not an .lbd file, or unreadable: no id
            file_id = ""
    return {"file": path.name, "id": file_id or ""}


def note(*, plugin: str, plugin_version: str, contribution: str, parameters: Mapping[str, Any],
         sources: Sequence[Mapping[str, Any]], steps: Optional[Sequence[Any]] = None,
         errors: Optional[Mapping[str, str]] = None, seed: Optional[int] = None,
         made: Optional[str] = None, program: Optional[str] = None) -> Dict[str, Any]:
    """`/meta/derived_from` of a new file (its layout: this module's description). `sources`: one dict per source with
    `file` and `id` (`lbd_source`), and for one that isn't an `.lbd` file also `sha256`, `size`,
    `modified` (`converting.source_record`): all sources alike. `steps`: Explore's processing record
    (written as JSON text). `program`: the writer's name (default `lbd.io.program_name()`)."""
    if not sources:
        raise ValueError("a derived file's note names at least one source")
    foreign = [all(k in s for k in FOREIGN_KEYS) for s in sources]
    if any(foreign) and not all(foreign):
        raise ValueError("a note's sources are all .lbd files or all other files (sha256, size, modified for each)")
    if program is None:
        from lbd.io import program_name

        program = program_name()
    out: Dict[str, Any] = {
        "layout": LAYOUT, "plugin": plugin, "plugin_version": plugin_version, "contribution": contribution,
        "parameters": parameters_text(parameters),
        "files": [str(s["file"]) for s in sources], "ids": [str(s.get("id") or "") for s in sources]}
    if all(foreign):
        out["sha256"] = [str(s["sha256"]) for s in sources]
        out["size"] = [int(s["size"]) for s in sources]
        out["modified"] = [str(s["modified"]) for s in sources]
    if steps is not None:
        out["steps"] = json.dumps(_plain(list(steps)), ensure_ascii=False, default=str)
    if errors:
        out["errors"] = {str(k): str(v) for k, v in errors.items()}
    if seed is not None:
        out["seed"] = int(seed)
    out["made"] = made or now()
    out["lbd"] = program
    return out


def sources_of(found: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """A note's sources one by one: [{file, id, (sha256, size, modified)}], in order."""
    files = _listed(found.get("files"))
    out: List[Dict[str, Any]] = [{"file": str(f)} for f in files]
    for key, as_key in (("ids", "id"), ("sha256", "sha256"), ("size", "size"), ("modified", "modified")):
        if key not in found:
            continue
        for s, v in zip(out, _listed(found[key])):
            s[as_key] = int(v) if key == "size" else str(v)
    return out


def _listed(v: Any) -> List[Any]:
    """A list as metadata reads it back (a list of texts, a numpy array, or one value)."""
    if v is None:
        return []
    if hasattr(v, "tolist") and callable(v.tolist):
        v = v.tolist()
    return list(v) if isinstance(v, (list, tuple)) else [v]


def note_of(path: Path) -> Optional[Dict[str, Any]]:
    """The `/meta/derived_from` of an `.lbd` file, or None (no note, or the file can't be read)."""
    try:
        import lbd

        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            found = lbd.info(path).meta.get(META_KEY)
    except Exception:                                       # noqa: BLE001 - a file that can't be read holds no note
        return None
    return dict(found) if isinstance(found, dict) else None
