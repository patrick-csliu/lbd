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
    assert {"commands", "file_actions", "actions", "views", "library_sections", "converters", "analyses",
            "inspector_tabs", "exporters", "status_items", "pages", "themes"} <= kinds
    assert {(v.side, tuple(v.pages), v.prefers) for v in m.contributions.views} == {
        ("left", ("explore", "library"), "push"), ("right", ("figure",), "float")}
    assert m.contributions.pages[0].file_kinds == ["lbd", "image", ".demo"]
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
])
def test_each_problem_is_refused_with_its_place(path, value, expected):
    found = problems(edit(path, value))
    assert any(p.startswith(expected) for p in found), found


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
    assert any("[[contributions.commands]] 2: the name 'convert_folder' is used twice" in p for p in found), found
    assert any("[[contributions.file_actions]] 1: converter 'nothing' isn't one of this plugin's converters" in p for p in found)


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
