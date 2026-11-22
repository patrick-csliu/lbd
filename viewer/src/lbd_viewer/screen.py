"""The screen's physical size as the operating system reports it (plan 22, 22.11).

A first guess for calibrating "100% (print size)" (⚙ Settings → Display): the page offers it as
the starting value and the user checks it against a card or a ruler, because TVs, projectors and
some monitors report wrong sizes. It is never used without that check.

`screen_size()` answers `{"width_mm", "height_mm", "source": "system"}` for the primary monitor,
or None when the system can't say. A failing query is logged and answers None; it never raises.

- Windows: `GetDeviceCaps(HORZSIZE / VERTSIZE)` of the screen (ctypes);
- macOS: `CGDisplayScreenSize(CGMainDisplayID())` (CoreGraphics, ctypes);
- Linux and others: `xrandr --query`, the primary output's (else the first connected one's) size.
"""

import ctypes
import ctypes.util
import logging
import re
import subprocess
import sys
from typing import Callable, Dict, Optional, Tuple

log = logging.getLogger(__name__)

# A size outside these limits is a placeholder some systems report (0 × 0, 1 × 1, 160 × 90 for
# "unknown" EDIDs ...), not a screen: no first guess then.
MIN_MM = 50.0
MAX_MM = 5000.0

# `xrandr --query`: "HDMI-1 connected primary 2560x1440+0+0 (normal left ...) 597mm x 336mm"
_XRANDR_LINE = re.compile(r"^(\S+) connected(?P<primary> primary)?.*?(?P<w>\d+)mm x (?P<h>\d+)mm\s*$")


def _windows() -> Optional[Tuple[float, float]]:
    HORZSIZE, VERTSIZE = 4, 6
    user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32   # type: ignore[attr-defined]
    user32.GetDC.restype = ctypes.c_void_p
    user32.ReleaseDC.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    gdi32.GetDeviceCaps.argtypes = [ctypes.c_void_p, ctypes.c_int]
    dc = user32.GetDC(None)
    if not dc:
        raise OSError("GetDC returned no device context")
    try:
        return float(gdi32.GetDeviceCaps(dc, HORZSIZE)), float(gdi32.GetDeviceCaps(dc, VERTSIZE))
    finally:
        user32.ReleaseDC(None, dc)


class _CGSize(ctypes.Structure):
    _fields_ = [("width", ctypes.c_double), ("height", ctypes.c_double)]


def _macos() -> Optional[Tuple[float, float]]:
    path = ctypes.util.find_library("CoreGraphics") or ctypes.util.find_library("ApplicationServices")
    if not path:
        raise OSError("CoreGraphics wasn't found")
    cg = ctypes.CDLL(path)
    cg.CGMainDisplayID.restype = ctypes.c_uint32
    cg.CGDisplayScreenSize.argtypes = [ctypes.c_uint32]
    cg.CGDisplayScreenSize.restype = _CGSize
    size = cg.CGDisplayScreenSize(cg.CGMainDisplayID())
    return float(size.width), float(size.height)


def parse_xrandr(text: str) -> Optional[Tuple[float, float]]:
    """The primary output's size in mm from `xrandr --query` (else the first connected output's
    with a size); None when no line has one."""
    first = None
    for line in text.splitlines():
        m = _XRANDR_LINE.match(line.strip())
        if not m:
            continue
        size = (float(m["w"]), float(m["h"]))
        if m["primary"]:
            return size
        first = first or size
    return first


def _linux() -> Optional[Tuple[float, float]]:
    done = subprocess.run(["xrandr", "--query"], capture_output=True, text=True, timeout=3)
    if done.returncode != 0:
        raise OSError(f"xrandr failed: {done.stderr.strip() or done.returncode}")
    return parse_xrandr(done.stdout)


def _query() -> Callable[[], Optional[Tuple[float, float]]]:
    if sys.platform == "win32":
        return _windows
    if sys.platform == "darwin":
        return _macos
    return _linux


def screen_size() -> Optional[Dict[str, object]]:
    """{"width_mm", "height_mm", "source": "system"} of the primary monitor, or None (logged)."""
    try:
        size = _query()()
    except Exception as e:                       # any failure of the system query: no first guess
        log.warning("The screen's physical size couldn't be asked from the system: %s", e)
        return None
    if size is None:
        log.info("The system doesn't say the screen's physical size.")
        return None
    w, h = size
    if not (MIN_MM <= w <= MAX_MM and MIN_MM <= h <= MAX_MM):
        log.info("The system says the screen is %g × %g mm, which can't be a screen's size: not offered.", w, h)
        return None
    return {"width_mm": w, "height_mm": h, "source": "system"}
