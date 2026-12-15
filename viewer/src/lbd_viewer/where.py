"""Where LBD Viewer keeps its settings on this computer, found with the standard library and
platformdirs only, for the first moments of a start (plan 41, A2): LBD's own window opens before the
viewer's modules (matplotlib, h5py, the server) are loaded, so it needs the "open in" setting and the
window's place without them.

The same rules as `lbd.plot.presets.config_dir` and `catalog.catalog_dir` (a test keeps them equal).
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional

import platformdirs


def config_dir() -> Path:
    """The settings folder: `$LBD_CONFIG_DIR`, else `%APPDATA%\\lbd` / `~/.config/lbd`."""
    env = os.environ.get("LBD_CONFIG_DIR")
    if env:
        return Path(env)
    return Path(platformdirs.user_config_dir("lbd", appauthor=False, roaming=True))


def local_dir(settings_dir: Optional[Path] = None) -> Path:
    """This computer's own folder (the database, `this-computer.json`, the window's place): LBD's
    local data folder, or next to the settings when they were moved on purpose (LBD_CONFIG_DIR)."""
    settings = Path(settings_dir) if settings_dir is not None else config_dir()
    if settings != Path(platformdirs.user_config_dir("lbd", appauthor=False, roaming=True)):
        return settings
    return Path(platformdirs.user_data_dir("lbd", appauthor=False, roaming=False))


def open_in(ways, default: str) -> str:
    """How pages open on this computer (`this-computer.json`'s "open_in", one of `ways`), or
    `default`. A file that can't be read or a value that isn't one of them raises ValueError, in
    words (Config.open_in says the same)."""
    path = local_dir() / "this-computer.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return default
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise ValueError(f"{path} is not valid JSON ({e}); fix or delete the file") from None
    way = data.get("open_in", default) if isinstance(data, dict) else default
    if way not in ways:
        raise ValueError(f"{path}: 'open_in' must be one of {', '.join(ways)}, not {way!r}")
    return way
