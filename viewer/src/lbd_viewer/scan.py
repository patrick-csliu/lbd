"""List folders and files for the folder panel: .lbd data (also .lbd.writing: being written),
.lbd.json styles and images. The Library also lists rescue files (name.lbd.rescue)."""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
from collections import OrderedDict
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Sequence, Tuple

# a style file's name ends so (lbd.plot.style.STYLE_SUFFIX, a test keeps them equal): written here,
# so listing files doesn't load the drawing code (plan 41, A2)
STYLE_SUFFIX = ".lbd.json"

from .images import is_image

# Folders never worth showing: VCS/tool caches, and Synology/Windows system folders.
SKIP_DIRS = {
    ".git", ".svn", ".hg", "__pycache__", "node_modules", ".venv", "venv", ".ipynb_checkpoints",
    "@eaDir", "#recycle", "#snapshot", "$RECYCLE.BIN", "System Volume Information",
}


def is_writing(name: str) -> bool:
    """A data file still being written by lbd.Writer (or stopped before finishing)."""
    return name.lower().endswith(".lbd.writing")


def is_lbd(name: str) -> bool:
    """A data file (also one being written); never a converted file LBD hasn't checked and renamed
    yet (`name.lbd.tmp-convert-….lbd`, plan 30e: a temporary file, left behind if LBD stopped)."""
    low = name.lower()
    return (low.endswith(".lbd") and ".lbd.tmp-convert-" not in low) or is_writing(name)


# A save that failed keeps what it was given in `name.lbd.rescue` (or `name.lbd.2.rescue` …, when
# that name is taken), as LBD's modules write it (spec: data that can't make a valid file).
_RESCUE = re.compile(r"\.lbd(\.\d+)?\.rescue$", re.IGNORECASE)


def is_rescue(name: str) -> bool:
    """The rescue file of a save that failed (plan 28, item 23)."""
    return bool(_RESCUE.search(name))


def rescued_name(name: str) -> str:
    """The .lbd name a rescue file was meant to be saved as: "name.lbd"."""
    return _RESCUE.sub(".lbd", name)


def is_indexed(name: str) -> bool:
    """A file the Library lists: data files (also being written) and rescue files."""
    return is_lbd(name) or is_rescue(name)


def file_type(name: str) -> Optional[str]:
    """'lbd', 'style', 'image', or None for files the panel doesn't show."""
    low = name.lower()
    if is_lbd(low):
        return "lbd"
    if low.endswith(STYLE_SUFFIX):
        return "style"
    if is_image(name):
        return "image"
    return None


def _skip_dir(name: str) -> bool:
    return name in SKIP_DIRS or name.startswith(".")


def list_dir(path: Path, also: Sequence[str] = ()) -> Dict[str, Any]:
    """Direct subfolders and shown files of one folder (lazy tree loading).

    Entries that can't be read (no permission, a broken link) are not dropped silently: they
    are listed under "errors" with the reason, so the folder panel can show them.

    `also`: endings of other files to list too, with the type "other" (a plugin's page lists its
    own kinds, plan 30d). They are left out of the signature, so it is the folder's one signature
    (`POST /api/changes` compares it, watch.ts).
    """
    endings = tuple(e.lower() for e in also)
    dirs: List[str] = []
    files: List[Dict[str, Any]] = []
    errors: List[Dict[str, str]] = []
    with os.scandir(path) as it:
        for e in it:
            try:
                if e.is_dir(follow_symlinks=False):
                    if not _skip_dir(e.name):
                        dirs.append(e.name)
                elif e.is_file():
                    t = file_type(e.name) or ("other" if endings and e.name.lower().endswith(endings) else None)
                    if t:
                        st = e.stat()
                        files.append({"name": e.name, "type": t, "size": st.st_size, "mtime": st.st_mtime})
                elif e.is_symlink() and file_type(e.name):
                    errors.append({"name": e.name, "error": "broken link (its target doesn't exist)"})
            except OSError as err:
                errors.append({"name": e.name, "error": err.strerror or str(err)})
    dirs.sort(key=str.lower)
    files.sort(key=lambda f: f["name"].lower())
    listing = {"path": str(path), "dirs": dirs, "files": files, "errors": errors}
    own = {**listing, "files": [f for f in files if f["type"] != "other"]}
    return {**listing, "signature": signature(own)}


def signature(listing: Dict[str, Any]) -> str:
    """A short text that changes whenever the listing does: a file or folder added, removed or
    renamed, or a file rewritten (size or time). The pages compare it to see that a folder changed
    (watch.ts in the web UI)."""
    text = json.dumps([listing["dirs"], listing["files"], listing["errors"]], sort_keys=True)
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def walk_files(root: Path, errors: Optional[List[Dict[str, str]]] = None,
               also: Optional[Callable[[str], bool]] = None) -> Iterator[Path]:
    """All shown files under `root`, recursively, skipping SKIP_DIRS; with `also`, the files whose
    name it accepts too (the Library: files left behind, library.left_behind_name).

    Folders that can't be read are added to `errors` (if given) instead of being skipped silently.
    """
    def onerror(e: OSError) -> None:
        if errors is not None:
            errors.append({"path": str(e.filename), "error": e.strerror or str(e)})

    for dirpath, dirnames, filenames in os.walk(root, onerror=onerror):
        dirnames[:] = sorted((d for d in dirnames if not _skip_dir(d)), key=str.lower)
        for f in sorted(filenames, key=str.lower):
            if file_type(f) or (also is not None and also(f)):
                yield Path(dirpath) / f


PAGE_KINDS = ("lbd", "style", "image")   # LBD's own kinds a plugin page's `file_kinds` may name


def kinds_test(kinds: Sequence[str]) -> Callable[[str], bool]:
    """Whether a file name is one of `kinds` (a plugin page's `file_kinds`: LBD's kinds and endings
    of its own), by the folder listing's rule: a file LBD knows is its kind, never an ending's."""
    own = {k for k in kinds if k in PAGE_KINDS}
    endings = tuple(k.lower() for k in kinds if k.startswith("."))

    def accept(name: str) -> bool:
        t = file_type(name)
        if t is not None:
            return t in own
        return bool(endings) and name.lower().endswith(endings)
    return accept


def is_link(entry: os.DirEntry) -> bool:
    """A symbolic link or a Windows junction (or another reparse point), which a look through
    folders doesn't follow (as plugin_state's)."""
    if entry.is_symlink() or (hasattr(entry, "is_junction") and entry.is_junction()):
        return True
    return bool(getattr(entry.stat(follow_symlinks=False), "st_file_attributes", 0) & 0x400)  # REPARSE_POINT


class _Look:
    """What looking through one folder found: the file that answered yes, or the folders read
    (with their modification times: a file added or removed changes its folder's)."""

    def __init__(self, holds: Optional[bool], error: Optional[str], found: Optional[str], dirs: Dict[str, int]):
        self.holds, self.error, self.found, self.dirs = holds, error, found, dirs

    def answer(self) -> Dict[str, Any]:
        return {"holds": self.holds, "error": self.error}

    def still(self) -> bool:
        """The answer still holds: its file is still there, or no folder read changed since."""
        if self.found is not None:
            return os.path.isfile(self.found)
        try:
            return all(os.stat(d).st_mtime_ns == t for d, t in self.dirs.items())
        except OSError:
            return False


class FolderLook:
    """A plugin page's Folders with `empty_folders = "hide"` (plan 35 §11): whether a folder holds a
    file of the page's kinds, in it or below it. The page asks folder by folder in the background
    (FolderPanel.tsx), and again from time to time to notice files added or removed; the answers
    are kept, so asking again only reads the folders' times until something changed.

    `holds` is None when a folder (or one below it) couldn't be read and nothing was found: the
    page shows such a folder, marked, rather than hide what it can't see into."""

    MAX = 2048        # answers kept (the oldest asked go first)
    # one look's budget: past it the answer is None, "too large to look through" (the page shows
    # the folder, marked), so a page never makes the viewer read a whole disk
    MAX_FOLDERS = 20000
    MAX_SECONDS = 10.0

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._kept: "OrderedDict[Tuple[str, Tuple[str, ...]], _Look]" = OrderedDict()

    def holds(self, path: Path, kinds: Sequence[str]) -> Dict[str, Any]:
        key = (os.path.normcase(str(path)), tuple(sorted(set(kinds))))
        with self._lock:
            kept = self._kept.get(key)
        if kept is not None and kept.still():
            with self._lock:
                if key in self._kept:
                    self._kept.move_to_end(key)
            return kept.answer()
        look = self._look(path, kinds_test(kinds))
        with self._lock:
            self._kept[key] = look
            self._kept.move_to_end(key)
            while len(self._kept) > self.MAX:
                self._kept.popitem(last=False)
        return look.answer()

    @classmethod
    def _look(cls, path: Path, accept: Callable[[str], bool]) -> _Look:
        """Folder by folder (skipping SKIP_DIRS, as the tree does), until the first file of the kinds.
        A link or a junction below `path` isn't looked through (it may lead outside the open folders,
        or back up: each folder is read once), nor more than MAX_FOLDERS folders or MAX_SECONDS."""
        dirs: Dict[str, int] = {}
        seen: set = set()
        first_error: Optional[str] = None
        todo = [str(path)]
        end = time.monotonic() + cls.MAX_SECONDS
        while todo:
            if len(dirs) >= cls.MAX_FOLDERS or time.monotonic() >= end:
                return _Look(None, f"{path}: too large to look through (more than {len(dirs)} folders "
                                   f"or {cls.MAX_SECONDS:g} s); it is shown", None, dirs)
            d = todo.pop()
            try:
                st = os.stat(d)
                dirs[d] = st.st_mtime_ns
                if (st.st_dev, st.st_ino) in seen and st.st_ino:
                    continue
                seen.add((st.st_dev, st.st_ino))
                subs = []
                with os.scandir(d) as it:
                    for e in it:
                        try:
                            if e.is_dir(follow_symlinks=False) or (e.is_symlink() and e.is_dir()):  # (a symbolic link
                                if is_link(e):                                                     # to a folder too)
                                    first_error = first_error or f"{e.path}: a link to another folder, not looked through"
                                elif not _skip_dir(e.name):
                                    subs.append(e.path)
                            elif accept(e.name) and e.is_file():
                                return _Look(True, None, e.path, {})
                        except OSError as err:
                            first_error = first_error or f"{e.path}: {err.strerror or err}"
                todo.extend(sorted(subs, key=str.lower, reverse=True))
            except OSError as err:
                first_error = first_error or f"{d}: {err.strerror or err}"
        return _Look(None if first_error else False, first_error, None, dirs)


def search(root: Path, query: str, limit: int = 500) -> Dict[str, Any]:
    """Files under `root` whose path relative to it contains `query` (case-insensitive).

    "truncated" is true when more than `limit` files match; "errors" lists folders and files
    that couldn't be read, so an incomplete result is visible as such.
    """
    if limit < 1:
        raise ValueError("limit must be at least 1")
    q = query.lower().strip()
    results: List[Dict[str, Any]] = []
    errors: List[Dict[str, str]] = []
    truncated = False
    for p in walk_files(root, errors):
        rel = os.path.relpath(p, root)
        if q in rel.lower():
            if len(results) >= limit:
                truncated = True
                break
            try:
                st = p.stat()
            except OSError as err:
                errors.append({"path": str(p), "error": err.strerror or str(err)})
                continue
            results.append({"path": str(p), "rel": rel, "type": file_type(p.name), "size": st.st_size,
                            "mtime": st.st_mtime})
    return {"root": str(root), "query": query, "results": results, "truncated": truncated, "errors": errors}
