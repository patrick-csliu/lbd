"""MkDocs hooks for the LBD documentation.

- Shows the release version in the site name (from scripts/check_versions.py).
- Makes the header's GitHub link a plain link, except in the published site (LBD_DOCS_PUBLISH=1):
  the Help inside the viewer asks nothing online.
- Replaces the tables made from the code, so the documentation can never disagree with it:
  {{ style_table("LegendChoices") }} (a model of LBD's own style settings: type, default, allowed
  values, description, from lbd.plot.style), {{ rcparams_table() }} (every rcParam: help,
  matplotlib's default, LBD's built-in value, or why a style can't set it: the catalogue the
  Styles form is made from), {{ calls_table() }} (the calls whose arguments a style's `kwargs`
  gives), {{ set_by_lbd_table() }} (what each plot type sets itself) and {{ manifest_reference() }}
  (every key of a plugin's manifest, from the models in lbd.plugins.manifest).
- Says which version the docs describe in every page's footer.
- Keeps old addresses working (plan 25): the tables in `scripts/redirects/*.yml` (one file per
  part of the docs, so their writers never edit the same file) send a page that moved, or a
  section that moved to another page, to its new place. A moved page gets a small page at its
  old address; a section moved off a page that still exists is sent on from that page by its
  `#anchor`. Every target page and anchor must exist, or the strict build fails.
"""

import importlib.util
import logging
import os
import re
import sys
import typing
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
log = logging.getLogger("mkdocs.plugins.lbd")
_TABLE = re.compile(r'(?<!`)\{\{\s*style_table\(\s*"(\w+)"\s*\)\s*\}\}(?!`)')  # not in `code`


def _release_version() -> str:
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))  # check_versions imports its sibling `languages`
    spec = importlib.util.spec_from_file_location("lbd_check_versions", SCRIPTS / "check_versions.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    try:
        return mod.release_version()
    except mod.VersionError as e:
        # A warning fails `mkdocs build --strict`, so a release can't ship mismatched versions.
        log.warning(f"{e}\nThe documentation shows the version as 'dev'.")
        return "dev"


def on_config(config, **kwargs):
    version = _release_version()
    config["site_name"] = f"LBD {version}"
    config["extra"]["version"] = version
    described = f"These docs describe LBD {version}"
    config["copyright"] = f"{config['copyright']} · {described}" if config.get("copyright") else described
    _REDIRECTS.clear()
    _REDIRECTS.update(_read_redirects())
    if not _published():
        config["edit_uri"] = None
    return config


def _published() -> bool:
    return os.environ.get("LBD_DOCS_PUBLISH") == "1"    # set by .github/workflows/docs.yml


def _plain_repository_link(html):
    """The page with the theme's repository widget as a plain link, except in the published site.

    The theme's script asks api.github.com for the widget's stars on every page, also after "No,
    never go online". It finds the widget by this attribute; without it, only a click goes online.
    """
    return html if _published() or not html else html.replace(' data-md-component="source"', "")


def on_post_template(output_content, template_name, config, **kwargs):
    return _plain_repository_link(output_content)       # 404.html


# ---- style tables ---------------------------------------------------------------------


def _type_and_allowed(annotation):
    """(type text, allowed text) for a field annotation."""
    origin = typing.get_origin(annotation)
    args = typing.get_args(annotation)
    nullable = False
    if origin is typing.Union and type(None) in args:
        nullable = True
        annotation = next(a for a in args if a is not type(None))
        origin, args = typing.get_origin(annotation), typing.get_args(annotation)
    if origin is typing.Annotated:                       # e.g. Cmap: a text checked as a colour map
        extra = [m for m in getattr(annotation, "__metadata__", ()) if getattr(m, "json_schema_extra", None)]
        if any((m.json_schema_extra or {}).get("x-choices") == "cmap" for m in extra):
            return "colour map" + (" or empty" if nullable else ""), "any of matplotlib's colour maps"
        annotation = args[0]
        origin, args = typing.get_origin(annotation), typing.get_args(annotation)
    if origin is typing.Literal:
        return "text", ", ".join(f"`{a}`" for a in args)
    name = {bool: "yes/no", int: "integer", float: "number", str: "text"}.get(annotation)
    if name is None:
        if origin in (list, typing.List):
            name = "list of colours"
        elif origin in (dict, typing.Dict):
            name = "object"
        else:
            name = getattr(annotation, "__name__", str(annotation))
    return (name + (" or empty" if nullable else "")), ""


def _limits(field):
    parts = []
    for m in field.metadata:
        for attr, sym in (("gt", ">"), ("ge", "≥"), ("lt", "<"), ("le", "≤")):
            v = getattr(m, attr, None)
            if v is not None:
                parts.append(f"{sym} {v:g}" if isinstance(v, (int, float)) else f"{sym} {v}")
    return ", ".join(parts)


def _default(field):
    d = field.get_default(call_default_factory=True)
    if d is None:
        return "*automatic*"
    if isinstance(d, bool):
        return "yes" if d else "no"
    if isinstance(d, str):
        return f'`"{d}"`' if d else '`""`'
    if isinstance(d, (list, dict)) and not d:
        return "`{}`" if isinstance(d, dict) else "`[]`"
    if isinstance(d, dict):
        return "LBD's built-in style"
    if isinstance(d, list):
        return "see below" if len(d) > 3 else f"`{d}`"
    return f"`{d:g}`" if isinstance(d, float) else f"`{d}`"


def style_table(model_name: str) -> str:
    """A Markdown table of a style model's settings (name, type, default, allowed, meaning)."""
    from pydantic import BaseModel

    from lbd.plot import style as st

    model = getattr(st, model_name, None)
    if not (isinstance(model, type) and issubclass(model, BaseModel)):
        raise ValueError(f"style_table: {model_name!r} is not a style model in lbd.plot.style")
    rows = ["| Setting | Type | Default | Allowed | Meaning |", "|---|---|---|---|---|"]
    group = _lbd_group_of(model)
    for name, field in model.model_fields.items():
        ann = field.annotation
        sub = [a for a in (typing.get_args(ann) or (ann,)) if isinstance(a, type) and issubclass(a, BaseModel)]
        desc = _cell(field.description or "")
        if sub:
            rows.append(f"| `{name}` | group | | | {desc} → *{sub[0].__name__}* |")
            continue
        if (field.json_schema_extra or {}).get("x-choices") == "cmap":       # Cmap, not optional
            typ, allowed = "colour map", "any of matplotlib's colour maps"
        else:
            typ, allowed = _type_and_allowed(ann)
        limits = _limits(field)
        allowed = ", ".join(x for x in (allowed, limits) if x)
        at = _anchor(f"lbd-{group}-{name}") if group else ""
        rows.append(f"| `{name}` | {typ} | {_default(field)} | {allowed} | {desc}{at} |")
    return "\n".join(rows)


def _anchor(row_id: str) -> str:
    """An anchor at the end of a table row (the row still begins with the setting's name), so a link (the Styles form's setting names, plan 32
    item 2) opens that row; the row is highlighted while it is the target (assets/extra.css)."""
    return f'<span class="row-anchor" id="{row_id}"></span>'


def _lbd_group_of(model) -> str:
    """The `lbd` group a model of LBD's own choices is (LegendChoices -> "legend"), else ""."""
    from lbd.plot import style as st

    for name, field in st.LbdChoices.model_fields.items():
        if field.annotation is model:
            return name
    return ""


def _cell(text) -> str:
    """Text for one cell of a Markdown table: one line, `|` escaped."""
    return " ".join(str(text).split()).replace("|", "\\|")


def _value(v) -> str:
    """A setting's value as JSON, in `code` (a long one shortened)."""
    import json

    text = json.dumps(v, ensure_ascii=False)
    if len(text) > 60:
        text = text[:57] + "…"
    return f"`{_cell(text)}`"


# ---- matplotlib's settings (rcParams): the catalogue the Styles form is made from ------------


def rcparams_table() -> str:
    """The rcParams a style may set, one table per group (help from matplotlib's `matplotlibrc`
    template, else LBD's own words; matplotlib's default; LBD's built-in value), then the ones a
    style can't set, each with why. Made from `lbd.plot.style.catalogue()`, the list the Styles
    page's form is made from, for the matplotlib this site was built with."""
    import matplotlib

    from lbd.plot.style import catalogue

    items = catalogue()["rcparams"]
    out = [f"*matplotlib {matplotlib.__version__}.* Defaults are matplotlib's own; **LBD's built-in** is the "
           "value of LBD's built-in style (the `default` preset), where it sets one."]
    groups: dict = {}
    for it in items:
        if it["class"] == "allowed":
            groups.setdefault(it["group"], []).append(it)
    for group, rows in groups.items():
        out += ["", f"### `{group}`", "", "| Setting | matplotlib's default | LBD's built-in | Meaning |", "|---|---|---|---|"]
        for it in rows:
            builtin = _value(it["builtin"]) if "builtin" in it else ""
            bounds = f" (LBD allows {it['bounds'][0]:g} to {it['bounds'][1]:g})" if "bounds" in it else ""
            out.append(f"| `{it['key']}` | {_value(it['default'])} | {builtin} | {_cell(it['help'])}{bounds}{_anchor('rc-' + it['key'])} |")
    out += ["", "### Not in a style", "", "| Setting | Why |", "|---|---|"]
    for it in items:
        if it["class"] != "allowed":
            out.append(f"| `{it['key']}` | {_cell(it.get('why', ''))} |")
    return "\n".join(out)


def calls_table() -> str:
    """The calls LBD makes whose arguments a style's `kwargs` gives (`lbd.plot.style.CALLS`)."""
    from lbd.plot.style import kwargs_catalogue

    rows = ["| `kwargs.` | Draws | matplotlib's call | LBD's built-in | Settings that are rcParams instead |",
            "|---|---|---|---|---|"]
    for c in kwargs_catalogue():
        groups = ", ".join(f"`{g}.*`" for g in c["rc_groups"])
        rows.append(f"| `{c['call']}` | {_cell(c['what'])} | `{c['matplotlib']}` | "
                    f"{_value(c['builtin']) if c['builtin'] else ''} | {groups}{_anchor('kw-' + c['call'])} |")
    return "\n".join(rows)


def set_by_lbd_table() -> str:
    """What each plot type's drawing sets itself (`Kind.set_by_lbd`, `Kind.style_set_by_lbd`): a
    view's such setting is refused (in a saved view left out with a note); a style's is not used
    by that type."""
    from lbd.plot import kinds, render  # noqa: F401 - render registers the built-in types

    if "matrix" not in kinds.KINDS:
        kinds.load_types()
    def code(paths):
        return ", ".join(f"`{p}`" for p in paths)

    rows = ["| Plot type | In the view | In the style | Why |", "|---|---|---|---|"]
    for kind in kinds.KINDS.values():
        reasons: dict = {}
        for column, table in enumerate((kind.set_by_lbd, kind.style_set_by_lbd)):
            for path, why in table.items():
                reasons.setdefault(why, ([], []))[column].append(path)
        for why, (view, style) in reasons.items():
            rows.append(f"| {kind.title} | {code(view)} | {code(style)} | {_cell(why)} |")
    return "\n".join(rows)


# ---- plugins: the manifest reference -------------------------------------------------------


def _manifest_type(annotation, metadata=()) -> str:
    """Words for a manifest field's type (lbd.plugins.manifest's annotations)."""
    from pydantic import AfterValidator, BaseModel, BeforeValidator

    from lbd.plugins import manifest as mf

    named = {mf._plugin_id: "plugin id", mf._name: "name", mf._function: '`"module:function"`',
             mf._color: 'colour `"#rrggbb"`', mf._requires_lbd: "version range",
             mf._window_size: "`[width, height]`", mf._copies: 'whole number or `"any"`'}
    for m in metadata:
        if isinstance(m, (AfterValidator, BeforeValidator)) and m.func in named:
            return named[m.func]
    origin, args = typing.get_origin(annotation), typing.get_args(annotation)
    if origin is typing.Annotated:
        return _manifest_type(args[0], getattr(annotation, "__metadata__", ()))
    if origin is typing.Union and type(None) in args:
        return _manifest_type(next(a for a in args if a is not type(None)))
    if origin is typing.Union:                   # e.g. a list of results or "from_function"
        return " or ".join(_manifest_type(a) for a in args)
    if origin is typing.Literal:
        return ("one of " if len(args) > 1 else "") + ", ".join(f'`"{a}"`' for a in args)
    if origin in (list, typing.List):
        return f"list of {_manifest_type(args[0])}"
    if origin in (dict, typing.Dict):
        if args and typing.get_origin(args[1]) in (dict, typing.Dict):
            return "tables of JSON Schema"
        return f"table of {_manifest_type(args[1])}" if args else "table"
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return f"table ({annotation.__name__})"
    return {bool: "true/false", int: "integer", float: "number", str: "text"}.get(annotation, str(annotation))


def _manifest_default(field) -> str:
    if field.is_required():
        return "**required**"
    d = field.get_default(call_default_factory=True)
    if d is None:
        return "*none*"
    if hasattr(d, "model_dump"):
        return "its defaults"
    import json

    return f"`{_cell(json.dumps(d, ensure_ascii=False))}`"


def _manifest_rows(model, prefix: str = "") -> list:
    rows = ["| Key | Type | Default | Meaning |", "|---|---|---|---|"]
    for name, field in model.model_fields.items():
        typ = _manifest_type(field.annotation, field.metadata)
        rows.append(f"| `{prefix}{name}` | {typ} | {_manifest_default(field)} | {_cell(field.description or '')} |")
    return rows


def _sub_models(annotation) -> list:
    """The models inside a field's type (a table, or a list of tables), e.g. Signature, Result."""
    from pydantic import BaseModel

    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return [annotation]
    return [m for a in typing.get_args(annotation) for m in _sub_models(a)]


def _sub_tables(model) -> list:
    """For each key of `model` that is a table (or a list of tables): its own keys, below."""
    out = []
    for name, field in model.model_fields.items():
        for sub in _sub_models(field.annotation):
            out += [f"`{name}` ({sub.__name__}): {_cell(sub.__doc__ or '')}", "",
                    *_manifest_rows(sub, prefix=f"{name}."), ""]
    return out


def manifest_reference() -> str:
    """Every key of `lbd-plugin.toml`, made from the models in lbd.plugins.manifest: the top level,
    `[declares]`, and one table per contribution kind (`[[contributions.<kind>]]`), each followed
    by the keys of its sub-tables (`signature`, `values`, `results`, `columns`)."""
    from lbd.plugins import manifest as mf

    out = ["## The top level", "", *_manifest_rows(mf.Manifest), "",
           "`requires_plugins` is refused: " + mf.NOT_SUPPORTED_YET + ".", "", "## `[declares]`", ""]
    for name, field in mf.Declares.model_fields.items():
        out += [f"### `[declares.{name}]`", "", _cell(field.annotation.__doc__ or ""), "",
                *_manifest_rows(field.annotation), ""]
    out += ["## `[[contributions.<kind>]]`", ""]
    for kind, field in mf.Contributions.model_fields.items():
        model = typing.get_args(field.annotation)[0]
        out += [f"### `[[contributions.{kind}]]`", "", f"{_cell(model.__doc__ or '')} Where: {field.description}", "",
                *_manifest_rows(model), "", *_sub_tables(model)]
    return "\n".join(out)


MACROS = {"style_table": style_table, "rcparams_table": rcparams_table, "calls_table": calls_table,
          "set_by_lbd_table": set_by_lbd_table, "manifest_reference": manifest_reference}
# {{ name("Arg") }} or {{ name() }}, not in `code`
_MACRO = re.compile(r'(?<!`)\{\{\s*(' + "|".join(MACROS) + r')\(\s*(?:"(\w+)")?\s*\)\s*\}\}(?!`)')


def expand_macros(markdown: str) -> str:
    """The page with each {{ macro(...) }} (MACROS) replaced by what it makes."""
    def one(m):
        fn = MACROS[m.group(1)]
        return fn(m.group(2)) if m.group(2) else fn()

    return _MACRO.sub(one, markdown)


def on_page_markdown(markdown, page, config, files, **kwargs):
    if "{{" not in markdown:
        return markdown
    return expand_macros(markdown)


# ---- old addresses (plan 25) --------------------------------------------------------------
#
# scripts/redirects/<part>.yml:
#   pages:                       # a page that moved: its old address gets a small page
#     matlab.html: reference/matlab.html
#   anchors:                     # a section that moved off a page that still exists
#     viewer/explore.html#save-as-csv: viewer/data-out.html#save-as-csv
# Addresses are the built .html paths (use_directory_urls is off), relative to the site root.

REDIRECTS_DIR = SCRIPTS / "redirects"
_REDIRECTS: dict = {}
_ID = re.compile(r'\bid="([^"]+)"')


def _read_redirects() -> dict:
    import yaml

    pages: dict = {}
    anchors: dict = {}
    for f in sorted(REDIRECTS_DIR.glob("*.yml")) if REDIRECTS_DIR.is_dir() else []:
        data = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
        for key, table in (("pages", pages), ("anchors", anchors)):
            for old, new in (data.get(key) or {}).items():
                if old in table and table[old] != new:
                    log.warning(f"{f.name}: {old} is sent to {new} here and to {table[old]} in another file")
                table[old] = new
    return {"pages": pages, "anchors": anchors}


def _relative(from_page: str, target: str) -> str:
    """`target` (a site path, maybe with #anchor) as a link from the page at `from_page`."""
    path, _, anchor = target.partition("#")
    rel = os.path.relpath(path, os.path.dirname(from_page) or ".").replace(os.sep, "/")
    return rel + (f"#{anchor}" if anchor else "")


def on_post_page(output, page, config, **kwargs):
    """Help's GitHub link is a plain link; a page some of whose sections moved to other pages sends
    a visitor of such a section on."""
    output = _plain_repository_link(output)
    here = page.file.dest_uri
    moved = {old.partition("#")[2]: _relative(here, new) for old, new in _REDIRECTS.get("anchors", {}).items()
             if old.partition("#")[0] == here}
    if not moved:
        return output
    import json

    script = ("<script>(function(){var m=" + json.dumps(moved) + ";var a=decodeURIComponent("
              "location.hash.slice(1));if(m[a])location.replace(m[a]);})();</script>")
    return output.replace("</head>", script + "</head>", 1)


def _ids(site: Path, page: str) -> set:
    return set(_ID.findall((site / page).read_text(encoding="utf-8")))


def on_post_build(config, **kwargs):
    import html

    site = Path(config["site_dir"])
    for old, new in _REDIRECTS.get("pages", {}).items():
        path, _, anchor = new.partition("#")
        if (site / old).exists():
            log.warning(f"redirect from {old}: that page still exists; leave it out of scripts/redirects or delete the page")
            continue
        if not (site / path).is_file():
            log.warning(f"redirect from {old} to {new}: {path} isn't in the site")
            continue
        if anchor and anchor not in _ids(site, path):
            log.warning(f"redirect from {old} to {new}: {path} has no section #{anchor}")
        target = html.escape(_relative(old, new), quote=True)
        (site / old).parent.mkdir(parents=True, exist_ok=True)
        # The old page's sections that went elsewhere (anchors: entries keyed on this old address)
        # are sent to their own places; any other #anchor is kept when the new address has none.
        # Works from disk (file://) too.
        import json

        moved = {o.partition("#")[2]: _relative(old, n) for o, n in _REDIRECTS.get("anchors", {}).items()
                 if o.partition("#")[0] == old}
        rest = json.dumps(_relative(old, new)) + ('' if anchor else '+location.hash')
        script = (f"var m={json.dumps(moved)},a=decodeURIComponent(location.hash.slice(1));"
                  f"location.replace(m[a]||({rest}));")
        (site / old).write_text(
            '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Moved</title>'
            f'<meta http-equiv="refresh" content="0; url={target}">'
            f'<script>{script}</script>'
            f'</head><body><p>This page moved: <a href="{target}">{target}</a>.</p></body></html>\n',
            encoding="utf-8")
    for old, new in _REDIRECTS.get("anchors", {}).items():
        page, _, _ = old.partition("#")
        path, _, anchor = new.partition("#")
        if not (site / page).is_file():
            log.warning(f"redirect from {old}: {page} isn't in the site (a whole page that moved goes under pages:)")
        if not (site / path).is_file():
            log.warning(f"redirect from {old} to {new}: {path} isn't in the site")
        elif anchor and anchor not in _ids(site, path):
            log.warning(f"redirect from {old} to {new}: {path} has no section #{anchor}")
