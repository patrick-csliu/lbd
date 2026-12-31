"""Labels in the Library (plan 8b): which file each sidecar entry belongs to, labels shared by
copies, files followed when renamed or moved, and the actions that change labels or identities.

The sidecars (labels.py) are the original; the index (library.py) keeps a copy of each file's
labels for listing, filtering and searching. `apply` works that copy out again after a scan:

- An entry with an `id` belongs to the files with that id: in its own folder first; identical
  copies elsewhere share it (their sidecars' entries are merged for showing, and an edit is
  written to all of them). Copies in conflict (same id, different contents) don't share: each
  keeps its own folder's entry until the user resolves it.
- An entry whose file is gone is followed: by id (moved to another open folder), or for a file
  without id by the file system's file ID (renamed or moved on the same drive, seen by the
  scan), then by its `created` time when exactly one unlabelled file has it. The entry is moved
  to the sidecar of the file's new folder. Otherwise it is listed as missing until the user
  points it to a file or discards it.
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

import h5py
from lbd import _durable

from . import earlier, files, labels, versions

if TYPE_CHECKING:
    from .library import LibraryIndex

LABEL_KEYS = ("star", "project", "users", "tags", "comment")


def _rows(ix: "LibraryIndex") -> List[Dict[str, Any]]:
    """The indexed files, without those in an open folder that can't be reached now: they keep
    the labels they were shown with until it is back (F-513)."""
    keys = ("path", "name", "id", "created", "conflict", "version", "fsid", "file_labels")
    with ix._lock:
        cur = ix._connect().execute(f"SELECT {', '.join(keys)} FROM files")
        rows = [dict(zip(keys, r)) for r in cur]
    away = getattr(ix, "unreachable", [])
    return [r for r in rows if not any(_inside(r["path"], f) for f in away)]


def _inside(path: str, folder: str) -> bool:
    p, f = os.path.normcase(path), os.path.normcase(folder).rstrip("\\/")
    return p == f or p.startswith(f + os.sep)


def _in_open_folders(folders: List[str], roots: List[str]) -> List[str]:
    from .library import in_open_folders           # (library.py imports this module when it needs it)

    return in_open_folders(folders, roots)


def _folders(ix: "LibraryIndex", rows: List[Dict[str, Any]]) -> List[str]:
    """Folders whose sidecar matters: those with data files, those inside an open folder that had
    labels before, and the open folders (where labels kept without a file are). A folder removed
    from the Library isn't one: nothing in it is missing or moved, its label file isn't touched."""
    out = {str(Path(r["path"]).parent) for r in rows} | {str(Path(root).resolve()) for root in ix.roots()}
    with ix._lock:
        had = [f for (f,) in ix._connect().execute("SELECT folder FROM sidecars")]
    out |= set(_in_open_folders(had, ix.roots()))
    away = getattr(ix, "unreachable", [])
    return sorted(f for f in out if not any(_inside(f, a) for a in away))


def apply(ix: "LibraryIndex", renames: Optional[Dict[str, str]] = None, _again: bool = False) -> List[str]:
    """Work out every file's labels from the sidecars again (after a scan or an edit); follow
    renamed or moved files; take what is newer in the labels the data files hold (plan 17).
    Returns notes for the user."""
    notes: List[str] = []
    renames = renames or {}
    rows = _rows(ix)
    by_path = {r["path"]: r for r in rows}
    by_id: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        if r["id"]:
            by_id.setdefault(r["id"], []).append(r)
    docs: Dict[str, Dict[str, Any]] = {}
    for folder in _folders(ix, rows):
        copies = labels.conflict_copies(Path(folder))
        if (Path(folder) / labels.SIDECAR).exists() or copies:
            doc = _read(ix, folder, notes)
            docs[folder] = {**_with_copies(ix, doc, copies, notes), **({"unreadable": True} if doc.get("unreadable") else {})}
            for who, minutes in labels.clocks_ahead(docs[folder]).items():
                if who not in ix.told_clocks:
                    ix.told_clocks.add(who)
                    notes.append(f"The clock of {who} seems to be {_ahead(minutes)} ahead of this computer's: labels changed there "
                                 "have times that haven't come yet. Set its clock; edits made now still count as the newer ones.")
    shown: Dict[str, Dict[str, Any]] = {}                  # path -> the labels shown for it
    accepted: Dict[str, List[str]] = {}                    # id -> versions the user said are the same
    missing: List[Dict[str, Any]] = []
    moves: List[Tuple[str, Dict[str, Any], Dict[str, Any]]] = []   # (from folder, entry, to row)
    labelled = set()

    def give(row, e):
        old = shown.get(row["path"])
        shown[row["path"]] = labels.merge(old, e) if old else e
        labelled.add(row["path"])

    def share(folder, e, doc=None):
        """An entry with an id, in `folder`: its files there, and identical copies elsewhere.
        Copies that differ in one folder (`doc`: its label file) don't share before the user
        chooses (F-1602): each reads its own entry (by id and name), else the folder's first one
        with that id (what they all showed before; set_labels splits it off on a change)."""
        here = [r for r in by_id.get(e["id"], []) if str(Path(r["path"]).parent) == folder]
        names = [r["name"] for r in here]
        for r in here:
            if doc is not None and r["conflict"] and len(here) > 1 and _own_entry(doc, r, names) is not e:
                continue
            give(r, e)
        for r in by_id.get(e["id"], []):
            if r not in here and not r["conflict"]:
                give(r, e)

    # "they are the same measurement" first: such copies share their labels in this very pass
    for doc in docs.values():
        for e in doc.get("files", []):
            if e.get("id") and e.get("accepted"):
                accepted.setdefault(e["id"], []).extend(e["accepted"])
    for ident, versions_ok in accepted.items():
        members = by_id.get(ident, [])
        if members and all(r["version"] in versions_ok for r in members):
            for r in members:
                r["conflict"] = 0
    for folder, doc in docs.items():
        for e in doc.get("files", []):
            if e.get("id"):
                here = [r for r in by_id.get(e["id"], []) if str(Path(r["path"]).parent) == folder]
                everywhere = by_id.get(e["id"], [])
                if here:
                    share(folder, e, doc)
                elif everywhere:                           # moved to another open folder
                    # the moved file itself (the file system's id) before another copy (F-506)
                    moved = by_path.get(renames.get(str(Path(folder) / e.get("name", "")), ""))
                    moves.append((folder, e, moved if moved in everywhere else everywhere[0]))
                elif (same := by_path.get(str(Path(folder) / e.get("name", "")))) and not same["id"]:
                    give(same, e)                          # its id was lost (saved by an older program)
                elif labels.has_labels(e):
                    missing.append({"folder": folder, **_brief(e)})
            else:
                path = str(Path(folder) / e.get("name", ""))
                path = renames.get(path, path)              # renamed / moved on the same drive
                r = by_path.get(path)
                if r is None and e.get("created"):          # moved further: by its date, if unique
                    same = [x for x in rows if x["created"] == e["created"] and x["path"] not in labelled]
                    r = same[0] if len(same) == 1 else None
                if r is None:
                    if labels.has_labels(e):
                        missing.append({"folder": folder, **_brief(e)})
                elif str(Path(r["path"]).parent) == folder and r["name"] == e.get("name"):
                    give(r, e)
                else:
                    moves.append((folder, e, r))
    ix.moves_waiting = False
    for frm, e, row in moves:
        try:
            notes += _move(frm, e, row, ix)
        except (labels.LabelsError, OSError) as why:          # a folder that can't be written: the others go on
            ix.moves_waiting = True
            told = (f"move {frm} {row['path']}", str(why))
            if told not in ix.told_copies:                    # tried again at every look, said once
                ix.told_copies.add(told)
                notes.append(f"The labels of {row['name']} couldn't follow it from {frm} yet ({why}). They are shown, and "
                             "kept where they were; LBD tries again when it next looks at the folders.")
        if row["id"] and row["id"] == e.get("id"):            # in its new folder, as the next look sees it
            share(str(Path(row["path"]).parent), e)
        else:
            give(row, e)
    held = {r["path"]: json.loads(r["file_labels"]) for r in rows if r.get("file_labels")}
    if not _again:
        notes += _label_files_gone(ix, rows, docs, held)
    unreadable = {folder for folder, doc in docs.items() if doc.get("unreadable")}
    if not _again and _take_from_files(ix, rows, shown, held, notes, unreadable):
        return notes + apply(ix, renames, _again=True)        # the label files changed: once more
    _store(ix, rows, shown, accepted)
    ix.label_state = _label_state(rows, shown, held)
    ix.missing = missing
    kept: Dict[str, Dict[str, List[str]]] = {k: {} for k in labels.KINDS}
    for folder, doc in docs.items():
        for kind, items in labels.kept(doc).items():
            for label in items:
                kept[kind].setdefault(label, []).append(folder)
    ix.kept = kept
    with ix._lock:
        db = ix._connect()
        db.execute("BEGIN")
        db.execute("DELETE FROM sidecars")
        db.executemany("INSERT INTO sidecars (folder) VALUES (?)", [(f,) for f in docs])
        db.execute("COMMIT")
    for hook in ix.after_apply:                                # the label writer looks what is out of date
        hook()
    return notes


def _ahead(minutes: float) -> str:
    return f"{minutes:.0f} minutes" if minutes < 120 else f"{minutes / 60:.0f} hours" if minutes < 2880 else f"{minutes / 1440:.0f} days"


def _read(ix: "LibraryIndex", folder: str, notes: List[str]) -> Dict[str, Any]:
    """A folder's labels; that they can't be read is said once for each version of the label file."""
    said: List[str] = []
    doc = labels.read(Path(folder), said)
    if doc.get("unreadable"):
        p = Path(folder) / labels.SIDECAR
        told = (str(p), labels._version(p))
        if told in ix.told_copies:
            return doc
        ix.told_copies.add(told)
    notes += said
    return doc


def _label_files_gone(ix: "LibraryIndex", rows, docs: Dict[str, Any], held: Dict[str, Any]) -> List[str]:
    """A folder's label file that was there at the last look and is gone now (deleted, or set
    aside as damaged) while its folder is still there (plan 29 item 4 row 12): the labels come
    back from the data files (`_take_from_files` writes them into a new label file), and what
    can't come back is said, never lost silently: "The label file of X is gone: labels taken back
    from N data files; these M files' labels couldn't be (…)". Said only when a file in it had
    labels (LBD itself removes a label file that holds nothing)."""
    with ix._lock:
        db = ix._connect()
        before = _in_open_folders([f for (f,) in db.execute("SELECT folder FROM sidecars")], ix.roots())
        labelled = {p for (p,) in db.execute(
            "SELECT path FROM files WHERE star = 1 OR COALESCE(project, '') != '' OR users != '' OR tags != '' "
            "OR comment != ''")}
    away = getattr(ix, "unreachable", [])
    notes = []
    for folder in before:
        if folder in docs or not os.path.isdir(folder) or any(_inside(folder, a) for a in away):
            continue
        here = [r for r in rows if str(Path(r["path"]).parent) == folder and r["path"] in labelled]
        if not here:
            continue
        back = [r for r in here if held.get(r["path"])]
        lost = [r["name"] for r in here if not held.get(r["path"])]
        text = f"The label file of {folder} is gone: labels taken back from {len(back)} data file{'s' if len(back) != 1 else ''}"
        if lost:
            text += (f"; the labels of {len(lost)} file{'s' if len(lost) != 1 else ''} couldn't be taken back (they weren't "
                     f"written into the file yet): {', '.join(lost[:10])}{' …' if len(lost) > 10 else ''}")
        notes.append(text + ". A backup or a sync tool's earlier copy of the label file (.lbd-library.json) has them.")
    return notes


def _with_copies(ix: "LibraryIndex", doc: Dict[str, Any], copies: List[Path], notes: List[str]) -> Dict[str, Any]:
    """A folder's labels with a sync tool's conflict copies merged in, for showing (F-507): the other
    computer's edits show at once. Nothing is written: the next label change in that folder writes
    the merge and moves the copies to the Recycle Bin (labels.update). A copy that can't be read is
    said once."""
    for c in copies:
        try:
            doc = labels.merge_docs(doc, json.loads(c.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError, AttributeError) as e:
            told = (str(c), labels._version(c))
            if told not in ix.told_copies:
                ix.told_copies.add(told)
                notes.append(f"{c.name} looks like a copy of the labels made by a sync tool but can't be read "
                             f"({e}); its labels aren't shown. Open it to see what it holds, or remove it.")
    return doc


def _take_from_files(ix: "LibraryIndex", rows, shown, held, notes: List[str], unreadable=frozenset()) -> bool:
    """Labels in data files that are newer than the label files' (a script's, or another viewer's
    whose label file this one hasn't seen) go into the file's folder's label file, label by label
    (labels.file_changes). Files being written are left until they are finished. A folder that
    can't be written, or whose label file can't be read now (`unreadable`: looking never sets it aside), shows them
    only. Returns whether a label file was written."""
    takes: Dict[str, List[Tuple[Dict[str, Any], Dict[str, Any]]]] = {}
    for r in rows:
        fl = held.get(r["path"])
        if not fl or r["name"].lower().endswith(".writing"):
            continue
        if labels.file_changes(shown.get(r["path"]), fl):
            takes.setdefault(str(Path(r["path"]).parent), []).append((r, fl))
    wrote = False
    for folder, items in takes.items():
        def change(doc, items=items):
            for r, fl in items:
                e = labels.find(doc, r["id"], r["name"])
                if e is None:
                    e = labels.new_entry(r["id"], r["name"], r["created"])
                    doc["files"].append(e)
                labels.take_from_file(e, fl)
        try:
            if folder in unreadable:
                raise labels.LabelsError("not read now")
            notes += labels.update(Path(folder), change, ix.trash)
            wrote = True
        except labels.LabelsError:                          # e.g. a read-only folder: shown, not kept
            for r, fl in items:
                e = json.loads(json.dumps(shown.get(r["path"]) or labels.new_entry(r["id"], r["name"], r["created"])))
                labels.take_from_file(e, fl)
                shown[r["path"]] = e
    return wrote


def _label_state(rows, shown, held) -> Dict[str, Dict[str, Any]]:
    """For each file with labels anywhere: the labels shown, when and on which computer they were
    last changed, and what its data file holds (label_writer.py works out what to write)."""
    out: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        e, fl = shown.get(r["path"]), held.get(r["path"])
        if e is None and fl is None:
            continue
        when, by = labels.last_change(e) if e else ("", "")
        out[r["path"]] = {"want": {k: e.get(k) for k in LABEL_KEYS} if e else None, "written": when, "by": by,
                          "file": fl, "version": r["version"]}
    return out


def _brief(e: Dict[str, Any]) -> Dict[str, Any]:
    return {k: e.get(k) for k in ("id", "name", "created", *LABEL_KEYS)}


def _move(frm: str, e: Dict[str, Any], row: Dict[str, Any], ix: "LibraryIndex") -> List[str]:
    """An entry follows its file to its new name or folder (both sidecars updated): written in the new
    folder first, then taken out of the old one, so a refused write never leaves it in neither."""
    to = str(Path(row["path"]).parent)
    moved = dict(e, name=row["name"], id=row["id"] or e.get("id"))

    def put(d):
        old = labels.find(d, moved.get("id"), moved["name"]) or (next((x for x in d["files"] if _same_entry(x, e)), None))
        if old is not None:
            d["files"].remove(old)
            merged = labels.merge(old, moved)
            merged["name"], merged["id"] = moved["name"], moved.get("id")   # where the file is now
            d["files"].append(merged)
        else:
            d["files"].append(moved)
    notes = labels.update(Path(to), put, ix.trash)
    if to != frm:
        notes += labels.update(Path(frm), lambda d: d.__setitem__("files", [x for x in d["files"] if x is not e and
                                                                            not _same_entry(x, e)]), ix.trash)
    return notes


def _own_entry(doc: Dict[str, Any], r: Dict[str, Any], names: List[str]) -> Optional[Dict[str, Any]]:
    """The entry a file in conflict reads in its folder's label file (`names`: the files there with
    its id): its own (id and name), else one with its id named for none of them (shared before,
    e.g. by a file renamed since); never the entry of another of those files (F-1602)."""
    own = labels.find(doc, r["id"], r["name"], exact=True)
    if own is not None:
        return own
    return next((e for e in doc.get("files", []) if e.get("id") == r["id"] and e.get("name") not in names), None)


def _same_entry(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    return (a.get("id") or None, a.get("name")) == (b.get("id") or None, b.get("name"))


def _store(ix: "LibraryIndex", rows, shown, accepted) -> None:
    """The labels shown for each file into the index (and accepted conflicts cleared)."""
    out = []
    for r in rows:
        e = shown.get(r["path"]) or {}
        users, tags = e.get("users") or [], e.get("tags") or []
        text = " ".join([e.get("project") or "", *users, *tags, e.get("comment") or ""]).lower()
        out.append((1 if e.get("star") else 0, e.get("project"), _joined(users), _joined(tags),
                    e.get("comment") or "", text, r["path"]))
    with ix._lock:
        db = ix._connect()
        db.execute("BEGIN")
        db.executemany("UPDATE files SET star = ?, project = ?, users = ?, tags = ?, comment = ?, label_text = ? "
                       "WHERE path = ?", out)
        for ident, versions in accepted.items():           # "they are the same measurement"
            members = [r for r in rows if r["id"] == ident]
            if members and all(r["version"] in versions for r in members):
                db.execute("UPDATE files SET conflict = 0 WHERE id = ?", (ident,))
        db.execute("COMMIT")


def _joined(items: List[str]) -> str:
    """Labels stored for matching: one per line, with a line break on both ends."""
    return "\n" + "\n".join(items) + "\n" if items else ""


# ---- edits ------------------------------------------------------------------------------------

def _row(ix: "LibraryIndex", path: str) -> Dict[str, Any]:
    p = str(Path(path).resolve())
    with ix._lock:
        r = ix._connect().execute("SELECT path, name, id, created, conflict, version FROM files WHERE path = ?",
                                  (p,)).fetchone()
    if r is None:
        raise labels.LabelsError(f"{Path(path).name} isn't in the Library's list (yet); wait a moment and try again")
    return dict(zip(("path", "name", "id", "created", "conflict", "version"), r))


def set_labels(ix: "LibraryIndex", paths: List[str], changes: Dict[str, Any]) -> List[str]:
    """Change the labels of these files (and of their identical copies in the open folders)."""
    labels.apply(labels.new_entry(None, "", None), changes)   # a mistyped label stops here, before any write
    notes: List[str] = []
    refused: List[str] = []
    targets: Dict[str, List[Dict[str, Any]]] = {}
    for path in paths:
        r = _row(ix, path)
        group = [r]
        if r["id"] and not r["conflict"]:
            with ix._lock:
                group += [dict(zip(("path", "name", "id", "created", "conflict", "version"), x)) for x in
                          ix._connect().execute("SELECT path, name, id, created, conflict, version FROM files "
                                                "WHERE id = ? AND path != ?", (r["id"], r["path"]))]
        for g in group:
            targets.setdefault(str(Path(g["path"]).parent), []).append(g)
    for folder, rows in targets.items():
        def change(doc, rows=rows, folder=folder):
            for r in rows:
                e = _entry_to_change(ix, doc, folder, r)
                earlier.labels_replaced(r["path"], r["id"], e)
                labels.apply(e, changes)
        try:
            notes += labels.update(Path(folder), change, ix.trash)
        except labels.LabelsError as err:
            refused.append(str(err))
    notes += apply(ix)
    ix.generation += 1
    _refuse(refused, len(targets), notes)
    return notes


def put_back(ix: "LibraryIndex", path: str, want: Dict[str, Any]) -> List[str]:
    """Give a file the labels it had (an earlier version, earlier.py): exactly those."""
    r = _row(ix, path)
    now = next(iter(ix.list(paths=[r["path"]], limit=1)["rows"]), {})
    return set_labels(ix, [path], {
        "star": bool(want.get("star")), "project": want.get("project"), "comment": want.get("comment") or "",
        **{f"add_{k}": want.get(k) or [] for k in labels.LISTS},
        **{f"remove_{k}": [x for x in now.get(k) or [] if x not in (want.get(k) or [])] for k in labels.LISTS}})


def _entry_to_change(ix: "LibraryIndex", doc: Dict[str, Any], folder: str, r: Dict[str, Any]) -> Dict[str, Any]:
    """The entry of the label file `doc` that a change of file `r`'s labels goes into (made if
    there is none). A file whose copies in the same folder differ (F-1602) gets an entry of its
    own (id and name), starting from what it showed; the other copies there that read the shared
    entry get one too first, so a change of one never shows on another before the user chooses."""
    if not (r["id"] and r["conflict"]):
        e = labels.find(doc, r["id"], r["name"])
        if e is None:
            e = labels.new_entry(r["id"], r["name"], r["created"])
            doc["files"].append(e)
        return e
    with ix._lock:
        others = [p for (p,) in ix._connect().execute("SELECT path FROM files WHERE id = ? AND path != ?",
                                                      (r["id"], r["path"]))]
    copies = [Path(p).name for p in others if str(Path(p).parent) == folder]   # its copies in this folder
    names = [r["name"], *copies]
    # each of them (this file first) without an entry of its own gets a copy of what it reads now
    for name in names:
        if labels.find(doc, r["id"], name, exact=True) is None:
            shown = _own_entry(doc, {"id": r["id"], "name": name}, names)
            if name != r["name"] and shown is None:
                continue                                    # nothing to keep: it shows no labels
            own = json.loads(json.dumps(shown)) if shown is not None else labels.new_entry(r["id"], name, r["created"])
            own["name"] = name
            doc["files"].append(own)
    e = labels.find(doc, r["id"], r["name"], exact=True)
    assert e is not None
    return e


def _refuse(refused: List[str], folders: int, notes: List[str]) -> None:
    """A change refused in some folder (busy, read-only) is an error, not a note: the page shows
    that it was not made, and why. What was saved in the other folders stays saved."""
    if not refused:
        return
    saved = ["The labels in the other folders were changed."] if len(refused) < folders else []
    raise labels.LabelsError(" ".join(refused + saved + notes))


def _write_id(ix: "LibraryIndex", path: str, version: str, new: str, parent: Optional[str]) -> None:
    """Write an id into an existing data file — only after the user asked, as Settings says
    (in place, or copy and swap); refused when the file changed since it was shown or another
    program has it open."""
    def change(f: h5py.File) -> None:
        f.attrs["id"] = new
        if parent:
            f.attrs["parent_id"] = parent
    try:
        files.edit_data_file(Path(path), change, ix.edit_method(), expect=version)
    except files.DataEditError as e:
        raise labels.LabelsError(str(e)) from None


def new_measurement(ix: "LibraryIndex", path: str) -> List[str]:
    """Make this file a separate measurement: a new id written into it (the old one as its
    parent_id); its labels are kept and no longer follow the other copies."""
    from lbd.io import new_uuid7

    r = _row(ix, path)
    new = new_uuid7()
    _write_id(ix, r["path"], r["version"], new, r["id"])
    folder = Path(r["path"]).parent
    with ix._lock:                                          # another copy in this folder shares its entry
        shared = ix._connect().execute("SELECT COUNT(*) FROM files WHERE id = ? AND path != ? AND path LIKE ?",
                                       (r["id"], r["path"], str(folder) + os.sep + "%")).fetchone()[0]

    def change(doc):
        e = labels.find(doc, r["id"], r["name"])
        if e is not None and r["id"]:
            mine = dict(json.loads(json.dumps(e)), id=new, name=r["name"], accepted=[])
            if not shared:
                doc["files"].remove(e)
            doc["files"].append(mine)
    notes = labels.update(folder, change, ix.trash)
    ix.refresh(r["path"])
    return notes + apply(ix)


def same_measurement(ix: "LibraryIndex", path: str) -> List[str]:
    """The user says the files sharing this id are the same measurement though they differ:
    remembered (with their current versions) in their sidecars; their labels follow each other
    again. A later change to one of them brings the question back."""
    r = _row(ix, path)
    with ix._lock:
        members = ix._connect().execute("SELECT path, name, version FROM files WHERE id = ?", (r["id"],)).fetchall()
    versions = [v for _, _, v in members]
    notes: List[str] = []
    for folder in {str(Path(p).parent) for p, _, _ in members}:
        def change(doc, folder=folder):
            names = [n for p, n, _ in members if str(Path(p).parent) == folder]
            e = labels.find(doc, r["id"], names[0])
            if e is None:
                e = labels.new_entry(r["id"], names[0], r["created"])
                doc["files"].append(e)
            e["accepted"] = versions
        notes += labels.update(Path(folder), change, ix.trash)
    ix.compare_same_ids()
    return notes + apply(ix)


def duplicate(ix: "LibraryIndex", path: str, with_labels: bool = True) -> Tuple[str, List[str]]:
    """Copy a file as a new measurement next to it ("name (copy).lbd", never replacing a file):
    the copy gets a new id (the original's as parent_id); the original is not touched."""
    from lbd.io import new_uuid7

    r = _row(ix, path)
    src = Path(r["path"])
    k = 1
    while True:
        target = src.with_name(f"{src.stem} (copy{'' if k == 1 else f' {k}'}){src.suffix}")
        try:
            with open(target, "xb") as out, open(src, "rb") as inp:      # exclusive: never replaces
                shutil.copyfileobj(inp, out)
            break
        except FileExistsError:
            k += 1
    new = new_uuid7()

    def give_its_id() -> None:
        with h5py.File(target, "r+") as f:
            f.attrs["id"] = new
            if r["id"]:
                f.attrs["parent_id"] = r["id"]

    # the Library may be reading the new copy already (it saw it appear): wait for that read (Linux, macOS)
    files._while_in_use(give_its_id)
    _durable.force(target)                   # the copy on the disk, and its name in the folder (plan 24)
    _durable.force_folder(target.parent)
    notes: List[str] = []
    if with_labels:
        def change(doc):
            e = labels.find(doc, r["id"], r["name"])
            if e is not None:
                doc["files"].append(dict(json.loads(json.dumps(e)), id=new, name=target.name, accepted=[]))
        notes += labels.update(src.parent, change, ix.trash)
    ix.refresh(str(target))
    return str(target), notes + apply(ix)


def give_ids(ix: "LibraryIndex", paths: List[str]) -> List[str]:
    """Write an id into files that have none (asked by the user); their labels follow."""
    from lbd.io import new_uuid7

    notes: List[str] = []
    for path in paths:
        r = _row(ix, path)
        if r["id"]:
            continue
        new = new_uuid7()
        _write_id(ix, r["path"], r["version"], new, None)
        def change(doc, r=r, new=new):
            e = labels.find(doc, None, r["name"])
            if e is not None:
                e["id"] = new
        notes += labels.update(Path(r["path"]).parent, change, ix.trash)
        ix.refresh(r["path"])
    return notes + apply(ix)


def renamed(ix: "LibraryIndex", old: str, new: str) -> List[str]:
    """A file renamed by LBD: its entry follows (same folder)."""
    old_p, new_p = Path(old), Path(new)
    def change(doc):
        for e in doc["files"]:
            if e.get("name") == old_p.name:
                e["name"] = new_p.name
    if (old_p.parent / labels.SIDECAR).exists():
        return labels.update(old_p.parent, change, ix.trash)
    return []


def trashed(ix: "LibraryIndex", path: str, ident: Optional[str]) -> List[str]:
    """A file moved to the Recycle Bin by LBD: its entry in its folder goes too. An entry it shares with a copy in the
    same folder (the same id) stays, for the copy."""
    p = Path(path)
    if not (p.parent / labels.SIDECAR).exists():
        return []
    others = [r["name"] for r in _rows(ix) if ident and r["id"] == ident and Path(r["path"]).parent == p.parent
              and r["name"] != p.name and Path(r["path"]).exists()]

    def change(doc: Dict[str, Any]) -> None:
        mine = [e for e in doc["files"] if (ident and e.get("id") == ident) or (not e.get("id") and e.get("name") == p.name)]
        if others:                                           # (copies that differ have an entry each)
            shared = not any(e.get("name") in others for e in mine)
            mine = [e for e in mine if e.get("name") == p.name]
            if shared:
                for e in mine:
                    e["name"] = others[0]
                return
        doc["files"] = [e for e in doc["files"] if not any(e is m for m in mine)]
    return labels.update(p.parent, change, ix.trash)


def resolve_missing(ix: "LibraryIndex", entry: Dict[str, Any], path: Optional[str]) -> List[str]:
    """A missing entry pointed to a file (it moves there), or discarded (path None)."""
    frm = entry["folder"]
    def gone(doc):
        doc["files"] = [e for e in doc["files"] if not ((entry.get("id") and e.get("id") == entry["id"]) or
                                                        (not entry.get("id") and e.get("name") == entry.get("name")))]
    notes: List[str] = []
    if path is None:
        notes += labels.update(Path(frm), gone, ix.trash)
        return notes + apply(ix)
    r = _row(ix, path)
    with open(Path(frm) / labels.SIDECAR, encoding="utf-8") as f:
        doc = json.load(f)
    e = next((x for x in doc["files"] if (entry.get("id") and x.get("id") == entry["id"]) or
              (not entry.get("id") and x.get("name") == entry.get("name"))), None)
    if e is None:
        raise labels.LabelsError("those labels are gone already (changed elsewhere); nothing was done")
    notes += _move(frm, e, r, ix)
    return notes + apply(ix)


def discard_missing(ix: "LibraryIndex", dry: bool = False) -> Dict[str, Any]:
    """Discard all (plan 29 item 4 row 13): every missing file's labels are taken out of its
    folder's label file, one write per folder; the data files keep the labels written into them.
    Only folders that can be read now: while an open folder can't be reached, a missing file may
    be in it, so its entries are left (`left`). `dry`: only count. Returns {folders: [{folder,
    count}], discarded, left, notes}."""
    away = getattr(ix, "unreachable", [])
    by_folder: Dict[str, List[Dict[str, Any]]] = {}
    for m in ix.missing:
        by_folder.setdefault(m["folder"], []).append(m)
    folders = [{"folder": f, "count": len(ms)} for f, ms in sorted(by_folder.items())]
    out: Dict[str, Any] = {"folders": folders, "discarded": 0, "left": [f for f in away], "notes": []}
    if dry:
        out["discarded"] = sum(f["count"] for f in folders)
        return out
    refused: List[str] = []
    for folder, ms in by_folder.items():
        if not os.path.isdir(folder) or any(_inside(folder, a) for a in away):
            continue
        def gone(doc, ms=ms):
            doc["files"] = [e for e in doc["files"] if not any(
                (m.get("id") and e.get("id") == m["id"]) or (not m.get("id") and e.get("name") == m.get("name")) for m in ms)]
        try:
            out["notes"] += labels.update(Path(folder), gone, ix.trash)
            out["discarded"] += len(ms)
        except labels.LabelsError as err:
            refused.append(str(err))
    out["notes"] += apply(ix)
    ix.generation += 1
    _refuse(refused, len(by_folder), out["notes"])
    return out


# ---- managing labels: create, rename or move, remove (everywhere) -------------------------------

def _sidecar_folders(ix: "LibraryIndex") -> List[str]:
    """The label files a label's rename or removal changes: those in the open folders (never a
    removed folder's: added back, it shows the labels it had)."""
    with ix._lock:
        known = [f for (f,) in ix._connect().execute("SELECT folder FROM sidecars")]
    return sorted(set(_in_open_folders(known, ix.roots())) | {str(Path(root).resolve()) for root in ix.roots()})


def _each(ix: "LibraryIndex", change, dry: bool) -> Tuple[int, List[str], List[str], int]:
    """Run `change(doc) -> entries changed` on every folder's labels (dry: only count). Returns the
    number of entries changed, notes, the folders' refusals (see _refuse) and the folders tried."""
    count, notes, refused, folders = 0, [], [], 0
    for folder in _sidecar_folders(ix):
        if not (Path(folder) / labels.SIDECAR).exists():
            continue
        folders += 1
        if dry:
            count += change(labels.read(Path(folder), notes))
            continue
        n = [0]

        def run(doc, n=n):
            n[0] = change(doc)
        try:
            notes += labels.update(Path(folder), run, ix.trash)
        except labels.LabelsError as err:
            refused.append(str(err))
        count += n[0]
    return count, notes, refused, folders


def create_label(ix: "LibraryIndex", kind: str, label: str, root: Optional[str] = None) -> List[str]:
    """Keep a label although no file has it yet (a new project before its first measurement), in
    the open folder `root` (the only one when there is one)."""
    roots = [str(Path(r).resolve()) for r in ix.roots()]
    if not roots:
        raise labels.LabelsError("add a folder first: labels are kept in the open folders")
    folder = str(Path(root).resolve()) if root else roots[0]
    if folder not in roots:
        raise labels.LabelsError(f"{root} isn't one of the open folders")
    notes = labels.update(Path(folder), lambda doc: labels.keep(doc, kind, label, True), ix.trash)
    notes += apply(ix)
    ix.generation += 1
    return notes


def rename_label(ix: "LibraryIndex", kind: str, old: str, new: str, dry: bool = False) -> Dict[str, Any]:
    """`old` and every label under it become `new/…` on every file (and where it is kept): a rename
    ("flux" → "flux bias") or a move into another group ("Device 3" → "Qubit B/Device 3")."""
    old, new = labels._clean(old), labels._clean(new)
    if labels._under(new, old) and new != old:
        raise labels.LabelsError(f"'{old}' can't be moved inside itself ('{new}')")

    def change(doc):
        n = sum(1 for e in doc.get("files", []) if labels.relabel(e, kind, old, new))
        for label in [x for x in labels.kept(doc)[kind] if labels._under(x, old)]:
            labels.keep(doc, kind, label, False)
            labels.keep(doc, kind, labels.renamed_label(label, old, new), True)
        return n
    count = _files_with(ix, kind, old)
    if dry:
        return {"files": count, "notes": []}
    _, notes, refused, folders = _each(ix, change, False)
    notes += apply(ix)
    ix.generation += 1
    _refuse(refused, folders, notes)
    return {"files": count, "notes": notes}


def remove_label(ix: "LibraryIndex", kind: str, label: str, dry: bool = False) -> Dict[str, Any]:
    """`label` and every label under it are taken off every file, and no longer kept."""
    label = labels._clean(label)

    def change(doc):
        n = sum(1 for e in doc.get("files", []) if labels.relabel(e, kind, label, None))
        for x in [x for x in labels.kept(doc)[kind] if labels._under(x, label)]:
            labels.keep(doc, kind, x, False)
        return n
    count = _files_with(ix, kind, label)
    if dry:
        return {"files": count, "notes": []}
    _, notes, refused, folders = _each(ix, change, False)
    notes += apply(ix)
    ix.generation += 1
    _refuse(refused, folders, notes)
    return {"files": count, "notes": notes}


def _files_with(ix: "LibraryIndex", kind: str, top: str) -> int:
    """How many files in the Library have `top` or a label under it (identical copies counted, as
    the label trees count them)."""
    if kind == "project":
        return ix.list(project=top, limit=1)["total"]
    return ix.list(**{kind: [top]}, limit=1)["total"]
