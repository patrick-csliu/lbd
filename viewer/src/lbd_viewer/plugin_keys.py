"""Keys the user gives to plugins' functions (plan 35 §1, "Keys for plugins").

A plugin only says which of its functions may have a key (`shortcut = true` on an `actions` or
`file_actions` entry); the user gives the key, in ☰ → Keyboard shortcuts… (KeyboardShortcuts.tsx).
The keys are the user's settings (`plugins.keys` in settings.json, config.py), by plugin id and
function ("file_actions/<name>"), never the plugin's.

- A plugin that is off or removed keeps its keys: they do nothing until it is on again.
- A function that no longer allows a key (an update took `shortcut` away, or the function is
  gone) loses its key, said once: a warning in Output, and in the answer's `dropped` for the page
  that asked. A plugin whose manifest can't be read now loses nothing. The keys are judged once
  per revision of the plugins (the viewer's start, a plugin added, updated, removed, turned on or
  off), never on another reading of a plugin's folder between them (one half updated by another
  program must not cost the user a key).
- Each key once: the page refuses a key LBD uses on the function's pages before it asks (it knows
  LBD's keys); the server refuses one another function already has.

Every page hears of a change through the long poll's "plugin_keys_changed".
"""

from __future__ import annotations

import threading
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from . import config as config_mod
from . import log

_LOCK = threading.Lock()


def _manifests(state: Any, with_revision: bool = False) -> Any:
    """{plugin id: {"name", "manifest"}} of the plugins found whose manifest was read; None when
    plugins are turned off in this viewer (then nothing is judged, nothing dropped).
    `with_revision`: (that, the plugins' revision)."""
    plugins = getattr(state, "plugins", None)
    if plugins is None or not plugins.enabled:
        return (None, None) if with_revision else None
    listing = plugins.listing()
    found = {p["id"]: p for p in listing["plugins"] if p["manifest"] is not None}
    return (found, listing["revision"]) if with_revision else found


def _part(manifest: Dict[str, Any], function: str) -> Optional[Dict[str, Any]]:
    kind, _, name = function.partition("/")
    for part in (manifest.get("contributions") or {}).get(kind) or []:
        if part.get("name") == name:
            return part
    return None


def _title(found: Dict[str, Any], function: str) -> str:
    part = _part(found["manifest"], function)
    return (part or {}).get("title") or function.partition("/")[2]


def _owner(state: Any, key: Dict[str, str]) -> str:
    """The function that has a key, in words: “Fit this file…” of LBD Demo."""
    found = (_manifests(state) or {}).get(key["plugin"])
    if found is None:
        return f"{key['function'].partition('/')[2]} of {key['plugin']}"
    return f"“{_title(found, key['function'])}” of {found['name']}"


def answer(state: Any) -> Dict[str, Any]:
    """GET /api/plugin-keys: {"keys": [{"plugin", "function", "key"}], "dropped": [{..., "text"}]}.
    Keys of functions that no longer allow one are dropped here, and said: the first time the
    keys are asked after the plugins changed (a new revision), never again before."""
    cfg = state.config
    found, revision = _manifests(state, with_revision=True)
    dropped: List[Dict[str, str]] = []
    with _LOCK:
        keys = cfg.plugin_keys()
        judge = found is not None and getattr(state, "_plugin_keys_judged", None) != revision
        if judge:
            state._plugin_keys_judged = revision
            kept = []
            for k in keys:
                plugin = found.get(k["plugin"])
                part = _part(plugin["manifest"], k["function"]) if plugin is not None else None
                if plugin is None or (part is not None and part.get("shortcut") is True):
                    kept.append(k)          # removed (kept for when it comes back), or still allowed
                    continue
                what = f"“{part.get('title') or k['function']}”" if part else f"Its function {k['function'].partition('/')[2]}"
                text = (f"{plugin['name']}: {what} no longer allows a key (after an update), so its key {k['key']} "
                        "was removed. Give it another in ☰ → Keyboard shortcuts… if it allows one again.")
                dropped.append({**k, "text": text})
            if dropped:
                cfg.set_plugin_keys(kept)
                keys = kept
    for d in dropped:
        log.write("Warning", d["text"])
    if dropped:
        state.pages.broadcast("plugin_keys_changed")
    return {"keys": keys, "dropped": dropped}


def set_key(state: Any, plugin: Any, function: Any, key: Any) -> Dict[str, Any]:
    """Give a function a key (`key` null: take its key away). Refused (400/404/409) with what to do."""
    if not isinstance(plugin, str) or not config_mod.PLUGIN_ID.match(plugin):
        raise HTTPException(400, f"{plugin!r} is no plugin id")
    if not isinstance(function, str) or not config_mod.PLUGIN_FUNCTION.match(function):
        raise HTTPException(400, f"{function!r} is no function that can have a key (\"actions/<name>\" or "
                                 "\"file_actions/<name>\")")
    if key is not None and not config_mod.plugin_key_ok(key):
        raise HTTPException(400, f"{key!r} isn't a key with Ctrl, Alt or ⌘ (as \"Ctrl+Shift+K\"): typing in a "
                                 "field must never run a plugin")
    cfg = state.config
    with _LOCK:
        keys = [k for k in cfg.plugin_keys() if (k["plugin"], k["function"]) != (plugin, function)]
        if key is not None:
            found = (_manifests(state) or {}).get(plugin)
            if found is None:
                raise HTTPException(404, f"no plugin {plugin} is found now: a key is given to a plugin that is there")
            part = _part(found["manifest"], function)
            if part is None or part.get("shortcut") is not True:
                raise HTTPException(409, f"{found['name']}'s {function.partition('/')[2]} doesn't allow a key "
                                         "(its manifest has no shortcut = true for it)")
            other = next((k for k in keys if k["key"] == key), None)
            if other is not None:
                raise HTTPException(409, f"{key} is already the key of {_owner(state, other)}: remove it there first, "
                                         "or choose another key")
            keys.append({"plugin": plugin, "function": function, "key": key})
        try:
            cfg.set_plugin_keys(keys)
        except config_mod.ConfigError as e:
            raise HTTPException(400, str(e))
    state.pages.broadcast("plugin_keys_changed")
    return {"keys": cfg.plugin_keys(), "dropped": []}

