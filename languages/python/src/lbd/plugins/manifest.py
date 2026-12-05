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

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, ValidationError, model_validator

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


class Analysis(WithParameters):
    """Numbers from data (e.g. a fit), in Explore's Processing → Analysis."""
    per_trace: bool = Field(False, description="True: called once per shown trace.")
    offered_on: List[PlotKindName] = Field(default_factory=lambda: ["curve"], description="The plot types it is offered on.")
    input: Literal["shown", "complex"] = Field("shown", description='`"shown"` or `"complex"`, as for operations.')
    accepts: List[str] = Field(default_factory=list, description="The complex forms it accepts (empty: all).")
    along: List[Along] = Field(default_factory=lambda: ["x"], description="Along which direction it works.")
    traces: Literal["shown", "cursor1"] = Field("shown", description="Which traces it takes: the ones shown (those chosen in the panel), or the one at cursor 1.")
    results: List[Result] = Field(default_factory=list, description="The numbers it returns, declared so LBD can make the table first.")
    min_points: Optional[Annotated[int, Field(ge=1)]] = Field(None, description="Fewest points it needs: a row with fewer isn't sent; it says why.")
    max_points: Optional[Annotated[int, Field(ge=1)]] = Field(None, description="Most points it takes: a row with more isn't sent; it says why.")
    max_traces: Optional[Annotated[int, Field(ge=1)]] = Field(None, description="Most traces one call takes (without `per_trace`): with more shown, the run is refused.")
    seconds: Optional[Annotated[float, Field(gt=0, le=300)]] = Field(None, description="Time limit per call (default 30 s, at most 300).")
    random: bool = Field(False, description="True: it gets a random generator whose seed LBD records.")


class PlotValues(_Model):
    """Which values a plot type draws: LBD offers it only where they fit."""
    min: Annotated[int, Field(ge=1)] = Field(1, description="Fewest values drawn.")
    max: Optional[Annotated[int, Field(ge=1)]] = Field(None, description="Most values drawn.")
    swept_axes: Optional[Annotated[int, Field(ge=0)]] = Field(None, description="How many swept axes a value has.")
    complex: Literal["no", "allowed", "required"] = Field("no", description="Complex values.")


class PlotType(Called):
    """A new way to draw a file: on the Figure page (Explore shows LBD's own plot types only), in exports and with `lp.plot`."""
    projection: Optional[str] = Field(None, description='A matplotlib projection (`"polar"`) or `"module:AxesClass"`.')
    values: PlotValues = Field(default_factory=PlotValues, description="Which values it draws (checked by LBD).")
    set_by_plot_type: Dict[str, str] = Field(default_factory=dict, description="Settings it sets itself, each with why.")
    options: Schemas = Field(default_factory=dict, description="Its options: JSON Schemas, as parameters. Set in the view: Figure → Data (a form from these schemas), View as JSON…, or a script.")


class Exporter(WithParameters):
    """Another file format: Figure → Export, and data export."""
    suffix: str = Field(description='The file ending it writes, e.g. `".csv"`.')
    takes: Literal["file", "table", "figure"] = Field("file", description="What it is handed.")


class Command(WithParameters):
    """A command in ☰ → Tools → the plugin."""
    on: Literal["nothing", "folder", "selected_files"] = Field(
        "nothing", description="What it works on: `\"nothing\"` or `\"selected_files\"` (the Library's selection). `\"folder\"` is not supported yet: LBD refuses it.")


class FileAction(Contribution):
    """An entry at the end of a file's right-click menu and in the selected file's actions box."""
    function: Optional[Function] = Field(None, description="What LBD calls (or `converter`).")
    converter: Optional[Name] = Field(None, description="One of the plugin's converters to run instead of a function.")
    parameters: Schemas = Field(default_factory=dict, description="Its parameters: the one with `x-lbd-kind = \"file\"` gets the file's path (filled by LBD); the others are set in a form.")
    suffixes: List[str] = Field(default_factory=list, description="Only on files with these endings (empty: `.lbd` files; for a file action naming a converter, the converter's endings).")

    @model_validator(mode="after")
    def _one_of(self):
        if (self.function is None) == (self.converter is None):
            raise ValueError("give either 'function' or 'converter'")
        return self


class Action(Called):
    """Work on several selected files (Library selection; ☰ → Tools)."""
    parameters: Schemas = Field(default_factory=dict, description="Its parameters: the one with `x-lbd-kind = \"files\"` gets the selected files' paths (filled by LBD); the others are set in a form.")


class View(Called):
    """A view in the left or right bar of work pages."""
    side: Literal["left", "right"] = Field("left", description="Which bar.")
    pages: List[str] = Field(default_factory=lambda: ["explore", "figure"], description="The work pages it is on: `\"library\"`, `\"explore\"`, `\"figure\"`, or the `name` of one of the plugin's own work pages.")
    prefers: Literal["float", "push"] = Field("float", description="Over the page, or beside it (a wide window; the right bar always floats).")
    icon: Optional[PackagePath] = Field(None, description="An SVG or PNG in the package.")


class LibrarySection(Called):
    """A fold in the Library's left column, after Needs attention."""


class InspectorTab(Called):
    """A tab in Explore's or Figure's file panel."""
    pages: List[Literal["explore", "figure"]] = Field(default_factory=lambda: ["explore", "figure"], description="The pages it is on.")
    parameters: Schemas = Field(default_factory=dict, description="At most one, with `x-lbd-kind = \"file\"`: the open file's path (filled by LBD; a tab has no form).")


class StatusItem(_Model):
    """An item in the status bar (its text from a call)."""
    name: Name = Field(description="Its name.")
    title: Optional[Title] = Field(None, description="Its tip.")
    function: Function = Field(description="Gives its text.")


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
    library_sections: List[LibrarySection] = Field(default_factory=list, description="The Library's left column.")
    inspector_tabs: List[InspectorTab] = Field(default_factory=list, description="A tab in Explore's or Figure's file panel.")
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
    problems += _place_problems(m)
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
