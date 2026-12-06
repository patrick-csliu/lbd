"""Opening a new Library index from several threads at once (plan 35 §20, P-8).

Under load, two connections ran the same schema update at once: "duplicate column name: live",
then a rebuild that couldn't remove the file the other connection held open (WinError 32). The
update now runs once: one opening per index at a time, and the version is read and the schema made
in one write transaction (BEGIN IMMEDIATE).
"""

import logging
import sqlite3
import threading

from lbd_viewer import library
from lbd_viewer.library import LibraryIndex

THREADS = 8


def _all_at_once(work, n=THREADS):
    """Run `work(k)` in n threads released together; the errors they raised."""
    start = threading.Barrier(n)
    errors = []

    def run(k):
        try:
            start.wait()
            work(k)
        except BaseException as e:  # noqa: BLE001 - every failure is reported by the test
            errors.append(e)

    threads = [threading.Thread(target=run, args=(k,)) for k in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(30)
    return errors


def _no_rebuild(caplog):
    return [r.getMessage() for r in caplog.records if "built again" in r.getMessage()]


def test_one_index_opened_from_several_threads_at_once(tmp_path, caplog):
    """Several browser tabs asking a new index at once (a search's thread opened it without the
    connection's lock): opened once, no rebuild, every thread answered."""
    for attempt in range(5):
        caplog.clear()
        ix = LibraryIndex(tmp_path / f"db{attempt}", lambda: [], lambda: True)
        with caplog.at_level(logging.WARNING, logger="lbd_viewer"):
            errors = _all_at_once(lambda k: ix.versions())
        assert errors == []
        assert _no_rebuild(caplog) == []
        ix.close()


def test_several_indexes_on_one_file_open_at_once(tmp_path, caplog):
    """Two index objects on the same folder (a second viewer's, a test's) opening a new index
    file at once: the schema is made once, no "duplicate column", no rebuild."""
    for attempt in range(5):
        caplog.clear()
        folder = tmp_path / f"db{attempt}"
        indexes = [LibraryIndex(folder, lambda: [], lambda: True) for _ in range(THREADS)]
        with caplog.at_level(logging.WARNING, logger="lbd_viewer"):
            errors = _all_at_once(lambda k: indexes[k].versions())
        assert errors == []
        assert _no_rebuild(caplog) == []
        db = sqlite3.connect(folder / library.LIBRARY_FILE)
        try:
            assert db.execute("PRAGMA user_version").fetchone()[0] == library.SCHEMA_VERSION
            columns = [r[1] for r in db.execute("PRAGMA table_info(files)")]
            assert columns.count("live") == 1 and columns.count("error_kind") == 1
        finally:
            db.close()
        for ix in indexes:
            ix.close()


def test_schema_update_from_another_connection_waits(tmp_path):
    """The schema is made inside a write transaction: a connection holding the write lock (another
    process making it) makes the opening wait, then the index opens as made."""
    folder = tmp_path / "db"
    folder.mkdir()
    other = sqlite3.connect(folder / library.LIBRARY_FILE, isolation_level=None)
    other.execute("PRAGMA journal_mode=WAL")
    other.execute("BEGIN IMMEDIATE")
    ix = LibraryIndex(folder, lambda: [], lambda: True)
    done = threading.Event()
    threading.Thread(target=lambda: (ix.versions(), done.set()), daemon=True).start()
    assert not done.wait(0.5)            # waiting for the other connection's transaction
    other.execute("COMMIT")
    assert done.wait(10)
    other.close()
    ix.close()


def test_an_index_locked_longer_than_the_wait_is_busy_not_damaged(tmp_path, monkeypatch, caplog):
    """Another viewer (another process) holding the index's write lock longer than the opening
    waits: "database is locked" is not damage. The index is kept (never deleted and built again),
    the opening says it is busy and what to do, and opens once the other lets go."""
    folder = tmp_path / "db"
    first = LibraryIndex(folder, lambda: [], lambda: True)
    first.versions()                                          # a made index, as another viewer's
    first.close()
    other = sqlite3.connect(folder / library.LIBRARY_FILE, isolation_level=None)
    other.execute("CREATE TABLE kept (x)")                    # what must survive
    other.execute("BEGIN IMMEDIATE")
    monkeypatch.setattr(library, "OPEN_WAIT", 0.3)
    ix = LibraryIndex(folder, lambda: [], lambda: True)
    with caplog.at_level(logging.WARNING, logger="lbd_viewer"):
        try:
            ix.versions()
        except library.IndexBusy as e:
            assert "in use by another program" in str(e) and "try again" in str(e)
        else:
            raise AssertionError("the opening didn't say the index is busy")
    assert _no_rebuild(caplog) == []
    other.execute("COMMIT")
    assert ix.versions() == {}                                # opens now: the next use tries again
    assert ix._connect().execute("SELECT name FROM sqlite_master WHERE name = 'kept'").fetchone() == ("kept",)
    other.close()
    ix.close()


def test_a_busy_index_is_said_to_the_page(cfg, data_dir, monkeypatch):
    """Over HTTP: 503 with the words (the computer's cause), not an unexpected error."""
    from fastapi.testclient import TestClient

    from lbd_viewer.server import AppState, create_app

    state = AppState(cfg, token="t")
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    client.post("/api/roots", json={"path": str(data_dir)}).raise_for_status()

    def busy(self):
        raise library.IndexBusy("The Library index x is in use by another program; try again in a moment.")

    monkeypatch.setattr(LibraryIndex, "_connect", busy)
    r = client.get("/api/library/list")
    assert r.status_code == 503 and "in use by another program" in r.json()["detail"]
    state.close()
