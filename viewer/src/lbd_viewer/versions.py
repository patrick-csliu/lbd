"""A data file's version: what tells LBD that the file changed (plan 17).

The version is the file's modification time and size. Every part of the viewer that keeps
something drawn or read from a file keys it by the version: the pages' check for changed files,
the memory cache, Explore's sessions, Save view's "changed since you opened it", the previews
and the Library's index.

When LBD itself writes only labels into a file (label_writer.py), the data and the saved view
are unchanged, so nothing of that should be read or drawn again. `label_written` records the
new version as the same content as the one before, and `content` gives the version before the
label write as long as the file stays as LBD left it. Any other change (a script's
`lbd.set_labels`, a new measurement) gives a new version as before. The records live in memory
only: after a restart every cache starts fresh anyway.

Every other edit LBD makes of a finished file (metadata, a saved view, a style, a plugin's results:
files.edit_data_file) leaves its data as it is too, but the file has a new version, since what was
written is new. `data_kept` records that step, and `same_data` says whether only such steps lie between
two versions: what was worked out from the data (a fit not saved yet) still holds then. A file LBD renames keeps its record under
the new name (`renamed`); a file LBD recycles loses it (`forget`).
"""

from __future__ import annotations

import os
import threading
from typing import Dict, Optional, Tuple

_lock = threading.Lock()
_same: Dict[str, Tuple[str, str]] = {}      # file → (version on disk after LBD's label write, content version)


_kept: Dict[str, Dict[str, str]] = {}       # file → {version on disk before an edit of LBD's: after it}
KEPT_MOST = 1000                            # steps remembered per file


def _key(path: "os.PathLike[str] | str") -> str:
    return os.path.normcase(os.path.abspath(os.fspath(path)))


def raw(st: os.stat_result) -> str:
    """The version on disk: modification time and size."""
    return f"{st.st_mtime_ns}-{st.st_size}"


def content(path: "os.PathLike[str] | str", st: Optional[os.stat_result] = None) -> str:
    """The file's version, unchanged by LBD's own label writes. Raises OSError if it is gone."""
    on_disk = raw(st if st is not None else os.stat(path))
    with _lock:
        same = _same.get(_key(path))
    return same[1] if same is not None and same[0] == on_disk else on_disk


def label_written(path: "os.PathLike[str] | str", before: str, after: str) -> None:
    """LBD changed only the labels of `path`: the file on disk went from version `before` to
    `after` (both raw), and its content version stays what it was before."""
    with _lock:
        same = _same.get(_key(path))
        was = same[1] if same is not None and same[0] == before else before
        _same[_key(path)] = (after, was)


def data_kept(path: "os.PathLike[str] | str", before: str, after: str) -> None:
    """LBD itself changed `path` from version `before` to `after` (both raw) and left its data as it is."""
    with _lock:
        steps = _kept.setdefault(_key(path), {})
        if len(steps) >= KEPT_MOST:
            steps.clear()
        if before != after:
            steps[before] = after


def same_data(path: "os.PathLike[str] | str", old: str, new: str) -> bool:
    """Whether `path` holds the same data at version `new` as it did at `old`: only edits of LBD's own lie
    between them. (Any other program's write breaks the chain: then it isn't known, so False.)"""
    if old == new:
        return True
    with _lock:
        steps = _kept.get(_key(path), {})
        seen = set()
        while old in steps and old not in seen:
            seen.add(old)
            old = steps[old]
            if old == new:
                return True
    return False


def forget(path: "os.PathLike[str] | str") -> None:
    with _lock:
        _kept.pop(_key(path), None)
        _same.pop(_key(path), None)


def renamed(old: "os.PathLike[str] | str", new: "os.PathLike[str] | str") -> None:
    """LBD renamed the file: the record of its label writes goes with it (F-2005). A rename keeps
    the modification time and size, so the renamed file still has the content version it had; an
    open Figure tab of it then doesn't think it changed and keeps its unsaved settings."""
    with _lock:
        steps = _kept.pop(_key(old), None)
        if steps is not None:
            _kept[_key(new)] = steps
        same = _same.pop(_key(old), None)
        if same is not None:
            _same[_key(new)] = same
