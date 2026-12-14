"""Where an open folder is kept (plan 39 step 7), what LBD can tell by itself, and what follows from it.

The user says it when a folder is added, and can change it: `local` (only on this computer), `synced` (a sync tool keeps copies on other
computers, the files are on this disk too), `online` (files are in the cloud and downloaded when opened). Folders added before have
none: they work as they did.

- `online`: LBD doesn't open files there by itself (their details, previews of every file): the list has names, sizes and dates.
- `synced`: before many files change at once, the page says how much the sync tool will send again.

LBD never guesses from a folder's name. `look` asks the system: Windows names the program of a folder it syncs through its cloud
interface (Synology Drive, OneDrive …), macOS keeps such folders in one place. No answer means "not known": Syncthing, rsync and
others aren't seen there."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, Dict, Optional

KINDS = ("local", "synced", "online")


def look(path: Any) -> Dict[str, Any]:
    """{"network": it is on a network drive, "sync": the name of the program that syncs it, or None}."""
    from .library_watch import on_network_drive

    return {"network": on_network_drive(str(path)), "sync": sync_program(path)}


def sync_program(path: Any) -> Optional[str]:
    try:
        if sys.platform == "win32":
            return _windows(str(path))
        if sys.platform == "darwin":
            cloud = Path.home() / "Library" / "CloudStorage"
            inside = Path(os.path.realpath(path))
            return inside.relative_to(cloud).parts[0].split("-", 1)[0] if cloud in inside.parents else None
    except Exception:                        # noqa: BLE001 - only a help for the answer: not known
        pass
    return None


def _windows(path: str) -> Optional[str]:
    """The provider of the sync root a folder is in (CfGetSyncRootInfoByPath; only asks, writes nothing)."""
    import ctypes
    from ctypes import wintypes

    provider_info, size = 2, 8192            # CF_SYNC_ROOT_PROVIDER_INFO: status, name[256], version[256]
    buffer, got = ctypes.create_string_buffer(size), wintypes.DWORD()
    if ctypes.WinDLL("cldapi").CfGetSyncRootInfoByPath(ctypes.c_wchar_p(path), provider_info, buffer, size, ctypes.byref(got)):
        return None
    return buffer.raw[4:4 + 512].decode("utf-16-le", "ignore").split("\0")[0].strip() or None
