"""A plugin's "open window" answer (plan 35 §8): a command, file action or action that returns
`lbd.plugins.OpenWindow(page, key, title)` (alone, or in a list with other values) asks LBD to open
one of the same plugin's window pages (`opens = "window"`). The server takes them out of the call's
value and hands them to the page beside it (`"windows"`); the page opens them (PluginScreen.tsx).

Only what the user starts may open a window (`WINDOW_KINDS`); a display part (a view, a status
item, …) that returns one is refused, as one naming a page that isn't one of the plugin's window
pages: the plugin's failure, said with its name and written in its log."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

import lbd.io

WINDOW_KINDS = ("commands", "file_actions", "actions")


def take(state: Any, result: Any, plugin_id: str, kind: str, name: str) -> Tuple[Any, List[Dict[str, Any]]]:
    """(the call's value without its OpenWindow answers, the windows to open: {page, key, title}).
    Raises PluginRefused when the kind may not open windows or a page isn't one of the plugin's
    window pages; nothing is opened then."""
    from lbd.plugins.api import OpenWindow

    value = getattr(result, "value", None)
    items = [value] if isinstance(value, OpenWindow) else \
        [v for v in value if isinstance(v, OpenWindow)] if isinstance(value, list) else []
    if not items:
        return value, []
    found = state.plugins.get(plugin_id)
    try:
        title = found.manifest.contribution(kind, name).title or name
    except (KeyError, AttributeError):
        title = name
    from lbd.plugins.calling import who

    from .plugin_results import _log
    from .plugin_state import PluginRefused

    def refuse(text: str) -> None:
        _log(state, found, getattr(result, "call_id", None), "Warning", text)
        raise PluginRefused(text, cause=lbd.io.A_PLUGIN)

    me = who(found.name, found.version, title)
    if kind not in WINDOW_KINDS:
        refuse(f"{me} asked to open a window; only commands, file actions and actions can, so none was opened. "
               f"Tell the plugin's author.")
    pages = {p.name for p in (found.manifest.contributions.pages or []) if p.opens == "window"}
    for w in items:
        if w.page not in pages:
            have = ", ".join(sorted(pages)) or "none"
            refuse(f"{me} asked to open the window '{w.page}', which isn't one of its window pages "
                   f"(opens = \"window\": {have}), so none was opened. Tell the plugin's author.")
    rest = None if not isinstance(value, list) else [v for v in value if not isinstance(v, OpenWindow)]
    return (rest or None), [{"page": w.page, "key": w.key, "title": w.title} for w in items]
