"""Small helpers the oracles share: comparing figures and pictures, a file's "data twin", the
texts that must never reach a user, and how a known finding marks a case.

Kept in one place so each oracle reads as the rule it guards, not as plumbing.
"""

from __future__ import annotations

import io
import re
import shutil
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional

import numpy as np
import pytest

import lbd
from lbd import _durable

# What Explore's first view takes from a file's saved view (viewer/src/lbd_viewer/explore.py
# FIRST_VIEW_KEYS, F-615). The Library preview follows Explore (the user's decision on F-1001 /
# F-1300, 2026-11-25), so it may take these and nothing else.
FIRST_VIEW_KEYS = ("values", "kind", "complex", "x", "y", "series", "index", "all", "color", "axes.xscale",
                   "axes.yscale")


def first_view(saved: Mapping[str, Any]) -> Dict[str, Any]:
    """Of a saved view, what Explore's first view may take: FIRST_VIEW_KEYS, by the view's paths
    (`axes.xscale` is the `xscale` of `axes`), as a page sends it (without the view's version)."""
    from lbd.plot import view as views

    return views.without(saved, lambda p: p not in FIRST_VIEW_KEYS)


# ---- known findings ------------------------------------------------------------------------------

def known(finding: str) -> pytest.MarkDecorator:
    """A case that fails today because of a check-2 finding plan 26 fixes ("F-1001"), or because
    of a problem these oracles found that isn't filed yet ("new, not yet filed"). Strict: the
    moment the fix lands, the case passes, the run fails, and the mark is removed then."""
    return pytest.mark.xfail(strict=True, reason=finding if finding.startswith("new") else f"{finding}, plan 26")


def cases(ids: Iterable[str], failing: Mapping[str, str]) -> List[Any]:
    """`ids` as pytest parameters; those in `failing` ({id: "F-xxxx"}) marked as known failures."""
    ids = list(ids)
    unknown = sorted(set(failing) - set(ids))
    assert not unknown, f"known failures for files this oracle doesn't run: {unknown}"
    return [pytest.param(i, id=i, marks=known(failing[i])) if i in failing else pytest.param(i, id=i) for i in ids]


# ---- figures and pictures ------------------------------------------------------------------------

_SVG_VOLATILE = [
    (re.compile(rb"\r\n"), b"\n"),
    (re.compile(rb"<metadata>.*?</metadata>", re.S), b""),                # when and by what it was drawn
    (re.compile(rb"<title>.*?</title>|<title\s*/>", re.S), b""),          # the export names the file's title
    (re.compile(rb'id="[^"]*"'), b""),                                    # matplotlib's random ids …
    (re.compile(rb"url\(#[^)]*\)"), b"url()"),                            # … and the references to them
    (re.compile(rb'(xlink:)?href="#[^"]*"'), b""),
]
_SVG_IMAGE = re.compile(rb"<image[^>]*/>", re.S)


def svg_norm(svg: bytes | str, images: bool = True) -> bytes:
    """An SVG with what differs between two drawings of one figure taken out (ids, dates, title).
    `images=False` also takes out the raster pictures (a map's cells): the Figure page places them
    on whole screen pixels, an export doesn't, so only the rest of the two can be compared."""
    data = svg.encode("utf-8") if isinstance(svg, str) else svg
    for pattern, repl in _SVG_VOLATILE:
        data = pattern.sub(repl, data)
    return data if images else _SVG_IMAGE.sub(b"", data)


def first_difference(a: bytes, b: bytes, context: int = 120) -> str:
    """Where two byte strings first differ, readable (for a failure message)."""
    n = next((k for k, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    return (f"at byte {n} of {len(a)} / {len(b)}:\n  {a[max(0, n - 40):n + context]!r}\n"
            f"  {b[max(0, n - 40):n + context]!r}")


def pixels(picture: bytes) -> np.ndarray:
    """A PNG or WebP as an RGB array."""
    from PIL import Image

    return np.asarray(Image.open(io.BytesIO(picture)).convert("RGB")).astype(int)


def same_picture(a: bytes, b: bytes) -> Optional[str]:
    """None if two pictures are the same pixels; else what differs."""
    pa, pb = pixels(a), pixels(b)
    if pa.shape != pb.shape:
        return f"sizes {pa.shape[:2]} and {pb.shape[:2]}"
    diff = np.abs(pa - pb).max(axis=2)
    if diff.max() == 0:
        return None
    return f"{(diff > 0).mean():.2%} of the pixels differ (by up to {diff.max()})"


def loud_share(picture: bytes) -> Dict[str, float]:
    """The share of pure red and magenta pixels: the loud fixtures' band and curve looks."""
    p = pixels(picture)
    r, g, b = p[..., 0], p[..., 1], p[..., 2]
    return {"red": float(((r > 200) & (g < 60) & (b < 60)).mean()),
            "magenta": float(((r > 200) & (g < 60) & (b > 200)).mean())}


def as_a_script():
    """Hold while drawing as a user's script does. A script runs in a process of its own; here
    the session's viewer runs in this process and draws (Library previews, in threads) under
    matplotlib's global rcParams, guarded by `RENDER_LOCK`, so the script side takes it too.
    Without it a picture drawn meanwhile changes the script's settings mid-save."""
    from lbd.plot import render

    return render.RENDER_LOCK


def lp_output(path: Path, fmt: str) -> bytes:
    """What a user's script gets: `lp.plot(path)` saved with `lp.save` (the file's saved view
    and style), as bytes."""
    import lbd.plot as lp
    import matplotlib.pyplot as plt

    with as_a_script():
        fig = lp.plot(str(path))
        out = path.parent / f"_lp_{path.stem}.{fmt}"
        try:
            lp.save(fig, out)
            return out.read_bytes()
        finally:
            plt.close(fig)
            out.unlink(missing_ok=True)


# ---- files -----------------------------------------------------------------------------------------

def copy_to(src: Path, folder: Path, name: Optional[str] = None) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    dst = folder / (name or src.name)
    shutil.copy2(src, dst)
    return dst


def data_twin(src: Path, folder: Path) -> Path:
    """The same file with its saved view cut to Explore's first-view keys and no style at all:
    what a route that may only use the data choices must draw the same as the file itself (C6.1,
    the check's "data twin")."""
    dst = copy_to(src, folder, f"twin-{src.name}")
    saved = lbd.info(dst).plot or {}
    first = first_view(saved)
    in_process(lambda: lbd.set_plot(dst, spec=first or None, style=None, style_name=None, style_base=None))
    return dst


def in_process(change, wait: float = 10.0):
    """Do `change` to a file in a scratch folder. The viewer runs in this process: its Library may
    be reading a copy just made there (it saw it appear), and HDF5 refuses a change in the same
    process meanwhile ("being read or changed elsewhere in this program"; on Linux and macOS also
    as "open in another program": the file's lock doesn't say whose it is), so wait for that read."""
    deadline = time.monotonic() + wait
    while True:
        try:
            return change()
        except lbd.LBDFileError as e:
            held = "elsewhere in this program" in str(e) or isinstance(e, _durable.FileHeld)
            if not held or time.monotonic() > deadline:
                raise
            time.sleep(0.1)


def saved_view(path: Path) -> Dict[str, Any]:
    return dict(lbd.info(path).plot or {})


def plot_group(path: Path) -> Dict[str, Any]:
    """Every attribute of the file's `/plot` group, JSON read as JSON (C12.3 compares these)."""
    import json

    import h5py

    # as the viewer opens a finished file (default locking): its Library may be reading this one in
    # this process right now, and HDF5 refuses a second open with other locking flags (macOS CI)
    with h5py.File(path, "r") as f:
        if "plot" not in f:
            return {}
        out = {}
        for k, v in f["plot"].attrs.items():
            v = v.decode() if isinstance(v, bytes) else v
            try:
                out[k] = json.loads(v) if isinstance(v, str) and v[:1] in "{[" else v
            except ValueError:
                out[k] = v
        return out


def flat(obj: Any, at: str = "") -> Dict[str, Any]:
    """A nested dict as {"a.b.c": leaf}: compare two of them key by key."""
    if isinstance(obj, dict) and obj:
        out: Dict[str, Any] = {}
        for k, v in obj.items():
            out.update(flat(v, f"{at}.{k}" if at else str(k)))
        return out
    return {at: obj}


# ---- what must never reach a user ----------------------------------------------------------------

# Text from inside the code: an exception's class or Python's own wording, a traceback, h5py's
# messages, the server's "This is a bug". A user can't act on any of it (rule 5: errors say what
# happened and what to do). F-1001 showed "Cannot access local variable 'name' …" as a preview's
# reason; F-1307 a 500 with "AttributeError: 'ScatterModel' object has no attribute 'lines'".
PROGRAMMER_TEXT = re.compile(
    r"Traceback \(most recent call last\)|\b(AttributeError|KeyError|TypeError|IndexError|NameError|"
    r"UnboundLocalError|ZeroDivisionError|AssertionError|RecursionError)\b|"
    r"Cannot access local variable|object has no attribute|is not subscriptable|NoneType|"
    r"Unable to synchronously|errno = \d|This is a bug|is not a function|undefined is not")


def programmer_text(texts: Iterable[Any]) -> List[str]:
    """The texts among `texts` that hold programmer's words."""
    return [str(t) for t in texts if t is not None and PROGRAMMER_TEXT.search(str(t))]


def wait_for(condition, timeout: float = 30.0, every: float = 0.05):
    """Poll `condition()` until it returns something true, or `timeout`: then its last answer."""
    end = time.monotonic() + timeout
    while True:
        value = condition()
        if value or time.monotonic() > end:
            return value
        time.sleep(every)
