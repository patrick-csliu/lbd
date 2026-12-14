"""LBD's settings and presets in one file, to take them to another computer (plan 39 step 8).

What belongs to one computer isn't in it: the folders and where they are kept, the memory limits, the screens' size, the answer
about checking for new versions, plugins and their settings. Taking a file says first what would change (`compare`); a preset of a
name that is another one here is kept beside it as "name 2", never put in its place.
"""

from __future__ import annotations

import json
import time
from typing import Any, Dict, List

from .config import DISPLAY_DEFAULTS, LIBRARY_DEFAULTS, SETTINGS_SECTIONS, Config, ConfigError

FORMAT = 1
SUFFIX = ".lbd-settings.json"
ONLY_HERE = ("memory.", "display.screens", "library.notice_seen")
KEYS: List[str] = [k for k in dict.fromkeys([*(k for keys in SETTINGS_SECTIONS.values() for k in keys), *(f"library.{k}" for k in LIBRARY_DEFAULTS),
                                             *(f"display.{k}" for k in DISPLAY_DEFAULTS)]) if not k.startswith(ONLY_HERE)]


def _value(settings: Dict[str, Any], key: str) -> Any:
    group, _, name = key.rpartition(".")
    return (settings[group] if group else settings)[name]


def preset_content(cfg: Config, name: str) -> Dict[str, Any]:
    """A preset as its own file holds it (Styles → Export): complete, with what a newer LBD wrote into it."""
    from lbd.plot.style import deep_merge

    from .server import collect_warnings

    with collect_warnings():                     # told when the preset is opened; the file carries them
        s = cfg.resolve(preset=name)
    s.name = name
    return deep_merge(s.model_dump(), cfg.store.kept(name))


def own_presets(cfg: Config) -> List[str]:
    return [n for n in cfg.style_names() if not cfg.is_builtin(n) or cfg.is_customized(n)]


def write(cfg: Config, version: str) -> Dict[str, Any]:
    s = cfg.settings()
    return {"lbd_settings": FORMAT, "lbd": version, "written": time.strftime("%Y-%m-%d %H:%M"), "settings": {k: _value(s, k) for k in KEYS},
            "default_preset": s["default_style"], "presets": {n: preset_content(cfg, n) for n in own_presets(cfg)}}


def read(text: str) -> Dict[str, Any]:
    """The file's content, or ConfigError saying what is wrong with it."""
    try:
        given = json.loads(text)
    except ValueError:
        given = None
    if not isinstance(given, dict) or "lbd_settings" not in given:
        raise ConfigError("this isn't a file with LBD's settings: those are written by Settings → General → Save to a file…")
    if not isinstance(given["lbd_settings"], int) or given["lbd_settings"] > FORMAT:
        raise ConfigError("this file was written by a newer LBD, which this one can't read; update LBD here first")
    if not isinstance(given.get("settings", {}), dict) or not isinstance(given.get("presets", {}), dict):
        raise ConfigError("this file with LBD's settings is damaged: write it again on the other computer")
    return given


def _free(name: str, taken: List[str]) -> str:
    k = 2
    while f"{name[:60]} {k}" in taken:           # (a preset's name has no brackets, and 64 characters)
        k += 1
    return f"{name[:60]} {k}"


def _same(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    def plain(d: Dict[str, Any]) -> Any:
        return json.loads(json.dumps({k: v for k, v in d.items() if k != "name"}))
    return bool(plain(a) == plain(b))


def compare(cfg: Config, given: Dict[str, Any]) -> Dict[str, Any]:
    """What taking this file would change: {"settings": [{key, now, new}], "presets": [{name, as}], "same": presets that are the
    same here, "refused": [text], "default_preset": the preset for new figures, when it changes}."""
    s = cfg.settings()
    settings, refused = [], []
    for key in KEYS:
        if key not in given.get("settings", {}) or given["settings"][key] == _value(s, key):
            continue
        new = given["settings"][key]
        try:
            cfg.take_settings({key: new}, write=False)
            settings.append({"key": key, "now": _value(s, key), "new": new})
        except ConfigError as e:
            refused.append(str(e))
    here, presets, same = cfg.style_names(), [], 0
    for name, content in given.get("presets", {}).items():
        if not isinstance(content, dict):
            refused.append(f"the preset '{name}' is damaged in this file")
        elif name not in here:
            presets.append({"name": name, "as": name})
        elif _same(preset_content(cfg, name), content):
            same += 1
        else:
            kept = next((n for n in here if n.startswith(f"{name[:60]} ") and _same(preset_content(cfg, n), content)), None)
            if kept is not None:                 # taken before
                same += 1
            else:
                presets.append({"name": name, "as": _free(name, here)})
    default = given.get("default_preset")
    known = default in here or any(p["name"] == default for p in presets)
    return {"settings": settings, "presets": presets, "same": same, "refused": refused,
            "default_preset": default if known and default != s["default_style"] else None}


def take(cfg: Config, given: Dict[str, Any], settings: bool, presets: bool) -> Dict[str, Any]:
    """Take them; the answer is `compare`'s, of what was taken."""
    what = compare(cfg, given)
    if not presets:
        what["presets"] = []
    for p in list(what["presets"]):
        try:
            cfg.store.import_file(p["as"], given["presets"][p["name"]], overwrite=False)
        except (ConfigError, ValueError) as e:   # an older LBD's, say: the others are taken
            what["refused"].append(f"the preset '{p['name']}': {e}")
            what["presets"].remove(p)
    if settings:
        cfg.take_settings({x["key"]: x["new"] for x in what["settings"]})
        default = next((p["as"] for p in what["presets"] if p["name"] == what["default_preset"]), what["default_preset"])
        if default in cfg.style_names():
            cfg.set_default_style(default)
    else:
        what["settings"], what["default_preset"] = [], None
    return what
