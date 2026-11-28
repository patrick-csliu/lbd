"""The docs check (scripts/check_docs.py): each check fails on the mistake it is there for.

Most tests give a check a small made-up docs set, UI folder or code, so they don't depend on
today's pages; one runs the whole check on the repository and requires every collector to work.
"""

import argparse
from pathlib import Path

import pytest
from pydantic import BaseModel

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def cd(load_module):
    return load_module("scripts/check_docs.py")


@pytest.fixture
def allow(cd, tmp_path):
    return cd.Allow(tmp_path / "none.toml")


def names(findings):
    return [f.item for f in findings]


# ---- 1. coverage ----------------------------------------------------------------------------


def test_a_style_field_without_a_table_or_a_mention_is_a_gap(cd, allow):
    class Secret(BaseModel):
        shine: float = 1.0

    class Figure(BaseModel):
        width_mm: float = 80.0

    class Style(BaseModel):
        figure: Figure = Figure()
        secret: Secret = Secret()

    docs = cd.Docs({"styles/settings.md": '{{ style_table("Figure") }}'})
    items = cd.style_items(docs, Style)
    gaps = cd.gaps_of(items, allow)
    assert names(gaps) == ["secret.shine"]
    assert 'style_table("Secret")' in gaps[0].fix and "styles/settings.md" in gaps[0].fix
    assert "lbd.plot.style.Secret.shine" in gaps[0].where
    # named on a styles page: documented
    docs = cd.Docs({"styles/settings.md": '{{ style_table("Figure") }}\n`shine`: how much it shines.'})
    assert cd.gaps_of(cd.style_items(docs, Style), allow) == []


def test_the_real_style_is_documented_by_its_tables(cd, allow):
    """Every group of the Style model has a table on a page: a new field is documented by construction."""
    docs = cd.load_docs()
    gaps = cd.gaps_of(cd.style_items(docs), allow)
    assert gaps == [], [g.item for g in gaps]


def test_the_style_catalogue_is_covered_by_its_tables_or_by_name(cd, allow):
    """Every rcParam a style may set and every call of `kwargs`: by {{ rcparams_table() }} /
    {{ calls_table() }} on a styles/ page, else each named there."""
    docs = cd.Docs({"styles/settings.md": "`lines.linewidth` and `kwargs.scatter`"})
    names_ = names(cd.gaps_of(cd.style_catalogue_items(docs), allow))
    assert "rcparams.font.size" in names_ and "kwargs.colorbar" in names_
    assert "rcparams.lines.linewidth" not in names_ and "kwargs.scatter" not in names_
    assert "rcparams.text.usetex" not in names_                 # not allowed in a style: not an item
    docs = cd.Docs({"styles/rcparams.md": "{{ rcparams_table() }}", "styles/settings.md": "{{ calls_table() }}"})
    assert cd.gaps_of(cd.style_catalogue_items(docs), allow) == []
    # a table in a code example doesn't count
    docs = cd.Docs({"styles/settings.md": "```\n{{ calls_table() }}\n```"})
    assert "kwargs.scatter" in names(cd.gaps_of(cd.style_catalogue_items(docs), allow))


def test_the_views_lists_and_each_types_own_choices_are_covered(cd, allow):
    """plot_items: PLOT_SPEC_KEYS, Kind.applies, each type's own choices (lbd.<type>), the view's
    lists (mappable, kwargs, the calls' targets) and Kind.set_by_lbd (by its table)."""
    docs = cd.Docs({"styles/plot-settings.md": "`kind` `numbers`"})
    gaps = names(cd.gaps_of(cd.plot_items(docs), allow))
    assert "lbd.matrix.digits" in gaps and "lbd.histogram.bins" in gaps and "lbd.heatmap.cells" in gaps
    assert "lbd.matrix.numbers" not in gaps and "lbd.bars.numbers" not in gaps
    assert "mappable: clim" in gaps and "kwargs: view_init" in gaps and "calls on: legend" in gaps
    assert "matrix: set by LBD axes.xlim" in gaps
    docs = cd.Docs({"styles/plot-settings.md": "{{ set_by_lbd_table() }}"})
    assert not any("set by LBD" in g for g in names(cd.gaps_of(cd.plot_items(docs), allow)))


def test_an_undocumented_cli_flag_is_a_gap(cd, allow):
    ap = argparse.ArgumentParser()
    ap.add_argument("--port")
    ap.add_argument("--secret-flag", action="store_true")
    docs = cd.Docs({"viewer/command-line.md": "| `--port N` | the port |"})
    gaps = cd.gaps_of(cd.cli_items(docs, ap), allow)
    assert names(gaps) == ["--secret-flag"]
    assert "viewer/command-line.md" in gaps[0].fix
    # a flag named on another page doesn't count: the command-line page lists them all
    docs = cd.Docs({"viewer/command-line.md": "`--port`", "viewer/index.md": "`--secret-flag`"})
    assert names(cd.gaps_of(cd.cli_items(docs, ap), allow)) == ["--secret-flag"]


def test_an_undocumented_route_and_a_route_the_code_lacks_are_both_gaps(cd, allow):
    server = '@app.get("/api/ping")\n@app.post("/api/secret/{name}")\n@app.get("/docs/{path:path}")\n'
    page = "| `GET /api/ping` | |\n| `GET /docs/...` | |\n| `DELETE /api/gone` | |\n"
    docs = cd.Docs({"developers/http-api.md": page})
    have, wrong = cd.route_items(docs, server)
    gaps = cd.gaps_of(have + wrong, allow)
    assert sorted(names(gaps)) == ["DELETE /api/gone", "POST /api/secret/{}"]
    assert any("server.py has no such route" in g.fix for g in gaps)
    # a page per area under developers/http-api counts too
    docs = cd.Docs({"developers/http-api/library.md": "`POST /api/secret/{name}`, `GET /api/ping`, `GET /docs/...`"})
    have, wrong = cd.route_items(docs, server)
    assert cd.gaps_of(have + wrong, allow) == []


def _matlab(tmp_path):
    pkg = tmp_path / "matlab" / "+lbd"
    pkg.mkdir(parents=True)
    (pkg / "load.m").write_text("function d = load(path)\nend\n", encoding="utf-8")
    (pkg / "secretFunction.m").write_text("function secretFunction()\nend\n", encoding="utf-8")
    return tmp_path / "matlab"


def test_an_undocumented_function_is_a_gap_on_its_languages_pages(cd, allow, tmp_path):
    lang = cd.Lang("matlab", "MATLAB", _matlab(tmp_path), ["reference/matlab.md"])
    docs = cd.Docs({"reference/matlab.md": "## lbd.load\nReads a file.",
                    "programs/save-and-read.md": "`lbd.secretFunction` is mentioned here, not on the reference"})
    items, failures = cd.language_items(docs, [lang])
    assert failures == []
    gaps = cd.gaps_of(items, allow)
    assert names(gaps) == ["lbd.secretFunction"]
    assert "reference/matlab.md" in gaps[0].fix and "[allow.matlab]" in gaps[0].fix
    # left out on purpose, with a reason
    allow.allow = {"matlab": {"lbd.secretFunction": "internal: used by the tests only"}}
    assert cd.gaps_of(items, allow) == []


def test_a_language_without_an_extractor_fails_never_skipped(cd, tmp_path):
    lang = cd.Lang("newlang", "NewLang", tmp_path, ["reference/newlang.md"])
    _, failures = cd.language_items(cd.Docs({"reference/newlang.md": ""}), [lang])
    assert len(failures) == 1 and "add an extractor" in failures[0].fix


def test_a_language_whose_docs_page_isnt_in_the_nav_fails(cd, tmp_path):
    lang = cd.Lang("matlab", "MATLAB", _matlab(tmp_path), ["matlab/reference.md"])
    _, failures = cd.language_items(cd.Docs({"reference/matlab.md": "lbd.load"}), [lang])
    assert any("matlab/reference.md" in f.item for f in failures)


def test_coverage_gaps_fail_only_with_the_flag(cd, monkeypatch):
    """Plan 25: gaps are printed until COVERAGE_FAILS is set; then they fail."""
    real = cd.cli_items

    def with_secret(docs, parser=None):
        return real(docs) + [cd.Item("cli", "--secret-flag", "cli.py", "viewer/command-line.md")]

    monkeypatch.setattr(cd, "cli_items", with_secret)
    off = cd.run(coverage_fails=False)
    on = cd.run(coverage_fails=True)
    assert "--secret-flag" in names(off.gaps) and "--secret-flag" not in names(off.failures)
    assert "--secret-flag" in names(on.failures)


# ---- 2. Help targets ------------------------------------------------------------------------


def _ui(tmp_path, text):
    ui = tmp_path / "src"
    ui.mkdir(exist_ok=True)
    (ui / "Thing.tsx").write_text(text, encoding="utf-8")
    return ui


def test_help_targets_must_exist_or_be_sent_on(cd, tmp_path):
    ui = _ui(tmp_path, 'const A = docsUrl("viewer/library.html", "copies");\n'
                       '<HelpLink page="viewer/explore.html" anchor="renamed" topic="x" />\n'
                       '<HelpLink page="old.html" topic="y" />\n'
                       "const B = docsUrl();\n")
    docs = tmp_path / "docs"
    (docs / "viewer").mkdir(parents=True)
    (docs / "index.md").write_text("# Home\n", encoding="utf-8")
    (docs / "viewer" / "library.md").write_text("# Library\n\n## Copies\n", encoding="utf-8")
    (docs / "viewer" / "explore.md").write_text("# Explore\n\n## The new name\n", encoding="utf-8")
    targets, bad = cd.help_targets(ui)
    assert bad == [] and len(targets) == 4
    fails = cd.check_help_targets(targets, cd.ids_from_sources(docs), {"pages": {}, "anchors": {}})
    assert sorted(names(fails)) == ["old.html", "viewer/explore.html#renamed"]
    sent_on = {"pages": {"old.html": "index.html"}, "anchors": {"viewer/explore.html#renamed": "viewer/explore.html#the-new-name"}}
    assert cd.check_help_targets(targets, cd.ids_from_sources(docs), sent_on) == []


def test_a_help_address_that_isnt_a_literal_fails(cd, tmp_path):
    ui = _ui(tmp_path, "const A = docsUrl(page);\n<HelpLink page={p} topic=\"x\" />\n")
    _, bad = cd.help_targets(ui)
    assert len(bad) == 2


def test_heading_ids_are_made_as_mkdocs_makes_them(cd):
    ids = cd.source_ids("# T\n\n## Save as CSV\n\n## Copies and the `same` measurement\n\n"
                        "## Save as CSV\n\n## Own id {#custom}\n\n```\n## not a heading\n```\n")
    assert {"save-as-csv", "save-as-csv_1", "copies-and-the-same-measurement", "custom"} <= ids
    assert "not-a-heading" not in ids


def test_todays_help_targets_open(cd):
    """The viewer's ? buttons on today's docs: every one opens (from the sources)."""
    targets, bad = cd.help_targets()
    assert bad == [] and len(targets) >= 9
    assert cd.check_help_targets(targets, cd.ids_from_sources(), cd.read_redirects()) == []


# ---- 3. UI names ----------------------------------------------------------------------------


UI_TEXT = """
export function Bar() {
  const n = 2;
  return (
    <div>
      <button title="Save the view into the file">Save view…</button>
      <button aria-label="Reset view"><Icon name="reset" /></button>
      <span>{`Move ${n} to Page ${n + 1}`}</span>
      <label>Look <select /></label>
      {menu([{ label: "Reset columns (order and widths)" }, { label: "Library" }, { label: "Previews" }])}
      <b>⚙</b>
    </div>
  );
}
"""


def test_bold_names_must_be_ui_names(cd, tmp_path, allow):
    ui = cd.UIText(_ui(tmp_path, UI_TEXT))
    page = ("Click **Save view** or ⟲ **Reset view** (**Ctrl+S**, **Shift+click**, **⌘,**). "
            "**Move 2 to Page 3** moves it. **Reset columns** puts them back. In **⚙ → Library → Previews** "
            "choose. **Look:** a choice. **Nowhere in the UI** is not a name. `**in code**` is code.\n"
            "```\n**in a block**\n```\n")
    docs = cd.Docs({"viewer/library.md": page, "developers/testing.md": "**Anything** goes here"})
    fails, files_of = cd.check_ui_names(docs, ui, allow)
    assert names(fails) == ["**Nowhere in the UI**"]
    assert fails[0].where == "viewer/library.md:1"
    assert {"Thing.tsx"} in files_of["viewer/library.md"]
    allow.allow = {"ui_names": {"viewer/library.md: Nowhere in the UI": "a test"}}
    assert cd.check_ui_names(docs, ui, allow)[0] == []


def test_keys_rule(cd):
    for k in ("Ctrl+S", "Ctrl + Shift + Z", "Shift+click", "⌘,", "F2", "Esc", "Page Up", "↑ ↓", "Ctrl+−"):
        assert cd.is_keys(k), k
    for k in ("Save", "S", "Look", "Reset view"):
        assert not cd.is_keys(k), k


# ---- 4. language tabs -----------------------------------------------------------------------


TABBED = '''# Save and read

Save a file and read it.

=== "Python"

    ```python
    lbd.save(d, "a.lbd")
    ```

=== "MATLAB"

    ```matlab
    d.save("a.lbd")
    ```
{more}
Then more text.
'''


def test_a_tabbed_page_missing_a_language_fails(cd, allow):
    langs = ["Python", "MATLAB", "Julia"]
    docs = cd.Docs({"examples/tasks/save.md": TABBED.format(more=""),
                    "programs/save.md": TABBED.format(more='\n=== "Julia"\n\n    Not in Julia: use `LBD.save`.\n'),
                    "programs/plot.md": "# Plot\n\nPython only: drawing is lbd.plot.\n\n```python\nlp.plot(d)\n```\n",
                    "programs/which.md": "# Which\n\n| Task | Python | MATLAB | Julia |\n|---|---|---|---|\n\n```\nx\n```\n",
                    "programs/words.md": "# Words\n\nNo code on this page.\n",
                    "examples/index.md": "# Examples\n\n```python\nx\n```\n",
                    "examples/own.md": "# Own\n\nA figure.\n\n```python\nx\n```\n",
                    "viewer/x.md": "```python\nnot a guide page\n```\n"})
    fails = cd.check_tabs(docs, langs, allow)
    assert sorted(f.where.split(":")[0] for f in fails) == ["examples/own.md", "examples/tasks/save.md"]
    assert "Julia" in next(f for f in fails if "save" in f.where).fix


# ---- 5. pictures ----------------------------------------------------------------------------


def test_a_missing_picture_fails(cd, tmp_path):
    (tmp_path / "viewer" / "img").mkdir(parents=True)
    (tmp_path / "viewer" / "img" / "here.png").write_bytes(b"png")
    docs = cd.Docs({"viewer/a.md": "![ok](img/here.png)\n\n![gone](img/gone.png)\n<img src=\"img/also-gone.svg\">\n"})
    assert sorted(names(cd.check_pictures(docs, tmp_path))) == ["img/also-gone.svg", "img/gone.png"]


# ---- the allow-list and the suite -----------------------------------------------------------


def test_allow_list_entries_need_a_reason_and_must_still_match(cd, tmp_path):
    f = tmp_path / "a.toml"
    f.write_text('[allow.cli]\n"--used" = "a reason"\n"--gone" = "a reason"\n"--why" = ""\n', encoding="utf-8")
    a = cd.Allow(f)
    assert a.has("cli", "--used") and a.has("cli", "--why")
    problems = a.problems({"cli"})
    assert sorted(p.item for p in problems) == ["[allow.cli] '--gone'", "[allow.cli] '--why'"]


def test_the_repositorys_allow_list_reads(cd):
    a = cd.Allow()
    assert a.targets.get("default") and all(str(r).strip() for t in a.allow.values() for r in t.values())


def test_every_collector_works_on_the_repository(cd):
    """On today's code and docs no collector breaks and every language has an extractor."""
    res = cd.run()
    broken = [f for f in res.failures if f.item == "the collector failed" or "extractor" in f.fix]
    assert broken == [], broken
    kinds = {g.check for g in res.gaps + res.failures}
    assert not any(k.startswith("allow-list") for k in kinds), [f for f in res.failures if f.check == "allow-list"]


def test_test_all_runs_the_docs_check_when_its_ground_changes(load_module):
    ta = load_module("scripts/test_all.py")
    every = {"python", "matlab", "viewer", "tools", "web", "docs", "examples", "docs-check", "e2e", "crosslang", "safety", "oracles"}

    def picked(path):
        return "docs-check" in ta.affected([path], every, ["python", "matlab"])

    for path in ("docs/viewer/library.md", "mkdocs.yml", "viewer/web/src/App.tsx", "languages/matlab/language.toml",
                 "languages/python/src/lbd/plot/style.py", "languages/matlab/+lbd/load.m",
                 "viewer/src/lbd_viewer/server.py", "viewer/src/lbd_viewer/config.py", "viewer/src/lbd_viewer/cli.py",
                 "scripts/check_docs.py", "scripts/check_docs.toml", "scripts/redirects/a.yml"):
        assert picked(path), path
    for path in ("viewer/src/lbd_viewer/pages.py", "languages/matlab/tests/test_x.m", "viewer/web/package.json"):
        assert not picked(path), path
