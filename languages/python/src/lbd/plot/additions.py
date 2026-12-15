"""Drawing additions: what a view draws on the plot besides the data (the view's `drawings`).

A view's `drawings` is a list of `{"type": <name>, "options": {...}}`, drawn in list order after
the plot (the order of `lbd.plot.render.build_figure`: after `lines`, before the calls). Each type
is one `Addition` in a registry; LBD has none of its own, so the list is for types registered
later (a plugin's: error bars, marks, bands …). What a type draws and which options it takes is
its own decision.

An entry whose type isn't registered (its plugin is missing) is kept in the view, said once and
not drawn; an entry with wrong options is refused when given, and left out with a note when it
comes from a saved view.
"""

import re
import warnings
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple


@dataclass(frozen=True)
class Addition:
    """A type of drawing addition.

    `check(options)`: the options checked and completed (raise ValueError or TypeError saying
    what is wrong). `draw(fig, ax, model, d, spec, style, options)`: draws on the plot's axes
    (`model`, `d`, `spec`, `style` as the plot type got them). `kinds`: the plot types it is
    offered for (None: every type).
    """

    name: str
    title: str
    check: Callable[[Dict[str, Any]], Dict[str, Any]]
    draw: Callable[..., None]
    kinds: Optional[Tuple[str, ...]] = None


ADDITIONS: Dict[str, Addition] = {}


def register(addition: Addition) -> None:
    """Add a type of drawing addition (a name can be registered once)."""
    if addition.name in ADDITIONS:
        raise ValueError(f"the drawing addition {addition.name!r} is registered twice")
    ADDITIONS[addition.name] = addition


def listed() -> List[Dict[str, Any]]:
    """The types for the page: name, title and the plot types each is offered for (None: all)."""
    return [{"name": a.name, "title": a.title, "kinds": list(a.kinds) if a.kinds is not None else None}
            for a in list(ADDITIONS.values())]


def check_shape(v: Any) -> List[Dict[str, Any]]:
    """A view's `drawings`: a list of {"type": name, "options": {...}} (options may be left out).
    Raises ValueError naming the entry."""
    if not isinstance(v, (list, tuple)):
        raise ValueError(f"drawings must be a list of {{\"type\": …, \"options\": {{…}}}}, not {type(v).__name__}")
    out = []
    for i, item in enumerate(v):
        if not isinstance(item, Mapping) or not isinstance(item.get("type"), str) or not item["type"]:
            raise ValueError(f"drawings[{i}] must be an object with a \"type\" (a name) and its \"options\", not {item!r}")
        extra = sorted(str(k) for k in item if k not in ("type", "options"))
        if extra:
            raise ValueError(f"drawings[{i}]: unknown key(s) {extra}; an entry has \"type\" and \"options\"")
        options = item.get("options", {})
        if not isinstance(options, Mapping):
            raise ValueError(f"drawings[{i}].options must be an object, not {type(options).__name__}")
        out.append({"type": item["type"], "options": dict(options)})
    return out


def check_entry(i: int, item: Dict[str, Any], kind: str) -> Dict[str, Any]:
    """One entry of a view's `drawings` for plot type `kind`: a registered type checks its
    options; an entry of a type that isn't registered is kept as it is. Raises ValueError."""
    a = ADDITIONS.get(item["type"])
    if a is None:
        return item
    if a.kinds is not None and kind not in a.kinds:
        raise ValueError(f"drawings[{i}] ({a.title}) isn't drawn on this plot type; it is for {', '.join(a.kinds)}")
    try:
        options = a.check(dict(item["options"]))
    except (ValueError, TypeError) as e:
        raise ValueError(f"drawings[{i}] ({a.title}): {e}") from None
    return {"type": item["type"], "options": options}


def missing(items: List[Dict[str, Any]]) -> List[str]:
    """The types of `items` that aren't registered, once each."""
    return list(dict.fromkeys(item["type"] for item in items if item["type"] not in ADDITIONS))


NOTE_OF = re.compile(r"drawings\[(\d+)\] \([^)]*\): ")
"""Where a drawing's note (`lbd.plugins.PluginNote`) says which drawing it is about, as `draw`
words it: "drawings[0] (Saved fit): …" (after the plugin's name, which the viewer puts first)."""


def draw(fig: Any, ax: Any, model: Any, d: Any, spec: Dict[str, Any], style: Any) -> bool:
    """Draw the view's additions in list order (those whose type is registered). True when they
    drew a labelled artist (the legend then shows it, as for a call's).

    A drawing's notes (`lbd.plugins.PluginNote`: plain words about that drawing, e.g. why it draws
    nothing here) are said again starting with "drawings[i] (title): ", so the Figure page shows
    each in its drawing's box (`NOTE_OF`); its other warnings are said as they came."""
    before = len(ax.get_legend_handles_labels()[1])
    for i, item in enumerate(spec.get("drawings") or []):
        a = ADDITIONS.get(item["type"])
        if a is None:
            continue
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            a.draw(fig, ax, model, d, spec, style, item["options"])
        for w in caught:
            text = str(w.message)
            if _is_note(w.category):
                text = f"drawings[{i}] ({a.title}): {text}"
            warnings.warn_explicit(text, w.category, w.filename, w.lineno)
    return len(ax.get_legend_handles_labels()[1]) > before


def _is_note(category: type) -> bool:
    """A plugin's note about its drawing (lbd.plugins is only imported once a plugin's drawing
    said something: `import lbd.plot` never imports it)."""
    from lbd.plugins.api import PluginNote

    return issubclass(category, PluginNote)
