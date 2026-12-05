"""Facts the docs state that the code decides (plan 23, lane H: findings F-300 … F-315).

Each test reads the number or name from the code and checks that the docs say the same, so a
change on one side shows up here. Plan 24's permanent docs check (scripts/check_docs.py) takes
these over.
"""

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DOCS = REPO / "docs"


def _docs():
    return {p: p.read_text(encoding="utf-8") for p in DOCS.rglob("*.md")}


def _code(path: str) -> str:
    return (REPO / path).read_text(encoding="utf-8")


def test_version_examples_name_the_current_format():
    """F-300: `version()` examples show the format version the modules write, not an old one."""
    current = re.search(r'FORMAT_VERSION = "([\d.]+)"', _code("languages/python/src/lbd/io.py")).group(1)
    for page, text in _docs().items():
        for m in re.finditer(r'lbd_version\s*=\s*"([\d.]+)"', text):
            assert m.group(1) == current, f"{page.name}: lbd_version {m.group(1)}, the modules write {current}"
    assert "format version (`1.0`)" not in (DOCS / "getting-started/install.md").read_text(encoding="utf-8")


def test_style_file_example_has_the_current_style_version():
    """F-306: the style file example shows the `lbd_style` number LBD writes."""
    current = re.search(r"STYLE_VERSION = (\d+)", _code("languages/python/src/lbd/plot/style.py")).group(1)
    for page, text in _docs().items():
        for m in re.finditer(r'"lbd_style":\s*(\d+)', text):
            assert m.group(1) == current, f"{page.name}: lbd_style {m.group(1)}, LBD writes {current}"


def test_no_page_says_labels_leave_data_files_alone():
    """F-303: since plan 17 a label edit is written into the data file too (label_writer.py)."""
    assert "WRITE_AFTER" in _code("viewer/src/lbd_viewer/label_writer.py")
    wrong = re.compile(r"never writes into data files|data files are never changed for a label", re.I)
    for page, text in _docs().items():
        assert not wrong.search(text), f"{page.name} says labels never change data files"


def test_menu_choices_named_in_the_docs_exist():
    """F-301, F-315: menu entries the docs name, checked against the UI's text."""
    ui = "\n".join(p.read_text(encoding="utf-8") for p in (REPO / "viewer/web/src").glob("*.tsx"))
    assert "(one curve)" in ui
    docs = "\n".join(_docs().values())
    assert "single curve)" not in docs, "the UI says (one curve)"
    assert "Filters → + Add folder" not in docs, "the Library's left side has Folders, Dates and Labels"
    assert re.search(r"Folders\s*<TypedFilters", ui) and "+ Add folder" in ui


def test_follow_the_data_help_says_a_double_click_turns_it_on():
    """F-1102: only a double-click on Reset view turns Follow the data on (cursors.ts's key list,
    ExploreView's showView); a plain Reset view leaves the switch as it is. Every help text and
    docs page that names both says so."""
    keys = _code("viewer/web/src/cursors.ts")
    assert re.search(r'"Double-click ⟲ Reset view",\s*"show everything and follow the data again"', keys)
    for path in ("viewer/web/src/ExploreSettings.tsx", "viewer/web/src/ExploreView.tsx", "docs/viewer/explore.md"):
        text = _code(path)
        assert not re.search(r"Reset view on\b", text), f"{path}: Reset view alone doesn't turn Follow the data on"
    assert "a double-click on Reset view turns it on" in _code("viewer/web/src/ExploreSettings.tsx")


def test_metadata_that_cant_be_stored_is_refused_when_set():
    """F-1103: every language checks metadata when it is set (Python's meta dict, MATLAB's
    set.Meta, Julia's setproperty!), so no page's type table says "refused at save". The rule
    has one place (Concepts → Metadata); Data types has a "refused when set" row per language."""
    assert "lbd_check_meta(v" in _code("languages/matlab/+lbd/Dataset.m")
    assert "check_meta(x" in _code("languages/julia/src/LBD.jl")
    for page, text in _docs().items():
        assert "refused at `save`" not in text, f"{page.name}: metadata is refused when set"
    concepts = (DOCS / "getting-started/concepts.md").read_text(encoding="utf-8")
    assert "*Metadata that can't be stored is refused when it is set*" in concepts
    types = (DOCS / "programs/data-types.md").read_text(encoding="utf-8").split("## Metadata", 1)[1]
    assert types.count("| refused when set |") >= 3, "a row in each language tab"


def test_pages_name_every_plot_type():
    """F-1104: since plan 15 the viewer draws six plot types; no page says it draws only curves,
    scatter plots and heat maps."""
    kinds = _code("languages/python/src/lbd/plot/api.py")
    assert '"curve", "scatter", "heatmap", "matrix", "bars", "bars3d"' in kinds
    wrong = re.compile(r"curves, scatter(?: plots)? and heat maps", re.I)
    for page, text in _docs().items():
        assert not wrong.search(text), f"{page.name}: name all six plot types"
    for page in (DOCS / "developers").glob("http-api*.md"):
        assert "(400 for scatter)" not in page.read_text(encoding="utf-8"), page.name


def test_docs_name_settings_sections_the_ui_has():
    """F-1106: the Settings dialog's and the Styles page's sections are named in the docs as the UI
    titles them (SettingsDialog's SECTIONS, styleLayers' titleOf)."""
    sections = set(re.findall(r'title: "([^"]+)",', _code("viewer/web/src/SettingsDialog.tsx")))
    assert {"General", "Memory", "Files sidebar"} <= sections
    for page, text in _docs().items():
        for m in re.finditer(r"⚙ Settings → \**([A-Z][a-z]+(?: [a-z]+)?)", text):
            name = m.group(1)
            assert name in sections or name.split()[0] in sections, f"{page.name}: no Settings section {name!r}"
        assert "Memory for data" not in text, f"{page.name}: the section is Memory"
        assert "**x axis only**" not in text and "**Fixed scales per quantity**" not in text, page.name
    form = _code("viewer/web/src/StyleForm.tsx")
    page = (DOCS / "viewer/styles-page.md").read_text(encoding="utf-8")
    for group in ("Common", "matplotlib settings (rcparams)", "Arguments of LBD's calls (kwargs)",
                  "LBD's own choices (lbd)", "Fixed scales (quantities)"):
        assert f'"{group}"' in form, group
        assert f"**{group}**" in page, f"the Styles page's docs name its group {group!r}"


def test_concepts_lists_every_format_number_of_the_spec():
    """F-1107, F-1224: Concepts lists each format number the spec's `lbd_version` row names
    (categories' 1.4 and 2.2 included) and explains the three numbers people meet."""
    spec = _code("spec/LBD-v1.md")
    row = next(line for line in spec.splitlines() if line.startswith("| `lbd_version` |"))
    numbers = set(re.findall(r'"(\d\.\d)"', row)) - {"1.0", "1.1"}
    assert {"1.2", "1.3", "1.4", "2.0", "2.1", "2.2", "3.0"} <= numbers
    concepts = (DOCS / "getting-started/concepts.md").read_text(encoding="utf-8")
    part = concepts.split("## Versions and compatibility", 1)[1].split("\n- ", 1)[0]
    for n in numbers:
        assert f"`{n}`" in part, f"Concepts' version list leaves out {n}"
    assert "read by LBD Viewer" in part and "read by LBD Viewer" in (DOCS / "viewer/plotting.md").read_text(encoding="utf-8")
    assert "read by LBD Viewer ${info.read_by.version}" in _code("viewer/web/src/FileView.tsx")


def test_help_search_lists_the_changelog_last():
    """F-1227: the Changelog's long entries name almost every word, so its search hits are
    boosted down (Material's `search.boost`, written into search_index.json per section)."""
    text = (DOCS / "changelog.md").read_text(encoding="utf-8")
    front = re.match(r"---\n(.*?)\n---\n", text, re.S)
    assert front, "docs/changelog.md starts with its front matter"
    boost = float(re.search(r"^search:\s*\n\s+boost:\s*([\d.]+)", front.group(1), re.M).group(1))
    assert boost < 0.1
    assert '--8<-- "CHANGELOG.md"' in text


def test_one_name_for_each_action():
    """F-1105 (the user's decision): the Figure page's names everywhere, in buttons, menus and
    docs: Log x / Log y, Heat map, Open in a new browser tab, Show in folder."""
    web = REPO / "viewer/web/src"
    ui = "\n".join(p.read_text(encoding="utf-8") for p in [*web.glob("*.tsx"), *web.glob("*.ts")])
    docs = "\n".join(_docs().values())
    for old in ("Log horizontal", "Log vertical", "Open in new browser tab", "Show in ${"):
        assert old not in ui, f"the UI still says {old!r}"
    for old in ("**Log horizontal**", "**Log vertical**", "Open in new browser tab", "**Show in Explorer**", "### Map\n"):
        assert old not in docs, f"the docs still say {old!r}"
    assert 'heatmap: "Map"' not in ui and '"heatmap", "Heat map",' in _code("languages/python/src/lbd/plot/render.py")
    assert '"heatmap": "Heat map"' in _code("viewer/src/lbd_viewer/operations.py")
    for name in ("Log x", "Log y", "Open in a new browser tab", "Show in folder"):
        assert name in ui, name


def test_the_panel_beside_the_plot_is_the_inspector_everywhere():
    """Plan 35 §5: the panel of Explore and Figure (About, Cursors, Values & axes, Metadata,
    Labels) is "the Inspector" in the docs and the UI; the old name is gone."""
    places = list(DOCS.rglob("*.md")) + [p for p in (REPO / "viewer/web/src").rglob("*") if p.suffix in (".ts", ".tsx", ".css")]
    old = [p.relative_to(REPO).as_posix() for p in places if re.search(r"file[ ]+panel", p.read_text(encoding="utf-8"), re.I)]
    assert not old, f"still the old name (say 'the Inspector'): {old}"
    assert "the Inspector's About tab" in _code("viewer/web/src/ExploreTab.tsx")
    assert "the Inspector's About tab" in _code("viewer/web/src/FileView.tsx")
