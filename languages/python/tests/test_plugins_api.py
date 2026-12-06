"""lbd.plugins' public API: the names a plugin imports; importing them loads no plugin and nothing
heavy."""

import logging
import subprocess
import sys
import warnings

import numpy as np
import pytest

import lbd.plugins as lp
from lbd.plugins import Cancelled, Context, Curve, Grid, Mark, Number, Output, PluginError, PluginWarning, Quantity, log


def test_importing_the_api_imports_nothing_heavy_and_no_plugin():
    code = ("import sys\n"
            "from lbd.plugins import Grid, Context, PluginError, log\n"
            "heavy = [m for m in ('matplotlib', 'pydantic', 'scipy', 'lbd.plot', 'lbd.plugins.manifest',\n"
            "                     'lbd.plugins.discovery', 'lbd_demo', 'lbd_crash') if m in sys.modules]\n"
            "assert not heavy, heavy\n")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_the_public_names():
    for name in lp.__all__:
        assert getattr(lp, name) is not None, name
    assert callable(lp.use) and callable(lp.discover) and lp.PLUGIN_API == 1
    with pytest.raises(AttributeError):
        lp.nothing_here


def test_grid_checks_its_shapes_and_makes_new_grids():
    g = Grid(a=np.zeros((2, 3)), x=[1.0, 2.0, 3.0], value=Quantity("S", "V"), xq=Quantity("f", "Hz"),
             t=[0.0, 1.0], tq=Quantity("P", "dBm"), labels=("a", "b"))
    assert g.traces == 2 and isinstance(g.x, np.ndarray)
    h = g.with_values(np.ones((2, 3)), unit="mV")
    assert h.value == Quantity("S", "mV") and g.a.sum() == 0 and h.a.sum() == 6
    k = g.with_x([4, 5, 6], Quantity("t", "s"))
    assert k.xq.unit == "s" and list(k.x) == [4, 5, 6]
    with pytest.raises(ValueError, match="one number per point"):
        Grid(a=np.zeros((2, 3)), x=[1.0, 2.0], value=Quantity("S"), xq=Quantity("f"))
    with pytest.raises(ValueError, match="2 dimensions"):
        Grid(a=np.zeros(3), x=[1.0, 2.0, 3.0], value=Quantity("S"), xq=Quantity("f"))
    with pytest.raises(ValueError, match="new values should have the shape"):
        g.with_values(np.zeros((1, 3)))


def test_results():
    assert Number("centre", 7e9, error=3e3, unit="Hz").error == 3e3
    assert len(Curve([1, 2], [3, 4]).x) == 2
    with pytest.raises(ValueError):
        Curve([1, 2], [3])
    with pytest.raises(ValueError):
        Mark()
    assert Output(dataset="d", name="run 12").name == "run 12"


def test_a_counting_rule_is_a_title_and_a_search():
    """lbd.plugins.Count (plan 35 §18): the type a status item's function hands back; LBD counts."""
    rule = lp.Count("Not checked yet", "-tag:checked")
    assert (rule.title, rule.search) == ("Not checked yet", "-tag:checked") and "Count" in lp.__all__
    with pytest.raises(ValueError, match="the title should be a few words"):
        lp.Count("", "-tag:checked")
    with pytest.raises(ValueError, match="the search should be a Library search"):
        lp.Count("All", "  ")


def test_context_progress_stop_and_warnings():
    seen, warned, stop = [], [], [False]
    ctx = Context(plugin_id="lbd-demo", plugin_version="0.1.0", lbd_version="3.2.0-dev",
                  settings={"decimals": 4}, on_progress=lambda d, t, s: seen.append((d, t, s)),
                  on_warn=warned.append, cancelled=lambda: stop[0])
    ctx.progress(1, 4, "row 1")
    ctx.warn("a row didn't converge")
    assert seen == [(1.0, 4.0, "row 1")] and warned == ["a row didn't converge"]
    with pytest.raises(TypeError):
        ctx.settings["decimals"] = 5                    # read-only
    stop[0] = True
    with pytest.raises(Cancelled):
        ctx.progress(2, 4)
    with pytest.raises(Cancelled):
        ctx.check_cancel()


def test_cancelled_is_not_caught_by_except_exception():
    def plugin_code(ctx):
        try:
            ctx.check_cancel()
        except Exception:                                # a plugin's broad except
            return "swallowed"
        return "went on"

    ctx = Context(plugin_id="lbd-demo", plugin_version="0.1.0", lbd_version="3.2.0", cancelled=lambda: True)
    with pytest.raises(Cancelled):
        plugin_code(ctx)
    assert issubclass(PluginError, Exception) and issubclass(PluginWarning, UserWarning)


def test_a_warning_without_lbd_around_is_a_plugin_warning():
    ctx = Context(plugin_id="lbd-demo", plugin_version="0.1.0", lbd_version="3.2.0")
    with pytest.warns(PluginWarning, match="lbd-demo 0.1.0: careful"):
        ctx.warn("careful")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        ctx.progress(0.5)                               # no callbacks: nothing happens


def test_log_levels_trace_to_error(caplog):
    with caplog.at_level(1, logger="lbd.plugins"):
        log.trace("t")
        log.debug("d")
        log.info("i %s", "x")
        log.warning("w")
        log.error("e")
    assert [(r.levelname, r.getMessage()) for r in caplog.records] == [
        ("TRACE", "t"), ("DEBUG", "d"), ("INFO", "i x"), ("WARNING", "w"), ("ERROR", "e")]
    assert logging.getLevelName(5) == "TRACE"


def test_open_window_names_a_window_page_a_key_and_a_title():
    """lbd.plugins.OpenWindow (plan 35 §8): a command's or file action's "open window" answer; it
    crosses from the plugin's process to LBD as its other types do."""
    from lbd.plugins.calling import decode, encode

    w = lp.OpenWindow("values", key="S21", title="S21")
    assert (w.page, w.key, w.title) == ("values", "S21", "S21") and "OpenWindow" in lp.__all__
    assert lp.OpenWindow("values") == lp.OpenWindow("values", None, "")
    arrays = []
    assert decode(encode(["done", w], arrays), arrays) == ["done", w]
    with pytest.raises(ValueError, match="page should be the name of one of the plugin's window pages"):
        lp.OpenWindow("")
    with pytest.raises(ValueError, match="key should be a text of at most 200 characters"):
        lp.OpenWindow("values", key=3)
    with pytest.raises(ValueError, match="title should be a text of at most 60 characters"):
        lp.OpenWindow("values", title="x" * 61)


def test_a_data_value_is_numbers_over_named_axes():
    import numpy as np
    from lbd.plugins import DataValue

    v = DataValue(np.zeros((2, 3)), ["power", "f"], unit="V", label="Fit")
    assert v.axes == ("power", "f") and v.data.shape == (2, 3)
    assert DataValue(1.5).axes == () and DataValue([1.0, 2.0], "f").axes == ("f",)
    for data, axes, words in ((np.zeros(3), ["a", "b"], "dimension"), (np.array(["x"]), ["a"], "numbers"),
                              (np.zeros((2, 2)), ["a", "a"], "each once")):
        with pytest.raises(ValueError, match=words):
            DataValue(data, axes)
