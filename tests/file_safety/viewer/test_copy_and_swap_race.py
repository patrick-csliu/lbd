"""Copy and swap against another program's in-place change (plan 24 decision 7, spec §7.1).

LBD Viewer copies the file, changes the copy, and renames it over the original. If a script
changes the original meanwhile, a plain rename would drop the script's change. The edit checks,
just before the rename, that the original is still the version it copied; if not, it makes the
edit once more on the new version, so both changes end in the file.
"""

import subprocess
import sys
import textwrap

import lbd
import numpy as np
import pytest

from lbd_viewer import files


def a_file(folder):
    d = lbd.Dataset("race")
    d.add_axis("t", np.arange(300_000.0))
    d.add_value("v", np.zeros(300_000), axes="t")
    return d.save(folder / "race.lbd")


def script_sets_labels(path, tag):
    """Another program: a child Python process that changes the file's labels in place."""
    code = textwrap.dedent(f"""
        import lbd
        lbd.set_labels({str(path)!r}, tags=[{tag!r}])
    """)
    subprocess.run([sys.executable, "-c", code], check=True, timeout=120)


def test_a_scripts_in_place_change_during_copy_and_swap_is_kept(tmp_path):
    p = a_file(tmp_path)
    ran = []

    def progress(done):                       # the copy is being made: the script changes the original now
        if not ran:
            ran.append(done)
            script_sets_labels(p, "from-script")

    files.edit_data_file(p, lambda f: f.attrs.__setitem__("title", "from-viewer"), "copy_and_swap",
                         progress=progress)
    assert ran
    info = lbd.info(p)
    assert info.title == "from-viewer"                       # the viewer's change
    assert "from-script" in info.labels.tags                 # and the script's
    assert [q.name for q in tmp_path.iterdir()] == ["race.lbd"]


def test_a_file_changed_again_during_the_second_try_is_refused_with_the_words(tmp_path):
    p = a_file(tmp_path)
    tries = []

    def progress(done):                       # every copy meets a new change of the original
        if done == 1.0:
            tries.append(done)
            script_sets_labels(p, f"script-{len(tries)}")

    with pytest.raises(files.DataEditError, match="was changed by another program while this was saved; "
                                                  "nothing was written. Try again."):
        files.edit_data_file(p, lambda f: f.attrs.__setitem__("title", "from-viewer"), "copy_and_swap",
                             progress=progress)
    assert len(tries) == 2                                    # tried once more, then refused
    info = lbd.info(p)
    assert info.title == "race"                               # nothing of the viewer's edit written
    assert {"script-1", "script-2"} <= set(info.labels.tags)  # the script's changes are all there
    assert [q.name for q in tmp_path.iterdir()] == ["race.lbd"]
