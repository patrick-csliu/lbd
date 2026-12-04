"""A plugin's colour theme (plan 30, 3c; choice A19).

A theme is colours only: values for LBD's own colour names (the CSS variables of the page's
`styles.css`, without their `--`), light ones and, optionally, dark ones. It is read from the
plugin's manifest; no code of the plugin runs. The chosen one is kept in its own setting,
`display.plugin_theme` (`"<plugin id>/<theme name>"`, config.py), on top of LBD's Theme setting
(System, Light, Dark): Light uses its light colours, Dark its dark ones (without dark ones, LBD's
own dark colours), System picks between them as the system does.

A chosen theme whose plugin isn't on (turned off, removed, plugins off) or that the plugin no
longer has: LBD's own colours of the chosen Theme, with a one-line note; settings.json is never
refused for it. Figures never change: they keep their own (print) colours.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

# LBD's colour names a theme may set (styles.css :root, colours only; the figure's own background
# stays white: figures are print figures)
TOKENS = ("bg", "panel", "panel-2", "border", "line-soft", "line-title", "text", "muted", "accent", "accent-text",
          "danger-text", "warn", "star", "cursor-1", "cursor-2", "accent-soft", "accent-selected", "danger",
          "danger-soft", "warn-soft", "warn-text", "warn-line", "figure-surround", "json-key", "json-string",
          "json-number", "json-literal")

_said: set = set()


def available(plugins: Any) -> List[Tuple[Any, Any]]:
    """(plugin, theme) for each theme of the plugins that are on, in the plugins' order."""
    if plugins is None or not plugins.enabled:
        return []
    out = []
    for pid in dict.fromkeys(f.id for f in plugins.found()):
        f = plugins.get(pid)
        if plugins.is_on(f):
            out += [(f, t) for t in f.manifest.contributions.themes]
    return out


def _colours(f: Any, theme: Any, colours: Dict[str, str]) -> Dict[str, str]:
    """The colours LBD has names for; others left out, said once in LBD's log."""
    unknown = sorted(k for k in colours if k not in TOKENS)
    key = (f.id, f.version, theme.name, tuple(unknown))
    if unknown and key not in _said:
        _said.add(key)
        import lbd

        from . import log

        log.write("Warning", f"{f.name} {f.version}: its theme '{theme.title}' names colours LBD doesn't have "
                             f"({', '.join(unknown)}); they are left out. LBD's colour names: {', '.join(TOKENS)}",
                  cause=lbd.io.A_PLUGIN)
    return {k: v for k, v in colours.items() if k in TOKENS}


def answer(cfg: Any, plugins: Any, theme_setting: str) -> Dict[str, Any]:
    """What the page needs: {"chosen": the setting or None, "theme": {id, title, plugin, colors,
    dark_colors} or None, "themes": [{id, title, plugin}] to choose from, "note": why the chosen one
    isn't used, or None}."""
    chosen, note = cfg.plugin_theme()
    found = available(plugins)
    themes = [{"id": f"{f.id}/{t.name}", "title": t.title, "plugin": f.name} for f, t in found]
    theme: Optional[Dict[str, Any]] = None
    if chosen is not None:
        match = next(((f, t) for f, t in found if f"{f.id}/{t.name}" == chosen), None)
        if match is not None:
            f, t = match
            theme = {"id": chosen, "title": t.title, "plugin": f.name, "colors": _colours(f, t, t.colors),
                     "dark_colors": _colours(f, t, t.dark_colors)}
        else:
            pid, _, name = chosen.partition("/")
            why = _why_not(plugins, pid, name)
            own = {"system": "System", "light": "Light", "dark": "Dark"}.get(theme_setting, theme_setting)
            note = f"The theme '{name}' of {why}: LBD's {own} colours are used. Choose another in Settings → General."
    return {"chosen": chosen, "theme": theme, "themes": themes, "note": note}


def _why_not(plugins: Any, pid: str, name: str) -> str:
    if plugins is None or not plugins.enabled:
        return f"{pid} isn't used: plugins are turned off in this viewer"
    try:
        f = plugins.get(pid)
    except Exception:  # noqa: BLE001 - not there: said so
        return f"{pid} isn't used: the plugin isn't added here"
    if not plugins.is_on(f):
        return f"{f.name} isn't used: the plugin is turned off"
    return f"{f.name} {f.version} isn't used: the plugin has no theme '{name}'"
