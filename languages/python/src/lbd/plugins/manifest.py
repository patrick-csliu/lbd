"""A plugin's manifest, `lbd-plugin.toml`: what the plugin adds and declares, read without running it.

LBD reads everything a plugin adds from this file ("declare first, run later"): the menus, forms,
places and declarations are known before any of the plugin's code is imported. The models below
are the manifest's whole schema, and the source of the manifest reference in the docs
(docs/developers/plugins/manifest.md is made from them, so the two can't disagree).

Rules:

- Every key is known. An unknown key is refused with its place in the file
  (`[[contributions.analyses]] 2: unknown key 'acepts'`), never ignored: a typo would otherwise
  silently drop a setting.
- No plugin needs another plugin, for now. `requires_plugins` is refused with the reason
  ("needing other plugins isn't supported yet"); the manifest's own version `lbd_plugin_api` keeps
  room to add it later.
- Parameters and settings are JSON Schema (draft 2020-12) with LBD's keywords
  (`lbd.plugins.schema`).
- Version, description, author and licence come from the package's metadata (`pyproject.toml`),
  never repeated here.

`read(path)` reads and checks a manifest file and returns a `Manifest`, or raises `ManifestError`
with every problem found, each with its place in the file.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Annotated, Any, Dict, List, Literal, Optional, Sequence, Tuple, Union

from lbd.io import A_PLUGIN

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, ValidationError, field_validator, model_validator

from . import schema as _schema

PLUGIN_API = 1                      # the plugin API this LBD knows (manifest + Python API)
MANIFEST_NAME = "lbd-plugin.toml"
NOT_SUPPORTED_YET = "needing other plugins isn't supported yet"

ID_PATTERN = re.compile(r"^lbd-[a-z][a-z0-9]*(-[a-z0-9]+)*$")
RESERVED_IDS = ("lbd-viewer", "lbd-plot", "lbd-core")      # and every id starting with lbd-plugin
NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
FUNCTION_PATTERN = re.compile(r"^[A-Za-z_]\w*(\.[A-Za-z_]\w*)*:[A-Za-z_]\w*(\.[A-Za-z_]\w*)*$")
COLOR_PATTERN = re.compile(r"^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
PAGES = ("library", "explore", "figure")
FILE_KINDS = ("lbd", "style", "image")                       # LBD's kinds of file; else an ending
ENDING_PATTERN = re.compile(r"^\.[A-Za-z0-9._-]+$")
# LBD's own plot types, a plugin plot type's `fallback` (as lbd.plot's kinds registers them; a test
# keeps the two the same, so reading a manifest needs no matplotlib)
LBD_PLOT_TYPES = ("curve", "heatmap", "matrix", "bars", "bars3d", "histogram", "scatter")
MAX_COUNTS = 20                       # counting rules per plugin, over all its status items (plan 35 §18)
MIN_REFRESH = 10                      # seconds: the shortest `refresh` of a status item (plan 35 §2.2)
WINDOW_DEFAULT = (420, 360)           # a window page's starting size, px (plan 35 §8)
WINDOW_MIN, WINDOW_MAX = (240, 160), (4000, 4000)
BUTTON_KINDS = ("commands", "file_actions", "pages")     # what a status item's box offers as a button
LIBRARY_SECTIONS_GONE = ("'library_sections' is no longer a kind: show counts in a status item instead, each a title "
                         "and a Library search that LBD counts ([[contributions.status_items.counts]], or "
                         "lbd.plugins.Count from its function), and take 'library_sections' out of the manifest")
ONLY_USER_KEYS = ("a plugin can't name a key: only the user assigns keys (☰ → Keyboard shortcuts…); "
                  "write shortcut = true to let the user give it one")


class ManifestError(ValueError):
    """A manifest LBD can't use: `problems` lists each one with its place in the file."""

    cause = A_PLUGIN

    def __init__(self, where: str, problems: Sequence[str]):
        self.where = where
        self.problems = list(problems)
        n = len(self.problems)
        super().__init__(f"{where}: {n} problem{'s' if n != 1 else ''} in the plugin's manifest "
                         f"(fix them in {MANIFEST_NAME}; the keys are listed in the manifest reference):\n  "
                         + "\n  ".join(self.problems))


# ---- the checked kinds of text


def _plugin_id(v: str) -> str:
    if not (5 <= len(v) <= 50) or not ID_PATTERN.match(v):
        raise ValueError(f"{v!r} is not a plugin id: 'lbd-' then lowercase letters and digits, words joined by '-', "
                         "5 to 50 characters (e.g. 'lbd-fit'); it is the package's name")
    if v in RESERVED_IDS or v.startswith("lbd-plugin"):
        raise ValueError(f"{v!r} is one of LBD's own names; choose another id")
    return v


def _name(v: str) -> str:
    if not NAME_PATTERN.match(v):
        raise ValueError(f"{v!r} is not a name: lowercase letters, digits and '_', starting with a letter, "
                         "at most 40 characters (e.g. 'line_fit')")
    return v


def _function(v: str) -> str:
    if not FUNCTION_PATTERN.match(v):
        raise ValueError(f"{v!r} should be 'module:function' (e.g. 'lbd_fit.analyses:lorentzian')")
    return v


def _requires_lbd(v: str) -> str:
    from .version import parse_spec

    parse_spec(v)                       # raises ValueError with the reason
    return v


def _color(v: str) -> str:
    if not COLOR_PATTERN.match(v):
        raise ValueError(f"{v!r} is not a colour: write it as '#rrggbb' (or '#rgb', '#rrggbbaa')")
    return v


def package_path(v: str) -> str:
    """A file in the plugin's package, as a relative path with `/` (`ui/index.html`): never
    empty, starting with `/`, holding a `\\` (Windows' separator, and so its `\\\\server`
    paths), a `:` (a drive) or NUL, or an empty, `.` or `..` part. LBD reads and serves these
    files (a screen's without a token), so the path can't reach outside the package; the text
    is checked before anything touches the disk. Raises ValueError saying why."""
    if not isinstance(v, str) or not v or v.startswith("/") or any(c in v for c in "\\:\x00") \
            or any(part in ("", ".", "..") for part in v.split("/")):
        raise ValueError(f"{v!r} isn't a file in the plugin's package: write it relative to the package with '/' "
                         "between folders (e.g. 'ui/index.html'), without '..', '\\', a drive or a leading '/'")
    return v


def _page_ui(v: str) -> str:
    if not package_path(v).lower().endswith(".html"):
        raise ValueError(f"{v!r} should be the page's HTML file in the package, ending in .html (e.g. 'ui/index.html')")
    return v


def _window_size(v: List[int]) -> List[int]:
    if len(v) != 2:
        raise ValueError(f"{v!r} should be [width, height] in pixels (e.g. [420, 360])")
    (w, h), (w0, h0), (w1, h1) = v, WINDOW_MIN, WINDOW_MAX
    if not (w0 <= w <= w1 and h0 <= h <= h1):
        raise ValueError(f"[{w}, {h}]: a window is {w0} to {w1} pixels wide and {h0} to {h1} high, so its title bar "
                         "and close button always fit")
    return v


def _copies(v: Union[int, str]) -> Union[int, str]:
    if v == "any" or (isinstance(v, int) and not isinstance(v, bool) and v >= 1):
        return v
    raise ValueError(f"{v!r} should be how many copies may be open at once, a whole number from 1 (e.g. 2), "
                     "or \"any\"")


PluginId = Annotated[str, AfterValidator(_plugin_id)]
PackagePath = Annotated[str, AfterValidator(package_path)]
Name = Annotated[str, AfterValidator(_name)]
Function = Annotated[str, AfterValidator(_function)]
Title = Annotated[str, Field(min_length=1, max_length=60)]
Help = Annotated[str, Field(max_length=200)]
Color = Annotated[str, AfterValidator(_color)]
# A parameter or setting: a JSON Schema (checked by lbd.plugins.schema after the models).
Schema = Dict[str, Any]
Schemas = Dict[str, Schema]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


# ---- declarations


class Network(_Model):
    """Whether the plugin uses the internet. Use without `uses = true` is noticed and logged as a warning, not stopped."""
    uses: bool = Field(description="True if the plugin connects to other computers.")
    why: Optional[Annotated[str, Field(max_length=120)]] = Field(None, description="What for, in plain words (needed when `uses` is true).")
    hosts: List[str] = Field(default_factory=list, description="The hosts it says it connects to (e.g. `[\"example.org\"]`): shown on its card and in the Add dialog. LBD doesn't check them: a connection to another host isn't stopped or noticed.")

    @model_validator(mode="after")
    def _why_needed(self):
        if self.uses and not self.why:
            raise ValueError("'why' is needed when uses = true: say what the plugin connects for")
        return self


class Files(_Model):
    """Which files the plugin reads."""
    reads: Literal["given", "more"] = Field(description='`"given"`: only what LBD hands it; `"more"`: other files too (say why).')
    why: Optional[Annotated[str, Field(max_length=120)]] = Field(None, description='What else it reads (needed with `reads = "more"`).')

    @model_validator(mode="after")
    def _why_needed(self):
        if self.reads == "more" and not self.why:
            raise ValueError("'why' is needed when reads = \"more\": say which other files it reads")
        return self


class Extra(_Model):
    """Whether the plugin's results may be kept inside measurement files (in `/plugins/<plugin-id>/`, written by LBD after you confirm)."""
    writes: bool = Field(description="True if it asks LBD to save results into `/plugins/<plugin-id>/` of a file.")


class Declares(_Model):
    """What the plugin declares about itself: shown before it is added, and checked where LBD can."""
    network: Network = Field(description="Internet use.")
    files: Files = Field(description="Files it reads.")
    extra: Extra = Field(description="Results kept in measurement files.")


# ---- contributions: one model per kind


class Contribution(_Model):
    """What every contribution has."""
    name: Name = Field(description="Its name, unique among the plugin's contributions of this kind: lowercase letters, digits and `_`.")
    title: Title = Field(description="The words LBD shows (sentence case, at most 60 characters).")
    help: Optional[Help] = Field(None, description="A tip shown with it (at most 200 characters).")


class Called(Contribution):
    """A contribution whose work is a function of the plugin, imported on first use."""
    function: Function = Field(description="What LBD calls: `\"module:function\"`, imported in the plugin's own process on first use.")


class WithParameters(Called):
    parameters: Schemas = Field(default_factory=dict, description="What the user sets: one JSON Schema per parameter (see Parameters and settings).")


class Signature(_Model):
    """How LBD recognises the plugin's files without running its code."""
    starts_with: Optional[str] = Field(None, description="The file's first bytes, as text.")
    hdf5_has: List[str] = Field(default_factory=list, description="Paths an HDF5 file must contain.")


class Converter(WithParameters):
    """A foreign file into new `.lbd` files: Library → Convert to .lbd…."""
    suffixes: List[str] = Field(description='File endings it converts, e.g. `[".csv"]` (case doesn\'t matter).')
    signature: Optional[Signature] = Field(None, description="How its files are recognised without running the plugin.")
    probe: Optional[Function] = Field(None, description="A quick check `\"module:function\"` (at most 2 s per file).")
    max_source_mb: Optional[Annotated[float, Field(gt=0)]] = Field(None, description="The largest source it takes, in MB.")

    @model_validator(mode="after")
    def _source(self):
        if not self.suffixes:
            raise ValueError("give 'suffixes': the file endings it converts (e.g. [\".csv\"])")
        return self


class Reader(Called):
    """A foreign file opened read-only in Explore, without converting it (the Library doesn't list such files)."""
    suffixes: List[str] = Field(description="File endings it reads.")
    signature: Optional[Signature] = Field(None, description="How its files are recognised without running the plugin.")


Along = Literal["x", "traces"]
PlotKindName = str          # a plot type's name: LBD's (curve, heatmap, …) or a plugin's "<id>:<name>"


class Operation(WithParameters):
    """Data in, data out, in Explore's Processing: + Add operation."""
    along: List[Along] = Field(default_factory=lambda: ["x"], description='Along which direction it works: `"x"`, `"traces"`.')
    offered_on: List[PlotKindName] = Field(default_factory=lambda: ["curve", "heatmap"], description="The plot types it is offered on.")
    input: Literal["shown", "complex"] = Field("shown", description='`"shown"`: the numbers as shown; `"complex"`: complex values as stored.')
    seconds: Optional[Annotated[float, Field(gt=0, le=60)]] = Field(None, description="Time limit per call (default 10 s, at most 60).")
    random: bool = Field(False, description="True: it gets a random generator whose seed LBD records.")


class Result(_Model):
    """One number an analysis returns: a column of its results table."""
    name: str = Field(description="Its name (a template like `center_{k}` with `count_from`).")
    title: Title = Field(description="The column's heading.")
    unit_from: Optional[Literal["x", "value", "t", "1/x", "x/value", "value/x"]] = Field(None, description="Its unit, from the data's.")
    unit: Optional[str] = Field(None, description="A fixed unit instead.")
    count_from: Optional[Name] = Field(None, description="A parameter giving how many such numbers there are.")

    @model_validator(mode="after")
    def _template(self):
        # with count_from, the name is a template holding {k} once (center_{k} -> center_1, center_2 ...)
        if self.count_from is None:
            _name(self.name)
        elif self.name.count("{k}") != 1:
            raise ValueError(f"the name {self.name!r} should hold {{k}} once (e.g. 'center_{{k}}'): it is counted by "
                             f"{self.count_from!r}")
        else:
            _name(self.name.replace("{k}", "1"))
        return self


class AnalysisValue(_Model):
    """Numbers an analysis works out on the data's own points (a model computed there, the
    residuals): a value LBD places on the file's axes (Explore shows it as its own panel, Keep in
    file keeps it)."""
    name: Name = Field(description="Its name (unique among the analysis's results and values).")
    title: Title = Field(description="What it is, as its panel and the card show it.")
    unit_from: Optional[Literal["x", "value", "t", "1/x", "x/value", "value/x"]] = Field("value", description="Its unit, from the data's.")
    unit: Optional[str] = Field(None, description="A fixed unit instead.")
    over_data: bool = Field(False, description="True: drawn dashed over the data in the panel analysed, as its curves are.")


class Analysis(WithParameters):
    """Numbers from data (e.g. a fit), in Explore's Processing → Analysis."""
    per_trace: bool = Field(False, description="True: called once per shown trace.")
    offered_on: List[PlotKindName] = Field(default_factory=lambda: ["curve"], description="The plot types it is offered on.")
    input: Literal["shown", "complex"] = Field("shown", description='`"shown"` or `"complex"`, as for operations.')
    accepts: List[str] = Field(default_factory=list, description="The complex forms it accepts (empty: all).")
    along: List[Along] = Field(default_factory=lambda: ["x"], description="Along which direction it works.")
    traces: Literal["shown", "cursor1"] = Field("shown", description="Which traces it takes: the ones shown (those chosen in the panel), or the one at cursor 1.")
    results: Union[List[Result], Literal["from_function"]] = Field(
        default_factory=list, description='The numbers it returns, declared so LBD can make the table first; or `"from_function"`: '
        'its function names them in each answer (`Number.name`), LBD makes the table from its first answer.')
    values: List[AnalysisValue] = Field(default_factory=list, description="Numbers it works out on the data's points (`Analysis.values`), each a value of its own.")
    min_points: Optional[Annotated[int, Field(ge=1)]] = Field(None, description="Fewest points it needs: a row with fewer isn't sent; it says why.")
    max_points: Optional[Annotated[int, Field(ge=1)]] = Field(None, description="Most points it takes: a row with more isn't sent; it says why.")
    max_traces: Optional[Annotated[int, Field(ge=1)]] = Field(None, description="Most traces one call takes (without `per_trace`): with more shown, the run is refused.")
    seconds: Optional[Annotated[float, Field(gt=0, le=300)]] = Field(None, description="Time limit per call (default 30 s, at most 300).")
    random: bool = Field(False, description="True: it gets a random generator whose seed LBD records.")
    tab: Optional[Annotated[str, Field(min_length=1, max_length=20)]] = Field(None, description='A tab of its own in Explore\'s Inspector, beside the plot (e.g. `"Fit"`), instead of a card under Processing → Analysis: one curve or every curve of the file, its numbers in a table that also holds and limits them, its curves drawn by `curve`, and **Save in file**. Several analyses with the same tab share it.')
    curve: Optional[Function] = Field(None, description="With `tab`: `\"module:function\"` that gives its curves from its numbers (`curve(x, numbers, *, t, <parameters>)`), so they are drawn, also for results kept in a file, without being stored.")
    start: Optional[Function] = Field(None, description="With `curve`: `\"module:function\"` that gives the numbers it would start from (`start(grid, <parameters>)`, an `Analysis` of numbers): the table and the curve before the first run.")
    describe: Optional[Function] = Field(None, description="With `tab`: `\"module:function\"` that says what the settings chosen need (`describe(<parameters>)`, a `Described`): further fields of the form (for its parameter of the kind `\"described\"`), and whether it works on complex values.")

    hide_data: bool = Field(False, description="With `tab`: True puts **Show data** beside the box that draws its results on the plots, so they can be looked at without the data under them.")
    metadata: Optional[Name] = Field(None, description='With `tab`: the metadata group **Save in file** offers to write with the results (e.g. `"fit"`: `fit/model`, `fit/curves`, each number), so the Library can search them.')

    @model_validator(mode="after")
    def _tab_has_curves(self):
        if self.tab is not None and self.curve is None:
            raise ValueError("an analysis with a tab needs 'curve': the function that gives its curves from its numbers")
        if self.tab is None and (self.curve is not None or self.start is not None or self.metadata is not None or self.describe is not None):
            raise ValueError("'curve', 'start' and 'metadata' are for an analysis with a tab (tab = \"…\"), and so is 'describe'")
        if self.tab is None and self.hide_data:
            raise ValueError("'hide_data' is for an analysis with a tab (tab = \"…\"): only its results are drawn on the data")
        if self.tab is not None and self.values:
            raise ValueError("an analysis with a tab has no 'values': its curves come from its numbers (curve), nothing "
                             "on the data's points is kept")
        return self

    @model_validator(mode="after")
    def _names_once(self):
        # each result (and its error) and each value is kept under its own name (Keep in file)
        seen: Dict[str, str] = {}
        declared = [] if self.results_from_function else [("result", r.name) for r in self.results]
        for what, name in declared + [("value", v.name) for v in self.values]:
            if name in seen:
                raise ValueError(f"the {what} name {name!r} is used twice (results and values each need their own name)")
            seen[name] = what
        return self

    @property
    def results_from_function(self) -> bool:
        """True when its function names its results in each answer (`results = "from_function"`)."""
        return self.results == "from_function"


class PlotValues(_Model):
    """Which values a plot type draws: LBD offers it only where they fit."""
    min: Annotated[int, Field(ge=1)] = Field(1, description="Fewest values drawn.")
    max: Optional[Annotated[int, Field(ge=1)]] = Field(None, description="Most values drawn.")
    swept_axes: Optional[Annotated[int, Field(ge=0)]] = Field(None, description="How many swept axes a value has.")
    complex: Literal["no", "allowed", "required"] = Field("no", description="Complex values.")


class PlotType(Called):
    """A new way to draw a file: on the Figure page (Explore shows LBD's own plot types only), in exports and with `lp.plot`."""
    fallback: Literal[LBD_PLOT_TYPES] = Field(description="One of LBD's own plot types: where the plugin isn't, a saved view of this type is drawn as that type (marked so), never blank.")
    explore_cursors: bool = Field(False, description="True: its axes are plain data axes (x the swept axis, y the value), so Explore's cursors, cuts and max/min work on it; otherwise its picture in Explore has no cursors.")
    projection: Optional[str] = Field(None, description='A matplotlib projection (`"polar"`) or `"module:AxesClass"`.')
    values: PlotValues = Field(default_factory=PlotValues, description="Which values it draws (checked by LBD).")
    set_by_plot_type: Dict[str, str] = Field(default_factory=dict, description="Settings it sets itself, each with why.")
    options: Schemas = Field(default_factory=dict, description="Its options: JSON Schemas, as parameters. Set in the view: Figure → Data (a form from these schemas), View as JSON…, or a script.")


class Exporter(WithParameters):
    """Another file format: Figure → Export, and data export."""
    suffix: str = Field(description='The file ending it writes, e.g. `".csv"`.')
    takes: Literal["file", "table", "figure"] = Field("file", description="What it is handed.")


def _no_key_named(data: Any) -> Any:
    """`keys` / `key` in a table: a plugin never names a key (plan 35 §1, only the user assigns keys)."""
    if isinstance(data, dict):
        for k in ("keys", "key"):
            if k in data:
                raise ValueError(f"'{k}': {ONLY_USER_KEYS}")
    return data


def _shortcut_flag(v: Any) -> Any:
    """`shortcut` is true or false only; a key such as "Ctrl+K" is refused with the reason."""
    if isinstance(v, str):
        raise ValueError(f"{v!r}: {ONLY_USER_KEYS}")
    return v


SHORTCUT_HELP = ("True: the user may give it a key (☰ → Keyboard shortcuts…); the key works on the pages where "
                 "it is offered. A plugin never names the key itself.")


class Command(WithParameters):
    """A command in ☰ → Tools → the plugin."""
    on: Literal["nothing", "folder", "selected_files"] = Field(
        "nothing", description="What it works on: `\"nothing\"` or `\"selected_files\"` (the Library's selection). `\"folder\"` is not supported yet: LBD refuses it.")

    @model_validator(mode="before")
    @classmethod
    def _no_shortcut(cls, data: Any) -> Any:
        if isinstance(data, dict) and "shortcut" in data:
            raise ValueError("'shortcut': a command can't have a key yet: keys belong to a page, and ☰ → Tools is on "
                             "every page; give shortcut = true to an action or a file action instead")
        return _no_key_named(data)


class FileAction(Contribution):
    """An entry at the end of a file's right-click menu and in the selected file's actions box."""
    function: Optional[Function] = Field(None, description="What LBD calls (or `converter`).")
    converter: Optional[Name] = Field(None, description="One of the plugin's converters to run instead of a function.")
    parameters: Schemas = Field(default_factory=dict, description="Its parameters: the one with `x-lbd-kind = \"file\"` gets the file's path (filled by LBD); the others are set in a form.")
    suffixes: List[str] = Field(default_factory=list, description="Only on files with these endings (empty: `.lbd` files; for a file action naming a converter, the converter's endings).")
    shortcut: bool = Field(False, description=SHORTCUT_HELP)

    @model_validator(mode="before")
    @classmethod
    def _keys(cls, data: Any) -> Any:
        return _no_key_named(data)

    @field_validator("shortcut", mode="before")
    @classmethod
    def _shortcut(cls, v: Any) -> Any:
        return _shortcut_flag(v)

    @model_validator(mode="after")
    def _one_of(self):
        if (self.function is None) == (self.converter is None):
            raise ValueError("give either 'function' or 'converter'")
        return self


class Action(Called):
    """Work on several selected files (Library selection; ☰ → Tools)."""
    parameters: Schemas = Field(default_factory=dict, description="Its parameters: the one with `x-lbd-kind = \"files\"` gets the selected files' paths (filled by LBD); the others are set in a form.")
    shortcut: bool = Field(False, description=SHORTCUT_HELP)

    @model_validator(mode="before")
    @classmethod
    def _keys(cls, data: Any) -> Any:
        return _no_key_named(data)

    @field_validator("shortcut", mode="before")
    @classmethod
    def _shortcut(cls, v: Any) -> Any:
        return _shortcut_flag(v)


class View(Called):
    """A view in the left or right bar of work pages."""
    side: Literal["left", "right"] = Field("left", description="Which bar.")
    pages: List[str] = Field(default_factory=lambda: ["explore", "figure"], description="The work pages it is on: `\"library\"`, `\"explore\"`, `\"figure\"`, or the `name` of one of the plugin's own work pages.")
    prefers: Literal["float", "push"] = Field("float", description="Over the page, or beside it (a wide window; the right bar always floats).")
    icon: Optional[PackagePath] = Field(None, description="An SVG or PNG in the package.")


class InspectorTab(Called):
    """A tab in Explore's or Figure's Inspector."""
    pages: List[Literal["explore", "figure"]] = Field(default_factory=lambda: ["explore", "figure"], description="The pages it is on.")
    parameters: Schemas = Field(default_factory=dict, description="At most one, with `x-lbd-kind = \"file\"`: the open file's path (filled by LBD; a tab has no form).")


class CountRule(_Model):
    """A counting rule of a status item: a title and a Library search; LBD counts the files it finds
    in the whole Library and keeps the count current (the plugin never sees the files)."""
    name: Name = Field(description="Its name, unique in its status item; `text` and `hide_when_zero` use it.")
    title: Title = Field(description="The words shown in the item's box, with LBD's count beside them.")
    search: Annotated[str, Field(min_length=1, max_length=200)] = Field(
        description="A Library search, as typed in the Library's search box (e.g. `\"-tag:checked\"`); a click on the row opens the Library with it.")


class StatusItem(_Model):
    """An item in the status bar: its text from a call, or from `text` with LBD's counts. A click opens a small box with its counts, the function's rows and its buttons."""
    name: Name = Field(description="Its name.")
    title: Optional[Title] = Field(None, description="Its tip, and the head of its box.")
    function: Optional[Function] = Field(None, description="Gives its text (without `text`) and its box's rows: text rows `(name, value)` and counting rules `lbd.plugins.Count(title, search)`. Needed unless `text` is given.")
    counts: List[CountRule] = Field(default_factory=list, description=f"Counting rules LBD counts in the Library (at most {MAX_COUNTS} per plugin, with the function's).")
    text: Optional[Annotated[str, Field(min_length=1, max_length=80)]] = Field(
        None, description='The item\'s text in the bar, with counts by name in braces: `"Not checked: {not_checked}"`. Without it, the function\'s text.')
    hide_when_zero: Optional[Name] = Field(None, description="One of its counts: the item is hidden while that count is 0.")
    buttons: List[str] = Field(default_factory=list, description='Buttons in its box: the plugin\'s own commands, file actions or pages, as `"<kind>/<name>"` (`"commands/rebuild"`, `"pages/queue"`), shown by their titles.')
    refresh: Optional[Annotated[float, Field(ge=MIN_REFRESH)]] = Field(
        None, description=f"Ask the function again every so many seconds (at least {MIN_REFRESH}) while the item is on screen. Without it, it is asked when shown, when the plugin's settings are saved, when plugins change, and when one of the plugin's jobs starts or ends.")

    @model_validator(mode="after")
    def _parts_fit(self):
        if self.function is None and self.text is None:
            raise ValueError("give 'function' (it gives the text) or 'text' (made from its counts), or both")
        names = [c.name for c in self.counts]
        twice = sorted({n for n in names if names.count(n) > 1})
        if twice:
            raise ValueError(f"counts: the name {twice[0]!r} is used twice; each count of an item has its own name")
        if self.text is not None:
            import string

            try:
                parsed = list(string.Formatter().parse(self.text))
            except ValueError as e:
                raise ValueError(f"text {self.text!r} isn't understood: {e} (write {{ and }} only around a count's name)") from None
            for _, field, spec, conv in parsed:
                if field is None:
                    continue
                if field not in names:
                    raise ValueError(f"text {self.text!r}: {{{field}}} isn't one of its counts "
                                     f"({', '.join(names) or 'it has none: add [[contributions.status_items.counts]]'})")
                if spec or conv:
                    raise ValueError(f"text {self.text!r}: write a count as {{{field}}} alone; LBD writes the number")
        if self.hide_when_zero is not None and self.hide_when_zero not in names:
            raise ValueError(f"hide_when_zero: {self.hide_when_zero!r} isn't one of its counts "
                             f"({', '.join(names) or 'it has none'})")
        seen = set()
        for b in self.buttons:
            kind, _, name = b.partition("/")
            if kind not in BUTTON_KINDS or not NAME_PATTERN.match(name):
                raise ValueError(f"buttons: {b!r} should be \"<kind>/<name>\" with kind one of "
                                 f"{', '.join(BUTTON_KINDS)} (e.g. \"commands/rebuild\")")
            if b in seen:
                raise ValueError(f"buttons: {b!r} is listed twice")
            seen.add(b)
        return self


class Column(_Model):
    """One Library column an extractor fills."""
    name: Name = Field(description="Its name.")
    title: Title = Field(description="Its heading.")
    unit: Optional[str] = Field(None, description="Its unit.")


class Extractor(Called):
    """Library columns made from what the Library knows of each file (its header: title, date, metadata, axes and values); nothing is read from the file itself."""
    columns: List[Column] = Field(description="The columns it fills.")


class Theme(Contribution):
    """A colour theme (colours only): Settings → General → Colours."""
    colors: Dict[str, Color] = Field(description="The light colours, by LBD's colour names.")
    dark_colors: Dict[str, Color] = Field(default_factory=dict, description="The dark colours (optional).")


class StylePreset(Contribution):
    """A style preset, listed on the Styles page with the plugin's name."""
    file: PackagePath = Field(description="A `.lbd.json` style file in the package.")


class Page(Contribution):
    """A page of its own (top bar, or a floating window)."""
    ui: Annotated[str, AfterValidator(_page_ui)] = Field(description="The page's `index.html` in the package (shown sandboxed).")
    kind: Literal["work", "settings"] = Field("work", description="A work page (with the left bar) or a settings-like page.")
    opens: Literal["page", "window"] = Field("page", description="In the top bar, or as a floating window.")
    files: bool = Field(False, description="True: it has LBD's Files view and the row of file tabs.")
    file_kinds: List[str] = Field(default_factory=lambda: ["lbd"], description='Files its Files view lists: `"lbd"`, `"style"`, `"image"` or its own endings (`".demo"`: a dot, then letters, digits, `.`, `_`, `-`).')
    icon: Optional[PackagePath] = Field(None, description="An SVG or PNG in the package.")
    files_list: Literal["library", "folders"] = Field("library", description='The list its Files view opens on the first time (`files = true`): `"library"` (the Library selection) or `"folders"`; then the user\'s choice is kept.')
    empty_folders: Literal["show", "hide"] = Field("show", description='Its Folders list (`files = true`): `"show"` every folder, or `"hide"` the folders that hold none of its `file_kinds`.')
    size: Annotated[List[int], AfterValidator(_window_size)] = Field(
        default_factory=lambda: list(WINDOW_DEFAULT), description=f"A window's starting size `[width, height]` in pixels (`opens = \"window\"`; {WINDOW_MIN[0]} × {WINDOW_MIN[1]} to {WINDOW_MAX[0]} × {WINDOW_MAX[1]}).")
    resizable: bool = Field(True, description='False: a window of a fixed size (`opens = "window"`); it can still be moved.')
    copies: Annotated[Union[int, str], BeforeValidator(_copies)] = Field(
        "any", description='How many windows of this page may be open at once (`opens = "window"`): a whole number from 1, or `"any"`.')

    @model_validator(mode="after")
    def _keys_fit_the_page(self):
        window = [k for k in ("size", "resizable", "copies") if k in self.model_fields_set]
        if window and self.opens != "window":
            raise ValueError(f"{', '.join(window)}: only for a page with opens = \"window\" (a floating window)")
        files = [k for k in ("files_list", "empty_folders") if k in self.model_fields_set]
        if files and not self.files:
            raise ValueError(f"{', '.join(files)}: only for a page with files = true (it has LBD's Files view)")
        return self


def _template(*names: str):
    """A text with the placeholders `names` only ("|{label}|²")."""
    def check(v: str) -> str:
        import string

        try:
            used = {field for _, field, _, _ in string.Formatter().parse(v) if field is not None}
        except ValueError as e:
            raise ValueError(f"{v!r} isn't a template: {e} (write {{ and }} only around {', '.join(names)})") from None
        wrong = sorted(used - set(names))
        if wrong:
            raise ValueError(f"{v!r} uses {', '.join('{' + w + '}' for w in wrong)}; it may use "
                             f"{' and '.join('{' + n + '}' for n in names)} only")
        return v
    return check


class ValueForm(Called):
    """A new form of a value in Explore's complex values list: the function turns the stored
    complex numbers into the numbers shown (`function(z, *, axis) -> numbers`)."""
    label: Annotated[str, Field(min_length=1, max_length=60), AfterValidator(_template("label"))] = Field(
        "{label}", description='The label of what is shown, made from the value\'s: `"|{label}|²"`.')
    unit: Annotated[str, Field(max_length=30), AfterValidator(_template("unit"))] = Field(
        "{unit}", description='Its unit, made from the value\'s: `"{unit}²"`; `""`: none.')
    along: bool = Field(False, description="True: a point's number depends on its whole trace (as an unwrapped phase), so LBD hands whole traces.")
    offered_on: List[PlotKindName] = Field(default_factory=lambda: ["curve", "heatmap"], description="The plot types it is offered on (in Explore).")


class DrawingAddition(Called):
    """Something drawn after the plot (error bars, marks, bands), saved in the figure's view."""
    offered_on: List[PlotKindName] = Field(default_factory=lambda: ["curve"], description="The plot types it is offered on.")
    options: Schemas = Field(default_factory=dict, description="Its options: JSON Schemas. Set in the view's `drawings`: Figure → Data → + Add drawing (a form from these schemas), View as JSON…, or a script.")


class AxisFormat(Called):
    """A way to write an axis's tick labels (dates, angles, …): chosen per axis in the Figure page's axis settings, **Labels**."""


class PlotOption(Called):
    """New options on LBD's own plot types."""
    kinds: List[PlotKindName] = Field(description="The plot types it adds options to.")
    options: Schemas = Field(description="The options: JSON Schemas. Set in the view: Figure → Data (a tick, then a form from these schemas), View as JSON…, or a script.")


class Automation(WithParameters):
    """Work done by itself when files arrive in a folder (off until turned on per folder)."""
    suffixes: List[str] = Field(default_factory=lambda: [".lbd"], description="The files it acts on.")
    parameters: Schemas = Field(default_factory=dict, description="Its parameters: the one with `x-lbd-kind = \"file\"` gets the new file's path (filled by LBD); the others are set when it is turned on.")


class Contributions(_Model):
    """What the plugin adds: `[[contributions.<kind>]]`, one table per item."""
    converters: List[Converter] = Field(default_factory=list, description="Library: Convert to .lbd…; `lbd convert`.")
    readers: List[Reader] = Field(default_factory=list, description="A plugin page's Files view → Open in Explore.")
    operations: List[Operation] = Field(default_factory=list, description="Explore → Processing → + Add operation.")
    analyses: List[Analysis] = Field(default_factory=list, description="Explore → Processing → Analysis.")
    plot_types: List[PlotType] = Field(default_factory=list, description="The Figure page's plot type menu.")
    exporters: List[Exporter] = Field(default_factory=list, description="Figure → Export; data export.")
    commands: List[Command] = Field(default_factory=list, description="☰ → Tools → the plugin.")
    file_actions: List[FileAction] = Field(default_factory=list, description="A file's right-click menu; the selected file's actions box.")
    actions: List[Action] = Field(default_factory=list, description="Library selection; ☰ → Tools.")
    views: List[View] = Field(default_factory=list, description="The left or right bar of work pages.")
    inspector_tabs: List[InspectorTab] = Field(default_factory=list, description="A tab in Explore's or Figure's Inspector.")
    status_items: List[StatusItem] = Field(default_factory=list, description="The status bar.")
    extractors: List[Extractor] = Field(default_factory=list, description="Library columns, from each file's header.")
    themes: List[Theme] = Field(default_factory=list, description="Settings → General → Colours.")
    style_presets: List[StylePreset] = Field(default_factory=list, description="The Styles page.")
    pages: List[Page] = Field(default_factory=list, description="A page of its own, or a floating window.")
    value_forms: List[ValueForm] = Field(default_factory=list, description="Explore's complex values list.")
    drawing_additions: List[DrawingAddition] = Field(default_factory=list, description="A figure's view.")
    axis_formats: List[AxisFormat] = Field(default_factory=list, description="Axis settings.")
    plot_options: List[PlotOption] = Field(default_factory=list, description="Options on LBD's plot types.")
    automations: List[Automation] = Field(default_factory=list, description="Work on new files in a folder.")

    @model_validator(mode="before")
    @classmethod
    def _no_library_sections(cls, data: Any) -> Any:
        if isinstance(data, dict) and "library_sections" in data:
            raise ValueError(LIBRARY_SECTIONS_GONE)
        return data

    def items(self) -> List[Tuple[str, Any]]:
        """(kind, contribution) for every contribution, in the manifest's kinds order."""
        return [(kind, c) for kind in type(self).model_fields for c in getattr(self, kind)]


# The kinds that draw: their code runs where a figure is drawn (`lbd.plugins.use` in scripts).
DRAWING_KINDS = ("plot_types", "drawing_additions", "axis_formats", "plot_options")


class Manifest(_Model):
    """`lbd-plugin.toml`: the plugin's id, name, the LBD it needs, its declarations, settings and contributions."""
    lbd_plugin_api: int = Field(description=f"The plugin API it is written for (this LBD: {PLUGIN_API}).")
    id: PluginId = Field(description="The plugin's id: the package's name, `lbd-<name>` (e.g. `lbd-fit`).")
    name: Annotated[str, Field(min_length=1, max_length=40)] = Field(description="The name LBD shows, in plain words (at most 40 characters).")
    requires_lbd: Annotated[str, AfterValidator(_requires_lbd)] = Field(
        description='The LBD it needs, e.g. `">=3.2"` (`>=`, `<`, `==`, `~=`, joined by `,`). A development build `X.Y.Z-dev` counts as `X.Y.Z`.')
    icon: Optional[PackagePath] = Field(None, description="An SVG or PNG (at most 64 KB) in the package.")
    declares: Declares = Field(description="What it declares about itself (internet, files, results in files).")
    settings: Schemas = Field(default_factory=dict, description="Its settings (Settings → Plugins): one JSON Schema each, with a `default`.")
    contributions: Contributions = Field(description="What it adds.")

    @model_validator(mode="before")
    @classmethod
    def _no_requires_plugins(cls, data: Any) -> Any:
        if isinstance(data, dict) and "requires_plugins" in data:
            raise ValueError(f"'requires_plugins': {NOT_SUPPORTED_YET}; a plugin works on its own")
        return data

    def contribution(self, kind: str, name: str) -> Any:
        """The contribution of `kind` named `name`; KeyError if there is none."""
        for c in getattr(self.contributions, kind, None) or ():
            if c.name == name:
                return c
        raise KeyError(f"{self.id} has no {kind} named {name!r}")

    def settings_schema(self) -> Dict[str, Any]:
        """All its settings as one JSON Schema of an object (what `<config>/plugins/<id>.json` holds)."""
        return {"type": "object", "additionalProperties": False,
                "properties": {k: _schema.full_schema(s) for k, s in self.settings.items()}}

    def default_settings(self) -> Dict[str, Any]:
        """The settings' defaults."""
        return {k: s.get("default") for k, s in self.settings.items()}


# ---- reading and checking


def _toml_load(path: Path) -> Dict[str, Any]:
    if sys.version_info >= (3, 11):
        import tomllib
    else:  # pragma: no cover - Python 3.9/3.10: lbd[plugins] installs tomli
        try:
            import tomli as tomllib
        except ImportError:
            raise ImportError('Reading plugin manifests on Python 3.9 and 3.10 needs tomli. Install it with:  '
                              'pip install "lbd[plugins]"') from None
    with open(path, "rb") as f:
        return tomllib.load(f)


def where_in_toml(loc: Sequence[Union[str, int]]) -> str:
    """A place in the manifest as a person finds it in the file: ("contributions", "analyses", 1,
    "parameters") -> "[[contributions.analyses]] 2, parameters"; top-level keys alone."""
    out: List[str] = []
    dotted: List[str] = []
    for item in loc:
        if isinstance(item, int):
            out.append(f"[[{'.'.join(dotted)}]] {item + 1}")
            dotted = []
        else:
            dotted.append(str(item))
    if dotted:
        out.append(".".join(dotted))
    return ", ".join(out)


def _table_of(loc: Sequence[Union[str, int]]) -> str:
    """The table a key sits in, as written in the file: "[[contributions.analyses]] 2",
    "[declares.network]", or "the top level"."""
    if not loc:
        return "the top level"
    text = where_in_toml(loc)
    return text if isinstance(loc[-1], int) or "[[" in text else f"[{text}]"


def _problems_of(error: ValidationError) -> List[str]:
    problems = []
    for e in error.errors():
        loc = [x for x in e["loc"] if not (isinstance(x, str) and x.startswith("function-after"))]
        msg = e["msg"]
        for prefix in ("Value error, ", "Assertion failed, "):
            if msg.startswith(prefix):
                msg = msg[len(prefix):]
        if e["type"] == "extra_forbidden":
            problems.append(f"{_table_of(loc[:-1])}: unknown key '{loc[-1]}'")
        elif e["type"] == "missing":
            problems.append(f"{_table_of(loc[:-1])}: missing key '{loc[-1]}'")
        elif isinstance(e.get("input"), dict):       # a check of a whole table
            problems.append(f"{_table_of(loc)}: {msg}")
        else:
            problems.append(f"{where_in_toml(loc)}: {msg}")
    return problems


def _schema_places(m: Manifest):
    """(where, name, schema) of every parameter, option and setting."""
    for key, s in m.settings.items():
        yield f"[settings.{key}]", key, s
    for kind in type(m.contributions).model_fields:
        for i, c in enumerate(getattr(m.contributions, kind)):
            for field in ("parameters", "options"):
                for key, s in (getattr(c, field, None) or {}).items():
                    yield f"[[contributions.{kind}]] {i + 1}, {field}.{key}", key, s


def _kind_of(schema: Any) -> Any:
    return schema.get("x-lbd-kind") if isinstance(schema, dict) else None


def _file_parameter_problems(m: Manifest) -> List[str]:
    """Files reach a plugin only through a declared parameter LBD fills: `x-lbd-kind = "file"` in
    a file action (the file) or a panel tab (the open file), `"files"` in an action on several
    files or a command on the selected files (their paths). Each such place has at most one, and
    an action on several files needs its `"files"` (without it, it couldn't get them)."""
    problems: List[str] = []
    fills = {"file_actions": "file", "inspector_tabs": "file", "actions": "files", "commands": "files",
             "automations": "file"}
    for kind in type(m.contributions).model_fields:
        for i, c in enumerate(getattr(m.contributions, kind)):
            where = f"[[contributions.{kind}]] {i + 1}"
            params = getattr(c, "parameters", None) or {}
            files = [k for k, s in params.items() if _kind_of(s) == "files"]
            if files and fills.get(kind) != "files":
                problems.append(f"{where}, parameters.{files[0]}: x-lbd-kind = \"files\" (the selected files) is only for "
                                "[[contributions.actions]] and commands with on = \"selected_files\"")
            elif files and kind == "commands" and c.on != "selected_files":
                problems.append(f"{where}, parameters.{files[0]}: x-lbd-kind = \"files\" needs on = \"selected_files\" "
                                "(the files are the selected ones)")
            filled = files if fills.get(kind) == "files" else                 [k for k, s in params.items() if _kind_of(s) == "file"] if fills.get(kind) == "file" else []
            if len(filled) > 1:
                problems.append(f"{where}: {len(filled)} parameters with x-lbd-kind = \"{fills[kind]}\" "
                                f"({', '.join(filled)}); LBD fills only one")
            if kind == "actions" and not files:
                problems.append(f"{where}: an action on several files needs a parameter with x-lbd-kind = \"files\": "
                                "the selected files' paths reach it there")
            if kind == "automations" and not filled:      # plan 30e, lane 3e: the new file reaches it there
                problems.append(f"{where}: an automation needs a parameter with x-lbd-kind = \"file\": the new "
                                "file's path reaches it there")
            if kind == "inspector_tabs":
                for k, s in params.items():
                    if _kind_of(s) != "file":
                        problems.append(f"{where}, parameters.{k}: a panel tab has no form; its only parameter is the "
                                        "open file (x-lbd-kind = \"file\")")
    return problems


def _choices_from_problems(m: Manifest) -> List[str]:
    """A parameter's `x-lbd-choices-from` names one of the plugin's settings that is a list of texts
    or files (its items become choices); a setting can't take its choices from another."""
    problems: List[str] = []
    for where, _, s in _schema_places(m):
        source = s.get("x-lbd-choices-from") if isinstance(s, dict) else None
        if not isinstance(source, str):
            continue
        if where.startswith("[settings."):
            problems.append(f"{where}: x-lbd-choices-from is for a contribution's parameters, not a setting")
        elif source not in m.settings:
            problems.append(f"{where}: x-lbd-choices-from = {source!r} isn't one of this plugin's settings "
                            f"({', '.join(sorted(m.settings)) or 'it has none'})")
        else:
            why = _schema.setting_choices_problem(m.settings[source])
            if why:
                problems.append(f"{where}: x-lbd-choices-from = {source!r}: that setting can't give choices: {why}")
    return problems


def _show_when_problems(m: Manifest) -> List[str]:
    """A parameter's `x-lbd-show-when` names another parameter of the same contribution; only an
    analysis with a tab has a parameter of the kind "constraints" (its table sets it), at most one; and only
    one with `describe` has one of the kind "described"."""
    problems: List[str] = []
    for kind in type(m.contributions).model_fields:
        for i, c in enumerate(getattr(m.contributions, kind)):
            params = getattr(c, "parameters", None) or {}
            where = f"[[contributions.{kind}]] {i + 1}"
            for k, s in params.items():
                when = s.get("x-lbd-show-when") if isinstance(s, dict) else None
                other = next(iter(when), None) if isinstance(when, dict) else None
                if other is not None and (other == k or other not in params):
                    problems.append(f"{where}, parameters.{k}: x-lbd-show-when names {other!r}, which isn't another "
                                    f"parameter of it ({', '.join(p for p in params if p != k) or 'it has no other'})")
            held = [k for k, s in params.items() if _kind_of(s) == "constraints"]
            if held and not (kind == "analyses" and c.tab is not None):
                problems.append(f"{where}, parameters.{held[0]}: x-lbd-kind = \"constraints\" is only for an analysis with "
                                "a tab (the table of its results sets it)")
            elif len(held) > 1:
                problems.append(f"{where}: {len(held)} parameters with x-lbd-kind = \"constraints\" ({', '.join(held)}); LBD "
                                "fills only one")
            held = [k for k, s in params.items() if _kind_of(s) == "described"]
            if held and not (kind == "analyses" and c.describe is not None):
                problems.append(f"{where}, parameters.{held[0]}: x-lbd-kind = \"described\" is only for an analysis with "
                                "'describe' (the function that names its fields)")
            elif len(held) > 1:
                problems.append(f"{where}: {len(held)} parameters with x-lbd-kind = \"described\" ({', '.join(held)}); LBD "
                                "fills only one")
    return problems


def _place_problems(m: Manifest) -> List[str]:
    """Where things show: a command's `on`, a view's pages, a page's file kinds."""
    problems: List[str] = []
    for i, c in enumerate(m.contributions.commands):
        if c.on == "folder":
            problems.append(f"[[contributions.commands]] {i + 1}: on = \"folder\" isn't supported yet (LBD doesn't give a "
                            "command a folder); use on = \"nothing\" with a parameter for the folder typed in its form, "
                            "or on = \"selected_files\"")
    own = {p.name for p in m.contributions.pages if p.kind == "work" and p.opens == "page"}
    for i, v in enumerate(m.contributions.views):
        for page in v.pages:
            if page not in PAGES and page not in own:
                problems.append(f"[[contributions.views]] {i + 1}, pages: {page!r} isn't a work page: use "
                                f"{', '.join(repr(p) for p in PAGES)} or the name of one of this plugin's work pages"
                                + (f" ({', '.join(sorted(own))})" if own else " (it has none)"))
    for i, p in enumerate(m.contributions.pages):
        for k in p.file_kinds:
            if k not in FILE_KINDS and not ENDING_PATTERN.match(k):
                problems.append(f"[[contributions.pages]] {i + 1}, file_kinds: {k!r} is neither one of LBD's kinds "
                                f"({', '.join(repr(x) for x in FILE_KINDS)}) nor a file ending such as \".demo\" "
                                "(a dot, then letters, digits, '.', '_' or '-')")
    return problems


def _status_item_problems(m: Manifest) -> List[str]:
    """A status item's buttons name the plugin's own parts; at most MAX_COUNTS counting rules in all."""
    problems: List[str] = []
    for i, item in enumerate(m.contributions.status_items):
        for b in item.buttons:
            kind, _, name = b.partition("/")
            own = [c.name for c in getattr(m.contributions, kind)]
            if name not in own:
                problems.append(f"[[contributions.status_items]] {i + 1}, buttons: {b!r} isn't one of this plugin's "
                                f"{kind.replace('_', ' ')} ({', '.join(own) or 'it has none'})")
    n = sum(len(item.counts) for item in m.contributions.status_items)
    if n > MAX_COUNTS:
        problems.append(f"[[contributions.status_items]]: {n} counting rules; a plugin has at most {MAX_COUNTS} "
                        "(LBD counts each in the whole Library)")
    return problems


def check(m: Manifest) -> List[str]:
    """What the models can't check alone: every parameter and setting a valid schema, names
    unique per kind, references between contributions, at least one contribution."""
    problems: List[str] = []
    for where, key, s in _schema_places(m):
        if not NAME_PATTERN.match(key):
            problems.append(f"{where}: {key!r} is not a name: lowercase letters, digits and '_', starting with a letter")
        problems += _schema.check_schema(s, where)
    for key, s in m.settings.items():
        if isinstance(s, dict) and "default" not in s:
            problems.append(f"[settings.{key}]: missing 'default' (a setting always has a value)")
    for kind in type(m.contributions).model_fields:
        seen = set()
        for i, c in enumerate(getattr(m.contributions, kind)):
            if c.name in seen:
                problems.append(f"[[contributions.{kind}]] {i + 1}: the name {c.name!r} is used twice")
            seen.add(c.name)
            for field in ("offered_on", "kinds"):        # the plot types a part is for: each once
                listed = getattr(c, field, None) or []
                twice = sorted({k for k in listed if listed.count(k) > 1})
                if twice:
                    problems.append(f"[[contributions.{kind}]] {i + 1}, {field}: {', '.join(repr(k) for k in twice)} "
                                    "listed twice; name each plot type once")
    converters = {c.name for c in m.contributions.converters}
    for i, a in enumerate(m.contributions.file_actions):
        if a.converter is not None and a.converter not in converters:
            problems.append(f"[[contributions.file_actions]] {i + 1}: converter {a.converter!r} isn't one of "
                            f"this plugin's converters ({', '.join(sorted(converters)) or 'it has none'})")
    problems += _file_parameter_problems(m)
    problems += _choices_from_problems(m)
    problems += _show_when_problems(m)
    problems += _place_problems(m)
    problems += _status_item_problems(m)
    if not m.contributions.items():
        problems.append("[contributions]: the plugin adds nothing; add at least one [[contributions.<kind>]]")
    if m.lbd_plugin_api != PLUGIN_API:
        newer = m.lbd_plugin_api > PLUGIN_API
        problems.append(f"lbd_plugin_api: the plugin is written for plugin API {m.lbd_plugin_api}; this LBD knows "
                        f"API {PLUGIN_API}" + ("; it needs a newer LBD" if newer else "; it needs an update for this LBD"))
    return problems


def parse(data: Dict[str, Any], where: str = MANIFEST_NAME) -> Manifest:
    """A checked `Manifest` from the manifest's contents (a dict as TOML gives it).
    Raises ManifestError with every problem, each with its place in the file."""
    try:
        m = Manifest.model_validate(data)
    except ValidationError as e:
        raise ManifestError(where, _problems_of(e)) from None
    problems = check(m)
    if problems:
        raise ManifestError(where, problems)
    return m


def read(path: Union[str, Path]) -> Manifest:
    """Read and check the manifest file at `path` (`lbd-plugin.toml`); never runs plugin code.
    Raises ManifestError (bad content or TOML) or OSError (can't read the file)."""
    path = Path(path)
    try:
        data = _toml_load(path)
    except ValueError as e:             # tomllib.TOMLDecodeError is a ValueError
        raise ManifestError(str(path), [f"not valid TOML: {e}"]) from None
    return parse(data, str(path))
