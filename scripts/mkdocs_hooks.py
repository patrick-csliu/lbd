"""MkDocs hooks for the LBD documentation.

- Shows the release version in the site name (from scripts/check_versions.py).
- Links the GitHub repository only in the published site (LBD_DOCS_PUBLISH=1): the Help inside
  the viewer asks nothing online.
- Replaces {{ style_table("FigureStyle") }} in a page with a table of that style group's
  settings (type, default, allowed values, description), generated from lbd.plot.style, so the
  documentation can never disagree with the code.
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
    if os.environ.get("LBD_DOCS_PUBLISH") != "1":
        # The Help inside the viewer (and a site opened from disk) never goes online: the theme's
        # repository widget would ask api.github.com on every page, also after "No, never go
        # online". Only the published site (docs.yml sets LBD_DOCS_PUBLISH=1) links the repository.
        config["repo_url"] = config["repo_name"] = config["edit_uri"] = None
    return config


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
    for name, field in model.model_fields.items():
        ann = field.annotation
        sub = [a for a in (typing.get_args(ann) or (ann,)) if isinstance(a, type) and issubclass(a, BaseModel)]
        desc = (field.description or "").replace("|", "\\|")
        if sub:
            rows.append(f"| `{name}` | group | | | {desc} → *{sub[0].__name__}* |")
            continue
        typ, allowed = _type_and_allowed(ann)
        limits = _limits(field)
        allowed = ", ".join(x for x in (allowed, limits) if x)
        rows.append(f"| `{name}` | {typ} | {_default(field)} | {allowed} | {desc} |")
    return "\n".join(rows)


def on_page_markdown(markdown, page, config, files, **kwargs):
    if "style_table(" not in markdown:
        return markdown
    return _TABLE.sub(lambda m: style_table(m.group(1)), markdown)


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
    """A page some of whose sections moved to other pages sends a visitor of such a section on."""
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
