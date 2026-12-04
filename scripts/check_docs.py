"""The docs check: what the code has must be on a docs page, and what the docs name must exist.

    uv run python scripts/check_docs.py              # the failing checks; exits 1 when one fails
    uv run python scripts/check_docs.py -v           # also every coverage gap and the reports
    uv run python scripts/check_docs.py --site DIR   # read a built site (mkdocs build -d DIR) too
    uv run python scripts/check_docs.py -v --search --site DIR   # also the search top 3 (Playwright)

Failing checks (each failure names the item, where it is in the code, and where to document it):

1. Coverage: every style field, plot setting, public function of each language, command-line
   flag, setting, environment variable and HTTP route is named on a docs page. Each language's
   pages come from its manifest (`[docs] pages` in languages/<id>/language.toml), else
   `reference/<id>.md` and `reference/<id>/`. A language without an extractor here fails.
   HTTP routes are checked both ways: a route on the HTTP API pages that server.py doesn't have
   fails too. Until every plan-25 lane is merged, coverage gaps are printed, not failed:
   COVERAGE_FAILS below.
2. Help targets: every docs address the viewer's UI opens (`docsUrl(...)`, `<HelpLink page=...
   anchor=...>` in viewer/web/src) exists, or scripts/redirects/*.yml sends it on.
3. UI names: every bold name on a user page (not under developers/) is a text of the UI
   (viewer/web/src: JSX text, string literals; template strings match as patterns; and the names
   the server sends the page to show: the operations' titles, `served_names`). Keys and
   mouse actions are allowed in bold when written as key names joined by "+" (Ctrl+S,
   Shift+click).
4. Language tabs: a page under examples/ or programs/ with code has, in each tab set that names a
   language, a tab for every language with a manifest; or its first line says "Python only"
   (another language's name works the same); or a table with a column per language.
5. Pictures: every picture a page names exists.

Reports (-v, never failing): pictures older than the UI files their pages name, page lengths
against their targets, paragraphs repeated across pages, and with --search the docs search's top
3 for the tasks in scripts/docs_tasks.json.

Items left out on purpose go into scripts/check_docs.toml, each with its reason. Only the pages in
the nav (mkdocs.yml) count. Nothing is skipped silently: an extractor that finds nothing fails.
"""

from __future__ import annotations

import argparse
import html
import inspect
import json
import re
import subprocess
import sys
import time
import tomllib
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

REPO = Path(__file__).resolve().parents[1]
DOCS = REPO / "docs"
UI = REPO / "viewer" / "web" / "src"
CONFIG = Path(__file__).with_name("check_docs.toml")
TASKS = Path(__file__).with_name("docs_tasks.json")

for _p in (REPO / "scripts", REPO / "languages" / "python" / "src", REPO / "viewer" / "src"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

# Plan 25: the other lanes are rewriting the docs, so coverage gaps are printed but don't fail
# yet. The main session sets this to True once every lane is merged.
COVERAGE_FAILS = True    # plan 25: on since every lane is merged (2026-11-26)

WORDS_PER_SCREEN = 350
HTTP_PAGES = ("developers/http-api",)      # developers/http-api.md, or one page per area under it


# ---------------------------------------------------------------- results


@dataclass
class Finding:
    check: str          # "coverage: style", "help targets", ...
    item: str           # what is missing or wrong
    where: str          # where it is (code or page)
    fix: str            # what to do


@dataclass
class Result:
    failures: List[Finding] = field(default_factory=list)
    gaps: List[Finding] = field(default_factory=list)         # coverage, while COVERAGE_FAILS is off
    reports: List[Tuple[str, List[str]]] = field(default_factory=list)


# ---------------------------------------------------------------- the docs


class _Loader:
    """yaml.SafeLoader that reads mkdocs.yml's !!python/name tags as nothing."""

    @staticmethod
    def make():
        import yaml

        class L(yaml.SafeLoader):
            pass

        L.add_multi_constructor("tag:yaml.org,2002:python/", lambda loader, suffix, node: None)
        return L


def nav_pages(mkdocs_yml: Path = REPO / "mkdocs.yml") -> List[str]:
    """The pages in the nav, in nav order (docs-relative .md paths)."""
    import yaml

    cfg = yaml.load(mkdocs_yml.read_text("utf-8"), Loader=_Loader.make())
    out: List[str] = []

    def walk(items):
        for it in items:
            if isinstance(it, str):
                out.append(it)
            elif isinstance(it, dict):
                for val in it.values():
                    if isinstance(val, str):
                        out.append(val)
                    else:
                        walk(val)

    walk(cfg["nav"])
    return [p for p in out if not p.startswith(("http:", "https:"))]


def strip_code(md: str) -> str:
    """The page without fenced code blocks (their lines become empty, so line numbers stay)."""
    out, fence = [], None
    for line in md.splitlines():
        m = re.match(r"^[ \t]*(```+|~~~+)", line)
        if fence is None and m:
            fence = m.group(1)
            out.append("")
            continue
        if fence is not None:
            if line.strip().startswith(fence):
                fence = None
            out.append("")
            continue
        out.append(line)
    return "\n".join(out)


def _expand_page(text: str) -> str:
    """The page as mkdocs sees it: the tables made from the code expanded, snippets included."""
    import mkdocs_hooks

    def table(m):
        fn = mkdocs_hooks.MACROS[m.group(1)]
        try:
            return fn(m.group(2)) if m.group(2) else fn()
        except ValueError:
            return m.group(0)

    text = mkdocs_hooks._MACRO.sub(table, text)

    def snippet(m):
        name, _, part = m.group(1).partition(":")
        path = REPO / name
        if not path.is_file():
            return m.group(0)
        body = path.read_text("utf-8")
        if part:
            s = re.search(rf"--8<-- \[start:{re.escape(part)}\](.*?)--8<-- \[end:{re.escape(part)}\]", body, re.S)
            body = s.group(1) if s else body
        return body

    return re.sub(r'--8<--\s+"([^"]+)"', snippet, text)


def _reference_docstrings(text: str) -> str:
    """What mkdocstrings renders for a page's `::: target` lines: docstrings and signatures."""
    out = []
    for target, opts in re.findall(r"^::: ([\w.]+)\n((?:[ \t]+.*\n?)*)", text, re.M):
        mod_name, _, attr = target.rpartition(".")
        try:
            obj = getattr(__import__(mod_name, fromlist=[attr]), attr)
        except Exception:
            try:
                obj = __import__(target, fromlist=["x"])
            except Exception:
                continue
        members = re.search(r"members:\s*\[([^\]]*)\]", opts)
        names = [m.strip() for m in members.group(1).split(",")] if members else None
        out.append(f"{target}\n{inspect.getdoc(obj) or ''}")
        try:
            out.append(f"{attr}{inspect.signature(obj)}")
        except (TypeError, ValueError):
            pass
        if inspect.isclass(obj) or inspect.ismodule(obj):
            for n, m in vars(obj).items():
                if n.startswith("_") or (names is not None and n not in names):
                    continue
                out.append(f"{attr}.{n}\n{inspect.getdoc(m) or ''}")
                try:
                    out.append(f"{n}{inspect.signature(m)}")
                except (TypeError, ValueError):
                    pass
    return "\n".join(out)


def _norm(s: str) -> str:
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    s = s.replace("…", "...").replace("\u00a0", " ")
    s = re.sub(r"\\([|*_`\[\]])", r"\1", s)                 # markdown escapes
    return re.sub(r"\s+", " ", s).strip().lower()


class Docs:
    """The text of the docs pages, as a reader finds it."""

    def __init__(self, pages: Dict[str, str], raw: Optional[Dict[str, str]] = None):
        self.pages = pages                   # docs-relative .md path -> text (expanded)
        self.raw = raw if raw is not None else pages    # the Markdown as written
        self.norm = {k: _norm(v) for k, v in pages.items()}

    def find(self, needle: str, within: Sequence[str] = (), word: bool = False) -> List[str]:
        """The pages (whose path starts with one of `within`, if given) that contain `needle`."""
        n = _norm(needle)
        if not n:
            return []
        # a whole word, also after a dot: `w.abort` documents a method `abort`
        pat = re.compile(r"(?<!\w)" + re.escape(n) + r"(?!\w)") if word else None
        hits = []
        for page, text in self.norm.items():
            if within and not page.startswith(tuple(within)):
                continue
            if (pat.search(text) if pat else n in text):
                hits.append(page)
        return hits


def load_docs(site: Optional[Path] = None, docs_dir: Path = DOCS, pages: Optional[List[str]] = None) -> Docs:
    """The nav's pages from the Markdown sources, or from a built site (which also holds the
    reference mkdocstrings generates)."""
    pages = nav_pages() if pages is None else pages
    raw = {p: (docs_dir / p).read_text("utf-8") for p in pages if p != "changelog.md" and (docs_dir / p).is_file()}
    if site is None:
        return Docs({p: _expand_page(t) + "\n" + _reference_docstrings(t) for p, t in raw.items()}, raw)
    text = {}
    for p in raw:
        f = site / p.replace(".md", ".html")
        if not f.is_file():
            text[p] = _expand_page(raw[p])
            continue
        body = f.read_text("utf-8", errors="replace")
        art = re.search(r"<article[^>]*>(.*?)</article>", body, re.S)
        body = art.group(1) if art else body
        body = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", body, flags=re.S)
        body = re.sub(r"<code>(.*?)</code>", lambda m: "`" + re.sub(r"<[^>]+>", "", m.group(1)) + "`", body, flags=re.S)
        text[p] = html.unescape(re.sub(r"<[^>]+>", " ", body))
    return Docs(text, raw)


# ---------------------------------------------------------------- the allow-list


class Allow:
    """scripts/check_docs.toml: `[allow.<kind>]` "item" = "reason", and `[targets]` page = screens."""

    def __init__(self, path: Path = CONFIG):
        self.path = path
        data = tomllib.loads(path.read_text("utf-8")) if path.is_file() else {}
        self.allow: Dict[str, Dict[str, str]] = data.get("allow", {})
        self.targets: Dict[str, float] = data.get("targets", {})
        self.used: Set[Tuple[str, str]] = set()

    def has(self, kind: str, item: str) -> bool:
        if item in self.allow.get(kind, {}):
            self.used.add((kind, item))
            return True
        return False

    def problems(self, kinds: Iterable[str]) -> List[Finding]:
        """Entries without a reason, and entries that match nothing any more (for the kinds run)."""
        out = []
        for kind, table in self.allow.items():
            for item, reason in table.items():
                if not str(reason).strip():
                    out.append(Finding("allow-list", f"[allow.{kind}] {item!r}", self.path.name,
                                       "give the reason it is left out"))
                elif kind in kinds and (kind, item) not in self.used:
                    out.append(Finding("allow-list", f"[allow.{kind}] {item!r}", self.path.name,
                                       "matches nothing any more: remove the entry"))
        return out


# ---------------------------------------------------------------- 1. coverage

@dataclass
class Item:
    kind: str           # the allow-list table: style, plot, cli, settings, env, routes, <language id>
    name: str
    where: str          # where in the code
    doc: str            # where to document it
    pages: List[str] = field(default_factory=list)
    note: str = ""      # why it counts as missing (when not simply absent)
    wrong: bool = False  # the docs name it, the code doesn't have it


def gaps_of(items: Iterable[Item], allow: "Allow") -> List[Finding]:
    """The items no docs page names (and those the docs name wrongly), less the allow-list."""
    out = []
    for it in items:
        if allow.has(it.kind, it.name) or (it.pages and not it.wrong):
            continue
        if it.wrong:
            out.append(Finding(f"coverage: {it.kind}", it.name, it.where, f"{it.note}: {it.doc}"))
        else:
            out.append(Finding(f"coverage: {it.kind}", it.name, it.where,
                               f"{it.note or 'on no docs page'}: document it on {it.doc}, "
                               f"or allow-list it in check_docs.toml [allow.{it.kind}] with a reason"))
    return out


def style_items(docs: Docs, style_cls=None, tabled: Optional[Set[str]] = None) -> List[Item]:
    """Every leaf setting of the Style model. A group shown by {{ style_table("X") }} on a page is
    documented by construction; otherwise its fields must be named in `code` on a styles/ page."""
    from pydantic import BaseModel

    if style_cls is None:
        from lbd.plot.style import Style as style_cls
    if tabled is None:
        tabled = set()
        for text in docs.raw.values():
            tabled |= set(re.findall(r'style_table\(\s*"(\w+)"\s*\)', text))
    items: List[Item] = []
    seen: Set[type] = set()

    def walk(model, path):
        for name, f in model.model_fields.items():
            ann = f.annotation
            subs = [a for a in (getattr(ann, "__args__", None) or (ann,)) if isinstance(a, type) and issubclass(a, BaseModel)]
            p = f"{path}.{name}" if path else name
            if subs:                                      # a group: its settings are the items
                if subs[0] not in seen:
                    seen.add(subs[0])
                    walk(subs[0], f"{p}.<name>" if getattr(ann, "__origin__", None) is dict else p)
                continue
            it = Item("style", p, f"lbd.plot.style.{model.__name__}.{name}",
                      f'a {{{{ style_table("{model.__name__}") }}}} on styles/settings.md')
            if model.__name__ in tabled:
                it.pages = ["(style table)"]
            else:
                it.pages = docs.find(f"`{name}`", ("styles/",)) or docs.find(p)
            items.append(it)

    walk(style_cls, "")
    if style_cls.__module__ == "lbd.plot.style":       # the real style: its matplotlib parts too
        items += style_catalogue_items(docs)
    return items


def _macro_on(docs: Docs, name: str, within: Sequence[str]) -> List[str]:
    """The pages (under `within`) that show the table {{ name() }} makes from the code."""
    pat = re.compile(r"\{\{\s*" + name + r"\(\s*\)\s*\}\}")
    return [p for p, t in docs.raw.items() if p.startswith(tuple(within)) and pat.search(strip_code(t))]


def style_catalogue_items(docs: Docs) -> List[Item]:
    """A style's matplotlib parts, from the catalogue the Styles form is made from: every rcParam a
    style may set (documented by {{ rcparams_table() }} on a styles/ page, else named there) and
    every call whose arguments `kwargs` gives (by {{ calls_table() }}, else `kwargs.<call>`)."""
    from lbd.plot.style import catalogue

    cat = catalogue()
    if not cat["rcparams"] or not cat["kwargs"]:
        raise RuntimeError("lbd.plot.style.catalogue() is empty: the rcParams or calls weren't found")
    rc_table = _macro_on(docs, "rcparams_table", ("styles/",))
    calls_table = _macro_on(docs, "calls_table", ("styles/",))
    items = []
    for it in cat["rcparams"]:
        if it["class"] != "allowed":
            continue
        key = it["key"]
        items.append(Item("style", f"rcparams.{key}", "lbd.plot.style.catalogue() (rcparams)",
                          "a {{ rcparams_table() }} on a styles/ page",
                          rc_table or docs.find(f"`{key}`", ("styles/",))))
    for c in cat["kwargs"]:
        items.append(Item("style", f"kwargs.{c['call']}", "lbd.plot.style.CALLS", "a {{ calls_table() }} on a styles/ page",
                          calls_table or docs.find(f"`kwargs.{c['call']}`", ("styles/",))))
    return items


def own_choices() -> Dict[str, List[str]]:
    """Each plot type's own choices (the view's `lbd.<type>`): the OPTIONS of its module, and a
    histogram's (all of them, as its check fills them in)."""
    from lbd.plot import bars, bars3d, groupmap, histogram, matrix, scatter

    out = {"matrix": list(matrix.OPTIONS), "bars": list(bars.OPTIONS), "bars3d": list(bars3d.OPTIONS),
           "scatter": list(scatter.OPTIONS), "heatmap": list(groupmap.OPTIONS),
           "histogram": list(histogram._check_options({}))}
    if not any(out.values()):
        raise RuntimeError("no plot type has choices of its own: the OPTIONS weren't found")
    return out


def plot_items(docs: Docs) -> List[Item]:
    """The view's keys (PLOT_SPEC_KEYS), the plot types (KINDS) and the keys each applies, each
    type's own choices (`lbd.<type>`), the view's lists of what LBD takes (mappable, kwargs, the
    calls' targets) and what each type sets itself (Kind.set_by_lbd: by {{ set_by_lbd_table() }},
    else named)."""
    from lbd.io import PLOT_SPEC_KEYS
    from lbd.plot import kinds, render, view  # noqa: F401 - render registers the built-in types

    page = ("styles/plot-settings.md",)
    doc = "the table on styles/plot-settings.md"
    items = [Item("plot", k, "lbd.io.PLOT_SPEC_KEYS", doc, docs.find(f"`{k}`", page)) for k in sorted(PLOT_SPEC_KEYS)]
    if "matrix" not in kinds.KINDS:
        kinds.load_types()
    if not kinds.KINDS:
        raise RuntimeError("lbd.plot.kinds.KINDS is empty: the plot types weren't found")
    for name, kd in sorted(kinds.KINDS.items()):
        items.append(Item("plot", f"kind {name}", f"lbd.plot.kinds.KINDS ({kd.title})", doc, docs.find(f"`{name}`", page)))
        for k in sorted(set(kd.applies) - set(PLOT_SPEC_KEYS)):
            items.append(Item("plot", f"{name}: {k}", "Kind.applies", doc, docs.find(f"`{k}`", page)))
    for name, keys in sorted(own_choices().items()):
        for k in keys:
            items.append(Item("plot", f"lbd.{name}.{k}", f"lbd.plot ({name}'s own choices)", doc,
                              docs.find(f"`{k}`", page)))
    for group, keys in (("mappable", view.MAPPABLE_KEYS), ("kwargs", view.VIEW_CALLS), ("calls on", view.TARGETS)):
        for k in keys:
            items.append(Item("plot", f"{group}: {k}", "lbd.plot.view", doc, docs.find(f"`{k}`", page)))
    table = _macro_on(docs, "set_by_lbd_table", page)
    for name, kd in sorted(kinds.KINDS.items()):
        for path in [*kd.set_by_lbd, *kd.style_set_by_lbd]:
            items.append(Item("plot", f"{name}: set by LBD {path}", "Kind.set_by_lbd",
                              "a {{ set_by_lbd_table() }} on styles/plot-settings.md",
                              table or docs.find(f"`{path}`", page)))
    return items


# --- languages: one extractor per language id; (name, where) for every public name


def _python_api(lang_dir: Path) -> List[Tuple[str, str]]:
    import lbd
    import lbd.plot

    out: List[Tuple[str, str]] = []
    for mod, prefix in ((lbd, "lbd"), (lbd.plot, "lbd.plot")):
        names = list(mod.__all__) + [n for n in sorted(vars(mod)) if not n.startswith("_") and n not in mod.__all__
                                     and (inspect.isfunction(getattr(mod, n)) or inspect.isclass(getattr(mod, n)))
                                     and getattr(getattr(mod, n), "__module__", "").startswith("lbd")
                                     and prefix == "lbd" and not hasattr(lbd.plot, n)]
        for n in dict.fromkeys(names):
            obj = getattr(mod, n)
            out.append((f"{prefix}.{n}", f"{prefix}.__all__" if n in mod.__all__ else prefix))
            if not callable(obj) or (inspect.isclass(obj) and issubclass(obj, BaseException)):
                continue
            targets = [(n, obj)]
            if inspect.isclass(obj):
                targets += [(f"{n}.{m}", f) for m, f in vars(obj).items()
                            if not m.startswith("_") and (callable(f) or isinstance(f, (property, classmethod, staticmethod)))
                            and m not in ("model_config", "model_fields")]
            for tn, f in targets:
                if tn != n:
                    out.append((f"{prefix}.{tn}", "method"))
                f = f.__func__ if isinstance(f, (classmethod, staticmethod)) else f
                if isinstance(f, property) or inspect.isclass(f) and f is not obj:
                    continue
                try:
                    sig = inspect.signature(f)
                except (TypeError, ValueError):
                    continue
                for pn, par in sig.parameters.items():
                    if pn in ("self", "cls") or pn.startswith("_") or par.kind in (par.VAR_POSITIONAL, par.VAR_KEYWORD):
                        continue
                    out.append((f"{prefix}.{tn}({pn})", "argument"))
    return out


def _matlab_api(lang_dir: Path) -> List[Tuple[str, str]]:
    out = []
    for p in sorted((lang_dir / "+lbd").glob("*.m")):
        text = p.read_text("utf-8")
        if not text.lstrip().startswith("classdef"):
            out.append((f"lbd.{p.stem}", p.name))
            continue
        cls = p.stem
        out.append((f"lbd.{cls}", p.name))
        public = True
        for line in text.splitlines():
            s = line.strip()
            if s.startswith("methods"):
                public = not re.search(r"Access\s*=\s*(private|protected)|Hidden", s)
            m = re.match(r"function\s+(?:\[?[\w, ~]*\]?\s*=\s*)?([\w.]+)\s*\(", s)
            if m and public and not m.group(1).startswith(("set.", "get.")) and m.group(1) != cls:
                out.append((f"{cls}.{m.group(1)}", p.name))
    return out


def _julia_api(lang_dir: Path) -> List[Tuple[str, str]]:
    out, seen = [], set()
    for p in sorted((lang_dir / "src").glob("*.jl")):
        text = p.read_text("utf-8")
        for names in re.findall(r"^export (.+)$", text, re.M):
            for n in (x.strip() for x in names.split("#")[0].split(",")):
                if n and n not in seen:
                    seen.add(n)
                    out.append((n, f"{p.name} (export)"))
        # documented but not exported: a docstring right before `function name` / `name(...) =`
        for m in re.finditer(r'"""\n(?:.*\n)*?"""\n(?:function\s+)?(?:Base\.)?(\w+!?)\s*\(', text):
            n = m.group(1)
            if n not in seen and not n.startswith("_"):
                seen.add(n)
                out.append((f"LBD.{n}", f"{p.name} (docstring)"))
    return out


EXTRACTORS: Dict[str, Callable[[Path], List[Tuple[str, str]]]] = {
    "python": _python_api, "matlab": _matlab_api, "julia": _julia_api,
}


@dataclass
class Lang:
    id: str
    name: str
    dir: Path
    pages: List[str]          # docs-relative pages (a path ending in / is a folder)


def languages(docs_dir: Path = DOCS) -> List[Lang]:
    """Every language with a manifest, and its docs pages."""
    from languages import discover

    out = []
    for lang in discover():
        pages = list((lang.data.get("docs") or {}).get("pages") or [])
        if not pages:
            pages = [p for p in (f"reference/{lang.id}.md", f"reference/{lang.id}/") if (docs_dir / p).exists()]
        out.append(Lang(lang.id, lang.name, lang.dir, pages or [f"reference/{lang.id}.md"]))
    return out


def language_items(docs: Docs, langs: Sequence[Lang], extractors=None) -> Tuple[List[Item], List[Finding]]:
    extractors = EXTRACTORS if extractors is None else extractors
    items, failures = [], []
    for lang in langs:
        ex = extractors.get(lang.id)
        if ex is None:
            failures.append(Finding("coverage: languages", f"{lang.name} ({lang.id})", f"languages/{lang.id}/language.toml",
                                    f"add an extractor for {lang.name}'s public names to EXTRACTORS in scripts/check_docs.py"))
            continue
        names = ex(lang.dir)
        if not names:
            failures.append(Finding("coverage: languages", f"{lang.name} ({lang.id})", f"languages/{lang.id}",
                                    "its extractor found no public names: fix the extractor in scripts/check_docs.py"))
        missing_pages = [p for p in lang.pages if p not in docs.pages and not any(k.startswith(p) for k in docs.pages)]
        for p in missing_pages:
            failures.append(Finding("coverage: languages", f"{lang.name}'s docs page {p}", f"languages/{lang.id}/language.toml",
                                    "[docs] pages names a page that isn't in the nav"))
        doc = " or ".join(lang.pages)
        for name, where in names:
            if name.endswith(")"):                       # an argument: f(x) -> the word x on the pages
                base, _, arg = name[:-1].partition("(")
                hits = docs.find(arg, lang.pages, word=True)
            else:
                short = name.split(".")[-1]
                hits = docs.find(name, lang.pages) or docs.find(short, lang.pages, word=True)
            items.append(Item(lang.id, name, f"languages/{lang.id}: {where}", doc, hits))
    return items, failures


def cli_items(docs: Docs, parser: Optional[argparse.ArgumentParser] = None) -> List[Item]:
    if parser is None:
        from lbd_viewer.cli import build_parser

        parser = build_parser()
    page = ("viewer/command-line.md",)
    items = []
    for action in parser._actions:
        if isinstance(action, argparse._HelpAction):
            continue
        for flag in action.option_strings or [action.dest]:
            if flag.startswith("-") and not flag.startswith("--") and len(action.option_strings) > 1:
                continue                                  # -p beside --port: one is enough
            needle = flag if flag.startswith("-") else action.dest
            items.append(Item("cli", flag, "viewer/src/lbd_viewer/cli.py build_parser()",
                              "the table on viewer/command-line.md", docs.find(f"`{needle}", page) or docs.find(needle, page, word=True)))
    if not items:
        raise RuntimeError("cli.py's build_parser() has no arguments")
    return items


def settings_names(ui_dir: Path = UI) -> List[Tuple[str, str]]:
    """(section title or setting name, id) from SECTIONS in SettingsDialog.tsx, in their order."""
    text = (ui_dir / "SettingsDialog.tsx").read_text("utf-8")
    m = re.search(r"export const SECTIONS\b.*?=\s*\[(.*?)\n\];", text, re.S)
    if not m:
        raise RuntimeError("SettingsDialog.tsx: SECTIONS not found")
    body = m.group(1)
    out = []
    for s in re.finditer(r'id:\s*"([\w.]+)",\s*(title|name):\s*"([^"]+)"|\[\s*"(\w+)",\s*"([^"]+)",\s*"[^"]*"\s*\]', body):
        if s.group(1):
            out.append((s.group(3), s.group(1)))
        else:
            out.append((s.group(5), f"explore.keep.{s.group(4)}"))
    return out


def settings_items(docs: Docs, ui_dir: Path = UI) -> List[Item]:
    """Each section and setting of the Settings dialog, by its UI name, on viewer/settings.md, in
    the dialog's order."""
    page = "viewer/settings.md"
    text = docs.norm.get(page, "")
    items, last, last_name = [], -1, ""
    for name, sid in settings_names(ui_dir):
        it = Item("settings", name, f"SettingsDialog.tsx SECTIONS ({sid})", f"{page}, in the dialog's order")
        pos = text.find(_norm(name).rstrip("."), last + 1)
        if pos >= 0:
            it.pages, last, last_name = [page], pos, name
        elif _norm(name) in text:
            it.note = f"on the page, but before {last_name!r}: the dialog's order"
        items.append(it)
    return items


_ENV_READ = re.compile(r"""(?:environ(?:\.get)?\(?\[?|getenv\(|ENV\[|get\(ENV,\s*|\$env:|\$\{?|env\.)\s*["']?(LBD_[A-Z][A-Z0-9_]*)""")


def env_items(docs: Docs) -> List[Item]:
    """LBD_* environment variables read anywhere in the repository's code."""
    files = subprocess.run(["git", "ls-files"], cwd=REPO, capture_output=True, text=True, check=True).stdout.split()
    names: Dict[str, Set[str]] = defaultdict(set)
    for f in files:
        if not f.endswith((".py", ".jl", ".m", ".ps1", ".sh", ".iss", ".yml", ".ts", ".tsx")) or f.startswith(("docs/", "planning/")):
            continue
        try:
            text = (REPO / f).read_text("utf-8", errors="replace")
        except OSError:
            continue
        for n in _ENV_READ.findall(text):
            names[n].add(f)
    return [Item("env", n, ", ".join(sorted(w))[:100], "the page that explains what it changes (developer pages count)",
                 docs.find(n, word=True)) for n, w in sorted(names.items())]


_ROUTE_CODE = re.compile(r'@app\.(get|post|put|delete|patch)\(\s*"([^"]+)"')
_ROUTE_DOC = re.compile(r"`((?:GET|POST|PUT|DELETE|PATCH)(?:\s*/\s*(?:GET|POST|PUT|DELETE|PATCH))*) (/[^` ]*)`")


# @app.api_route("/x", methods=["GET", "PUT"]): one route for several methods
_ROUTE_MANY = re.compile(r'@app\.api_route\(\s*"([^"]+)"\s*,\s*methods=\[([^\]]+)\]')
# app.mount("/docs", ...): every page under it, written on a page as `GET /docs/<page>`
_MOUNT = re.compile(r'app\.mount\(\s*"([^"]+)"')


def _route(path: str) -> str:
    """`/api/x/{name}`, `/api/x/{rest:path}`, `/api/x/<name>`, `/api/x/...` and `/api/x/{}` are one
    route: a path parameter, whatever it is called or however a page writes it."""
    path = path.split("?")[0] or "/"
    path = re.sub(r"/\.\.\.$", "/{}", path)
    return re.sub(r"\{[^}]+\}|<[^>]+>", "{}", path)


def route_items(docs: Docs, server_text: Optional[str] = None) -> Tuple[List[Item], List[Item]]:
    """(routes in server.py, routes on the HTTP API pages that server.py doesn't have)."""
    if server_text is None:
        server_text = (REPO / "viewer/src/lbd_viewer/server.py").read_text("utf-8")
    code = {(m.upper(), _route(p)) for m, p in _ROUTE_CODE.findall(server_text)}
    code |= {(m.strip().strip("\"'").upper(), _route(p)) for p, ms in _ROUTE_MANY.findall(server_text)
             for m in ms.split(",")}
    code |= {("GET", _route(p + "/{page}")) for p in _MOUNT.findall(server_text) if p != "/"}  # "/": the UI's own files
    if not code:
        raise RuntimeError("server.py: no @app.<method>(...) routes found")
    pages = [p for p in docs.raw if p.startswith(HTTP_PAGES)]
    documented: Dict[Tuple[str, str], str] = {}
    for p in pages:
        for ms, path in _ROUTE_DOC.findall(strip_code(docs.raw[p])):
            for m in re.split(r"\s*/\s*", ms):
                documented.setdefault((m, _route(path)), p)
    doc = "the HTTP API page of its area (developers/http-api*)"
    have = [Item("routes", f"{m} {p}", "viewer/src/lbd_viewer/server.py", doc,
                 [documented[(m, p)]] if (m, p) in documented else []) for m, p in sorted(code)]
    wrong = [Item("routes", f"{m} {p}", documented[(m, p)], "remove it from the page, or fix it to the route server.py has",
                  [documented[(m, p)]], note="on the page, but server.py has no such route", wrong=True)
             for m, p in sorted(set(documented) - code)]
    return have, wrong


def coverage(docs: Docs, allow: Allow) -> Tuple[List[Finding], List[Finding]]:
    """(gaps, failures that always fail: a missing extractor, a collector that broke)."""
    always: List[Finding] = []
    items: List[Item] = []
    collectors = [("style", lambda: style_items(docs)), ("plot", lambda: plot_items(docs)),
                  ("cli", lambda: cli_items(docs)), ("settings", lambda: settings_items(docs)),
                  ("env", lambda: env_items(docs))]
    for kind, fn in collectors:
        try:
            items += fn()
        except Exception as e:                       # a collector that breaks says so; nothing hides
            always.append(Finding(f"coverage: {kind}", "the collector failed", repr(e), "fix scripts/check_docs.py"))
    try:
        have, wrong = route_items(docs)
        items += have + wrong
    except Exception as e:
        always.append(Finding("coverage: routes", "the collector failed", repr(e), "fix scripts/check_docs.py"))
    try:
        lang_items, lang_fail = language_items(docs, languages())
        items += lang_items
        always += lang_fail
    except Exception as e:
        always.append(Finding("coverage: languages", "the collector failed", repr(e), "fix scripts/check_docs.py"))
    return gaps_of(items, allow), always


# ---------------------------------------------------------------- 2. Help targets


def help_targets(ui_dir: Path = UI) -> Tuple[List[Tuple[str, str, str]], List[Finding]]:
    """((page, anchor, file:line) for every docs address the UI opens, findings for calls whose
    address isn't a literal and so can't be checked)."""
    out, bad = [], []
    for f in sorted(list(ui_dir.glob("*.tsx")) + list(ui_dir.glob("*.ts"))):
        text = f.read_text("utf-8")
        for m in re.finditer(r"\bdocsUrl\(([^)]*)\)", text):
            line = text.count("\n", 0, m.start()) + 1
            args = m.group(1).strip()
            if f.name == "help.tsx" and args in ("page, anchor",):
                continue                                  # HelpLink's own call: its uses are below
            if f.name == "StyleForm.tsx" and args == "t.page, t.anchor":
                continue                                  # a setting's row in the settings tables (plan 32
                                                          # item 2): checked by tests/scripts/test_style_targets.py
            if text[max(0, m.start() - 9):m.start()].endswith("function "):
                continue
            lit = re.fullmatch(r'(?:"([^"]+)"(?:\s*,\s*"([^"]*)")?)?', args)
            if lit is None:
                bad.append(Finding("help targets", f"docsUrl({args})", f"{f.name}:{line}",
                                   "use literal strings, so the docs check can find the address"))
                continue
            out.append((lit.group(1) or "index.html", lit.group(2) or "", f"{f.name}:{line}"))
        for m in re.finditer(r"<HelpLink\b([^>]*)/?>", text):
            line = text.count("\n", 0, m.start()) + 1
            attrs = m.group(1)
            page = re.search(r'\bpage="([^"]+)"', attrs)
            anchor = re.search(r'\banchor="([^"]*)"', attrs)
            if page is None or re.search(r"\b(page|anchor)=\{", attrs):
                bad.append(Finding("help targets", f"<HelpLink{attrs[:60]}>", f"{f.name}:{line}",
                                   "give page= (and anchor=) as literal strings"))
                continue
            out.append((page.group(1), anchor.group(1) if anchor else "", f"{f.name}:{line}"))
    return out, bad


def read_redirects() -> Dict[str, Dict[str, str]]:
    import mkdocs_hooks

    return mkdocs_hooks._read_redirects()


def slugify(text: str) -> str:
    """The id Python-Markdown's toc gives a heading (mkdocs' default)."""
    from markdown.extensions.toc import slugify as md_slugify

    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)      # [text](link) -> text
    text = re.sub(r"[`*_]", "", text)
    text = re.sub(r"<[^>]+>", "", text)
    return md_slugify(html.unescape(text), "-")


def source_ids(md: str) -> Set[str]:
    """The ids of a Markdown page: its headings (as toc makes them), {#id} and id="..."."""
    ids: Set[str] = set()
    counts: Dict[str, int] = defaultdict(int)
    for line in strip_code(md).splitlines():
        h = re.match(r"^#{1,6}\s+(.*?)\s*#*\s*$", line)
        if h:
            title = h.group(1)
            attr = re.search(r"\{[^}]*#([\w-]+)[^}]*\}\s*$", title)
            if attr:
                ids.add(attr.group(1))
                continue
            slug = slugify(re.sub(r"\{[^}]*\}\s*$", "", title))
            ids.add(slug if counts[slug] == 0 else f"{slug}_{counts[slug]}")
            counts[slug] += 1
        ids |= set(re.findall(r'\bid="([^"]+)"', line))
        ids |= set(re.findall(r"\{[^}]*#([\w-]+)[^}]*\}", line))
    return ids


def check_help_targets(targets: List[Tuple[str, str, str]], ids_of: Callable[[str], Optional[Set[str]]],
                       redirects: Dict[str, Dict[str, str]]) -> List[Finding]:
    """`ids_of(page.html)`: the page's ids, or None if there is no such page."""
    out = []
    pages, anchors = redirects.get("pages", {}), redirects.get("anchors", {})
    for page, anchor, where in targets:
        ids = ids_of(page)
        if ids is None:
            new = pages.get(page)
            if new is None:
                out.append(Finding("help targets", page + (f"#{anchor}" if anchor else ""), where,
                                   f"{page} isn't in the site: fix the address, or send it on in scripts/redirects/<part>.yml (pages:)"))
                continue
            if not anchor or "#" in new:
                continue                                  # sent on (the build checks the target)
            page, ids = new.partition("#")[0], ids_of(new.partition("#")[0]) or set()
        if anchor and anchor not in ids and f"{page}#{anchor}" not in anchors:
            out.append(Finding("help targets", f"{page}#{anchor}", where,
                               f"{page} has no section #{anchor}: fix the anchor, or send it on in scripts/redirects/<part>.yml (anchors:)"))
    return out


def ids_from_sources(docs_dir: Path = DOCS) -> Callable[[str], Optional[Set[str]]]:
    def ids_of(page_html: str):
        md = docs_dir / page_html.replace(".html", ".md")
        return source_ids(md.read_text("utf-8")) if md.is_file() else None
    return ids_of


def ids_from_site(site: Path) -> Callable[[str], Optional[Set[str]]]:
    def ids_of(page_html: str):
        f = site / page_html
        if not f.is_file() or 'http-equiv="refresh"' in f.read_text("utf-8", errors="replace")[:600]:
            return None                                   # a redirect stub: not a page
        return set(re.findall(r'\bid="([^"]+)"', f.read_text("utf-8", errors="replace")))
    return ids_of


# ---------------------------------------------------------------- 3. UI names

KEY_WORDS = {"ctrl", "control", "shift", "alt", "option", "cmd", "command", "⌘", "⌥", "⇧", "meta", "win", "enter", "return",
             "esc", "escape", "tab", "space", "delete", "del", "backspace", "home", "end", "page up", "page down",
             "pageup", "pagedown", "up", "down", "left", "right", "arrow keys", "arrows", "←", "→", "↑", "↓",
             "click", "double-click", "right-click", "drag", "wheel", "scroll", "insert", "ins"}


def is_keys(name: str) -> bool:
    """A key or mouse action written as key names joined by "+": Ctrl+S, Shift+click, ⌘+Z, F2."""
    text = re.sub(r"\bpage (up|down)\b", r"page\1", name.strip().lower())
    text = re.sub(r"^([⌘⌥⇧⌃]+)(?=\S)", r"\1+", text)            # ⌘, (the Mac way) = ⌘+,
    parts = [p.strip() for p in re.split(r"\s*\+\s*|\s+/\s+|\s+(?=\S)", text) if p.strip()]
    if not parts:
        return False

    def one(p):
        return p in KEY_WORDS or re.fullmatch(r"f\d{1,2}|[a-z0-9]|[\[\]\\/.,;'`=\-−]", p) is not None
    return all(one(p) for p in parts) and (len(parts) > 1 or not re.fullmatch(r"[a-z]", parts[0]))


def _ui_norm(s: str) -> str:
    s = _norm(s)
    s = re.sub(r"(\s*(\.\.\.|:))+$", "", s)
    return s.strip(" ,;")


def _has_text(s: str) -> bool:
    """Has a letter or a symbol (⚙, ⟲, ?): a text a person reads, not only spaces and brackets."""
    import unicodedata

    return any(unicodedata.category(c)[0] in "LS" or c == "?" or (ord(c) > 127 and unicodedata.category(c)[0] == "P")
               for c in s if c not in "<>=|+-*/^~`$")


class UIText:
    """The texts of the UI: JSX text and string literals in viewer/web/src and its folders (*.tsx, *.ts), each
    with its file. Template strings and JSX with {expressions} match as patterns."""

    def __init__(self, ui_dir: Path = UI):
        self.exact: Dict[str, Set[str]] = defaultdict(set)
        self.patterns: List[Tuple[re.Pattern, str]] = []
        for f in sorted(list(ui_dir.rglob("*.tsx")) + list(ui_dir.rglob("*.ts"))):   # plugins/, ui/ too
            text = re.sub(r"/\*.*?\*/", " ", f.read_text("utf-8"), flags=re.S)
            text = re.sub(r"(?m)^\s*//.*$|(?<=[;,{}()\s])//[^\n\"'`]*$", " ", text)
            for s in self._strings(text):
                self._add(s, f.name)

    @staticmethod
    def _strings(text: str) -> Iterable[str]:
        for m in re.finditer(r'"((?:[^"\\\n]|\\.)*)"|\'((?:[^\'\\\n]|\\.)*)\'', text):
            yield m.group(1) if m.group(1) is not None else m.group(2)
        for m in re.finditer(r"`((?:[^`\\]|\\.)*)`", text):
            yield m.group(1)
        # JSX children: text between tags, with {expressions}: {"x"} is the text x, others a gap
        for m in re.finditer(r">((?:[^<>{}]|\{[^{}]*\})+)<", text):
            body = m.group(1)
            if not _has_text(re.sub(r"\{[^{}]*\}", "", body)):
                continue
            yield re.sub(r'\{\s*"([^"]*)"\s*\}|\{\s*\'([^\']*)\'\s*\}', lambda x: x.group(1) or x.group(2) or "", body)

    def _add(self, s: str, where: str):
        s = s.replace("\\n", " ").replace('\\"', '"').replace("\\'", "'")
        if not _has_text(s) or len(s) > 300:
            return
        if "${" in s or "{" in s:
            parts = re.split(r"\$\{[^{}]*\}|\{[^{}]*\}", s)
            if not any(re.search(r"[A-Za-z]{2}", p) for p in parts):
                return
            rx = r"\s*.*?\s*".join(re.escape(_norm(p)) for p in parts)
            self.patterns.append((re.compile(rx), where))
            for p in parts:                               # each literal part is a text of its own too
                if _ui_norm(p):
                    self.exact[_ui_norm(p)].add(where)
        else:
            self.exact[_ui_norm(s)].add(where)
            short = re.sub(r"\s*\([^()]*\)\s*$", "", s)      # "Reset columns (order and widths)"
            if short != s and _has_text(short):
                self.exact[_ui_norm(short)].add(where)

    def _one(self, n: str) -> Set[str]:
        hits = set(self.exact.get(n, ()))
        if not hits:
            hits = {w for rx, w in self.patterns if rx.fullmatch(n)}
        if not hits:                                      # "⟲ Reset view": an icon, then the name
            m = re.fullmatch(r"([^\w\s]+)\s+(.+)", n)
            if m and re.search(r"\w", m.group(2)):
                hits = self._one(m.group(2))
        return hits

    def where(self, name: str) -> Set[str]:
        """The files that show this text, or an empty set. A path of names ("⚙ → Library →
        Previews"), names side by side ("Log x / Log y") and a name with its choice ("Axes:
        Vertical") match when each part does."""
        n = _ui_norm(name)
        hits = self._one(n)
        if hits:
            return hits
        for sep in (r"\s*[→›]\s*", r"\s+/\s+", r":\s+"):
            parts = [p for p in re.split(sep, n) if p]
            if len(parts) > 1:
                found = [self.where(p) for p in parts]
                if all(found):
                    return set().union(*found)
        return set()


def served_names() -> List[Tuple[str, str]]:
    """Texts the page shows that the server sends it: the operations' titles (GET
    /api/operations, lbd.plot.operations), with where they come from."""
    from lbd.plot import operations

    return [(d["title"], "lbd/plot/operations.py") for d in operations.descriptors()]


def user_pages(pages: Iterable[str]) -> List[str]:
    return [p for p in pages if not p.startswith("developers/") and p != "changelog.md"]


def bold_names(md: str) -> List[Tuple[str, int]]:
    """(bold text, line) on a page, outside code."""
    body = strip_code(md)
    body = re.sub(r"`[^`\n]*`", lambda m: " " * len(m.group(0)), body)
    out = []
    for m in re.finditer(r"(?<![\\*])\*\*(?!\s)(.+?)(?<![\s\\])\*\*(?!\*)", body):
        out.append((m.group(1), body.count("\n", 0, m.start()) + 1))
    for m in re.finditer(r"<(b|strong)>(.+?)</\1>", body):
        out.append((m.group(2), body.count("\n", 0, m.start()) + 1))
    return out


def check_ui_names(docs: Docs, ui: UIText, allow: Allow) -> Tuple[List[Finding], Dict[str, List[Set[str]]]]:
    """(bold names that aren't UI texts, {page: for each bold name, the UI files that show it})."""
    out: List[Finding] = []
    files_of: Dict[str, List[Set[str]]] = defaultdict(list)
    for page in user_pages(docs.raw):
        for name, line in bold_names(docs.raw[page]):
            plain = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", name).strip()
            plain = re.sub(r"[`*]", "", plain)
            if is_keys(plain):
                continue
            hits = ui.where(plain)
            if hits:
                files_of[page].append(hits)
                continue
            if allow.has("ui_names", plain) or allow.has("ui_names", f"{page}: {plain}"):
                continue
            out.append(Finding("UI names", f"**{plain}**", f"{page}:{line}",
                               "bold is for names the UI shows: write it as the UI does (viewer/web/src), "
                               "use italics or a heading, or allow-list it in check_docs.toml [allow.ui_names] with a reason"))
    return out, files_of


# ---------------------------------------------------------------- 4. language tabs

TAB_PAGES = ("examples/", "programs/")


def check_tabs(docs: Docs, lang_names: Sequence[str], allow: Allow) -> List[Finding]:
    out = []
    names = {n.lower(): n for n in lang_names}
    for page in docs.raw:
        if not page.startswith(TAB_PAGES) or page.endswith("index.md"):
            continue
        md = docs.raw[page]
        if allow.has("tabs", page):
            continue
        body = re.sub(r"^---\n.*?\n---\n", "", md, flags=re.S)
        first = next((ln for ln in body.splitlines() if ln.strip() and not ln.startswith("#")), "")
        if re.search(r"\b(" + "|".join(re.escape(n) for n in lang_names) + r") only\b", first, re.I):
            continue
        # tab sets: consecutive `=== "Label"` lines at one indent, separated only by their content
        sets: List[Tuple[int, List[str]]] = []
        current: Optional[Tuple[int, List[str], str]] = None
        lines = md.splitlines()
        for i, line in enumerate(lines, 1):
            m = re.match(r'^(\s*)===\+?\s+"([^"]*)"', line)
            if m:
                indent = m.group(1)
                if current and current[2] == indent:
                    current[1].append(m.group(2))
                else:
                    current = (i, [m.group(2)], indent)
                    sets.append((i, current[1]))
                continue
            if current and line.strip() and not line.startswith(current[2] + "    ") and not line.startswith(current[2] + "\t"):
                if len(line) - len(line.lstrip()) <= len(current[2]):
                    current = None
        has_code = bool(re.search(r"^\s*```", md, re.M))
        lang_sets = [(i, labels) for i, labels in sets if any(lab.strip().lower() in names for lab in labels)]
        tables = [ln for ln in strip_code(md).splitlines() if ln.lstrip().startswith("|")
                  and all(re.search(rf"\b{re.escape(n)}\b", ln, re.I) for n in lang_names)]
        if not lang_sets:
            if has_code and not tables:
                out.append(Finding("language tabs", page, f"{page}",
                                   f"its code has no language tabs: a tab per language ({', '.join(lang_names)}; "
                                   "a tab may hold a one-line note), or a first line saying \"Python only\""))
            continue
        for i, labels in lang_sets:
            have = {lab.strip().lower() for lab in labels}
            missing = [names[n] for n in names if n not in have]
            if missing:
                out.append(Finding("language tabs", f"{page}: tabs {', '.join(labels)}", f"{page}:{i}",
                                   f"no tab for {', '.join(missing)}: add it (a one-line \"not in this language\" note will do)"))
    return out


# ---------------------------------------------------------------- 5. pictures


def pictures(md: str) -> List[Tuple[str, int]]:
    body = strip_code(md)
    out = []
    for m in re.finditer(r"!\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)|<img\b[^>]*\bsrc=\"([^\"]+)\"", body):
        ref = m.group(1) or m.group(2)
        if not ref.startswith(("http:", "https:", "data:")):
            out.append((ref.split("#")[0].split("?")[0], body.count("\n", 0, m.start()) + 1))
    return out


def check_pictures(docs: Docs, docs_dir: Path = DOCS) -> List[Finding]:
    out = []
    for page, md in docs.raw.items():
        for ref, line in pictures(md):
            if not (docs_dir / page).parent.joinpath(ref).resolve().is_file():
                out.append(Finding("pictures", ref, f"{page}:{line}",
                                   "no such file: make it (scripts/make_screenshots.py, scripts/make_gallery.py) or fix the path"))
    return out


def _commit_time(paths: Sequence[Path]) -> Dict[Path, int]:
    """Each path's last commit time; a path not committed (or changed since) counts as now."""
    rel = {p.resolve().relative_to(REPO.resolve()).as_posix(): p for p in paths}
    if not rel:
        return {}
    log = subprocess.run(["git", "log", "--format=%x00%ct", "--name-only", "--", *rel], cwd=REPO,
                         capture_output=True, text=True, encoding="utf-8").stdout
    changed = subprocess.run(["git", "status", "--porcelain", "--", *rel], cwd=REPO,
                             capture_output=True, text=True, encoding="utf-8").stdout
    now = int(time.time())
    out: Dict[Path, int] = {}
    for entry in log.split("\0")[1:]:
        stamp, *names = entry.strip().splitlines()
        for n in names:
            if n in rel and rel[n] not in out:
                out[rel[n]] = int(stamp)
    for line in changed.splitlines():
        n = line[3:].strip().strip('"')
        if n in rel:
            out[rel[n]] = now
    return {p: out.get(p, now) for p in paths}


def stale_screenshots(docs: Docs, files_of: Dict[str, List[Set[str]]]) -> List[str]:
    """Screenshots (scripts/make_screenshots.py's folders) older than a UI file whose names their
    pages show in bold (names found in at most two files: "Library" is in twenty)."""
    script = (REPO / "scripts/make_screenshots.py").read_text("utf-8")
    folders = [REPO.joinpath(*re.findall(r'"([^"]+)"', m)) for m in
               re.findall(r'^\w+_IMG\s*=\s*REPO((?:\s*/\s*"[^"]+")+)', script, re.M)]
    shown: Dict[Path, Set[str]] = defaultdict(set)
    for page, md in docs.raw.items():
        for ref, _ in pictures(md):
            p = (DOCS / page).parent.joinpath(ref).resolve()
            if p.is_file() and any(p.is_relative_to(f.resolve()) for f in folders):
                for names_files in files_of.get(page, []):
                    if len(names_files) <= 2:          # a name many files share says nothing
                        shown[p] |= names_files
    ui_files = sorted({UI / f for fs in shown.values() for f in fs})
    times = _commit_time(list(shown) + ui_files)
    out = []
    for pic, fs in sorted(shown.items()):
        newer = sorted(f for f in fs if times[UI / f] > times[pic])
        if newer:
            out.append(f"{pic.relative_to(DOCS).as_posix()}: older than {', '.join(newer)}")
    return out


# ---------------------------------------------------------------- reports


def words(s: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", s.lower())


def length_report(docs: Docs, targets: Dict[str, float]) -> List[str]:
    out = []
    for page, md in docs.raw.items():
        body = strip_code(re.sub(r"^---\n.*?\n---\n", "", md, flags=re.S))
        screens = len(words(body)) / WORDS_PER_SCREEN
        target = targets.get(page, targets.get("developers/" if page.startswith("developers/") else "default", 4))
        if screens > target:
            out.append(f"{page}: {screens:.1f} screens, target {target:g}")
    return out


def paragraphs(md: str) -> List[str]:
    text = strip_code(md)
    paras = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n\s*\n", text)]
    return [p for p in paras if len(p.split()) >= 12 and not p.startswith(("|", "!", "<", "#", "---", "==="))]


def repeat_report(docs: Docs, n: int = 8, min_shared: int = 3, fraction: float = 0.3) -> List[str]:
    """Paragraph pairs on different pages sharing at least 30 % of their word 8-grams."""
    grams = {}
    for page, md in docs.raw.items():
        if page.startswith("examples/"):
            continue
        for i, p in enumerate(paragraphs(md)):
            w = words(p)
            g = {" ".join(w[k:k + n]) for k in range(len(w) - n + 1)}
            if g:
                grams[(page, i)] = (g, p)
    index = defaultdict(set)
    for key, (g, _) in grams.items():
        for x in g:
            index[x].add(key)
    shared: Dict[tuple, int] = defaultdict(int)
    for keys in index.values():
        keys = sorted(keys)
        if len(keys) > 6:
            continue                                      # a stock phrase, not a repeated fact
        for a in range(len(keys)):
            for b in range(a + 1, len(keys)):
                if keys[a][0] != keys[b][0]:
                    shared[(keys[a], keys[b])] += 1
    out = []
    for (a, b), k in sorted(shared.items(), key=lambda kv: -kv[1]):
        frac = k / min(len(grams[a][0]), len(grams[b][0]))
        if k >= min_shared and frac >= fraction:
            out.append(f"{a[0]} / {b[0]} ({frac:.2f}): {grams[a][1][:90]}…")
    return out


def search_report(site: Path, tasks_file: Path = TASKS) -> List[str]:
    """The docs search as a reader uses it (offline, from disk): tasks whose answer page isn't in
    the top 3 for any of its words."""
    from playwright.sync_api import sync_playwright

    tasks = json.loads(tasks_file.read_text("utf-8"))
    out, passed = [], 0

    def page_of(href: str) -> str:
        path = href.split("#")[0].split("?")[0]
        if path.startswith("file:"):
            path = Path(path.replace("file:///", "").replace("%20", " ")).resolve().relative_to(site.resolve()).as_posix()
        return path.replace(".html", ".md")

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_context(offline=True).new_page()
        for t in tasks:
            best = None
            for words_ in t["search"]:
                page.goto((site / "index.html").resolve().as_uri())
                page.keyboard.press("s")
                page.locator("input[data-md-component='search-query']").press_sequentially(words_, delay=10)
                try:
                    page.wait_for_function("() => { const m = document.querySelector('.md-search-result__meta');"
                                           " return m && !/Initializing|Type to start/i.test(m.textContent); }", timeout=15000)
                except Exception:
                    pass                                  # no results in 15 s: reported as "gives nothing"
                page.wait_for_timeout(200)
                results = page.locator("li.md-search-result__item")
                top = [page_of(results.nth(i).locator("a").first.get_attribute("href") or "")
                       for i in range(min(3, results.count()))]
                if any(p in t["answer"] for p in top):
                    best = words_
                    break
                best = best or (words_, top)
            if isinstance(best, str):
                passed += 1
            else:
                out.append(f"{t['id']} {t['task']}: `{best[0]}` gives {', '.join(best[1]) or 'nothing'}; answer {', '.join(t['answer'])}")
        browser.close()
    return [f"{passed} of {len(tasks)} tasks have an answer page in the top 3"] + out


# ---------------------------------------------------------------- main


def run(site: Optional[Path] = None, verbose: bool = False, search: bool = False,
        coverage_fails: Optional[bool] = None, allow: Optional[Allow] = None) -> Result:
    coverage_fails = COVERAGE_FAILS if coverage_fails is None else coverage_fails
    allow = Allow() if allow is None else allow
    docs = load_docs(site)
    res = Result()

    gaps, always = coverage(docs, allow)
    res.failures += always
    (res.failures if coverage_fails else res.gaps).extend(gaps)

    targets, bad = help_targets()
    res.failures += bad
    if not targets:
        res.failures.append(Finding("help targets", "none found", "viewer/web/src", "fix help_targets() in scripts/check_docs.py"))
    res.failures += check_help_targets(targets, ids_from_site(site) if site else ids_from_sources(), read_redirects())

    ui = UIText()
    for text, where in served_names():
        ui._add(text, where)
    ui_fail, files_of = check_ui_names(docs, ui, allow)
    res.failures += ui_fail
    res.failures += check_tabs(docs, [lang.name for lang in languages()], allow)
    res.failures += check_pictures(docs)
    kinds = {"style", "plot", "cli", "settings", "env", "routes", "ui_names", "tabs"} | set(EXTRACTORS)
    res.failures += allow.problems(kinds)

    if verbose:
        res.reports.append(("Screenshots older than the UI files their pages name", stale_screenshots(docs, files_of)))
        res.reports.append(("Pages over their length target (screens of 350 words; targets in check_docs.toml)",
                            length_report(docs, allow.targets)))
        res.reports.append(("Paragraphs repeated across pages (share of 8-word runs)", repeat_report(docs)))
        if search:
            if site is None:
                res.reports.append(("Search", ["needs --site DIR (a built site)"]))
            else:
                res.reports.append(("Search: the tasks without an answer page in the top 3", search_report(site)))
        else:
            res.reports.append(("Search", ["not run: add --search --site DIR (needs Playwright's Chromium, about 2 minutes)"]))
    return res


def _print_findings(title: str, findings: List[Finding], limit: Optional[int] = None) -> None:
    print(f"\n{title} ({len(findings)})")
    by_check: Dict[str, List[Finding]] = defaultdict(list)
    for f in findings:
        by_check[f.check].append(f)
    for check, fs in by_check.items():
        print(f"  {check}: {len(fs)}")
        for f in fs[:limit] if limit else fs:
            print(f"    {f.item}  [{f.where}]\n        {f.fix}")
        if limit and len(fs) > limit:
            print(f"    … and {len(fs) - limit} more (-v lists them all)")


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("-v", "--verbose", action="store_true", help="every coverage gap, and the reports")
    ap.add_argument("--site", type=Path, help="a built site (mkdocs build -d DIR): its pages and anchors")
    ap.add_argument("--search", action="store_true", help="with -v and --site: the search's top 3 per task")
    ap.add_argument("--coverage-fails", action="store_true", help="fail on coverage gaps now (see COVERAGE_FAILS)")
    args = ap.parse_args(argv)
    t0 = time.time()
    res = run(args.site, args.verbose, args.search, coverage_fails=args.coverage_fails or None)
    if res.gaps:
        _print_findings("Coverage gaps (not failing until COVERAGE_FAILS is set, plan 25)", res.gaps,
                        None if args.verbose else 3)
    for title, lines in res.reports:
        print(f"\n{title} ({len(lines)})")
        for ln in lines:
            print(f"  {ln}")
    if res.failures:
        _print_findings("FAILED", res.failures)
        print(f"\ncheck_docs: {len(res.failures)} failure(s) ({time.time() - t0:.1f}s)")
        return 1
    print(f"\ncheck_docs: passed ({time.time() - t0:.1f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
