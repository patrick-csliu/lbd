"""Move to Recycle Bin on a network drive asks first (plan 24 decision 11): the page learns that
the file's folder is on a network drive (GET /api/file/network, and each open folder's `network`
in the Library status), so its question can say that the file may be deleted for good."""

from lbd_viewer import library_watch


def test_the_page_can_ask_whether_a_file_is_on_a_network_drive(client, data_dir, monkeypatch):
    asked = []
    monkeypatch.setattr(library_watch, "on_network_drive", lambda path: asked.append(path) or True)
    p = data_dir / "curve.lbd"
    assert client.get("/api/file/network", params={"path": str(p)}).json() == {"network": True}
    assert asked == [str(p.parent)]
    monkeypatch.setattr(library_watch, "on_network_drive", lambda path: False)
    assert client.get("/api/file/network", params={"path": str(p)}).json() == {"network": False}


def test_only_files_in_the_open_folders(client, tmp_path):
    r = client.get("/api/file/network", params={"path": str(tmp_path / "elsewhere" / "x.lbd")})
    assert r.status_code == 403


def test_each_watched_folder_says_whether_it_is_on_a_network_drive(monkeypatch, tmp_path):
    monkeypatch.setattr(library_watch, "on_network_drive", lambda path: True)
    w = library_watch.Watcher(lambda: None, make_observer=lambda: (_ for _ in ()).throw(AssertionError("no observer")))
    w.update([str(tmp_path)])
    [watch] = w.describe()
    assert watch["network"] is True
    monkeypatch.setattr(library_watch, "on_network_drive", lambda path: False)
    w2 = library_watch.Watcher(lambda: None)
    w2.update([str(tmp_path)])
    try:
        assert w2.describe()[0]["network"] is False
    finally:
        w2.update([])


def test_the_viewer_asks_lbd_whether_a_folder_is_on_a_network_share(monkeypatch, tmp_path):
    """One answer for the Writer's warning and the viewer (plan 24 decision 12): lbd._durable."""
    from lbd import _durable

    asked = []
    monkeypatch.setattr(_durable, "on_network_share", lambda path: asked.append(path) or True)
    assert library_watch.on_network_drive(str(tmp_path)) is True
    assert asked == [str(tmp_path)]
