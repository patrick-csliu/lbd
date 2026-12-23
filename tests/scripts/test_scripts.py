"""The repository's scripts: language manifests, version check, test runner, docs hooks, doc examples."""

import json
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def _no_kept_output(monkeypatch):
    """The fake suites run here never write the workflow's kept output (LBD_TEST_OUTPUT)."""
    monkeypatch.delenv("LBD_TEST_OUTPUT", raising=False)


@pytest.fixture(scope="module")
def languages(load_module):
    return load_module("scripts/languages.py")


# ---- languages.py ----------------------------------------------------------------------------


GOOD = '''id = "{id}"
name = "Lang"
order = 5
requirements = "nothing"
example = "ex.txt"
check = "ok"
notes = ["n"]

[[version]]
file = "VERSION"
pattern = '^v(\\\\S+)'

[test]
requires = "python"
command = ["{{python}}", "-c", "import sys; print(sys.argv[1])", "{{lang_dir}}"]

[crosslang]
write = ["x", "{{out}}"]
check = ["x", "{{root}}"]

[sdk]
copy = ["ex.txt"]

[[install]]
where = "any"
steps = [{{ label = "do", code = "it {{path}}" }}]
'''


def make_lang(root: Path, lang_id="demo", text=None):
    d = root / lang_id
    d.mkdir(parents=True)
    (d / "ex.txt").write_text("example")
    (d / "VERSION").write_text("v1.2.3\n")
    (d / "language.toml").write_text(text if text is not None else GOOD.format(id=lang_id), encoding="utf-8")
    return d


def test_load_and_discover(languages, tmp_path):
    make_lang(tmp_path, "zeta")
    make_lang(tmp_path, "alpha")
    (tmp_path / "_template").mkdir()
    langs = languages.discover(tmp_path)
    assert [lang.id for lang in langs] == ["alpha", "zeta"]
    lang = langs[0]
    assert lang.order == 5 and lang.section("test")["requires"] == "python" and lang.section("nope") == {}
    assert languages.read_pattern(lang.dir / "VERSION", r"^v(\S+)") == "1.2.3"
    assert languages.read_pattern(lang.dir / "missing", r"(x)") is None


def test_run_fills_placeholders(languages, tmp_path):
    lang = languages.load(make_lang(tmp_path))
    r = lang.run(lang.section("test")["command"])
    assert r.returncode == 0 and str(lang.dir) in r.stdout
    env = lang.env(out="X")
    assert env["LBD_OUT"] == "X" and env["LBD_LANG_DIR"] == str(lang.dir)


def test_missing_placeholder_value_is_an_error(languages, tmp_path):
    lang = languages.load(make_lang(tmp_path))
    with pytest.raises(languages.ManifestError, match=r"\{out\}"):
        lang.command(lang.section("crosslang")["write"])
    assert lang.command(["x", "{out}"], out="here")[1] == "here"


def test_missing_tool(languages, tmp_path, monkeypatch):
    lang = languages.load(make_lang(tmp_path))
    monkeypatch.setattr(languages.shutil, "which", lambda name: None)
    assert lang.missing_tool("test") == "python"
    assert lang.missing_tool("sdk") is None


@pytest.mark.parametrize("change, match", [
    (lambda t: t.replace('id = "demo"', 'id = "other"'), "folder name"),
    (lambda t: t.replace('name = "Lang"\n', ""), "'name' is required"),
    (lambda t: t + "\ncolour = 1\n", "unknown keys"),
    (lambda t: t.replace("order = 5", 'order = "5"'), "whole number"),
    (lambda t: t.replace('notes = ["n"]', "notes = 3"), "list of strings"),
    (lambda t: t.replace('requirements = "nothing"', "requirements = 1"), "must be text"),
    (lambda t: t.replace("[test]\nrequires", "[test]\nnope = 1\nrequires"), r"\[test\] has unknown keys"),
    (lambda t: t.replace('command = ["{python}"', 'command = [1, "{python}"'), "list of strings"),
    (lambda t: t.replace('check = ["x", "{root}"]\n', ""), "both 'write' and 'check'"),
    (lambda t: t.replace("pattern = '^v(\\\\S+)'", "pattern = '^v\\\\S+'"), "capture group"),
    (lambda t: t.replace("pattern = '^v(\\\\S+)'", "pattern = '(['"), "regular expression"),
    (lambda t: t.replace("[[version]]", "[version]"), r"\[\[version\]\] must be an array"),
    (lambda t: t.replace('where = "any"', 'where = "cloud"'), "where must be"),
    (lambda t: t.replace('steps = [{ label = "do", code = "it {path}" }]', "steps = []"), "at least one step"),
    (lambda t: t.replace('{ label = "do", code = "it {path}" }', '{ label = "do" }'), "step 1"),
    (lambda t: t.replace('example = "ex.txt"', 'example = "gone.txt"'), "not found"),
    (lambda t: t.replace("[sdk]\ncopy", "[sdk]\nfallback_copy = 3\ncopy"), r"\[sdk\].fallback_copy"),
    (lambda t: t.replace("[crosslang]", "crosslang = 1\n[x]"), "must be a table|unknown keys"),
    (lambda t: t + '\n[docs]\npages = ["reference/nowhere.md"]\n', r"docs/reference/nowhere.md doesn't exist"),
    (lambda t: t + '\n[docs]\npages = "reference/matlab.md"\n', r"\[docs\].pages must be"),
    (lambda t: t + '\n[docs]\nfiles = ["x"]\n', r"\[docs\] has unknown keys"),
])
def test_manifest_errors(languages, tmp_path, change, match):
    text = change(GOOD.format(id="demo"))
    d = make_lang(tmp_path, "demo", text)
    with pytest.raises(languages.ManifestError, match=match):
        languages.load(d)


def test_manifest_missing_and_invalid_toml(languages, tmp_path):
    (tmp_path / "none").mkdir()
    with pytest.raises(languages.ManifestError, match="missing"):
        languages.load(tmp_path / "none")
    d = make_lang(tmp_path, "broken", "id = [")
    with pytest.raises(languages.ManifestError, match="invalid TOML"):
        languages.load(d)


def test_real_manifests_are_valid(languages):
    ids = [lang.id for lang in languages.discover()]
    assert ids == ["python", "matlab", "julia"]
    # each language names its docs pages (its Reference), which exist (checked by load)
    assert all(lang.section("docs").get("pages") for lang in languages.discover())


# ---- check_versions.py ---------------------------------------------------------------------------


def test_check_versions_on_the_repository(load_module, capsys):
    cv = load_module("scripts/check_versions.py")
    assert cv.main() == 0
    version = capsys.readouterr().out.strip()
    assert re.fullmatch(r"\d+\.\d+\.\d+(-dev)?", version) and cv.release_version() == version
    assert cv.spec_version() == "3.0"


def test_check_versions_reports_a_mismatch(load_module, monkeypatch, capsys):
    cv = load_module("scripts/check_versions.py")
    names = [where for where, _, _ in cv.version_locations()]
    release = dict.fromkeys(names, "1.0.0")
    release[names[0]], release[names[1]] = "1.0.1", None
    monkeypatch.setattr(cv, "collect", lambda repo=None: (release, {"x": "1.0"}))
    assert cv.main() == 1
    err = capsys.readouterr().err
    assert "1.0.1" in err and "None" in err
    with pytest.raises(cv.VersionError, match="differ"):
        cv.release_version()
    monkeypatch.setattr(cv, "collect", lambda repo=None: (dict.fromkeys(names, "1.0.0"), {"x": "9.9"}))
    assert cv.main() == 1 and "format versions differ" in capsys.readouterr().err


# ---- mkdocs_hooks.py ----------------------------------------------------------------------------


@pytest.fixture(scope="module")
def hooks(load_module):
    pytest.importorskip("mkdocs")
    return load_module("scripts/mkdocs_hooks.py")


def test_style_table(hooks):
    table = hooks.style_table("BarsChoices")
    lines = table.splitlines()
    assert lines[0].startswith("| Setting | Type | Default | Allowed | Meaning |")
    assert any(line.startswith("| `width` | number | `0.8` | > 0, ≤ 1 |") for line in lines)
    own = hooks.style_table("LbdChoices")
    assert "group" in own and "*LegendChoices*" in own
    q = hooks.style_table("QuantityStyle")
    assert "`prefix`" in q and "text or empty" in q and "| `cmap` | colour map or empty |" in q
    label = hooks.style_table("LabelChoices")
    assert "`auto_prefix`" in label and "`paren`, `bracket`, `slash`" in label
    assert "| `cmap_signed` | colour map | `\"RdBu_r\"` |" in hooks.style_table("MatrixChoices")
    assert "| `rcparams` | object | LBD's built-in style |" in hooks.style_table("Style")


def test_the_rcparams_table_is_the_catalogue(hooks):
    """Every rcParam is in the table: those a style may set with their help, the others with why."""
    import matplotlib

    from lbd.plot import rcparams as rcp

    table = hooks.rcparams_table()
    for key in matplotlib.rcParams:
        assert f"| `{key}` |" in table, key
    lw = next(line for line in table.splitlines() if line.startswith("| `lines.linewidth` |"))
    assert "`1.5`" in lw and "`1.0`" in lw and rcp.rcparam_help("lines.linewidth").split()[0] in lw
    hooks_row = next(line for line in table.splitlines() if line.startswith("| `figure.hooks` |"))
    assert "run programs" in hooks_row
    assert "### `axes`" in table and "### Not in a style" in table


def test_the_calls_and_set_by_lbd_tables(hooks):
    from lbd.plot.style import CALLS

    calls = hooks.calls_table()
    assert all(f"| `{name}` |" in calls for name in CALLS)
    lbd_sets = hooks.set_by_lbd_table()
    assert "| Matrix | " in lbd_sets and "`axes.xlim`" in lbd_sets and "`rcparams.legend.loc`" in lbd_sets


@pytest.mark.parametrize("name", ["Nope", "StyleError", "MM"])
def test_style_table_unknown_model(hooks, name):
    with pytest.raises(ValueError, match="not a style model"):
        hooks.style_table(name)


def test_on_page_markdown_replaces_only_outside_code(hooks):
    md = ('a\n\n{{ style_table("ColorbarChoices") }}\n\n{{ calls_table() }}\n\n'
          'Use `{{ style_table("NewModel") }}` in a page.')
    out = hooks.on_page_markdown(md, page=None, config=None, files=None)
    assert "| `visible` |" in out and "| `scatter` |" in out and '`{{ style_table("NewModel") }}`' in out
    assert hooks.on_page_markdown("plain", page=None, config=None, files=None) == "plain"


def test_on_config_sets_the_version(hooks):
    config = {"site_name": "LBD", "extra": {}}
    hooks.on_config(config)
    assert re.fullmatch(r"LBD \d+\.\d+\.\d+(-dev)?", config["site_name"]) and config["extra"]["version"]


def test_only_the_published_site_asks_github(hooks, monkeypatch):
    """F-308: the theme's repository widget asks api.github.com on every page; the Help inside the
    viewer must never go online by itself, so there it is a plain link (no widget's attribute)."""
    widget = '<a href="https://github.com/x/y" class="md-source" data-md-component="source">'

    def built(publish):
        if publish:
            monkeypatch.setenv("LBD_DOCS_PUBLISH", "1")
        else:
            monkeypatch.delenv("LBD_DOCS_PUBLISH", raising=False)
        config = {"site_name": "LBD", "extra": {}, "repo_url": "https://github.com/x/y",
                  "repo_name": "x/y", "edit_uri": "edit/main/docs/"}
        return hooks.on_config(config), hooks.on_post_template(widget, "404.html", config)

    config, link = built(False)
    assert config["repo_url"] == "https://github.com/x/y" and config["edit_uri"] is None
    assert link == '<a href="https://github.com/x/y" class="md-source">'
    config, link = built(True)
    assert config["edit_uri"] == "edit/main/docs/" and link == widget


def test_the_viewers_help_links_the_repository_without_asking_it(tmp_path):
    """F-308: every page of the site as the viewer ships it has the header's GitHub link, but not
    as the theme's widget (which asks api.github.com), and no edit links."""
    import os
    import sys

    repo = Path(__file__).resolve().parents[2]
    env = {k: v for k, v in os.environ.items() if k != "LBD_DOCS_PUBLISH"}
    env["NO_MKDOCS_2_WARNING"] = "1"
    r = subprocess.run([sys.executable, "-m", "mkdocs", "build", "-q", "-d", str(tmp_path / "site")],
                       cwd=repo, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    for name in ("index.html", "404.html", "getting-started/install.html"):
        page = (tmp_path / "site" / name).read_text(encoding="utf-8")
        assert 'href="https://github.com/patrick-csliu/lbd" title=' in page, name
        assert 'data-md-component="source"' not in page and "/edit/main/" not in page, name


def test_release_version_mismatch_warns_and_shows_dev(hooks, monkeypatch, caplog):
    import importlib.util

    real = importlib.util.module_from_spec

    def fake_module(spec):
        mod = real(spec)
        orig_exec = spec.loader.exec_module

        def exec_module(m):
            orig_exec(m)

            def boom():
                raise m.VersionError("release versions differ")
            m.release_version = boom
        spec.loader.exec_module = exec_module
        return mod

    monkeypatch.setattr(importlib.util, "module_from_spec", fake_module)
    with caplog.at_level("WARNING"):
        assert hooks._release_version() == "dev"
    assert "differ" in caplog.text


def test_a_moved_pages_stub_sends_each_old_section_to_its_new_place(hooks, monkeypatch, tmp_path, caplog):
    """Plan 25 re-test: an old page split over two pages keeps its #anchors; others go on unchanged."""
    (tmp_path / "viewer").mkdir()
    (tmp_path / "viewer/new.html").write_text('<h2 id="a">A</h2>', encoding="utf-8")
    (tmp_path / "viewer/other.html").write_text('<h2 id="b">B</h2>', encoding="utf-8")
    monkeypatch.setattr(hooks, "_REDIRECTS", {"pages": {"viewer/old.html": "viewer/new.html"},
                                              "anchors": {"viewer/old.html#b": "viewer/other.html#b"}})
    with caplog.at_level("WARNING"):
        hooks.on_post_build({"site_dir": str(tmp_path)})
    assert not caplog.text
    stub = (tmp_path / "viewer/old.html").read_text(encoding="utf-8")
    assert '"b": "other.html#b"' in stub and '"new.html"+location.hash' in stub


# ---- check_doc_examples.py ----------------------------------------------------------------------


@pytest.fixture(scope="module")
def doccheck(load_module):
    return load_module("scripts/check_doc_examples.py")


def test_extract_blocks(doccheck, tmp_path, monkeypatch):
    page = tmp_path / "p.md"
    page.write_text('''# T

```python
a = 1
```

<!-- no-check -->
```python
skipped = True
```

talk about no-check here
```python
b = 2
```

=== "Python"

    ```python
    c = 3
    ```

```julia
x = 1
```
''', encoding="utf-8")
    monkeypatch.setattr(doccheck, "doc_files", lambda: [page])
    monkeypatch.setattr(doccheck, "REPO", tmp_path)
    blocks = doccheck.extract("python")
    assert [b["code"].strip() for b in blocks] == ["a = 1", "b = 2", "c = 3"]
    assert blocks[0]["where"] == "p.md:3"
    assert [b["code"].strip() for b in doccheck.extract("julia")] == ["x = 1"]


def test_an_example_plugins_readme_is_checked_with_its_code(doccheck):
    """Review A9: examples/plugins/*/README.md are doc files; their blocks import the plugin's code
    (its src folder on the path), and a manifest part naming a setting it doesn't show is fine."""
    readme = REPO / "examples" / "plugins" / "lbd-fit" / "README.md"
    assert readme in doccheck.doc_files()
    fit = [b for b in doccheck.extract("python") if b["where"].startswith("examples/plugins/lbd-fit/README.md")]
    assert fit and all(b["path"] == [str(readme.parent / "src")] for b in fit)
    part = ('[[contributions.analyses]]\nname = "fit"\ntitle = "Fit"\nfunction = "m:fit"\noffered_on = ["curve"]\n'
            '[contributions.analyses.parameters.model]\ntype = "string"\ntitle = "Model"\n'
            'x-lbd-choices-from = "scripts"\noneOf = [{ const = "line", title = "Line" }]\ndefault = "line"\n')
    assert doccheck.manifest_problems(part, "p.md:1") == []


def test_run_lang_requires_the_summary_line(doccheck, monkeypatch):
    class R:
        returncode = 0
        stdout = "ok  a\n"
        stderr = ""

    monkeypatch.setattr(doccheck.subprocess, "run", lambda *a, **k: R())
    status, out = doccheck.run_lang("python", [], verbose=False)
    assert status == "FAILED" and "summary line" in out
    R.stdout = "ok  a\n1/1 ok\n"
    assert doccheck.run_lang("python", [], verbose=False)[0] == "passed"
    R.stdout = "FAIL a x\n0/1 ok\n"
    assert doccheck.run_lang("python", [], verbose=False)[0] == "FAILED"


def test_run_lang_skips_missing_programs(doccheck, monkeypatch):
    monkeypatch.setattr(doccheck.shutil, "which", lambda name: None)
    assert doccheck.run_lang("matlab", [], verbose=False)[0] == "skipped"
    assert doccheck.run_lang("julia", [], verbose=False)[0] == "skipped"


def test_toml_blocks_are_checked_as_plugin_manifests(doccheck):
    """A manifest, or a part of one, in the docs is read as LBD reads a plugin (plan 30d review)."""
    part = '[[contributions.commands]]\nname = "hello"\ntitle = "Say hello"\nfunction = "m:hello"\n'
    assert doccheck.manifest_problems(part, "p.md:1") == []
    wrong = doccheck.manifest_problems(part + 'acepts = "everything"\n', "p.md:1")
    assert wrong and "unknown key 'acepts'" in wrong[0]
    # what a part leaves out (a converter of the same plugin) is not its problem
    action = '[[contributions.file_actions]]\nname = "c"\ntitle = "Convert"\nconverter = "table"\n'
    assert doccheck.manifest_problems(action, "p.md:1") == []
    assert doccheck.manifest_problems('[project]\nname = "x"\n', "p.md:1") is None        # TOML, not a manifest
    assert "not valid TOML" in doccheck.manifest_problems("[[contributions.commands]\n", "p.md:1")[0]
    status, out = doccheck.check_toml([{"where": "p.md:1", "code": part + "on = 3\n"}], verbose=False)
    assert status == "FAILED" and "FAIL p.md:1" in out and "0/1 ok" in out


def test_doc_examples_python_pass():
    r = subprocess.run([__import__("sys").executable, str(REPO / "scripts/check_doc_examples.py"), "--lang", "python"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert r.returncode == 0, r.stdout + r.stderr


# ---- test_all.py --------------------------------------------------------------------------------


def test_test_all_summary(load_module, monkeypatch, capsys):
    ta = load_module("scripts/test_all.py")

    class R:
        def __init__(self, code):
            self.returncode, self.stdout, self.stderr = code, "out", ""

    monkeypatch.setattr(ta, "run", lambda cmd, cwd, env=None: R(0))
    monkeypatch.setattr(ta.shutil, "which", lambda name: None)
    langs = ta.discover()
    for lang in langs:
        monkeypatch.setattr(type(lang), "run", lambda self, cmd, **kw: R(0))
    monkeypatch.setattr(type(langs[0]), "missing_tool", lambda self, section: None)
    made = []                                             # never into the repository from a test
    monkeypatch.setattr(ta, "make_example_files", lambda: made.append(1))
    assert ta.main(["--fast"]) == 0
    assert made == [1]                    # the language tests read examples/data: made once, first
    out = capsys.readouterr().out
    assert "skipped" in out and "PASSED, but" in out      # web type check skipped without npm
    monkeypatch.setattr(ta, "run", lambda cmd, cwd, env=None: R(1))
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    assert ta.main(["--fast"]) == 1
    out = capsys.readouterr().out
    assert "SUITE(S) FAILED" in out and "::error" not in out


def test_test_all_reruns_a_failed_test_by_its_whole_id(load_module, tmp_path):
    """Plan 35 §20, P-7: a failed test whose parameter holds a space (or " - ") is run again by its
    whole id, as pytest's `-rf` line gives it; cut at the first space, pytest wouldn't find it."""
    ta = load_module("scripts/test_all.py")
    assert ta.failed_test_ids("x\nFAILED a.py::t[one two] - AssertionError: no\nFAILED a.py::u\n"
                              "FAILED a.py::v[a - b] - assert 1 == 2\nERROR b.py - boom\n") == [
        "a.py::t[one two]", "a.py::u", "a.py::v[a - b]"]
    (tmp_path / "test_spaces.py").write_text(
        "import pytest\n\n"
        "@pytest.mark.parametrize('v', ['one two', 'a - b'], ids=['one two', 'a - b'])\n"
        "def test_fails(v):\n    assert v == 'never'\n", encoding="utf-8")
    first = subprocess.run([__import__("sys").executable, "-m", "pytest", "-q", "-rf", "-p", "no:cacheprovider",
                            "test_spaces.py"], cwd=tmp_path, capture_output=True, text=True)
    ids = ta.failed_test_ids(first.stdout)
    assert ids == ["test_spaces.py::test_fails[one two]", "test_spaces.py::test_fails[a - b]"], first.stdout
    again = subprocess.run([__import__("sys").executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                            "--collect-only", *ids], cwd=tmp_path, capture_output=True, text=True)
    assert again.returncode == 0 and "2 tests collected" in again.stdout, again.stdout + again.stderr


def test_test_all_checks_the_demo_and_every_example_plugin(load_module, monkeypatch):
    """Plan 30g: the plugins suite runs `lbd plugin check` on the demo and every example, and fails
    when one check fails."""
    import subprocess

    ta = load_module("scripts/test_all.py")
    names = [p.name for p in ta.plugin_projects()]
    assert names[0] == "lbd-demo" and {"lbd-fit", "lbd-hello", "lbd-textdata"} <= set(names[1:])
    ran = []

    def fake(cmd, cwd, env=None, limit=None):
        ran.append(cmd[1:5])
        code = 1 if cmd[-1].endswith("lbd-fit") else 0
        return subprocess.CompletedProcess(cmd, code, f"checked {cmd[-1]}", "")

    monkeypatch.setattr(ta, "run", fake)
    status, out = ta.plugin_checks()
    assert status == "FAILED" and len(ran) == len(names) and ran[0] == ["-m", "lbd.cli", "plugin", "check"]
    assert "lbd plugin check examples/plugins/lbd-fit:" in out


def test_test_all_stops_a_command_that_hangs(load_module, tmp_path):
    """F-109: a suite's command still running after the limit is ended with what it started, and
    what it printed so far is kept, with a line saying why it stopped."""
    import sys
    import time

    ta = load_module("scripts/test_all.py")
    child = ("import subprocess, sys, time; print('started', flush=True); "
             "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); time.sleep(60)")
    t = time.monotonic()
    r = ta.run([sys.executable, "-c", child], tmp_path, limit=3)
    assert time.monotonic() - t < 30
    assert r.returncode == -9
    assert "started" in r.stdout
    assert "stopped after" in r.stderr and "--suite-limit" in r.stderr
    ok = ta.run([sys.executable, "-c", "print('fine')"], tmp_path, limit=30)
    assert ok.returncode == 0 and ok.stdout.strip() == "fine"


def test_test_all_annotates_failures_on_github(load_module, monkeypatch, capsys):
    ta = load_module("scripts/test_all.py")

    class R:
        returncode, stdout, stderr = 1, "line 1\n50% done, a: b\n", ""

    monkeypatch.setattr(ta, "run", lambda cmd, cwd, env=None: R())
    monkeypatch.setattr(ta.shutil, "which", lambda name: None)
    langs = ta.discover()
    for lang in langs:
        monkeypatch.setattr(type(lang), "run", lambda self, cmd, **kw: R())
    monkeypatch.setattr(type(langs[0]), "missing_tool", lambda self, section: None)
    monkeypatch.setattr(ta, "make_example_files", lambda: None)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    assert ta.main(["--fast", "--workers", "1"]) == 1
    errors = [l for l in capsys.readouterr().out.splitlines() if l.startswith("::error")]
    assert errors and all("%0A" in e for e in errors)                  # one line per annotation
    assert "::error title=Viewer tests failed::line 1%0A50%25 done, a: b" in errors


def test_test_all_runs_the_benchmark_only_when_needed(load_module, monkeypatch, capsys):
    ta = load_module("scripts/test_all.py")
    bench = load_module("scripts/benchmark_explore.py")
    ran = []

    class R:
        returncode, stdout, stderr = 0, "", ""

    def run(cmd, cwd, env=None):
        ran.append(" ".join(map(str, cmd)))
        return R()

    monkeypatch.setattr(ta, "run", run)
    monkeypatch.setattr(ta.shutil, "which", lambda name: None)
    monkeypatch.setattr(ta, "discover", lambda: [])
    monkeypatch.setattr(ta, "_e2e_missing", lambda: "not here")
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setattr(bench, "why_run", lambda: None)               # drawing code unchanged
    assert ta.main([]) == 0
    assert not any("benchmark_explore" in c for c in ran) and "not needed" in capsys.readouterr().out
    assert ta.main(["--fast", "--perf"]) == 0                          # asked for: runs anyway
    assert any("benchmark_explore" in c for c in ran)
    ran.clear()
    monkeypatch.setattr(bench, "why_run", lambda: "drawing code changed")
    assert ta.main(["--fast"]) == 0                                    # --fast never runs it
    assert not any("benchmark_explore" in c for c in ran)
    assert ta.main([]) == 0
    assert any("benchmark_explore" in c for c in ran)
    ran.clear()
    monkeypatch.setenv("GITHUB_ACTIONS", "true")                       # shared machines: never
    ta.main(["--perf"])
    assert not any("benchmark_explore" in c for c in ran)


def test_benchmark_baseline_is_this_computers_recent_passed_runs(load_module):
    bench = load_module("scripts/benchmark_explore.py")

    def run(t, passed=True, accepted=False):
        return {"times": {"full view": t}, "passed": passed, "accepted": accepted}

    runs = [run(500), run(100), run(110), run(999, passed=False), run(90), run(100), run(105), run(95)]
    assert bench.baseline(runs) == {"full view": 100}      # the last 5 passed; the failed one left out
    runs.append(run(200, passed=False, accepted=True))     # a wanted slowdown, accepted
    assert bench.baseline(runs) == {"full view": 200}
    assert bench.baseline([]) == {}


def test_benchmark_runs_when_drawing_code_changed(load_module, monkeypatch, tmp_path):
    bench = load_module("scripts/benchmark_explore.py")
    monkeypatch.setattr(bench, "HISTORY", tmp_path / "explore.jsonl")
    assert bench.why_run() == "no earlier run on this computer"
    other = {"machine": "another computer", "commit": "abc", "times": {}}
    bench.HISTORY.write_text(json.dumps(other) + "\n", encoding="utf-8")
    assert bench.why_run() == "no earlier run on this computer"        # other computers don't count
    here = {"machine": bench.machine(), "commit": "abc", "times": {}}
    bench.HISTORY.write_text(json.dumps(other) + "\n" + json.dumps(here) + "\n", encoding="utf-8")
    answers = {"cat-file": "", "diff": "", "ls-files": ""}
    monkeypatch.setattr(bench, "git", lambda *args: answers[args[0]])
    assert bench.why_run() is None
    answers["diff"] = "viewer/src/lbd_viewer/explore.py"
    assert "explore.py" in bench.why_run()
    answers["diff"], answers["ls-files"] = "", "languages/python/src/lbd/plot/new.py"   # a new file
    assert "new.py" in bench.why_run()
    answers["cat-file"] = None                                         # e.g. after a rebase
    assert bench.why_run() == "the last run's commit is unknown here"


# ---- crosslang runner ----------------------------------------------------------------------------


def test_run_all_unknown_language(load_module, capsys):
    ra = load_module("tests/crosslang/run_all.py")
    assert ra.main(["--only", "cobol"]) == 2
    assert "unknown language" in capsys.readouterr().err


def test_run_all_nothing_to_test(load_module, monkeypatch, capsys):
    ra = load_module("tests/crosslang/run_all.py")
    for lang in ra.discover():
        monkeypatch.setattr(type(lang), "missing_tool", lambda self, section: "tool")
    assert ra.main([]) == 1
    assert "all skipped" in capsys.readouterr().err


def test_run_all_python_only(load_module, capsys):
    ra = load_module("tests/crosslang/run_all.py")
    assert ra.main(["--only", "python"]) == 0
    assert "ALL OK (1 languages" in capsys.readouterr().out


# ---- GitHub workflows ----------------------------------------------------------------------------


def test_docs_site_is_published_from_releases_only():
    """The public documentation matches the version people download: built from a release's tag
    (or a tag entered by hand), in strict mode; pushes to main never publish it."""
    yaml = pytest.importorskip("yaml")
    wf = yaml.safe_load((REPO / ".github/workflows/docs.yml").read_text(encoding="utf-8"))
    triggers = wf[True]                          # YAML 1.1 reads the key `on` as True
    assert set(triggers) == {"release", "workflow_dispatch"}
    assert triggers["release"]["types"] == ["published"]
    steps = wf["jobs"]["build"]["steps"]
    checkout = next(s for s in steps if s.get("uses", "").startswith("actions/checkout"))
    assert checkout["with"]["ref"] == "${{ steps.tag.outputs.tag }}"
    assert any("mkdocs build --strict" in s.get("run", "") for s in steps)
    # Inputs reach the script as variables, never pasted into it (script injection).
    assert not any("${{" in s.get("run", "") for s in steps)
    assert re.search(r"^site_url: https://patrick-csliu\.github\.io/lbd/", (REPO / "mkdocs.yml").read_text(encoding="utf-8"), re.M)


def test_test_all_runs_what_a_change_affects(load_module):
    ta = load_module("scripts/test_all.py")
    every = {"python", "matlab", "julia", "viewer", "tools", "web", "docs", "examples", "crosslang", "e2e"}
    langs = ["python", "matlab", "julia"]

    def picked(*paths):
        return sorted(ta.affected(list(paths), every, langs))

    assert picked("languages/matlab/+lbd/Dataset.m") == ["crosslang", "examples", "matlab"]
    assert picked("languages/julia/crosslang/check.jl") == ["crosslang"]
    assert picked("tests/crosslang/README.md") == ["crosslang", "docs"]           # included in the docs
    assert {"viewer", "e2e", "tools"} <= set(picked("languages/python/src/lbd/io.py"))   # the viewer is built on it
    assert picked("viewer/web/src/App.tsx") == ["e2e", "web"]
    assert picked("docs/matlab.md") == ["docs", "examples"]
    assert picked("planning/plans/x.md", "CLAUDE.md") == []
    assert picked("something/new.txt") == sorted(every)                  # not known: everything
    assert picked("viewer/src/lbd_viewer/server.py", "spec/LBD-v1.md") == ["docs", "e2e", "viewer"]
    # the language tests read the files make_examples.py writes
    assert picked("examples/make_examples.py") == ["julia", "matlab", "python", "tools", "viewer"]


def test_test_all_runs_the_oracles_and_the_random_runs_when_their_ground_changes(load_module):
    ta = load_module("scripts/test_all.py")
    every = {"python", "viewer", "oracles", "tools", "e2e", "random", "docs", "examples", "crosslang", "safety"}

    def picked(*paths):
        return sorted(ta.affected(list(paths), every, ["python"]))

    assert picked("tests/oracles/test_outputs.py") == ["oracles"]
    assert "oracles" in picked("viewer/src/lbd_viewer/server.py")
    assert "oracles" in picked("languages/python/src/lbd/plot/render.py")
    assert picked("viewer/tests/e2e/random_walk.py") == ["random"]
    assert picked("viewer/tests/e2e/test_random_figure_e2e.py") == ["random"]
    assert "random" not in picked("viewer/src/lbd_viewer/server.py")       # minutes of browsers: --perf runs them


def test_test_all_only_and_side_by_side(load_module, monkeypatch, capsys):
    ta = load_module("scripts/test_all.py")
    ran = []

    class R:
        returncode, stdout, stderr = 0, "", ""

    def run(cmd, cwd, env=None):
        ran.append(" ".join(map(str, cmd)))
        return R()

    monkeypatch.setattr(ta, "run", run)
    monkeypatch.setattr(ta.shutil, "which", lambda name: None)
    monkeypatch.setattr(ta, "discover", lambda: [])
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    assert ta.main(["--only", "docs", "tools", "--jobs", "4", "--workers", "1"]) == 0
    out = capsys.readouterr().out
    assert "Docs build (strict)" in out and "Script and packaging tests" in out and "Viewer tests" not in out
    assert "PASSED (2 of" in out and len(ran) == 2
    with pytest.raises(SystemExit):
        ta.main(["--only", "nonsense"])
    ran.clear()
    # one after the other: the same suites (viewer, oracles, tools, plugins, docs, examples, and
    # docs-check's build and check; web has no npm here), and plugins' `lbd plugin check` on each plugin
    assert ta.main(["--fast", "--jobs", "1", "--workers", "1"]) == 0 and len(ran) == 8 + len(ta.plugin_projects())


def test_test_all_reruns_viewer_tests_that_failed_side_by_side(load_module, monkeypatch, capsys):
    ta = load_module("scripts/test_all.py")
    calls = []

    class R:
        def __init__(self, code, out=""):
            self.returncode, self.stdout, self.stderr = code, out, ""

    envs = []

    def run(cmd, cwd, env=None):
        calls.append(cmd)
        if "viewer/tests/e2e/test_x.py::test_slow" in cmd:
            envs.append(env)
            return R(0)                                    # alone, by name: passes
        if "viewer/tests/e2e" in cmd:
            return R(1, "FAILED viewer/tests/e2e/test_x.py::test_slow - timeout\n")
        return R(0)

    monkeypatch.setattr(ta, "run", run)
    monkeypatch.setattr(ta.shutil, "which", lambda name: None)
    monkeypatch.setattr(ta, "discover", lambda: [])
    monkeypatch.setattr(ta, "_e2e_missing", lambda: "")
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    assert ta.main(["--only", "e2e"]) == 0
    out = capsys.readouterr().out
    assert "test_slow failed side by side, passed alone" in out
    alone = [c for c in calls if "viewer/tests/e2e/test_x.py::test_slow" in c]
    assert alone and "--lf" not in alone[0] and "viewer/tests/e2e" not in alone[0]   # that test only, not the suite
    # a shard's failures run again without the shard (it would deselect them)
    assert ta.main(["--only", "e2e", "--shard", "1/2"]) == 0
    assert envs[-1] is None or "LBD_SHARD" not in envs[-1]


def test_old_docs_addresses_are_sent_on(hooks, tmp_path, monkeypatch, caplog):
    """Plan 25: a moved page gets a small page at its old address; a section moved off a page
    that still exists is sent on by its #anchor; a target that doesn't exist fails the build."""
    tables = tmp_path / "redirects"
    tables.mkdir()
    (tables / "a.yml").write_text("pages:\n  old.html: new/page.html\n"
                                  "anchors:\n  keep.html#gone: new/page.html#here\n", encoding="utf-8")
    monkeypatch.setattr(hooks, "REDIRECTS_DIR", tables)
    hooks._REDIRECTS.clear()
    hooks._REDIRECTS.update(hooks._read_redirects())
    site = tmp_path / "site"
    (site / "new").mkdir(parents=True)
    (site / "new" / "page.html").write_text('<h2 id="here">Here</h2>', encoding="utf-8")
    (site / "keep.html").write_text("<html><head></head></html>", encoding="utf-8")
    hooks.on_post_build({"site_dir": str(site)})
    stub = (site / "old.html").read_text(encoding="utf-8")
    assert 'url=new/page.html"' in stub and "location.hash" in stub      # keeps the old #anchor
    page = type("P", (), {"file": type("F", (), {"dest_uri": "keep.html"})()})()
    sent = hooks.on_post_page("<html><head></head></html>", page, {})
    assert '"gone": "new/page.html#here"' in sent
    assert not caplog.records
    # a section of a moved page can go elsewhere than the page: its stub sends it there
    (tables / "a.yml").write_text("pages:\n  old.html: keep.html\n"
                                  "anchors:\n  old.html#here: new/page.html#here\n", encoding="utf-8")
    hooks._REDIRECTS.clear()
    hooks._REDIRECTS.update(hooks._read_redirects())
    (site / "old.html").unlink()
    hooks.on_post_build({"site_dir": str(site)})
    stub = (site / "old.html").read_text(encoding="utf-8")
    assert '{"here": "new/page.html#here"}' in stub and 'location.replace(m[a]||("keep.html"+location.hash))' in stub
    assert not caplog.records
    (site / "old.html").unlink()
    (tables / "a.yml").write_text("pages:\n  old.html: new/page.html\n"
                                  "anchors:\n  keep.html#gone: new/page.html#here\n", encoding="utf-8")
    (tables / "a.yml").write_text("anchors:\n  keep.html#gone: new/page.html#nowhere\n", encoding="utf-8")
    hooks._REDIRECTS.clear()
    hooks._REDIRECTS.update(hooks._read_redirects())
    hooks.on_post_build({"site_dir": str(site)})
    assert any("has no section #nowhere" in r.getMessage() for r in caplog.records)
