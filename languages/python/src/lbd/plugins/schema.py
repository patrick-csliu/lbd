"""Parameters and settings of a plugin: JSON Schema (draft 2020-12) with a few LBD keywords.

A plugin's manifest describes each setting and each parameter of a contribution as one JSON Schema,
written in TOML. LBD draws a form from it (the viewer's SchemaForm) and hands the plugin only
values the schema accepts. LBD's own needs are a few extra keywords:

- `x-lbd-kind`: `"range"` (two numbers, low and high, or nothing for "all"), `"point"` (one
  number, chosen from a cursor or typed), `"file"` (one file's path: the file a file action or a
  panel tab is for, filled by LBD; elsewhere typed in the form), `"files"` (a list of paths:
  the selected files an action on several files works on, filled by LBD) or `"constraints"` (what
  the user set for the numbers an analysis with a `tab` works out, in the table of its results:
  {name: {"start": a starting value} or {"fixed": a value to hold}, with "low" and "high", the
  lowest and highest allowed}) or `"described"` (the further fields such an analysis's `describe` function
  names for the settings chosen: {name: value});
- `x-lbd-unit-from`: `"x"`, `"value"` or `"t"`: the number has the unit of the data's x axis,
  of the value or of the traces' coordinate (so the form shows it with that unit and prefix);
- `x-lbd-unit`: a fixed unit (stored units, no prefix: `"Hz"`, not `"GHz"`);
- `x-lbd-default`: where a range or point starts when the form opens: a range `"all"`, `"view"`
  (the visible range) or `"cursors"`; a point `"cursor1"`;
- `x-lbd-advanced`: `true` puts the field under **More settings**; `x-lbd-group`: a heading;
- `x-lbd-show-when`: `{model = "polynomial"}` (or a list of values): the field is shown only while
  that other parameter has the value; the call still gets it (its default), so the function needs
  no case for it;
- `x-lbd-crop`: `true` on an analysis's range: LBD cuts the data to the range before the call
  (the plugin gets only those points; `min_points` counts them);
- `x-lbd-choices-from`: the name of one of the plugin's settings that is a list of texts (or of
  files), on a parameter that is a choice (`oneOf` or `enum`): the choice offers its own values,
  then each item of that setting as it is now (a file by its file name), and a call is checked
  against them (`with_setting_choices`). So an analysis, which gets no settings, can still offer
  what the user listed there: the call's parameters say which one was chosen.

Only a part of JSON Schema is accepted (the keywords below): enough for forms, small enough that
every keyword means the same in the form, here and in the plugin. Anything else is refused with its
path, never ignored. `validate` checks a value against such a schema (the same rules the form uses).
"""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Mapping, Optional

JSON_TYPES = ("null", "boolean", "integer", "number", "string", "array", "object")
LBD_KINDS = ("range", "point", "file", "files", "constraints", "described")
CONSTRAINTS = ("start", "fixed", "low", "high")      # what one number's entry in "constraints" may say
UNIT_FROM = ("x", "value", "t")
LBD_DEFAULTS = {"range": ("all", "view", "cursors"), "point": ("cursor1",)}

# keyword -> what its value must be ("schema", "schemas", "schema map", or a Python check)
_ANNOTATIONS = {"title", "description", "default", "examples", "$comment", "deprecated"}
_KEYWORDS = _ANNOTATIONS | {
    "type", "enum", "const", "oneOf", "anyOf",
    "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf",
    "minLength", "maxLength", "pattern", "format",
    "items", "prefixItems", "minItems", "maxItems", "uniqueItems",
    "properties", "required", "additionalProperties",
    "x-lbd-kind", "x-lbd-unit-from", "x-lbd-unit", "x-lbd-default", "x-lbd-advanced", "x-lbd-group",
    "x-lbd-crop", "x-lbd-choices-from", "x-lbd-show-when",
}
TITLE_MAX = 60
HELP_MAX = 200


def _count(n: Any, word: str) -> str:
    """'1 character', '2 characters'."""
    return f"{n} {word}" + ("" if n == 1 else "s")


def _is_number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def check_schema(schema: Any, where: str, top: bool = True) -> List[str]:
    """The problems of one parameter's or setting's schema, each starting with `where`.

    `top`: the schema of a whole parameter (it needs a `title` and a type); inner schemas (the
    items of a list, the choices of `oneOf`) don't.
    """
    if not isinstance(schema, Mapping):
        return [f"{where}: should be a table (a JSON Schema), not {type(schema).__name__}"]
    problems: List[str] = []
    for key in schema:
        if key not in _KEYWORDS:
            why = " (LBD's own keywords: x-lbd-kind, x-lbd-unit-from, x-lbd-unit, x-lbd-default, " \
                  "x-lbd-advanced, x-lbd-group, x-lbd-crop, x-lbd-choices-from, x-lbd-show-when)" if str(key).startswith("x-") else \
                  " (LBD accepts a part of JSON Schema: see the manifest reference)"
            problems.append(f"{where}: unknown keyword '{key}'{why}")
    get = schema.get

    if top:
        title = get("title")
        if not isinstance(title, str) or not title.strip():
            problems.append(f"{where}: missing 'title' (the words the form shows)")
        elif len(title) > TITLE_MAX:
            problems.append(f"{where}: 'title' is {len(title)} characters; at most {TITLE_MAX}")
        if not any(k in schema for k in ("type", "enum", "const", "oneOf", "anyOf", "x-lbd-kind")):
            problems.append(f"{where}: missing 'type' (or 'enum', 'oneOf', 'x-lbd-kind')")
    if "description" in schema:
        d = get("description")
        if not isinstance(d, str):
            problems.append(f"{where}: 'description' should be text")
        elif top and len(d) > HELP_MAX:
            problems.append(f"{where}: 'description' is {len(d)} characters; at most {HELP_MAX}")
    if "title" in schema and not top and not isinstance(get("title"), str):
        problems.append(f"{where}: 'title' should be text")

    if "type" in schema:
        t = get("type")
        types = t if isinstance(t, list) else [t]
        if not types or any(x not in JSON_TYPES for x in types):
            problems.append(f"{where}: 'type' should be one of {', '.join(JSON_TYPES)} (or a list of them), not {t!r}")
    if "enum" in schema and (not isinstance(get("enum"), list) or not get("enum")):
        problems.append(f"{where}: 'enum' should be a list of the allowed values")
    for key in ("oneOf", "anyOf"):
        if key in schema:
            subs = get(key)
            if not isinstance(subs, list) or not subs:
                problems.append(f"{where}: '{key}' should be a list of schemas")
            else:
                for i, sub in enumerate(subs):
                    problems += check_schema(sub, f"{where}.{key}[{i}]", top=False)
    for key in ("minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum"):
        if key in schema and not _is_number(get(key)):
            problems.append(f"{where}: '{key}' should be a number")
    if "multipleOf" in schema and not (_is_number(get("multipleOf")) and get("multipleOf") > 0):
        problems.append(f"{where}: 'multipleOf' should be a number above 0")
    for key in ("minLength", "maxLength", "minItems", "maxItems"):
        if key in schema and not (isinstance(get(key), int) and not isinstance(get(key), bool) and get(key) >= 0):
            problems.append(f"{where}: '{key}' should be a whole number, 0 or more")
    if "pattern" in schema:
        try:
            re.compile(get("pattern"))
        except (re.error, TypeError) as e:
            problems.append(f"{where}: 'pattern' is not a regular expression: {e}")
    for key in ("format", "x-lbd-unit", "x-lbd-group", "x-lbd-choices-from"):
        if key in schema and not isinstance(get(key), str):
            problems.append(f"{where}: '{key}' should be text")
    if "x-lbd-choices-from" in schema and not (get("type") == "string" and ("oneOf" in schema or "enum" in schema)):
        problems.append(f"{where}: 'x-lbd-choices-from' is for a choice of texts: type = \"string\" with its own "
                        "'oneOf' or 'enum' (at least one choice, its default among them)")
    if "x-lbd-crop" in schema and get("x-lbd-kind") != "range":
        problems.append(f"{where}: 'x-lbd-crop' is for a range (x-lbd-kind = \"range\")")
    if "x-lbd-show-when" in schema:
        when = get("x-lbd-show-when")
        if not isinstance(when, Mapping) or len(when) != 1:
            problems.append(f"{where}: 'x-lbd-show-when' should name one other parameter and its value, "
                            "e.g. {model = \"polynomial\"} (or a list of values)")
    for key in ("uniqueItems", "x-lbd-advanced", "x-lbd-crop", "deprecated"):
        if key in schema and not isinstance(get(key), bool):
            problems.append(f"{where}: '{key}' should be true or false")
    if "items" in schema:
        problems += check_schema(get("items"), f"{where}.items", top=False)
    if "prefixItems" in schema:
        if not isinstance(get("prefixItems"), list):
            problems.append(f"{where}: 'prefixItems' should be a list of schemas")
        else:
            for i, sub in enumerate(get("prefixItems")):
                problems += check_schema(sub, f"{where}.prefixItems[{i}]", top=False)
    if "properties" in schema:
        if not isinstance(get("properties"), Mapping):
            problems.append(f"{where}: 'properties' should be a table of schemas")
        else:
            for name, sub in get("properties").items():
                problems += check_schema(sub, f"{where}.properties.{name}", top=False)
    if "required" in schema and not (isinstance(get("required"), list) and all(isinstance(x, str) for x in get("required"))):
        problems.append(f"{where}: 'required' should be a list of names")
    if "additionalProperties" in schema and not isinstance(get("additionalProperties"), bool):
        problems += check_schema(get("additionalProperties"), f"{where}.additionalProperties", top=False)

    kind = get("x-lbd-kind")
    if "x-lbd-kind" in schema:
        if kind not in LBD_KINDS:
            problems.append(f"{where}: 'x-lbd-kind' should be one of {', '.join(LBD_KINDS)}, not {kind!r}")
        else:
            problems += _check_kind(schema, kind, where)
    if "x-lbd-unit-from" in schema and get("x-lbd-unit-from") not in UNIT_FROM:
        problems.append(f"{where}: 'x-lbd-unit-from' should be one of {', '.join(UNIT_FROM)}, not {get('x-lbd-unit-from')!r}")
    if "x-lbd-unit-from" in schema and "x-lbd-unit" in schema:
        problems.append(f"{where}: give 'x-lbd-unit' or 'x-lbd-unit-from', not both")
    if "x-lbd-default" in schema:
        allowed = LBD_DEFAULTS.get(kind)
        if allowed is None:
            problems.append(f"{where}: 'x-lbd-default' is only for x-lbd-kind = \"range\" or \"point\"")
        elif get("x-lbd-default") not in allowed:
            problems.append(f"{where}: 'x-lbd-default' of a {kind} should be one of {', '.join(allowed)}, "
                            f"not {get('x-lbd-default')!r}")

    if "default" in schema and not problems:
        wrong = validate(get("default"), schema)
        if wrong:
            problems.append(f"{where}: 'default' doesn't fit its own schema: {wrong[0]}")
    return problems


def _check_kind(schema: Mapping[str, Any], kind: str, where: str) -> List[str]:
    """An LBD kind fixes the JSON type: a range is a list of two numbers (or null), a point a
    number, a file a text, files a list of texts, constraints and described a table. The type may be left out; if given it must agree."""
    t = schema.get("type")
    types = set(t if isinstance(t, list) else [t]) if t is not None else None
    expected = {"range": ({"array"}, {"array", "null"}), "point": ({"number"}, {"number", "null"}),
                "file": ({"string"}, {"string", "null"}), "files": ({"array"}, {"array"}),
                "constraints": ({"object"}, {"object"}), "described": ({"object"}, {"object"})}[kind]
    what = {"range": "list of two numbers", "point": "number", "file": "text", "files": "list of texts",
            "constraints": "table", "described": "table"}[kind]
    if types is not None and types not in expected:
        return [f"{where}: x-lbd-kind = \"{kind}\" is a {what}; "
                f"its 'type' should be {sorted(expected[0])[0]!r} (or left out), not {t!r}"]
    return []


def setting_choices_problem(schema: Any) -> Optional[str]:
    """Why a setting can't give a parameter's choices (`x-lbd-choices-from`), or None: it must be
    a list of texts (`type = "array"` whose items are texts or files)."""
    items = schema.get("items") if isinstance(schema, Mapping) else None
    if not isinstance(schema, Mapping) or schema.get("type") != "array" or not isinstance(items, Mapping)             or not (items.get("type") == "string" or items.get("x-lbd-kind") == "file"):
        return "it isn't a list of texts or files (type = \"array\", items a text or a file)"
    return None


def _choice_label(item: str, is_file: bool) -> str:
    """How an item of a setting reads as a choice: a file by its file name, else its text."""
    if not is_file:
        return item
    return item.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1] or item


def with_setting_choices(parameters: Mapping[str, Any], settings: Mapping[str, Any],
                         setting_schemas: Mapping[str, Any]) -> Dict[str, Any]:
    """The parameters with each `x-lbd-choices-from` choice made whole: its own choices (`oneOf`, or
    `enum`), then one per item of the named setting in `settings` (the plugin's values now), shown
    by its file name for a list of files, else by its text (by the whole text where two would read
    the same). An item already among the choices isn't offered twice. Other parameters unchanged."""
    out: Dict[str, Any] = {}
    for key, schema in parameters.items():
        source = schema.get("x-lbd-choices-from") if isinstance(schema, Mapping) else None
        if not isinstance(source, str):
            out[key] = schema
            continue
        own = [dict(s) for s in schema.get("oneOf", [])] if "oneOf" in schema else             [{"const": v, "title": str(v)} for v in schema.get("enum", [])]
        items = settings.get(source)
        items = [i for i in items if isinstance(i, str) and i] if isinstance(items, list) else []
        item_schema = (setting_schemas.get(source) or {}).get("items") or {}
        is_file = isinstance(item_schema, Mapping) and item_schema.get("x-lbd-kind") == "file"
        taken = {s.get("const") for s in own}
        added = [i for i in dict.fromkeys(items) if i not in taken]
        labels = [_choice_label(i, is_file) for i in added]
        own_titles = {str(s.get("title", s.get("const"))) for s in own}
        twice = {t for t in labels if labels.count(t) > 1 or t in own_titles}
        whole = {k: v for k, v in schema.items() if k != "enum"}
        whole["oneOf"] = own + [{"const": i, "title": i if t in twice else t} for i, t in zip(added, labels)]
        out[key] = whole
    return out


def full_schema(schema: Mapping[str, Any]) -> Dict[str, Any]:
    """The schema as plain JSON Schema: an LBD kind's JSON type written out (a range: a list of two
    numbers, or null for "all"), so any JSON Schema tool reads it the same."""
    out = dict(schema)
    kind = out.get("x-lbd-kind")
    if kind == "range":
        out.setdefault("type", ["array", "null"])
        out.setdefault("items", {"type": "number"})
        out.setdefault("minItems", 2)
        out.setdefault("maxItems", 2)
    elif kind == "point":
        out.setdefault("type", "number")
    elif kind == "file":
        out.setdefault("type", "string")
    elif kind == "files":
        out.setdefault("type", "array")
        out.setdefault("items", {"type": "string"})
    elif kind == "described":
        out.setdefault("type", "object")
    elif kind == "constraints":
        out.setdefault("type", "object")
        out.setdefault("additionalProperties", {"type": "object", "additionalProperties": False,
                                                "properties": {k: {"type": "number"} for k in CONSTRAINTS}})
    return out


def shown_parameters(parameters: Mapping[str, Any], values: Mapping[str, Any]) -> List[str]:
    """The names of the parameters a form shows with `values` (a missing one: its default), by
    their `x-lbd-show-when`."""
    def now(name: str) -> Any:
        return values.get(name, (parameters.get(name) or {}).get("default"))

    out = []
    for name, schema in parameters.items():
        when = schema.get("x-lbd-show-when") if isinstance(schema, Mapping) else None
        if isinstance(when, Mapping) and when:
            other, wanted = next(iter(when.items()))
            if now(other) not in (wanted if isinstance(wanted, list) else [wanted]):
                continue
        out.append(name)
    return out


def _type_of(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, (list, tuple)):
        return "array"
    if isinstance(value, Mapping):
        return "object"
    return type(value).__name__


def _fits_type(value: Any, t: str) -> bool:
    actual = _type_of(value)
    if t == "number":
        return actual in ("integer", "number") and math.isfinite(value)
    if t == "integer":
        return actual == "integer" or (actual == "number" and math.isfinite(value) and float(value).is_integer())
    return actual == t


def validate(value: Any, schema: Mapping[str, Any], name: str = "the value") -> List[str]:
    """What is wrong with `value` for `schema` (empty: it fits). Each problem names `name`."""
    schema = full_schema(schema)
    problems: List[str] = []
    t = schema.get("type")
    if t is not None:
        types = t if isinstance(t, list) else [t]
        if not any(_fits_type(value, x) for x in types):
            want = " or ".join(types)
            return [f"{name} should be {want}, not {_type_of(value)} {value!r}"]
    if "const" in schema and value != schema["const"]:
        problems.append(f"{name} should be {schema['const']!r}, not {value!r}")
    if "enum" in schema and value not in schema["enum"]:
        problems.append(f"{name} should be one of {', '.join(repr(v) for v in schema['enum'])}, not {value!r}")
    if "oneOf" in schema:
        fit = [s for s in schema["oneOf"] if not validate(value, s, name)]
        if len(fit) != 1:
            choices = [repr(s["const"]) for s in schema["oneOf"] if isinstance(s, Mapping) and "const" in s]
            problems.append(f"{name} should be one of {', '.join(choices)}, not {value!r}" if choices and not fit
                            else f"{name} should fit exactly one of the choices, not {len(fit)}")
    if "anyOf" in schema and not any(not validate(value, s, name) for s in schema["anyOf"]):
        problems.append(f"{name} fits none of the choices: {value!r}")
    if _is_number(value):
        if "minimum" in schema and value < schema["minimum"]:
            problems.append(f"{name} = {value!r} is below the minimum {schema['minimum']!r}")
        if "maximum" in schema and value > schema["maximum"]:
            problems.append(f"{name} = {value!r} is above the maximum {schema['maximum']!r}")
        if "exclusiveMinimum" in schema and value <= schema["exclusiveMinimum"]:
            problems.append(f"{name} = {value!r} should be above {schema['exclusiveMinimum']!r}")
        if "exclusiveMaximum" in schema and value >= schema["exclusiveMaximum"]:
            problems.append(f"{name} = {value!r} should be below {schema['exclusiveMaximum']!r}")
        if "multipleOf" in schema:
            q = value / schema["multipleOf"]
            if not math.isclose(q, round(q), rel_tol=0, abs_tol=1e-9):
                problems.append(f"{name} = {value!r} should be a multiple of {schema['multipleOf']!r}")
    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            problems.append(f"{name} should have at least {_count(schema['minLength'], 'character')}")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            problems.append(f"{name} should have at most {_count(schema['maxLength'], 'character')}")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            problems.append(f"{name} = {value!r} doesn't match the pattern {schema['pattern']!r}")
    if isinstance(value, (list, tuple)):
        if "minItems" in schema and len(value) < schema["minItems"]:
            problems.append(f"{name} should have at least {_count(schema['minItems'], 'item')}, not {len(value)}")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            problems.append(f"{name} should have at most {_count(schema['maxItems'], 'item')}, not {len(value)}")
        if schema.get("uniqueItems") and len({repr(v) for v in value}) != len(value):
            problems.append(f"{name} should not repeat an item")
        prefix = schema.get("prefixItems", [])
        for i, item in enumerate(value):
            sub = prefix[i] if i < len(prefix) else schema.get("items")
            if isinstance(sub, Mapping):
                problems += validate(item, sub, f"{name}[{i}]")
        if schema.get("x-lbd-kind") == "range" and len(value) == 2 and all(_is_number(v) for v in value) \
                and value[0] > value[1]:
            problems.append(f"{name}: the low end {value[0]!r} is above the high end {value[1]!r}")
    if isinstance(value, Mapping):
        props = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                problems.append(f"{name} needs '{key}'")
        extra = schema.get("additionalProperties", True)
        for key, item in value.items():
            if key in props:
                problems += validate(item, props[key], f"{name}.{key}")
            elif extra is False:
                problems.append(f"{name} has an unknown key '{key}'")
            elif isinstance(extra, Mapping):
                problems += validate(item, extra, f"{name}.{key}")
    return problems
