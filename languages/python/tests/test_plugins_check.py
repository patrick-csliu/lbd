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
    assert demo["requires_lbd"].text.startswith("needs LBD >=3.2; this is LBD ")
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
    assert "no longer needed: LBD offers Convert to .lbd… by itself" in demo["file_actions/convert"].text   # plan 35 §13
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
        # commands are long work (no limit in LBD): --timeout is the author's own cap, said as such
        "commands/hang": "stopped by --timeout 3 s (LBD's own limit: none, long work)",
        "commands/slow": "stopped by --timeout 3 s (LBD's own limit: none, long work)",
        "commands/exit": "its process ended: the plugin's process ended unexpectedly (exit code 3)",
        # LBD's file watcher is in the plugin's process (review 30g #3): each is refused, as in LBD Viewer
        "commands/write_data": "LBD's file watcher refused it: LBD crash (failures) 0.1.0 tried to write into sample.lbd",
        "commands/change_data": "LBD's file watcher refused it: LBD crash (failures) 0.1.0 tried to",
        "commands/overwrite_data": "LBD's file watcher refused it: LBD crash (failures) 0.1.0 tried to",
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


NAMED = MEAN + textwrap.dedent("""
    def named(grid, ctx=None):
        return Analysis(numbers=[Number(n, 1.0) for n in NAMES], summary=[Number(s, 0.5) for s in SUMMARY])
    NAMES, SUMMARY = ["a", "b"], ["r_squared"]
    """)


@pytest.mark.parametrize("names, summary, expected", [
    ('["a", "b"]', '["r_squared"]', None),
    ('["a", "a"]', '[]', "it named two of its results 'a': each name once"),
    ('["Amp"]', '[]', "it named one of its results 'Amp': a name is lowercase letters"),
    ('[f"p{k}" for k in range(101)]', '[]', "it named 101 results; at most 100"),
    ('["a"]', '["R2"]', "its summary: it named one of its summary numbers 'R2'"),
])
def test_an_analysis_naming_its_results_is_checked_for_their_shape(tmp_path, names, summary, expected):
    manifest = MANIFEST.format(requires=">=3.0", more="").replace(
        'results = [{ name = "mean", title = "Mean", unit_from = "value" }]', 'results = "from_function"').replace(
        'function = "lbd_odd.calls:mean"', 'function = "lbd_odd.calls:named"')
    calls = NAMED.replace('NAMES, SUMMARY = ["a", "b"], ["r_squared"]', f"NAMES, SUMMARY = {names}, {summary}")
    line = lines_of(plugin_project(tmp_path / "lbd-odd", manifest, name="lbd-odd", modules={"calls.py": calls}))["analyses/mean"]
    if expected is None:
        assert line.status == checking.OK and "a, b" in line.text
    else:
        assert line.status == checking.FAILED and line.text.startswith(expected), line.text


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
    assert "with LBD's file watcher; LBD Viewer itself wasn't started" in out and "0 failed, " in out
    assert cli.main(["plugin", "check", str(odd(tmp_path / "2", calls="print(1)\n" + MEAN))]) == 1
    assert "  FAILED  import lbd_odd.calls: " in capsys.readouterr().out
    assert cli.main(["plugin", "check", str(tmp_path / "nothing-here")]) == 1
    assert "not a folder, nor a plugin's id" in capsys.readouterr().out


# ---- review 30g: check sees what LBD Viewer sees ------------------------------------------------------

def test_an_analysis_changing_its_input_in_place_fails_as_in_lbd(tmp_path):
    changes = MEAN.replace("def mean(grid, ctx=None):\n", "def mean(grid, ctx=None):\n    grid.a[0] -= 0.0\n")
    line = lines_of(odd(tmp_path, calls=changes))["analyses/mean"]
    assert line.status == checking.FAILED and "output array is read-only" in line.text


CONVERTER = textwrap.dedent("""
    [[contributions.converters]]
    name = "table"
    title = "Table"
    suffixes = [".odd"]
    function = "lbd_odd.calls:convert"
    probe = "lbd_odd.calls:probe"
    """)
CONVERT = MEAN + textwrap.dedent("""
    import os
    import lbd
    def convert(path, ctx=None):
        {beside}
        d = lbd.Dataset(title="odd")
        d.add_axis("x", [0.0, 1.0])
        d.add_value("y", [1.0, 2.0], axes="x")
        return d
    def probe(path):
        {probe}
        return True
    """)


def converter(tmp_path, beside="pass", probe="pass"):
    project = odd(tmp_path, more=CONVERTER, calls=CONVERT.format(beside=beside, probe=probe))
    (project / "tests").mkdir()
    (project / "tests" / "one.odd").write_text("odd", encoding="utf-8")
    return project


def test_a_converter_writing_beside_its_file_fails(tmp_path):
    assert lines_of(converter(tmp_path / "1"), languages=False)["converters/table"].status == checking.OK
    beside = ('open(os.path.join(os.path.dirname(path), "results.csv"), "w").close()')
    line = lines_of(converter(tmp_path / "2", beside=beside), languages=False)["converters/table"]
    assert line.status == checking.FAILED and "tried to write into results.csv" in line.text


def test_a_probe_that_changes_its_file_fails(tmp_path):
    probe = 'try:\n        open(path, "a").close()\n    except PermissionError:\n        pass'
    line = lines_of(converter(tmp_path, probe=probe), languages=False)["converters/table"]
    assert line.status == checking.FAILED and "LBD's file watcher refused it" in line.text and "one.odd" in line.text


def with_dependencies(project, *listed):
    text = (project / "pyproject.toml").read_text(encoding="utf-8")
    deps = ", ".join(f'"{d}"' for d in listed)
    (project / "pyproject.toml").write_text(text.replace('requires-python = ">=3.9"\n',
                                                         f'requires-python = ">=3.9"\ndependencies = [{deps}]\n'),
                                            encoding="utf-8")
    return project


def test_the_packages_it_lists_are_checked_as_lbd_viewer_adds_them(tmp_path, monkeypatch):
    from lbd.plugins import packages

    monkeypatch.setattr(packages, "app_folders", lambda: [tmp_path / "no-app"])     # this Python's versions
    assert lines_of(odd(tmp_path / "0"), languages=False)["packages"].text == "it lists none"
    ok = lines_of(with_dependencies(odd(tmp_path / "1"), "numpy>=1", "lbd-some-dep>=2"), languages=False)["packages"]
    assert ok.status == checking.OK and ok.text.startswith("numpy>=1, lbd-some-dep>=2; LBD has numpy")
    old = lines_of(with_dependencies(odd(tmp_path / "2"), "numpy<1.0"), languages=False)["packages"]
    assert old.status == checking.FAILED and "lbd-odd 1.0.0 needs numpy<1.0, and LBD has numpy " in old.text
    url = lines_of(with_dependencies(odd(tmp_path / "3"), "pkg @ https://example.org/pkg-1.0-py3-none-any.whl"),
                   languages=False)["packages"]
    assert url.status == checking.FAILED and "a package by its address" in url.text


def test_an_answer_too_large_to_show_fails_as_lbd_measures_it(tmp_path):
    more = textwrap.dedent("""
        [[contributions.status_items]]
        name = "big"
        title = "Big"
        function = "lbd_odd.calls:big"
        """)
    line = lines_of(odd(tmp_path, more=more, calls=MEAN + "\ndef big():\n    return 'x' * 300000\n"),
                    languages=False)["status_items/big"]
    assert line.status == checking.FAILED and "LBD shows at most 256 KB" in line.text


def test_a_project_with_several_plugins_fails_in_words(tmp_path):
    project = odd(tmp_path)
    text = (project / "pyproject.toml").read_text(encoding="utf-8")
    (project / "pyproject.toml").write_text(text + 'lbd-odd2 = "lbd_odd:lbd-plugin.toml"\n', encoding="utf-8")
    (line,) = checking.check(project)
    assert line.status == checking.FAILED and "holds 2 plugins (lbd-odd, lbd-odd2)" in line.text


class Reader:
    """A language whose reader is a Python one-liner (`code`), as scripts/languages.py describes one."""

    def __init__(self, code, lang_id="slow"):
        import sys

        self.id, self.dir, self.code, self.python = lang_id, Path("."), code, sys.executable

    def section(self, name):
        return {"read": ["{python}", "-c", self.code, "{file}"]}

    def missing_tool(self, section):
        return None

    def command(self, cmd, file):
        return [self.python, "-c", self.code, file]

    def env(self, file):
        import os

        return dict(os.environ)


def test_a_reader_that_cant_run_here_is_skipped_never_the_plugins_failure(tmp_path, monkeypatch):
    from lbd.plugins.testing import sample_file

    checker = checking.Checker(tmp_path)
    checker.sample = sample_file(tmp_path)
    monkeypatch.setattr(checking, "READ_LIMIT", 1.0)
    monkeypatch.setattr(checking, "_language_modules", lambda: ([Reader("import time; time.sleep(30)")], ""))
    checker._languages("converters/x", [checker.sample])
    assert checker.lines[-1].status == checking.SKIPPED
    assert "slow (its reader can't read LBD's own sample file here: it took longer than 1 s)" in checker.lines[-1].text
    fails = "import sys; sys.exit('no' if 'bad' in sys.argv[1] else 0)"
    monkeypatch.setattr(checking, "_language_modules", lambda: ([Reader(fails, "picky")], ""))
    bad = sample_file(tmp_path, "bad.lbd")
    checker._languages("converters/x", [bad])
    assert checker.lines[-1].status == checking.FAILED and "picky couldn't read bad.lbd: no" in checker.lines[-1].text

    def broken():
        raise ValueError("a manifest that can't be read")

    monkeypatch.setattr(checking, "_language_modules", broken)
    checker._languages("converters/x", [bad])
    assert checker.lines[-1].status == checking.SKIPPED and "couldn't be listed" in checker.lines[-1].text


def test_a_part_with_a_parameter_without_a_default_is_skipped_never_filled_with_a_guess(tmp_path):
    """Review 2 of 30g, N5: a choice's first value, a const, a range or a point without a default
    are never filled in: check runs nothing its author didn't give values for (a command that
    deletes, say). A range or point with `x-lbd-default` starts where LBD's form starts it."""
    more = textwrap.dedent("""
        [[contributions.commands]]
        name = "tidy"
        title = "Tidy"
        function = "lbd_odd.calls:tidy"
          [contributions.commands.parameters.mode]
          title = "It"
          type = "string"
          enum = ["delete", "dry run"]

        [[contributions.commands]]
        name = "only"
        title = "Only"
        function = "lbd_odd.calls:tidy"
          [contributions.commands.parameters.mode]
          title = "It"
          const = "delete"

        [[contributions.commands]]
        name = "pick"
        title = "Pick"
        function = "lbd_odd.calls:tidy"
          [contributions.commands.parameters.mode]
          title = "It"
          type = "string"
          oneOf = [{ const = "delete" }, { const = "dry run" }]

        [[contributions.commands]]
        name = "safe"
        title = "Safe"
        function = "lbd_odd.calls:tidy"
          [contributions.commands.parameters.mode]
          title = "It"
          type = "string"
          enum = ["delete", "dry run"]
          default = "dry run"

        [[contributions.analyses]]
        name = "within"
        title = "Within"
        function = "lbd_odd.calls:within"
        results = [{ name = "low", title = "Low" }]
          [contributions.analyses.parameters.span]
          title = "It"
          x-lbd-kind = "range"

        [[contributions.analyses]]
        name = "within_view"
        title = "Within the view"
        function = "lbd_odd.calls:within"
        results = [{ name = "low", title = "Low" }]
          [contributions.analyses.parameters.span]
          title = "It"
          x-lbd-kind = "range"
          x-lbd-default = "view"

        [[contributions.analyses]]
        name = "at"
        title = "At"
        function = "lbd_odd.calls:within"
        results = [{ name = "low", title = "Low" }]
          [contributions.analyses.parameters.span]
          title = "It"
          x-lbd-kind = "point"

        [[contributions.analyses]]
        name = "typed"
        title = "A typed file"
        function = "lbd_odd.calls:within"
        results = [{ name = "low", title = "Low" }]
          [contributions.analyses.parameters.span]
          title = "It"
          x-lbd-kind = "file"
          default = ""

        [[contributions.analyses]]
        name = "untyped"
        title = "A file without a default"
        function = "lbd_odd.calls:within"
        results = [{ name = "low", title = "Low" }]
          [contributions.analyses.parameters.span]
          title = "It"
          x-lbd-kind = "file"
        """)
    calls = MEAN + textwrap.dedent("""
        def tidy(mode, ctx=None):
            if mode != "dry run":
                raise RuntimeError("deleted everything")
            return None

        def within(grid, span=None, ctx=None):
            return Analysis(numbers=[Number("low", 0.0)])
        """)
    lines = lines_of(odd(tmp_path, more=more, calls=calls), languages=False)
    for what in ("commands/tidy", "commands/only", "commands/pick", "analyses/within", "analyses/at"):
        assert lines[what].status == checking.SKIPPED, str(lines[what])
        assert lines[what].text.startswith("needs "), str(lines[what])
    assert lines["commands/tidy"].text == ("needs 'mode': it has no default, and check never fills one in (it "
                                           "calls with the defaults only)")
    assert lines["commands/safe"].status == checking.OK, str(lines["commands/safe"])
    assert lines["analyses/within_view"].status == checking.OK, str(lines["analyses/within_view"])
    # a file typed in an analysis's form: called with its default; without one it is passed over
    assert lines["analyses/typed"].status == checking.OK, str(lines["analyses/typed"])
    assert lines["analyses/untyped"].status == checking.SKIPPED and "no such file" in lines["analyses/untyped"].text


def test_plan_35s_keys_are_checked_by_lbd_plugin_check(tmp_path):
    """A status item with counts and `text` alone (nothing to call) is ok; a key named by the
    plugin is refused with the reason (only the user assigns keys)."""
    counted = '''
[[contributions.status_items]]
name = "unchecked"
title = "Checking"
text = "Unchecked: {unchecked}"
hide_when_zero = "unchecked"
counts = [{ name = "unchecked", title = "Not checked yet", search = "-tag:checked" }]
'''
    lines = lines_of(odd(tmp_path / "a", more=counted))
    assert lines["manifest"].status == checking.OK
    assert lines["status_items/unchecked"].status == checking.OK
    assert lines["status_items/unchecked"].text == ("its text is made from its counts, which LBD counts (nothing to call); "
                                                     "its 1 count(s)' searches are valid")
    keyed = '''
[[contributions.actions]]
name = "tag"
title = "Tag"
function = "lbd_odd.calls:mean"
shortcut = "Ctrl+K"
parameters.paths = { x-lbd-kind = "files", title = "Files" }
'''
    (line,) = checking.check(odd(tmp_path / "b", more=keyed))
    assert line.status == checking.FAILED and "[[contributions.actions]] 1, shortcut: 'Ctrl+K': a plugin can't name a " \
        "key: only the user assigns keys" in line.text


def test_an_installed_copy_of_the_projects_package_is_a_warning_naming_both_places(tmp_path, monkeypatch):
    """The main session (plan 35, after 30e:420): the plugin's process puts the project's folder
    after the installed packages, so an installed copy of its package (an earlier `pip install .`)
    would be imported instead of the source. check warns, naming both places and how to remove the
    stale copy. An editable install of the project itself is no other copy."""
    from lbd.plugins.discovery import in_development_folder, stale_copy

    hello = REPO / "examples" / "plugins" / "lbd-hello"
    (found,) = in_development_folder(hello)
    assert stale_copy(found) is None
    site = tmp_path / "site-packages"
    (site / "lbd_hello").mkdir(parents=True)
    (site / "lbd_hello" / "__init__.py").write_text("")
    said = stale_copy(found, path=[str(site)])
    assert said.startswith(f"its package lbd_hello can also be imported from {site / 'lbd_hello'}, an installed copy")
    assert str(hello / "src") in said and "pip uninstall lbd-hello" in said and "pip install -e" in said
    assert stale_copy(found, path=[str(hello / "src")]) is None              # the project itself (editable)

    monkeypatch.syspath_prepend(str(site))
    monkeypatch.setattr(checking, "_language_modules", only_python)
    lines = lines_of(hello, languages=False)
    assert lines["installed copy"].status == checking.WARNING and "pip uninstall lbd-hello" in lines["installed copy"].text
    # the copy is what the plugin's process imported: here an empty package, so its modules fail
    assert lines["import lbd_hello.commands"].status == checking.FAILED
    assert checking.summary(lines.values()).endswith(", 1 warning.")


def test_a_status_items_count_searches_are_checked_as_lbd_viewer_reads_them(tmp_path):
    """Plan 35 §18: a count whose Library search LBD Viewer would refuse (an unknown field) fails
    the check, naming the count and the reason; so does a `Count` the function returns."""
    pytest.importorskip("lbd_viewer.search")
    bad = '''
[[contributions.status_items]]
name = "unchecked"
text = "Unchecked: {unchecked}"
counts = [{ name = "unchecked", title = "Not checked yet", search = "colour:red" }]
'''
    lines = lines_of(odd(tmp_path / "a", more=bad))
    line = lines["status_items/unchecked"]
    assert line.status == checking.FAILED
    assert line.text.startswith("its count 'unchecked' has the search 'colour:red', which LBD Viewer refuses: no field 'colour'")
    counted = '''
[[contributions.status_items]]
name = "state"
function = "lbd_odd.calls:state"
'''
    calls = MEAN + "\n\ndef state(ctx=None):\n    from lbd.plugins import Count\n    return [('Rows', 1), Count('Bad one', 'colour:red')]\n"
    line = lines_of(odd(tmp_path / "b", more=counted, calls=calls))["status_items/state"]
    assert line.status == checking.FAILED
    assert line.text.startswith("its Count “Bad one” has the search 'colour:red', which LBD Viewer refuses: no field 'colour'")
