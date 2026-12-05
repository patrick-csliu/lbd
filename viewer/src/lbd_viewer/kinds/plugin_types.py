"""Plugins' plot types in an Explore session (plan 35 §19a.6).

Explore's Plot type menu lists the plot types of the plugins that are on after LBD's own. The
server never runs a plugin's code: each picture is drawn by the plugin drawing worker
(plugin_draw.py, `explore_picture`), and the session shows it. What else the panel does depends on
the manifest's `explore_cursors`:

- `explore_cursors = true`: the plugin says its axes are plain data axes (x the swept axis, y the
  value). The session reads the data as curves (its `base` is "curve"): cursors snap to the stored
  points, Max, Min and Peak search them, the curves can be picked and listed; LBD draws the axes,
  their ticks and labels, and the plugin's drawing fills the plot box, at the same limits.
- otherwise: the picture is the plugin's whole figure at the panel's size. It has no cursors, no
  zoom and no search, and the panel says so.

Explore's state (the panel's settings, its cursors) stays in LBD's database, never in the file.
"""

from typing import Any, Dict, List, Optional, Tuple, Type

import numpy as np

from . import Interaction
from .curve import Curve


def _empty_picture() -> np.ndarray:
    return np.zeros((1, 1, 4), np.uint8)


class _Drawn:
    """The plugin drawing worker's picture for one panel, asked again only when what it shows changed."""

    def __init__(self) -> None:
        self.key: Any = None
        self.rgba: np.ndarray = _empty_picture()

    def get(self, s: Any, box: Optional[Tuple[int, int, int, int]], xlim: Any, ylim: Any) -> np.ndarray:
        from .. import plugin_draw

        size = (int(round(s.fig.bbox.width)), int(round(s.fig.bbox.height)))
        key = (repr(s.spec), size, float(s.fig.dpi), box, tuple(xlim or ()), tuple(ylim or ()), id(s.style))
        if key != self.key:
            self.rgba = plugin_draw.explore_picture(s.path, s.spec, s.style, size, float(s.fig.dpi), box, xlim, ylim)
            self.key = key
        return self.rgba


class PluginCurves(Curve):
    """A plugin's plot type whose axes are plain data axes: read as curves, drawn by the plugin."""

    name = ""                           # the plot type's name, "<plugin id>:<name>" (interaction_for)
    kind = "curve"
    base = "curve"                      # the session reads and prepares the data as curves
    title = ""
    plugin = ""                         # the plugin in words: "LBD Demo 0.1.0"
    operations = False
    no_operations = "Operations aren't available on a plugin's plot type"

    def __init__(self, session: Any):
        super().__init__(session)
        self.drawn = _Drawn()

    def make_axes(self) -> Any:
        return self.s.fig.add_subplot()                 # plain axes: the plugin's projection is drawn by the worker

    def setup(self) -> None:
        super().setup()
        ax = self.s.ax
        legend = ax.get_legend()
        if legend is not None:
            legend.set_visible(False)                   # the plugin's picture has its own
        self.image = ax.imshow(_empty_picture(), extent=(0, 1, 0, 1), transform=ax.transAxes, interpolation="nearest",
                               aspect="auto", zorder=2.5)

    def before_picture(self, xlim: Any, ylim: Any) -> None:
        """Out of the render lock: the plugin's drawing of the plot box at these limits."""
        self.rgba = self.drawn.get(self.s, self.s._plot_area(), list(xlim), list(ylim))

    def picture(self, pxe, pye, stat, draft, w, h):
        super().picture(pxe, pye, stat, draft, w, h)    # the curves as LBD reads them: picking, highlighting
        s = self.s
        for artist in [*s.lines, *s.dot_artists, s.line_image]:
            artist.set_visible(False)
        self.image.set_data(getattr(self, "rgba", _empty_picture()))
        return f"drawn by {self.plugin}", False


class PluginPicture(Interaction):
    """A plugin's plot type whose axes aren't plain data axes: the plugin's whole figure, no cursors."""

    name = ""
    kind = ""
    title = ""
    plugin = ""
    cursor_types: Tuple[str, ...] = ()
    syncs = False
    log_x = False

    def __init__(self, session: Any):
        super().__init__(session)
        self.drawn = _Drawn()

    @classmethod
    def prepare(cls, s: Any) -> Any:
        return None                                     # nothing to prepare here: the worker reads the file

    def make_axes(self) -> Any:
        return self.s.fig.add_subplot()

    def setup(self) -> None:
        ax = self.s.ax
        ax.set_axis_off()
        self.image = ax.imshow(_empty_picture(), extent=(0, 1, 0, 1), transform=ax.transAxes, interpolation="nearest",
                               aspect="auto")

    def lay_out(self) -> None:
        self.s.fig.set_layout_engine("none")
        self.s.ax.set_position([0, 0, 1, 1])            # the picture fills the panel

    def limits(self) -> Tuple[Tuple[float, float], Tuple[float, float]]:
        return (0.0, 1.0), (0.0, 1.0)

    def frame(self, xlim, ylim) -> None:
        self.s.ax.set_xlim(0, 1)                        # no zoom: the picture is the plugin's figure
        self.s.ax.set_ylim(0, 1)

    def before_picture(self, xlim: Any, ylim: Any) -> None:
        self.rgba = self.drawn.get(self.s, None, None, None)

    def picture(self, pxe, pye, stat, draft, w, h) -> Tuple[str, bool]:
        self.image.set_data(getattr(self, "rgba", _empty_picture()))
        return f"drawn by {self.plugin}", False

    def hidden(self) -> Tuple[List[str], Optional[str]]:
        return [f"{self.title} has no cursors, zoom or Max/Min in Explore: {self.plugin} doesn't say its axes are "
                "plain data axes (its manifest's explore_cursors). Open it in Figure to set its view."], None

    def table(self, numbers: str, view: Optional[Dict[str, Any]]) -> Any:
        from ..explore import ExploreError

        raise ExploreError(f"Save as CSV isn't available on {self.title}: choose Curves or Heat map to save the numbers")

    def meta(self) -> Dict[str, Any]:
        return {}


def interaction_for(plugin_id: str, plugin: str, c: Any) -> Type[Interaction]:
    """The Explore class of plot type `c` (a manifest's plot type) of plugin `plugin_id` (`plugin`:
    its name and version in words)."""
    base = PluginCurves if c.explore_cursors else PluginPicture
    ref = f"{plugin_id}:{c.name}"
    attrs = {"name": ref, "title": c.title, "plugin": plugin}
    if not c.explore_cursors:
        attrs["kind"] = ref
    return type(f"Explore_{plugin_id}_{c.name}".replace("-", "_"), (base,), attrs)


INTERACTION = None
