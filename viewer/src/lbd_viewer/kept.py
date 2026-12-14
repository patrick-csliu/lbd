"""What LBD keeps on this computer so that nothing made by hand is lost (plan 39): results of a plugin's analysis that aren't
saved in their data file yet (fits), and the earlier versions of what LBD Viewer replaced or removed in a data file (a saved
view, a plugin's results, metadata, labels). Never measured data: LBD Viewer doesn't change that.

- One SQLite file, `kept.sqlite`, in LBD's local data folder (`catalog.catalog_dir`), beside the catalog and apart from it: an
  older LBD used in between doesn't know it and leaves it alone.
- Results are found by the file's path, and belong to the data they were made from (`data_sha`, lbd.io.data_checksum):
  `analysis_tab.Store` looks at that before it shows them. They go when they are saved, replaced, removed or not used
  for `KEEP_DAYS`.
- Earlier versions are found by the file's id, or by its path (a file without one); the newest `VERSIONS_PER_FILE` of a file, not
  older than `KEEP_DAYS`, and at most `VERSIONS_BYTES` in all.
- It is for convenience: a database that can't be opened or written never stops what the user is doing; `problem` says it, once.
"""

from __future__ import annotations

import os
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from .catalog import _Newer

SCHEMA_VERSION = 1
KEEP_DAYS = 90
VERSIONS_PER_FILE = 20
VERSIONS_BYTES = 200 * 2**20


def key_of(path: Any) -> str:
    return os.path.normcase(str(Path(path).resolve()))


class Kept:
    def __init__(self, directory: Path) -> None:
        self.path = Path(directory) / "kept.sqlite"
        self.problem: Optional[str] = None
        self._lock = threading.Lock()
        self._db: Optional[sqlite3.Connection] = None

    def _run(self, action: Callable[[sqlite3.Connection], Any], otherwise: Any = None) -> Any:
        """`action(db)` in one transaction; `otherwise` when the database can't be used (said in `problem`)."""
        with self._lock:
            try:
                if self._db is None:
                    self._db = self._open()
                self._db.execute("BEGIN IMMEDIATE")
                try:
                    out = action(self._db)
                    self._db.execute("COMMIT")
                    return out
                except BaseException:
                    self._db.execute("ROLLBACK")
                    raise
            except (sqlite3.Error, OSError, _Newer) as e:
                if self.problem is None:
                    self.problem = (f"What LBD keeps on this computer for later ({self.path}) can't be used now ({e}): fits that aren't "
                                    "saved in their file go when LBD Viewer stops, and earlier versions aren't kept.")
                return otherwise

    def _open(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None, timeout=5.0)
        try:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > SCHEMA_VERSION:
                raise _Newer(f"it was made by a newer LBD, schema {version}")
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("""CREATE TABLE IF NOT EXISTS results (
                              file TEXT NOT NULL, what TEXT NOT NULL, label TEXT NOT NULL, kept REAL NOT NULL, body BLOB NOT NULL,
                              PRIMARY KEY (file, what))""")
            db.execute("""CREATE TABLE IF NOT EXISTS versions (
                              number INTEGER PRIMARY KEY AUTOINCREMENT, file TEXT NOT NULL, path TEXT NOT NULL, kind TEXT NOT NULL,
                              name TEXT NOT NULL, text TEXT NOT NULL, done TEXT NOT NULL, kept REAL NOT NULL, body BLOB NOT NULL)""")
            db.execute("CREATE INDEX IF NOT EXISTS versions_file ON versions (file)")
            db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            old = time.time() - KEEP_DAYS * 86400
            db.execute("DELETE FROM results WHERE kept < ?", (old,))
            db.execute("DELETE FROM versions WHERE kept < ?", (old,))
        except BaseException:
            db.close()
            raise
        return db

    def close(self) -> None:
        with self._lock:
            if self._db is not None:
                self._db.close()
                self._db = None

    # -- results that aren't in their file

    def results(self, path: Any) -> List[bytes]:
        """The results kept for a file. Asked for is used: they stay `KEEP_DAYS` from now."""
        def look(db: sqlite3.Connection) -> List[bytes]:
            out = [b for (b,) in db.execute("SELECT body FROM results WHERE file = ? ORDER BY kept", (key_of(path),))]
            if out:
                db.execute("UPDATE results SET kept = ? WHERE file = ?", (time.time(), key_of(path)))
            return out
        return self._run(look, [])

    def put_result(self, path: Any, what: str, label: str, body: bytes) -> None:
        self._run(lambda db: db.execute("INSERT OR REPLACE INTO results (file, what, label, kept, body) VALUES (?, ?, ?, ?, ?)",
                                        (key_of(path), what, label, time.time(), body)))

    def drop_result(self, path: Any, what: str) -> None:
        self._run(lambda db: db.execute("DELETE FROM results WHERE file = ? AND what = ?", (key_of(path), what)))

    # -- earlier versions

    def put_versions(self, path: Any, ident: Optional[str], done: str, parts: List[Tuple[str, str, str, bytes]]) -> None:
        """What a change of a file replaced: `parts` = (kind, name, in words, the bytes); `done`: the change, in words."""
        if not parts:
            return
        file = ident or key_of(path)

        def put(db: sqlite3.Connection) -> None:
            now = time.time()
            db.executemany("INSERT INTO versions (file, path, kind, name, text, done, kept, body) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                           [(file, str(path), kind, name, text, done, now, body) for kind, name, text, body in parts])
            db.execute("DELETE FROM versions WHERE file = ? AND number NOT IN "
                       "(SELECT number FROM versions WHERE file = ? ORDER BY number DESC LIMIT ?)", (file, file, VERSIONS_PER_FILE))
            size = db.execute("SELECT COALESCE(SUM(LENGTH(body)), 0) FROM versions").fetchone()[0]
            while size > VERSIONS_BYTES:
                number, k = db.execute("SELECT number, LENGTH(body) FROM versions ORDER BY number LIMIT 1").fetchone()
                db.execute("DELETE FROM versions WHERE number = ?", (number,))
                size -= k
        self._run(put)

    def versions(self, path: Any, ident: Optional[str]) -> List[Dict[str, Any]]:
        """A file's earlier versions, the newest first, without their bytes."""
        rows = self._run(lambda db: db.execute(
            "SELECT number, kind, name, text, done, kept FROM versions WHERE file IN (?, ?) ORDER BY number DESC",
            (ident or "", key_of(path))).fetchall(), [])
        return [dict(zip(("number", "kind", "name", "text", "done", "kept"), r)) for r in rows]

    def version(self, path: Any, ident: Optional[str], number: int) -> Optional[Dict[str, Any]]:
        row = self._run(lambda db: db.execute("SELECT kind, name, text, kept, body FROM versions WHERE number = ? AND file IN (?, ?)",
                                              (number, ident or "", key_of(path))).fetchone())
        return None if row is None else dict(zip(("kind", "name", "text", "kept", "body"), row))

    # -- a file renamed or moved by LBD

    def renamed(self, old: Any, new: Any) -> None:
        a, b = key_of(old), key_of(new)

        def move(db: sqlite3.Connection) -> None:
            db.execute("DELETE FROM results WHERE file = ? AND what IN (SELECT what FROM results WHERE file = ?)", (b, a))
            db.execute("UPDATE results SET file = ? WHERE file = ?", (b, a))
            db.execute("UPDATE versions SET file = ? WHERE file = ?", (b, a))
            db.execute("UPDATE versions SET path = ? WHERE path = ?", (str(new), str(old)))
        if a != b:
            self._run(move)
