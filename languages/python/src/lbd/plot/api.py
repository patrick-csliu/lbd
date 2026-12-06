"""Public functions of lbd.plot (see the "Plotting with lbd.plot" documentation page)."""

from __future__ import annotations

import contextlib
import math
import numbers
import os
from pathlib import Path
from typing import Any, Dict, Iterator, List, Mapping, Optional, Sequence, Tuple, Union

import matplotlib
import numpy as np

import lbd
from lbd.io import THE_COMPUTER, YOUR_ACTION, YOUR_FILE, _warn

from . import render as _r
from .presets import PresetStore, default_preset_name
from .style import STYLE_SUFFIX, Style, StyleError, StyleWarning, from_dict, is_older, older_style_text
from .units import axis_label as _axis_label
from .units import prefix_scale

StyleLike = Union[None, str, "os.PathLike[str]", Mapping[str, Any], Style]
# lp.plot's keywords: the view's keys (lbd.plot.view) but kind and values (its own arguments) and
# lbd_view (the version a file's view is saved with)
SPEC_KEYS = frozenset(_r.SPEC_KEYS - {"kind", "values", "lbd_view"})
_QUICK_SPEC_KEYS = frozenset({"complex", "axes", "calls"})


# ---- styles ---------------------------------------------------------------------


def list_styles() -> List[str]:
    """Names of all style presets: the built-in ones and those made on LBD Viewer's Styles page.

    Use it to see which names you can pass as `style=` anywhere in `lbd.plot`. The viewer and
    Python share one folder: `%APPDATA%\\lbd\\styles` on Windows, `~/.config/lbd/styles` on
    Linux, or `$LBD_CONFIG_DIR/styles`.

    Returns
    -------
    list of str
        `"default"` first, then the others alphabetically.

    See Also
    --------
    load_style : the complete settings of one of them.
    PresetStore : create, change or delete presets.

    Examples
    --------
    >>> lp.list_styles()
    ['default', 'thesis']
    """
    return PresetStore().names()


def default_style() -> Style:
    """The style of the preset chosen as default on LBD Viewer's Styles page.

    This is what every function uses when you don't pass `style=`. Use it to look at the
    settings your figures get by default.

    Returns
    -------
    Style
        That preset's complete style, or the built-in `default` if none was chosen.

    Warns
    -----
    StyleWarning
        The chosen default preset no longer exists, or the viewer's settings file is broken.
    """
    return PresetStore().style(default_preset_name())


def load_style(style: StyleLike = None) -> Style:
    """A complete style from a preset name, a style file, a dict, or a Style.

    Use it to look at or change settings in Python (`s.rcparams["font.size"]`), to start a
    variant of a preset, or to save a style file. Every `style=` argument in `lbd.plot` accepts the
    same forms, so you rarely need to call it just to plot.

    Parameters
    ----------
    style : str, path, dict or Style, optional
        - a preset name (`"thesis"`);
        - a style file: a path ending in `.json`, a path with a folder, or an existing file
          that isn't also a preset name;
        - a dict of (partial) settings (`{"rcparams": {...}, "kwargs": {...}, "lbd": {...}}`),
          merged over LBD's built-in style;
        - a `Style` (a copy is returned);
        - `None`: the default preset chosen on the viewer's Styles page.

    Returns
    -------
    Style
        A complete, validated style (a copy; changing it changes nothing else).

    Raises
    ------
    OlderStyleError
        The preset or style file was made by an older LBD (style version 3 or before): it is
        not read; make it again.
    StyleError
        Unknown preset (the message lists the available ones), unreadable style file, an
        unknown setting in a dict (with the closest known name), or an invalid value (the
        message names the setting, e.g. `rcparams.font.size`).
    TypeError
        `style` is of another type.

    Warns
    -----
    StyleWarning
        A style *file* has settings this version doesn't know; they are ignored.

    Examples
    --------
    >>> s = lp.load_style("thesis")
    >>> s = lp.load_style("figs/paper.lbd.json")
    >>> s = lp.load_style({"rcparams": {"font.size": 9}})
    >>> s.rc("font.size")
    9.0
    """
    if style is None:
        return default_style()
    if isinstance(style, Style):
        return style.model_copy(deep=True)
    if isinstance(style, Mapping):
        return from_dict(dict(style))
    if not isinstance(style, (str, os.PathLike)):
        raise TypeError(f"style must be a preset name, a style file, a dict or a Style, not {type(style).__name__}")
    text = os.fspath(style)
    if not text:
        raise StyleError("style must not be empty; use None for the default style")
    path = Path(text).expanduser()
    store = PresetStore()
    looks_like_path = isinstance(style, os.PathLike) or path.suffix.lower() == ".json" or len(path.parts) > 1
    if not looks_like_path and (text in store.names() or text in store.older_names()):
        return store.style(text)          # an older preset says so (OlderStyleError)
    if looks_like_path or path.is_file():
        s = Style.load(path)
        if not s.name:
            s.name = path.name[: -len(STYLE_SUFFIX)] if path.name.endswith(STYLE_SUFFIX) else path.stem
        return s
    raise StyleError(f"no style preset named {text!r}; available: {', '.join(store.names())}")


@contextlib.contextmanager
def use(style: StyleLike = None) -> Iterator[Style]:
    """Draw your own matplotlib figures in a style, inside a `with` block.

    **Use it when** you make a figure LBD Viewer doesn't offer (fits, histograms, combined
    panels) and want it to match the others. Inside the block matplotlib draws from its own
    defaults with the style's `rcparams` over them, as LBD does (not from your `matplotlibrc`):
    `plt.subplots()` / `plt.figure()` get the style's size and constrained layout; lines,
    markers, colours, fonts, frame, ticks and grid follow the style; and `fig.savefig()` uses
    the style's dpi and embeds fonts. Afterwards matplotlib's previous settings come back.

    Create, draw **and save** inside the block: matplotlib reads some settings while drawing.
    To save later, use [`save`][lbd.plot.save].

    Parameters
    ----------
    style : str, path, dict or Style, optional
        As for [`load_style`][lbd.plot.load_style]. `None`: the default preset.

    Yields
    ------
    Style
        The style in use.

    See Also
    --------
    activate : the same for a whole session or notebook.
    apply : restyle a figure that was made without the style.

    Examples
    --------
    >>> with lp.use("thesis"):
    ...     fig, (a1, a2) = plt.subplots(1, 2)
    ...     a1.plot(x, y)
    ...     a2.errorbar(x, y, yerr=dy, fmt="o")
    ...     fig.savefig("fig3.pdf")
    """
    s = load_style(style)
    with matplotlib.rc_context(s.to_rcparams()):
        yield s


def activate(style: StyleLike = None) -> Style:
    """Apply a style for the rest of the session, like `plt.style.use()`.

    **Use it when** every figure of a notebook or script should have the style, so you don't
    have to wrap each one in `with lp.use(...)`. Every other rcParam goes back to matplotlib's
    own default, as LBD draws. Undo with `plt.rcdefaults()` or by activating another style.

    Parameters
    ----------
    style : str, path, dict or Style, optional
        As for [`load_style`][lbd.plot.load_style]. `None`: the default preset.

    Returns
    -------
    Style
        The style now active.

    Examples
    --------
    >>> lp.activate("paper")
    """
    s = load_style(style)
    matplotlib.rcParams.update(s.to_rcparams())
    return s


def _figsize(v: Any) -> Optional[Tuple[float, float]]:
    if v is None:
        return None
    ok = isinstance(v, (list, tuple)) and len(v) == 2 and all(
        not isinstance(x, bool) and isinstance(x, numbers.Real) and math.isfinite(x) and x > 0 for x in v)
    if not ok:
        raise ValueError(f"figsize must be (width, height) in inches, two positive numbers, not {v!r}; "
                         "e.g. figsize=(170 / 25.4, 64 / 25.4) for 170 × 64 mm")
    return float(v[0]), float(v[1])


def subplots(nrows: int = 1, ncols: int = 1, style: StyleLike = None, figsize: Optional[Tuple[float, float]] = None,
             **kwargs):
    """`plt.subplots()` with the style's size (or `figsize`) and constrained layout.

    **Use it when** a figure needs another size than the style's (a full-width panel figure)
    or a grid of axes. Call it inside `with lp.use(style):` so what you draw follows the style
    too, or call [`apply`][lbd.plot.apply] at the end.

    Parameters
    ----------
    nrows, ncols : int, optional
        Grid of axes, as in `plt.subplots`.
    style : str, path, dict or Style, optional
        As for [`load_style`][lbd.plot.load_style]. `None`: the default preset.
    figsize : (float, float), optional
        Figure size in inches, as matplotlib's `figsize`, instead of the style's
        `figure.figsize` (e.g. `(170 / 25.4, 64 / 25.4)` for 170 × 64 mm).
    **kwargs
        Passed on to `plt.subplots` (e.g. `sharex=True`, `gridspec_kw=...`).

    Returns
    -------
    fig : matplotlib.figure.Figure
    axs : Axes or array of Axes

    Raises
    ------
    ValueError
        `nrows`/`ncols` below 1, or a size that isn't two positive numbers.
    TypeError
        `width_mm` / `height_mm` (LBD 2): give `figsize` in inches instead.

    Examples
    --------
    >>> with lp.use("thesis"):
    ...     fig, axs = lp.subplots(2, 1, figsize=(85 / 25.4, 120 / 25.4), sharex=True)
    """
    import matplotlib.pyplot as plt

    for name, n in (("nrows", nrows), ("ncols", ncols)):
        if isinstance(n, bool) or not isinstance(n, numbers.Integral) or n < 1:
            raise ValueError(f"{name} must be a whole number >= 1, not {n!r}")
    gone = [k for k in ("width_mm", "height_mm") if k in kwargs]
    if gone:
        raise TypeError(f"{' and '.join(gone)} {'is' if len(gone) == 1 else 'are'} no longer taken: give "
                        "figsize=(width, height) in inches, as matplotlib does, e.g. figsize=(170 / 25.4, 64 / 25.4)")
    s = load_style(style)
    size = _figsize(figsize) or s.figsize
    kwargs.setdefault("layout", "constrained")
    with matplotlib.rc_context(s.to_rcparams()):
        fig, axs = plt.subplots(nrows, ncols, figsize=size, **kwargs)
    return fig, axs


def apply(target, style: StyleLike = None) -> Style:
    """Restyle an existing figure that was made without the style.

    **Use it when** a figure comes from elsewhere (another library, old code) and you can't
    draw it inside [`use`][lbd.plot.use]. From the style's rcParams it sets the background
    colours (`figure.facecolor`, `axes.facecolor`); the frame (`axes.linewidth`,
    `axes.edgecolor`, `axes.spines.*`); ticks (`xtick.*` / `ytick.*`: direction, length, width,
    colour, pad, sides, minor ticks); the grid (`axes.grid`, `grid.*`); label, title, tick and
    legend text sizes; and the font family (`font.family`) of existing text.

    It does **not** change what is already drawn: line and marker colours, widths and sizes,
    and the figure size stay as they are. For those, draw inside `lp.use(style)`.

    Parameters
    ----------
    target : matplotlib Figure, Axes, or a list/array of Axes
        What to restyle (a Figure restyles all its axes).
    style : str, path, dict or Style, optional
        As for [`load_style`][lbd.plot.load_style]. `None`: the default preset.

    Returns
    -------
    Style
        The style applied.

    Raises
    ------
    TypeError
        `target` is not a Figure or Axes.

    Examples
    --------
    >>> fig, ax = plt.subplots()
    >>> ax.hist(x, bins=10)
    >>> lp.apply(fig, "paper")
    """
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure, SubFigure

    if isinstance(target, (Figure, SubFigure)):
        fig, axes = target, list(target.axes)
    elif isinstance(target, Axes):
        fig, axes = target.figure, [target]
    else:
        items = list(np.ravel(np.asarray(target, dtype=object))) if isinstance(target, (list, tuple, np.ndarray)) else None
        if not items or not all(isinstance(a, Axes) for a in items):
            raise TypeError(f"target must be a matplotlib Figure, Axes or a list of Axes, not {type(target).__name__}")
        fig, axes = items[0].figure, items
    s = load_style(style)
    rc = s.rc
    with matplotlib.rc_context(s.to_rcparams()):       # sizes such as "medium" read the style's font size
        fig.set_facecolor(rc("figure.facecolor"))
        for ax in axes:
            _apply_to_axes(ax, rc)
    return s


def _apply_to_axes(ax, rc) -> None:
    """`apply` on one Axes: each setting read from the style's rcParams (`rc(key)`)."""
    from matplotlib.font_manager import FontProperties
    from matplotlib.ticker import AutoMinorLocator, NullLocator

    def size(key: str) -> float:
        return FontProperties(size=rc(key)).get_size_in_points()

    ax.set_facecolor(rc("axes.facecolor"))
    for side, spine in ax.spines.items():
        if side in ("top", "right", "bottom", "left"):
            spine.set_visible(rc(f"axes.spines.{side}"))
            spine.set_linewidth(rc("axes.linewidth"))
            spine.set_edgecolor(rc("axes.edgecolor"))
    for name, axis in (("x", ax.xaxis), ("y", ax.yaxis)):
        t = f"{name}tick"
        for which in ("major", "minor"):
            ax.tick_params(axis=name, which=which, direction=rc(f"{t}.direction"), length=rc(f"{t}.{which}.size"),
                           width=rc(f"{t}.{which}.width"), color=rc(f"{t}.color"), pad=rc(f"{t}.{which}.pad"),
                           **({"labelsize": size(f"{t}.labelsize")} if which == "major" else {}))
        if name == "x":
            ax.tick_params(axis="x", which="both", top=rc("xtick.top"), bottom=rc("xtick.bottom"))
        else:
            ax.tick_params(axis="y", which="both", right=rc("ytick.right"), left=rc("ytick.left"))
        minor = rc(f"{t}.minor.visible")
        if axis.get_scale() == "linear":
            axis.set_minor_locator(AutoMinorLocator() if minor else NullLocator())
        elif not minor:
            axis.set_minor_locator(NullLocator())
        axis.label.set_size(size("axes.labelsize"))
        axis.label.set_color(rc("axes.labelcolor"))
        axis.labelpad = rc("axes.labelpad")
    if rc("axes.grid"):
        ax.grid(True, which=rc("axes.grid.which"), axis=rc("axes.grid.axis"), linewidth=rc("grid.linewidth"),
                color=rc("grid.color"), alpha=rc("grid.alpha"), linestyle=rc("grid.linestyle"))
    else:
        ax.grid(False, which="both")
    ax.title.set_size(size("axes.titlesize"))
    ax.title.set_fontweight(rc("axes.titleweight"))
    texts = [ax.title, ax.xaxis.label, ax.yaxis.label, *ax.get_xticklabels(), *ax.get_yticklabels(), *ax.texts]
    legend = ax.get_legend()
    if legend is not None:
        legend.set_frame_on(rc("legend.frameon"))
        for t in legend.get_texts():
            t.set_size(size("legend.fontsize"))
        texts += list(legend.get_texts())
    for t in texts:
        t.set_fontfamily(rc("font.family"))


def prefix(values, unit: str, to: str = "auto", style: StyleLike = None) -> Tuple[np.ndarray, str]:
    """Put a unit prefix on data: 7e9 Hz becomes 7 GHz (the numbers are scaled to match).

    **Use it when** you plot data yourself and want the same readable units as LBD Viewer, or
    a prefix of your choice. LBD only adds prefixes; it never converts between units (N to
    dyne): store and pass the data in the unit you want to show, then pick the prefix.

    Parameters
    ----------
    values : array_like
        The data, in `unit`.
    unit : str
        Its unit, e.g. `"Hz"`. Give the unit without a prefix (`"Hz"`, not `"GHz"`).
    to : str, optional
        - `"auto"` (default): choose the prefix from the largest absolute value, in steps of
          1000 (… µ m k M G …), like the viewer. Works for base units (`Hz s V A W Ω Ohm F H T
          K m g J C S Pa N eV Wb`); any other unit comes back unchanged, with a warning.
        - a prefix: `"q" "r" "y" "z" "a" "f" "p" "n" "µ"` (or `"u"`) `"m" "c" "d" "da" "h"
          "k" "M" "G" "T" "P" "E" "Z" "Y" "R" "Q"`, for **any** unit: `to="M"` gives MHz,
          `to="c"` on `"m"` gives cm, `to="m"` on `"Oe"` gives mOe.
        - `""`: no prefix (the data comes back unchanged).
    style : str, path, dict or Style, optional
        With `to="auto"`: if this style turns automatic prefixes off
        (`lbd.labels.auto_prefix`), nothing is changed. Ignored for an explicit `to`.

    Returns
    -------
    values : numpy.ndarray
        The scaled data (`values / 10**exponent`).
    unit : str
        The new unit, e.g. `"GHz"`.

    Raises
    ------
    ValueError
        Unknown prefix, or a prefix for an empty unit.
    TypeError
        `unit` isn't a string or `values` isn't numeric.

    Warns
    -----
    UnitWarning
        `to="auto"` with a unit that gets no automatic prefix (e.g. `"dBm"`, `"Oe"`); pass a
        prefix, or `to=""` to keep the unit without the warning.

    Examples
    --------
    >>> f_ghz, f_unit = lp.prefix(np.linspace(4e9, 8e9, 401), "Hz")   # -> GHz
    >>> f_mhz, _ = lp.prefix(np.linspace(4e9, 8e9, 401), "Hz", to="M")
    >>> lp.axis_label("Frequency", f_unit)
    'Frequency (GHz)'
    """
    if to == "auto" and style is not None and not load_style(style).lbd.labels.auto_prefix:
        return np.asarray(values), unit
    factor, new_unit = prefix_scale(values, unit, to)
    arr = np.asarray(values)
    return (arr * factor if factor != 1.0 else arr), new_unit


def axis_label(label: str, unit: str = "", style: StyleLike = None) -> str:
    """An axis title with its unit, written the way the style says: `Frequency (GHz)`.

    **Use it when** you label your own figures, so they match the viewer's: the format
    (`Frequency (GHz)`, `Frequency [GHz]` or `Frequency / GHz`) comes from the style setting
    `lbd.labels.unit_format`, so changing the style changes every label. Pair it with
    [`prefix`][lbd.plot.prefix], which gives the unit.

    Parameters
    ----------
    label : str
        The quantity, e.g. `"Frequency"`.
    unit : str, optional
        The unit, e.g. `"GHz"`. Without a unit only the label is returned.
    style : str, path, dict or Style, optional
        As for [`load_style`][lbd.plot.load_style]. `None`: the default preset. Use the same
        style as the figure.

    Returns
    -------
    str
        `"Frequency (GHz)"`, `"Frequency [GHz]"` or `"Frequency / GHz"`.

    Raises
    ------
    TypeError
        `label` or `unit` is not a string.

    Examples
    --------
    >>> lp.axis_label("Frequency", "GHz", style={"lbd": {"labels": {"unit_format": "slash"}}})
    'Frequency / GHz'
    """
    fmt = load_style(style).lbd.labels.unit_format
    return _axis_label(label, unit, fmt)


_METADATA_FORMATS = {"png", "pdf", "svg"}
JPG_NOTE = ("JPG compresses with loss: thin lines and small text get blurred edges. For papers use PDF; "
            "for Word or slides use PNG")


def save(fig, path: Union[str, Path], style: StyleLike = None, title: Optional[str] = None,
         dpi: Optional[int] = None) -> Path:
    """Save a figure like LBD Viewer's export: exact size, the style's dpi, embedded fonts.

    **Use it when** you save a figure outside its `with lp.use(...)` block, or a figure from
    [`plot`][lbd.plot.plot]: it saves inside the style, so the result is identical to saving
    in the block. The format follows the extension (`.pdf`, `.svg`, `.png`, …); PDF, SVG and
    PNG get `Creator`/`Software` and `Title` metadata.

    Parameters
    ----------
    fig : matplotlib.figure.Figure
        The figure.
    path : str or path-like
        Output file, with an extension.
    style : str, path, dict or Style, optional
        As for [`load_style`][lbd.plot.load_style]. `None`: the style a figure from
        [`plot`][lbd.plot.plot] was drawn with; for any other figure, the default preset.
    title : str, optional
        Stored as the file's title metadata (PDF, SVG, PNG).
    dpi : int, optional
        Resolution instead of the style's `savefig.dpi`.

    Returns
    -------
    pathlib.Path
        The file written.

    Raises
    ------
    ValueError
        No or an unsupported extension, `dpi` not a positive whole number, or a picture too large
        to make (more than 20 000 px a side or 200 Mpx: a RenderError, which is a ValueError).
    TypeError
        `fig` is not a matplotlib Figure.

    Warns
    -----
    LBDWarning
        `title` was given for a format that can't store it; or the format is JPG, which blurs
        lines and text (use PDF or PNG for figures).

    Examples
    --------
    >>> lp.save(fig, "fig2.pdf", style="thesis", title="Power sweep")
    """
    from matplotlib.figure import Figure

    if not isinstance(fig, Figure):
        raise TypeError(f"fig must be a matplotlib Figure, not {type(fig).__name__}")
    path = Path(path)
    fmt = path.suffix.lower().lstrip(".")
    supported = fig.canvas.get_supported_filetypes()
    if not fmt:
        raise ValueError(f"{path.name} has no extension; add one such as .pdf, .svg or .png")
    if fmt not in supported:
        raise ValueError(f"can't save .{fmt} files; supported: {', '.join(sorted(supported))}")
    if dpi is not None and (isinstance(dpi, bool) or not isinstance(dpi, numbers.Integral) or dpi <= 0):
        raise ValueError(f"dpi must be a positive whole number, not {dpi!r}")
    if title is not None and not isinstance(title, str):
        raise TypeError(f"title must be text, not {type(title).__name__}")
    if title and fmt not in _METADATA_FORMATS:
        _warn(f"a title can't be stored in .{fmt} files; it is left out", cause=YOUR_ACTION)
    if fmt in ("jpg", "jpeg"):
        _warn(f"{path.name}: {JPG_NOTE}", cause=YOUR_ACTION)
    s = getattr(fig, "_lbd_style", None) if style is None else None
    s = s or load_style(style)
    _r.check_export_size(*fig.get_size_inches(), dpi or s.dpi)
    creator = f"LBD {lbd.io.VERSION_TEXT} (matplotlib {matplotlib.__version__})"
    title = title or ""
    meta: Optional[Dict[str, Any]] = {
        "png": {"Software": creator, "Title": title},
        "pdf": {"Creator": creator, "Title": title},
        "svg": {"Creator": creator, "Title": title, "Date": None},
    }.get(fmt)
    extra = {"pil_kwargs": {"quality": 95}} if fmt in ("jpg", "jpeg") else {"metadata": meta}
    _layout_from_the_start(fig)
    with matplotlib.rc_context(s.to_rcparams()), _r.ticks_as_on_screen(fig, fmt):   # ticks as in an SVG (F-1203)
        getattr(fig, "_lbd_plain_savefig", fig.savefig)(path, dpi=dpi or s.dpi, **extra)
    return path


# ---- the tool's plot types ---------------------------------------------------------


def _saved_as_drawn(fig, s: Style) -> None:
    """A figure from `lp.plot` is saved as it was drawn, however it is saved:
    - `lp.save(fig, path)` without a style uses the style `lp.plot` drew it with, not the default
      preset (F-1310: 3D axes make their tick labels while they draw, from the settings of that
      moment, so a 30 pt figure saved in the default style placed its box apart);
    - a plain `fig.savefig(...)` also draws inside that style, with the same ticks as on screen in
      every format (F-1203: a PDF or PNG could get another tick step, 0, −2.5 … for 0, −2 …);
    - each save lays it out from where it started (`_layout_from_the_start`), so a second save
      is the first one's picture."""
    fig._lbd_style = s
    plain = fig._lbd_plain_savefig = fig.savefig          # lp.save calls it: it does both itself

    def savefig(fname, *args, **kwargs):
        fmt = kwargs.get("format")
        if fmt is None:
            name = os.fspath(fname) if isinstance(fname, (str, os.PathLike)) else ""
            fmt = os.path.splitext(name)[1][1:].lower() or matplotlib.rcParams["savefig.format"]
        _layout_from_the_start(fig)
        with matplotlib.rc_context(s.to_rcparams()), _r.ticks_as_on_screen(fig, str(fmt).lower()):
            return plain(fname, *args, **kwargs)

    savefig.__doc__ = plain.__doc__
    fig.savefig = savefig
    fig._lbd_layout_start = [(a, a.get_position(original=True).frozen(), a.get_position().frozen(),
                              [axis.labelpad for axis in _axes3d_axes(a)]) for a in fig.axes]


def _axes3d_axes(a) -> List[Any]:
    """A 3D Axes' x, y and z axis (their title distances are LBD's, fitted at each drawing), else none."""
    return [a.xaxis, a.yaxis, a.zaxis] if getattr(a, "name", "") == "3d" else []


def _layout_from_the_start(fig) -> None:
    """Before each save of an `lp.plot` figure, its axes go back to the places they had when
    `lp.plot` returned it, so saving it again (in any format, after a look on screen) gives the
    picture of the first save and of the viewer's export (28a recheck R-4). matplotlib's
    constrained layout measures the tick labels at the axes' current size (and 3D axis titles at
    the distance the last drawing fitted), and the number of ticks follows that size: started from
    the last drawing, the layout came out a little different each time. Axes a program places
    itself (`set_position`, which takes them out of the layout) or adds later are left alone."""
    for a, original, active, pads in getattr(fig, "_lbd_layout_start", ()):
        if a.figure is fig and a.get_in_layout():
            a._set_position(original, which="original")
            a._set_position(active, which="active")
            for axis, pad in zip(_axes3d_axes(a), pads):
                axis.labelpad = pad
def plot(data, kind: Optional[str] = None, values: Union[None, str, Sequence[str]] = None, *,
         style: StyleLike = None, ax=None, file_style: bool = True, **spec: Any):
    """Draw a dataset the way LBD Viewer does: curves, scatter or a heat map.

    **Use it when** your data is an `lbd.Dataset` (in memory, never saved, or read from a file)
    or an `.lbd` file and you want the viewer's figure, reproducibly. It runs the viewer's own
    drawing code, so the same data, settings and style give the same figure. Settings saved in
    the dataset's view (`d.plot`) are used unless overridden here. For plain arrays use
    [`quick`][lbd.plot.quick]; for other figure types draw inside [`use`][lbd.plot.use].

    Parameters
    ----------
    data : lbd.Dataset or path
        A dataset in memory (it never needs to be saved), or an `.lbd` file (only the needed
        values are read).
    kind : {"auto", "curve", "scatter", "heatmap", "matrix", "bars", "bars3d"}, optional
        The plot type. `None`/`"auto"`: curves, or a heat map when the value has two or more axes
        with more than one point.
    values : str or list of str, optional
        The value(s) to plot. Default: the saved view's, else the first value with axes (by name in a file read back). Single
        numbers (values without axes) can only be drawn as bars.
    style : optional
        As for [`load_style`][lbd.plot.load_style]. `None` works like the viewer: the style
        saved whole in the dataset (`style_base`, with a warning once per style when the preset
        of that name here differs), else its preset (`style_name`) if it exists here, else the
        default preset. A saved style made by an older LBD is not read (a warning says so).
        LBD draws from matplotlib's own defaults with the style over them, so your
        `matplotlibrc` and earlier `plt.style.use` calls don't change the figure.
    ax : matplotlib Axes, optional
        Draw into this Axes (one panel of a larger figure) instead of a new figure.
    file_style : bool, optional
        Apply the style changes saved in the dataset (`d.style`) on top of `style`, as the
        viewer does (default); changes made by an older LBD are not read, with a warning.
        `False` uses `style` alone.
    **spec
        Plot settings, as a saved view has them (see the plot settings page of the
        documentation). LBD's data choices: `complex` (`abs`, `db`, `phase`, `phase_deg`,
        `phase_unwrap`, `phase_deg_unwrap`, `real`, `imag`, and `iq` for scatter), `x`, `y`,
        `series`, `select`, `color`, `index`, `all`, and for curves `right` (the values on a
        right-hand axis; default: those of a second unit). matplotlib's own: `axes` (Axes
        properties: `{"title": "…", "xlabel": "…", "xscale": "log", "xlim": [6.99e9, 7.01e9]}`),
        `right_axes`, `mappable` (`clim`, `norm`, `cmap`, `alpha`), `kwargs` (`colorbar`,
        `view_init`, `set_box_aspect`), `lines` (each curve's look) and `calls` (matplotlib calls,
        e.g. `[{"method": "axvline", "args": [7e9]}]`). Each plot type's own: `lbd`. Positions
        are the file's numbers (Hz, also where the axis shows GHz); a label typed is the whole
        label (no unit added). A group given here goes over the saved view's property by
        property.

    Returns
    -------
    matplotlib.figure.Figure or Axes
        A normal matplotlib figure (or `ax`): keep editing it, then show or save it.

    Raises
    ------
    RenderError
        The plot can't be made: an unknown value or axis, a heat map of a 1-D value, an index
        out of range, … (the message lists the valid choices), or the data of a value isn't
        loaded.
    TypeError
        Unknown keyword argument, or `data` isn't a Dataset or a path.

    Warns
    -----
    RenderWarning
        A setting doesn't apply to this plot type and was ignored (e.g. `color` on a curve),
        the file's saved view refers to something that no longer exists, a log scale has values
        <= 0 (those points aren't drawn), or the title is wider than the figure.

    Examples
    --------
    >>> fig = lp.plot("sweep.lbd")                                   # the file's saved view
    >>> fig = lp.plot(d, "heatmap", "S21", complex="db", style="thesis")
    >>> fig = lp.plot(d, "curve", "S21", complex="phase_deg", series="power")
    >>> fig = lp.plot(d, "curve", "S21", axes={"xscale": "log", "xlim": [1e9, 1e10]})
    """
    unknown = set(spec) - SPEC_KEYS
    if unknown:
        raise TypeError(f"unknown plot setting(s) {sorted(unknown)}; allowed: {sorted(SPEC_KEYS)}")
    if kind is not None and not isinstance(kind, str):
        raise TypeError(f"kind must be a string such as 'curve', not {type(kind).__name__}")
    if not isinstance(file_style, bool):
        raise TypeError("file_style must be True or False")
    full_spec: Dict[str, Any] = dict(spec)
    if kind:
        full_spec["kind"] = kind
    if values is not None:
        full_spec["values"] = [values] if isinstance(values, str) else list(values)

    if isinstance(data, (str, os.PathLike)):

        # the header's notes (a newer format, unknown saved settings) and the plot's checks come
        # again below, when the values are read: said once (F-1004)
        with lbd.io._quiet(lbd.LBDWarning):
            header = _r.file_header(data)            # with the values plugins keep in it (spec §1.10)
            resolved = _r.resolve_spec(header, full_spec)
        d = _r.file_values(data, _r.needed_values(header, resolved), say=True)
    elif isinstance(data, lbd.Dataset):
        d = data
    else:
        raise TypeError(f"data must be an lbd.Dataset or a path to an .lbd file, not {type(data).__name__}")
    full_spec = _r.figure_spec(d, full_spec)             # computed plots are Explore only (20.18)
    resolved = _r.resolve_spec(d, full_spec)
    missing = [n for n in _r.needed_values(d, resolved) if d.values[n].data is None]
    if missing:
        raise _r.RenderError(f"the data of {missing} is not loaded (dataset read with lbd.info or "
                             "load(values=...)); load it with lbd.load(path)")

    s = _style_for(d, style, file_style)
    with matplotlib.rc_context(s.to_rcparams()):
        if ax is None:
            import matplotlib.pyplot as plt

            fig = plt.figure(figsize=s.figsize, layout="constrained")
            _r.build_figure(d, resolved, s, fig=fig)
            _saved_as_drawn(fig, s)
            return fig
        from matplotlib.axes import Axes

        if not isinstance(ax, Axes):
            raise TypeError(f"ax must be a matplotlib Axes, not {type(ax).__name__}")
        _r.build_figure(d, resolved, s, ax=ax)
        return ax


def right_axis(ax):
    """The right-hand axis that [`plot`][lbd.plot.plot] drew beside `ax`, or None.

    Curves of two units get a second matplotlib Axes on the right (the values of the first
    value's unit on the left, the others on the right; or the values in `right=[...]`). Use it
    for your own changes to that side.

    Parameters
    ----------
    ax : matplotlib Axes
        The plot's axes (`fig.axes[0]` of a figure from `plot`, or the `ax` you passed).

    Returns
    -------
    matplotlib Axes or None
        The right-hand Axes, or None when the plot has one vertical axis.

    Examples
    --------
    >>> fig = lp.plot(d, "curve", ["V", "I"])        # volts left, amperes right
    >>> lp.right_axis(fig.axes[0]).set_ylim(0, 5)    # in the numbers shown (mA)
    """
    return _r.right_axis(ax)


def preview(style: StyleLike = None, sample: str = "curves"):
    """Draw a built-in sample figure in a style, to see what the style looks like.

    **Use it when** you are making or changing a style preset (or a style file) and want to see
    it without data of your own: the same sample figures as the preview of LBD Viewer's Styles
    page, drawn by the same code. Each sample is made for a group of settings, so pick the one
    that shows what you are changing.

    Parameters
    ----------
    style : optional
        As for [`load_style`][lbd.plot.load_style]: a preset name, a style file, a dict or a
        Style. `None`: the default preset.
    sample : {"curves", "map", "scatter", "two_axes"}, optional
        `"curves"` (colours, lines, markers, legend, title, axis labels, ticks, grid, frame),
        `"map"` (colour map and colour bar), `"scatter"` (markers, colours by group, legend) or
        `"two_axes"` (the right-hand axis).

    Returns
    -------
    matplotlib.figure.Figure
        The figure at the style's size: show it, or save it with [`save`][lbd.plot.save].

    Raises
    ------
    ValueError
        `sample` is not one of the samples (the message lists them).
    StyleError
        The style is invalid or the preset doesn't exist.

    Examples
    --------
    >>> fig = lp.preview("default")                      # the curves sample
    >>> fig = lp.preview({"rcparams": {"figure.figsize": [120 / 25.4, 64 / 25.4]}}, sample="map")
    """
    from .samples import sample as _sample

    d = _sample(sample)
    return plot(d, style=load_style(style), file_style=False)


def complete_style(style: StyleLike) -> Tuple[Optional[str], Dict[str, Any]]:
    """(its name, the style made complete) as a file stores them (`style_name`, `style_base`)."""
    s = load_style(style)
    return s.name or None, s.model_dump(mode="json", exclude={"name"})   # LBD's built-in set and the user's (D6)


def saved_style(d: "lbd.Dataset") -> Optional[Style]:
    """The style saved whole in the file (`style_base`), or None (none saved, or it can't be read:
    a warning says so and the file is drawn as if it had none)."""
    where = f"{d.path.name + ': ' if getattr(d, 'path', None) else ''}the style saved in the file"
    # an older LBD's complete style read from the file is not read (d.style_base is None, spec §1.5);
    # reading the file said so (lbd.load), so it isn't said again here
    if getattr(d, "style_base", None) and is_older(d.style_base):
        # one set by a program with an older version: said here, as nothing read it
        _warn(f"{older_style_text(d.style_base.get('lbd_style'), where)}; drawn with the preset named by the file",
              StyleWarning, cause=YOUR_FILE, rule="1.5")
        return None
    if not getattr(d, "style_base", None):
        return None
    try:
        s = from_dict(d.style_base, unknown="warn", where=where)
    except StyleError as e:
        _warn(f"{where} can't be used ({e}); drawn with the preset named by the file", StyleWarning, cause=YOUR_FILE, rule="1.5")
        return None
    s.name = d.style_name
    return s


def _flat(v: Any, at: str = "") -> Dict[str, Any]:
    if isinstance(v, Mapping) and v:
        out: Dict[str, Any] = {}
        for k, x in v.items():
            out.update(_flat(x, f"{at}.{k}" if at else str(k)))
        return out
    return {at: v}


def style_differences(d: Union["lbd.Dataset", str, os.PathLike]) -> List[Dict[str, Any]]:
    """How the style saved in a file differs from the preset of the same name on this computer.

    A file saved with a preset carries that style whole (`style_base`) and is drawn with it.
    When the preset of that name here has other settings, `plot` warns once and draws the file
    as saved; this lists the differences.

    Parameters
    ----------
    d : lbd.Dataset or path
        The dataset or `.lbd` file (only its header is read).

    Returns
    -------
    list of dict
        One `{"setting": "rcparams.font.size", "file": 9.0, "computer": 10.0}` per setting
        that differs (`None`: not set on that side); the description is not compared, it doesn't
        change the figure. Empty when they are the same, when the file
        carries no style, or when this computer has no preset of that name.

    Examples
    --------
    >>> for x in lp.style_differences("sweep.lbd"):
    ...     print(x["setting"], x["file"], "→", x["computer"])
    """
    if isinstance(d, (str, os.PathLike)):
        d = lbd.info(d)
    return saved_differences(d, PresetStore())


def saved_differences(d: "lbd.Dataset", store: PresetStore, preset: Optional[str] = None) -> List[Dict[str, Any]]:
    """`style_differences` against the presets of `store` (LBD Viewer passes its own); `preset`:
    against that preset instead of the one of the file's name (a file saved under a preset's old
    name: the Styles page's update, plan 30 §3c)."""
    saved = saved_style(d)
    preset = preset or d.style_name
    if saved is None or not preset or preset not in store.names():
        return []
    # the description doesn't change the figure: not a difference (F-1709)
    a = _flat(saved.model_dump(mode="json", exclude={"name", "description"}))
    b = _flat(store.style(preset).model_dump(mode="json", exclude={"name", "description"}))
    return [{"setting": k, "file": a.get(k), "computer": b.get(k)}
            for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]


_WARNED_DIFFERENT: set = set()     # style names warned about in this run (once per style, 20a §11.11)


def _say_if_different(d: "lbd.Dataset") -> None:
    if not d.style_name or d.style_name in _WARNED_DIFFERENT:
        return

    # reads the saved style again: what that reading says (unknown settings, a bad value) the
    # caller's own reading has already said, so it is said once
    with lbd.io._quiet(StyleWarning):
        diff = style_differences(d)
    if not diff:
        return
    _WARNED_DIFFERENT.add(d.style_name)
    shown = ", ".join(f"{x['setting']} {x['file']} → {x['computer']}" for x in diff[:3])
    more = f" and {len(diff) - 3} more" if len(diff) > 3 else ""
    where = d.path.name if d.path else "this dataset"
    _warn(f"'{d.style_name}' saved in {where} differs from '{d.style_name}' on this computer ({shown}{more}); "
          f"drawn as saved in the file. To use this computer's version: lp.plot(d, style={d.style_name!r}); "
          "lp.style_differences(d) lists the differences, lp.restyle(paths, name) updates files", StyleWarning)


def restyle(paths: Union[str, os.PathLike, Sequence[Union[str, os.PathLike]]], style: StyleLike) -> List[Path]:
    """Save `style` whole into files' saved views (their `style_name` and `style_base`).

    Files never follow a preset by themselves: after changing a preset, use this to update the
    files that should look like it now (their data, saved view settings and own style changes
    are not touched).

    Parameters
    ----------
    paths : path or list of paths
        `.lbd` files.
    style : str, path, dict or Style
        As for [`load_style`][lbd.plot.load_style], e.g. the preset's name.

    Returns
    -------
    list of Path
        The files updated. A file that can't be (being measured, read-only, not an LBD file) is
        left as it is, with a warning naming it and why. (A view's calls are in the file's
        numbers, so another style's unit prefix doesn't move them.)

    Examples
    --------
    >>> lp.restyle(sorted(Path("run7").glob("*.lbd")), "thesis")
    """
    name, base = complete_style(style)
    new = load_style(style)
    items = [paths] if isinstance(paths, (str, os.PathLike)) else list(paths)
    done: List[Path] = []
    for p in items:
        try:
            lbd.set_plot(p, style_name=name, style_base=base)
            done.append(Path(p))
        except (lbd.LBDError, OSError) as e:
            _warn(f"{Path(p).name}: not restyled: {e}", StyleWarning)
    return done


def _style_for(d: "lbd.Dataset", style: StyleLike, file_style: bool) -> Style:
    store = PresetStore()
    own = d.style if file_style else None
    # an older LBD's own style changes read from the file are not read (d.style is None, spec §1.5);
    # reading the file said so (lbd.load), so it isn't said again here
    if own and is_older(own):
        # set by a program with an older version: said here, as nothing read it
        where = f"{d.path.name + ': ' if d.path else ''}the file's own style changes"
        _warn(f"{older_style_text(own.get('lbd_style'), where)}; drawn without them", StyleWarning, cause=YOUR_FILE, rule="1.5")
        own = None
    if style is None:
        saved = saved_style(d)              # the file's complete style (20a §11.11, case 2)
        if saved is not None:
            _say_if_different(d)
            if not own:
                return saved
            return from_dict(own, base=saved.model_dump(mode="json"), unknown="warn", where="the file's own style")
        name = default_preset_name()
        if d.style_name:
            if d.style_name in store.names():
                name = d.style_name
            else:
                _warn(f"{(d.path.name + ': ') if d.path else ''}the style preset {d.style_name!r} named by this "
                      f"file doesn't exist here; using {name!r}", StyleWarning, cause=THE_COMPUTER)
        return store.resolve(name, file_style=own)
    base = load_style(style)
    if not own:
        return base
    return from_dict(own, base=base.model_dump(mode="json"), unknown="warn", where="the file's own style")


def quick(x, y=None, kind: Optional[str] = None, *, z=None, color=None,
          x_label: str = "x", x_unit: str = "", y_label: str = "y", y_unit: str = "",
          z_label: str = "z", z_unit: str = "", color_label: str = "color", color_unit: str = "",
          title: Optional[str] = None, style: StyleLike = None, ax=None, **spec: Any):
    """Plot plain arrays with LBD's look, without making a Dataset or a file.

    **Use it when** you have numbers in arrays (a fit, a simulation, a quick check) and want
    the viewer's look in one line. It builds a temporary Dataset and calls
    [`plot`][lbd.plot.plot], so the result is identical to the viewer's figures.

    Parameters
    ----------
    x : array_like
        Horizontal coordinates. Curves need 1-D `x`. For a scatter plot with `x` that isn't a
        sorted 1-D coordinate (e.g. I/Q data) the points are plotted pairwise against `y`.
    y : array_like or dict of str to array_like
        The data (same shape as `x`), or several named series (the names become the legend).
        For a heat map: the vertical coordinates.
    kind : {"curve", "scatter", "heatmap"}, optional
        Default `"curve"`, or `"heatmap"` when `z` is given.
    z : array_like, optional
        Heat-map values, shape `(len(y), len(x))`.
    color : array_like, optional
        Scatter only: colour the points by this quantity (same shape as `y`).
    x_label, x_unit, y_label, y_unit, z_label, z_unit, color_label, color_unit : str, optional
        Labels and units. Base units get automatic prefixes like in the viewer.
    title : str, optional
        Title above the plot.
    style, ax
        As for [`plot`][lbd.plot.plot].
    **spec
        `complex`, `axes` (matplotlib's Axes properties: `{"xscale": "log"}`) and `calls` (see
        the plot settings page).

    Returns
    -------
    matplotlib.figure.Figure or Axes

    Raises
    ------
    TypeError
        `y` missing, `color` for a curve or heat map, an unknown keyword argument.
    ValueError
        Arrays of the wrong shape or length (the message names which), empty data, an unknown
        `kind`.

    Examples
    --------
    >>> lp.quick(t, v, x_label="Time", x_unit="s", y_label="Signal", y_unit="V")
    >>> lp.quick(t, {"data": v, "fit": v_fit})
    >>> lp.quick(i, q, kind="scatter", color=power, color_label="Power", color_unit="dBm")
    >>> lp.quick(f, p, z=Z, z_label="|S21|", z_unit="dB")
    """
    unknown = set(spec) - _QUICK_SPEC_KEYS
    if unknown:
        raise TypeError(f"quick() doesn't take {sorted(unknown)}; it takes {sorted(_QUICK_SPEC_KEYS)} besides its "
                        "own arguments (use lp.plot for the other settings)")
    if kind is not None and kind not in ("curve", "scatter", "heatmap"):
        raise ValueError(f"kind must be 'curve', 'scatter' or 'heatmap', not {kind!r}")
    if y is None:
        raise TypeError("quick() needs y (and z for a heat map)")
    kind = kind or ("heatmap" if z is not None else "curve")
    spec = dict(spec)
    if title:
        spec["axes"] = {**(spec.get("axes") or {}), "title": title}
    extra: Dict[str, Any] = {}
    d = lbd.Dataset(title=title or "")
    x = _numeric(x, "x")

    if kind == "heatmap":
        if z is None:
            raise TypeError("a heat map needs z (shape (len(y), len(x)))")
        if color is not None:
            raise TypeError("color is for scatter plots; a heat map is coloured by z")
        y_arr, z_arr = _numeric(y, "y"), _numeric(z, "z")
        if x.ndim != 1 or y_arr.ndim != 1:
            raise ValueError(f"for a heat map x and y must be 1-D coordinates, got shapes {x.shape} and {y_arr.shape}")
        if z_arr.shape != (len(y_arr), len(x)):
            raise ValueError(f"z must have shape (len(y), len(x)) = {(len(y_arr), len(x))}, got {z_arr.shape}")
        d.add_axis("x", x, unit=x_unit, label=x_label)
        d.add_axis("y", y_arr, unit=y_unit, label=y_label)
        d.add_value("z", z_arr, axes=["y", "x"], unit=z_unit, label=z_label)
        return plot(d, "heatmap", "z", style=style, ax=ax, file_style=False, **extra, **spec)
    if z is not None:
        raise TypeError(f"z is only used by heat maps, not kind={kind!r}")

    series = dict(y) if isinstance(y, Mapping) else {y_label: y}
    if not series:
        raise ValueError("y is an empty dict; give at least one series")
    arrays = {str(lab): _numeric(arr, f"y[{lab!r}]" if isinstance(y, Mapping) else "y") for lab, arr in series.items()}
    for lab, arr in arrays.items():
        if arr.shape != x.shape:
            raise ValueError(f"{'series ' + repr(lab) if isinstance(y, Mapping) else 'y'} has shape {arr.shape} "
                             f"but x has shape {x.shape}; they must match point by point")
    c_arr = None
    if color is not None:
        if kind != "scatter":
            raise TypeError("color is for scatter plots (kind='scatter')")
        c_arr = _numeric(color, "color")
        if c_arr.shape != x.shape:
            raise ValueError(f"color has shape {c_arr.shape} but x has shape {x.shape}")

    pairwise = x.ndim != 1 or (kind == "scatter" and x.size > 1 and not np.all(np.diff(x) >= 0))
    if pairwise:
        if kind == "curve":
            raise ValueError(f"for curves x must be 1-D, got shape {x.shape}; use kind='scatter' to plot points pairwise")
        # x isn't a sorted 1-D coordinate (e.g. I/Q data): plot value against value
        d.add_axis("i", np.arange(x.size, dtype=float), label="index")
        d.add_value("x", x.ravel(), axes="i", unit=x_unit, label=x_label)
        axes = "i"
    else:
        d.add_axis("x", x, unit=x_unit, label=x_label)
        axes = "x"
    names = []
    for k, (lab, arr) in enumerate(arrays.items(), start=1):
        name = f"y{k}"
        d.add_value(name, arr.ravel() if pairwise else arr, axes=axes, unit=y_unit, label=lab)
        names.append(name)
    plot_spec: Dict[str, Any] = dict(spec)
    if c_arr is not None:
        d.add_value("c", c_arr.ravel() if pairwise else c_arr, axes=axes, unit=color_unit, label=color_label)
        plot_spec["color"] = "c"
    if kind == "scatter":
        plot_spec["x"] = "x"
    s = load_style(style)
    out = plot(d, kind, names, style=s, ax=ax, file_style=False, **extra, **plot_spec)
    if len(names) > 1 and "ylabel" not in (spec.get("axes") or {}):
        # several series: the axis is named by y_label (the legend names the series), with the unit shown
        drawn = out if ax is not None else out.axes[0]
        p = _r.ticks.prefix_of(drawn.yaxis)
        drawn.set_ylabel(_axis_label(y_label, p.unit if p is not None else y_unit, s.lbd.labels.unit_format))
    return out


def _numeric(a: Any, what: str) -> np.ndarray:
    arr = np.asarray(a)
    if arr.dtype.kind not in "biufc":
        raise ValueError(f"{what} must be numbers, got {arr.dtype}")
    if arr.size == 0:
        raise ValueError(f"{what} is empty")
    if arr.ndim == 0:
        raise ValueError(f"{what} must be an array, not a single number")
    return arr
