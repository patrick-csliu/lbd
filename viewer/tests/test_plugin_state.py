"""Plan 30 step 1c: the plugins' state (state.json): off by default, a changed file turns a plugin
off with the list, crash counts and mutes, a broken file."""

import json
import sys
from pathlib import Path

from lbd.plugins.discovery import in_plugin_folder
from lbd_viewer.plugin_state import StateFile, changed_files, checksums

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "languages" / "python" / "tests"))
from plugins_helpers import DEMO, install_copy  # noqa: E402


def demo_in_folder(folder: Path, version: str = "0.1.0"):
    install_copy(DEMO, folder / "lbd-demo" / version, version=version)
    [found] = [f for f in in_plugin_folder(folder) if f.version == version]
    assert found.usable, found.error
    return found


def test_every_plugin_is_off_by_default(tmp_path):
    state = StateFile(tmp_path / "state.json")
    assert not state.is_on("lbd-demo")
    assert state.entry("lbd-demo") == {"on": False, "source": None, "version": None, "sha256": None, "stat": None,
                                       "changed": None, "crashes": 0, "muted": False}
    assert not (tmp_path / "state.json").exists()            # nothing written by looking


def test_on_is_kept_with_the_checksums_of_the_files(tmp_path):
    found = demo_in_folder(tmp_path / "plugins")
    state = StateFile(tmp_path / "state.json")
    entry = state.turn_on(found)
    assert entry["on"] and entry["source"] == "folder" and entry["version"] == "0.1.0"
    assert "lbd_demo/lbd-plugin.toml" in entry["sha256"]
    again = StateFile(tmp_path / "state.json")
    assert again.is_on("lbd-demo") and again.check_files(found) == []
    stored = json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))
    assert stored["lbd_plugin_state"] == 1 and stored["plugins"]["lbd-demo"]["on"] is True


def test_a_changed_file_turns_it_off_and_lists_it(tmp_path):
    found = demo_in_folder(tmp_path / "plugins")
    state = StateFile(tmp_path / "state.json")
    state.turn_on(found)
    code = Path(found.path_entry) / "lbd_demo"
    (code / "commands.py").write_text("print('changed')\n", encoding="utf-8")
    (code / "extra.py").write_text("", encoding="utf-8")
    (code / "__pycache__").mkdir(exist_ok=True)                    # Python's own cache: never counts
    (code / "__pycache__" / "commands.cpython-311.pyc").write_bytes(b"x")
    assert state.check_files(found) == ["lbd_demo/commands.py (changed)", "lbd_demo/extra.py (added)"]
    entry = StateFile(tmp_path / "state.json").entry("lbd-demo")
    assert entry["on"] is False and entry["changed"] == ["lbd_demo/commands.py (changed)", "lbd_demo/extra.py (added)"]
    # turned on again: the files now are the ones it is on with, and the list is gone
    entry = state.turn_on(found)
    assert entry["changed"] is None and state.check_files(found) == []


def test_python_cache_files_never_turn_it_off(tmp_path):
    found = demo_in_folder(tmp_path / "plugins")
    state = StateFile(tmp_path / "state.json")
    state.turn_on(found)
    (Path(found.path_entry) / "lbd_demo" / "__pycache__").mkdir(exist_ok=True)
    (Path(found.path_entry) / "lbd_demo" / "__pycache__" / "x.pyc").write_bytes(b"x")
    assert state.check_files(found) == [] and state.is_on("lbd-demo")


def test_a_development_plugin_is_never_checked(tmp_path):
    from lbd.plugins.discovery import in_development_folder

    [found] = in_development_folder(DEMO)
    assert checksums(found) is None
    state = StateFile(tmp_path / "state.json")
    state.turn_on(found)
    assert state.check_files(found) == [] and state.is_on("lbd-demo")


def test_changed_files_says_what_happened():
    assert changed_files({"a": "1", "b": "2"}, {"a": "1", "b": "3", "c": "4"}) == ["b (changed)", "c (added)"]
    assert changed_files({"a": "1"}, {}) == ["a (removed)"]


def test_crashes_count_and_mute(tmp_path):
    state = StateFile(tmp_path / "state.json")
    state.record_crash("lbd-crash")
    state.set_muted("lbd-crash", True)
    assert state.record_crash("lbd-crash")["crashes"] == 2       # a muted plugin's crashes still count
    entry = StateFile(tmp_path / "state.json").entry("lbd-crash")
    assert entry["crashes"] == 2 and entry["muted"] is True and entry["on"] is False


def test_a_broken_state_file_turns_every_plugin_off_and_is_kept(tmp_path):
    path = tmp_path / "state.json"
    path.write_text("{not json", encoding="utf-8")
    state = StateFile(path)
    assert state.problem and "every plugin is off" in state.problem and not state.is_on("lbd-demo")
    state.set_muted("lbd-demo", True)                             # the first change keeps the broken file
    assert (tmp_path / "state.broken.json").read_text(encoding="utf-8") == "{not json"
    assert StateFile(path).problem is None


def test_added_folders_are_kept(tmp_path):
    state = StateFile(tmp_path / "state.json")
    state.add_folder("C:/plugins/lbd-hello")
    state.add_folder("C:/plugins/lbd-hello")
    assert StateFile(tmp_path / "state.json").added_folders() == ["C:/plugins/lbd-hello"]
    state.remove_folder("C:/plugins/lbd-hello")
    assert StateFile(tmp_path / "state.json").added_folders() == []


# ---- the host review's findings (plan 30c, p30-1fix) ----------------------------------------------


def test_wrong_typed_entries_are_set_aside_and_said(tmp_path):
    path = tmp_path / "state.json"
    path.write_text(json.dumps({"lbd_plugin_state": 1, "added_folders": [3, "C:/plugins/lbd-hello"], "plugins": {
        "lbd-demo": {"on": "false"},                                   # text, not true or false
        "lbd-crash": {"on": True, "sha256": [1, 2]},                   # not {file: checksum}
        "lbd-fine": {"on": True, "crashes": 2, "muted": False}}}), encoding="utf-8")
    state = StateFile(path)
    assert not state.is_on("lbd-demo") and not state.is_on("lbd-crash") and state.is_on("lbd-fine")
    assert "the entry of lbd-demo ('on' should be true or false, not 'false')" in state.problem
    assert "the entry of lbd-crash ('sha256' should be {file: checksum})" in state.problem
    assert "'added_folders'" in state.problem and state.added_folders() == ["C:/plugins/lbd-hello"]
    assert state.entry("lbd-fine")["crashes"] == 2


def test_a_file_whose_size_and_time_are_unchanged_isnt_read_again(tmp_path, monkeypatch):
    import os

    from lbd_viewer import plugin_state

    found = demo_in_folder(tmp_path / "plugins")
    state = StateFile(tmp_path / "state.json")
    state.turn_on(found)
    hashed = []
    real = plugin_state._sha256
    monkeypatch.setattr(plugin_state, "_sha256", lambda p: hashed.append(p.name) or real(p))
    assert state.check_files(found) == [] and hashed == []
    code = Path(found.path_entry) / "lbd_demo" / "commands.py"
    os.utime(code, ns=(code.stat().st_atime_ns, code.stat().st_mtime_ns + 10**9))      # touched, not changed
    assert state.check_files(found) == [] and hashed == ["commands.py"] and state.is_on("lbd-demo")
    assert state.check_files(found) == [] and hashed == ["commands.py"]                # its new time kept
    code.write_text(code.read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8")
    assert state.check_files(found) == ["lbd_demo/commands.py (changed)"] and not state.is_on("lbd-demo")


def test_an_added_project_folder_is_checked_a_plugin_dev_one_isnt(tmp_path):
    import shutil

    from lbd.plugins.discovery import in_development_folder

    project = tmp_path / "lbd-demo"
    shutil.copytree(DEMO, project, ignore=shutil.ignore_patterns("__pycache__"))
    [found] = in_development_folder(project)
    assert checksums(found) is None                                # --plugin-dev: never checked
    files = checksums(found, project)
    assert "pyproject.toml" in files and any(f.endswith("lbd-plugin.toml") for f in files)
    state = StateFile(tmp_path / "state.json")
    state.turn_on(found, project)
    assert state.check_files(found, project) == []
    (project / "pyproject.toml").write_text((project / "pyproject.toml").read_text(encoding="utf-8") + "\n",
                                            encoding="utf-8")
    assert state.check_files(found, project) == ["pyproject.toml (changed)"] and not state.is_on("lbd-demo")


# ---- the second review's findings (plan 30c, p30-1fix2) -------------------------------------------


def test_a_state_file_with_entries_set_aside_is_kept_before_it_is_written_over(tmp_path):
    path = tmp_path / "state.json"
    original = json.dumps({"lbd_plugin_state": 1, "plugins": {"lbd-demo": {"on": "false", "crashes": 7}}})
    path.write_text(original, encoding="utf-8")
    state = StateFile(path)
    assert "kept as state.broken.json when LBD next saves" in state.problem
    assert not (tmp_path / "state.broken.json").exists()                  # nothing written by reading
    state.record_crash("lbd-other")
    assert (tmp_path / "state.broken.json").read_text(encoding="utf-8") == original
    state.record_crash("lbd-other")                                        # kept once, not again
    assert (tmp_path / "state.broken.json").read_text(encoding="utf-8") == original
    assert json.loads(path.read_text(encoding="utf-8"))["plugins"]["lbd-other"]["crashes"] == 2
