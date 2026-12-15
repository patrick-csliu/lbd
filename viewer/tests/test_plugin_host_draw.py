"""The plugin drawing worker (plugin_draw.py, plan 30 step 1b): a figure whose view names plugins is
drawn in a process that loaded exactly those plugins' drawing hooks; a crash names every plugin
loaded; previews never load plugins; LBD's own drawing workers stay plugin-free."""

import os
import threading
import time

import numpy as np
import pytest

import lbd
import lbd.plot as lp
from lbd_viewer import plugin_draw, plugin_host as ph, previews, workers

from plugin_draw_tasks import call_hook, crash, lbd_error, probe, slow
from plugin_helpers import found, make_plugin

DRAW = """\
def mark(ax, **options):
    ax.axvline(options.get("x", 0.0))


def broken(ax, **options):
    raise ZeroDivisionError("a fault in the plugin's drawing")
"""

ADDITIONS = """
[[contributions.drawing_additions]]
name = "mark"
title = "Mark"
function = "PACKAGE.calls:mark"

[[contributions.drawing_additions]]
name = "broken"
title = "Broken"
function = "PACKAGE.calls:broken"
"""


# ---- fixtures ------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def plugins(tmp_path_factory):
    root = tmp_path_factory.mktemp("drawing")
    a = found(make_plugin(root, "lbd-drawn", DRAW, ADDITIONS, name="Drawn"))
    b = found(make_plugin(root, "lbd-second", "def mark(ax, **options):\n    ax.axhline(0)\n",
                          '\n[[contributions.drawing_additions]]\nname = "mark"\ntitle = "Mark"\nfunction = "PACKAGE.calls:mark"\n',
                          name="Second"))
    return a, b


@pytest.fixture(scope="module")
def draw():
    w = plugin_draw.DrawWorkers(warm=False)
    yield w
    w.close()
    assert w.processes() == []


@pytest.fixture()
def sweep(tmp_path):
    d = lbd.Dataset(title="sweep")
    d.add_axis("x", np.linspace(0, 1, 20), unit="s")
    d.add_value("y", np.linspace(0, 1, 20) ** 2, axes="x", unit="V")
    d.plot = {"kind": "curve", "plugins": {"lbd-drawn": "0.1.0"}}
    d.save(tmp_path / "sweep.lbd")
    return tmp_path / "sweep.lbd"


# ---- tests ---------------------------------------------------------------------------------------

def test_a_view_names_the_plugins_it_needs(sweep):
    assert plugin_draw.needs(lbd.info(sweep).plot) == {"lbd-drawn": "0.1.0"}
    assert plugin_draw.needs({"kind": "curve"}) == {} and plugin_draw.needs(None) == {}


def test_the_drawing_worker_loads_exactly_the_plugins_a_view_names(draw, plugins):
    a, b = plugins
    one = draw.run([a], probe, limit=30).value
    assert one["used"] == ["lbd-drawn"] and one["hooks"] == ["drawing_additions/lbd-drawn:broken",
                                                             "drawing_additions/lbd-drawn:mark"]
    both = draw.run([b, a], probe, limit=30).value
    assert both["used"] == ["lbd-drawn", "lbd-second"] and both["pid"] != one["pid"]   # another set: another process
    assert draw.run([a], probe, limit=30).value["pid"] == one["pid"]
    assert draw.run([a], call_hook, "drawing_additions/lbd-drawn:mark", limit=30).value == "drawn"
    assert os.getpid() not in (one["pid"], both["pid"])
    from lbd.plugins import using

    assert using.used() == {}                       # nothing of a plugin in the viewer's own process


def test_a_figure_whose_view_names_a_plugin_is_drawn_through_it(draw, plugins, sweep):
    a, _ = plugins
    style = lp.default_style()
    r = draw.draw_figure([a], str(sweep), None, style, "svg", True, "test", True, True, {}, limit=60,
                         what="the figure of sweep.lbd")
    picture, info = r.value
    assert picture.startswith(b"<?xml") and info


def test_a_failure_in_a_plugins_hook_names_that_plugin(draw, plugins):
    a, b = plugins
    with pytest.raises(ph.PluginFailure) as e:
        draw.run([a, b], call_hook, "drawing_additions/lbd-drawn:broken", limit=30)
    assert str(e.value).startswith("Drawn 0.1.0 failed while drawing: ZeroDivisionError: a fault in the plugin's drawing.")
    assert e.value.plugin == "lbd-drawn" and e.value.kind == "fault" and "calls.py" in e.value.traceback
    with pytest.raises(lbd.LBDError, match="an LBD error, not a plugin's"):     # LBD's own errors stay LBD's
        draw.run([a], lbd_error, limit=30)


def test_a_crash_names_every_plugin_loaded(plugins):
    a, b = plugins
    questions = ph.CrashQuestions()
    w = plugin_draw.DrawWorkers(warm=False, questions=questions)
    try:
        with pytest.raises(ph.PluginCrashed) as e:
            w.run([a, b], crash, limit=30, what="the figure of sweep.lbd")
        assert "Drawing the figure of sweep.lbd with Drawn 0.1.0, Second 0.1.0 stopped unexpectedly (exit code 7)" in str(e.value)
        assert e.value.plugins == [("lbd-drawn", "Drawn", "0.1.0"), ("lbd-second", "Second", "0.1.0")]
        assert e.value.question is None                 # which one is unknown: not asked
        assert e.value.page()["plugins"] == ["lbd-drawn", "lbd-second"]
        with pytest.raises(ph.PluginCrashed) as e1:
            w.run([a], crash, limit=30)
        assert e1.value.question == questions.pending()[0].id       # one plugin: asked
        assert w.run([a, b], probe, limit=30).value["used"] == ["lbd-drawn", "lbd-second"]   # a new process
        w.end("lbd-second")
        assert w.processes() == [("lbd-drawn",)]
    finally:
        w.close()


def test_idle_drawing_workers_end(plugins):
    now = [0.0]
    w = plugin_draw.DrawWorkers(warm=False, clock=lambda: now[0])
    try:
        w.run([plugins[0]], probe, limit=30)
        now[0] += plugin_draw.IDLE_AFTER - 1
        assert w.end_idle() == 0
        now[0] += 2
        assert w.end_idle() == 1 and w.processes() == []
    finally:
        w.close()


PREVIEW_IN_A_PROCESS = """
import sys
import lbd.plot as lp
from lbd_viewer import previews, workers
picture = previews.draw_automatic(sys.argv[1], lp.default_style())
from lbd.plugins import using
loaded = sorted(m for m in sys.modules if m.split(".")[0] in ("lbd_drawn", "lbd_second")
                or m in ("lbd_viewer.plugin_draw", "lbd_viewer.plugin_host", "lbd_viewer.plugin_worker"))
print(picture[:4] == b"RIFF", loaded, using.used())
"""


def test_previews_and_lbds_own_workers_never_load_plugins(sweep, plugins):
    """A file whose saved view names a plugin is previewed, in a process as LBD's preview and
    drawing workers are, with the plugin importable: nothing of a plugin (nor of LBD's plugin
    host) is loaded, and the preview is drawn without it."""
    import subprocess
    import sys

    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(plugins[0].path_entry), os.environ.get("PYTHONPATH", "")]))
    out = subprocess.run([sys.executable, "-c", PREVIEW_IN_A_PROCESS, str(sweep)], capture_output=True, text=True,
                         timeout=120, env=env)
    assert out.stdout.split() == ["True", "[]", "{}"], out.stdout + out.stderr
    assert "lbd_viewer.plugin_draw" not in previews.__dict__ and "plugin_draw" not in workers.__dict__



# ---- review 30e (#3, #4, #5): a plugin's refusal in its words, its warnings said, each drawing in its log

TALKER = """\
import warnings

from lbd.plugins import PluginError, PluginWarning


def refuse(ax, **options):
    raise PluginError("error bars need two or more traces. Draw the traces as a series.")


def fault(ax, **options):
    raise ValueError("no such trace.")


def talk(ax, **options):
    warnings.warn("the band is drawn from 3 traces only", PluginWarning)
    warnings.warn("a library's note from the plugin's code", RuntimeWarning)
"""


def _additions(*names):
    return "".join(f'\n[[contributions.drawing_additions]]\nname = "{n}"\ntitle = "{n.title()}"\n'
                   f'function = "PACKAGE.calls:{n}"\n' for n in names)


@pytest.fixture(scope="module")
def talker(tmp_path_factory):
    return found(make_plugin(tmp_path_factory.mktemp("talker"), "lbd-talker", TALKER,
                             _additions("refuse", "fault", "talk"), name="Talker"))


@pytest.fixture()
def logged(tmp_path):
    """Drawing workers that write into plugins' logs in `tmp_path`, with call ids 101, 102, …"""
    from lbd_viewer.plugin_log import PluginLogs

    logs, ids = PluginLogs(tmp_path), iter(range(101, 200))
    w = plugin_draw.DrawWorkers(warm=False, logs=lambda: logs, new_call_id=lambda: next(ids))
    yield w, logs, tmp_path
    w.close()
    logs.close()


def _lines(folder, plugin_id):
    from lbd_viewer import plugin_log

    return plugin_log.read(plugin_log.path_of(folder, plugin_id))


def test_a_plugins_own_refusal_while_drawing_is_said_in_its_words(logged, talker):
    """#4: a PluginError is the plugin's message for the user: said as it is (no double period, no
    "a problem in the plugin"), without a traceback; another exception is a fault, one period."""
    w, _, _ = logged
    with pytest.raises(ph.PluginFailure) as e:
        w.run([talker], call_hook, "drawing_additions/lbd-talker:refuse", limit=30)
    assert str(e.value) == "Talker 0.1.0: error bars need two or more traces. Draw the traces as a series."
    assert e.value.kind == "error" and e.value.traceback == ""
    with pytest.raises(ph.PluginFailure) as e:
        w.run([talker], call_hook, "drawing_additions/lbd-talker:fault", limit=30)
    assert str(e.value) == ("Talker 0.1.0 failed while drawing: ValueError: no such trace. It is a problem in the "
                            "plugin, not in LBD or your data.")
    assert e.value.kind == "fault" and "calls.py" in e.value.traceback


def test_a_plugins_warnings_while_drawing_are_said_with_its_name(logged, talker):
    """#3: a PluginWarning, and any warning raised in the plugin's code, comes back as a
    PluginWarning starting with the plugin's name; the viewer says it (plugin_draw.said)."""
    import lbd.plugins

    w, _, _ = logged
    r = w.run([talker], call_hook, "drawing_additions/lbd-talker:talk", limit=30)
    said = [(c, t) for c, t in r.warnings if plugin_draw.said(c)]
    assert (lbd.plugins.PluginWarning, "Talker 0.1.0: the band is drawn from 3 traces only") in said
    assert (lbd.plugins.PluginWarning, "Talker 0.1.0: a library's note from the plugin's code") in said
    assert plugin_draw.said(lbd.LBDWarning) and not plugin_draw.said(UserWarning)


def test_each_drawing_is_a_call_in_the_plugins_log(logged, talker, plugins):
    """#5: a drawing is a call in the log of every plugin loaded for it: asked, warnings, worked (or
    failed, with the traceback, in the log of the plugin whose code failed); the failure carries
    the call id (Show in Output filters to it)."""
    w, _, folder = logged
    w.run([talker], call_hook, "drawing_additions/lbd-talker:talk", limit=30, what="the figure of s.lbd")
    lines = [(x["level"], x["call"], x["text"]) for x in _lines(folder, "lbd-talker")]
    assert lines[0] == ("Info", 101, "asked: drawing the figure of s.lbd")
    assert ("Warning", 101, "warned: Talker 0.1.0: the band is drawn from 3 traces only") in lines
    assert lines[-1][:2] == ("Info", 101) and lines[-1][2].startswith("worked in ")
    a, _ = plugins
    with pytest.raises(ph.PluginFailure) as e:
        w.run([a, talker], call_hook, "drawing_additions/lbd-talker:fault", limit=30, what="the figure of s.lbd")
    assert e.value.call_id == 102 and e.value.page()["call"] == 102
    failed = [x for x in _lines(folder, "lbd-talker") if x["call"] == 102 and x["level"] == "Error"]
    assert len(failed) == 1 and failed[0]["text"].startswith("failed (fault) after ") and "calls.py" in failed[0]["detail"]
    drawn = [x["text"] for x in _lines(folder, "lbd-drawn") if x["call"] == 102]
    assert drawn == ["asked: drawing the figure of s.lbd"]          # loaded with it, but its code didn't fail


def test_a_figure_being_drawn_is_stopped_when_its_plugin_is_turned_off_or_removed(plugins, tmp_path):
    """Review 30e-install #10: ending a plugin ends its busy drawing workers too, at once (not when
    their figure is done), so no process of it is left; the figure says it was stopped by LBD."""
    a, _ = plugins
    w = plugin_draw.DrawWorkers(warm=False)
    failed = []
    began = tmp_path / "began"

    def draw():
        try:
            w.run([a], slow, 60, str(began), limit=120, what="the figure of sweep.lbd")
        except Exception as e:  # noqa: BLE001 - looked at below
            failed.append(e)

    try:
        w.run([a], probe, limit=30)                    # its process started
        thread = threading.Thread(target=draw)
        thread.start()
        deadline = time.monotonic() + 30
        while not began.exists() and time.monotonic() < deadline:   # the figure is being drawn
            time.sleep(0.05)
        assert began.exists()
        started = time.monotonic()
        w.end("lbd-drawn")
        thread.join(30)
        assert not thread.is_alive() and time.monotonic() - started < 20
        assert isinstance(failed[0], ph.PluginStopped) and "was stopped: a plugin of it was turned off" in str(failed[0])
        assert w.processes() == []
    finally:
        w.close()


def test_plugins_whose_folders_hold_different_versions_of_a_package_arent_drawn_together(tmp_path):
    """Review 30e-install #11: one drawing process holds every plugin's folder, so a package two
    of them installed would be imported once, from the first folder."""
    from types import SimpleNamespace

    def plugin(pid, packages):
        folder = tmp_path / pid
        for name, version in packages.items():
            info = folder / f"{name}-{version}.dist-info"
            info.mkdir(parents=True)
            (info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n", encoding="utf-8")
        return SimpleNamespace(id=pid, name=pid.title(), version="0.1.0", path_entry=folder, source="folder",
                               distribution=pid)

    a = plugin("lbd-a", {"lbd-a": "0.1.0", "scipy": "1.10.0", "same": "1.0"})
    b = plugin("lbd-b", {"lbd-b": "0.1.0", "scipy": "1.14.1", "same": "1.0"})
    c = plugin("lbd-c", {"lbd-c": "0.1.0", "other": "2.0"})
    assert plugin_draw.packages_in(a) == {"scipy": "1.10.0", "same": "1.0"}
    with pytest.raises(ph.PluginFailure) as e:
        plugin_draw.DrawWorkers(warm=False).run([a, b], probe, limit=30, what="the figure of a.lbd")
    assert "scipy (Lbd-A has 1.10.0, Lbd-B has 1.14.1)" in str(e.value) and "same" not in str(e.value)
    plugin_draw._refuse_clashes([a, c], "the figure")                 # nothing in common: drawn together
