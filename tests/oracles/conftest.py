"""Shared ground of the fast oracles (layer 1 of the check-2 oracles, docs/developers/testing.md).

- `files`: the fixture set (`fixtures.py`), written once per test session into a folder that is
  only read; {id: path}.
- `viewer`: one viewer for the whole session, in this process (FastAPI's TestClient), with the
  fixture folder and a scratch folder as its data folders. Its settings are its own (never the
  user's), it never goes online, and previews are drawn in threads.
- `scratch`: a fresh folder inside the viewer's data folders, for an oracle that changes a file
  (it works on a copy there).

The root conftest.py already points LBD_CONFIG_DIR and LBD_RUNTIME_DIR at temporary folders.
"""

from __future__ import annotations

import itertools
import sys
from pathlib import Path
from typing import Dict

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import fixtures  # noqa: E402


@pytest.fixture(scope="session")
def files(tmp_path_factory) -> Dict[str, Path]:
    return fixtures.write_all(tmp_path_factory.mktemp("oracle-files"))


@pytest.fixture(scope="session")
def scratch_root(tmp_path_factory) -> Path:
    return tmp_path_factory.mktemp("oracle-scratch")


@pytest.fixture(scope="session")
def viewer(files, scratch_root, tmp_path_factory):
    from fastapi.testclient import TestClient

    from lbd_viewer import updates
    from lbd_viewer.config import Config
    from lbd_viewer.server import AppState, create_app

    def offline(timeout=updates.TIMEOUT):
        raise updates.CheckError("no connection to GitHub (the tests don't ask it)")

    real = updates.ask_github
    updates.ask_github = offline                       # no test asks GitHub for a new version
    cfg = Config(tmp_path_factory.mktemp("oracle-config"))
    cfg.set_first_start_done(True)
    cfg.set_check_updates(False)
    state = AppState(cfg, token="oracles")
    state.preview_processes = False                    # previews drawn in threads: quicker in tests
    # a server error comes back as the 500 a page would get (an oracle looks for them)
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000", raise_server_exceptions=False)
    client.headers["X-LBD-Token"] = "oracles"
    for root in (next(iter(files.values())).parent, scratch_root):
        client.post("/api/roots", json={"path": str(root)}).raise_for_status()
    yield client
    state.close()
    updates.ask_github = real


def pytest_collection_modifyitems(config, items):
    """The oracles run the viewer as a user meets it, where an LBD warning is a note in the
    answer (the server collects it), not an exception. pytest's rule elsewhere ("an unexpected
    LBDWarning fails the test") would turn every note of these files into a server error, since
    warning filters are shared by the server's threads. So here LBD warnings are ignored as
    exceptions, and the oracles about notes (test_messages.py) read them from the answers or record
    them themselves."""
    here = Path(__file__).resolve().parent
    for item in items:
        if here in Path(str(item.fspath)).resolve().parents:
            item.add_marker(pytest.mark.filterwarnings("ignore::lbd.LBDWarning"))


_numbers = itertools.count()


@pytest.fixture
def scratch(scratch_root) -> Path:
    folder = scratch_root / f"case-{next(_numbers)}"
    folder.mkdir()
    return folder
