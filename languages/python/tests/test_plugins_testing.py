"""Plan 30g step 4: `lbd.plugins.testing`, the data LBD hands a plugin and its calls made as LBD
makes them (in the plugin's own process, JSON values and arrays between the processes)."""

import textwrap

import numpy as np
import pytest

from plugins_helpers import CRASH, DEMO, mini_manifest, plugin_project

import lbd
from lbd.plugins import Analysis, Grid, Number, PluginError, testing
from lbd.plugins.testing import CallFailed, Plugin


# ---- the data --------------------------------------------------------------------------------------

def test_the_grids_are_the_same_every_time_and_hold_what_explore_hands():
    for make in (testing.curve, testing.traces, testing.heatmap, testing.complex_traces):
        a, b = make(), make()
        np.testing.assert_array_equal(a.a, b.a)
        assert isinstance(a, Grid) and a.a.shape[1] == testing.POINTS and a.xq.unit == "s"
    one = testing.curve()
    assert one.traces == 1 and one.value.unit == "V" and abs(one.x[np.argmax(one.a[0])] - 3.0) < 0.05
    assert testing.traces(4).traces == 4 and testing.traces().t.tolist() == [1.0, 2.0, 3.0]
    m = testing.heatmap()
    assert m.kind == "heatmap" and m.traces == 21 and m.tq.unit == "T"
    z = testing.complex_traces(form="db")
    assert np.iscomplexobj(z.a) and z.form == "db"


def test_the_sample_file_holds_a_value_of_each_shape(tmp_path):
    path = testing.sample_file(tmp_path)
    d = lbd.load(path)
    assert {n: v.axes for n, v in d.values.items()} == {
        "signal": ["repeat", "time"], "trace": ["time"], "response": ["repeat", "time"], "map": ["field", "time"],
        "temperature": []}
    assert np.iscomplexobj(d["response"].data) and d["signal"].unit == "V"


def test_a_context_as_lbd_makes_one(tmp_path):
    ctx = testing.context("lbd-fit", "1.0.0", settings={"digits": 3}, seed=7, temp_dir=tmp_path)
    assert ctx.settings["digits"] == 3 and ctx.temp_dir == tmp_path and ctx.lbd_version
    assert ctx.rng.integers(1000) == np.random.default_rng(7).integers(1000)
    with pytest.raises(TypeError):
        ctx.settings["digits"] = 4                       # read-only
    ctx.progress(1, 2, "half")                           # outside LBD: nothing
    with pytest.warns(lbd.plugins.PluginWarning, match="lbd-fit 1.0.0: careful"):
        ctx.warn("careful")


def test_a_context_hands_on_the_summaries_a_call_saves(tmp_path):
    with pytest.raises(RuntimeError, match="ctx.save_summary is only for commands"):
        testing.context("lbd-fit").save_summary([{"file": "a.lbd", "width": 1.0}])
    saved = []
    ctx = testing.context("lbd-fit", on_summary=lambda rows, name: saved.append((name, rows)))
    ctx.save_summary([{"file": "a.lbd", "width": 1.0}], "widths")
    [(name, rows)] = saved
    assert name == "widths" and rows[0]["width"] == 1.0


# ---- values across the pipe ---------------------------------------------------------------------------

def test_values_cross_as_lbd_sends_them():
    g = testing.traces()
    rows = np.zeros(2, dtype=[("t", "<f8"), ("n", "<i4")])
    value = {"grid": g, "z": 1 + 2j, "n": np.int64(3), "rows": rows, "$own": [1, "a"], "nested": [{"a": np.arange(3)}]}
    arrays = []
    back = testing.decode(testing.encode(value, arrays), arrays)
    assert back["z"] == 1 + 2j and back["n"] == 3 and back["$own"] == [1, "a"]
    np.testing.assert_array_equal(back["grid"].a, g.a)
    assert back["grid"].labels == g.labels and back["rows"].dtype.names == ("t", "n")
    for bad, said in [(object(), "can't take"), (np.ma.masked_array([1.0]), "masked array"),
                      ({1: 2}, "keys must be text"), (np.array([object()]), "Python objects")]:
        with pytest.raises(testing.Unsendable, match=said):
            testing.encode(bad, [])


# ---- calls in the plugin's own process ------------------------------------------------------------

@pytest.fixture(scope="module")
def demo():
    with Plugin(DEMO) as plugin:
        yield plugin


def test_an_analysis_is_called_in_the_plugins_process_and_answers_across_the_pipe(demo):
    called = demo.call("analyses/peak_fit", grid=testing.curve())
    assert isinstance(called.value, Analysis) and [n.name for n in called.value.numbers] == ["centre", "width"]
    assert called.value.numbers[0].value == pytest.approx(3.0, abs=0.05) and called.seconds < 10
    noisy = demo.call("analyses/noisy_mean", grid=testing.curve(), seed=5)
    again = demo.call("analyses/noisy_mean", grid=testing.curve(), seed=5)
    assert noisy.value.numbers == again.value.numbers                  # the seed gives ctx.rng
    with pytest.raises(ValueError, match="takes no seed"):
        demo.call("analyses/peak_fit", grid=testing.curve(), seed=5)
    with pytest.raises(LookupError, match="no contribution 'analyses/nope'"):
        demo.call("analyses/nope")


def test_settings_are_the_defaults_or_those_given_and_operations_get_none(demo):
    assert demo.call("commands/show_settings").value == "LBD Demo: digits 4, start from cursors"
    assert demo.call("commands/show_settings", settings={"decimals": 2, "start_from": "all"}).value == \
        "LBD Demo: digits 2, start from all"
    op = demo.call("operations/add_offset", grid=testing.traces(), offset=2.0)
    np.testing.assert_allclose(op.value.a, testing.traces().a + 2.0)
    assert op.settings_read == []


def test_parameters_are_checked_against_the_manifest_and_get_its_defaults(demo):
    with pytest.raises(ValueError, match="Demo offset wasn't called: .*offset"):
        demo.call("operations/add_offset", grid=testing.traces(), offset="two")
    np.testing.assert_allclose(demo.call("operations/add_offset", grid=testing.traces()).value.a,
                               testing.traces().a + 1.0)          # the manifest's default


def test_a_converters_datasets_come_back_as_lbd_files(demo, tmp_path):
    source = tmp_path / "t.demo.txt"
    source.write_text("# demo-table 1\n0 1.5\n1 2.5\n", encoding="utf-8")
    called = demo.call("converters/demo_table", path=str(source))
    (d,) = called.value
    (f,) = called.files
    assert f.suffix == ".lbd" and lbd.load(f)["signal"].data.tolist() == [1.5, 2.5]
    assert d.title == "Demo table"


def test_progress_rows_and_summaries_are_given_back(demo, tmp_path):
    files = [str(testing.sample_file(tmp_path, f"{k}.lbd")) for k in range(2)]
    called = demo.call("actions/check_files", paths=files, limit=30)
    assert [r[0] for r in called.rows] == files and called.progress
    summary = demo.call("actions/summarize", paths=files)
    assert summary.summaries and summary.summaries[0]["rows"][0]["file"] == files[0]


@pytest.fixture
def made(tmp_path):
    """A plugin written for a test: each function in `calls.py` a command."""
    def make(source, settings_kind="commands", declares_network=False, extra=""):
        names = [line.split("(")[0][4:] for line in source.splitlines() if line.startswith("def ")]
        parts = "".join(f'\n[[contributions.{settings_kind}]]\nname = "{n}"\ntitle = "{n}"\n'
                        f'function = "lbd_made.calls:{n}"\n' for n in names)
        manifest = textwrap.dedent(f"""
            lbd_plugin_api = 1
            id = "lbd-made"
            name = "Made"
            requires_lbd = ">=3.0"
            [declares]
            network = {{ uses = {'true, why = "a test"' if declares_network else 'false'} }}
            files = {{ reads = "given" }}
            extra = {{ writes = false }}
            {extra}
            """) + parts
        return plugin_project(tmp_path / "lbd-made", manifest, name="lbd-made", modules={"calls.py": source})
    return make


def test_failures_are_named_and_the_process_starts_again(tmp_path, made):
    project = made(textwrap.dedent("""
        import os, time
        from lbd.plugins import PluginError
        def said():
            raise PluginError("fewer than 3 points; widen the range")
        def fault():
            return 1 / 0
        def unsendable():
            return object()
        def slow():
            time.sleep(30)
        def ends():
            os._exit(4)
        def fine():
            return "fine"
        """))
    with Plugin(project) as plugin:
        with pytest.raises(PluginError, match="fewer than 3 points; widen the range"):
            plugin.call("commands/said")
        with pytest.raises(CallFailed, match="ZeroDivisionError") as e:
            plugin.call("commands/fault")
        assert e.value.kind == "fault" and "calls.py" in e.value.traceback and "1 / 0" in e.value.traceback
        with pytest.raises(CallFailed, match="LBD can't take") as e:
            plugin.call("commands/unsendable")
        assert e.value.kind == "bad result"
        with pytest.raises(CallFailed, match="time limit of 1 s") as e:
            plugin.call("commands/slow", limit=1)
        assert e.value.kind == "timeout"
        with pytest.raises(CallFailed, match="exit code 4") as e:
            plugin.call("commands/ends")
        assert e.value.kind == "crash"
        assert plugin.call("commands/fine").value == "fine"             # a new process


def test_an_analysis_reading_settings_and_what_a_call_did_are_noted(tmp_path, made):
    project = made(textwrap.dedent("""
        import socket
        from lbd.plugins import Analysis, log
        def peeks(grid, ctx):
            ctx.settings.get("digits")
            return Analysis()
        def talks(grid):
            print("hello from the plugin")
            log.info("a log line")
            with socket.socket() as s:
                s.setblocking(False)
                try:
                    s.connect(("192.0.2.7", 9))
                except OSError:
                    pass
            return None
        """), settings_kind="analyses")
    with Plugin(project) as plugin:
        assert plugin.call("analyses/peeks", grid=testing.curve()).settings_read == ["digits"]
        talks = plugin.call("analyses/talks", grid=testing.curve())
    assert "printed: hello from the plugin" in talks.lines and "Info: a log line" in talks.lines
    assert talks.hosts == ["192.0.2.7"]


def test_importing_reports_what_each_module_did(tmp_path):
    project = plugin_project(tmp_path / "p", textwrap.dedent("""
        lbd_plugin_api = 1
        id = "lbd-noisy"
        name = "Noisy"
        requires_lbd = ">=3.0"
        [declares]
        network = { uses = false }
        files = { reads = "given" }
        extra = { writes = false }
        [[contributions.commands]]
        name = "a"
        title = "A"
        function = "lbd_noisy.loud:a"
        """), name="lbd-noisy", modules={"loud.py": "import threading, time\nprint('imported!')\n"
                                                    "open('made-at-import.txt', 'w').close()\n"
                                                    "threading.Thread(target=time.sleep, args=(5,), daemon=True).start()\n"
                                                    "def a():\n    return 1\n"})
    with Plugin(project) as plugin:
        (r,) = plugin.import_modules(["lbd_noisy.loud"])
    assert r["error"] is None and r["printed"] == ["printed: imported!"]
    assert any(w.endswith("made-at-import.txt") for w in r["written"]) and len(r["threads"]) == 1


def test_an_installed_plugin_by_its_id_and_a_plugin_that_cant_be_used(tmp_path, monkeypatch):
    from plugins_helpers import install_copy

    monkeypatch.syspath_prepend(str(install_copy(CRASH, tmp_path / "site")))
    plugin = Plugin("lbd-crash")
    try:
        assert plugin.found.source == "environment" and plugin.found.found_by == "RECORD"
        assert plugin.call("commands/print").lines == ["printed: printed to stdout", "printed to stderr: printed to stderr"]
    finally:
        plugin.close()
    with pytest.raises(LookupError, match="isn't installed in this Python"):
        Plugin("lbd-not-here")
    bad = plugin_project(tmp_path / "bad", "lbd_plugin_api = 1\nid = 'lbd-bad'\n", name="lbd-bad")
    with Plugin(bad) as plugin, pytest.raises(CallFailed, match="missing key") as e:
        plugin.call("commands/x")
    assert e.value.kind == "load"


def test_number_and_grid_types_are_the_plugin_apis(demo):
    called = demo.call("analyses/mean_point", grid=testing.complex_traces())
    assert all(isinstance(n, Number) for n in called.value.numbers)


# ---- as LBD Viewer makes the call (review 30g; the usability test) ----------------------------------

def sweep_trace():
    """One trace over 4–6 GHz: a line of 2 dB/GHz with a peak at 5 GHz (viewer/tests/test_plugin_explore.py's)."""
    f = np.linspace(4e9, 6e9, 201)
    a = 2e-9 * (f - 4e9)
    a[100] += 50
    from lbd.plugins import Quantity

    return Grid(a=a[None, :], x=f, value=Quantity("S21", "dB"), xq=Quantity("Frequency", "Hz"))


def test_an_analysis_is_cut_to_its_crop_range_as_explore_cuts_it(demo):
    called = demo.call("analyses/peak_fit", grid=sweep_trace(), fit_range=[4.2e9, 4.8e9])
    numbers = {n.name: n.value for n in called.value.numbers}
    assert numbers["centre"] == pytest.approx(4.8e9)                    # the largest value in the range
    assert len(called.value.curves[0].x) == 61                          # 4.2–4.8 GHz in steps of 10 MHz
    with pytest.raises(ValueError, match="Demo peak fit wasn't called: .* points to work on; Demo peak fit needs "
                                         "at least 6"):
        demo.call("analyses/peak_fit", grid=sweep_trace(), fit_range=[4.0e9, 4.03e9])


def test_a_converter_takes_a_path_and_its_files_are_kept_in_out(tmp_path):
    source = tmp_path / "t.demo.txt"
    source.write_text("# demo-table 1\n0 1.5\n1 2.5\n", encoding="utf-8")
    with Plugin(DEMO, out=tmp_path / "out") as plugin:
        called = plugin.call("converters/demo_table", path=source)       # a Path, as LBD hands it on
        again = plugin.call("converters/demo_table", path=source)
    assert [f.parent for f in called.files + again.files] == [tmp_path / "out"] * 2
    assert called.files[0] != again.files[0] and all(f.is_file() for f in called.files + again.files)
    with Plugin(DEMO) as plugin:
        gone = plugin.call("converters/demo_table", path=source).files
        assert gone[0].is_file()
    assert not gone[0].exists()                                         # removed when the Plugin ends


def test_arrays_arrive_read_only_and_paths_as_lbd_sends_them(tmp_path, made):
    project = made(textwrap.dedent("""
        def change(a):
            a[0] = 1.0
            return "changed"
        def kind_of(path):
            return type(path).__name__
        def where():
            import sys
            return sys.path[-1]
        """))
    with Plugin(project) as plugin:
        with pytest.raises(CallFailed, match="read-only") as e:
            plugin.call("commands/change", a=np.zeros(3))
        assert e.value.kind == "fault"
        assert plugin.call("commands/kind_of", path=tmp_path).value == "str"    # a command's file: text, as in LBD
        assert plugin.call("commands/where").value == str(project / "src")    # the plugin's folder: last, as in LBD
    assert "Unsendable" in testing.__all__


def test_a_write_beside_a_given_file_is_refused_as_lbd_refuses_it(tmp_path, made):
    project = made(textwrap.dedent("""
        import os
        def beside(path):
            try:
                with open(os.path.join(os.path.dirname(path), "results.csv"), "w") as f:
                    f.write("1,2")
            except PermissionError:
                return "refused"
            return "written"
        def scratch(path, ctx):
            with open(os.path.join(ctx.temp_dir, "notes.txt"), "w") as f:
                f.write("mine")
            return "written"
        """))
    data = tmp_path / "data"
    given = testing.sample_file(data)
    with Plugin(project) as plugin:
        called = plugin.call("commands/beside", path=given)
        assert called.value == "refused" and not (data / "results.csv").exists()
        assert called.refused and "tried to write into results.csv" in called.refused[0]
        assert called.refused[0] in called.warnings
        assert plugin.call("commands/scratch", path=given).refused == []


def test_a_modules_first_import_has_its_own_limit(tmp_path, monkeypatch):
    project = plugin_project(tmp_path / "p", textwrap.dedent("""
        lbd_plugin_api = 1
        id = "lbd-slowimport"
        name = "Slow import"
        requires_lbd = ">=3.0"
        [declares]
        network = { uses = false }
        files = { reads = "given" }
        extra = { writes = false }
        [[contributions.views]]
        name = "a"
        title = "A"
        function = "lbd_slowimport.calls:a"
        """), name="lbd-slowimport", modules={"calls.py": "import time\ntime.sleep(2)\ndef a():\n    return 'ok'\n"})
    with Plugin(project) as plugin:
        called = plugin.call("views/a", limit=1)                         # the import isn't the call's time
        assert called.value == "ok" and called.seconds < 1
    monkeypatch.setattr(testing, "IMPORT_LIMIT", 1.0)
    with Plugin(project) as plugin, pytest.raises(CallFailed, match="importing its module took longer than 1 s") as e:
        plugin.call("views/a")
    assert e.value.kind == "load"


def test_a_project_with_several_plugins_is_refused_in_words(tmp_path):
    project = plugin_project(tmp_path / "pack", "", name="lbd-pack")
    text = (project / "pyproject.toml").read_text(encoding="utf-8")
    (project / "pyproject.toml").write_text(text + 'lbd-pack2 = "lbd_pack:lbd-plugin.toml"\n', encoding="utf-8")
    with pytest.raises(LookupError, match=r"holds 2 plugins \(lbd-pack, lbd-pack2\)"):
        Plugin(project)


def test_without_matplotlib_the_plugins_process_isnt_started_and_says_what_to_install(tmp_path, monkeypatch):
    """The plugin's process loads lbd.plot first, as LBD Viewer's does: with lbd's plugins extra
    alone it ended at once with only an exit code (review 2 of 30g)."""
    import importlib.util

    project = plugin_project(tmp_path / "lbd-mini", mini_manifest(),
                             modules={"calls.py": "def hello(ctx=None):\n    return 'hello'\n"})
    real = importlib.util.find_spec
    monkeypatch.setattr(importlib.util, "find_spec", lambda name, *a: None if name == "matplotlib" else real(name, *a))
    with Plugin(project) as plugin:
        with pytest.raises(CallFailed, match=r"matplotlib isn't installed in this Python.*\[plot,plugins\]") as e:
            plugin.call("commands/hello")
    assert e.value.kind == "load"
