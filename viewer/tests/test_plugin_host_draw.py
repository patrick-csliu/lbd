"""The plugin drawing worker (plugin_draw.py, plan 30 step 1b): a figure whose view names plugins is
drawn in a process that loaded exactly those plugins' drawing hooks; a crash names every plugin
loaded; previews never load plugins; LBD's own drawing workers stay plugin-free."""

import os

import numpy as np
import pytest

import lbd
import lbd.plot as lp
from lbd_viewer import plugin_draw, plugin_host as ph, previews, workers

from plugin_draw_tasks import call_hook, crash, lbd_error, probe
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

