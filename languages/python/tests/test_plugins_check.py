"""Plan 30g step 2: `lbd plugin check`, a plugin checked as LBD will use it: one line per check,
exit status 1 when one failed. On the test plugins (the demo passes; lbd-crash's failures are each
named), the example plugins, and plugins written here to fail one check each."""

import textwrap
from pathlib import Path

import pytest

from plugins_helpers import CRASH, DEMO, REPO, install_copy, plugin_project

from lbd import cli
from lbd.plugins import checking

EXAMPLES = sorted(p for p in (REPO / "examples" / "plugins").iterdir() if (p / "pyproject.toml").is_file())


def lines_of(where, **options):
    return {line.what: line for line in checking.check(where, **options)}


ALL_LANGUAGES = checking._language_modules


def only_python():
    """The languages' readers, Python's alone (the others take long to start; the plugins suite's
    `lbd plugin check` runs read with every language)."""
    langs, why = ALL_LANGUAGES()
    return [lang for lang in langs if lang.id == "python"], why


@pytest.fixture(scope="module")
def demo():
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(checking, "_language_modules", only_python)
        yield lines_of(DEMO)


def test_the_demo_passes_every_check(demo):
    failed = [str(line) for line in demo.values() if line.status == checking.FAILED]
    assert not failed, "\n".join(failed)
    assert "found through its project folder's pyproject.toml" in demo["manifest"].text
    assert demo["requires_lbd"].text.startswith("needs LBD >=3.1; this is LBD ")
    assert demo["import lbd_demo.views"].text.endswith("no side effects")


def test_each_kind_of_the_demo_is_called_or_said_why_not(demo):
    from lbd.plugins.discovery import in_development_folder

    (found,) = in_development_folder(DEMO)
    for kind, c in found.manifest.contributions.items():
        assert f"{kind}/{c.name}" in demo, f"{kind}/{c.name} isn't in the report"
    assert demo["analyses/peak_fit"].text.startswith("an Analysis with centre, width")
    assert demo["operations/add_offset"].text.startswith("a Grid of 3 × 201")
    assert demo["plot_types/polar"].text.startswith("drew the sample file's signal as lbd-demo:polar")
    assert demo["drawing_additions/mean_line"].status == checking.OK
    assert demo["exporters/value_list"].text.startswith("wrote ")
    assert demo["file_actions/convert"].status == checking.SKIPPED
    assert "checked as converters/demo_table" in demo["file_actions/convert"].text
    assert demo["converters/demo_table"].text.startswith("1 dataset(s), written by LBD")
    assert demo["converters/demo_table, read in every language"].text == "read by python"
    assert demo["style_presets/print"].status == checking.OK


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda p: p.name)
def test_every_example_plugin_passes(example):
    lines = checking.check(example, languages=False)
    failed = [str(line) for line in lines if line.status == checking.FAILED]
    assert not failed, "\n".join(failed)


def test_lbd_crashs_failures_are_each_named():
    lines = lines_of(CRASH, timeout=3, languages=False)
    expected = {
        "commands/crash": "a fault in the plugin: ValueError: crash on purpose",
        "commands/hang": "too slow: took longer than its time limit of 3 s",
        "commands/slow": "too slow: took longer than its time limit of 3 s",
        "commands/exit": "its process ended: the plugin's process ended unexpectedly (exit code 3)",
        "commands/write_data": "it changed or removed the file it was given (sample.lbd)",
        "commands/change_data": "it changed or removed the file it was given (sample.lbd)",
        "commands/overwrite_data": "it changed or removed the file it was given (sample.lbd)",
        "commands/net": "it connected to 192.0.2.7, but the manifest declares no internet use",
    }
    for what, said in expected.items():
        assert lines[what].status == checking.FAILED and lines[what].text.startswith(said), str(lines[what])
    assert "calls.py" in lines["commands/crash"].text                     # its traceback
    assert lines["commands/print"].status == checking.OK                  # printing in a call is fine
    assert lines["import lbd_crash.calls"].status == checking.OK


MANIFEST = """
lbd_plugin_api = 1
id = "lbd-odd"
name = "Odd"
requires_lbd = "{requires}"

[declares]
network = {{ uses = false }}
files = {{ reads = "given" }}
extra = {{ writes = false }}

[[contributions.analyses]]
name = "mean"
title = "Mean"
function = "lbd_odd.calls:mean"
per_trace = true
results = [{{ name = "mean", title = "Mean", unit_from = "value" }}]
{more}
"""

MEAN = textwrap.dedent("""
    import numpy as np
    from lbd.plugins import Analysis, Number

    def mean(grid, ctx=None):
        return Analysis(numbers=[Number("mean", float(np.mean(grid.a[0])))])
    """)


def odd(tmp_path, *, requires=">=3.0", more="", calls=MEAN, extra_modules=None):
    return plugin_project(tmp_path / "lbd-odd", MANIFEST.format(requires=requires, more=more), name="lbd-odd",
                          modules={"calls.py": calls, **(extra_modules or {})})


def test_a_manifest_with_an_unknown_key_fails_with_its_place(tmp_path):
    lines = checking.check(odd(tmp_path, more="acepts = []"))
    assert [(x.status, x.what) for x in lines] == [(checking.FAILED, "manifest")]
    assert "[[contributions.analyses]] 1: unknown key 'acepts'" in lines[0].text


def test_a_plugin_for_another_lbd_fails_requires_lbd(tmp_path):
    lines = lines_of(odd(tmp_path, requires=">=99"))
    assert lines["requires_lbd"].status == checking.FAILED and "needs LBD >=99" in lines["requires_lbd"].text
    assert "analyses/mean" not in lines                                   # LBD wouldn't run it


def test_an_analysis_that_reads_settings_fails(tmp_path):
    peeks = MEAN.replace("def mean(grid, ctx=None):\n", "def mean(grid, ctx=None):\n    ctx.settings.get('digits')\n")
    line = lines_of(odd(tmp_path, calls=peeks))["analyses/mean"]
    assert line.status == checking.FAILED
    assert line.text.startswith("it looked at the plugin's settings (digits); analyses get none")


def test_undeclared_numbers_and_wrong_answers_fail(tmp_path):
    extra = MEAN.replace('Number("mean"', 'Number("average"')
    line = lines_of(odd(tmp_path, calls=extra))["analyses/mean"]
    assert line.status == checking.FAILED and "numbers its manifest doesn't declare: average" in line.text
    wrong = MEAN.replace("return Analysis(", "return 3 or Analysis(")
    line = lines_of(odd(tmp_path / "2", calls=wrong))["analyses/mean"]
    assert line.text == "an analysis returns an lbd.plugins.Analysis, not 3"


def test_importing_with_side_effects_fails(tmp_path):
    loud = "print('loading odd')\n" + MEAN
    line = lines_of(odd(tmp_path, calls=loud))["import lbd_odd.calls"]
    assert line.status == checking.FAILED
    assert "importing it should do nothing but define its names, and it printed 1 line(s)" in line.text


def test_a_converter_without_a_sample_file_is_skipped_saying_where_to_put_one(tmp_path):
    more = textwrap.dedent("""
        [[contributions.converters]]
        name = "table"
        title = "Table"
        suffixes = [".odd"]
        function = "lbd_odd.calls:convert"
        """)
    calls = MEAN + textwrap.dedent("""
        import lbd
        def convert(path, ctx=None):
            d = lbd.Dataset(title="odd")
            d.add_axis("x", [0.0, 1.0])
            d.add_value("y", [float(len(path.read_text()))] * 2, axes="x")
            return d
        """)
    project = odd(tmp_path, more=more, calls=calls)
    line = lines_of(project)["converters/table"]
    assert line.status == checking.SKIPPED
    assert line.text == "no sample file ending .odd (put one in the project's tests/ folder, or give it with --sample)"
    sample = tmp_path / "one.odd"
    sample.write_text("odd", encoding="utf-8")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(checking, "_language_modules", only_python)
        lines = lines_of(project, samples=[sample])
    assert lines["converters/table"].status == checking.OK
    assert lines["converters/table, read in every language"].text == "read by python"


def test_an_installed_plugin_by_its_id_says_how_its_manifest_was_found(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(install_copy(CRASH, tmp_path / "site")))
    line = checking.check("lbd-crash", languages=False, timeout=3)[0]
    assert line.text.endswith("found through the package's file list (RECORD)")
    monkeypatch.syspath_prepend(str(install_copy(odd(tmp_path), tmp_path / "editable", manifest_in_record=False)))
    lines = lines_of("lbd-odd")
    assert "found through the package's folder" in lines["manifest"].text and lines["analyses/mean"].status == "ok"
    assert "lbd-nope" in checking.check("lbd-nope")[0].text


def test_the_command_prints_one_line_per_check_and_exits_1_on_a_failure(tmp_path, capsys):
    assert cli.main(["plugin", "check", str(odd(tmp_path)), "--no-languages"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("lbd plugin check: ") and "  ok      analyses/mean: an Analysis with mean" in out
    assert "LBD Viewer's worker itself wasn't started" in out and "0 failed, " in out
    assert cli.main(["plugin", "check", str(odd(tmp_path / "2", calls="print(1)\n" + MEAN))]) == 1
    assert "  FAILED  import lbd_odd.calls: " in capsys.readouterr().out
    assert cli.main(["plugin", "check", str(tmp_path / "nothing-here")]) == 1
    assert "not a folder, nor a plugin's id" in capsys.readouterr().out
