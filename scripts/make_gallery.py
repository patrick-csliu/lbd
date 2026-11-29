"""Build the documentation's Examples section from the example programs in examples/.

    uv run python scripts/make_gallery.py           # run every example, write pictures, output and pages
    uv run python scripts/make_gallery.py --check   # check pages, outputs and pictures; write nothing

Each example has a Python script examples/python/<name>.py with a docstring (below) and its
"How it works" explanation <name>.md next to it (Markdown; link functions to the reference, e.g.
[lp.plot][lbd.plot.plot]). The same example in another language is examples/<language id>/<name>.<ext>,
whose first line is a comment `Uses: name, name, ...` (the functions it shows); the page shows
it from the next line on. The languages and their order come from languages/*/language.toml.

The docstring's `Section:` line says what the example is:

- `tasks`: one task in every language (`Page:` its page in docs/examples/tasks/). The page has a
  tab per language with the code and what it prints.
- `gallery`: a figure, docs/examples/<name>.md. The script saves its figure as <name>.png. With
  files in other languages, the page has a tab per language: they write the same data with the
  figure's settings saved in the file, and this script checks that lp.plot draws that file the
  same as the Python picture. Every gallery page (and the index) starts with a note that drawing
  from code is Python only, and what to do from another language (drawing_note).
- `styles`: pictures for the hand-written Style gallery (docs/examples/style-gallery.md): every
  <name>_*.png the script saves.

    Title line

    One or more paragraphs.

    Section: gallery
    Figure: what the figure shows.                (gallery)
    Code: what the code teaches.                  (gallery)
    Page: save-and-read                           (tasks)
    Tasks: Save a measurement and read it back    (names from TASKS)
    Uses: lbd.Dataset, lbd.plot.plot, ...

It writes, under docs/examples/: the pages, img/<name>.png, output/<name>.txt (Python) and
output/<name>.<language id>.txt (others), index.md, and the Gallery entries of the nav in mkdocs.yml.

--check fails when a page, the index or the nav differs from what the scripts make, when an
output is missing or (Python) differs, and when a picture differs from what the script draws
now by more than 0.1 % of its pixels (by more than 8 grey levels). Pictures are compared only
on the system and matplotlib version that made them (img/pictures.json): elsewhere fonts differ,
and the check says it skipped them.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples" / "python"
DOCS = ROOT / "docs" / "examples"
MKDOCS = ROOT / "mkdocs.yml"
PICTURES = DOCS / "img" / "pictures.json"
# the Gallery section of the nav (under Examples, plan 25): the markers and entries at its indent
NAV_START, NAV_END = "          # gallery:start  (written by scripts/make_gallery.py)", "          # gallery:end"

sys.path.insert(0, str(ROOT / "scripts"))
import languages as _languages  # noqa: E402

# Pages in docs/examples/ written by hand, not made from a script here.
HAND_WRITTEN = {"index", "style-gallery"}

# The order in the gallery: figures first, the style example last.
ORDER = ["curves_resonator", "heatmap_single_shot", "scatter_iq_readout", "subplots_wigner",
         "box_power_sweep", "logscale_noise", "statistics_computed", "quick_look", "styles_and_presets"]
# The task examples, in the order of their pages in the nav.
TASK_ORDER = ["save_and_read", "write_while_measuring", "variable_sweep", "large_file", "change_a_file",
              "categories", "data_points", "summary_table"]
STYLE_ORDER = ["styles_gallery"]

# The tasks of the index table, in its order. An example's "Tasks:" line must use these names,
# so the same task is always found under one name.
TASKS = [
    "Save a measurement and read it back",
    "Record measurement settings (metadata)",
    "Write while measuring, and recover a stopped file",
    "Sweep one axis with points chosen per point of another (axis group)",
    "Read part of a file larger than memory",
    "Add metadata, labels or a saved view to an existing file",
    "Name an axis's positions, or what a value's numbers stand for (categories)",
    "Store a vector or a matrix at each point (data points)",
    "Gather many files' settings into one table",
    "Plot a file like the viewer",
    "Plot data in memory (without a file)",
    "Plot numpy arrays quickly",
    "Mark points, lines and regions (matplotlib calls)",
    "Store the plot with the file (saved view)",
    "Export PDF, SVG and PNG",
    "Fix a unit prefix (MHz, mV, …)",
    "Override the style for one figure",
    "Your own matplotlib figure in the house style",
    "Combine panels with a shared axis",
    "Colour points by group with a legend",
    "Log axes",
    "Make and share a style (preset, style file, .mplstyle)",
    "Statistics and computed plots (mean ± std, histogram)",
]

def drawing_note(other_tabs: bool) -> str:
    """The note at the top of a page that draws from code (plan 28, item 1): a reader who starts
    copying from another language learns there that drawing from code is Python's, and what to do
    instead. `other_tabs`: the page has tabs for the other languages, which save the file."""
    save = "save the data in an `.lbd` file" + (" (as the other tabs do)" if other_tabs else "")
    return ('!!! info "Drawing from code is Python only"\n'
            "    The code below draws with `lbd.plot`, LBD's Python module. From another language, "
            f"{save} and open it in LBD Viewer, which draws the same figure.")


INDEX_NOTE = ('!!! info "Drawing from code is Python only"\n'
              "    The gallery's figures are drawn with `lbd.plot`, LBD's Python module. From another "
              "language, save the data in an `.lbd` file and open it in LBD Viewer, which draws the same "
              "figure.")

# Runs one example like a user would, but with LBD's warnings as errors: an example must be clean.
RUNNER = ("import runpy, sys, warnings, lbd; warnings.simplefilter('error', lbd.LBDWarning); "
          "runpy.run_path(sys.argv[1], run_name='__main__')")

# How a program in each language is run, in an empty folder holding a copy of it (MATLAB's `run`
# changes to the script's folder, so the copy keeps its files there). {file}: the copy's name.
RUN = {
    "python": [sys.executable, "-c", RUNNER, "{file}"],
    "matlab": ["matlab", "-batch", "addpath('{lang_dir}'); run('{file}')"],
    "julia": ["julia", "--project={lang_dir}", "--startup-file=no", "{file}"],
}
FIELDS = {"gallery": ("Figure", "Code", "Tasks", "Uses"), "tasks": ("Page", "Tasks", "Uses"),
          "styles": ("Tasks", "Uses")}


def languages() -> list:
    """(id, name) of every language with a manifest, in the manifests' order."""
    return [(lang.id, lang.name) for lang in sorted(_languages.discover(), key=lambda la: la.order)]


class Other:
    """The example in a language other than Python: examples/<id>/<name>.<ext>."""

    def __init__(self, lang: str, name: str, path: Path):
        self.lang, self.name, self.path = lang, name, path
        lines = path.read_text(encoding="utf-8").splitlines()
        m = re.match(r"^\W*Uses:\s*(.+)$", lines[0]) if lines else None
        if not m:
            raise SystemExit(f"{path.relative_to(ROOT)}: the first line must be a comment 'Uses: name, ...'")
        self.uses = [u.strip() for u in m.group(1).split(",") if u.strip()]
        self.code_lines = (2, len(lines))
        files = re.findall(r"[\"']([\w./-]+\.lbd)[\"']", path.read_text(encoding="utf-8"))
        self.file = files[-1] if files else None

    def output(self) -> Path:
        return DOCS / "output" / f"{self.name}.{self.lang}.txt"


class Example:
    def __init__(self, path: Path):
        self.path = path
        self.name = path.stem
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
        doc = ast.get_docstring(tree)
        if not doc:
            raise SystemExit(f"{path.name}: needs a docstring (title, text, Section:, ...)")
        # The page shows the code from the first line after the docstring (the docstring is the
        # page's text already); blank lines right after it are skipped too.
        lines_all = source.splitlines()
        first = tree.body[0].end_lineno
        while first < len(lines_all) and not lines_all[first].strip():
            first += 1
        self.code_lines = (first + 1, len(lines_all))
        lines = doc.splitlines()
        self.title = lines[0].strip()
        fields, text = {}, []
        for line in lines[1:]:
            key, _, value = line.partition(":")
            if key in ("Section", "Figure", "Code", "Page", "Tasks", "Uses") and value:
                fields[key] = value.strip()
            else:
                text.append(line)
        self.section = fields.get("Section")
        if self.section not in FIELDS:
            raise SystemExit(f"{path.name}: docstring needs the line 'Section: tasks', 'gallery' or 'styles'")
        missing = [k for k in FIELDS[self.section] if k not in fields]
        if missing:
            raise SystemExit(f"{path.name}: docstring needs the line(s) {', '.join(m + ':' for m in missing)}")
        self.text = "\n".join(text).strip()
        self.figure, self.code, self.page_name = fields.get("Figure"), fields.get("Code"), fields.get("Page")
        self.uses = [u.strip() for u in fields["Uses"].split(",") if u.strip()]
        self.tasks = [t.strip() for t in fields["Tasks"].split(";") if t.strip()]
        unknown = [t for t in self.tasks if t not in TASKS]
        if unknown:
            raise SystemExit(f"{path.name}: unknown task(s) {unknown}; use the names in TASKS in make_gallery.py")
        self.explanation = path.with_suffix(".md")
        if not self.explanation.is_file():
            raise SystemExit(f"{path.name}: needs its explanation {self.explanation.name} next to it")
        self.others = []
        for lang, _ in languages():
            if lang == "python":
                continue
            found = sorted((ROOT / "examples" / lang).glob(f"{self.name}.*"))
            if found:
                self.others.append(Other(lang, self.name, found[0]))

    # ---- where things go ----
    def doc_page(self) -> Path:
        if self.section == "tasks":
            return DOCS / "tasks" / f"{self.page_name}.md"
        return DOCS / f"{self.name}.md"

    def link(self) -> str:
        """The page, relative to docs/examples/."""
        return self.doc_page().relative_to(DOCS).as_posix()

    def output(self) -> Path:
        return DOCS / "output" / f"{self.name}.txt"

    def pictures(self) -> list:
        return [f"{self.name}.png"] if self.section == "gallery" else []

    def printed(self) -> bool:
        return self.output().is_file() and bool(self.output().read_text(encoding="utf-8").strip())

    def languages(self) -> str:
        names = dict(languages())
        return ", ".join(names[x] for x in ["python", *(o.lang for o in self.others)] if x in names)

    # ---- pages ----
    def _python_tab(self, check: bool) -> str:
        rel = self.path.relative_to(ROOT).as_posix()
        return (("<!-- no-check -->\n" if not check else "")
                + f'```python title="{self.path.name}"\n--8<-- "{rel}:{self.code_lines[0]}:{self.code_lines[1]}"\n```\n')

    def _other_tab(self, o: Other) -> str:
        rel = o.path.relative_to(ROOT).as_posix()
        return f'```{o.lang} title="{o.path.name}"\n--8<-- "{rel}:{o.code_lines[0]}:{o.code_lines[1]}"\n```\n'

    def _python_uses(self, up: str = "") -> str:
        return "Functions used: " + ", ".join(f"[`{u.replace('lbd.plot.', 'lp.')}`][{u}]" for u in self.uses)

    def _other_uses(self, o: Other, up: str) -> str:
        names = dict(languages())
        ref = ROOT / "docs" / "reference" / f"{o.lang}.md"
        link = f" ([{names[o.lang]} reference]({up}reference/{o.lang}.md))" if ref.is_file() else ""
        return f"Functions used{link}: " + ", ".join(f"`{u}`" for u in o.uses)

    @staticmethod
    def _tabs(tabs: list) -> str:
        """Content tabs: [(title, markdown)] indented under === lines."""
        out = []
        for title, body in tabs:
            indented = "\n".join(("    " + line) if line.strip() else "" for line in body.strip("\n").split("\n"))
            out.append(f'=== "{title}"\n\n{indented}\n')
        return "\n".join(out)

    def page(self) -> str:
        return self.task_page() if self.section == "tasks" else self.gallery_page()

    def task_page(self) -> str:
        names = dict(languages())
        tabs = [(names["python"], self._python_tab(check=True)
                 + f'\n```text title="It prints"\n--8<-- "docs/examples/output/{self.name}.txt"\n```\n\n'
                 + self._python_uses())]
        for o in self.others:
            tabs.append((names[o.lang], self._other_tab(o)
                         + f'\n```text title="It prints"\n--8<-- "docs/examples/output/{o.name}.{o.lang}.txt"\n```\n\n'
                         + self._other_uses(o, "../../")))
        return f"""---\n# Help search (plan 25): a task example ranks below the guide page that explains the same words.\nsearch:\n  boost: 0.5\n---\n# {self.title}

{self.text}

{self._tabs(tabs)}
## How it works

--8<-- "{self.explanation.relative_to(ROOT).as_posix()}"

<small>Each tab runs as it is, in an empty folder, and writes its files there. This page is made
from `examples/*/{self.name}.*` by `scripts/make_gallery.py`.</small>
"""

    def gallery_page(self) -> str:
        names = dict(languages())
        output = f"""
<!-- no-check -->
```text title="Printed output"
--8<-- "docs/examples/output/{self.name}.txt"
```
""" if self.printed() else ""
        if self.others:
            tabs = [(names["python"], self._python_tab(check=False))]
            for o in self.others:
                drawn = f'`lp.plot("{o.file}")` in Python' if o.file else "`lp.plot` in Python"
                tabs.append((names[o.lang], f"The same data, with the figure's settings saved in the file: "
                             f"LBD Viewer, or {drawn}, draws the figure below from it.\n\n"
                             + self._other_tab(o)))
            code = self._tabs(tabs)
        else:
            code = self._python_tab(check=False)
        first = f"{drawing_note(other_tabs=bool(self.others))}\n\n{self.text}"
        uses = self._python_uses() + "".join(f"\n\n{self._other_uses(o, '../')}" for o in self.others)
        return f"""# {self.title}

{first}

Figure
:   {self.figure}

Code
:   {self.code}

{code}
## Result

![{self.title}](img/{self.name}.png)
{output}
## How it works

--8<-- "{self.explanation.relative_to(ROOT).as_posix()}"

{uses}

<small>To run it, copy the code into a file and run it in an empty folder: it writes its figure
and files there. This page is made from `examples/*/{self.name}.*` by `scripts/make_gallery.py`.</small>
"""


def _load(order: list, section: str) -> list:
    exs = []
    for n in order:
        path = EXAMPLES / f"{n}.py"
        if not path.is_file():
            raise SystemExit(f"{n} is in make_gallery.py's lists, but {path.relative_to(ROOT)} is missing")
        e = Example(path)
        if e.section != section:
            raise SystemExit(f"{path.name}: says 'Section: {e.section}', but make_gallery.py lists it under {section}")
        exs.append(e)
    return exs


def examples() -> list:
    """The gallery's examples (Section: gallery), in ORDER."""
    found = {p.stem for p in EXAMPLES.glob("*.py")}
    listed = set(ORDER) | set(TASK_ORDER) | set(STYLE_ORDER)
    if found - listed:
        raise SystemExit(f"examples not in make_gallery.py's ORDER, TASK_ORDER or STYLE_ORDER: {sorted(found - listed)}")
    return _load(ORDER, "gallery")


def tasks() -> list:
    return _load(TASK_ORDER, "tasks")


def styles() -> list:
    return _load(STYLE_ORDER, "styles")


def task_table(exs) -> str:
    """One row per task: its examples, and the languages they are in (Python only, or every one)."""
    rows = ["| I want to … | Example | Languages |", "|---|---|---|"]
    for task in TASKS:
        users = [e for e in exs if task in e.tasks]
        if not users:
            continue
        pages = ", ".join(f"[{e.title if e.section == 'tasks' else e.title.split(':')[0]}]"
                          f"({'style-gallery.md' if e.section == 'styles' else e.link()})" for e in users)
        langs = sorted({lang for e in users for lang in e.languages().split(", ")},
                       key=[name for _, name in languages()].index)
        rows.append(f"| {task} | {pages} | {', '.join(langs)} |")
    return "\n".join(rows)


def index(gallery, task_list, style_list) -> str:
    tasks_md = "\n".join(f"- [{e.title}]({e.link()})" for e in task_list)
    cards = []
    for e in gallery:
        cards.append(f"""-   [![{e.title}](img/{e.name}.png)]({e.name}.md)

    [{e.title}]({e.name}.md)

    {e.code}
""")
    return """# Examples

Short programs that do one task each, in every language, and a gallery of figures with the code
that draws them.

Each example runs as it is in an empty folder and saves its `.lbd` files there: open that folder
in LBD Viewer's Library to look at them. (The repository's `examples/make_examples.py` writes a few
more sample files.)

""" + INDEX_NOTE + """

## Find an example by task

""" + task_table([*task_list, *gallery, *style_list]) + """

## Tasks

""" + tasks_md + """

## Gallery

<div class="grid cards" markdown>

""" + "\n".join(cards) + """
</div>

## Style gallery

[One dataset in six looks](style-gallery.md), each with the style that draws it.

[![One dataset in six looks](img/styles_gallery_thesis.png){ width="360" }](style-gallery.md)
"""


def nav(exs) -> str:
    # The part of the title before ':' ("Heat map: single-shot ..." -> "Heat map"), quoted for YAML.
    return "\n".join(f"          - {json.dumps(e.title.split(':')[0])}: examples/{e.name}.md" for e in exs)


def set_nav(text: str, entries: str) -> str:
    start, end = text.index(NAV_START), text.index(NAV_END)
    return text[: start + len(NAV_START)] + "\n" + entries + "\n" + text[end:]


# ---- running ----------------------------------------------------------------------------------

def run(path: Path, lang: str, folder: Path, config: Path) -> str:
    """Run one program in `folder` (made empty) and return what it printed; SystemExit if it fails."""
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    if lang != "python":
        shutil.copy(path, folder / path.name)
    lang_dir = ROOT / "languages" / lang
    cmd = [part.replace("{file}", path.name if lang != "python" else str(path)).replace("{lang_dir}", str(lang_dir))
           for part in RUN[lang]]
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "LBD_CONFIG_DIR": str(config), "MPLBACKEND": "Agg"}
    r = subprocess.run(cmd, cwd=folder, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise SystemExit(f"{path.relative_to(ROOT)} failed:\n{r.stdout}{r.stderr}")
    return r.stdout


def can_run(lang: str) -> bool:
    return lang in RUN and shutil.which(RUN[lang][0]) is not None


def pictures_differ(a: Path, b: Path) -> str:
    """'' when the two PNGs are the same to the eye, else how they differ."""
    import matplotlib.image as mpimg
    import numpy as np

    x, y = mpimg.imread(a), mpimg.imread(b)
    if x.shape != y.shape:
        return f"size {x.shape[1]} × {x.shape[0]} instead of {y.shape[1]} × {y.shape[0]}"
    grey = lambda im: im[..., :3].mean(axis=-1) * 255 if im.ndim == 3 else im * 255  # noqa: E731
    share = float((np.abs(grey(x) - grey(y)) > 8).mean())
    return f"{share:.2%} of its pixels differ" if share > 0.001 else ""


def made_here() -> dict:
    import matplotlib
    return {"system": platform.system(), "matplotlib": matplotlib.__version__}


def drawn_same(e: Example, o: Other, folder: Path, config: Path) -> str:
    """'' when lp.plot draws the file another language wrote like the Python picture."""
    if not o.file or not (folder / o.file).is_file():
        return f"{o.path.relative_to(ROOT)} wrote no {o.file or '.lbd file'}"
    code = ("import sys, lbd.plot as lp; lp.save(lp.plot(sys.argv[1]), sys.argv[2])")
    env = {**os.environ, "LBD_CONFIG_DIR": str(config), "MPLBACKEND": "Agg", "PYTHONIOENCODING": "utf-8"}
    png = folder / "drawn.png"
    r = subprocess.run([sys.executable, "-c", code, str(folder / o.file), str(png)], env=env,
                       capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        return f"lp.plot couldn't draw {o.file} from {o.path.name}:\n{r.stderr}"
    why = pictures_differ(png, DOCS / "img" / f"{e.name}.png")
    return f"lp.plot draws {o.file} from {o.path.name} unlike the Python picture: {why}" if why else ""


# ---- check and write -------------------------------------------------------------------------

def check(exs=None) -> list:
    """Problems: pages, index, nav, outputs or pictures that don't match the scripts."""
    gallery = exs if exs is not None else examples()
    task_list, style_list = tasks(), styles()
    everything = [*gallery, *task_list, *style_list]
    problems = []
    for e in [*gallery, *task_list]:
        page = e.doc_page()
        if not page.is_file() or page.read_text(encoding="utf-8") != e.page():
            problems.append(f"{page.relative_to(ROOT)} is out of date")
    for e in task_list:
        for f in [e.output(), *(o.output() for o in e.others)]:
            if not f.is_file():
                problems.append(f"{f.relative_to(ROOT)} is missing")
        if f"examples/{e.link()}" not in MKDOCS.read_text(encoding="utf-8"):
            problems.append(f"the nav in mkdocs.yml has no examples/{e.link()}")
    idx = DOCS / "index.md"
    if not idx.is_file() or idx.read_text(encoding="utf-8") != index(gallery, task_list, style_list):
        problems.append("docs/examples/index.md is out of date")
    text = MKDOCS.read_text(encoding="utf-8")
    if set_nav(text, nav(gallery)) != text:
        problems.append("the Gallery nav in mkdocs.yml is out of date")
    pages = {p.stem for p in DOCS.glob("*.md")} - HAND_WRITTEN
    stale = sorted(pages - {e.name for e in gallery})
    if stale:
        problems.append(f"pages without an example: {stale}")
    # The docs home page shows some examples by hand: their figures and pages must exist.
    home = (ROOT / "docs" / "index.md").read_text(encoding="utf-8")
    for link in sorted(set(re.findall(r"\(examples/([\w/.-]+\.(?:png|md))", home))):
        if not (DOCS / link).is_file():
            problems.append(f"docs/index.md links to examples/{link}, which doesn't exist")

    # Run the Python scripts: their pictures and (tasks) what they print must be what is shown.
    made = json.loads(PICTURES.read_text(encoding="utf-8")) if PICTURES.is_file() else None
    compare = made == made_here()
    if not compare:
        print(f"pictures not compared: they were made with {made}, this is {made_here()}")
    with tempfile.TemporaryDirectory(prefix="lbd-gallery-check-") as tmp:
        for e in everything:
            out = run(e.path, "python", Path(tmp) / e.name, Path(tmp) / "config" / e.name)
            if e.section == "tasks" and e.output().is_file() and e.output().read_text(encoding="utf-8") != out:
                problems.append(f"{e.output().relative_to(ROOT)} differs from what {e.path.name} prints now")
            if not compare:
                continue
            for png in sorted((Path(tmp) / e.name).glob("*.png")):
                shown = DOCS / "img" / png.name
                if not shown.is_file():
                    problems.append(f"{shown.relative_to(ROOT)} is missing")
                elif why := pictures_differ(png, shown):
                    problems.append(f"{shown.relative_to(ROOT)} is stale ({e.path.name} draws it differently: {why})")
    return problems


def write_all() -> int:
    gallery, task_list, style_list = examples(), tasks(), styles()
    for sub in ("img", "output", "tasks"):
        (DOCS / sub).mkdir(parents=True, exist_ok=True)
    pictures, outputs = set(), set()
    with tempfile.TemporaryDirectory(prefix="lbd-gallery-") as tmp:
        for e in [*gallery, *task_list, *style_list]:
            print(f"running {e.path.name}", flush=True)
            folder, config = Path(tmp) / e.name, Path(tmp) / "config" / e.name
            out = run(e.path, "python", folder, config)
            made = sorted(folder.glob("*.png"))
            for need in e.pictures():
                if not (folder / need).is_file():
                    raise SystemExit(f"{e.path.name} must save its figure as {need}")
            if e.section == "styles" and not made:
                raise SystemExit(f"{e.path.name} saved no picture")
            for png in made if e.section != "tasks" else []:
                if e.section == "gallery" and png.name != f"{e.name}.png":
                    continue
                shutil.copy(png, DOCS / "img" / png.name)
                pictures.add(png.name)
            if e.section != "styles":
                e.output().write_text(out, encoding="utf-8", newline="\n")
                outputs.add(e.output().name)
            for o in e.others:
                outputs.add(o.output().name)
                if not can_run(o.lang):
                    print(f"  {o.lang}: not installed here, kept {o.output().relative_to(ROOT)} as it is")
                    continue
                print(f"running {o.path.relative_to(ROOT)}", flush=True)
                ofolder = Path(tmp) / f"{e.name}.{o.lang}"
                printed = run(o.path, o.lang, ofolder, config)
                if e.section == "tasks":
                    o.output().write_text(printed, encoding="utf-8", newline="\n")
                elif why := drawn_same(e, o, ofolder, config):
                    raise SystemExit(why)
            if e.section != "styles":
                e.doc_page().write_text(e.page(), encoding="utf-8", newline="\n")
    for old in DOCS.glob("img/*.png"):            # pictures of examples that were removed
        if old.name not in pictures:
            old.unlink()
    for old in DOCS.glob("output/*.txt"):
        if old.name not in outputs:
            old.unlink()
    for old in DOCS.glob("*.md"):
        if old.stem not in HAND_WRITTEN and old.stem not in ORDER:
            old.unlink()
    PICTURES.write_text(json.dumps(made_here()) + "\n", encoding="utf-8", newline="\n")
    (DOCS / "index.md").write_text(index(gallery, task_list, style_list), encoding="utf-8", newline="\n")
    MKDOCS.write_text(set_nav(MKDOCS.read_text(encoding="utf-8"), nav(gallery)), encoding="utf-8", newline="\n")
    print(f"{len(gallery)} gallery, {len(task_list)} task and {len(style_list)} style examples -> docs/examples/")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="check pages, outputs and pictures; write nothing")
    args = ap.parse_args(argv)
    if args.check:
        problems = check()
        for p in problems:
            print("out of date:", p)
        if problems:
            print("run: uv run python scripts/make_gallery.py")
        return 1 if problems else 0
    return write_all()


if __name__ == "__main__":
    sys.exit(main())
