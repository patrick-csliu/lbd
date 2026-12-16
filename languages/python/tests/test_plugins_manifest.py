"""lbd.plugins.manifest and lbd.plugins.schema: a plugin's manifest read and checked without running
it; every problem refused with its place in the file, never ignored."""

import copy
import sys

import pytest

from plugins_helpers import CRASH, DEMO_MANIFEST

from lbd.plugins import manifest as mf
from lbd.plugins.schema import check_schema, full_schema, validate

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib


def demo_data():
    return tomllib.loads(DEMO_MANIFEST.read_text(encoding="utf-8"))


def problems(data):
    with pytest.raises(mf.ManifestError) as e:
        mf.parse(data, "lbd-plugin.toml")
    return e.value.problems


def test_the_demo_manifest_reads():
    m = mf.read(DEMO_MANIFEST)
    assert m.id == "lbd-demo" and m.lbd_plugin_api == mf.PLUGIN_API
    kinds = {kind for kind, _ in m.contributions.items()}
    # one item in every place the demo covers so far
    assert {"commands", "file_actions", "actions", "views", "converters", "analyses",
            "inspector_tabs", "exporters", "status_items", "pages", "themes"} <= kinds
    assert {(v.side, tuple(v.pages), v.prefers) for v in m.contributions.views} == {
        ("left", ("explore", "library", "demo_page"), "push"), ("right", ("figure",), "float")}
    assert m.contributions.pages[0].file_kinds == ["lbd", "image", ".demo.txt"]     # plan 35 §13 F
    # plan 35's keys, each used once by the demo
    status = m.contribution("status_items", "status")
    assert [(c.name, c.search) for c in status.counts] == [("starred", "is:starred"), ("untagged", "no:tag")]
    assert (status.text, status.buttons) == ("Demo: {starred} starred", ["commands/say_hello", "pages/demo_window"])
    assert m.contribution("pages", "demo_window").copies == 2
    assert m.contribution("file_actions", "fit_file").shortcut is True
    assert m.contribution("plot_types", "polar").fallback == "curve"
    assert m.default_settings() == {"decimals": 4, "start_from": "cursors", "notify": True}
    assert m.contribution("analyses", "peak_fit").parameters["fit_range"]["x-lbd-default"] == "view"
    with pytest.raises(KeyError):
        m.contribution("analyses", "nothing")


def test_the_crash_manifest_reads():
    m = mf.read(CRASH / "src" / "lbd_crash" / "lbd-plugin.toml")
    assert [c.name for c in m.contributions.commands] == ["crash", "hang", "slow", "print", "write_data", "net",
                                                         "change_data", "overwrite_data", "exit"]
    assert m.declares.network.uses is False


def edit(path, value):
    """The demo's manifest data with one place changed (value None: removed)."""
    data = demo_data()
    *head, last = path
    where = data
    for key in head:
        where = where[key]
    if value is None:
        del where[last]
    else:
        where[last] = value
    return data


@pytest.mark.parametrize("path, value, expected", [
    (("contributions", "analyses", 0, "acepts"), ["x"], "[[contributions.analyses]] 1: unknown key 'acepts'"),
    (("contributions", "commands", 2, "titel"), "x", "[[contributions.commands]] 3: unknown key 'titel'"),
    (("declares", "network", "usess"), True, "[declares.network]: unknown key 'usess'"),
    (("colour",), "red", "the top level: unknown key 'colour'"),
    (("name",), None, "the top level: missing key 'name'"),
    (("contributions", "commands", 0, "function"), None, "[[contributions.commands]] 1: missing key 'function'"),
    (("contributions", "commands", 0, "function"), "no colon", "[[contributions.commands]] 1, function: 'no colon' should be 'module:function'"),
    (("contributions", "commands", 0, "name"), "Bad-Name", "[[contributions.commands]] 1, name: 'Bad-Name' is not a name"),
    (("contributions", "commands", 0, "title"), "x" * 61, "[[contributions.commands]] 1, title:"),
    (("id",), "demo", "id: 'demo' is not a plugin id"),
    (("id",), "lbd-viewer", "id: 'lbd-viewer' is one of LBD's own names"),
    (("requires_lbd",), ">=3.1rc1", "requires_lbd: '>=3.1rc1' in '>=3.1rc1' is not understood"),
    (("declares", "network"), {"uses": True}, "[declares.network]: 'why' is needed when uses = true"),
    (("contributions", "analyses", 0, "seconds"), 900, "[[contributions.analyses]] 1, seconds:"),
    (("contributions", "analyses", 0, "per_trace"), "yes", "[[contributions.analyses]] 1, per_trace:"),
    (("contributions", "themes", 0, "colors", "accent"), "orange", "[[contributions.themes]] 1, colors.accent: 'orange' is not a colour"),
    (("contributions", "views", 0, "side"), "top", "[[contributions.views]] 1, side:"),
    # keys of a draft nothing used: refused as unknown, never accepted and ignored (plan 30g review)
    (("contributions", "converters", 0, "folders"), True, "[[contributions.converters]] 1: unknown key 'folders'"),
    (("contributions", "converters", 0, "contains"), ["a"], "[[contributions.converters]] 1: unknown key 'contains'"),
    (("contributions", "converters", 0, "outputs"), "many", "[[contributions.converters]] 1: unknown key 'outputs'"),
    (("contributions", "converters", 0, "suffixes"), None, "[[contributions.converters]] 1: missing key 'suffixes'"),
    (("contributions", "operations", 0, "min_points"), 3, "[[contributions.operations]] 1: unknown key 'min_points'"),
    (("contributions", "operations", 0, "max_points"), 3, "[[contributions.operations]] 1: unknown key 'max_points'"),
    (("contributions", "operations", 0, "max_traces"), 3, "[[contributions.operations]] 1: unknown key 'max_traces'"),
    (("contributions", "plot_types", 0, "fits"), "a:b", "[[contributions.plot_types]] 1: unknown key 'fits'"),
    (("declares", "extra", "layout"), "https://example.org", "[declares.extra]: unknown key 'layout'"),
    (("contributions", "axis_formats", 0, "options"), {}, "[[contributions.axis_formats]] 1: unknown key 'options'"),
])
def test_each_problem_is_refused_with_its_place(path, value, expected):
    found = problems(edit(path, value))
    assert any(p.startswith(expected) for p in found), found


def test_library_sections_are_refused_naming_what_replaced_them():
    """Plan 35 §18.1: the kind is gone; an old manifest with it is told to use a status item's counts."""
    data = demo_data()
    data["contributions"]["library_sections"] = [{"name": "groups", "title": "Groups", "function": "a:b"}]
    assert problems(data) == ["[contributions]: 'library_sections' is no longer a kind: show counts in a status item "
                              "instead, each a title and a Library search that LBD counts "
                              "([[contributions.status_items.counts]], or lbd.plugins.Count from its function), and "
                              "take 'library_sections' out of the manifest"]


def test_requires_plugins_is_refused_with_its_sentence():
    data = demo_data()
    data["requires_plugins"] = {"lbd-fit": ">=1.0"}
    assert any("requires_plugins" in p and mf.NOT_SUPPORTED_YET in p for p in problems(data))


def test_every_problem_is_listed_at_once_and_the_message_says_what_to_do():
    data = edit(("contributions", "analyses", 0, "acepts"), ["x"])
    data["colour"] = "red"
    with pytest.raises(mf.ManifestError) as e:
        mf.parse(data, "here/lbd-plugin.toml")
    assert len(e.value.problems) == 2
    text = str(e.value)
    assert text.startswith("here/lbd-plugin.toml: 2 problems") and "manifest reference" in text


@pytest.mark.parametrize("path, value, expected", [
    (("settings", "decimals", "minimun"), 1, "[settings.decimals]: unknown keyword 'minimun'"),
    (("settings", "decimals", "x-lbd-colour"), "red", "[settings.decimals]: unknown keyword 'x-lbd-colour' (LBD's own keywords"),
    (("settings", "decimals", "default"), None, "[settings.decimals]: missing 'default'"),
    (("settings", "decimals", "default"), 40, "[settings.decimals]: 'default' doesn't fit its own schema: the value = 40 is above the maximum 12"),
    (("settings", "decimals", "title"), None, "[settings.decimals]: missing 'title'"),
    (("settings", "decimals", "type"), "float", "[settings.decimals]: 'type' should be one of"),
    (("contributions", "analyses", 0, "parameters", "fit_range", "x-lbd-default"), "cursor1",
     "[[contributions.analyses]] 1, parameters.fit_range: 'x-lbd-default' of a range should be one of all, view, cursors"),
    (("contributions", "analyses", 0, "parameters", "fit_range", "type"), "string",
     "[[contributions.analyses]] 1, parameters.fit_range: x-lbd-kind = \"range\" is a list of two numbers"),
    (("contributions", "analyses", 0, "parameters", "fit_range", "x-lbd-unit-from"), "y",
     "[[contributions.analyses]] 1, parameters.fit_range: 'x-lbd-unit-from' should be one of x, value, t"),
    (("contributions", "analyses", 0, "parameters", "Background"), {"type": "string", "title": "B"},
     "[[contributions.analyses]] 1, parameters.Background: 'Background' is not a name"),
])
def test_parameters_and_settings_are_checked_json_schema(path, value, expected):
    found = problems(edit(path, value))
    assert any(p.startswith(expected) for p in found), found


def test_names_are_unique_per_kind_and_references_exist():
    data = demo_data()
    data["contributions"]["commands"][1]["name"] = data["contributions"]["commands"][0]["name"]
    data["contributions"]["file_actions"][0]["converter"] = "nothing"
    found = problems(data)
    assert any("[[contributions.commands]] 2: the name 'say_hello' is used twice" in p for p in found), found
    assert any("[[contributions.file_actions]] 1: converter 'nothing' isn't one of this plugin's converters" in p for p in found)


def test_a_plot_type_is_named_once_in_offered_on_and_kinds():
    """Review 30e #1: a part listed twice for one plot type would be registered twice (and break
    the viewer's routes); the manifest is refused instead, naming it."""
    data = demo_data()
    data["contributions"]["plot_options"][0]["kinds"] = ["curve", "curve"]
    data["contributions"]["drawing_additions"][0]["offered_on"] = ["curve", "heatmap", "curve"]
    found = problems(data)
    assert any("[[contributions.plot_options]] 1, kinds: 'curve' listed twice; name each plot type once" in p
               for p in found), found
    assert any("[[contributions.drawing_additions]] 1, offered_on: 'curve' listed twice" in p for p in found), found


def test_files_reach_a_plugin_through_one_declared_parameter():
    """Plan 30d: x-lbd-kind "file" (a file action, a panel tab) and "files" (an action on several
    files, a command on the selected files) are the only way files reach a plugin; LBD fills one."""
    m = mf.read(DEMO_MANIFEST)
    assert m.contribution("actions", "count_files").parameters["paths"]["x-lbd-kind"] == "files"
    assert m.contribution("file_actions", "fit_file").parameters["path"]["x-lbd-kind"] == "file"
    assert m.contribution("inspector_tabs", "demo").parameters["path"]["x-lbd-kind"] == "file"
    files = {"x-lbd-kind": "files", "title": "F"}
    cases = [
        (("contributions", "actions", 0, "parameters"), {},
         "[[contributions.actions]] 1: an action on several files needs a parameter with x-lbd-kind = \"files\""),
        (("contributions", "actions", 0, "parameters", "more"), files,
         "[[contributions.actions]] 1: 2 parameters with x-lbd-kind = \"files\" (paths, more); LBD fills only one"),
        (("contributions", "file_actions", 1, "parameters", "other"), {"x-lbd-kind": "file", "title": "F"},
         "[[contributions.file_actions]] 2: 2 parameters with x-lbd-kind = \"file\""),
        (("contributions", "file_actions", 1, "parameters", "many"), files,
         "[[contributions.file_actions]] 2, parameters.many: x-lbd-kind = \"files\" (the selected files) is only for"),
        (("contributions", "commands", 0, "parameters"), {"many": files},
         "[[contributions.commands]] 1, parameters.many: x-lbd-kind = \"files\" needs on = \"selected_files\""),
        (("contributions", "inspector_tabs", 0, "parameters", "digits"), {"type": "integer", "title": "D", "default": 2},
         "[[contributions.inspector_tabs]] 1, parameters.digits: a panel tab has no form"),
        (("contributions", "actions", 0, "parameters", "paths", "type"), "string",
         "[[contributions.actions]] 1, parameters.paths: x-lbd-kind = \"files\" is a list of texts"),
    ]
    for path, value, expected in cases:
        found = problems(edit(path, value))
        assert any(p.startswith(expected) for p in found), (expected, found)
    # a command on the selected files may take them
    mf.parse(edit(("contributions", "commands", 1, "parameters"), {"paths": files}))
    assert full_schema(files)["items"] == {"type": "string"}
    assert validate(["a.lbd", "b.lbd"], files) == [] and validate("a.lbd", files) != []


def test_where_things_show_is_checked():
    """A command's `on`, a view's pages (LBD's work pages or the plugin's own), a page's file kinds."""
    cases = [
        (("contributions", "commands", 0, "on"), "folder",
         "[[contributions.commands]] 1: on = \"folder\" isn't supported yet"),
        (("contributions", "views", 0, "pages"), ["explore", "styles"],
         "[[contributions.views]] 1, pages: 'styles' isn't a work page"),
        (("contributions", "pages", 0, "file_kinds"), ["lbd", "demo"],
         "[[contributions.pages]] 1, file_kinds: 'demo' is neither one of LBD's kinds"),
        (("contributions", "pages", 0, "file_kinds"), [".de mo"],
         "[[contributions.pages]] 1, file_kinds: '.de mo' is neither"),
    ]
    for path, value, expected in cases:
        found = problems(edit(path, value))
        assert any(p.startswith(expected) for p in found), (expected, found)
    m = mf.read(DEMO_MANIFEST)                       # its own page in a view's pages
    assert "demo_page" in m.contribution("views", "runs").pages
    mf.parse(edit(("contributions", "pages", 0, "file_kinds"), ["style", "image", ".tar.gz", ".x_y-1"]))


def test_a_plugin_adds_something_and_names_its_api():
    data = demo_data()
    data["contributions"] = {}
    assert any("the plugin adds nothing" in p for p in problems(data))
    data = demo_data()
    data["lbd_plugin_api"] = 2
    assert any("written for plugin API 2; this LBD knows API 1; it needs a newer LBD" in p for p in problems(data))


def test_a_toml_mistake_is_refused(tmp_path):
    f = tmp_path / "lbd-plugin.toml"
    f.write_text("id = \n", encoding="utf-8")
    with pytest.raises(mf.ManifestError) as e:
        mf.read(f)
    assert "not valid TOML" in e.value.problems[0]


def test_where_in_toml():
    assert mf.where_in_toml(("contributions", "analyses", 1, "parameters", "fit_range")) == \
        "[[contributions.analyses]] 2, parameters.fit_range"
    assert mf.where_in_toml(("declares", "network", "why")) == "declares.network.why"


# ---- the JSON Schema part on its own


def test_lbd_kinds_written_out_as_plain_json_schema():
    assert full_schema({"x-lbd-kind": "range", "title": "R"}) == {
        "x-lbd-kind": "range", "title": "R", "type": ["array", "null"], "items": {"type": "number"},
        "minItems": 2, "maxItems": 2}
    assert full_schema({"x-lbd-kind": "point", "title": "P"})["type"] == "number"
    assert full_schema({"x-lbd-kind": "file", "title": "F"})["type"] == "string"


@pytest.mark.parametrize("value, schema, ok", [
    (3, {"type": "integer", "minimum": 1, "maximum": 12}, True),
    (3.0, {"type": "integer"}, True),
    (True, {"type": "integer"}, False),
    (13, {"type": "integer", "maximum": 12}, False),
    ("view", {"type": "string", "oneOf": [{"const": "cursors"}, {"const": "view"}]}, True),
    ("x", {"type": "string", "oneOf": [{"const": "cursors"}, {"const": "view"}]}, False),
    ("b", {"enum": ["a", "b"]}, True),
    (None, {"x-lbd-kind": "range"}, True),
    ([1.0, 2.0], {"x-lbd-kind": "range"}, True),
    ([2.0, 1.0], {"x-lbd-kind": "range"}, False),
    ([1.0], {"x-lbd-kind": "range"}, False),
    (float("nan"), {"type": "number"}, False),
    ("abc", {"type": "string", "maxLength": 2}, False),
    ("abc", {"type": "string", "pattern": "^a"}, True),
    ({"a": 1}, {"type": "object", "properties": {"a": {"type": "integer"}}, "additionalProperties": False}, True),
    ({"b": 1}, {"type": "object", "properties": {"a": {"type": "integer"}}, "additionalProperties": False}, False),
])
def test_validate(value, schema, ok):
    assert (validate(value, schema) == []) is ok


def test_validate_names_the_value_and_check_schema_its_place():
    assert validate(40, {"type": "integer", "maximum": 12}, "decimals") == ["decimals = 40 is above the maximum 12"]
    assert check_schema({"type": "integer"}, "[settings.x]") == ["[settings.x]: missing 'title' (the words the form shows)"]
    assert check_schema({"title": "T", "type": "number", "$ref": "#/x"}, "w")[0].startswith("w: unknown keyword '$ref'")


def test_the_manifest_models_are_not_changed_by_reading():
    """A manifest is frozen: what was checked is what is used."""
    m = mf.read(DEMO_MANIFEST)
    with pytest.raises(Exception):
        m.id = "lbd-other"
    before = copy.deepcopy(m.settings)
    m.settings_schema()
    assert m.settings == before


def test_explore_calls_of_the_demo_read():
    """Plan 30e, 3a: an operation, a value form (its label and unit made from the value's) and
    analyses with a range LBD crops to."""
    m = mf.read(DEMO_MANIFEST)
    op = m.contribution("operations", "add_offset")
    assert op.along == ["x"] and op.parameters["offset"]["default"] == 1.0
    form = m.contribution("value_forms", "magnitude_squared")
    assert (form.label, form.unit, form.along) == ("|{label}|²", "{unit}²", False)
    assert m.contribution("analyses", "peak_fit").parameters["fit_range"]["x-lbd-crop"] is True
    assert m.contribution("analyses", "mean_point").input == "complex"


@pytest.mark.parametrize("path, value, expected", [
    (("contributions", "value_forms", 0, "label"), "{name}²",
     "[[contributions.value_forms]] 1, label: '{name}²' uses {name}; it may use {label} only"),
    (("contributions", "value_forms", 0, "unit"), "{unit", "[[contributions.value_forms]] 1, unit: '{unit' isn't a template"),
    (("contributions", "analyses", 0, "parameters", "background", "x-lbd-crop"), True,
     "[[contributions.analyses]] 1, parameters.background: 'x-lbd-crop' is for a range"),
    (("contributions", "analyses", 0, "parameters", "fit_range", "x-lbd-crop"), "yes",
     "[[contributions.analyses]] 1, parameters.fit_range: 'x-lbd-crop'"),
])
def test_explore_call_keys_are_checked(path, value, expected):
    found = problems(edit(path, value))
    assert any(p.startswith(expected) for p in found), found


def test_an_analysis_result_counted_by_a_parameter_is_a_template():
    """`center_{k}` with `count_from` (columns center_1, center_2 …); {k} only with count_from."""
    data = demo_data()
    peak = data["contributions"]["analyses"][0]
    peak["results"] = [{"name": "centre_{k}", "title": "Centre {k}", "unit_from": "x", "count_from": "peaks"}]
    peak["parameters"]["peaks"] = {"type": "integer", "title": "Peaks", "default": 1}
    assert mf.parse(data, "lbd-plugin.toml").contribution("analyses", "peak_fit").results[0].name == "centre_{k}"
    peak["results"] = [{"name": "centre", "title": "Centre", "count_from": "peaks"}]
    assert any("should hold {k} once" in p for p in problems(data))
    peak["results"] = [{"name": "centre_{k}", "title": "Centre"}]
    assert any("'centre_{k}' is not a name" in p for p in problems(data))


def test_an_analysis_declares_its_values_each_name_once():
    """Plan 35 §9: `values` (numbers on the data's points), each name unique among results and values."""
    line = mf.read(DEMO_MANIFEST).contribution("analyses", "line_fit")
    assert [(v.name, v.unit_from, v.over_data) for v in line.values] == [("line", "value", True),
                                                                         ("residuals", "value", False)]
    data = demo_data()
    peak = data["contributions"]["analyses"][0]
    peak["values"] = [{"name": "centre", "title": "Centre curve"}]
    assert any("'centre' is used twice" in p for p in problems(data))
    peak["values"] = [{"name": "model", "title": "Model", "over_data": "yes"}]
    assert problems(data)



def test_an_analysis_may_leave_its_results_to_its_function():
    """`results = "from_function"`: its function names them in each answer; any other text is refused."""
    poly = mf.read(DEMO_MANIFEST).contribution("analyses", "poly_fit")
    assert poly.results_from_function and poly.results == "from_function"
    assert not mf.read(DEMO_MANIFEST).contribution("analyses", "line_fit").results_from_function
    data = demo_data()
    data["contributions"]["analyses"][0]["results"] = "from_the_function"
    assert problems(data)


def with_scripts_setting(data, items=None):
    data["settings"]["scripts"] = {"type": "array", "title": "Scripts", "default": [],
                                   "items": items or {"x-lbd-kind": "file", "title": "A script"}}
    return data


def test_a_choice_offers_the_items_of_a_setting():
    """Plan 35 §9 (review A1): `x-lbd-choices-from` names a setting that is a list of texts or files;
    the choice offers its own values, then each item (a file by its file name), and a call is
    checked against them, saying when a chosen item was taken out of the setting."""
    from lbd.plugins.calling import check_parameters
    from lbd.plugins.schema import with_setting_choices

    data = with_scripts_setting(demo_data())
    background = data["contributions"]["analyses"][0]["parameters"]["background"]
    background["x-lbd-choices-from"] = "scripts"
    m = mf.parse(data, "lbd-plugin.toml")
    peak = m.contribution("analyses", "peak_fit")
    now = {"scripts": ["C:/fits/rise.py", "/home/a/rise.py", "/home/a/step.py", "C:/fits/rise.py"]}
    shown = with_setting_choices(peak.parameters, now, m.settings)["background"]
    assert [(c["const"], c["title"]) for c in shown["oneOf"]] == [
        *[(c["const"], c["title"]) for c in background["oneOf"]],
        ("C:/fits/rise.py", "C:/fits/rise.py"), ("/home/a/rise.py", "/home/a/rise.py"),   # two read the same: whole
        ("/home/a/step.py", "step.py")]
    assert with_setting_choices(peak.parameters, {"scripts": []}, m.settings)["background"]["oneOf"] == background["oneOf"]
    assert peak.parameters["background"]["oneOf"] == background["oneOf"]                  # the manifest stays as written

    params, wrong = check_parameters(peak, {"background": "/home/a/step.py"}, now, m.settings)
    assert not wrong and params["background"] == "/home/a/step.py"
    _, wrong = check_parameters(peak, {"background": "/home/a/gone.py"}, now, m.settings)
    assert wrong == ["'background' = '/home/a/gone.py' isn't one of its choices now: its own, and the items of the "
                     "plugin's setting 'scripts' (was it taken out of that setting?)"]
    _, wrong = check_parameters(peak, {"background": "/home/a/step.py"})                 # no settings: its own only
    assert wrong


@pytest.mark.parametrize("change, expected", [
    (lambda d, p: p.update({"x-lbd-choices-from": "nothing"}),
     "parameters.background: x-lbd-choices-from = 'nothing' isn't one of this plugin's settings"),
    (lambda d, p: p.update({"x-lbd-choices-from": "decimals"}),
     "parameters.background: x-lbd-choices-from = 'decimals': that setting can't give choices: it isn't a list"),
    (lambda d, p: (p.update({"x-lbd-choices-from": "scripts"}), p.pop("oneOf")),
     "parameters.background: 'x-lbd-choices-from' is for a choice of texts"),
    (lambda d, p: d["settings"]["notify"].update({"x-lbd-choices-from": "scripts"}),
     "[settings.notify]: x-lbd-choices-from is for a contribution's parameters"),
])
def test_a_choice_from_a_setting_is_checked(change, expected):
    data = with_scripts_setting(demo_data())
    change(data, data["contributions"]["analyses"][0]["parameters"]["background"])
    found = problems(data)
    assert any(expected in p for p in found), found


# ---- plan 35: the keys it adds (their behaviour is built where it is used)


def status_item(**keys):
    """The demo's manifest data with its first status item's keys replaced by `keys` (name kept),
    its only one (the demo's second, small item left out)."""
    data = demo_data()
    del data["contributions"]["status_items"][1:]
    item = data["contributions"]["status_items"][0]
    for k in ("counts", "text", "hide_when_zero", "buttons", "refresh"):
        item.pop(k, None)
    item.update(keys)
    return data


COUNTS = [{"name": "unchecked", "title": "Not checked yet", "search": "-tag:checked"},
          {"name": "all_files", "title": "All files", "search": ""}]


def test_a_status_items_counts_text_buttons_and_refresh_are_read():
    counts = [COUNTS[0], {**COUNTS[1], "search": "type:lbd"}]
    data = status_item(counts=counts, text="Unchecked: {unchecked} of {all_files}", hide_when_zero="unchecked",
                       buttons=["commands/say_hello", "file_actions/fit_file", "pages/demo_window"], refresh=30)
    item = mf.parse(data).contributions.status_items[0]
    assert [(c.name, c.search) for c in item.counts] == [("unchecked", "-tag:checked"), ("all_files", "type:lbd")]
    assert (item.text, item.hide_when_zero, item.refresh) == ("Unchecked: {unchecked} of {all_files}", "unchecked", 30)
    assert item.buttons == ["commands/say_hello", "file_actions/fit_file", "pages/demo_window"]
    # without a function, `text` gives the item its words (counted without running the plugin)
    del data["contributions"]["status_items"][0]["function"]
    assert mf.parse(data).contributions.status_items[0].function is None


@pytest.mark.parametrize("keys, expected", [
    ({"counts": [COUNTS[0]], "text": "{unchecked} and {other}"},
     "[[contributions.status_items]] 1: text '{unchecked} and {other}': {other} isn't one of its counts (unchecked)"),
    ({"text": "{n} files"}, "[[contributions.status_items]] 1: text '{n} files': {n} isn't one of its counts (it has none"),
    ({"counts": [COUNTS[0]], "text": "{unchecked:>4}"}, "[[contributions.status_items]] 1: text '{unchecked:>4}': write a count as {unchecked} alone"),
    ({"counts": [COUNTS[0]], "text": "{unchecked"}, "[[contributions.status_items]] 1: text '{unchecked' isn't understood"),
    ({"counts": [COUNTS[0]], "hide_when_zero": "others"},
     "[[contributions.status_items]] 1: hide_when_zero: 'others' isn't one of its counts (unchecked)"),
    ({"counts": [COUNTS[0], COUNTS[0]]}, "[[contributions.status_items]] 1: counts: the name 'unchecked' is used twice"),
    ({"counts": [{"name": "a", "title": "A", "search": ""}]}, "[[contributions.status_items]] 1, [[counts]] 1, search:"),
    ({"counts": [{"name": "a", "title": "A"}]}, "[[contributions.status_items]] 1, [[counts]] 1: missing key 'search'"),
    ({"buttons": ["views/runs"]}, "[[contributions.status_items]] 1: buttons: 'views/runs' should be \"<kind>/<name>\" with kind one of commands, file_actions, pages"),
    ({"buttons": ["say_hello"]}, "[[contributions.status_items]] 1: buttons: 'say_hello' should be"),
    ({"buttons": ["commands/nothing"]},
     "[[contributions.status_items]] 1, buttons: 'commands/nothing' isn't one of this plugin's commands (say_hello,"),
    ({"buttons": ["commands/say_hello", "commands/say_hello"]}, "[[contributions.status_items]] 1: buttons: 'commands/say_hello' is listed twice"),
    ({"refresh": 5}, "[[contributions.status_items]] 1, refresh: Input should be greater than or equal to 10"),
    ({"refresh": "often"}, "[[contributions.status_items]] 1, refresh:"),
    ({"opens": "views/runs"}, "[[contributions.status_items]] 1: unknown key 'opens'"),       # §18: buttons instead
])
def test_a_status_items_keys_are_checked(keys, expected):
    found = problems(status_item(**keys))
    assert any(p.startswith(expected) for p in found), found


def test_a_status_item_needs_a_function_or_a_text():
    data = status_item()
    del data["contributions"]["status_items"][0]["function"]
    assert any(p.startswith("[[contributions.status_items]] 1: give 'function' (it gives the text) or 'text'")
               for p in problems(data))


def test_a_plugin_has_at_most_twenty_counting_rules():
    rules = [{"name": f"r{i}", "title": f"Rule {i}", "search": f"tag:r{i}"} for i in range(mf.MAX_COUNTS)]
    data = status_item(counts=rules)
    assert len(mf.parse(data).contributions.status_items[0].counts) == mf.MAX_COUNTS
    second = {"name": "more", "title": "More", "function": "lbd_demo.views:status",
              "counts": [{"name": "one", "title": "One", "search": "tag:one"}]}
    data["contributions"]["status_items"].append(second)
    assert any(p == "[[contributions.status_items]]: 21 counting rules; a plugin has at most 20 (LBD counts each in the "
                    "whole Library)" for p in problems(data)), problems(data)


def window_page(**keys):
    data = demo_data()
    page = next(p for p in data["contributions"]["pages"] if p.get("opens") == "window")
    page.update(keys)
    return data, data["contributions"]["pages"].index(page) + 1


def test_a_pages_window_and_files_keys_are_read_with_their_defaults():
    m = mf.read(DEMO_MANIFEST)
    work = m.contribution("pages", "demo_page")
    assert (work.files_list, work.empty_folders) == ("folders", "show")     # it opens on Folders (plan 35 §11)
    data = demo_data()
    del data["contributions"]["pages"][0]["files_list"]
    plain = mf.parse(data).contribution("pages", "demo_page")
    assert (plain.files_list, plain.empty_folders) == ("library", "show")   # the defaults
    assert (work.size, work.resizable, work.copies) == ([420, 360], True, "any")
    data, _ = window_page(size=[600, 400], resizable=False, copies=2)
    window = mf.parse(data).contribution("pages", "demo_window")
    assert (window.size, window.resizable, window.copies) == ([600, 400], False, 2)
    data = demo_data()
    data["contributions"]["pages"][0].update(files_list="folders", empty_folders="hide")
    page = mf.parse(data).contribution("pages", "demo_page")
    assert (page.files_list, page.empty_folders) == ("folders", "hide")


@pytest.mark.parametrize("keys, expected", [
    ({"size": [100, 360]}, "size: [100, 360]: a window is 240 to 4000 pixels wide and 160 to 4000 high"),
    ({"size": [420]}, "size: [420] should be [width, height] in pixels"),
    ({"size": "420x360"}, "size:"),
    ({"resizable": "no"}, "resizable:"),
    ({"copies": 0}, "copies: 0 should be how many copies may be open at once, a whole number from 1 (e.g. 2), or \"any\""),
    ({"copies": "many"}, "copies: 'many' should be how many copies"),
    ({"copies": True}, "copies: True should be how many copies"),
])
def test_a_window_pages_keys_are_checked(keys, expected):
    data, n = window_page(**keys)
    found = problems(data)
    assert any(p.startswith(f"[[contributions.pages]] {n}, {expected}") for p in found), found


def test_window_keys_need_a_window_and_files_keys_need_files():
    data = demo_data()
    data["contributions"]["pages"][0]["copies"] = 2                 # demo_page opens as a page
    assert "[[contributions.pages]] 1: copies: only for a page with opens = \"window\" (a floating window)" in problems(data)
    data, n = window_page(files_list="folders")                      # the window has no Files view
    assert f"[[contributions.pages]] {n}: files_list: only for a page with files = true (it has LBD's Files view)" in problems(data)
    data = demo_data()
    data["contributions"]["pages"][0]["empty_folders"] = "none"
    assert any(p.startswith("[[contributions.pages]] 1, empty_folders:") for p in problems(data))


def plot_type(**keys):
    data = demo_data()
    data["contributions"]["plot_types"][0].update(keys)
    return data


def test_a_plot_type_names_its_fallback_and_whether_explore_has_cursors():
    polar = mf.read(DEMO_MANIFEST).contribution("plot_types", "polar")
    assert (polar.fallback, polar.explore_cursors) == ("curve", False)
    assert mf.parse(plot_type(fallback="heatmap", explore_cursors=True)).contribution(
        "plot_types", "polar").explore_cursors is True
    data = plot_type()
    del data["contributions"]["plot_types"][0]["fallback"]
    assert "[[contributions.plot_types]] 1: missing key 'fallback'" in problems(data)
    assert any(p.startswith("[[contributions.plot_types]] 1, fallback: Input should be 'curve', 'heatmap'")
               for p in problems(plot_type(fallback="lbd-demo:polar")))


def test_lbds_plot_types_as_the_manifest_knows_them_are_lbd_plots():
    from lbd.plot import render

    assert set(mf.LBD_PLOT_TYPES) == set(render.KINDS) - {"auto"}


def test_actions_and_file_actions_may_allow_a_key_but_never_name_one():
    data = demo_data()
    c = data["contributions"]
    c["actions"][0]["shortcut"] = True
    c["file_actions"][1]["shortcut"] = True
    m = mf.parse(data)
    assert m.contributions.actions[0].shortcut and m.contributions.file_actions[1].shortcut
    assert not m.contributions.file_actions[0].shortcut                       # default: no key
    c["file_actions"][1]["shortcut"] = "Ctrl+K"
    c["actions"][0]["shortcut"] = False
    c["actions"][1]["keys"] = ["Ctrl+J"]
    found = problems(data)
    assert any(p.startswith("[[contributions.file_actions]] 2, shortcut: 'Ctrl+K': a plugin can't name a key: only the "
                            "user assigns keys") for p in found), found
    assert any(p.startswith("[[contributions.actions]] 2: 'keys': a plugin can't name a key") for p in found), found


def test_a_command_cant_have_a_key_yet():
    data = demo_data()
    data["contributions"]["commands"][0]["shortcut"] = True
    assert any(p.startswith("[[contributions.commands]] 1: 'shortcut': a command can't have a key yet: keys belong to "
                            "a page") for p in problems(data))


# ---- plan 36 E: an analysis in a tab of its own ---------------------------------------------------

TAB = """
[[contributions.analyses]]
name = "fit"
title = "Fit"
function = "lbd_x.fit:fit"
start = "lbd_x.fit:start"
curve = "lbd_x.fit:curve"
tab = "Fit"
results = "from_function"
  [contributions.analyses.parameters.model]
  title = "Model"
  enum = ["line", "polynomial"]
  default = "line"
  [contributions.analyses.parameters.degree]
  type = "integer"
  title = "Degree"
  default = 2
  x-lbd-show-when = { model = "polynomial" }
  [contributions.analyses.parameters.held]
  x-lbd-kind = "constraints"
  title = "Held and limited"
  default = {}
"""


def problems_of(toml):
    """The problems of the demo's manifest with these contributions added (none: [])."""
    data = demo_data()
    for kind, items in tomllib.loads(toml)["contributions"].items():
        data["contributions"].setdefault(kind, []).extend(items)
    try:
        mf.parse(data, "lbd-plugin.toml")
    except mf.ManifestError as e:
        return e.problems
    return []


def test_a_form_shows_a_parameter_only_for_the_choice_it_belongs_to():
    from lbd.plugins.schema import check_schema, shown_parameters, validate

    params = {"model": {"title": "Model", "enum": ["line", "polynomial", "cubic"], "default": "line"},
              "degree": {"title": "Degree", "type": "integer", "default": 2, "x-lbd-show-when": {"model": ["polynomial", "cubic"]}}}
    assert shown_parameters(params, {}) == ["model"]
    assert shown_parameters(params, {"model": "cubic"}) == ["model", "degree"]
    assert check_schema({"title": "D", "type": "integer", "x-lbd-show-when": "model"}, "d")[0].startswith("d: 'x-lbd-show-when'")
    held = {"title": "Held", "x-lbd-kind": "constraints", "default": {}}
    assert check_schema(held, "held") == []
    assert validate({"offset": {"fixed": 0.0}, "width": {"start": 2, "low": 0}}, held) == []
    assert validate({"offset": {"about": 0.0}}, held) and validate({"offset": 1}, held)


@pytest.mark.parametrize("old, new, says", [
    ('curve = "lbd_x.fit:curve"\n', "", "an analysis with a tab needs 'curve'"),
    ('tab = "Fit"\n', "", "'curve', 'start' and 'metadata' are for an analysis with a tab"),
    ('start = "lbd_x.fit:start"\ncurve = "lbd_x.fit:curve"\ntab = "Fit"\n', 'hide_data = true\n', "'hide_data' is for an analysis with a tab"),
    ('tab = "Fit"\n', 'tab = "Fit"\nvalues = [{ name = "fitted", title = "Fitted" }]\n', "an analysis with a tab has no 'values'"),
    ("{ model = \"polynomial\" }", "{ kind = \"polynomial\" }", "x-lbd-show-when names 'kind', which isn't another parameter"),
])
def test_an_analysis_with_a_tab_is_checked(old, new, says):
    assert problems_of(TAB) == []
    assert old in TAB
    assert any(says in p for p in problems_of(TAB.replace(old, new))), problems_of(TAB.replace(old, new))


def test_constraints_need_the_table_of_a_tab():
    plain = TAB.replace('tab = "Fit"\n', "").replace('curve = "lbd_x.fit:curve"\n', "").replace('start = "lbd_x.fit:start"\n', "")
    assert any('"constraints" is only for an analysis with a tab' in p for p in problems_of(plain))


DESCRIBED = """  [contributions.analyses.parameters.its]
  x-lbd-kind = "described"
  title = "Its settings"
  default = {}
"""


def test_described_fields_need_the_function_that_names_them():
    with_it = TAB.replace('tab = "Fit"\n', 'tab = "Fit"\ndescribe = "lbd_x.fit:describe"\n') + DESCRIBED
    assert problems_of(with_it) == []
    assert any('"described" is only for an analysis with' in p for p in problems_of(TAB + DESCRIBED))
    assert any("2 parameters with x-lbd-kind = \"described\"" in p for p in problems_of(with_it + DESCRIBED.replace(".its]", ".more]")))
    plain = TAB.replace('tab = "Fit"\n', "").replace('curve = "lbd_x.fit:curve"\n', "").replace('start = "lbd_x.fit:start"\n', 'describe = "lbd_x.fit:describe"\n')
    assert any("so is 'describe'" in p for p in problems_of(plain))


def test_what_describe_answers_is_checked():
    from types import SimpleNamespace

    from lbd.plugins import Described
    from lbd.plugins.calling import decode, described_problem, described_values_problem, encode

    c = SimpleNamespace(parameters={"its": {"x-lbd-kind": "described", "title": "Its", "default": {}}})
    number = {"n": {"type": "integer", "title": "N", "default": 1, "maximum": 3}}
    good = Described(fields=number, input="complex", at=True)
    assert described_problem(good, c) is None and decode(encode(good, []), []) == good
    assert described_values_problem(good, c, {"its": {"n": 2, "another": "x"}}) is None
    assert "N" in described_values_problem(good, c, {"its": {"n": 7}})
    for answer, says in ((3, "returned int, not an lbd.plugins.Described"), (Described(input="imaginary"), "gave input = 'imaginary'"),
                         (Described(fields={"N": number["n"]}), "named a field 'N'"), (Described(fields={"n": {"type": "integer"}}), "missing 'title'"),
                         (Described(fields={"n": {"type": "integer", "title": "N"}}), "needs a 'default'"),
                         (Described(fields={"n": {"x-lbd-kind": "range", "title": "N", "default": None}}), "can't have x-lbd-kind")):
        assert says in described_problem(answer, c)
    assert "no parameter with x-lbd-kind" in described_problem(good, SimpleNamespace(parameters={}))
