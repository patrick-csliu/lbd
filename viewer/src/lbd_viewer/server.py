"""HTTP API of the viewer, plus the static web UI.

Security model: the server binds to 127.0.0.1 only, every /api request must carry the
per-session token (X-LBD-Token), and the Host header must be the local address (blocks DNS
rebinding). Files are only served from configured root folders or from files the user
explicitly opened (double-click / command line). The documentation under /docs/ holds no user
data, so it needs no token.
"""

from __future__ import annotations

import asyncio
import contextlib
import contextvars
import dataclasses
import functools
import getpass
import itertools
import json
import logging
import math
import os
import re
import secrets
import subprocess
import sys
import threading
import time
import urllib.parse
import warnings
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Dict, Iterator, List, Literal, Optional, Set, Tuple

import matplotlib

matplotlib.use("Agg")  # a server: never open windows

import h5py
import numpy as np  # noqa: E402
from fastapi import Body, FastAPI, HTTPException, Query, Request  # noqa: E402
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from starlette.concurrency import run_in_threadpool  # noqa: E402
from pydantic import BaseModel, ConfigDict, Field, model_validator  # noqa: E402

import lbd  # noqa: E402
from lbd.plot import render as rnd  # noqa: E402
from lbd.plot.api import saved_differences, saved_style  # noqa: E402
from lbd.plot.style import STYLE_SUFFIX, Style, from_dict as style_from_dict, read_style_file  # noqa: E402
from lbd.plot.style import STYLE_VERSION, OlderStyleError, StyleWarning, is_older as is_older_style  # noqa: E402
from lbd.plot.style import older_style_text  # noqa: E402
from lbd.plot.style import _only_unknown, _strip_unknown  # noqa: E402
from lbd.plot import samples  # noqa: E402
from lbd.plot import whole as whole_file  # noqa: E402
from lbd.plot.units import AUTO_UNITS, prefix_scale  # noqa: E402

from . import VERSION, VERSION_SHOWN  # noqa: E402
from . import files, folders, images, log, opening, scan, sdk, settings_file  # noqa: E402
from .library_watch import is_inside  # noqa: E402
from .catalog import Catalog, catalog_dir, fitting, structure  # noqa: E402
from .kept import Kept  # noqa: E402
from . import labels, library_labels  # noqa: E402
from . import search as search_syntax  # noqa: E402  (the Library's search text; `search` is an endpoint here)
from .label_writer import LabelWriter  # noqa: E402
from .library import ARRAY_SUMMARY, IndexBusy, LibraryIndex, writing_status  # noqa: E402
from .previews import PreviewCache, PreviewError, Previewer, needs_plugins  # noqa: E402
from . import jobs, live, memory, reading, screen, summaries, versions, workers  # noqa: E402
from . import plugin_draw  # noqa: E402  (plan 30, 3c: figures with plugins' drawing parts)
from . import plugin_values  # noqa: E402  (plan 35 §9: values plugins keep in a file or made in Explore)
from . import plugin_host  # noqa: E402  (plan 30, 1b: plugin failures, the crash question)
from . import plugin_theme  # noqa: E402  (plan 30, 3c: a plugin's colour theme)
from . import plugin_keys  # noqa: E402  (plan 35 §1: keys the user gives to plugins' functions)
from . import plugin_state  # noqa: E402  (plan 30: the plugins, off until turned on)
from . import plugin_jobs  # noqa: E402  (plan 30d: a plugin's long call in Jobs)
from . import plugin_counts  # noqa: E402  (plan 35 §18: the counts in plugins' status items)
from . import plugin_outputs  # noqa: E402  (plan 30e, 3e: what a plugin's long work makes, written by LBD)
from . import plugin_automation  # noqa: E402  (plan 30e, 3e: background automation)
from . import plugin_library  # noqa: E402  (plan 30e, 3d: the Library's columns from plugins)
from . import plugin_results  # noqa: E402  (plan 30e, 3d: results kept in a file, metadata proposals)
from . import plugin_files  # noqa: E402  (plan 30e, 3b: converters and readers)
from . import plugin_windows  # noqa: E402  (plan 35 §8: a call's "open window" answer)
from .updates import CheckError, Updates  # noqa: E402
from . import export as csv_export  # noqa: E402
from . import kinds as explore_kinds  # noqa: E402
from .explore import FIRST_VIEW_KEYS, KINDS as EXPLORE_KINDS,AskFirst, ExploreClosed, explore_style, ExploreError, ExploreSession, Sessions, older_view, within_axes  # noqa: E402
from .pages import PageError, Pages, UnknownPage  # noqa: E402
from .config import (POINT_SIZES, Config, ConfigError, Style, StyleError, _same_path, from_dict,  # noqa: E402
                     previews_mode, section_defaults)

CREATOR = f"LBD Viewer {VERSION_SHOWN} (matplotlib {matplotlib.__version__})"

STATIC_DIR = Path(__file__).resolve().parent / "static"
META_ARRAY_PREVIEW = 50


NO_DOCS_HTML = (
    "<!doctype html><meta charset='utf-8'><title>LBD documentation</title>"
    "<body style='font-family:sans-serif;max-width:40em;margin:3em auto'>"
    "<h1>Documentation not built</h1>"
    "<p>This copy of LBD Viewer runs from source and the documentation site hasn't been built. "
    "In the repository, run:</p>"
    "<pre>uv sync --all-packages --group docs\nuv run mkdocs build</pre>"
    "<p>then reload this page. The installed app always includes the documentation.</p>"
)


def docs_dir() -> Optional[Path]:
    """The built documentation site: $LBD_DOCS_DIR, the installed app's docs (sdk.app_folders),
    the docs inside the release wheel (scripts/build_wheels.py), or <repo>/site."""
    candidates = []
    env = os.environ.get("LBD_DOCS_DIR")
    if env:
        candidates.append(Path(env))
    candidates += sdk.app_folders("docs")
    candidates.append(sdk.PACKAGE_DIR / "docs")
    candidates.append(sdk.REPO_ROOT / "site")
    for c in candidates:
        if (c / "index.html").is_file():
            return c
    return None


class _DocsApp:
    """Serves docs_dir() as static files, looked up per request (docs built later still show)."""

    def __init__(self):
        self._dir: Optional[Path] = None
        self._static: Optional[StaticFiles] = None

    async def __call__(self, scope, receive, send):
        d = docs_dir()
        if d is None:
            await HTMLResponse(NO_DOCS_HTML, status_code=404)(scope, receive, send)
            return
        if d != self._dir:
            self._dir, self._static = d, StaticFiles(directory=d, html=True)
        await self._static(scope, receive, send)


# A path or name with a NUL character (F-401): no file system has one, and Python refuses it with
# a ValueError deep inside. Refused up front, saying so.
NUL_TEXT = ("a NUL character (code 0) isn't allowed in a path or name: no file can have it; check where the text "
            "came from")


def _has_nul(x: Any) -> bool:
    if isinstance(x, str):
        return "\x00" in x
    if isinstance(x, dict):
        return any(_has_nul(k) or _has_nul(v) for k, v in x.items())
    if isinstance(x, (list, tuple)):
        return any(_has_nul(v) for v in x)
    return False


class AppState:
    def __init__(self, config: Config, token: Optional[str] = None, port: int = 0,
                 check_host: bool = True, pages: Optional[Pages] = None):
        self.config = config
        self.pages = pages or Pages()       # the browser tabs showing the viewer (pages.py)
        self.token = token or secrets.token_urlsafe(24)
        # each opening of a plugin's screen: its own key in /plugin-ui/<id>/<key>/… (review 30e #17,
        # review 2 #2) and the proof its document shows (ScreenOpenings)
        self.screen_openings = ScreenOpenings()
        # `--dev` (its token is "dev"): every refused request (4xx) is written to the viewer's log
        # with its URL and answer, so a page that sends one in a loop can be traced (F-614)
        self.log_refused = token == "dev"
        self.port = port
        self.check_host = check_host
        self.opened: Set[str] = set()
        self.chosen: Set[str] = set()     # files the user chose in the system's Save dialog: may be written
        self.explore = Sessions()           # the Explore views' sessions (explore.py)
        self.folder_look = scan.FolderLook()  # plugin pages' Folders hiding empty folders (plan 35 §11)
        # the one list of jobs (jobs.py, plan 30 0d); a change reaches every page by the long poll
        self.jobs = jobs.Jobs(on_change=lambda revision: self.pages.broadcast("jobs_changed", revision=revision))
        self.exports = csv_export.Exports(self.jobs)  # CSV files being written (export.py): jobs
        self.live = live.shared()           # files being measured: state and progress (live.py)
        self._catalog: Optional[Catalog] = None
        self._kept: Optional[Kept] = None
        self._library: Optional[LibraryIndex] = None
        self._label_writer: Optional[LabelWriter] = None
        self._previews: Optional[Previewer] = None
        self.undone: List[str] = []         # what undo_stopped_changes did, for the page to say once
        self.opener: Any = None             # how pages open (opening.Opener, plan 40): set by cli.start
        self.started = time.monotonic()
        self.last_heartbeat: Optional[float] = None
        self.on_stop: Any = None            # stops the server: set by cli.start (POST /api/stop)
        self.updates = Updates(config)      # the check for a new version; automatic only at a real start (cli)
        self._plugins: Optional[plugin_state.Plugins] = None
        self._automations: Optional[plugin_automation.Automations] = None
        self._status_counts: Optional[plugin_counts.StatusCounts] = None

    def undo_stopped_changes(self) -> None:
        """Data files that a program was changing when it was stopped (a kill, a power cut) are put right: the old file again,
        or the new one where the change was complete (lbd._safe_edit, plan 39). The page says which."""
        from lbd import _safe_edit

        self.undone = _safe_edit.undo_all()
        for text in self.undone:
            log.write("Warning", text)
        files.on_undone = self._undone

    def say_once(self, text: str) -> None:
        """A note for the pages to say once (GET /api/state) and for the Output log."""
        log.write("Info", text)
        self.undone.append(text)
        self.pages.broadcast("settings_changed")

    def _undone(self, text: str) -> None:
        """One that is put right later, as the file is changed: said on the pages too (GET /api/state), once."""
        self.undone.append(text)
        self.pages.broadcast("settings_changed")

    @property
    def plugins(self) -> "plugin_state.Plugins":
        """The plugins (plugin_state.py, plan 30), made on first use: nothing is looked for before
        a page asks. cli.py sets --no-plugins and --plugin-dev on it."""
        if self._plugins is None:
            self._plugins = plugin_state.Plugins(
                self.config.dir, data_folders=lambda: self.config.settings()["roots"],
                on_change=self._plugins_changed)
        return self._plugins

    def _plugins_changed(self, revision: int) -> None:
        self.pages.broadcast("plugins_changed", revision=revision)
        if self._status_counts is not None:     # the status items' counting rules may have changed
            self._status_counts.changed()
        if self._library is not None:           # plan 30e (3b): the files a converter takes, looked at again
            self._library.wake()

    @plugins.setter
    def plugins(self, plugins: "plugin_state.Plugins") -> None:
        self._plugins = plugins

    @property
    def automations(self) -> "plugin_automation.Automations":
        """The plugins' background automation (plugin_automation.py, plan 30e): made with the
        plugins' list; it looks at folders only while one is turned on."""
        if self._automations is None:
            self._automations = plugin_automation.Automations(self.config, self.plugins, self.jobs,
                                                                allowed=self.check_allowed)
            self._automations.start()
        return self._automations

    @property
    def status_counts(self) -> "plugin_counts.StatusCounts":
        """The counts in the plugins' status items (plugin_counts.py, plan 35 §18), made on first
        use: counted again after each change of the Library's index; the pages are told."""
        if self._status_counts is None:
            self._status_counts = plugin_counts.StatusCounts(
                lambda: self.library, lambda: plugin_files.plugins_on(self._plugins), lambda: self.plugins.logs,
                self.pages.broadcast)
            self.library.on_change.append(self._status_counts.changed)
            self._status_counts.start()
        return self._status_counts

    @property
    def kept(self) -> Kept:
        """Results that aren't in their file yet, and earlier versions of what LBD replaced (kept.py)."""
        if self._kept is None:
            self._kept = Kept(catalog_dir(self.config.dir))
        return self._kept

    @property
    def catalog(self) -> Catalog:
        """What LBD remembers about files (catalog.py), next to the settings it belongs to."""
        if self._catalog is None:
            self._catalog = Catalog(catalog_dir(self.config.dir))
        return self._catalog

    @property
    def library(self) -> LibraryIndex:
        """The Library's index of the data files under the open folders (library.py), kept up to
        date in the background from the first time it is used."""
        if self._library is None:
            cfg = self.config
            self._library = LibraryIndex(catalog_dir(cfg.dir), lambda: cfg.settings()["roots"],
                                         lambda: cfg.settings()["library"]["read_headers"])
            self._library.online = cfg.online_folders
            self._library.edit_method = lambda: cfg.settings()["library"]["data_file_edits"]
            # plan 30e (3b): the files the converters of the plugins that are on take (none before a
            # page asked for the plugins, and none without plugins: the Library as before)
            self._library.converters = lambda: (plugin_files.converters_on(self._plugins)
                                                if self._plugins is not None else [])
            # labels go into the data files too, a moment after each edit (plan 17)
            self._label_writer = LabelWriter(self._library, self._library.edit_method)
            self._library.after_apply.append(self._label_writer.check)
            self._label_writer.start()
            self._library.start()
        return self._library

    def labels_note(self, path: str) -> Dict[str, Any]:
        """Whether a file's labels are still to be written into it, and why they couldn't be yet."""
        w = self._label_writer
        if w is None:
            return {"labels_pending": False, "labels_problem": None}
        return {"labels_pending": w.pending(path), "labels_problem": w.problems.get(path)}

    # Previews are drawn in worker processes; tests set this False (threads: quicker to start).
    preview_processes = True

    @property
    def previews(self) -> Previewer:
        """The Library's automatic previews (previews.py), drawn in the background from the first
        time they are asked for, as the Library setting says."""
        if self._previews is None:
            cfg, lib = self.config, self.library
            self._previews = Previewer(
                PreviewCache(catalog_dir(cfg.dir)), lib.versions, lambda: lib.generation,
                mode=lambda: previews_mode(cfg.settings()["library"]),
                style=lambda: explore_style().model_dump(),   # Explore's own look: never a preset (20.3)
                chosen=lambda path: self.chosen_preview(path) is not None,
                processes=self.preview_processes,
                asked_only=lambda path: any(is_inside(path, o) for o in cfg.online_folders()))
            self._previews.start()
        return self._previews

    def preview_keys(self, path: str) -> Tuple[List[str], bool]:
        """Where a file's chosen preview is kept (catalog.py), the key to choose under first:
        its id, so identical copies share it, else its path; and whether the file is one of
        copies that differ (then a new choice is kept under its path, for it alone)."""
        ident, conflict = None, False
        if self._library is not None:
            ident, conflict, _ = self._library.identity(path)
        if ident is None:
            try:
                ident = lbd.info(path).id                 # not indexed (yet), or headers aren't read
            except Exception:
                ident = None
        keys = [f"id:{ident}"] if ident else []
        return (([f"path:{path}"] + keys) if conflict else (keys + [f"path:{path}"])), conflict

    def chosen_preview(self, path: str) -> Optional[Dict[str, Any]]:
        """The preview chosen for this file, or None. Copies that differ don't share one: a
        picture chosen under their id belongs only to the file it was chosen for."""
        keys, conflict = self.preview_keys(path)
        row = self.catalog.chosen_preview(keys)
        if row and conflict and row["key"].startswith("id:") and row["path"] != path:
            return None
        return row

    def close(self) -> None:
        """Write the labels still waiting into their data files, stop the Library's indexing and
        previews, close LBD's databases and delete the summaries of large data (the server is
        stopping; nothing is kept between openings, 20.19)."""
        with contextlib.suppress(RuntimeError):
            c = summaries.shared()
            if c.folder == catalog_dir(self.config.dir) / "summaries":
                c.close()
        if self._label_writer is not None:
            self._label_writer.close()
            self._label_writer = None
        if self._previews is not None:
            self._previews.close()
            self._previews = None
        if self._library is not None:
            self._library.close()
            self._library = None
        if self._catalog is not None:
            self._catalog.close()
        if self._kept is not None:
            from . import analysis_tab

            analysis_tab.store().keep_in(None)
            self._kept.close()
            self._kept = None
        if self._automations is not None:
            self._automations.close()       # background automation stops looking (plan 30e, 3e)
            self._automations = None
        if self._status_counts is not None:
            self._status_counts.stop()      # the status items' counts (plugin_counts.py)
            self._status_counts = None
        if getattr(self, "_plugin_columns", None) is not None:
            self._plugin_columns.stop()     # the Library's columns from plugins (plugin_library.py)
        if self._plugins is not None:
            self._plugins.close()           # every plugin's process ends

    def rebuild_library(self) -> None:
        """Rebuild the Library (Settings → Library, plan 29 item 4 row 13): the labels waiting are
        written into their data files first, then the index is forgotten and made again."""
        if self._label_writer is not None:
            self._label_writer.run_due(everything=True)
        self.library.rebuild()

    def wake_library(self) -> None:
        """The open folders or the Library settings changed: the index checks at once (if it runs)."""
        if self._library is not None:
            self._library.wake()

    def open_file(self, path: str) -> str:
        if "\x00" in path:
            raise HTTPException(400, NUL_TEXT)
        p = Path(path).expanduser().resolve()
        if not p.is_file():
            raise FileNotFoundError(path)
        self.opened.add(_key(p))
        return str(p)

    def check_allowed(self, path: str) -> Path:
        """Resolve `path` and make sure it is inside a root folder or was opened explicitly."""
        if not path:
            raise HTTPException(400, "missing path")
        if "\x00" in path:
            raise HTTPException(400, NUL_TEXT)
        p = Path(path).expanduser().resolve()
        _seen_file(p)                       # for the log's line, if this request's answer is a message
        if _key(p) in self.opened:
            return p
        from .library import REACHABLE

        roots = self.config.settings()["roots"]
        # where each folder really is, as last found (never waits for a network share that doesn't
        # answer: one such folder held up the files of all the others, plan 41, A5); then, before
        # refusing, asked of the system itself
        known = [Path(look.resolved) for look in REACHABLE.look(roots).values()]
        for r in itertools.chain(known, (Path(root).resolve() for root in roots)):
            if p == r or _is_relative_to(p, r):
                return p
        raise HTTPException(403, "this path is not inside one of your folders")

    def gone_folder(self, path: str) -> bool:
        """`path` is in an open folder that isn't there now, or hasn't answered for seconds: asking
        its disk anything could wait as long again."""
        from .library import REACHABLE

        p = Path(path)
        return any(not look.exists and (p == Path(root) or _is_relative_to(p, Path(root)))
                   for root, look in REACHABLE.look(self.config.settings()["roots"]).items())


def _key(p: Path) -> str:
    return os.path.normcase(str(p))


def _is_relative_to(p: Path, root: Path) -> bool:
    try:
        p.relative_to(root)
        return True
    except ValueError:
        return False


# ---- warnings ------------------------------------------------------------------------

# LBD's warnings are gathered per request (plan 28, item 25): lbd gives each warning to the
# hearing set in the request's own context (lbd.io._HEARING, a context variable), so requests
# served at once by different threads each get only their own. Python's warnings.catch_warnings
# can't do this: its filters and its recording are shared by every thread.

WRITING_NOTE = "is still being written"     # lbd's note on a file being measured: its status line says so


@contextlib.contextmanager
def _hearing(take: Callable[[str, type], bool]) -> Iterator[None]:
    """LBD's warnings raised in this context inside the block go to `take(text, category)` (True: taken;
    False: to the hearing around this one, or else to Python's warnings module).

    Python's warning filters don't count here: every thread shares them, so a filter another thread
    set for a moment (to leave its own warnings out) would take this request's warnings too (a
    file's summary said nothing about a mask of the wrong shape). A block inside that leaves some
    of LBD's warnings out uses a hearing of its own (lbd.io._quiet, hearing.leave_out)."""
    outer = lbd.io._HEARING.get()

    def hear(text: str, category: type) -> bool:
        if issubclass(category, lbd.LBDWarning) and take(text, category):
            return True
        return outer is not None and outer(text, category)

    token = lbd.io._HEARING.set(hear)
    try:
        yield
    finally:
        lbd.io._HEARING.reset(token)


@contextlib.contextmanager
def quiet_writing() -> Iterator[None]:
    """Leave out lbd's "still being written" warning (the viewer shows a file's status instead);
    other warnings go on as without this block."""
    with _hearing(lambda text, category: WRITING_NOTE in text):
        yield


@contextlib.contextmanager
def leave_out_warnings() -> Iterator[None]:
    """Leave out LBD's warnings raised in this request inside the block: they are said where the
    same thing is read or drawn again (the route's collect_warnings)."""
    with _hearing(lambda text, category: True):
        yield


def refuse_writing(p: Path, what: str) -> None:
    """A file being written belongs to its measurement: LBD doesn't change, move or recycle it."""
    if p.name.lower().endswith(".lbd.writing"):
        raise HTTPException(409, f"{p.name} is being written by a measurement, or it stopped before finishing: "
                                 f"LBD doesn't {what} it. When it stopped, Recover makes it an .lbd file.")


def refuse_rescue(p: Path, what: str) -> None:
    """A rescue file (name.lbd.rescue, a save that failed) isn't an LBD file: it is read in the
    Library, and Recover makes it one (plan 28, item 23)."""
    if scan.is_rescue(p.name):
        raise HTTPException(409, f"{p.name} is the rescue file of a save that failed, not an .lbd file, so LBD can't "
                                 f"{what} it. Select it in the Library to see what it holds; Recover… makes it an "
                                 ".lbd file when its data can make one.")


def refuse_figure(p: Path) -> None:
    """A file being measured (name.lbd.writing: measuring, measured elsewhere, silent, stopped)
    never becomes a Figure file: no page owns it, no figure is drawn or exported from it. Explore
    shows it. The browser already sends it there; this is the server's backstop (409)."""
    refuse_rescue(p, "draw")
    if scan.is_writing(p.name):
        raise HTTPException(409, f"{p.name} is a measurement that hasn't finished: open it in Explore. It can go to the "
                                 f"Figure page once it has finished (a stopped one after Recover).")


@contextlib.contextmanager
def collect_warnings() -> Iterator[List[str]]:
    """Collect the LBD warnings raised inside the block by this request into a list, each once.

    The viewer shows them as notices instead of letting them vanish in the server log. Only this
    request's: another request's warnings, at the same time in another thread, are its own.
    """
    found: List[str] = []

    def take(text: str, category: type) -> bool:
        if WRITING_NOTE not in text and text not in found:     # a file being measured: its status says so
            found.append(log.Said(text, lbd.io.cause_of(category)))      # with its cause (plan 30 §3d.2)
        return True

    with _hearing(take):
        yield found


# ---- request bodies ---------------------------------------------------------------


class _Body(BaseModel):
    # An unknown field is a client bug (e.g. a typo); reject it instead of ignoring it.
    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="before")
    @classmethod
    def _no_nul(cls, data: Any) -> Any:
        if _has_nul(data):
            raise ValueError(NUL_TEXT)
        return data


class PathBody(_Body):
    path: str


class RenameBody(_Body):
    path: str
    name: str


class LabelKindBody(_Body):
    kind: Literal["project", "users", "tags"]


class LabelCreateBody(LabelKindBody):
    label: str
    root: Optional[str] = None               # the open folder that keeps it (default: the first)


class LabelRenameBody(LabelKindBody):
    old: str
    new: str
    dry: bool = False                        # only count the files it would change


class LabelRemoveBody(LabelKindBody):
    label: str
    dry: bool = False


class LabelsBody(_Body):
    paths: List[str]
    star: Optional[bool] = None
    project: Optional[str] = None            # "" removes it
    comment: Optional[str] = None
    add_tags: List[str] = []
    remove_tags: List[str] = []
    add_users: List[str] = []
    remove_users: List[str] = []


class ResolveBody(_Body):
    path: str
    action: str                              # "new_id", "same" or "trash"


class DuplicateBody(_Body):
    path: str
    labels: bool = True


class PathsBody(_Body):
    paths: List[str]


class ConvertPlanBody(_Body):            # plan 30e (3b)
    paths: List[str] = Field(min_length=1)
    to: Optional[str] = None


class ConvertBody(ConvertPlanBody):
    converter: str                      # "<plugin id>:<name>"
    parameters: Optional[Dict[str, Any]] = None
    again: List[str] = []               # files converted before, to convert again


class LibraryTextBody(_Body):
    """A page's stored Library filters (LibraryQuery before plan 22); `sort` and `order` are
    accepted with them and not part of the search."""
    folder: Optional[str] = None
    date: str = ""
    project: str = ""
    tags: List[str] = []
    users: List[str] = []
    starred: bool = False
    conflicts: bool = False
    q: str = ""
    sort: Optional[str] = None
    order: Optional[str] = None


class WantBody(_Body):
    paths: List[str]
    now: bool = False                        # the selected file (or Show preview); else rows near it


class UpdatePreviewBody(_Body):
    paths: List[str]
    replace_chosen: bool = False             # the page asked: a picture chosen in Explore is replaced too


class ChooseBody(_Body):
    path: str
    panels: List[Dict[str, Any]]             # Explore's panels as shown: spec, settings, stat, view
    grid: List[int]                          # rows, columns
    preset: Optional[str] = None


class MissingEntry(BaseModel):
    """A label entry whose file is missing, as GET /api/library/missing lists it (its other keys kept)."""
    model_config = ConfigDict(extra="allow")
    folder: str
    id: Optional[str] = None
    name: Optional[str] = None


class MissingBody(_Body):
    entry: MissingEntry
    path: Optional[str] = None               # None: discard the labels


class DryBody(_Body):
    dry: bool = False                        # only count


class MoveRootBody(_Body):
    old: str                                 # an open folder that can't be found
    new: str                                 # where it is now


class RenderBody(_Body):
    path: str
    spec: Optional[Dict[str, Any]] = None
    preset: Optional[str] = None
    style: Optional[Dict[str, Any]] = None   # unsaved UI tweaks
    style_file: Optional[str] = None         # a .lbd.json file to use instead of a preset (preview)
    format: str = "svg"                      # export only; /api/render always returns SVG
    # The Figure page (plan 20, 20a 7.2): `spec` and `style` are the whole plot settings and the
    # file's whole own style as shown (the saved ones with the page's changes, removals included),
    # not changes over the saved ones
    whole: bool = False
    # The Styles page's preview (plan 20.21, bug 4): `style` is a complete style that replaces the
    # preset and the file's own, so a setting removed from the preset shows as removed
    style_complete: bool = False
    # Which figure of a page this is (plan 41, A1): `newest_key` names the page's figure (one tab,
    # or the Styles preview) and `newest` counts up with each one asked; an older one still waiting
    # for a drawing worker is dropped once a newer one with the same key came (409), so the newest
    # never waits behind figures nobody will see
    newest_key: Optional[str] = Field(default=None, max_length=100)
    newest: Optional[int] = None


# ---- plan 30e, lane 3e: a plugin's exporter (plugin_outputs.py) ----
class PluginExportBody(_Body):
    name: str                                # the exporter (the manifest's `name`)
    path: str                                # the data file shown (Figure), or Explore's file
    session: Optional[str] = None            # Explore's view: its numbers as shown (Save as CSV's dialog)
    spec: Optional[Dict[str, Any]] = None    # Figure: the figure as shown (as /api/export/save)
    preset: Optional[str] = None
    style: Optional[Dict[str, Any]] = None
    whole: bool = False
    parameters: Dict[str, Any] = {}          # the exporter's own parameters (its form)
    call: Optional[int] = Field(None, ge=1)  # a number from /api/plugins/call-id: Stop can name the call


class AutomationBody(_Body):                 # background automation (plugin_automation.py)
    plugin: str
    name: str                                # the automation (the manifest's `name`)
    folder: str                              # the folder watched
    output: Optional[str] = None             # the folder its results go into (on: needed)
    parameters: Dict[str, Any] = {}
# ---- end of lane 3e's part


class StylePreviewBody(_Body):
    sample: str                              # a built-in sample figure (lbd.plot.samples)
    style: Optional[Dict[str, Any]] = None   # the style as edited, complete or partial (over the built-in)
    view: Optional[Dict[str, Any]] = None    # parts of a view drawn too: plugins' drawing (Show every part, plan 30)


class PresetBody(_Body):
    preset: Dict[str, Any]
    # The preset's version when the page loaded it (GET /api/styles/{name} "version"): a save from
    # an outdated copy (another tab or program saved meanwhile) is refused with 409 (plan 20.21).
    # None: no check (a new preset, or "Overwrite" after that question).
    if_version: Optional[str] = None
    # True: only if no style of that name exists (+ New, Duplicate: another tab may have just made it)
    new: bool = False


class ImportBody(_Body):
    name: str
    content: Any                             # the style file's JSON (object) or its text
    overwrite: bool = False
    # "lbd": a .lbd.json style file; "mpl": the text of a matplotlib .mplstyle file (its rcParams)
    format: Literal["lbd", "mpl"] = "lbd"


class RootBody(_Body):
    path: str
    kind: Optional[str] = None               # where the folder is kept: "local", "synced", "online" (folders.KINDS)


class SettingsFileBody(_Body):
    content: str                             # the file's text
    settings: bool = False                   # take the settings
    presets: bool = False                    # take the presets


class SettingsBody(_Body):
    default_style: Optional[str] = None
    open_files_in: Optional[str] = None   # "viewer" or "browser-tab" (config.OPEN_FILES_IN)
    open_data_in: Optional[str] = None    # "explore" or "figure" (config.OPEN_DATA_IN)
    theme: Optional[str] = None           # "system", "light" or "dark" (config.THEMES)
    library: Optional[Dict[str, Any]] = None  # {read_headers?, notice_seen?, columns?} (config.LIBRARY_DEFAULTS)
    memory: Optional[Dict[str, Any]] = None   # {reserve_gb?, maximum_gb?} (config.MEMORY_DEFAULTS)
    measurements: Optional[Dict[str, Any]] = None   # {progress?, time?, percent?, points?, axes?, notify?}
    explore: Optional[Dict[str, Any]] = None  # {line_traces?} (config.EXPLORE_DEFAULTS)
    first_start_done: Optional[bool] = None   # the first start's questions answered (18.8)
    check_updates: Optional[bool] = None      # ask GitHub for a newer version at a real start (18.8)
    display: Optional[Dict[str, Any]] = None  # {screens?: {key: physical px per mm, or null}, tab_names?} (config.DISPLAY_DEFAULTS)
    plugin_theme: Optional[str] = None        # a plugin's colours, "<plugin id>/<theme name>"; "" for LBD's own (plan 30)


class ShowBody(_Body):
    urls: List[str] = []          # the viewer's own addresses to open, each as a page; none: the viewer itself
    way: Optional[str] = None     # opening.WAYS, for this time only; None: the viewer's own way
    forward_only: bool = False    # only bring LBD's window forward (files were handed to an open page)


class OpenInBody(_Body):
    open_in: str                  # opening.WAYS: how the pages open on this computer, from the next page on


class SectionBody(_Body):
    section: str          # a section of the Settings dialog (config.SETTINGS_SECTIONS)


_NOT_SENT = object()      # a body field the page didn't send


class FilePlotBody(_Body):
    path: str
    spec: Optional[Dict[str, Any]] = None
    style: Optional[Dict[str, Any]] = None
    style_name: Optional[str] = None
    if_version: Optional[str] = None      # the file's `version` when the page loaded it
    # Save view with the file's own saved style (`style_base`) kept ("file", the default when the
    # preset's name is the file's) or replaced by the preset of that name here ("computer")
    style_from: Optional[str] = None
    # the version of the preset the page drew with (render's preset_version): checked (F-2004)
    preset_version: Optional[str] = None
    # the plugin's plot type the figure on show is drawn as the fallback of (its `drawn_as.type`,
    # the plugin isn't here): the view is saved as that type (plan 35 §19a). Not sent: as given.
    drawn_as: Optional[str] = None


class PagePathBody(_Body):
    path: str


class TransferBody(_Body):
    page: str
    paths: List[str]
    states: Dict[str, Any] = {}           # unsaved tab settings that travel with the files
    to: Optional[str] = None              # a page id, or None for a new browser tab


class PageBody(_Body):
    page: str


class PollBody(_Body):
    """One long poll for all the pages of a browser (F-1800): page id -> the id of the last
    command it handled."""
    pages: Dict[str, int]
    wait: float = Field(25.0, ge=0, le=30)


class CancelBody(_Body):
    reason: str = "the move was cancelled"   # shown to the user: "The move was cancelled (<reason>)"


class DeliverBody(_Body):
    files: List[str] = []
    dirs: List[str] = []


class ChangesBody(_Body):
    files: List[str] = []                 # the files a page shows
    dirs: List[str] = []                  # the folders it lists


class ExploreBody(_Body):
    path: str
    spec: Optional[Dict[str, Any]] = None
    preset: Optional[str] = None
    width: int                            # the plot panel, in CSS pixels
    height: int
    dpr: float = 1.0                      # the screen's device pixel ratio (sharpness; capped at 2)


class ExploreRenderBody(_Body):
    xlim: Optional[List[float]] = None    # None: the whole data
    ylim: Optional[List[float]] = None
    stat: str = "max"                     # how a pixel shows several map cells: max, min, mean
    format: str = "raw"                   # "raw" RGBA pixels or "png"
    draft: bool = False                   # while zooming or panning: data at half resolution (faster)
    settings: Optional[Dict[str, Any]] = None   # view settings: select, cmap, invert, scales, clim (explore.py)
    width: Optional[int] = None           # the panel's size now, if it changed since opening
    height: Optional[int] = None
    dpr: Optional[float] = None
    angle: Optional[Dict[str, Any]] = None      # a 3D plot: {elev, azim, zoom} of this picture
    data: bool = True                     # False: without the data itself (a plugin's results are looked at alone)


class RememberBody(_Body):
    path: str
    state: Dict[str, Any]                 # an Explore view: spec, view settings, zoom (opaque here)


class ExploreSpecBody(_Body):
    spec: Dict[str, Any]                  # the plot settings to show from now on (values, kind, axes, ...)


class ExploreExtendBody(_Body):
    version: str                          # the file's version now (/api/file): its new rows are read


class ExplorePickBody(_Body):
    x: float                              # a pixel of the last picture (top-left origin)
    y: float


class KindsBody(_Body):
    path: str
    spec: Optional[Dict[str, Any]] = None


class CursorsBody(_Body):
    cursors: List[Dict[str, Any]]         # 1 or 2: {x, y} in plot units, trace?, free?, step? (reading.py)
    type: str = "cross"                   # cross, vertical or horizontal
    xlim: List[float]                     # the view the page shows, and its plot area in CSS pixels
    ylim: List[float]
    width: float                          # (fractional at a display scaling of 125 %: F-1204)
    height: float
    cuts: bool = True                     # maps: the rows and columns through the cursors
    lines: bool = True                    # curves: each cursor's trace as drawn (to highlight it)
    every: bool = True                    # a vertical or horizontal cursor reads every trace at its line
    at_line: str = "interpolated"         # ... between stored points, or "stored": the nearest
    together: bool = False                # two cursors: their steps are one move of both


class FindBody(_Body):
    what: str                             # max, min or peak
    xlim: List[float]                     # where to search (the view, or between the cursors)
    ylim: List[float]
    trace: Optional[int] = None           # curves: only this trace
    at: Optional[List[int]] = None        # maps: the cursor's cell [column, row], for `cuts`
    cuts: List[str] = []                  # maps: search only along these cuts through `at` ("row", "column")


class HistogramBody(_Body):
    settings: Optional[Dict[str, Any]] = None   # the view settings to count with (selection, colour scale)


class CalculateBody(_Body):
    what: str                             # "delay" or "rotation"
    index: int                            # the operation's place in the list (0-based)
    xlim: List[float]                     # the x range to use (plot units): between the cursors, or the view
    trace: Optional[int] = None           # curves: cursor 1's trace (else all shown traces)


class ExportBody(_Body):
    sessions: List[str]                   # the panels' sessions; the first is the panel asked from
    numbers: str = "shown"                # "shown", "stored" or "both"
    zoomed: bool = False                  # only the zoomed range (views below), else everything
    views: Optional[List[Dict[str, List[float]]]] = None   # per session {"xlim", "ylim"} in plot units
    layout: str = "rows"                  # "rows" or "matrix"
    rows_are: str = "t"                   # matrix: "t" (series / map rows) or "x"
    names: Optional[List[str]] = None     # per session the panel's name, for "left out: ..."
    cuts: Optional[List[Dict[str, Any]]] = None   # per session a cut {which, index, trace}: saved instead of the panel
    path: Optional[str] = None            # None: only the size, the options and a file name


class JobBody(_Body):
    job: str


class FileCsvBody(_Body):
    file: str                             # the data file
    group: Optional[str] = None           # a value of the group to save (None: the first group)
    layout: str = "rows"                  # "rows" or "matrix"
    rows_are: str = "t"
    path: Optional[str] = None            # None: only the groups, the size and a file name


SAVE_FORMATS = ("csv", "png", "lbd", "svg", "pdf", "jpg", "json", "mplstyle")   # what /api/pick-save saves


class PickSaveBody(_Body):
    path: Optional[str] = None            # the data file: the dialog starts in its folder; None: Documents
    name: str                             # the file name proposed
    fmt: str                              # SAVE_FORMATS: the file's ending
    title: str = "Save"


class OutputLineBody(_Body):
    """A message the page showed (a plot's floating warning, plan 30 §3d.1), for LBD's log."""
    level: Literal["Info", "Warning", "Error"] = "Warning"
    cause: str
    where: Optional[str] = Field(default=None, max_length=300)
    text: str = Field(max_length=4000)


class ReportBody(_Body):
    path: str
    message: str = Field(max_length=4000)


class SaveCutBody(_Body):
    which: str                            # "row" or "column" (maps), "trace" (curves)
    index: Dict[str, int]                 # the cursor's stored indices
    trace: Optional[int] = None
    path: Optional[str] = None            # None: only suggest a file name


# plan 30, 3a: a plugin's analysis in Explore (plugin_explore.py)
class AnalysisBody(_Body):
    plugin: str                           # the plugin's id
    name: str                             # its analysis
    params: Dict[str, Any] = Field(default_factory=dict)
    along: Optional[str] = None           # "x" or "traces" (None: its first)
    trace: Optional[int] = None           # cursor 1's trace (traces = "cursor1")
    seed: Optional[int] = None            # random = true: the seed to use (None: LBD chooses one)
    over: str = "shown"                   # "shown": the slider positions shown; "all": every one (plan 35 §9)


class AnalysisTabBody(_Body):
    """An analysis in a tab of its own (plan 36, analysis_tab.py), for one value of the file."""
    plugin: str
    name: str
    value: str
    params: Dict[str, Any] = Field(default_factory=dict)
    scope: str = "one"                    # "one": the curve at `at`; "all": every curve of the value
    at: Dict[str, int] = Field(default_factory=dict)      # the panel's curve: its place on each axis
    run: Optional[int] = None                             # save: the run the page shows (`all.run`)
    along: Optional[str] = None                           # save: results in another direction than the panel's
    across: Optional[str] = None
    x: Optional[str] = None                               # a scatter plot: the axis its curves run along (None: the longest)
    settings: Optional[Dict[str, Any]] = None             # the panel's curves chosen and operations now (analysis_tab.follow)


class AnalysisSaveBody(_Body):
    path: Optional[str] = None            # None: only suggest a file name


# What a request was doing, for the message of an unexpected error.
UNEXPECTED_DOING = (("/render", "drawing the plot"), ("/cursors", "reading the cursors"), ("/find", "searching"),
                    ("/histogram", "counting the values"), ("/calculate", "calculating"),
                    ("/save-cut", "saving the cut"), ("/export-csv", "saving the numbers"), ("/spec", "changing the plot"), ("/api/explore", "opening the file"))


# Where a request's message was seen, for its line in the log (log.py): the page the request is
# for, and the file it is about (set by check_allowed and by an Explore view's requests).
_SEEN: "contextvars.ContextVar[Optional[Dict[str, str]]]" = contextvars.ContextVar("lbd_seen", default=None)
SEEN_PAGES = (("/api/explore", "Explore"), ("/api/render", "Figure"), ("/api/export", "Figure"),
              ("/api/figure", "Figure"), ("/api/library", "Library"), ("/api/style", "Styles"))


def _seen_file(path: Any) -> None:
    seen = _SEEN.get()
    if seen is not None and path:
        seen["file"] = Path(str(path)).name


def _where(request: Request) -> Optional[str]:
    """Where a request's message was seen: "Explore · sweep.lbd" (page and file, as far as known)."""
    path = request.url.path
    page = next((name for start, name in SEEN_PAGES if path.startswith(start)), None)
    seen = _SEEN.get() or {}
    file = seen.get("file") or (Path(request.query_params["path"]).name if request.query_params.get("path") else None)
    return " · ".join(x for x in (page, file) if x) or None


def viewer_log(settings_dir: Path) -> Path:
    """LBD's log, next to its database (catalog_dir), set up once: its own lines and the lines
    about your files and actions, in one format (log.py). Rotates at 1 MB, keeping one older file."""
    return log.setup(settings_dir)


def canonical(path: str) -> str:
    """One spelling per file, so the page rules never see one file as two."""
    if "\x00" in path:
        raise HTTPException(400, NUL_TEXT)
    return str(Path(path).expanduser().resolve())


def file_version(path: Path) -> str:
    """Changes when the file is written (modification time and size), but not when LBD itself
    writes only its labels (versions.py)."""
    return versions.content(path)


# ---- JSON helpers -------------------------------------------------------------------


def jsonable(x: Any) -> Any:
    """Meta values -> JSON. Large arrays are summarized (marked by ARRAY_SUMMARY, a key no file's
    metadata can have: a group with an entry "array" stays a group, F-1302), complex numbers
    become strings."""
    if isinstance(x, dict):
        return {str(k): jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [jsonable(v) for v in x]
    if isinstance(x, np.ndarray):
        if x.size > META_ARRAY_PREVIEW:
            return {ARRAY_SUMMARY: True, "shape": list(x.shape), "dtype": str(x.dtype),
                    "preview": jsonable(x.ravel()[:10].tolist())}
        return jsonable(x.tolist())
    if isinstance(x, np.generic):
        return jsonable(x.item())
    if isinstance(x, complex):
        return f"{x.real:g}{x.imag:+g}j"
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return x


def variable_sweeps(real: "lbd.Dataset") -> Tuple[Dict[str, Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    """What the Values & axes table shows for variable sweeps (axis groups, 16.42), from the real
    dataset (not the flat view): per axis of a group its label, its range over the file, its points
    in all and, below the first level, its points per step and the axis it depends on; per value
    on a group's level its axes and its shape in steps ("40 steps × 1–40 (820 points)"). Cheap: the
    `_parent` arrays are small next to the data."""
    axes: Dict[str, Dict[str, Any]] = {}
    for g in real.groups.values():
        for k, name in enumerate(g.order):
            a = real.axes[name]
            data = np.asarray(a.data, dtype=float)
            finite = data[np.isfinite(data)]
            info: Dict[str, Any] = {"label": a.label, "total": int(data.size),
                                    "min": jsonable(finite.min()) if finite.size else None,
                                    "max": jsonable(finite.max()) if finite.size else None}
            if k and a.parent is not None:
                above = real.axes[g.order[k - 1]]
                counts = np.bincount(np.asarray(a.parent, dtype=np.int64), minlength=len(above.data))
                info.update(steps=int(counts.size), per_step=[int(counts.min()), int(counts.max())] if counts.size else [0, 0],
                            depends_on=above.label or above.name)
            axes[name] = info
    values: Dict[str, Dict[str, Any]] = {}
    for v in real.values.values():
        dims = getattr(v, "dims", None) or [(a,) for a in v.axes]
        if not any(real.axes[dim[-1]].group is not None for dim in dims if dim and dim[-1] in real.axes):
            continue
        parts = []
        for dim in dims:
            info = axes.get(dim[-1])
            if info is None:
                parts.append(str(len(real.axes[dim[-1]].data)))
            elif "per_step" in info:
                lo, hi = info["per_step"]
                parts.append(f"{info['steps']} steps × {lo if lo == hi else f'{lo}–{hi}'} ({info['total']} points)")
            else:
                parts.append(str(info["total"]))
        parts += [str(n) for n in getattr(v, "point_shape", ())]
        values[v.name] = {"axes": [a for dim in dims for a in dim], "shape": " × ".join(parts)}
    return axes, values


def older_parts(d: "lbd.Dataset") -> Tuple[Optional[str], Optional[str], Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """What of a file's saved view and style an older LBD wrote (plan 28a, D3: never read):
    (the line for its view, the line for its style, its own style, its complete style), each line
    in words or None; the own and complete style are None when they are an older LBD's, so a page
    neither shows nor sends them back (the figure draws without them)."""
    where = d.path.name if d.path else "this file"
    plot_older = lbd.io.older_view_text(d._plot_older, where) if d.plot_older else None
    # lbd.load already leaves an older style out (d.style / d.style_base None) and keeps it aside
    # (d._style_older / d._style_base_older), so the file's text is written back unchanged
    own, base = d.style, d.style_base
    texts = []
    if d.style_older:
        texts.append(older_style_text(d._style_older.get("lbd_style"), f"{where}: its own style changes"))
    if d.style_base_older:
        texts.append(older_style_text(d._style_base_older.get("lbd_style"), f"{where}: the style saved in it whole"))
    return plot_older, ("; ".join(texts) or None), own, base


def older_part_names(d: "lbd.Dataset") -> List[str]:
    """The parts of a file's /plot an older LBD wrote, which are not read and which Save view
    replaces, in words ("its saved view", "its own style changes", "the style saved in it whole")."""
    return [name for name, older in (("its saved view", d.plot_older), ("its own style changes", d.style_older),
                                     ("the style saved in it whole", d.style_base_older)) if older]


def _page_style(style: Any) -> Any:
    """A file's own style as a page sends it (the Figure page's whole state, Save view): this
    LBD's (`lbd_style` 4) when it gives no version, as a style set by a program is (plan 28a,
    decision 4 of F1); one giving an older version stays older (not read)."""
    if isinstance(style, dict) and "lbd_style" not in style:
        return {"lbd_style": STYLE_VERSION, **style}
    return style


def _readable_own_style(own: Any, p: Path) -> Any:
    """A file's own style changes as a figure reads them: an older LBD's are not read (None), with
    a warning in words (plan 28a, D3), as lp.plot does."""
    if is_older_style(own):
        lbd.io._warn(f"{older_style_text(own.get('lbd_style'), f'{p.name}: its own style changes')}; drawn without "
                     "them", StyleWarning, cause=lbd.io.YOUR_FILE, rule="1.5")
        return None
    return own


HAND_WRITTEN_HINT = ("If it was written by hand for this LBD, add \"lbd_style\": 4 to it; a style an older LBD made "
                     "isn't read")


def older_style_file_text(data: Dict[str, Any], where: str) -> str:
    """Why a style file (imported, previewed, drawn with) isn't read: it is an older LBD's, and
    when it gives no version at all, what to do if it was written by hand for this LBD. One
    wording for every place that refuses it."""
    text = older_style_text(data.get("lbd_style"), where)
    return f"{text}. {HAND_WRITTEN_HINT}" if "lbd_style" not in data else text


def refuse_older_style_file(data: Any, where: str) -> None:
    """OlderStyleError (400) for a style file of an older LBD, in older_style_file_text's words."""
    if isinstance(data, dict) and is_older_style(data):
        raise OlderStyleError(older_style_file_text(data, where))


def style_file_style(p: Path) -> Style:
    """The style of a `.lbd.json` file in a folder (previewed or drawn with). A file an older LBD
    made (no `lbd_style` 4) is not read: OlderStyleError (400), in words. Settings a newer LBD wrote
    are left out with a warning."""
    data = read_style_file(p)
    refuse_older_style_file(data, p.name)
    return style_from_dict(data, unknown="warn", where=p.name)


@functools.lru_cache(maxsize=1)
def _catalogue_fixed() -> Dict[str, Any]:
    """The part of the catalogue that is the same for the viewer's whole run (this matplotlib's
    rcParams, the built-in style, the cycle's properties), so it is made once."""
    from lbd.plot.rcparams import cycle_properties
    from lbd.plot.style import catalogue

    # the properties a property cycle may set, with each one's input (plan 29 item 5)
    return {**catalogue(), "cycle": cycle_properties()}


def _catalogue() -> Dict[str, Any]:
    """The style forms' catalogue (lbd.plot.style.catalogue). With `kinds`: what each plot type
    sets itself (Kind.set_by_lbd: view paths; Kind.style_set_by_lbd: style paths, each {path or
    group: why}), so the forms show such a field as "set by LBD for <type>: <why>". The types are
    listed again on each call: a plugin turned on or off adds or takes away its own (plan 41, B2;
    made once, a plugin's type turned on later was missing until LBD started again)."""
    plugin_draw.declare()                              # the parts of the plugins that are on
    kinds = [{"name": k.name, "title": k.title, "set_by_lbd": dict(k.set_by_lbd),
              "style_set_by_lbd": dict(k.style_set_by_lbd)} for k in list(rnd.kinds.KINDS.values())]
    return {**_catalogue_fixed(), "kinds": kinds}


def axis_step(data: Any) -> Dict[str, Any]:
    """An axis's step from point to point, for the tables: {"step": number} when its points are evenly
    spaced (to the precision a file's numbers have), {"uneven": True} when not, {} with fewer than two
    points, points that aren't numbers, or missing ones."""
    x = np.asarray(data)
    if x.ndim != 1 or x.size < 2 or x.dtype.kind not in "iuf":
        return {}
    x = x.astype(float)
    if not np.isfinite(x).all():
        return {}
    step = (x[-1] - x[0]) / (x.size - 1)
    off = float(np.max(np.abs(np.diff(x) - step)))
    rounding = 8 * np.finfo(np.asarray(data).dtype if np.asarray(data).dtype.kind == "f" else float).eps * float(np.max(np.abs(x)))
    if off > max(1e-6 * abs(step), rounding):
        return {"uneven": True}
    return {"step": float(step)}


def file_summary(d: "lbd.Dataset") -> Dict[str, Any]:
    sweeps, swept_values = variable_sweeps(d)      # the real axes of variable sweeps (16.42)
    # a variable sweep's axis in the flat view counts points (no unit); the table and the index
    # show its range in the stored unit, so they take the stored axis's unit too (F-1601)
    stored_units = {name: d.axes[name].unit for name in sweeps}
    # the program that recovered a stopped measurement (spec §1.1, optional; the measuring one
    # stays in `writer`): shown beside Written by
    recovered_by = getattr(d, "recovered_by", None)
    # each change of measured data made on request (spec §1.1 `edited`, plan 31): shown with the file
    edited = jsonable(list(getattr(d, "edited", None) or [])) or None
    d = rnd.flat(d)                     # a group's level as one axis; a data point's dimensions apart
    point = lambda name: d.axes[name].point_of is not None    # noqa: E731 (a dimension of a data point)
    # HDF5 lists group members alphabetically; show axes in the order the values use them.
    order: List[str] = []
    for v in d.values.values():
        order += [a for a in v.axes if a not in order and not point(a)]
    order += [a for a in d.axes if a not in order and not point(a)]

    def axis(a) -> Dict[str, Any]:
        data = np.asarray(a.data)
        finite = data[np.isfinite(data)] if data.dtype.kind == "f" else data
        return {
            "name": a.name, "unit": stored_units.get(a.name, a.unit), "label": a.label, "length": int(data.size),
            "dtype": str(data.dtype),
            "elements": a.elements, "group": a.group,
            "min": jsonable(finite.min()) if finite.size else None,
            "max": jsonable(finite.max()) if finite.size else None,
            # the first and last stored points: the tables' From / To, in the sweep's direction (F-1605)
            "first": jsonable(finite[0]) if finite.size else None,
            "last": jsonable(finite[-1]) if finite.size else None,
            **({} if a.elements else axis_step(data)),
            **({"variable": sweeps[a.name]} if a.name in sweeps else {}),
        }

    # the sweep axes; a data point (plan 19, 19.16) is described with its value: its shape, the
    # names of its positions and dimensions, and its dimensions as plots draw them (`dims`)
    axes = [axis(d.axes[n]) for n in order]
    values = [{"name": v.name, "unit": v.unit, "label": v.label, "axes": [a for a in v.axes if not point(a)],
               "shape": list(v.shape),
               "point": {"shape": list(v.point_shape), "elements": list(v.elements), "labels": list(v.point_labels),
                         "dims": [axis(d.axes[a]) for a in v.axes if point(a)]} if v.point_shape else None,
               "dtype": v.dtype, "complex": v.dtype.startswith("complex"), "categories": v.categories,
               **({"variable": swept_values[v.name]} if v.name in swept_values else {})} for v in d.values.values()]
    numbers = _single_numbers(d)
    for v in values:
        if v["name"] in numbers:
            v["text"] = numbers[v["name"]]             # e.g. "21 µs": shown in the values list
    stat = d.path.stat() if d.path else None
    plot_older, style_older, own_style, style_base = older_parts(d)
    return {
        "path": str(d.path), "name": d.path.name if d.path else "",
        "title": d.title, "description": d.description, "created": d.created, "writer": d.writer,
        "recovered_by": recovered_by, "edited": edited,
        "id": d.id, "parent_id": d.parent_id,
        "lbd_version": d.lbd_version, "size": stat.st_size if stat else None,
        # who reads it: this viewer's version and the newest format it reads (F-1224's one sentence)
        "read_by": {"version": VERSION_SHOWN, "format": lbd.FORMAT_VERSION},
        "axes": axes, "values": values, "meta": jsonable(d.meta),
        "groups": {g.name: list(g.order) for g in d.groups.values()},
        "plot": d.plot, "style": own_style, "style_name": d.style_name, "style_base": style_base, "matplotlib": d.matplotlib,
        # an older LBD's saved view or style, not read (plan 28a, D3): File contents' line for each
        "plot_older": plot_older, "style_older": style_older,
        # what of them Save view replaces, in words, so the page asks first and says so (recheck R-8)
        "older_parts": older_part_names(d),
        # the labels the file holds (/labels, plan 17), or None; the Library may show newer ones
        "labels": {**d.labels.as_dict(), "written": d.labels.written} if d.labels.written else None,
        "version": file_version(d.path) if d.path else None,
        "writing": writing_status(str(d.path)) if d.path else None,
    }


# Values read when a file is shown, together at most this many bytes, so LBD's reader checks them
# (reader_checks); larger ones are checked when they are drawn.
READ_CHECKS_LIMIT = 16 * 2**20


def reader_checks(p: Path, d: "lbd.Dataset") -> None:
    """Read what LBD's reader checks only when a value's data is read, so its warnings are said
    when the file is shown (its summary, Explore's note), not only once that value is drawn (plan
    28, item 22): a value's numbers against its categories, the shape of a value's measured mask.
    The warnings go to the request's collect_warnings, in the reader's words. Values together
    larger than READ_CHECKS_LIMIT are checked when they are read to be drawn; a file being
    measured is read as it grows, in Explore."""
    if scan.is_writing(p.name):
        return
    names = [n for n, v in d.values.items() if v.categories]
    with lbd.io._reading(p, False) as f:              # the values that have a measured mask
        masks = f.get("measured")
        names += [n for n in (masks if isinstance(masks, h5py.Group) else []) if n in d.values and n not in names]
    if names and memory.values_bytes(d, names) <= READ_CHECKS_LIMIT:
        lbd.load(p, values=names)


def nothing_measured(p: Path, d: "lbd.Dataset") -> None:
    """A file being written into which nothing was measured yet (a growing axis without a point):
    said in the reader's words, "nothing was measured yet" (as lbd.recover says it), with what its
    measurement's state means (plan 28, item 24). While it is measured on this computer, a
    warning: it shows once its first point is written. Else refused (LBDError): there is nothing
    to show, and once it stopped nothing to recover."""
    if not scan.is_writing(p.name):
        return
    empty = [a.name for a in d.axes.values() if a.group is None and np.asarray(a.data).size == 0]
    if not empty:
        return
    said = f"{p.name}: nothing was measured yet ({', '.join(repr(a) for a in empty)} has no points)"
    try:
        state = live.shared().status(str(p))["state"]
    except OSError:                                # gone meanwhile: finished or removed
        state = "gone"
    if state == "measuring":
        lbd.io._warn(f"{said}; it shows once its measurement writes its first point", cause=lbd.io.YOUR_FILE, rule="7")
    elif state == "stopped":
        raise live.NothingMeasured(f"{said}, and its measurement stopped before its first point, so there is nothing to show "
                                   "or recover. The file can be deleted", rule="7")
    else:
        # no measurement on this computer writes it, and a heartbeat comes only with the first
        # point: it stopped, or it is measured on another computer that hasn't written one yet
        raise live.NothingMeasured(f"{said}, and no measurement on this computer is writing it: it stopped before its first "
                                   "point, or it is measured on another computer and its first point hasn't come yet. If it "
                                   "stopped, there is nothing to recover and the file can be deleted", rule="7")


def _given(x: Any) -> Any:
    """A rescue file's setting, or None when it was not given (lbd writes a missing text as "None")."""
    return None if x in (None, "", "None") else x


def _rescued(r: Dict[str, Any]) -> Tuple[Optional["lbd.Dataset"], List[str]]:
    """The dataset a rescue file's content (lbd.recover) makes, and what keeps it from being a
    valid file (empty: it can be saved), in lbd's words."""
    problems: List[str] = []
    try:
        created = _given(r["created"])
        d = lbd.Dataset(title=r["title"], description=r["description"], created=created)
    except (lbd.LBDError, TypeError, ValueError) as e:
        return None, [str(e)]
    for key in ("meta", "plot", "style", "style_name", "labels"):
        if _given(r.get(key)) is not None:
            try:
                setattr(d, key, r[key])
            except (lbd.LBDError, TypeError, ValueError) as e:
                problems.append(str(e))
    for kind, items in (("axis", r["axes"]), ("value", r["values"])):
        for name, item in items.items():
            try:
                if kind == "axis":
                    d.add_axis(name, item["data"], unit=item["unit"], label=item["label"])
                else:
                    d.add_value(name, item["data"], axes=item["axes"] or None, unit=item["unit"], label=item["label"])
            except (lbd.LBDError, TypeError, ValueError) as e:
                problems.append(str(e))
    with leave_out_warnings():                       # only whether it saves: its notes come when it is read
        problems += [p.what for p in d.check() if p.where == "data"]
    return (None if problems else d), problems


def rescue_target(p: Path) -> Tuple[Path, bool]:
    """Where Recover puts a rescue file's data: name.lbd; when that exists, both are kept and it
    is "name (rescued).lbd" (or "name (rescued 2).lbd" …). Also whether that is beside name.lbd."""
    plain = p.with_name(scan.rescued_name(p.name))
    if not plain.exists():
        return plain, False
    target, k = plain.with_name(f"{plain.stem} (rescued).lbd"), 2
    while target.exists():
        target, k = plain.with_name(f"{plain.stem} (rescued {k}).lbd"), k + 1
    return target, True


def rescue_summary(p: Path) -> Dict[str, Any]:
    """A rescue file's summary (plan 28, item 23): what it holds, as lbd.recover reads it back,
    in the shape of a file's summary, and `rescue`: the error of the save that failed, the name
    Recover makes, and what keeps its data from making a valid file (`problems`)."""
    r = lbd.recover(p)
    _, problems = _rescued(r)
    target, beside = rescue_target(p)

    def axis(name: str, a: Dict[str, Any]) -> Dict[str, Any]:
        data = np.asarray(a["data"])
        numbers = data.dtype.kind in "iuf" and data.ndim == 1
        finite = data[np.isfinite(data)] if numbers and data.dtype.kind == "f" else (data if numbers else data[:0])
        ends = {k: (jsonable(f) if finite.size else None) for k, f in
                (("min", finite.min() if finite.size else 0), ("max", finite.max() if finite.size else 0),
                 ("first", finite[0] if finite.size else 0), ("last", finite[-1] if finite.size else 0))}
        return {"name": name, "unit": a["unit"], "label": a["label"], "length": int(data.size), "dtype": str(data.dtype),
                "elements": None, "group": None, **ends, **(axis_step(data) if numbers else {})}

    values = []
    for name, v in r["values"].items():
        data = np.asarray(v["data"])
        values.append({"name": name, "unit": v["unit"], "label": v["label"], "axes": list(v["axes"] or []),
                       "shape": list(data.shape), "point": None, "dtype": str(data.dtype),
                       "complex": data.dtype.kind == "c", "categories": None})
    stat = p.stat()
    note = (f"A save that failed: this is the data that couldn't be saved as {scan.rescued_name(p.name)}"
            + (f" ({r['error']})" if r["error"] else "") + ". "
            + (f"Recover… makes it {target.name}" + (f", beside {scan.rescued_name(p.name)}" if beside else "") + "."
               if not problems else
               f"As it is, its data can't make an .lbd file: {'; '.join(problems)}.")
            + f" In Python, lbd.recover({str(p)!r}) reads it back, to fix and save.")
    return {
        "path": str(p), "name": p.name, "title": r["title"], "description": r["description"],
        "created": _given(r["created"]), "writer": None, "recovered_by": None, "edited": None, "id": None, "parent_id": None,
        "lbd_version": None, "size": stat.st_size, "read_by": {"version": VERSION_SHOWN, "format": lbd.FORMAT_VERSION},
        "axes": [axis(n, a) for n, a in r["axes"].items()], "values": values, "meta": jsonable(r["meta"] or {}),
        "groups": {}, "plot": None, "style": None, "style_name": None, "style_base": None, "matplotlib": None,
        "plot_older": None, "style_older": None, "older_parts": [],
        "labels": None, "version": file_version(p), "writing": None, "warnings": [],
        "rescue": {"error": r["error"], "becomes": target.name, "beside": beside, "problems": problems, "note": note},
    }


def read_summary(p: Path) -> Dict[str, Any]:
    """A file's summary as the pages show it (/api/file, the Library's index, which keeps it),
    with `warnings`: what LBD's reader said reading the file, in its words, also what it says only
    when a value is read (reader_checks). Raises the reading error, and for a file being written
    that stopped before anything was measured, the reader's words (nothing_measured);
    `nothing_measured` marks one that is measured but has no point yet (its state may change
    without the file changing). A rescue file: rescue_summary."""
    if scan.is_rescue(p.name):
        return rescue_summary(p)
    with collect_warnings() as said:
        d = lbd.info(p)
        nothing_measured(p, d)
        summary = file_summary(d)
        reader_checks(p, d)
    empty = scan.is_writing(p.name) and any(a.group is None and np.asarray(a.data).size == 0 for a in d.axes.values())
    return {**summary, "warnings": said, "causes": log.causes_of(said), **({"nothing_measured": True} if empty else {})}


RENDER_LIMIT = 60.0     # seconds a Figure-page picture or export may take to draw (plan 23, decision 7)


class _Values(Exception):
    """Raised by `_figure_values`' probe once the plot is resolved: the values it would read."""

    def __init__(self, names: List[str]):
        super().__init__(names)
        self.names = names


def _figure_values(p: Path, spec: Any, style: Style, saved: bool) -> List[str]:
    """The values a figure reads, found as `render_file` finds them (the header only: nothing is
    read or drawn). A plot that can't be made is refused here, before a worker is asked."""
    def probe(_path: str, names: List[str]) -> Any:
        raise _Values(list(names))

    try:
        rnd.render_file(str(p), spec, style, fmt="svg", display=True, creator=CREATOR, warn_unused=False,
                        load=probe, saved=saved)
    except _Values as v:
        return v.names
    return []                                          # (render_file always reads its values first)


def draw_figure(p: Path, spec: Any, style: Style, fmt: str, display: bool, saved: bool,
                drop_if: Optional[Callable[[], bool]] = None) -> Tuple[bytes, Dict[str, Any], List[str]]:
    """A Figure-page picture or export (F-208, F-212): (bytes, resolved spec, LBD's warnings).

    - Drawn in a worker process (workers.py) with a time limit, RENDER_LIMIT: one figure that
      takes very long never holds up the others, nor the viewer; it is stopped with a message.
    - The memory rule as in Explore: values that fit are loaded whole; else they are read by part,
      each part asking the rule first (more than the maximum set: refused, naming the setting;
      more than the free memory: the page asks Try anyway). Kept parts of other files are
      dropped first (F-213).
    The worker's warnings are returned (the third item), not given to the request's
    collect_warnings: the caller merges them with its own."""
    plugin_draw.declare()                              # the parts of the plugins that are on (plan 30, 3c)
    with collect_warnings() as early:                  # the header's notes (said again by the worker)
        names = _figure_values(p, spec, style, saved)
        header = lbd.info(p)
        nbytes = memory.values_bytes(header, names)
    m = memory.shared().memory
    whole = m.fits(nbytes)
    if not whole and m.cache is not None:
        m.cache.make_room(nbytes)
    budget = {"maximum": m.under_maximum(), "free": m.free(), "always_whole": m.always_whole,
              "permitted": memory.is_permitted()}
    # a view with parts of plugins that are on: drawn by their drawing worker (plan 30, 3c)
    drawing = plugin_draw.for_figure(spec, header.plot if saved else None)
    off = plugin_draw.turned_off()
    try:
        if drawing:
            r = plugin_draw.shared().run(drawing, workers.draw_figure, str(p), spec, style, fmt, display, CREATOR,
                                         saved, whole, budget, off, limit=RENDER_LIMIT, what=f"the figure of {p.name}",
                                         drop_if=drop_if)
        else:
            r = workers.shared().run(workers.draw_figure, str(p), spec, style, fmt, display, CREATOR, saved, whole,
                                     budget, off, limit=RENDER_LIMIT, what=f"the figure of {p.name}", drop_if=drop_if)
    except workers.MemoryRefused as e:
        if e.ask:
            raise AskFirst(str(e), e.need, e.free) from None
        raise ExploreError(str(e)) from None
    data, resolved = r.value
    said: List[str] = list(early)
    from lbd.plugins import PluginNote

    for category, text in r.warnings:
        if plugin_draw.said(category) and "is still being written" not in text and text not in said:
            kind = log.DrawingNote if issubclass(category, PluginNote) else log.Said
            said.append(kind(text, lbd.io.cause_of(category)))
    return data, resolved, said


def _drawing_notes(notes: List[str]) -> Tuple[List[Dict[str, Any]], List[str]]:
    """A figure's drawing notes ("Fit 0.1.0: drawings[0] (Saved fit): made along y …",
    lbd.plot.additions.NOTE_OF): ([{"index": i, "text": the words after the drawing's name}] for
    their boxes, the notes that name no drawing, which stay with the figure's warnings)."""
    from lbd.plot.additions import NOTE_OF

    placed, unplaced = [], []
    for note in notes:
        m = NOTE_OF.search(note)
        if m is None:
            unplaced.append(note)
        else:
            placed.append({"index": int(m.group(1)), "text": note[m.end():]})
    return placed, unplaced


def _merged(*lists: List[str]) -> List[str]:
    out: List[str] = []
    for each in lists:
        out += [w for w in each if w not in out]
    return out


def _single_numbers(d: "lbd.Dataset") -> Dict[str, str]:
    """The single-number (0-D) values as text with a unit prefix, as a plot shows them: "21 µs".
    `d` may be header-only (lbd.info); then these small values are read from its file."""
    names = [n for n, v in d.values.items() if len(v.shape) == 0]
    if not names:
        return {}
    full = lbd.load(d.path, values=names) if d.path and any(d.values[n].data is None for n in names) else d
    out = {}
    for n in names:
        v = full.values[n]
        x = np.asarray(v.data)
        if np.iscomplexobj(x):
            out[n] = f"{complex(x):.6g} {v.unit}".strip()
            continue
        factor, unit = prefix_scale(x, v.unit, "auto", warn=False)
        out[n] = f"{float(x) * factor:.6g} {unit}".strip()
    return out


_DIALOG_LOCK = threading.Lock()
_DIALOG_BUSY = "a file dialog of LBD Viewer is already open; finish or cancel it first"


def _dialog_backend() -> str:
    """"osascript" on macOS, "tk" elsewhere.

    macOS only allows windows on a program's main thread, and a server request runs on a worker
    thread, so there AppleScript shows the dialog in its own process instead of tkinter.
    """
    return "osascript" if sys.platform == "darwin" else "tk"


def _applescript_string(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _mac_dialog(script: str, what: str, fallback: str) -> Optional[str]:
    """Run an AppleScript `choose …` dialog and return the chosen POSIX path, or None if cancelled.

    Raises HTTP 501 if it can't be shown (the UI then uses `fallback`), 409 if one is already open.
    """
    if not _DIALOG_LOCK.acquire(blocking=False):
        raise HTTPException(409, _DIALOG_BUSY)
    try:
        r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    except FileNotFoundError:
        raise HTTPException(501, f"no {what} dialog on this system (osascript is missing); {fallback}")
    finally:
        _DIALOG_LOCK.release()
    if r.returncode == 0:
        path = r.stdout.strip()
        return path[:-1] if len(path) > 1 and path.endswith("/") else path   # folders end in "/"
    if "-128" in r.stderr:  # AppleScript's "User canceled."
        return None
    raise HTTPException(501, f"no {what} dialog available ({r.stderr.strip()}); {fallback}")


def _to_front(root: Any) -> None:
    """Make the (hidden) owner of a tkinter dialog the foreground window, so the dialog opens in
    front of the browser (F-314: on Windows, "topmost" alone left it behind the browser window).
    The owner is shown as one transparent pixel in the middle of the screen (a dialog opens over
    its owner, so never off-screen); Windows only lets the program the
    user works in bring a window forward, so this thread joins that program's input for a moment
    (AttachThreadInput), the documented way. Best effort: the dialog opens anyway."""
    try:
        root.attributes("-alpha", 0.0)
    except Exception:                                  # noqa: BLE001 - not every system has it
        pass
    root.overrideredirect(True)
    root.geometry(f"1x1+{root.winfo_screenwidth() // 2}+{root.winfo_screenheight() // 3}")
    root.deiconify()
    root.attributes("-topmost", True)
    root.lift()
    root.update()
    root.focus_force()
    if sys.platform == "win32":
        try:
            import ctypes

            user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
            hwnd = user32.GetParent(root.winfo_id()) or root.winfo_id()
            front = user32.GetForegroundWindow()
            theirs = user32.GetWindowThreadProcessId(front, None)
            mine = kernel32.GetCurrentThreadId()
            joined = theirs and theirs != mine and user32.AttachThreadInput(mine, theirs, True)
            try:
                user32.BringWindowToTop(hwnd)
                user32.SetForegroundWindow(hwnd)
            finally:
                if joined:
                    user32.AttachThreadInput(mine, theirs, False)
        except Exception:                              # noqa: BLE001 - the dialog still opens, maybe behind
            logging.getLogger("lbd_viewer").warning("couldn't bring the dialog to the front", exc_info=True)
    root.update()


def _tk_dialog(ask, what: str, fallback: str) -> Optional[str]:
    """Run one tkinter file dialog, on top of other windows. `ask(filedialog, root)` shows it.

    Raises HTTP 501 where tkinter or a display is unavailable (the UI then uses `fallback`),
    409 if another dialog is already open. Returns None if the user cancels.
    """
    try:
        import tkinter
        from tkinter import filedialog
    except ImportError:
        raise HTTPException(501, f"no {what} dialog on this system; {fallback}")
    if not _DIALOG_LOCK.acquire(blocking=False):
        raise HTTPException(409, _DIALOG_BUSY)
    try:
        root = tkinter.Tk()
        root.withdraw()
        _to_front(root)
        path = ask(filedialog, root)
        root.destroy()
        return path or None
    except tkinter.TclError as e:
        raise HTTPException(501, f"no {what} dialog available ({e}); {fallback}")
    finally:
        _DIALOG_LOCK.release()


def native_folder_dialog(title: str = "Add folder to LBD Viewer") -> Optional[str]:
    """Native "choose folder" dialog with `title` (no quotes in it). Returns None if cancelled."""
    fallback = "type or paste the folder path"
    if _dialog_backend() == "osascript":
        return _mac_dialog(f'POSIX path of (choose folder with prompt "{title}")', "folder", fallback)
    return _tk_dialog(
        lambda fd, root: fd.askdirectory(parent=root, title=title, mustexist=True),
        "folder", fallback)


def native_save_dialog(folder: Path, name: str, fmt: str, title: str = "Export figure",
                       fallback: str = "the figure is saved to your browser's download folder instead") -> Optional[str]:
    """Native "Save as" dialog in `folder` with `name` filled in. Returns None if cancelled.

    The system dialog asks before replacing an existing file.
    """
    if _dialog_backend() == "osascript":
        return _mac_dialog(
            f'POSIX path of (choose file name with prompt {_applescript_string(title)} '
            f'default name {_applescript_string(name)} '
            f'default location (POSIX file {_applescript_string(str(folder))}))',
            "save", fallback)
    ext = f".{fmt}"
    return _tk_dialog(
        lambda fd, root: fd.asksaveasfilename(
            parent=root, title=title, initialdir=str(folder), initialfile=name,
            defaultextension=ext, filetypes=[(f"{fmt.upper()} file", f"*{ext}")], confirmoverwrite=True),
        "save", fallback)


def deliver_files(state: AppState, files: List[str], dirs: List[str]) -> Dict[str, Any]:
    """Hand double-clicked files and folders to the open viewer pages (lbd-view, the macOS app).

    Folders join the folder panel. Files go to the open pages (Pages.offer): a file already open
    is shown where it is, the others go to the most recently used page, which must take them
    within a few seconds. Returns {"delivered", "shown", "busy", "unplaced"}: files in
    "unplaced" need a new browser tab (no page took them); "busy" files are being moved between
    pages right now. FileNotFoundError for a missing file, ConfigError for a bad folder.

    A file being measured is never a Figure file (refuse_figure): it is sent in the "open"
    command's "explore" list, and the page that takes it doesn't own it.
    """
    opened = [state.open_file(f) for f in files]
    for d in dirs:
        state.config.add_root(d)
    if dirs:
        state.pages.broadcast("roots_changed")
    live = [p for p in opened if scan.is_writing(Path(p).name)]
    # two files opened together start LBD twice: the second waits for the first one's window
    if opened and not state.pages.wait_for_page():
        state.pages.expect_page()                    # none: the caller opens one now; the next file waits for it
    offer = state.pages.offer([p for p in opened if p not in live], explore=live)
    unplaced = list(offer.unplaced)
    if offer.delivery is not None and not state.pages.wait_for_ack(offer.delivery):
        unplaced += [p for p in offer.delivery.current.values() if p is not None] + offer.delivery.explore
    if not opened:                                  # only folders: bring a page forward
        page = state.pages.attention()
        return {"delivered": page is not None, "shown": [], "busy": [], "unplaced": []}
    return {"delivered": not unplaced, "shown": offer.shown, "busy": offer.busy, "unplaced": unplaced}


LOCAL_CLIENTS = ("127.0.0.1", "::1")


def add_stop_route(app: FastAPI, state: AppState) -> None:
    """POST /api/stop: stop this viewer gently (`lbd-view --stop`, run by the installers before
    they replace the program). The server stops as after its idle time: labels still waiting are
    written into their files and the previews are stopped (AppState.close, run by cli.Running).
    Only from this computer, with the session token (from server.json) like every /api request."""

    @app.post("/api/stop")
    def stop(request: Request):
        client = request.client.host if request.client else ""
        if client not in LOCAL_CLIENTS:
            raise HTTPException(403, f"the viewer can only be stopped from this computer, not from {client}")
        if state.on_stop is None:
            raise HTTPException(409, "this viewer wasn't started by lbd-view, so it can't stop itself; "
                                     "stop it where it was started")
        state.on_stop()
        return {"stopping": True, "pid": os.getpid()}


class RemindBody(_Body):
    choice: str


# ---- plugins (plan 30, 1c: plugin_state.py) --------------------------------------------------


class PluginCallBody(_Body):
    kind: str = Field(max_length=40)             # the manifest's kind of contribution: "commands", …
    name: str = Field(max_length=40)
    args: Dict[str, Any] = Field(default_factory=dict)
    call: Optional[int] = Field(None, ge=1)     # a number from POST /api/plugins/call-id: Stop can name the call
    screen: bool = False                         # asked by a plugin's own screen (lbd.call): it saves no files


class PluginStopBody(_Body):
    call: int = Field(ge=1)


PLUGIN_ICON_TYPES = {".svg": "image/svg+xml", ".png": "image/png"}   # a plugin's icons (the manifest's `icon`)
PLUGIN_ICON_MAX = 64 * 1024
# ---- plan 30e, lane 3e: a plugin's own screen (/plugin-ui/<id>/…; PluginScreen.tsx) ----
PLUGIN_SCREEN_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                       ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png",
                       ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp",
                       ".woff2": "font/woff2", ".json": "application/json"}
PLUGIN_SCREEN_MAX = 4 * 1024 * 1024


class ScreenOpenings:
    """Each opening of a plugin's screen (review 2 #2): a key of its own in
    /plugin-ui/<id>/<key>/, for that plugin only (a screen can't load another plugin's screen, nor
    an earlier opening's, under its key; another website can't guess one: review 30e #17), and a
    proof LBD writes into the first HTML file served under it (`with_proof`). The page hands its
    channel only to the document whose "hello" carries that proof (PluginScreen.tsx): a document
    loaded in its place, before or after its load event, never has it. The last KEEP openings are
    kept (a page may still load a screen's pictures)."""

    KEEP = 256

    def __init__(self) -> None:
        from collections import OrderedDict

        self._open: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
        self._lock = threading.Lock()

    def new(self, plugin_id: str) -> Dict[str, str]:
        key, proof = secrets.token_urlsafe(16), secrets.token_urlsafe(16)
        with self._lock:
            self._open[key] = {"plugin": plugin_id, "proof": proof, "served": False}
            while len(self._open) > self.KEEP:
                self._open.popitem(last=False)
        return {"screen": f"/plugin-ui/{plugin_id}/{key}/", "proof": proof}

    def plugin_of(self, key: str) -> Optional[str]:
        with self._lock:
            found = self._open.get(key)
        return found["plugin"] if found else None

    def proof_once(self, key: str) -> Optional[str]:
        """The opening's proof, for the first HTML file served under it; None after."""
        with self._lock:
            found = self._open.get(key)
            if found is None or found["served"]:
                return None
            found["served"] = True
            return found["proof"]


def with_proof(html: bytes, proof: str) -> bytes:
    """`html` with `<meta name="lbd-proof" content="…">` first (after a byte order mark and the
    doctype): LBD's lbd-screen.js reads it and says it in its "hello"."""
    bom = b"\xef\xbb\xbf" if html.startswith(b"\xef\xbb\xbf") else b""
    body = html[len(bom):]
    doctype = re.match(rb"\s*<!doctype[^>]*>", body, re.IGNORECASE)
    at = doctype.end() if doctype else 0
    return bom + body[:at] + f'<meta name="lbd-proof" content="{proof}">'.encode("ascii") + body[at:]


def plugin_screen_csp(base: str, plugin_id: str, key: str) -> str:
    """A plugin screen's security header: sandboxed (scripts only: a unique origin, so no cookies,
    storage or LBD's page), scripts, styles, pictures and fonts only from its own folder (and LBD's
    lbd-screen.js), no connection anywhere, no form, no frame, no other page framing it."""
    own = f"{base}/plugin-ui/{plugin_id}/{key}/"
    return (f"sandbox allow-scripts; default-src 'none'; script-src {own} {base}/plugin-ui/lbd-screen.js; "
            f"style-src {own} {base}/plugin-ui/lbd-screen.css 'unsafe-inline'; img-src {own} data:; font-src {own}; connect-src 'none'; "
            f"frame-src 'none'; worker-src 'none'; form-action 'none'; base-uri 'none'; frame-ancestors 'self'")


# LBD's script in a plugin's screen: `lbd.call(contribution, args)`, `lbd.selection()`,
# `lbd.toast(text)`, `lbd.theme()`, `lbd.context()`, `lbd.openWindow(page, {for, title})`,
# `lbd.setTitle(text)` (plan 35 §8), each a Promise answered by the page (PluginScreen.tsx) by
# postMessage; `lbd.on("theme", f)` hears the theme change, `lbd.on("file", f)` another file open on
# the page (plan 36). It sets LBD's colours as --lbd-… on the document (for lbd-screen.css), and tells
# the page of a press in the screen, so a window comes to the front wherever it is pressed. It says "hello" to the page that shows
# it, which hands this document a channel of its own (a MessagePort) once: every request and answer
# goes through it, so a page loaded in the screen's place later can't use it (review 30e #2).
PLUGIN_SCREEN_JS = """\
(function () {
  "use strict";
  if (window.lbd) return;
  var pending = {}, next = 1, listeners = {}, port = null, waiting = [];
  function ask(method, params) {
    return new Promise(function (resolve, reject) {
      var id = next++;
      pending[id] = { resolve: resolve, reject: reject };
      var m = { lbd: 1, id: id, method: method, params: params || {} };
      if (port) port.postMessage(m); else waiting.push(m);
    });
  }
  function colours(theme) {
    var root = document.documentElement;
    if (!theme || !theme.colors) return;
    Object.keys(theme.colors).forEach(function (name) { root.style.setProperty("--lbd-" + name, theme.colors[name]); });
    root.style.colorScheme = theme.scheme;
  }
  window.addEventListener("pointerdown", function () { if (port) port.postMessage({ lbd: 1, event: "press" }); }, true);
  function heard(e) {
    var m = e.data;
    if (!m || m.lbd !== 1) return;
    if (m.event === "theme") colours(m.data);
    if (m.event === "ping") { port.postMessage({ lbd: 1, event: "pong" }); return; }
    if (typeof m.event === "string") {
      (listeners[m.event] || []).forEach(function (f) { f(m.data); });
      return;
    }
    var p = pending[m.id];
    if (!p) return;
    delete pending[m.id];
    if (typeof m.error === "string") p.reject(new Error(m.error));
    else p.resolve(m.result);
  }
  window.addEventListener("message", function (e) {
    if (e.source !== window.parent || port) return;
    var m = e.data;
    if (!m || m.lbd !== 1 || m.event !== "port" || !e.ports || !e.ports[0]) return;
    port = e.ports[0];
    port.onmessage = heard;
    waiting.forEach(function (w) { port.postMessage(w); });
    waiting = [];
    ask("theme").then(colours, function () {});
  });
  // the proof LBD wrote into this opening's own document (review 2 #2): without it, no channel
  var proof = document.querySelector('meta[name="lbd-proof"]');
  window.parent.postMessage({ lbd: 1, method: "hello", proof: proof ? proof.getAttribute("content") : null }, "*");
  window.lbd = Object.freeze({
    call: function (contribution, args) { return ask("call", { contribution: contribution, args: args || {} }); },
    selection: function () { return ask("selection"); },
    toast: function (text) { return ask("toast", { text: String(text) }); },
    theme: function () { return ask("theme"); },
    context: function () { return ask("context"); },
    openWindow: function (page, options) {
      var o = options || {};
      return ask("openWindow", { page: String(page), "for": o["for"] === undefined ? null : o["for"], title: o.title });
    },
    setTitle: function (text) { return ask("setTitle", { text: text }); },
    on: function (event, f) { (listeners[event] = listeners[event] || []).push(f); }
  });
})();
"""

# LBD's look for a plugin's screen, if it links it (plan 36): text, buttons, fields, tables and links as
# on LBD's pages, light or dark (the colours: lbd-screen.js). Only elements, no classes to learn.
PLUGIN_SCREEN_CSS = """\
:root { --lbd-bg: #f5f6f8; --lbd-panel: #fff; --lbd-text: #1f2328; --lbd-muted: #5f6873; --lbd-border: #d0d5dc;
  --lbd-accent: #0063a0; --lbd-accent-text: #fff; --lbd-danger: #b42318; --lbd-warn: #8a5300; }
body { font: 14px/1.45 system-ui, sans-serif; margin: 14px 18px; background: var(--lbd-panel); color: var(--lbd-text); }
h1 { font-size: 18px; margin: 0 0 8px; }
h2 { font-size: 15px; margin: 18px 0 6px; }
a { color: var(--lbd-accent); }
small { color: var(--lbd-muted); }
button, input, select, textarea { font: inherit; color: var(--lbd-text); background: var(--lbd-panel);
  border: 1px solid var(--lbd-border); border-radius: 6px; padding: 5px 10px; box-sizing: border-box; max-width: 100%; }
button { cursor: pointer; }
button:hover:not(:disabled) { border-color: var(--lbd-accent); }
button[type="submit"], button.primary { background: var(--lbd-accent); border-color: var(--lbd-accent); color: var(--lbd-accent-text); }
button:disabled { opacity: 0.5; cursor: default; }
input[type="checkbox"], input[type="radio"] { padding: 0; accent-color: var(--lbd-accent); }
:focus-visible { outline: 2px solid var(--lbd-accent); outline-offset: 1px; }
table { border-collapse: collapse; }
th, td { text-align: left; padding: 4px 10px 4px 0; border-bottom: 1px solid var(--lbd-border); }
th { color: var(--lbd-muted); font-weight: 600; }
pre, output { display: block; padding: 8px 10px; border: 1px solid var(--lbd-border); border-radius: 6px; overflow-x: auto; }
pre, code { font-family: ui-monospace, Consolas, monospace; font-size: 12.5px; }
"""
# ---- end of lane 3e's part
# the viewer's icon, as the page's own (viewer/web/index.html), for a browser's GET /favicon.ico
FAVICON_SVG = ("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'><rect width='32' height='32' rx='6' "
               "fill='#0072B2'/><path d='M6 22 L12 14 L17 18 L26 8' stroke='white' stroke-width='3' fill='none' "
               "stroke-linecap='round' stroke-linejoin='round'/></svg>")
LIST_ALSO_MAX = 32          # /api/list?also=: the endings a plugin page's Files view lists besides LBD's
LIST_ENDING_MAX = 40


class PluginSettingsBody(_Body):
    values: Dict[str, Any]


class PluginMuteBody(_Body):
    muted: bool


class PluginAddBody(_Body):
    path: str
    # per plugin id the packages the page showed (`name==version`, a download with its
    # ` --hash=sha256:…`, plan 30f): a plugin whose packages differ now isn't added
    packages: Optional[Dict[str, List[str]]] = None
    # a file's checksum as the preview gave it: a file changed since it was shown isn't added
    sha256: Optional[str] = None


class PluginPreviewBody(_Body):
    path: str
    token: Optional[str] = Field(default=None, max_length=100)    # the page's name for this reading (its Stop)


class PluginPreviewStopBody(_Body):
    token: str = Field(max_length=100)


def native_plugin_file_dialog() -> Optional[str]:
    """The native "open file" dialog for a plugin's file (a wheel or a .lbdplugin bundle)."""
    fallback = "type or paste the file's path"
    if _dialog_backend() == "osascript":
        return _mac_dialog('POSIX path of (choose file with prompt "Choose a plugin file (.whl or .lbdplugin)")',
                           "file", fallback)
    return _tk_dialog(
        lambda fd, root: fd.askopenfilename(parent=root, title="Choose a plugin file",
                                            filetypes=[("Plugin files", "*.whl *.lbdplugin"), ("All files", "*")]),
        "file", fallback)


def native_pick_file_dialog(folder: Path) -> Optional[str]:
    """The native "open file" dialog for a file field of a plugin's form, starting in `folder`."""
    fallback = "type or paste the file's path"
    if _dialog_backend() == "osascript":
        return _mac_dialog(f'POSIX path of (choose file with prompt "Choose a file" '
                           f'default location (POSIX file {_applescript_string(str(folder))}))', "file", fallback)
    return _tk_dialog(
        lambda fd, root: fd.askopenfilename(parent=root, title="Choose a file", initialdir=str(folder),
                                            filetypes=[("All files", "*")]),
        "file", fallback)


def native_open_file_dialog(kinds: List[Tuple[str, List[str]]]) -> Optional[str]:
    """The native "open file" dialog of ☰ → Open a file… (plan 35 §1.1): `kinds` are its file
    types, [(title, ["*.lbd", ...])], the first one chosen at first. None if cancelled."""
    fallback = "type or paste the file's path"
    if _dialog_backend() == "osascript":
        return _mac_dialog('POSIX path of (choose file with prompt "Open a file in LBD Viewer")', "file", fallback)
    return _tk_dialog(
        lambda fd, root: fd.askopenfilename(parent=root, title="Open a file",
                                            filetypes=[(t, " ".join(p)) for t, p in kinds]),
        "file", fallback)


def open_file_kinds(state: AppState) -> List[Tuple[str, List[str]]]:
    """The kinds of file ☰ → Open a file… offers: LBD's data files first, then every kind a reader
    of a plugin that is on opens (its endings)."""
    kinds: List[Tuple[str, List[str]]] = [("LBD data files", ["*.lbd", "*.lbd.writing"])]
    if state.plugins.enabled:
        for p in state.plugins.listing()["plugins"]:
            if p["on"] and p["usable"] and p["manifest"] is not None:
                for r in (p["manifest"].get("contributions") or {}).get("readers") or []:
                    kinds.append((f"{r.get('title') or r['name']} ({p['name']})", [f"*{e}" for e in r.get("suffixes") or []]))
    return kinds


def add_plugin_routes(app: FastAPI, state: AppState) -> None:
    """The plugins: the list (with the revision the long poll's "plugins_changed" carries), on
    and off, settings, the page's generic call, adding a development folder, removing. With
    `--no-plugins` the list is empty and the rest is refused. Token-protected as every route."""

    @app.exception_handler(plugin_state.PluginRefused)
    async def _plugin_refused(request: Request, exc: plugin_state.PluginRefused):
        body = {"detail": str(exc), **({"problems": exc.problems} if exc.problems else {})}
        response = JSONResponse({**body, "cause": lbd.io.cause_of(exc)}, status_code=exc.status)
        if exc.status != 404:
            log.write("Error" if exc.status >= 500 else "Warning", body["detail"], cause=lbd.io.cause_of(exc),
                      where=_where(request))
        return response

    @app.get("/api/plugins")
    def plugins_list():
        """Every plugin found (one per id): its manifest, where it comes from, on or off, why it
        can't be used, its crashes; `enabled` false with --no-plugins."""
        listing = state.plugins.listing()
        for p in listing["plugins"]:                # its screen's files: under a key per opening (screen-opening)
            p["screen"] = f"/plugin-ui/{p['id']}/"
        if state.plugins.enabled and state.config.plugin_automations():
            state.automations.start()               # automations turned on before: looking again (plan 30e, 3e)
        return listing

    @app.post("/api/plugins/add")
    def plugins_add(body: PluginAddBody):
        """Add a plugin from its project folder (development), or from a wheel, a .lbdplugin
        bundle or a folder of wheels into LBD's plugin folder with the packages it needs (30f);
        off until turned on. {"added", "updated": {id: old version}, "refused": [{id, error}]}."""
        return state.plugins.add(body.path, body.packages, body.sha256)

    @app.post("/api/plugins/{plugin_id}/on")
    def plugins_on(plugin_id: str):
        return state.plugins.turn_on(plugin_id)

    @app.post("/api/plugins/{plugin_id}/off")
    def plugins_off(plugin_id: str):
        """Off: its process ends."""
        return state.plugins.turn_off(plugin_id)

    @app.get("/api/plugins/{plugin_id}/settings")
    def plugins_settings(plugin_id: str):
        """{"values", "notes", "schema"}: every setting's value (stored, else its default)."""
        return state.plugins.get_settings(plugin_id)

    @app.put("/api/plugins/{plugin_id}/settings")
    def plugins_settings_put(plugin_id: str, body: PluginSettingsBody):
        """Save some or all settings; a wrong value is refused with its name (`problems`)."""
        return state.plugins.put_settings(plugin_id, body.values)

    @app.post("/api/plugins/call-id")
    def plugins_call_id():
        """A call number for the next call, given before it so the page can Stop it: {"call"}."""
        return {"call": state.plugins.new_call_id()}

    @app.post("/api/plugins/{plugin_id}/call")
    def plugins_call(plugin_id: str, body: PluginCallBody):
        """Call one of the plugin's contributions with its parameters, in the plugin's own
        process: {"result": {value, warnings, call_id, seconds, plugin, version}}. `call`: a
        number from /api/plugins/call-id, to Stop the call while it runs."""
        # only the kinds a page calls, on files in your folders (review 30e #4, #5)
        plugin_jobs.check_page_call(state.plugins.get_on(plugin_id), body.kind, body.name, body.args, state.check_allowed)
        # a command, file action or action on files that runs long is listed in Jobs (plugin_jobs.py)
        # a screen's call (lbd.call, no user action) may not save summary files (review 2 #8)
        result = plugin_jobs.call(state.plugins, state.jobs, plugin_id, body.kind, body.name, body.args, call_id=body.call,
                                  **({"summaries": False} if body.screen else {}))
        # plan 30e, 3e: the files LBD wrote for it (a summary), a seed (kept before a value is replaced below)
        extras = result.extras() if hasattr(result, "extras") else {}
        # results to keep in a file and metadata changes are asked first (plan 30e, 3d: proposals)
        proposals: List[Dict[str, Any]] = []
        plugin_results.Proposals.refuse_from_display(state, result, plugin_id, body.kind, body.name)  # only those kinds ask
        if isinstance(result, plugin_host.Result) and body.kind in plugin_results.ASKING_KINDS:
            value, proposals = plugin_results.for_state(state).collect(state, result, plugin_id, body.kind, body.name,
                                                                      body.args, screen=body.screen)
            if value is not result.value:
                result = dataclasses.replace(result, value=value)
        if body.kind == "status_items" and isinstance(result, plugin_host.Result):   # its Count rules (plan 35 §18)
            state.status_counts.from_answer(state.plugins.get_on(plugin_id), body.name, result.value, result.call_id)
        # plan 35 §8: windows it asks to open (OpenWindow), opened by the page
        value, windows = plugin_windows.take(state, result, plugin_id, body.kind, body.name)
        if windows:
            result = dataclasses.replace(result, value=value)
        answer = {"result": jsonable({**plugin_state.result_json(result), **extras})}
        answer = {**answer, "windows": windows} if windows else answer
        return {**answer, "proposals": proposals} if proposals else answer

    @app.get("/api/plugins/status-counts")
    def plugins_status_counts():
        """The counts in the plugins' status items (plan 35 §18; plugin_counts.py): {"revision",
        "plugins": {id: {"items": {item: [{name, title, search, source, count, refused}]},
        "problems"}}}. LBD counts each rule's Library search over the whole Library; a new
        revision is told to every page (the long poll's "status_counts_changed")."""
        return state.status_counts.answer()

    # -- plan 30e (3b): converters and readers (plugin_files.py)

    @app.post("/api/convert/plan")
    def convert_plan(body: ConvertPlanBody):
        """What Convert to .lbd… would do with each file: the converters that take it (their
        parameters), why it can't be converted, whether it was converted before. Writes nothing."""
        paths = [state.check_allowed(p) for p in body.paths]
        to = state.check_allowed(body.to) if body.to else None
        return plugin_files.plan(state.plugins, state.library, paths, to)

    @app.post("/api/convert")
    def convert_files(body: ConvertBody):
        """Convert the files with one converter (`"<plugin id>:<name>"`) as a job (Jobs: progress,
        Stop): new .lbd files next to each (or in `to`), never over another file; a file converted
        before only if it is in `again`. Answers when the job ends: {job, files, text}."""
        paths = [state.check_allowed(p) for p in body.paths]
        to = state.check_allowed(body.to) if body.to else None
        if to is not None and not to.is_dir():
            raise HTTPException(400, f"{to} isn't a folder; choose the folder for the new files")
        return plugin_files.convert(state.plugins, state.jobs, state.library, paths, body.converter,
                                    body.parameters or {}, to, body.again, on_written=state.library.wrote)

    @app.post("/api/plugins/{plugin_id}/stop")
    def plugins_stop(plugin_id: str, body: PluginStopBody):
        """Stop the plugin's running call `call`: its cancel flag now, its process ended 5 s later
        if it goes on. The call answers 409 "stopped"."""
        return state.plugins.stop(plugin_id, body.call)

    @app.post("/api/plugins/{plugin_id}/screen-opening")
    def plugins_screen_opening(plugin_id: str):
        """A new opening of one of the plugin's screens (review 2 #2): {"screen": the folder its
        files are served from, /plugin-ui/<id>/<key>/, "proof": what its own document says in its
        hello}. Only while the plugin is on."""
        state.plugins.get_on(plugin_id)
        return state.screen_openings.new(plugin_id)

    @app.post("/api/plugins/{plugin_id}/screen-left")
    def plugins_screen_left(plugin_id: str, body: Dict[str, Any] = Body(...)):
        """A screen loaded another page in its own place (PluginScreen.tsx noticed it and closed
        the screen, review 30e #2): written as a Warning in the plugin's log, like undeclared
        internet use. {"text": what the page says}."""
        found = state.plugins.get(plugin_id)
        page = next((p for p in found.manifest.contributions.pages if p.name == body.get("page")), None) \
            if found.manifest is not None else None
        what = f'its screen "{page.title}"' if page is not None else "its own screen"
        text = (f"{found.name} {found.version} left {what}: it loaded another page in its place, which could send "
                f"what the screen was shown elsewhere. LBD closed the screen; open it again to use it, and tell the "
                f"plugin's author if it happens again.")
        state.plugins.logs.lbd_line(found.id, found.version, None, "Warning", text)
        return {"text": text}

    @app.get("/api/plugins/{plugin_id}/icon")
    def plugins_icon(plugin_id: str, kind: str = Query(""), name: str = Query("")):
        """The icon of a plugin's view or page (`kind`, `name`; none: the plugin's own), an SVG or
        PNG in its package, at most 64 KB (plan 30d, 2c: the bars draw it). A view's or page's only
        while it is on; the plugin's own also while it is off (Settings' list shows it, plan 35 §4):
        a file of its package, read as it is, so no code of the plugin runs."""
        found = state.plugins.get_on(plugin_id) if kind else state.plugins.get(plugin_id)
        manifest = found.manifest
        if manifest is None:
            raise HTTPException(404, f"{found.name}'s manifest couldn't be read, so it names no icon")
        try:
            icon = getattr(manifest.contribution(kind, name), "icon", None) if kind else manifest.icon
        except KeyError:
            raise HTTPException(404, f"{found.name} has no {kind} named {name!r}") from None
        if not icon:
            raise HTTPException(404, f"{found.name}'s {name or 'manifest'} names no icon")
        folder = Path(found.where).parent.resolve()
        path = (folder / icon).resolve()
        suffix = path.suffix.lower()
        if folder not in path.parents or suffix not in PLUGIN_ICON_TYPES or not path.is_file():
            raise HTTPException(404, f"{found.name}'s icon {icon!r} isn't an SVG or PNG file in its package; "
                                     f"the plugin's author can fix its manifest (it is shown as a letter meanwhile)")
        if path.stat().st_size > PLUGIN_ICON_MAX:                  # its size first: a large file is never read
            raise HTTPException(400, f"{found.name}'s icon {icon!r} is larger than 64 KB; it is shown as a letter")
        data = path.read_bytes()
        if len(data) > PLUGIN_ICON_MAX:                           # grew since
            raise HTTPException(400, f"{found.name}'s icon {icon!r} is larger than 64 KB; it is shown as a letter")
        # a plugin's SVG is a picture, never a page: no scripts, no other type guessed
        return Response(data, media_type=PLUGIN_ICON_TYPES[suffix],
                        headers={"Content-Security-Policy": "sandbox; default-src 'none'; style-src 'unsafe-inline'",
                                 "X-Content-Type-Options": "nosniff"})

    @app.delete("/api/plugins/{plugin_id}")
    def plugins_remove(plugin_id: str, settings: bool = Query(False)):
        """Remove a plugin (its folder, its log); `settings=true`: its settings file too."""
        return state.plugins.remove(plugin_id, settings=settings)

    # -- Settings → Plugins (plan 30d, 2b)

    @app.post("/api/plugins/pick-folder")
    def plugins_pick_folder():
        """The native folder dialog, to choose a plugin's project folder: {"path": null} if cancelled."""
        return {"path": native_folder_dialog("Choose a plugin's project folder")}

    @app.post("/api/plugins/pick-file")
    def plugins_pick_file():
        """The native file dialog, to choose a plugin's file (.whl, .lbdplugin): {"path": null} if cancelled."""
        return {"path": native_plugin_file_dialog()}

    @app.post("/api/plugins/preview")
    def plugins_preview(body: PluginPreviewBody):
        """What adding the folder would add, read from its manifests: nothing is added or run.
        `token`: the page's name for this reading, for its Stop."""
        return state.plugins.preview(body.path, body.token)

    @app.post("/api/plugins/preview-stop")
    def plugins_preview_stop(body: PluginPreviewStopBody):
        """The Add dialog's Stop while it reads a file: that reading ends, no other page's. {"stopped": n}."""
        return state.plugins.stop_preview(body.token)

    @app.get("/api/plugins/tools")
    def plugins_tools():
        """Settings → Plugins: {"path", "size"} of the tools for adding plugins (a Python and
        `uv`'s downloads, `<local data>/plugin-tools`), which may be deleted."""
        return state.plugins.tools_space()

    @app.post("/api/plugins/start-without")
    def plugins_start_without():
        """Start without plugins: until the viewer stops, as `lbd-view --no-plugins`."""
        return state.plugins.start_without()

    @app.post("/api/plugins/{plugin_id}/check")
    def plugins_check(plugin_id: str):
        return state.plugins.check(plugin_id)

    @app.post("/api/plugins/{plugin_id}/mute")
    def plugins_mute(plugin_id: str, body: PluginMuteBody):
        """The crash question's Don't ask again for this plugin, set (`muted` true) or undone."""
        return state.plugins.set_muted(plugin_id, body.muted)

    @app.post("/api/plugins/{plugin_id}/save-as-file")
    def plugins_save_as_file(plugin_id: str):
        """Save as file… (plan 35 §19a.3): the plugin as installed, with its packages, as a
        `.lbdplugin` bundle where the system's Save dialog says. {"path": null} if cancelled;
        else {"path", "wheels", "size"}. Only a plugin in LBD's plugin folder (409 otherwise)."""
        found = state.plugins.get(plugin_id)
        blocked = state.plugins.save_blocked(found)
        if blocked:
            raise plugin_state.PluginRefused(f"{found.name} can't be saved as a file: {blocked}.", status=409)
        chosen = native_save_dialog(Path.home(), state.plugins.save_name(plugin_id), "lbdplugin",
                                    f"Save {found.name} as a file", "saving a plugin as a file needs the system's Save dialog")
        if chosen is None:
            return {"path": None}
        return state.plugins.save_as_file(plugin_id, Path(chosen))

    @app.post("/api/plugins/pick-setting-file")
    def plugins_pick_setting_file():
        """A file field of a plugin's form (`x-lbd-kind = "file"`), its Choose… button: the system's
        Open dialog, starting in your first folder. {"path": null} if cancelled; 501 where there is
        no dialog (the path is typed instead)."""
        roots = [Path(r) for r in state.config.settings()["roots"]]
        start = next((r for r in roots if r.is_dir()), Path.home())
        return {"path": native_pick_file_dialog(start)}


def add_plugin_library_routes(app: FastAPI, state: AppState) -> None:
    """Plan 30e, 3d: the Library's columns from plugins (plugin_library.py). Token-protected as
    every route."""

    @app.get("/api/library/plugin-columns")
    def library_plugin_columns():
        """The columns the plugins that are on offer (`available`), those chosen and shown (with
        their widths), and a note for each chosen column that isn't shown (its plugin off or gone)."""
        return plugin_library.answer(state)

    @app.put("/api/library/plugin-columns")
    def library_plugin_columns_put(body: Dict[str, Any] = Body(...)):
        """Choose the columns from plugins: {"columns": [{"id", "width"}]}, in order (after LBD's
        own). Chosen columns not offered now are kept (they come back with their plugin)."""
        try:
            plugin_library.for_state(state).choose(body.get("columns"))
        except ValueError as e:                 # ConfigError too: what is wrong, in words
            raise HTTPException(400, str(e))
        return plugin_library.answer(state)


def add_plugin_keys_routes(app: FastAPI, state: AppState) -> None:
    """Plan 35 §1: the keys the user gives to plugins' functions (plugin_keys.py). Token-protected
    as every route."""

    @app.get("/api/plugin-keys")
    def plugin_keys_get():
        """The keys given to plugins' functions, and those just dropped (said once)."""
        return plugin_keys.answer(state)

    @app.put("/api/plugin-keys")
    def plugin_keys_put(body: Dict[str, Any] = Body(...)):
        """{"plugin", "function", "key"}: give the function that key; "key": null takes it away."""
        return plugin_keys.set_key(state, body.get("plugin"), body.get("function"), body.get("key"))


class ProposalAnswerBody(_Body):
    keys: Optional[List[str]] = None             # a metadata proposal: the ticked keys (None: every one)


class EarlierBody(_Body):
    path: str
    number: int                              # which earlier version (GET /api/file/earlier)
    version: Optional[str] = None            # the file's version the page shows: another is refused


class PluginPartBody(_Body):
    path: str
    plugin: str = Field(max_length=80)
    group: Optional[str] = None                 # only this set of results in it (None: the whole part)
    version: Optional[str] = None               # the file's version the page showed: a changed file is refused


def add_plugin_results_routes(app: FastAPI, state: AppState) -> None:
    """Plan 30e, 3d: a plugin's results kept in a file (`/plugins/<plugin-id>/`) and its metadata
    proposals (plugin_results.py): written only by these routes, after the user confirmed."""

    def _writing_refused(e: Exception) -> HTTPException:
        if isinstance(e, PageError):
            return HTTPException(409, str(e))
        if isinstance(e, files.DataEditError):
            return HTTPException(409, str(e))
        if isinstance(e, lbd.LBDError):
            return HTTPException(409, f"{e} Nothing was written.")
        if isinstance(e, FileNotFoundError):
            return HTTPException(404, f"{e}; nothing was written")
        if isinstance(e, OSError):
            return HTTPException(409, f"the file couldn't be changed ({e}); nothing was written")
        return HTTPException(400, str(e))

    @app.post("/api/plugins/proposals/{proposal_id}")
    def plugins_proposal_apply(proposal_id: int, body: ProposalAnswerBody):
        """Write a proposal the page showed (results into the file, or the ticked metadata `keys`),
        if the file is still the version it was shown with: {"path", "written", "plugin"}."""
        try:
            return plugin_results.for_state(state).apply(state, proposal_id, body.keys)
        except LookupError as e:
            raise HTTPException(404, str(e)) from None
        except (plugin_results.Refused, PageError, files.DataEditError, lbd.LBDError, OSError) as e:
            raise _writing_refused(e) from None

    @app.delete("/api/plugins/proposals/{proposal_id}")
    def plugins_proposal_drop(proposal_id: int):
        """The user didn't want it: nothing is written. {"dropped": whether it was waiting}."""
        return {"dropped": plugin_results.for_state(state).drop(proposal_id)}

    @app.get("/api/file/plugin-parts")
    def file_plugin_parts(path: str = Query(...)):
        """The plugins' parts of a data file (`/plugins/<plugin-id>/`), without their data, and the
        file's version (Remove sends it back): {"parts": [{plugin, version, written, from,
        contents, sets}], "version"}."""
        p = state.check_allowed(path)
        if not p.is_file():
            raise HTTPException(404, f"file not found: {p}")
        if scan.is_writing(p.name) or p.suffix.lower() != ".lbd":
            return {"parts": [], "version": None}      # only a finished .lbd keeps plugins' results
        try:
            return {"parts": plugin_results.parts_named(state, p), "version": file_version(p)}
        except OSError as e:
            raise HTTPException(409, f"{p.name} couldn't be read ({e})") from None

    @app.post("/api/file/plugin-parts/remove")
    def file_plugin_parts_remove(body: PluginPartBody):
        """Delete one plugin's part of a file, or one set of results in it (the file's details: Remove);
        nothing else changes."""
        p = state.check_allowed(body.path)
        refuse_writing(p, "change")
        try:
            plugin_results.remove(state, p, body.plugin, body.version, body.group)
        except (plugin_results.Refused, PageError, files.DataEditError, lbd.LBDError, OSError) as e:
            raise _writing_refused(e) from None
        return {"parts": plugin_results.parts_named(state, p), "version": file_version(p)}


def add_earlier_routes(app: FastAPI, state: AppState) -> None:
    """Earlier versions of what LBD Viewer replaced or removed in a data file (earlier.py): listed, and brought back."""
    from . import earlier

    earlier.keep_in(state.kept)

    def ident_of(p: Path) -> Optional[str]:
        try:
            return lbd.info(p).id
        except Exception:                    # noqa: BLE001 - unreadable now: found by its path
            return None

    def answer(p: Path) -> Dict[str, Any]:
        return {"versions": earlier.listed(p, ident_of(p)), "version": file_version(p)}

    @app.get("/api/file/earlier")
    def file_earlier(path: str = Query(...)):
        """What can be brought back: {"versions": [{number, kind, title, name, text, done, kept}], the newest first, "version"}."""
        p = state.check_allowed(path)
        if not p.is_file() or scan.is_writing(p.name) or p.suffix.lower() != ".lbd":
            return {"versions": [], "version": None}
        return answer(p)

    @app.post("/api/file/earlier/back")
    def file_earlier_back(body: EarlierBody):
        """Put an earlier version back; what it replaces becomes an earlier version too."""
        p = state.check_allowed(body.path)
        refuse_writing(p, "change")
        v = state.kept.version(p, ident_of(p), body.number)
        if v is None:
            raise HTTPException(404, "this earlier version isn't kept any more (the newest 20 of a file are, for 90 days)")
        try:
            state.pages.check_unlocked(str(p))
            if v["kind"] == "labels":
                library_labels.put_back(state.library, str(p), earlier.labels_of(v["body"]))
                state.pages.broadcast("labels_changed", paths=None)
            else:
                files.edit_data_file(p, earlier.put_back(v["kind"], v["name"], v["body"]),
                                     state.config.settings()["library"]["data_file_edits"], expect=body.version, done="an earlier version brought back")
                plugin_results._refresh(state, p)
        except (PageError, files.DataEditError, labels.LabelsError, lbd.LBDError, OSError, KeyError) as e:
            raise HTTPException(409, str(e.args[0]) if isinstance(e, KeyError) and e.args else str(e)) from None
        log.write("Info", f"an earlier version of {p.name} was brought back: {v['text']}")
        return answer(p)


def add_update_routes(app: FastAPI, state: AppState) -> None:
    """The check for a new version (updates.py): what is known, a check by hand, the reminder's
    choice. Only the page that passes claim=true can get the reminder, and only once per start."""

    @app.get("/api/updates")
    def updates_state(claim: bool = False):
        remind = state.updates.claim_reminder() if claim else False
        return {**state.updates.state(), "remind": remind}

    @app.post("/api/updates/check")
    def updates_check():
        try:
            return {**state.updates.check_now(), "remind": False}
        except CheckError as e:
            raise HTTPException(502, f"Couldn't check for a new version: {e}.") from None

    @app.post("/api/updates/remind")
    def updates_remind(body: RemindBody):
        try:
            return {**state.updates.remind(body.choice), "remind": False}
        except ValueError as e:
            raise HTTPException(400, str(e)) from None


_LONG_POLL = re.compile(r"^/api/pages/(poll|[^/]+/next)$")


class _LongPollDisconnect:
    """The long polls learn at once that their connection dropped (F-2008: a killed or crashed
    browser stayed a live page for 40–65 s). The `guard` middleware is a BaseHTTPMiddleware, and
    under one `request.is_disconnected()` never sees the client go. This plain ASGI layer sits
    outside it: for a long poll it reads the request, then watches the connection and sets
    `scope["lbd.dropped"]` (an asyncio.Event) when it drops; `_dropped` reads that."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not _LONG_POLL.match(scope.get("path", "")):
            return await self.app(scope, receive, send)
        dropped = asyncio.Event()
        scope["lbd.dropped"] = dropped
        body, more = [], True
        while more:                                   # the request (a poll's body is small)
            message = await receive()
            if message["type"] != "http.request":
                dropped.set()
                break
            body.append(message.get("body", b""))
            more = message.get("more_body", False)

        async def watch():
            while (await receive())["type"] != "http.disconnect":
                pass
            dropped.set()

        watcher = None if dropped.is_set() else asyncio.ensure_future(watch())
        given = False

        async def receive_after():
            nonlocal given
            if not given:
                given = True
                return {"type": "http.request", "body": b"".join(body), "more_body": False}
            await dropped.wait()
            return {"type": "http.disconnect"}

        try:
            await self.app(scope, receive_after, send)
        finally:
            if watcher is not None:
                watcher.cancel()


async def _dropped(request: Request) -> bool:
    """Whether a long poll's connection dropped (see _LongPollDisconnect)."""
    event = request.scope.get("lbd.dropped")
    return event.is_set() if event is not None else await request.is_disconnected()


# The page's security header (Content-Security-Policy): the page runs only the viewer's own
# scripts, from this server (none written into the page, none from elsewhere: the viewer works
# offline), and talks only to this server. Inline styles stay allowed (React's style attributes,
# the stopped page's banner); pictures may also be data: (the page's icon) and blob: URLs (figures,
# previews, exports made in the page). Nothing may be framed from elsewhere, nor frame the page.
# `frame-src 'self'`: a frame in the page shows only this server's addresses. This is what keeps
# a plugin's screen (an <iframe>, PluginScreen.tsx) from loading another site in its place and so
# carrying what it was shown there (review 2 #3): keep it when changing this header.
UI_CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
          "font-src 'self' data:; connect-src 'self'; frame-src 'self'; object-src 'none'; base-uri 'self'; "
          "form-action 'self'; frame-ancestors 'self'")


class _UiFiles(StaticFiles):
    """The built web UI. Its page (index.html) is checked again on every load, so a browser never
    keeps showing an older viewer after an update; the scripts it names have a content hash in
    their file names, so they may be kept. Every answer carries the page's security header (UI_CSP)."""

    async def get_response(self, path: str, scope):
        response = await super().get_response(path, scope)
        if not path.replace("\\", "/").startswith("assets/"):
            response.headers["Cache-Control"] = "no-cache"
        response.headers["Content-Security-Policy"] = UI_CSP
        return response


# ---- app ---------------------------------------------------------------------------------


def apply_memory(settings: Dict[str, Any]) -> None:
    """The memory settings (GB, None: no reserve / no maximum) in effect for every Explore tab."""
    gb = lambda x: None if x is None else int(float(x) * memory.GB)   # noqa: E731
    memory.configure(gb(settings.get("reserve_gb")), gb(settings.get("maximum_gb")))


def memory_now() -> Dict[str, Any]:
    """This computer's memory and the room the viewer has now, for the settings page (GB)."""
    m = memory.shared().memory
    try:
        total, available = m._system()
    except Exception:                                   # psutil missing or failing: say so
        return {"total_gb": None, "reserve_now_gb": None, "room_gb": None}
    return {"total_gb": round(total / memory.GB, 1), "reserve_now_gb": round(m.reserve() / memory.GB, 1),
            "room_gb": round(m.room() / memory.GB, 1)}


def create_app(state: AppState) -> FastAPI:
    app = FastAPI(title="LBD Viewer", version=VERSION, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.lbd = state
    cfg = state.config
    # notes on a file's older parts say what to do in the viewer's words (Save view), not Python's (R-9)
    lbd.io.OLDER_PART_WORDS = "viewer"
    # what the viewer saves names it: "python lbd 3.1.1 (LBD Viewer 3.1.1)" (plan 33 item 4)
    lbd.io.set_program_note(f"LBD Viewer {VERSION_SHOWN}")
    # LBD's log (log.py): set up first, so everything from here on is in it
    viewer_log(cfg.dir)
    log.write("Info", f"LBD Viewer {VERSION_SHOWN} started" + (f" (port {state.port})" if getattr(state, "port", None) else "")
              + f"; Python {sys.version.split()[0]} on {sys.platform}")
    try:
        settings_now = cfg.settings()
        log.write("Info", f"settings read from {cfg.dir}; folders: {len(settings_now['roots'])}")
        apply_memory(settings_now["memory"])
    except ConfigError as e:
        log.write("Warning", f"settings in {cfg.dir} refused: {e}", cause=lbd.io.cause_of(e))

    # summaries of maps and curves bigger than memory (summaries.py): temporary files next to the
    # database while they are shown; leftovers deleted now (20.19)
    summaries.configure(catalog_dir(cfg.dir) / "summaries")
    # results of plugins that aren't saved in their file: kept on this computer until they are (plan 39)
    from . import analysis_tab

    analysis_tab.store().keep_in(state.kept)
    # files being written that Recover made .lbd files (old path -> new): /api/changes says so as
    # for a finished measurement, so an open tab keeps its view as it is (F-1207)
    recovered: Dict[str, str] = {}

    @app.middleware("http")
    async def guard(request: Request, call_next):
        _SEEN.set({})                                    # where this request's messages are seen (log.py)
        if state.check_host:
            host = (request.headers.get("host") or "").split(":")[0]
            if host not in ("127.0.0.1", "localhost"):
                return JSONResponse({"detail": "bad host"}, status_code=403)
        if request.url.path.startswith("/api/"):
            # compared as bytes: a header with other than ASCII is just a wrong token (F-400)
            given = request.headers.get("x-lbd-token", "").encode("utf-8", "surrogateescape")
            if not secrets.compare_digest(given, state.token.encode("utf-8")):
                return JSONResponse({"detail": "missing or wrong session token; reopen the viewer"}, status_code=403)
            if "\x00" in request.url.path or b"%00" in request.scope.get("query_string", b""):
                return JSONResponse({"detail": NUL_TEXT}, status_code=400)
        if request.headers.get("x-lbd-try-anyway") == "1":
            # "Try anyway" (20.7, 20.9): this request may read more than the free memory
            with memory.permitted():
                response = await call_next(request)
        else:
            response = await call_next(request)
        if state.log_refused and 400 <= response.status_code < 500:
            response = await _log_refused(request, response)
        return response

    app.add_middleware(_LongPollDisconnect)          # outside the guard: it sees the real connection

    async def _log_refused(request: Request, response):
        """`--dev`: a refused request in the viewer's log, with its URL and the answer's text (the
        body is read and given back unchanged)."""
        body = b"".join([chunk async for chunk in response.body_iterator])
        viewer_log(state.config.dir)
        logging.getLogger("lbd_viewer").warning("refused %s %s: %d %s", request.method, request.url.path
                                                + (f"?{request.url.query}" if request.url.query else ""),
                                                response.status_code, body[:500].decode("utf-8", "replace"))
        return Response(content=body, status_code=response.status_code, headers=dict(response.headers),
                        media_type=response.media_type)

    # Every refused request answers with the message's cause (plan 30 §3d.2: your action, your file,
    # the computer, a bug in LBD), set where it was raised, and is a line in LBD's log (log.py) with
    # where it was seen. The words of each message stay as they are.
    def _answer(request: Request, exc: BaseException, status: int, body: Dict[str, Any],
                cause: Optional[str] = None, level: Optional[str] = "auto") -> JSONResponse:
        cause = cause or lbd.io.cause_of(exc)
        if level == "auto":
            level = "Error" if cause in (lbd.io.LBD_BUG, lbd.io.THE_COMPUTER) else "Warning"
        if level:
            log.write(level, body["detail"], cause=cause, where=_where(request),
                      exc=exc if cause == lbd.io.LBD_BUG else None)
        return JSONResponse({**body, "cause": cause}, status_code=status)

    @app.exception_handler(lbd.LBDError)
    async def _lbd_error(request: Request, exc: lbd.LBDError):
        return _answer(request, exc, 400, {"detail": str(exc)})

    @app.exception_handler(IndexBusy)
    async def _index_busy(request: Request, exc: IndexBusy):
        # another program holds the Library index: kept as it is, said; the next request tries again
        return _answer(request, exc, 503, {"detail": str(exc)}, cause=lbd.io.THE_COMPUTER)

    def _with_problems(exc: Exception) -> Dict[str, Any]:
        """The answer of a refused setting: its text, and each problem with the setting's path (an
        editor marks its place, plan 20a §11.12)."""
        problems = getattr(exc, "problems", None)
        return {"detail": str(exc), **({"problems": problems} if problems else {})}

    @app.exception_handler(rnd.RenderError)
    async def _render_error(request: Request, exc: rnd.RenderError):
        return _answer(request, exc, 400, _with_problems(exc))

    @app.exception_handler(ConfigError)
    async def _config_error(request: Request, exc: ConfigError):
        return _answer(request, exc, 400, {"detail": str(exc)})

    @app.exception_handler(StyleError)
    async def _style_error(request: Request, exc: StyleError):
        return _answer(request, exc, 400, _with_problems(exc))

    @app.exception_handler(HTTPException)
    async def _refused(request: Request, exc: HTTPException):
        # a request the viewer refuses in words: about what you asked (4xx), or this computer (5xx:
        # no dialog on this system, GitHub not reached). "Not found" answers aren't written: pages
        # ask for things that may be gone (a closed Explore view, a file moved meanwhile).
        cause = lbd.io.THE_COMPUTER if exc.status_code >= 500 else lbd.io.YOUR_ACTION
        if isinstance(exc.detail, str):
            response = _answer(request, exc, exc.status_code, {"detail": exc.detail}, cause=cause,
                               level=None if exc.status_code == 404 else "auto")
        else:
            response = JSONResponse({"detail": exc.detail, "cause": cause}, status_code=exc.status_code)
        response.headers.update(exc.headers or {})
        return response

    @app.exception_handler(Exception)
    async def _unexpected(request: Request, exc: Exception):
        # A bug: say so plainly, with what was being done and where the details are; the page
        # keeps its last picture and settings, so whatever caused it can be changed back.
        path = request.url.path
        doing = next((what for end, what in UNEXPECTED_DOING if path.endswith(end)), "answering the page")
        log_file = viewer_log(state.config.dir)
        log.write("Error", f"unexpected error on {request.method} {path}", cause=lbd.io.LBD_BUG,
                  where=_where(request), exc=exc)
        return JSONResponse({"detail": f"An unexpected error while {doing}: {type(exc).__name__}: {exc}. "
                                       f"This is a bug; the details are in {log_file}.", "cause": lbd.io.LBD_BUG},
                            status_code=500)

    @app.exception_handler(MemoryError)
    async def _out_of_memory(request: Request, exc: MemoryError):
        # data larger than the memory free (plan 19, 19.7): said, not a crash or "a bug"
        free = memory.shared().memory.available() / memory.GB
        return _answer(request, exc, 400, {
            "detail": f"This needs more memory than this computer has free ({free:.1f} GB): {exc}. "
                      "Close other programs and try again, choose a smaller part (a slider, "
                      "a zoom), or read the file in a script with lbd.open (it reads by part)."}, cause=lbd.io.THE_COMPUTER)

    @app.exception_handler(AskFirst)
    async def _ask_first(request: Request, exc: AskFirst):
        # more than the free memory (20.7, 20.9): the page asks Try anyway / Cancel, and sends the
        # request again with the X-LBD-Try-Anyway header (a question, not a line in the log)
        return _answer(request, exc, 409, {"detail": str(exc), "ask": {"need": exc.need, "free": exc.free}}, level=None)

    @app.exception_handler(ExploreError)
    async def _explore_error(request: Request, exc: ExploreError):
        # a session closed while this request used it: like an unknown session, the page reopens it;
        # `again`: the page offers Try again (preparing large data was cancelled, 20.19)
        body = {"detail": str(exc), **({"again": True} if getattr(exc, "again", False) else {})}
        closed = isinstance(exc, ExploreClosed)
        return _answer(request, exc, 404 if closed else 400, body, level=None if closed else "auto")

    @app.exception_handler(workers.TaskTimeout)
    async def _too_long(request: Request, exc: workers.TaskTimeout):
        # a figure stopped after RENDER_LIMIT (F-208): the viewer stays usable, the page says why
        return _answer(request, exc, 400, {
            "detail": f"This took too long to draw (more than {exc.limit:g} s): {exc.what}. A setting "
                      "may ask for a great deal of drawing (very many ticks, bins or points): change "
                      "it back, or choose a smaller part, and try again."})

    @app.exception_handler(workers.PoolBusy)
    async def _busy(request: Request, exc: workers.PoolBusy):
        return _answer(request, exc, 503, {
            "detail": f"The viewer was busy drawing other figures for more than {exc.limit:g} s, so "
                      f"{exc.what} wasn't drawn; try again in a moment."})

    @app.exception_handler(workers.WorkerError)
    async def _worker_stopped(request: Request, exc: workers.WorkerError):
        # the drawing process ended by itself (out of memory, a crash in a library), or the viewer stops
        log_file = viewer_log(state.config.dir)
        if isinstance(exc, workers.WorkerCrashed):
            text = (f"Drawing {exc.what} stopped unexpectedly: its process ended (exit code {exc.exitcode}). With "
                    "large data it may have run out of memory: choose a smaller part or close other programs, and "
                    f"try again. If it happens again, it is a bug; the details are in {log_file}.")
        else:
            text = f"Couldn't draw: {exc}. Try again; the details are in {log_file}."
        log.write("Error", f"worker error on {request.method} {request.url.path}: {text}", cause=lbd.io.cause_of(exc),
                  where=_where(request), exc=exc)
        return JSONResponse({"detail": text, "cause": lbd.io.cause_of(exc)}, status_code=500)

    @app.exception_handler(images.ImageError)
    async def _image_error(request: Request, exc: images.ImageError):
        return _answer(request, exc, 400, {"detail": str(exc)})

    @app.exception_handler(FileNotFoundError)
    async def _not_found(request: Request, exc: FileNotFoundError):
        return _answer(request, exc, 404, {"detail": f"not found: {exc}"},
                       cause=getattr(exc, "cause", None) or lbd.io.THE_COMPUTER, level=None)

    @app.exception_handler(OSError)
    async def _os_error(request: Request, exc: OSError):
        if isinstance(exc, lbd.LBDError):      # lbd.LBDFileError: its words say what happened (plan 24)
            return _answer(request, exc, 400, {"detail": str(exc)})
        return _answer(request, exc, 400, {"detail": f"can't read: {exc}"}, cause=lbd.io.THE_COMPUTER)

    # -- plugins: failures and the crash question (plan 30, 1b; plugin_host.py) ---------------------
    # A plugin's failure is the plugin's (cause "a plugin"), never "a bug in LBD": its words name the
    # plugin, its version and the contribution; the answer says which plugin and call (Show in Output
    # filters the plugin's log to it) and the crash question to show. The host is `state.plugin_host`,
    # or the one the viewer's plugins make (`state.plugins`, 1c); its questions go to every page.

    def _plugin_host() -> Optional[plugin_host.PluginHost]:
        host = getattr(state, "plugin_host", None)
        plugins = getattr(state, "plugins", None)
        return host if host is not None else getattr(plugins, "_host", None)

    if getattr(state, "plugins", None) is not None and getattr(state.plugins, "host_factory", 0) is None:
        def _told_host(plugins: Any) -> plugin_host.PluginHost:
            host = plugin_host.PluginHost(plugins, viewer_port=getattr(state, "port", None))   # review 30h #2
            host.tell(state.pages.broadcast)
            return host

        state.plugins.host_factory = _told_host
    plugin_draw.attach(getattr(state, "plugins", None))     # plugins' drawing parts (plan 30, 3c)

    @app.exception_handler(plugin_host.PluginFailure)
    async def _plugin_failure(request: Request, exc: plugin_host.PluginFailure):
        # stopped, or busy (not now: try again): 409 with cause your action, not logged as a failure
        # said once (plan 30h, finding 6): a failure the plugin's log has (LBD's line about its call)
        # isn't written in viewer.log too; one raised outside a call (a clash, an answer checked
        # after it) is written here
        stopped = isinstance(exc, (plugin_host.PluginStopped, plugin_host.PluginBusy))
        level = None if stopped or exc.in_plugin_log else ("Warning" if exc.kind == "error" else "Error")
        left = {"left": exc.left} if getattr(exc, "left", None) else {}     # an export's temporary file (30e #13)
        return _answer(request, exc, 409 if stopped else 400, {"detail": str(exc), **exc.page(), **left}, level=level)

    @app.post("/api/plugins/{plugin_id}/crash")
    def plugin_crash_answer(plugin_id: str, body: Dict[str, Any]):
        """The answer to "<plugin> stopped working": `{"question": id, "keep_on": bool,
        "dont_ask_again": bool}` (Don't ask again for this plugin: a mute, undone in Settings → Plugins)."""
        question, keep_on, mute = body.get("question"), body.get("keep_on"), body.get("dont_ask_again", False)
        if not isinstance(question, int) or not isinstance(keep_on, bool) or not isinstance(mute, bool):
            raise HTTPException(400, 'give {"question": <its number>, "keep_on": true or false, "dont_ask_again": true or false}')
        host = _plugin_host()
        asked = [q for q in host.questions.pending() if q.id == question] if host is not None else []
        try:
            if not asked or asked[0].plugin != plugin_id:
                raise KeyError(question)
            host.questions.answer(question, keep_on=keep_on, dont_ask_again=mute)
        except KeyError:
            raise HTTPException(404, f"the question {question} about {plugin_id} was already answered") from None
        return {"plugin": plugin_id, "kept_on": keep_on, "muted": mute}

    # -- app state

    # ping and heartbeat run on the event loop, not in a worker thread: busy threads (many slow
    # requests at once) never hold up a page saying it is there (F-208)
    @app.get("/api/ping")
    async def ping():
        return {"app": "lbd-viewer", "version": VERSION, "pid": os.getpid()}

    @app.post("/api/heartbeat")
    async def heartbeat():
        state.last_heartbeat = time.monotonic()
        return {"ok": True}

    # -- LBD's log and the Output panel (log.py, plan 30 §3b, §3d.3)

    @app.get("/api/output")
    async def output(request: Request, view: str = "all", after: Optional[str] = None, wait: float = 0.0):
        """The log's lines of a view (a filter by cause), in time order, with the views to choose
        from (the panel takes them from here, so a plugin's view needs no page work). With `after`
        (a line's id) only the newer ones; with `wait` (seconds, at most 25) a long poll: it answers
        when a line is written, or empty after `wait`."""
        plugin_views, plugin_files = await run_in_threadpool(_plugin_logs)
        if view not in log.VIEW_IDS and view not in plugin_files:
            known = [*log.VIEW_IDS, *plugin_files]
            raise HTTPException(400, f"unknown view {view!r}; the views: {', '.join(known)}")
        path = viewer_log(cfg.dir)
        start, until = log.written(), time.monotonic() + min(max(wait, 0.0), 25.0)
        lines = await run_in_threadpool(log.read, path, after, view, plugin_files)
        while not lines and after and time.monotonic() < until and not await _dropped(request):
            await asyncio.sleep(0.25)
            if log.written() != start:
                start = log.written()
                plugin_views, plugin_files = await run_in_threadpool(_plugin_logs)
                lines = await run_in_threadpool(log.read, path, after, view, plugin_files)
        return {"views": log.views_with(plugin_views), "lines": lines[-5000:],
                "version": VERSION_SHOWN, "file": str(path)}

    # -- the plugins' views in Output (plan 30c, 1d; plugin_log.py) --------------------------------

    def _plugin_logs() -> Tuple[List[Dict[str, Any]], Dict[str, Path]]:
        """Each plugin's view and log file: the plugins with a log (and, with --plugin-dev, those
        given there). None with --no-plugins. Plugins aren't looked for here (a page opening the
        Output panel costs nothing), except the --plugin-dev ones."""
        plugins = getattr(state, "plugins", None)
        if plugins is None or not plugins.enabled:
            return [], {}
        if plugins.development and plugins._found is None:
            plugins.found()                              # writes "loaded for development" in their logs
        names = {f.id: f.name for f in (plugins._found or [])}
        files = plugins.logs.files()
        views = [log.plugin_view(pid, names.get(pid, pid), plugins.debug_on(pid), plugins.plugin_dev_id(pid))
                 for pid in sorted(files, key=lambda p: (names.get(p, p).lower(), p))]
        return views, files

    @app.put("/api/output/debug")
    def output_debug(body: Dict[str, Any]):
        """Write Debug for a plugin: `{"plugin": id, "on": bool}` (its Debug and Trace lines
        written into its log; kept in the settings group `plugins`)."""
        plugin, on = body.get("plugin"), body.get("on")
        if not isinstance(plugin, str) or not isinstance(on, bool):
            raise HTTPException(400, 'give {"plugin": its id, "on": true or false}')
        if not state.plugins.enabled:
            raise HTTPException(409, "plugins are turned off in this viewer (--no-plugins)")
        return {"debug": state.plugins.set_debug(plugin, on)}

    @app.post("/api/output")
    def output_line(body: OutputLineBody):
        """A message the page showed, written in the log (each message once per page)."""
        if body.cause not in lbd.io.CAUSES:
            raise HTTPException(400, f"unknown cause {body.cause!r}; the causes: {', '.join(lbd.io.CAUSES)}")
        log.write(body.level, body.text, cause=body.cause, where=body.where)
        return {"ok": True}

    @app.post("/api/output/folder")
    def output_folder(plugin: Optional[str] = None):
        """Open the folder of LBD's log in the file manager, the log selected; with `plugin` (its
        id) the folder of that plugin's log (plan 30c, 1d)."""
        if plugin is not None:
            files_ = _plugin_logs()[1]
            if plugin not in files_:
                raise HTTPException(404, f"there is no log of a plugin {plugin!r}")
            files.show_in_file_manager(files_[plugin])
            return {"ok": True}
        files.show_in_file_manager(viewer_log(cfg.dir))
        return {"ok": True}

    @app.post("/api/output/report")
    def output_report(body: ReportBody):
        """Think the file is fine? Report it: the text of a bug report about a file's message (the
        message, the file's structure without its data, LBD's version), shown before copying."""
        return {"text": log.report_text(state.check_allowed(body.path), body.message)}

    add_stop_route(app, state)
    add_update_routes(app, state)
    add_earlier_routes(app, state)
    add_plugin_routes(app, state)
    add_plugin_library_routes(app, state)          # plan 30e, 3d: Library columns
    add_plugin_keys_routes(app, state)             # plan 35 §1: keys given to plugins' functions
    add_plugin_results_routes(app, state)          # plan 30e, 3d: results in files, metadata proposals

    # -- summaries of maps bigger than memory (summaries.py)

    @app.get("/api/summaries")
    def summaries_now():
        """The summaries being made now (file, what, fraction done, seconds, the bytes the data
        needs and the bytes free); how many are open now and their size."""
        c = summaries.shared()
        return {"making": c.progress(), "count": len(c.entries()), "bytes": c.size()}

    @app.post("/api/summaries/cancel")
    def summaries_cancel(body: PathBody):
        """Stop making the summary of this file; the request that asked for it answers "cancelled"."""
        p = str(state.check_allowed(body.path))
        if not summaries.shared().cancel(p):
            raise HTTPException(404, f"no summary of {Path(p).name} is being made")
        return {"ok": True}

    @app.get("/api/state")
    def get_state():
        with collect_warnings() as warns:
            s = cfg.settings()
            plugin_draw.declare()                # the plugins' presets among the styles (plan 30, 3c)
            names = cfg.style_names()
            problems = cfg.problems()
            problems += state.undone                        # told once
            state.undone = []
            if state.catalog.problem:                       # told once
                problems.append(state.catalog.problem)
                state.catalog.problem = None
            if state.kept.problem:
                problems.append(state.kept.problem)
                state.kept.problem = ""                     # (said; None would let the next failure say it again)
            # a plugin's colour theme (plan 30, 3c): its own setting; one not used is a note, never a refusal
            colours = plugin_theme.answer(cfg, getattr(state, "plugins", None), s["theme"])
            if colours["note"]:
                problems.append(colours["note"])
        return {
            "version": VERSION, "version_shown": VERSION_SHOWN, "lbd_version": lbd.FORMAT_VERSION,
            "roots": s["roots"], "folder_kinds": cfg.folder_kinds(), "default_style": s["default_style"], "styles": names,
            "open_files_in": s["open_files_in"], "open_data_in": s["open_data_in"], "theme": s["theme"],
            "opened_in": state.opener.way if state.opener else "tab",   # how this page was opened (plan 40)
            "first_start_done": s["first_start_done"], "check_updates": s["check_updates"],
            "library": s["library"], "memory": {**s["memory"], **memory_now()}, "measurements": s["measurements"], "explore": s["explore"], "display": s["display"], "login": getpass.getuser(), "platform": sys.platform, "config_dir": str(cfg.dir), "warnings": problems + warns,
            "defaults": section_defaults(),
            # the page writes its numbers with the plots' prefix rule (one list, in lbd.plot.units)
            "auto_units": sorted(AUTO_UNITS),
            # what Explore takes from a file's saved figure view, the first time only (20.2)
            "explore_first_view": list(FIRST_VIEW_KEYS),
            "plugin_theme": colours,
        }

    @app.post("/api/open")
    def open_file(body: PathBody):
        return {"path": state.open_file(body.path)}

    # -- how pages open (plan 40): LBD's own window, a Chrome or Edge window, a browser tab

    @app.post("/api/show")
    def show_pages(body: ShowBody):
        """Open the viewer's own addresses as pages the way this viewer opens them (or `way`);
        none: bring LBD's window forward, or open the viewer. `lbd-view` uses it when LBD already
        runs, the pages for "open in a new page". 409 for a viewer that doesn't open pages itself
        (made without `lbd-view`, as in tests)."""
        opener = state.opener
        if opener is None:
            raise HTTPException(409, "this viewer doesn't open pages itself; open the address in a browser")
        home = f"http://127.0.0.1:{state.port}/"
        strange = [u for u in body.urls if not u.startswith(home)]
        if strange:
            raise HTTPException(400, f"only the viewer's own pages open here ({home}...), not {strange[0]}")
        if body.way is not None and body.way != opener.way:
            if body.way not in opening.WAYS:
                raise HTTPException(400, f"way must be one of {', '.join(opening.WAYS)}")
            other = opening.pick(body.way)
            if other.way == "window" and opener.host is None:   # this viewer has no windows' loop
                other = opening.choose("window", "this LBD Viewer was started without its own window", opening.find_browser())
            if other.note:
                state.say_once(other.note)
            opener = opening.Opener(other, opener.host, opener.open_tab)
        shown = opener.show(body.urls, f"{home}?{urllib.parse.urlencode({'token': state.token})}", body.forward_only)
        return {"shown": shown, "way": opener.way}

    @app.get("/api/open-in")
    def open_in_now():
        """How the pages open on this computer: the setting, the way this viewer uses, and why
        each way can't be used here (None: it can)."""
        return {"open_in": cfg.open_in(), "opened_in": state.opener.way if state.opener else "tab",
                "available": opening.available()}

    @app.put("/api/open-in")
    def set_open_in(body: OpenInBody):
        cfg.set_open_in(body.open_in)
        log.write("Info", f"pages open in: {body.open_in} (from the next start)")
        return open_in_now()

    # -- folders

    @app.post("/api/roots")
    def add_root(body: RootBody):
        """Open a folder; `kind`: where it is kept (folders.py), known before anything in it is read."""
        roots = cfg.add_root(body.path, body.kind)
        log.write("Info", f"folder opened: {body.path}")
        state.pages.broadcast("roots_changed")
        state.wake_library()
        return {"roots": roots}

    @app.put("/api/roots/kind")
    def set_root_kind(body: RootBody):
        """Say where an open folder is kept, or change it (None: not said)."""
        try:
            cfg.set_folder_kind(body.path, body.kind)
        except KeyError as e:
            raise HTTPException(404, str(e.args[0])) from None
        log.write("Info", f"folder kept {body.kind or '(not said)'}: {body.path}")
        state.pages.broadcast("roots_changed")
        state.wake_library()                     # (details not read before are read now, or no longer)
        return {"folder_kinds": cfg.folder_kinds()}

    @app.post("/api/check-folder")
    def check_folder(body: PathBody):
        """A folder chosen to be added: {"path": whole, "network", "sync"}: what the system says of where it is kept
        (folders.look); nothing is added."""
        path = cfg.folder_of(body.path)
        return {"path": path, **folders.look(path)}

    @app.post("/api/pick-folder")
    def pick_folder():
        """Show the native folder dialog on this computer. Returns {"path": null} if cancelled."""
        return {"path": native_folder_dialog()}

    @app.post("/api/pick-open-file")
    def pick_open_file():
        """☰ → Open a file… (plan 35 §1.1): the native Open dialog, data files first, then the files
        the plugins that are on read. {"path": null} if cancelled; 501 where there is no dialog (the
        page then offers a path box, which uses /api/open). The chosen file can then be read, also
        outside your folders, as a file opened from the file system."""
        path = native_open_file_dialog(open_file_kinds(state))
        return {"path": state.open_file(path) if path else None}

    @app.get("/api/roots/summary")
    def root_summary(path: str = Query(...)):
        """What removing an open folder changes (asked before it is removed): its files, those with
        labels, the labels only they have, the browser tabs showing a file in it, and other open
        folders inside it (they stay)."""
        roots = cfg.settings()["roots"]
        if not any(_same_path(path, r) for r in roots):
            raise HTTPException(404, f"{path} is not one of your folders")
        inside = str(Path(path).resolve())
        prefix = inside.rstrip(os.sep) + os.sep
        out = state.library.folder_summary(inside)
        out["pages"] = sum(1 for p in state.pages.live_pages() if any(str(Path(f).resolve()).startswith(prefix) for f in p.files))
        out["inside"] = [r for r in roots if str(Path(r).resolve()).startswith(prefix)]
        return out

    @app.post("/api/roots/move")
    def move_root(body: MoveRootBody):
        """An open folder that can't be found was renamed or moved: the Library follows it to its new
        place ("Choose its new place…"): its files keep their rows and labels, nothing is read
        again; what LBD keeps about each file (Explore's views, chosen previews) and open tabs
        follow. 409 with what to do when the new place doesn't look like that folder."""
        if not any(_same_path(body.old, r) for r in cfg.settings()["roots"]):
            raise HTTPException(404, f"{body.old} is not one of your folders")

        def change_roots(old: str, new: str) -> None:
            cfg.move_root(body.old, new)

        try:
            moved = state.library.move_root(body.old, body.new, change_roots)
        except (ValueError, ConfigError) as e:
            raise HTTPException(409, str(e))
        except OSError as e:
            raise HTTPException(409, f"LBD's settings couldn't be saved ({e}); the folder stays where it was") from None
        for old, new in moved:
            state.catalog.renamed(old, new)
            versions.renamed(old, new)
            _results_follow(old, new)
            if state._previews is not None:
                state._previews.renamed(old, new)
        opened = {os.path.normcase(f) for p in state.pages.live_pages() for f in p.files}
        for old, new in moved:
            if os.path.normcase(old) in opened:
                state.pages.broadcast("renamed", old=old, new=new)
        state.pages.broadcast("roots_changed")
        return {"roots": cfg.settings()["roots"], "moved": len(moved)}

    @app.delete("/api/roots")
    def remove_root(path: str = Query(...)):
        try:
            roots = cfg.remove_root(path)
        except KeyError:
            raise HTTPException(404, f"{path} is not one of your folders")
        state.pages.broadcast("roots_changed")
        state.wake_library()
        return {"roots": roots}

    @app.get("/api/list")
    def list_dir(path: str = Query(...), also: str = Query("")):
        """A folder's subfolders and files; `also`: endings of other files to list too, comma
        separated (".demo,.txt": a plugin page's own kinds), typed "other"."""
        p = state.check_allowed(path)
        if not p.is_dir():
            raise HTTPException(404, f"not a folder: {path}")
        endings = [e.strip() for e in also.split(",") if e.strip()]
        if len(endings) > LIST_ALSO_MAX or any(len(e) > LIST_ENDING_MAX for e in endings):
            raise HTTPException(400, f"too many or too long file endings to list ({len(endings)}; at most "
                                     f"{LIST_ALSO_MAX}, each at most {LIST_ENDING_MAX} characters): a plugin page's "
                                     f"file_kinds name fewer")
        bad = [e for e in endings if not e.startswith(".") or len(e) < 2 or any(c in e for c in "/\\")]
        if bad:
            raise HTTPException(400, f"{', '.join(bad)} isn't a file ending (such as .demo)")
        return scan.list_dir(p, endings)

    @app.get("/api/holds")
    def folder_holds(path: str = Query(...), kinds: str = Query(...)):
        """Whether a folder holds a file of `kinds` (a plugin page's `file_kinds`, comma separated),
        in it or below it: {holds: true | false | null (some of it couldn't be read), error} (plan 35
        §11, `empty_folders = "hide"`)."""
        p = state.check_allowed(path)
        if not p.is_dir():
            raise HTTPException(404, f"not a folder: {path}")
        names = [k.strip() for k in kinds.split(",") if k.strip()]
        if not names or len(names) > LIST_ALSO_MAX or any(len(k) > LIST_ENDING_MAX for k in names):
            raise HTTPException(400, f"give 1 to {LIST_ALSO_MAX} kinds of file, each at most {LIST_ENDING_MAX} characters")
        bad = [k for k in names if k not in scan.PAGE_KINDS
               and (not k.startswith(".") or len(k) < 2 or any(c in k for c in "/\\"))]
        if bad:
            raise HTTPException(400, f"{', '.join(bad)} isn't a kind of file (lbd, style, image, or an ending such as .demo)")
        return state.folder_look.holds(p, names)

    @app.post("/api/changes")
    def changes(body: ChangesBody):
        """What changed on disk, for pages that show files and folders (watch.ts): each file's
        version and each folder's listing signature, None when it is gone. Only sizes and times
        are read; no file is opened, so a program writing it is never in the way. A path that
        isn't allowed is listed under "errors" with the reason."""
        out: Dict[str, Any] = {"files": {}, "dirs": {}, "errors": {}, "finished": {}}
        for kind, paths in (("files", body.files), ("dirs", body.dirs)):
            for path in paths:
                try:
                    if state.gone_folder(path):
                        out[kind][path] = None         # as when its disk says so, without waiting for it
                        continue
                    p = state.check_allowed(path)
                    if kind == "files":
                        out[kind][path] = file_version(p) if p.is_file() else None
                        if out[kind][path] is None and scan.is_writing(p.name):
                            new = state.live.finished(str(p))       # measured to the end: renamed
                            if new is None and str(p) in recovered:    # recovered here (F-1207)
                                out["finished"][path] = recovered[str(p)]
                            if new is not None:
                                out["finished"][path] = str(new)
                                if state.live.mark_followed(str(p)):
                                    _follow_rename(p, new)
                    else:
                        out[kind][path] = scan.list_dir(p)["signature"] if p.is_dir() else None
                except HTTPException as e:
                    out["errors"][path] = e.detail
                except FileNotFoundError:          # removed between the check and the read
                    out[kind][path] = None
                except OSError as e:
                    out["errors"][path] = e.strerror or str(e)
        return out

    # -- the Library (library.py): the index of the data files under the open folders

    def _library_folder(folder: Optional[str]) -> Optional[str]:
        return str(state.check_allowed(folder)) if folder else None

    @app.get("/api/library/list")
    def library_list(folder: Optional[str] = Query(None), q: str = Query(""), date: str = Query(""),
                     sort: str = Query("date"), order: str = Query("desc"), offset: int = Query(0),
                     limit: int = Query(200), project: str = Query(""), tags: List[str] = Query([]),
                     users: List[str] = Query([]), starred: bool = Query(False), conflicts: bool = Query(False),
                     paths: Optional[List[str]] = Query(None)):
        """One page of the data files under `folder` (absent: every open folder) matching the
        search text `q` (search.py) and the separate filters older pages send, joined by AND:
        made on `date` ("2026", "2026-03", "2026-03-14"), the labels chosen (`project` and its
        sub-projects; any of `tags`; any of `users`; `starred`; only `conflicts`); `paths`
        (repeatable): only among these files (the Recent list); sorted. With `problems`: the
        mistakes in `q`, labels that no file has, and a pattern that took too long."""
        try:
            out = state.library.list(_library_folder(folder), q, date, sort, order, offset, limit,
                                     project, tags, users, starred, conflicts, paths,
                                     plugin_columns=plugin_library.for_state(state).shown_ids())
        except ValueError as e:
            raise HTTPException(400, str(e))
        for r in out["rows"]:
            r.update(state.labels_note(r["path"]))
        return out

    @app.get("/api/library/facets")
    def library_facets(folder: Optional[str] = Query(None), q: str = Query(""), date: str = Query(""),
                       project: str = Query(""), tags: List[str] = Query([]), users: List[str] = Query([]),
                       starred: bool = Query(False), conflicts: bool = Query(False)):
        """The date tree (with counts) of the files listed, the open folders' tree with counts, and
        the project / users / tags trees, starred, conflicts and missing counts; each box's counts
        leave out that box's own field from the search."""
        return state.library.facets(_library_folder(folder), q, date, project, tags, users, starred, conflicts)

    @app.get("/api/library/parse")
    def library_parse(q: str = Query("")):
        """The search text read by the Library's rules (search.py): every part with its place and
        chip text, and the mistakes, each with its place and whether that part is searched as text;
        what the index tells is one too: a label that no file has (it matches nothing), a unit no
        metadata entry has, an id start several files share."""
        out = search_syntax.answer(q)
        if q.strip():
            out["problems"] = sorted(out["problems"] + state.library.index_problems(q),
                                     key=lambda p: (p["start"], p["end"]))
        return out

    @app.get("/api/library/suggest")
    def library_suggest(q: str = Query(""), at: Optional[int] = Query(None)):
        """Suggestions for the part of the search at the cursor `at` (default: the end): {from,
        to, items: [{insert, label, kind, detail}]}; q[from:to] is replaced by an item's insert."""
        return state.library.suggest(q, len(q) if at is None else at)

    @app.post("/api/library/text")
    def library_text(body: LibraryTextBody):
        """The Library's separate filters (a page's stored state from before plan 22) as one search
        text with the same meaning: {q}."""
        return {"q": search_syntax.filters_text(body.folder, body.date, body.project, body.tags, body.users,
                                                body.starred, body.conflicts, body.q)}

    @app.get("/api/library/file")
    def library_file(path: str = Query(...)):
        """A data file's summary (as /api/file), from the index; read now if it isn't there yet."""
        p = state.check_allowed(path)
        if not p.is_file():
            raise HTTPException(404, f"not a file: {path}")
        foreign = _foreign(p)
        if foreign is not None:                     # plan 30e: a reader's file has no labels (it isn't LBD's)
            return {**read_summary(foreign.copy), "path": str(p), "name": p.name, "read_only": foreign.info(),
                    "row": None}
        with collect_warnings() as warns:
            summary = state.library.file(str(p))
        # its row (labels), for Explore's Labels tab (16.31); None outside the Library's folders;
        # the reader's warnings, kept with the summary when it was read (plan 28, item 22)
        return {**summary, **state.labels_note(str(p)), "row": state.library.row(str(p)),
                "warnings": _merged(summary.get("warnings") or [], warns),
                "causes": {**(summary.get("causes") or {}), **log.causes_of(warns)}}

    def _results_follow(old: Any, new: Any) -> None:
        """Results not saved yet follow a file LBD renamed or moved."""
        from . import analysis_tab, plugin_values

        analysis_tab.store().renamed(old, new)
        plugin_values.made().renamed(old, new)

    def _labels_follow(action) -> None:
        """Labels follow a file LBD renamed or recycled (when the Library is in use)."""
        if state._library is None:
            return
        try:
            state.library.notes += action(state.library)
        except labels.LabelsError as e:
            state.library.notes.append(str(e))
        state.library.wake()

    def _labels_call(action):
        try:
            return action()
        except labels.LabelsError as e:
            raise HTTPException(409, str(e))

    @app.post("/api/library/resent")
    def library_resent(body: PathsBody):
        """What a change of these files makes a sync tool send again: how many of them are in a folder synced with other
        computers (folders.py), and their size. Asked before many change at once."""
        synced = [r for r, kind in cfg.folder_kinds().items() if kind == "synced"]
        sizes = []
        for raw in body.paths if synced else []:
            p = state.check_allowed(raw)
            if any(is_inside(str(p), r) for r in synced):
                with contextlib.suppress(OSError):
                    sizes.append(p.stat().st_size)
        return {"files": len(sizes), "bytes": sum(sizes)}

    @app.post("/api/library/labels")
    def library_labels_set(body: LabelsBody):
        """Change the labels of these files (and of their identical copies): star, project
        ("" removes it), comment, tags and users added or removed."""
        paths = [str(state.check_allowed(p)) for p in body.paths]
        changes: Dict[str, Any] = {k: v for k, v in body.model_dump().items() if k != "paths" and v not in (None, [])}
        if "project" in changes and changes["project"] == "":
            changes["project"] = None
        notes = _labels_call(lambda: library_labels.set_labels(state.library, paths, changes))
        state.pages.broadcast("labels_changed", paths=paths)   # every page's Labels tab follows (F-2009)
        return {"notes": notes}

    @app.post("/api/library/labels/create")
    def library_label_create(body: LabelCreateBody):
        """Keep a project, user or tag although no file has it yet (in an open folder's labels)."""
        root = str(state.check_allowed(body.root)) if body.root else None
        return {"notes": _labels_call(lambda: library_labels.create_label(state.library, body.kind, body.label, root))}

    @app.post("/api/library/labels/rename")
    def library_label_rename(body: LabelRenameBody):
        """Rename a label, or move it into another group, on every file (`dry`: only count them)."""
        answer = _labels_call(lambda: library_labels.rename_label(state.library, body.kind, body.old, body.new, body.dry))
        if not body.dry:
            state.pages.broadcast("labels_changed", paths=None)   # on many files (F-2009)
        return answer

    @app.post("/api/library/labels/remove")
    def library_label_remove(body: LabelRemoveBody):
        """Take a label (and the ones under it) off every file (`dry`: only count them)."""
        answer = _labels_call(lambda: library_labels.remove_label(state.library, body.kind, body.label, body.dry))
        if not body.dry:
            state.pages.broadcast("labels_changed", paths=None)   # on many files (F-2009)
        return answer

    @app.post("/api/library/resolve")
    def library_resolve(body: ResolveBody):
        """Two files share an id but differ: make this one a new measurement (writes a new id into
        it, after the user confirmed), say they are the same measurement, or recycle this one."""
        refuse_writing(state.check_allowed(body.path), "change")
        p = str(state.check_allowed(body.path))
        if body.action == "new_id":
            notes = _labels_call(lambda: library_labels.new_measurement(state.library, p))
        elif body.action == "same":
            notes = _labels_call(lambda: library_labels.same_measurement(state.library, p))
        elif body.action == "trash":
            trash_file(PathBody(path=p))
            state.library.scan()
            notes = []
        else:
            raise HTTPException(400, "action must be new_id, same or trash")
        return {"notes": notes}

    @app.post("/api/library/duplicate")
    def library_duplicate(body: DuplicateBody):
        """Copy a file next to it as a new measurement (a new id; the original isn't touched)."""
        refuse_writing(state.check_allowed(body.path), "copy")
        p = str(state.check_allowed(body.path))
        path, notes = _labels_call(lambda: library_labels.duplicate(state.library, p, body.labels))
        return {"path": path, "notes": notes}

    @app.post("/api/library/give-ids")
    def library_give_ids(body: PathsBody):
        """Write an id into these files, which have none (the user asked)."""
        for p in body.paths:
            refuse_writing(state.check_allowed(p), "write an id into")
        paths = [str(state.check_allowed(p)) for p in body.paths]
        return {"notes": _labels_call(lambda: library_labels.give_ids(state.library, paths))}

    @app.get("/api/library/missing")
    def library_missing():
        """Labels whose file can't be found (renamed, moved or deleted outside LBD)."""
        return {"missing": state.library.missing}

    @app.post("/api/library/missing")
    def library_missing_resolve(body: MissingBody):
        """Point missing labels to a file (`path`), or discard them (no path)."""
        path = str(state.check_allowed(body.path)) if body.path else None
        entry = body.entry.model_dump()
        state.check_allowed(entry["folder"])
        return {"notes": _labels_call(lambda: library_labels.resolve_missing(state.library, entry, path))}

    @app.post("/api/library/missing/discard-all")
    def library_missing_discard_all(body: DryBody):
        """Discard the labels of every missing file (their folders' label files; the data files
        keep theirs), except in folders that can't be read now; `dry`: only count. {folders:
        [{folder, count}], discarded, left (folders that can't be reached now), notes}."""
        return _labels_call(lambda: library_labels.discard_missing(state.library, body.dry))

    @app.post("/api/library/rebuild")
    def library_rebuild():
        """Forget the Library's index and read the open folders again (labels, data files,
        Explore's views, previews and settings are not touched)."""
        state.rebuild_library()
        state.pages.broadcast("roots_changed")
        return {"generation": state.library.generation}

    @app.get("/api/library/same")
    def library_same(path: str = Query(...)):
        """The other files with this file's id (the same measurement elsewhere): copies, or a
        conflict (they differ), with what differs."""
        return state.library.same_id(str(state.check_allowed(path)))

    @app.post("/api/library/check")
    def library_check():
        """Check the open folders now (the Library's "Check folders now"; waits for a check that is
        running): {new, changed, gone, moved: [{from, to}], errors: [{path, error}], folders}."""
        return state.library.check()

    @app.get("/api/library/status")
    def library_status():
        """Indexing progress ({indexing, done, total, errors, scans}), how each open folder is watched
        (`watching`, library_watch.py) and the index's generation:
        a new one means the list changed."""
        lib = state.library
        lib.last_request = time.monotonic()
        lib.writing_states()                              # stopped / silent change without a file changing
        notes, lib.notes = lib.notes, []                  # told once
        previews = {**state.previews.status, "mode": previews_mode(cfg.settings()["library"])}
        return {**lib.status, "generation": lib.generation, "notes": notes, "previews": previews,
                "unreachable": lib.away_folders(),
                "left_behind": lib.left_behind(), "convertible": plugin_files.with_readers(state._plugins, lib.convertible())}

    @app.post("/api/library/left-behind/trash")
    def library_left_behind_trash(body: PathsBody):
        """Move files left behind by a stopped program (the status' `left_behind`) to the Recycle
        Bin, each checked again now: {trashed: [path], skipped: [{path, reason}]}. Nothing else is
        ever moved: a file that isn't (or no longer is) one is skipped with why."""
        trashed, skipped = [], []
        for raw in body.paths:
            try:
                p = state.check_allowed(raw)
                state.library.trash_left_behind(p)
                trashed.append(str(p))
            except HTTPException as e:
                skipped.append({"path": raw, "reason": str(e.detail)})
            except (files.FileActionError, OSError) as e:    # not one, or no Recycle Bin for it
                skipped.append({"path": raw, "reason": str(e)})
        return {"trashed": trashed, "skipped": skipped}

    # -- previews (plan 8c, previews.py)

    @app.get("/api/library/preview")
    def library_preview(path: str = Query(...), now: bool = Query(True)):
        """A file's preview: the picture (WebP) with what it is in the X-LBD-Preview header
        ({source: "chosen", chosen_at | "automatic", drawn_at; changed_since: the file changed
        after it was chosen or drawn}); or, without a picture, JSON
        {state: "drawing" | "off" | "error", reason}. Not drawn yet: asked for (`now`: the selected
        file; else after it, as a picture in view)."""
        p = str(state.check_allowed(path))
        if scan.is_rescue(Path(p).name):
            return {"state": "off", "reason": "A rescue file (a save that failed) has no preview; Recover… makes it an "
                                              ".lbd file when its data can make one."}
        chosen = state.chosen_preview(p)
        if chosen is not None:
            try:
                now = file_version(Path(p))
            except OSError:
                now = None
            about = {"source": "chosen", "chosen_at": chosen["chosen_at"], "changed_since": now != chosen["version"]}
            return Response(content=chosen["picture"], media_type="image/webp",
                            headers={"X-LBD-Preview": json.dumps(about), "Cache-Control": "no-store"})
        answer = state.previews.answer(p, now)
        if answer.get("picture"):
            about = {"source": "automatic", "drawn_at": answer["drawn_at"], "changed_since": answer["changed_since"]}
            needs = needs_plugins(p)                      # drawn without its saved view: "needs <plugin>"
            if needs:
                about["needs"] = needs
            return Response(content=answer["picture"], media_type="image/webp",
                            headers={"X-LBD-Preview": json.dumps(about), "Cache-Control": "no-store"})
        if answer.get("error"):
            return {"state": "error", "reason": answer["error"]}
        if answer["state"] == "writing":
            return {"state": "writing", "reason": "Live: no preview while it is being measured; it gets one once "
                                                  "it is finished (or recovered)."}
        return {"state": answer["state"], "reason": None}

    @app.post("/api/library/preview/update")
    def library_preview_update(body: UpdatePreviewBody):
        """Update preview (right-click in the Library, 16.43): draw these files' automatic
        previews again now, as a file without one gets it (its saved figure view, else its first
        value). A file with a picture chosen in Explore keeps it unless `replace_chosen` (the
        page asks first: that picture can't be drawn again); those are listed in `chosen`."""
        paths = [str(state.check_allowed(p)) for p in body.paths]
        kept: List[str] = []
        for p in paths:
            chosen = state.chosen_preview(p)
            if chosen is not None:
                if not body.replace_chosen:
                    kept.append(p)
                    continue
                state.catalog.forget_preview([chosen["key"]])
            state.previews.update(p)
        state.library.generation += 1                 # Library pages ask for the pictures again
        return {"updated": len(paths) - len(kept), "chosen": kept}

    @app.post("/api/library/preview/want")
    def library_preview_want(body: WantBody):
        """Draw these files' previews soon: `now` (the selected file, Show preview) first, even
        with previews off; otherwise as the rows near the selection."""
        state.previews.want([str(state.check_allowed(p)) for p in body.paths], body.now)
        return {"ok": True}

    @app.post("/api/library/preview/choose")
    def library_preview_choose(body: ChooseBody):
        """Explore's "Library preview": its panels as shown become the file's preview, drawn once
        now; only the picture is kept (in LBD's database), never how it was made."""
        p = state.check_allowed(body.path)
        if not 1 <= len(body.panels) <= 6 or len(body.grid) != 2 or body.grid[0] * body.grid[1] < len(body.panels):
            raise HTTPException(400, "send 1 to 6 panels and a grid [rows, columns] they fit in")
        foreign = _foreign(p)
        if foreign is not None:                     # plan 30e: the Library shows LBD's files only
            raise HTTPException(409, f"LBD can't make a Library picture of {p.name}: it is opened read-only through "
                                     f"{foreign.found.name}. Convert it to .lbd first (a plugin's Convert to .lbd…), "
                                     f"then choose the new file's picture.")
        notes: List[str] = []
        with collect_warnings() as warns:
            style = explore_style()                   # as Explore draws it: never a preset (20.3)
        job = {"path": str(p), "style": style.model_dump(), "panels": body.panels, "grid": body.grid,
               "saved_view": True}
        try:
            picture = state.previews.draw_now(job)
        except PreviewError as e:
            raise HTTPException(422, f"The preview couldn't be drawn: {e}")
        keys, _ = state.preview_keys(str(p))
        at = state.catalog.choose_preview(keys[0], str(p), picture, file_version(p))
        state.library.generation += 1                 # Library pages show it at their next check
        return {"chosen_at": at, "warnings": notes + warns}

    @app.delete("/api/library/preview/choose")
    def library_preview_reset(path: str = Query(...)):
        """Reset a file's preview: the automatic one again, drawn now of the file as it is (an
        automatic picture from before the choice would be out of date)."""
        p = str(state.check_allowed(path))
        chosen = state.chosen_preview(p)
        if chosen is None:
            return {"forgotten": 0}
        forgotten = state.catalog.forget_preview([chosen["key"]])
        state.previews.update(p)
        state.library.generation += 1
        return {"forgotten": forgotten}

    @app.get("/api/library/preview/cache")
    def library_preview_cache():
        """How many automatic pictures are kept, and their size in bytes."""
        count, size = state.previews.cache.size()
        return {"count": count, "bytes": size}

    @app.post("/api/library/preview/clear")
    def library_preview_clear():
        """Empty the picture cache (automatic pictures; chosen ones are kept). They are drawn again."""
        return {"freed": state.previews.clear()}

    @app.get("/api/search")
    def search(root: str = Query(...), q: str = Query("")):
        p = state.check_allowed(root)
        if not p.is_dir():
            raise HTTPException(404, f"not a folder: {root}")
        return scan.search(p, q)

    # -- files

    def _foreign(p: Path) -> Optional["plugin_files.ReadCopy"]:
        """Plan 30e (3b): a file that isn't LBD's, read by a plugin's reader (LBD's own copy, read
        only); None for LBD's files, for files no reader of a plugin that is on takes (LBD's own
        words then, as before), and when plugins are off."""
        if scan.is_lbd(p.name) or scan.is_rescue(p.name) or not state.plugins.enabled:
            return None
        return plugin_files.read_foreign(state.plugins, p, catalog_dir(cfg.dir) / "plugin-reads",
                                         in_use=state.explore.paths)

    def _readable(p: Path) -> Path:
        """The file LBD reads for `p`: LBD's own copy for a file a plugin's reader opens."""
        foreign = _foreign(p)
        return foreign.copy if foreign is not None else p

    @app.get("/api/file")
    def get_file(path: str = Query(...), explore: bool = Query(False)):
        p = state.check_allowed(path)
        if not p.is_file():
            raise HTTPException(404, f"not a file: {path}")
        foreign = _foreign(p)
        if foreign is not None:                         # plan 30e (3b): as the plugin reads it, read-only
            summary = read_summary(foreign.copy)
            return {**summary, "path": str(p), "name": p.name, "read_only": foreign.info(),
                    "warnings": foreign.warnings + summary["warnings"]}
        summary = read_summary(p)
        if summary.get("rescue") or scan.is_writing(p.name):
            return summary
        # the values plugins keep in the file, and in Explore those an analysis made (plan 35 §9)
        with collect_warnings() as said:
            theirs = plugin_values.listed(p, summary["values"], explore)
        return {**summary, "values": summary["values"] + theirs, "warnings": _merged(summary["warnings"], said)}

    @app.get("/api/axis")
    def get_axis(path: str = Query(...), name: str = Query(...)):
        """An axis' values, e.g. to jump to the point nearest a typed value."""
        p = state.check_allowed(path)
        if not p.is_file():
            raise HTTPException(404, f"not a file: {path}")
        d = lbd.info(_readable(p))          # plan 30e: a reader's file: LBD's copy
        if name not in d.axes:
            # an axis the plot makes: a matrix's two dimensions as one, when it is drawn as curves
            # ("rho[1·2]", its entries: F-1515)
            try:
                made = rnd.for_kind(d, "curve").axes
            except (lbd.LBDError, KeyError, ValueError):   # a file the plot can't take: said as below
                made = {}
            if name not in made:
                raise HTTPException(404, f"{p.name} has no axis {name!r}; its axes: {list(d.axes)}")
            a = made[name]
            values = [float(v) if math.isfinite(v) else None for v in np.asarray(a.data, dtype=float).ravel()]
            return {"name": a.name, "label": a.label, "unit": a.unit, "values": values,
                    "elements": list(a.elements or []), "made": True}      # its positions mean nothing to a reader
        a = d.axes[name]
        data = np.asarray(a.data)
        if data.dtype.kind not in "biuf":
            raise HTTPException(400, f"axis {name!r} holds {data.dtype} values, not numbers")
        # every point, in full (JSON has no NaN: a missing point is null)
        values = [float(v) if np.isfinite(v) else None for v in data.astype(float).ravel()]
        named = getattr(a, "elements", None)             # an axis of named points (format 1.2): plan 45
        return {"name": a.name, "label": a.label, "unit": a.unit, "values": values,
                **({"elements": list(named)} if named is not None else {})}

    @app.put("/api/file/plot")
    def put_file_plot(body: FilePlotBody):
        p = state.check_allowed(body.path)
        refuse_writing(p, "save a view into")
        changes = {k: getattr(body, k) for k in ("spec", "style", "style_name") if k in body.model_fields_set}
        if not changes:
            raise HTTPException(400, "nothing to change: send spec, style and/or style_name")
        if isinstance(changes.get("spec"), dict):      # answers sent back with the settings aren't saved
            changes["spec"] = {k: v for k, v in changes["spec"].items() if k not in rnd.ANSWER_KEYS}
            # a plugin's plot type drawn as its fallback (the plugin isn't here), as the page says
            # (`drawn_as`): saved as the plugin's type, so the file keeps what it needs where the
            # plugin is (plan 35 §19a). Otherwise the type is saved as given, and the record keeps
            # only the parts the view uses: a plain type the user chose stays plain.
            spec = changes["spec"]
            try:
                record = rnd.plugin_parts.check_shape(spec.get("plugins") or {})
            except ValueError:
                record = None                          # (a wrong record: refused with the view below)
            if body.drawn_as is not None:
                if record is None or rnd.drawn_as_type(spec.get("kind"), record) != body.drawn_as:
                    raise HTTPException(400, f"drawn_as {body.drawn_as!r} isn't a plot type this view is drawn as the "
                                             f"fallback of (its kind is {spec.get('kind')!r}); draw it again, then save")
                changes["spec"] = {**spec, "kind": body.drawn_as}
            elif record:
                kept = rnd.plugin_parts.record(rnd.plugin_parts.parts_of(spec), record)
                changes["spec"] = {**{k: v for k, v in spec.items() if k != "plugins"}, **({"plugins": kept} if kept else {})}
        if body.style_from not in (None, "file", "computer"):
            raise HTTPException(400, f"style_from must be 'file' or 'computer', not {body.style_from!r}")
        if "spec" in changes:
            _with_style_base(p, changes, body.style_from,
                             body.preset_version if "preset_version" in body.model_fields_set else _NOT_SENT)
        try:
            state.pages.check_unlocked(str(p))
        except PageError as e:
            raise HTTPException(409, str(e))
        if body.if_version is not None and p.is_file() and file_version(p) != body.if_version:
            raise HTTPException(409, f"{p.name} was changed since you opened it (in another page or "
                                     "program); reload it, or save again to overwrite")
        from lbd.io import _apply_plot, _check_editable, _plot_changes

        texts = _plot_changes(**changes)               # a bad view is refused before the file is touched
        _check_drawable(p, changes)

        def change(f) -> None:
            _check_editable(f, p)
            _apply_plot(f, texts)
        with collect_warnings() as warns:
            try:
                files.edit_data_file(p, change, cfg.settings()["library"]["data_file_edits"],
                                     expect=body.if_version, done="Save view")
            except files.DataEditError as e:
                raise HTTPException(409, str(e))
            summary = read_summary(p)
        return {**summary, "warnings": _merged(warns, summary["warnings"])}

    def _check_drawable(p: Path, changes: Dict[str, Any]) -> None:
        """Draw the view about to be saved, without showing it (F-004): settings or a style the
        figure refuses are refused here (400 with the reason) before the file is touched, so a saved
        view always draws, in the viewer and in `lp.plot`."""
        spec = changes.get("spec")
        if spec is None and "style" not in changes:
            return                                       # removing the view: nothing to draw
        with leave_out_warnings():                       # said when the view is shown
            header = lbd.info(p)
            base = changes.get("style_base", header.style_base if "style_base" not in changes else None)
            own = _readable_own_style(_page_style(changes["style"]) if "style" in changes else header.style, p)
            if is_older_style(base):
                base = None                              # not read: the preset of style_name draws (D3)
            # settings a newer LBD wrote into the file's own style: saved again as they are and
            # ignored, as the figure does (F-1003); any other unknown setting is refused
            if isinstance(own, dict) and _only_unknown(own, Style) and _only_unknown(own, Style) == _only_unknown(header.style or {}, Style):
                own = _strip_unknown(own, Style)
            if base:
                style = style_from_dict(own, base=style_from_dict(base, unknown="warn").model_dump(), where="the file's own style")
            else:
                preset = cfg.preset_for(None, changes.get("style_name", header.style_name), [])
                style = cfg.resolve(preset=preset, file_style=own)
            draw_figure(p, spec if spec is not None else (header.plot or {}), style, "svg", True, saved=False)

    def _with_style_base(p: Path, changes: Dict[str, Any], style_from: Optional[str],
                         drawn_version: Any = _NOT_SENT) -> None:
        """Save view saves the look as shown, whole (20a §11.11): `style_name` the preset in use (the
        default preset included) and `style_base` that preset made complete; the file's own saved
        style is kept when the page drew with it. Removing the view removes it too."""
        if changes["spec"] is None:
            if changes.get("style_name", "") is None:
                changes["style_base"] = None
            return
        with leave_out_warnings():                       # the file's own problems: said when it is shown
            header = lbd.info(p) if p.is_file() else None
            usable = header is not None and saved_style(header) is not None
        asked = changes.get("style_name") if "style_name" in changes else (header.style_name if header else None)
        if (header is not None and header.style_base is not None and asked == header.style_name
                and style_from != "computer" and usable):
            return                                      # drawn with the file's own: kept as it is
        name = cfg.preset_for(None, asked)              # a name missing here: the default was shown
        # the look the page showed (F-2004): the preset as it was when the page drew it
        if drawn_version is not _NOT_SENT and cfg.store.version(name) != drawn_version:
            raise HTTPException(409, f"the preset '{name}' was changed meanwhile (in another page or tab), so "
                                     "this figure isn't the look it now gives; look at the figure again, then save")
        changes["style_name"] = name
        changes["style_base"] = cfg.resolve(preset=name).model_dump(mode="json", exclude={"name"})

    def _style_for(body: RenderBody, p: Path, notes: List[str]) -> Tuple[Style, str]:
        """The style a Figure-page picture or export draws with, and the preset's name. An older
        LBD's own style in the file (or sent back as the file's) is not read: drawn without it,
        with a warning in words (plan 28a, D3)."""
        if body.style_complete:
            return style_from_dict(body.style or {}), body.preset or ""
        header = lbd.info(p)
        own, over = (_page_style(body.style), None) if body.whole else (header.style, body.style)
        own = _readable_own_style(own, p)
        if body.style_file:
            # Preview a style file from a folder: it replaces the preset.
            sf = state.check_allowed(body.style_file)
            base = style_file_style(sf)
            merged = from_dict(own, base=base.model_dump(), unknown="warn", where="the file's own style")
            return from_dict(over, base=merged.model_dump()), sf.name
        if not body.preset:
            saved = saved_style(header)                 # the file's complete style (20a §11.11)
            if saved is not None:
                merged = style_from_dict(own, base=saved.model_dump(), unknown="warn",
                                         where="the file's own style")
                return style_from_dict(over, base=merged.model_dump()), header.style_name or ""
        preset = cfg.preset_for(body.preset, header.style_name, notes)
        if body.whole:
            return cfg.resolve(preset=preset, file_style=own), preset
        return cfg.resolve(preset=preset, file_style=own, ui_override=over), preset

    # the newest figure asked for by each page's figure (RenderBody.newest_key, plan 41 A1)
    newest: Dict[str, int] = {}
    newest_lock = threading.Lock()

    def _replaced(body: RenderBody) -> Optional[Callable[[], bool]]:
        """For a figure that names its page: whether a newer one of that page came meanwhile."""
        key, mine = body.newest_key, body.newest
        if key is None or mine is None:
            return None
        with newest_lock:
            if len(newest) > 1000:                      # pages long gone: forgotten
                newest.clear()
            newest[key] = max(newest.get(key, mine), mine)
        return lambda: newest.get(key, mine) > mine

    @app.post("/api/render")
    def render_view(body: RenderBody):
        p = state.check_allowed(body.path)
        refuse_figure(p)
        if body.format.lower() != "svg":
            raise HTTPException(400, "/api/render always returns SVG; use /api/export for other formats")
        notes: List[str] = []
        with collect_warnings() as warns:              # reading the file and drawing it (plan 28, item 25)
            style, preset = _style_for(body, p, notes)
            # The UI only shows the controls that apply, so settings left over from another plot
            # type are expected here and not reported (warn_unused=False in the worker).
            try:
                svg, spec, drawn = draw_figure(p, body.spec, style, "svg", True, saved=not body.whole,
                                               drop_if=_replaced(body))
            except workers.TaskStopped:
                raise HTTPException(409, "a newer figure of this page was asked for, so this one wasn't drawn") from None
            header = lbd.info(p)
        warns = _merged(warns, drawn)
        # a drawing's notes go to its box on the page (plan 41), not with the figure's warnings
        drawing_notes, unplaced = _drawing_notes([w for w in warns if isinstance(w, log.DrawingNote)])
        warns = [w for w in warns if not isinstance(w, log.DrawingNote) or w in unplaced]
        spec = {**spec, "style_grid": bool(style.rc("axes.grid"))}   # where the Grid tick starts (16.32)
        # drawn with the style saved in the file, and how that style differs from the preset of its
        # name here: whichever is drawn, so Figure's style choice reads the same either way (plan 35 §17)
        with leave_out_warnings():                     # said above, while drawing
            in_file = saved_style(header) is not None
            from_file = not body.preset and not body.style_file and in_file
            differences = saved_differences(header, cfg.store) if in_file else []
        # the preset's version as drawn: Save view sends it back (F-2004); none for a style file
        preset_version = cfg.store.version(preset) if preset and not body.style_file and preset in cfg.style_names() else None
        return {"svg": svg.decode("utf-8"), "spec": spec, "preset": preset, "preset_version": preset_version,
                "size_mm": list(style.size_mm), "warnings": notes + warns, "causes": log.causes_of(warns),
                "style_saved": from_file, "style_in_file": in_file,
                "style_differences": differences, "drawing_notes": drawing_notes}

    # -- Explore view (explore.py): a session per Explore tab, pictures of its current view

    def _session(session_id: str) -> ExploreSession:
        try:
            s = state.explore.get(session_id)
            _seen_file(s.path)
            return s
        except KeyError:
            raise HTTPException(404, "this Explore view was closed on the server (unused for a while, or the "
                                     "viewer restarted); it reopens by itself")

    def _refuse_read_only(s: ExploreSession, what: str) -> None:
        """Plan 30e (3b): a file a plugin's reader opened is read-only; nothing is saved from it."""
        foreign = getattr(s, "read_only", None)
        if foreign is not None:
            raise HTTPException(409, f"LBD can't {what} {foreign.path.name}: it is opened read-only through "
                                     f"{foreign.found.name}. To save from it, convert it to .lbd first (a plugin's "
                                     f"Convert to .lbd…), then save from the new .lbd file.")

    def with_results(p: Path) -> Any:
        """The file's header with the results plugins keep in it or made in Explore. A file a plugin's reader
        opened (no .lbd) keeps none: its copy's header as it is."""
        copy = _readable(p)
        header = lbd.info(copy)
        return plugin_values.header(p, header) if Path(copy) == p else header

    @app.post("/api/kinds")
    def plot_kinds(body: KindsBody):
        """The plot types for a file, from its header (no data is read; with the results plugins keep in it or
        made in Explore): for each, `why` it can't
        draw the first value (None: it can), the values it can draw, whether Explore shows it and
        figures draw it, and its page row (`kinds.page_row`: for a type the page has no row of)."""
        p = state.check_allowed(body.path)
        if not p.is_file():
            raise HTTPException(404, f"not a file: {body.path}")
        plugin_draw.declare()                           # the plot types of plugins that are on (plan 30, 3c)
        with collect_warnings() as warns:               # the header's notes, as /api/file says them
            d = rnd.flat(with_results(p))             # the plugins' results are offered too (F-3305)
        names = list(d.values)
        asked = (body.spec or {}).get("values") or []
        first = next((n for n in asked if n in d.values), None) or next(
            (n for n in names if len(d.values[n].shape) > 0), names[0] if names else None)
        out = []
        for k in list(rnd.kinds.KINDS.values()):     # a copy: a plugin turned on meanwhile changes it
            why = k.fits(d, first) if first else "this file has no values"
            each = {n: k.fits(d, n) for n in names}
            # `refused`: why it can't draw each other value, so the value list can say so (F-016)
            out.append({"name": k.name, "title": k.title, "why": why, "explore": k.name in EXPLORE_KINDS,
                        "figure": k.in_figures, "row": explore_kinds.page_row(k.name),
                        "values": [n for n in names if each[n] is None],
                        "refused": {n: w for n, w in each.items() if w is not None}})
        return {"kinds": out, "warnings": warns}

    @app.get("/api/places")
    def design_places():
        """The entries of the places a figure's look can grow by (plan 30, 0f), LBD's own and any
        registered later: the value forms (the Complex values list), the drawing additions, the axis
        formats (the axis settings' Labels) and the plot options declared by others."""
        from . import plugin_explore

        plugin_explore.sync_value_forms(_plugins_if_any())      # plan 30, 3a: the plugins' that are on
        plugin_draw.declare()                           # those of the plugins that are on (plan 30, 3c)
        return {"value_forms": plugin_explore.form_plugins(rnd.value_forms.listed()), "additions": rnd.additions.listed(),
                "axis_formats": rnd.ticks.listed_formats(), "plot_options": rnd.kinds.listed_options()}

    @app.get("/api/operations")
    def operations_list():
        """The one list of operations Explore offers (operations.py `descriptors`): the page
        draws its Operations section from it."""
        from . import operations, plugin_explore

        # LBD's own, then the plugins' that are on (plan 30, 3a)
        return {"operations": operations.descriptors() + plugin_explore.operation_descriptors(_plugins_if_any())}

    @app.post("/api/explore")
    def explore_open(body: ExploreBody):
        p = state.check_allowed(body.path)
        if not p.is_file():
            raise HTTPException(404, f"not a file: {body.path}")
        refuse_rescue(p, "show")
        notes: List[str] = []
        from . import plugin_explore                    # plan 30, 3a: a plugin's value form that isn't on
        plugin_explore.WHERE.set(str(p))
        spec, spec_notes = plugin_explore.checked_spec(_plugins_if_any(), body.spec or {})
        plugin_draw.declare()                           # the plot types of plugins that are on (plan 35 §19a.6)
        body = body.model_copy(update={"spec": spec})
        notes += spec_notes
        foreign = _foreign(p)                          # plan 30e (3b): a plugin's reader, read-only
        if foreign is not None:
            foreign.say()                              # an Info line in the log; the page's head says it as long as it is open
            notes += foreign.warnings
        shown = foreign.copy if foreign is not None else p
        with collect_warnings() as warns:
            # Explore's own look: LBD's built-in style, never a preset, a style file or the file's
            # own style (20.2): a figure's settings never change Explore
            preset, style = "", explore_style()
            s = ExploreSession(shown, file_version(shown), body.spec or {}, style, body.width, body.height, body.dpr,
                               looks=lambda: cfg.settings()["explore"]["looks"],
                               point_px=lambda: POINT_SIZES[cfg.settings()["explore"]["point_size"]],
                               view_keys=FIRST_VIEW_KEYS)
            s.plugins = _plugins_if_any                  # plan 30, 3a: a plugin's operations run there
            header = lbd.info(shown)
            nothing_measured(shown, header)            # nothing measured yet: said (refused once stopped, item 24)
            reader_checks(shown, header)               # the reader's warnings on values not drawn yet (item 22)
        if foreign is not None:
            s.read_only = foreign                      # nothing is saved from it (save-cut, export-csv refuse)
        state.explore.add(s)
        return {"session": s.id, "spec": s.spec, "looks": s.looks_below(), "kind": s.kind, "cells": getattr(s.model, "cells", None), "preset": preset,
                "full": [list(s.full[0]), list(s.full[1])], "data_labels": s.data_labels(), "warnings": notes + warns + (taken := s.take_notes()),
                "causes": log.causes_of(warns, taken)}

    @app.post("/api/explore/{session_id}/render")
    def explore_render(session_id: str, body: ExploreRenderBody):
        """The picture of a view: raw RGBA pixels (or PNG), and in the X-LBD-Frame header (JSON)
        the mapping between its pixels and the data, the reduction used and the timings."""
        s = _session(session_id)
        started = time.perf_counter()
        from . import plugin_explore
        plugin_explore.WHERE.set(str(s.user_file()))           # plan 30, 3a: the file a plugin's call is for
        with s.lock:                     # one step: a change of the plot can't fall between its parts (16.22)
            if body.width is not None and body.height is not None:
                s.resize(body.width, body.height, body.dpr if body.dpr is not None else s.dpr)
            notes = s.apply(body.settings) if body.settings is not None else []
            if body.angle is not None and hasattr(s.view, "turn"):
                s.view.turn(body.angle)
            data, meta = s.render(body.xlim, body.ylim, body.stat, body.format, body.draft, show_data=body.data)
        meta["notes"] = notes
        meta["ms"]["total"] = round((time.perf_counter() - started) * 1000, 1)   # all of it, on the server
        media = "image/png" if meta["format"] == "png" else "application/octet-stream"
        return Response(content=data, media_type=media,
                        headers={"X-LBD-Frame": json.dumps(meta), "Cache-Control": "no-store"})

    @app.get("/api/explore/remembered")
    def explore_remembered(path: str = Query(...)):
        """The Explore view remembered for a file (LBD's database, never the file), in the newest
        shape (an older record is upgraded: one panel), with the panels that still fit the file;
        a note says which were left out, or why it starts afresh."""
        p = state.check_allowed(path)
        rec = state.catalog.view(str(p))
        if rec is None:
            return {"state": None, "note": None}
        if older_view(rec["state"]):                 # Explore's own keys before plan 28a: not read
            return {"state": None, "note": f"The Explore view remembered for {p.name} was made by an older LBD, "
                                            "so it starts afresh."}
        with quiet_writing():                       # a file being measured: its status says so
            now = structure(with_results(p))          # with the plugins' results (F-3306)
        kept, reason = fitting(rec["structure"], now, rec["state"])
        if kept is None:
            return {"state": None, "note": f"The Explore view remembered for {p.name} no longer fits the file "
                                            f"({reason}), so it starts afresh."}
        note = (f"Some panels remembered for {p.name} no longer fit the file and were left out ({reason})."
                if reason else None)
        kept, moved = within_axes(kept, now["axes"])        # a shorter axis (F-608)
        if moved:
            note = " ".join(([note] if note else []) + [f"{p.name} changed since its Explore view was remembered: "
                                                        + "; ".join(moved) + "."])
        return {"state": kept, "note": note}

    @app.put("/api/explore/remembered")
    def explore_remember(body: RememberBody):
        p = state.check_allowed(body.path)
        with quiet_writing():
            now = structure(with_results(p))
        state.catalog.remember(str(p), now, body.state)
        return {"ok": True}

    @app.delete("/api/explore/remembered")
    def explore_forget(path: str = Query(...)):
        state.catalog.forget(str(state.check_allowed(path)))
        return {"ok": True}

    @app.post("/api/explore/{session_id}/spec")
    def explore_spec(session_id: str, body: ExploreSpecBody):
        """Other plot settings for an open session (the data already read is kept)."""
        s = _session(session_id)
        from . import plugin_explore                    # plan 30, 3a: a plugin's value form that isn't on
        plugin_explore.WHERE.set(str(s.user_file()))
        spec, said = plugin_explore.checked_spec(_plugins_if_any(), body.spec or {})
        plugin_draw.declare()                           # the plot types of plugins that are on (plan 35 §19a.6)
        with collect_warnings() as warns:
            s.set_spec(spec)
        return {"session": s.id, "spec": s.spec, "looks": s.looks_below(), "kind": s.kind, "cells": getattr(s.model, "cells", None),
                "full": [list(s.full[0]), list(s.full[1])], "data_labels": s.data_labels(), "warnings": said + warns + (taken := s.take_notes()),
                "causes": log.causes_of(warns, taken)}

    @app.post("/api/explore/{session_id}/extend")
    def explore_extend(session_id: str, body: ExploreExtendBody):
        """A file being measured has a new version: the session adds only its new rows (19.15).
        `extended` false: not here (a summary, operations, a group …); the page opens it again."""
        s = _session(session_id)
        with quiet_writing(), collect_warnings() as warns:
            done = s.extend(body.version)
        return {"extended": done, "full": [list(s.full[0]), list(s.full[1])], "data_labels": s.data_labels(), "warnings": warns + (taken := s.take_notes()),
                "causes": log.causes_of(warns, taken)}

    @app.post("/api/explore/{session_id}/pick")
    def explore_pick(session_id: str, body: ExplorePickBody):
        """The stored point or cell at a pixel of the last picture, read from the full data."""
        return {"pick": _session(session_id).pick(body.x, body.y)}

    @app.post("/api/explore/{session_id}/cursors")
    def explore_cursors(session_id: str, body: CursorsBody):
        """The cursors snapped to the stored data, their read-outs and (maps) the cuts through
        them: everything the page draws for one cursor state (reading.py)."""
        s = _session(session_id)
        s.last_used = time.monotonic()
        with s.lock:
            return reading.cursors(s, body.cursors, body.type, {"xlim": body.xlim, "ylim": body.ylim},
                                   (body.width, body.height), body.cuts, body.lines, body.every, body.at_line,
                                   cfg.settings()["explore"]["line_traces"], body.together)

    @app.post("/api/explore/{session_id}/find")
    def explore_find(session_id: str, body: FindBody):
        """Where the maximum, minimum or peak is, in a range of the stored data."""
        s = _session(session_id)
        with s.lock:
            return reading.find(s, body.what, body.xlim, body.ylim, body.trace, body.at, body.cuts)

    @app.post("/api/explore/{session_id}/histogram")
    def explore_histogram(session_id: str, body: HistogramBody):
        """The map's values counted (with these view settings), for the contrast control."""
        s = _session(session_id)
        with s.lock:
            if body.settings is not None:
                s.apply(body.settings)
            return reading.histogram(s)

    @app.post("/api/explore/{session_id}/calculate")
    def explore_calculate(session_id: str, body: CalculateBody):
        """The delay (s) or rotation (degrees) that straightens the data in a range."""
        return _session(session_id).calculate(body.what, body.index, body.xlim, body.trace)

    @app.post("/api/explore/{session_id}/save-cut")
    def explore_save_cut(session_id: str, body: SaveCutBody):
        """Save a cut (a map's row or column, or a trace) as a new .lbd file; without a path,
        suggest one next to the file."""
        s = _session(session_id)
        _refuse_read_only(s, "save a cut of")
        if body.path is None:
            return {"path": str(reading.suggest_cut_path(s, body.which, body.index, body.trace))}
        target = Path(body.path).expanduser().resolve()
        if target.parent != s.path.resolve().parent and _key(target) not in state.chosen:   # next to its file: allowed
            state.check_allowed(str(target.parent))
        with s.lock:
            saved = reading.save_cut(s, body.which, body.index, target, body.trace)
        if _key(s.path.resolve()) in state.opened:              # a file opened by double-click: so is its cut
            state.opened.add(_key(saved))
        return {"path": str(saved)}

    # -- plan 30, 3a: plugins in Explore (plugin_explore.py) ------------------------------------------

    def _plugins_if_any() -> Any:
        """The viewer's plugins, or None when plugins are off for this viewer."""
        plugins = state.plugins
        return plugins if plugins.enabled else None

    @app.post("/api/explore/{session_id}/stop-plugin")
    def explore_stop_plugin(session_id: str):
        """Stop the plugin's step running for this panel's picture: a newer picture is wanted (the
        older answer is dropped). Nothing running: nothing to do."""
        s = _session(session_id)
        call = getattr(s, "plugin_call", None)
        stopped = False
        if call is not None and state.plugins.enabled:
            try:
                stopped = bool(state.plugins.host.stop(call))
            except Exception:                         # noqa: BLE001 - it ended meanwhile
                stopped = False
        return {"stopped": stopped}

    @app.post("/api/explore/{session_id}/analyses")
    def explore_analysis_start(session_id: str, body: AnalysisBody):
        """Start a plugin's analysis on what the panel shows; its rows come with
        GET .../analyses/{run} (per row, with progress; Stop keeps the rows done)."""
        from . import plugin_explore

        s = _session(session_id)
        s.last_used = time.monotonic()
        plugins = _plugins_if_any()
        if plugins is None:
            raise HTTPException(409, "plugins are turned off in this viewer; start it again without --no-plugins")
        run = plugin_explore.start_analysis(s, plugins, body.plugin, body.name, body.params, body.along, body.trace,
                                            body.seed, body.over)
        return run.page()

    @app.post("/api/explore/{session_id}/analyses/{run_id}/keep")
    def explore_analysis_keep(session_id: str, run_id: int):
        """Keep in file (plan 35 §9): the run's results as values in the file's part for its plugin,
        proposed as a plugin's results are (written only once the user confirms)."""
        from . import plugin_explore, plugin_results

        s = _session(session_id)
        run = plugin_explore.run_of(s, run_id)
        try:
            return {"proposals": [plugin_explore.keep_in_file(state, s, run)]}
        except plugin_results.Refused as e:
            raise HTTPException(409, str(e)) from None

    @app.post("/api/explore/{session_id}/analysis-tab/{what}")
    def explore_analysis_tab(session_id: str, what: str, body: AnalysisTabBody):
        """An analysis in a tab (analysis_tab.py): `run` it on one curve or all (polled as any
        analysis), `shown` (its numbers and curves for the panel now), `start` (where it would start), `describe` (the further fields its settings need),
        `copy` (the numbers as text), `save` (ask to save every curve's in the file)."""
        from . import analysis_tab, plugin_results

        s = _session(session_id)
        s.last_used = time.monotonic()
        plugins = _plugins_if_any()
        of = (body.plugin, body.name, body.value)
        analysis_tab.follow(s, body.settings)
        s = analysis_tab.panel_of(s, body.value, body.x)
        if s is None and what == "shown":
            return analysis_tab.nothing_shown(analysis_tab.NO_PLANE)
        if s is None:
            raise HTTPException(400, analysis_tab.NO_PLANE)
        if what == "shown":
            return jsonable(analysis_tab.shown(s, plugins, *of, body.at))
        if what == "copy":
            return {"text": analysis_tab.copy_text(s, plugins, *of, body.at)}
        if plugins is None:
            raise HTTPException(409, "plugins are turned off in this viewer; start it again without --no-plugins")
        if what == "run":
            return analysis_tab.start(s, plugins, *of, body.params, body.scope, body.at).page()
        if what == "describe":
            return jsonable(analysis_tab.describe(s, plugins, body.plugin, body.name, body.params))
        if what == "start":
            return jsonable(analysis_tab.start_numbers(s, plugins, *of, body.params, body.at))
        if what == "remove":                           # a run that isn't in the file (asked first by the page)
            key = analysis_tab.key_for(s, plugins, *of, None if body.along is None else (body.along, body.across))
            if not analysis_tab.store().remove(s.path, key, body.run):
                raise HTTPException(409, "these results were saved, removed or made again since: look at them again")
            return {"ok": True}
        if what == "save":
            try:
                return {"proposals": [analysis_tab.propose(state, s, *of, body.run, None if body.along is None else (body.along, body.across))]}
            except plugin_results.Refused as e:
                raise HTTPException(409, str(e)) from None
        raise HTTPException(404, f"nothing called {what!r}")

    @app.get("/api/explore/{session_id}/analyses/{run_id}")
    def explore_analysis(session_id: str, run_id: int, since: int = Query(0, ge=0)):
        """An analysis's state and its rows from `since`."""
        from . import plugin_explore

        s = _session(session_id)
        s.last_used = time.monotonic()
        return jsonable(plugin_explore.run_of(s, run_id).page(since))

    @app.post("/api/explore/{session_id}/analyses/{run_id}/stop")
    def explore_analysis_stop(session_id: str, run_id: int):
        """Stop an analysis: the rows done stay."""
        from . import plugin_explore

        run = plugin_explore.run_of(_session(session_id), run_id)
        plugin_explore.stop(state.plugins, run)
        return {"stopping": run.id}

    @app.get("/api/explore/{session_id}/analyses/{run_id}/copy")
    def explore_analysis_copy(session_id: str, run_id: int):
        """The results as tab-separated text (stored units in the headings)."""
        from . import plugin_explore

        return {"text": plugin_explore.copy_text(plugin_explore.run_of(_session(session_id), run_id))}

    @app.post("/api/explore/{session_id}/analyses/{run_id}/save")
    def explore_analysis_save(session_id: str, run_id: int, body: AnalysisSaveBody):
        """Save the results as a new .lbd file (LBD writes it; never over an existing file);
        without a path, suggest one next to the file."""
        from . import plugin_explore

        s = _session(session_id)
        _refuse_read_only(s, "save the results of an analysis of")   # plan 30e (3b): convert it first
        run = plugin_explore.run_of(s, run_id)
        if body.path is None:
            return {"path": str(plugin_explore.suggest_path(s, run))}
        target = Path(body.path).expanduser().resolve()
        if target.parent != s.path.resolve().parent and _key(target) not in state.chosen:   # next to its file: allowed
            state.check_allowed(str(target.parent))
        saved, notes = plugin_explore.save_results(run, target)
        if _key(s.path.resolve()) in state.opened:              # a file opened by double-click: so is its result
            state.opened.add(_key(saved))
        return {"path": str(saved), "notes": notes}

    def _export_tables(body: ExportBody) -> Tuple[List[ExploreSession], Any, List[str]]:
        """The panels' sessions, the one table of the file (the first panel and those sharing
        its axes), and the panels left out."""
        sessions = [_session(sid) for sid in body.sessions]
        if not sessions:
            raise HTTPException(400, "no panel to save")
        for s in sessions:
            _refuse_read_only(s, "save the numbers of")
        if body.zoomed and (not body.views or len(body.views) != len(sessions)):
            raise HTTPException(400, "the zoomed range needs each panel's view")
        names = body.names or [f"Panel {k + 1}" for k in range(len(sessions))]
        if body.cuts is not None:
            if len(body.cuts) != len(sessions):
                raise HTTPException(400, "a cut is needed for each panel")
            parts, held = [], []
            for k, (s, c) in enumerate(zip(sessions, body.cuts)):
                s.last_used = time.monotonic()
                try:
                    parts.append(csv_export.cut_table(s, c.get("which"), c.get("index") or {}, c.get("trace"), body.numbers))
                    held.append(k)
                except (ExploreError, KeyError):         # another panel without this cut: left out, and said
                    if k == 0:
                        raise
            table, kept = csv_export.one_cut(parts)
            kept = [held[k] for k in kept]
            return sessions, table, [names[k] for k in range(len(sessions)) if k not in kept]
        tables = []
        for k, s in enumerate(sessions):
            s.last_used = time.monotonic()
            view = body.views[k] if body.zoomed else None
            tables.append(csv_export.session_table(s, body.numbers, view))
        table, kept = csv_export.one_table(tables)
        left = [names[k] for k in range(len(sessions)) if k not in kept]
        return sessions, table, left

    @app.post("/api/explore/export-csv")
    def explore_export_csv(body: ExportBody):
        """Save what panels show as CSV. Without a path: a file name next to the data, the size
        and warnings, and the choices that aren't possible (with why). With a path: start
        writing in the background ({job}; progress from /api/exports)."""
        if body.path is None and body.cuts and body.sessions:
            # a cut asked for numbers it can't hold (as shown, with operations on): the answer
            # still says which choices can be made, so the dialog takes one (F-1214)
            first, c = _session(body.sessions[0]), body.cuts[0]
            why = csv_export.cut_options(first).get(body.numbers)
            if why:
                return {"path": str(csv_export.suggest_cut_csv(first, c.get("which"), c.get("index") or {}, c.get("trace"))),
                        "options": csv_export.cut_options(first), "error": why, "estimate": None,
                        "left_out": [], "columns": []}
        sessions, table, left_out = _export_tables(body)
        s = sessions[0]
        if body.path is None:
            c = body.cuts[0] if body.cuts else None
            out = {"path": str(csv_export.suggest_cut_csv(s, c.get("which"), c.get("index") or {}, c.get("trace")) if c
                               else csv_export.suggest_path(s)),
                   "options": csv_export.cut_options(s) if c else csv_export.options(s), "error": None,
                   "left_out": left_out, "columns": csv_export.column_names(table)}
            try:
                out["estimate"] = csv_export.plan([table], body.layout, body.rows_are)
            except ValueError as e:
                out["estimate"], out["error"] = None, str(e)
            return out
        target = Path(body.path).expanduser().resolve()
        chosen = _key(target) in state.chosen             # in the system's dialog, which asked before replacing
        if target.parent != s.path.resolve().parent and not chosen:     # next to its file is always allowed
            state.check_allowed(str(target.parent))
        csv_export.check_target(target, replace=chosen)
        if body.layout == "matrix":
            table.check_matrix()
        job = state.exports.start([(table, target)], body.layout, body.rows_are)
        state.chosen.discard(_key(target))                # that yes was for this once: the dialog asks again
        return {"job": job, "paths": [str(target)]}

    @app.post("/api/file-csv")
    def file_csv(body: FileCsvBody):
        """The whole file as CSV: one group of values (those on the same axes), as stored. Without
        a path: its groups, a file name and the size. With a path: start writing ({job})."""
        p = state.check_allowed(body.file)
        groups = whole_file.groups(p)
        if not groups:
            raise HTTPException(400, f"{p.name} has only single numbers: there is no table to save")
        key = body.group or groups[0].key
        if body.path is None:
            out = {"path": str(csv_export.suggest_file_csv(p, key)), "error": None, "left_out": [], "group": key,
                   "options": {"stored": None, "both": None, "zoomed": None},
                   "groups": [{"key": g.key, "label": g.label, "rows": g.rows} for g in groups]}
            with lbd.open(p) as d:
                t = whole_file.FileTable(d, key)
                out["columns"] = csv_export.column_names(t)
                try:
                    out["estimate"] = csv_export.plan([t], body.layout, body.rows_are)
                except ValueError as e:
                    out["estimate"], out["error"] = None, str(e)
            return out
        target = Path(body.path).expanduser().resolve()
        chosen = _key(target) in state.chosen             # in the system's dialog, which asked before replacing
        if target.parent != p.parent and not chosen:      # next to its file is always allowed
            state.check_allowed(str(target.parent))
        csv_export.check_target(target, replace=chosen)
        table = whole_file.file_table(p, key)
        if body.layout == "matrix":
            try:
                table.check_matrix()
            except ValueError:
                table.close()
                raise
        job = state.exports.start([(table, target)], body.layout, body.rows_are)
        state.chosen.discard(_key(target))                # that yes was for this once: the dialog asks again
        return {"job": job, "paths": [str(target)]}

    @app.get("/api/exports")
    def exports_now():
        """CSV files being written (and those finished in the last minutes): fraction, state, error."""
        return {"jobs": state.exports.info()}

    @app.post("/api/exports/cancel")
    def exports_cancel(body: JobBody):
        if not state.exports.cancel(body.job):
            raise HTTPException(404, "this file isn't being written any more")
        return {"ok": True}

    # -- the one list of jobs (jobs.py, plan 30 step 0d): Save as CSV, later plugins' long work

    @app.get("/api/jobs")
    def jobs_now():
        """Every job running and those ended in the last minutes: title, owner, state, fraction,
        what it does now, each item's state; `revision` grows with every change the pages show
        (the long poll's event "jobs_changed" carries it)."""
        return {"revision": state.jobs.revision, "jobs": state.jobs.list()}

    @app.post("/api/jobs/stop")
    def jobs_stop(body: JobBody):
        """Stop a job at its next step; what it finished stays."""
        if not state.jobs.stop(body.job):
            raise HTTPException(404, "this job isn't running any more")
        return {"ok": True}

    @app.delete("/api/explore/{session_id}")
    def explore_close(session_id: str):
        state.explore.close(session_id)
        return {"ok": True}

    @app.post("/api/pick-save")
    def pick_save(body: PickSaveBody):
        """The system's Save dialog, in the data file's folder (no file: the Documents folder) with
        a name filled in: {"path"}, None if cancelled; 501 where there is no dialog. The path chosen
        may then be written (the dialog asked before replacing a file), except over a data file.
        LBD's own window saves every download this way (plan 40): it has no download folder."""
        p = state.check_allowed(body.path) if body.path else None
        if body.fmt not in SAVE_FORMATS:
            raise HTTPException(400, f"unknown file type {body.fmt!r}; one of {', '.join(SAVE_FORMATS)}")
        folder = p.parent if p else next((d for d in (Path.home() / "Documents", Path.home()) if d.is_dir()), Path.home())
        chosen = native_save_dialog(folder, body.name, body.fmt, body.title, "choose a name here instead")
        if chosen is None:
            return {"path": None}
        target = Path(chosen).expanduser().resolve()
        if not target.suffix:                           # macOS's dialog doesn't add the extension itself
            target = target.with_name(f"{target.name}.{body.fmt}")
        if target.suffix.lower() != f".{body.fmt}":
            raise HTTPException(400, f"{target.name}: the name must end in .{body.fmt}; nothing was saved")
        if (p is not None and target == p) or (body.fmt == "lbd" and target.exists()):
            raise HTTPException(400, f"{target.name} is a data file and isn't replaced; choose another name")
        state.chosen.add(_key(target))
        return {"path": str(target)}

    @app.post("/api/save-picture")
    @app.post("/api/save-file")
    async def save_picture(request: Request, path: str = Query(...)):
        """Write a picture made in the page (the request's body, PNG), or a file the page got from
        the viewer (LBD's own window, plan 40), to a path chosen with /api/pick-save."""
        target = Path(path).expanduser().resolve()
        if _key(target) not in state.chosen:
            raise HTTPException(403, "this file wasn't chosen in the Save dialog")
        data = await request.body()
        try:
            files.write_whole(target, data)
        except OSError as e:
            raise HTTPException(400, f"{target.name} couldn't be written ({e}); nothing was saved") from None
        state.chosen.discard(_key(target))
        return {"path": str(target)}

    def _export(body: RenderBody) -> Tuple[Path, str, bytes, str, List[str]]:
        """Render a figure for export: (data file, format, bytes, default file name, warnings)."""
        p = state.check_allowed(body.path)
        refuse_figure(p)
        fmt = rnd.check_format(body.format)
        notes: List[str] = []
        with collect_warnings() as warns:
            style, _ = _style_for(body, p, notes)
            data, spec, drawn = draw_figure(p, body.spec, style, fmt, False, saved=not body.whole)
        warns = _merged(warns, drawn)
        name = rnd.safe_filename(f"{p.stem}_{'_'.join(spec['values'])}") + f".{fmt}"
        return p, fmt, data, name, notes + warns

    @app.post("/api/export")
    def export(body: RenderBody):
        """The figure as a download (used where there is no save dialog)."""
        _, fmt, data, name, warns = _export(body)
        headers = {"Content-Disposition": f'attachment; filename="{name}"'}
        if warns:
            headers["X-LBD-Warnings"] = json.dumps(warns, ensure_ascii=True)
        return Response(data, media_type=rnd.FORMATS[fmt], headers=headers)

    @app.post("/api/export/save")
    def export_save(body: RenderBody):
        """Render, then ask where to save with the system's "Save as" dialog, starting in the data
        file's folder with the default name filled in. {"path": null} if cancelled."""
        p, fmt, data, name, warns = _export(body)  # errors show before the dialog, not after it
        chosen = native_save_dialog(p.parent, name, fmt)
        if chosen is None:
            return {"path": None, "warnings": warns}
        target = Path(chosen)
        if not target.suffix:  # macOS's dialog doesn't add the extension itself
            asked, target = target.name, target.with_name(f"{target.name}.{fmt}")
            if os.path.lexists(target):   # the dialog asked about `asked`, not about this file (review 30e #11)
                raise HTTPException(409, f"{target.name} already exists, and the Save dialog asked only about {asked}; "
                                         f"choose the name with its ending ({target.name}) to replace it. Nothing was saved.")
        suffix = target.suffix.lower().lstrip(".")
        if {"jpeg": "jpg", "tif": "tiff"}.get(suffix, suffix) != fmt:
            raise HTTPException(400, f"{target.name}: this is a {fmt.upper()} figure, so the name must end in .{fmt}; nothing was saved")
        try:
            files.write_whole(target, data)
        except OSError as e:
            raise HTTPException(400, f"couldn't save {target}: {e.strerror or e}")
        return {"path": str(target), "warnings": warns}

    # -- a plugin's exporter (plan 30e, lane 3e): Figure → Export and Explore's Save as CSV dialog.
    #    The data is made ready first (its errors show before the dialog); the plugin writes a
    #    temporary file beside the target, renamed by LBD once the call worked (plugin_outputs.py).
    @app.exception_handler(plugin_outputs.OutputRefused)
    @app.exception_handler(plugin_outputs.ExportFailed)
    async def _output_refused(request: Request, exc: ValueError):
        return _answer(request, exc, 400, {"detail": str(exc)})

    @app.post("/api/plugins/{plugin_id}/export")
    def plugin_export(plugin_id: str, body: PluginExportBody):
        """Export with one of a plugin's exporters: {"path": the file written, or null if the Save
        dialog was cancelled; "warnings"; "result": the call's}. A long export is listed in Jobs."""
        found = state.plugins.get_on(plugin_id)
        try:
            c = found.manifest.contribution("exporters", body.name)
        except KeyError:
            raise HTTPException(404, f"{found.name} has no export format named {body.name!r}") from None
        s = _session(body.session) if body.session else None
        p = s.path if s is not None else state.check_allowed(body.path)
        given: Dict[str, Any] = {}
        notes: List[str] = []
        if c.takes == "file":
            if scan.is_writing(p.name):
                raise HTTPException(409, f"{p.name} is being measured; export it as {c.title} once it is finished")
            given["source"] = str(p)
        elif c.takes == "table":
            if s is not None:
                table = csv_export.session_table(s)
            else:
                refuse_figure(p)
                from lbd.plot import api as lp_api, tables

                rb = RenderBody(path=body.path, spec=body.spec, preset=body.preset, style=body.style, whole=body.whole)
                with collect_warnings() as warns:
                    style, _ = _style_for(rb, p, notes)
                    spec = {k: v for k, v in (body.spec or {}).items() if k in lp_api.SPEC_KEYS}
                    table = tables.table(p, style=style, file_style=False, **spec)
                notes += warns
            given["table"] = plugin_outputs.table_for_plugin(table)
        else:                                            # "figure": the figure as Export draws it, as SVG
            rb = RenderBody(path=body.path, spec=body.spec, preset=body.preset, style=body.style, whole=body.whole,
                            format="svg")
            _, _, data, _, warns = _export(rb)
            notes += warns
            given["figure"] = data.decode("utf-8")
        chosen = native_save_dialog(p.parent, plugin_outputs.default_name(p, c.suffix), c.suffix.lstrip("."),
                                    f"Export as {c.title}", "this export needs the system's Save dialog")
        if chosen is None:
            return {"path": None, "warnings": notes}
        target = plugin_outputs.check_target(chosen, c.suffix, [p])
        temp = plugin_outputs.temp_for(target)
        given["target"] = str(temp)
        try:
            result = plugin_jobs.call(state.plugins, state.jobs, plugin_id, "exporters", c.name, body.parameters,
                                      call_id=body.call, files=[], title=f"Export as {c.title}: {target.name}",
                                      given=given, writable=[str(temp)], where=str(p),
                                      protect=[str(p)] if c.takes == "file" else [])
            from lbd.plugins.calling import who
            plugin_outputs.finish_export(temp, target, who(found.name, found.version, c.title))
        except Exception as e:                           # a temporary file left behind is said with the failure
            left = plugin_outputs.drop_temp(temp)
            if left is not None:
                e.left = left                            # type: ignore[attr-defined]  (the answer's `left`)
                if not isinstance(e, plugin_host.PluginFailure):
                    e.args = (f"{str(e).rstrip('.')}. Also, {left}",)
            raise
        return {"path": str(target), "warnings": notes + list(result.warnings),
                "result": jsonable({**plugin_state.result_json(result), **result.extras()})}

    # -- background automation (plan 30e, lane 3e; plugin_automation.py): off until turned on per
    #    folder in Settings → Plugins; the rules live in settings.json on this computer.
    @app.exception_handler(plugin_automation.AutomationRefused)
    async def _automation_refused(request: Request, exc: ValueError):
        return _answer(request, exc, 400, {"detail": str(exc)})

    @app.get("/api/plugin-automations")
    def automations_list():
        """The automations turned on: [{plugin, name, folder, output, parameters, last}]."""
        return {"automations": state.automations.listing() if state.plugins.enabled else []}

    @app.post("/api/plugin-automations/on")
    def automations_on(body: AutomationBody):
        """Turn an automation on for a folder (the files there now are left alone)."""
        if not body.output:
            raise HTTPException(400, "choose the folder the automation's results go into")
        state.automations.turn_on(body.plugin, body.name, body.folder, body.output, body.parameters)
        return {"automations": state.automations.listing()}

    @app.post("/api/plugin-automations/pick-folder")
    def automations_pick_folder(body: Dict[str, Any] = Body(...)):
        """The system's folder dialog: the folder to watch ("watched") or for the results ("output")."""
        what = body.get("what")
        if what not in ("watched", "output"):
            raise HTTPException(400, "what: \"watched\" or \"output\"")
        return {"path": native_folder_dialog("Choose the folder to watch" if what == "watched"
                                             else "Choose the folder for its results")}

    # -- a plugin's own screen (plan 30e, lane 3e; 30-implementation §0.10): its page's files, shown
    #    in an <iframe sandbox="allow-scripts"> (PluginScreen.tsx). Outside /api/: no token is
    #    asked, and none is ever given; the answer's CSP is sandboxed too (a unique origin even if
    #    opened directly), runs only scripts from the plugin's own folder and LBD's lbd-screen.js,
    #    and may connect nowhere: the screen talks to LBD only by postMessage (lbd.call, …).
    @app.get("/plugin-ui/lbd-screen.js")
    def plugin_screen_script():
        """LBD's script for a plugin's screen: `lbd.call`, `lbd.selection`, `lbd.toast`, `lbd.theme`."""
        return Response(PLUGIN_SCREEN_JS, media_type="text/javascript",
                        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-cache"})

    @app.get("/plugin-ui/lbd-screen.css")
    def plugin_screen_style():
        """LBD's look for a plugin's screen that links it."""
        return Response(PLUGIN_SCREEN_CSS, media_type="text/css",
                        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-cache"})

    @app.get("/plugin-ui/{plugin_id}/{key}/{path:path}")
    def plugin_screen_file(plugin_id: str, key: str, path: str, request: Request):
        """A file of a plugin's screen: under the folder of one of its pages' `ui` in its package,
        only while the plugin is on; HTML, scripts, styles, pictures and fonts only. `key`: the key of
        one opening of this plugin's screen (screen-opening; ScreenOpenings), so another website
        can't tell which plugins are on (review 30e #17) and a screen can't load another plugin's
        (review 2 #2). The path is checked as text before
        anything touches the disk (#1: on Windows `//host/…` or `\\\\host\\…` makes Windows
        contact that host), then resolved and checked again (links)."""
        nothing = HTTPException(404, "no such screen file")
        opened = state.screen_openings.plugin_of(key)        # this opening's key, for this plugin only
        if opened is None or not secrets.compare_digest(opened.encode(), plugin_id.encode()):
            raise nothing
        try:
            from lbd.plugins.manifest import package_path     # a file in a plugin's package, checked as text

            package_path(path)
            found = state.plugins.get_on(plugin_id)
        except (ValueError, plugin_state.PluginRefused):
            raise nothing from None
        uis = [p.ui for p in found.manifest.contributions.pages]
        if not any(PurePosixPath(ui).parent in PurePosixPath(path).parents for ui in uis):   # as text: no disk yet
            raise HTTPException(404, f"{found.name} has no screen file {path!r}")
        package = Path(found.where).parent.resolve()
        folders = {(package / ui).resolve().parent for ui in uis}
        target = (package / path).resolve()
        suffix = target.suffix.lower()
        if not any(f == target.parent or f in target.parents for f in folders) or suffix not in PLUGIN_SCREEN_TYPES \
                or not target.is_file():
            raise HTTPException(404, f"{found.name} has no screen file {path!r}")
        if target.stat().st_size > PLUGIN_SCREEN_MAX:
            raise HTTPException(400, f"{found.name}'s screen file {path!r} is larger than 4 MB")
        data = target.read_bytes()
        if len(data) > PLUGIN_SCREEN_MAX:                              # grew since (as the icon route)
            raise HTTPException(400, f"{found.name}'s screen file {path!r} is larger than 4 MB")
        if suffix == ".html":
            proof = state.screen_openings.proof_once(key)     # the opening's own document only (review 2 #2)
            if proof is not None:
                data = with_proof(data, proof)
        base = str(request.base_url).rstrip("/")
        return Response(data, media_type=PLUGIN_SCREEN_TYPES[suffix],
                        headers={"Content-Security-Policy": plugin_screen_csp(base, plugin_id, key),
                                 "X-Content-Type-Options": "nosniff", "Cache-Control": "no-cache",
                                 "Referrer-Policy": "no-referrer"})

    @app.post("/api/plugin-automations/off")
    def automations_off(body: AutomationBody):
        state.automations.turn_off(body.plugin, body.name, body.folder)
        return {"automations": state.automations.listing()}

    # -- styles

    @app.get("/api/styles")
    def list_styles():
        # `renamed_from`: a page showing an old name finds the preset's new one (F-1702)
        default = cfg.settings()["default_style"]
        plugin_draw.declare()                # the presets of the plugins that are on (plan 30, 3c)
        return [{"name": n, "builtin": cfg.is_builtin(n), "customized": cfg.is_customized(n),
                 "default": n == default, "renamed_from": cfg.store.renamed_from(n),
                 **({"plugin": p} if (p := cfg.store.plugin_of(n)) else {}),
                 **({"title": t} if (t := cfg.store.title_of(n)) else {})} for n in cfg.style_names()]

    @app.get("/api/fonts")
    def fonts():
        """Font families installed on this computer (what a style's font may be), plus generic ones."""
        from matplotlib import font_manager

        installed = sorted({f.name for f in font_manager.fontManager.ttflist}, key=str.lower)
        return {"installed": installed, "generic": ["sans-serif", "serif", "monospace"]}

    @app.get("/api/editor/words")
    def editor_words():
        """What the JSON editor suggests (plan 20a §7.4, plan 28a): the calls' targets, methods per
        target and patch classes; the properties the view's groups take (`axes`, `right_axes`,
        `lines`, `mappable`, each view call's arguments); the rcParams a style may set and each
        style call's arguments; the lists a style form offers."""
        from matplotlib.markers import MarkerStyle

        from lbd.plot import view as views
        from lbd.plot.rcparams import rcparam_problem
        from lbd.plot.style import CALLS
        from lbd.plot.units import PREFIXES

        return {**rnd.call_words(),
                "axes": views.axes_properties(), "right_axes": views.axes_properties(right=True),
                "lines": sorted(views.line_properties()), "mappable": list(views.MAPPABLE_KEYS),
                "view_kwargs": {"colorbar": [*CALLS["colorbar"].allowed(), "label"],
                                "view_init": CALLS["view_init"].allowed(), "set_box_aspect": ["aspect", "zoom"]},
                "rcparams": sorted(k for k in matplotlib.rcParams if rcparam_problem(k) is None),
                "style_kwargs": {name: rule.allowed() for name, rule in CALLS.items()},
                # lists a style form offers (`x-choices` in the style schema; prefixes of fixed scales)
                "cmaps": sorted(matplotlib.colormaps, key=lambda c: (c.endswith("_r"), c.lower())),
                "markers": [m for m in MarkerStyle.markers if isinstance(m, str) and m not in ("None", "none", " ", "")],
                "prefixes": [p for p in PREFIXES if p]}

    @app.post("/api/check/style")
    def check_style(body: Dict[str, Any] = Body(...)):
        """A style (partial) checked as Apply would use it: 400 with `problems` [{path, message}]."""
        style_from_dict(body.get("style"))
        return {"ok": True}

    @app.post("/api/check/calls")
    def check_calls_body(body: Dict[str, Any] = Body(...)):
        """A view's `calls` checked as Apply would use them: 400 with `problems` [{path: "calls[i]",
        message}]."""
        if "calls" not in body:
            raise HTTPException(400, "send the calls: {\"calls\": [{\"method\": \"axvline\", \"args\": [7e9]}]}")
        rnd.check_calls(body["calls"])
        return {"ok": True}

    @app.get("/api/style-catalogue")
    def style_catalogue():
        """Everything the style forms need (plan 28a §6): every rcParam of this matplotlib (kind of
        value, matplotlib's default, the built-in value, allowed / refused / set by LBD with why,
        help, bounds, the common ones in LBD's words), the calls' arguments, and the schema of LBD's
        own parts."""
        return _catalogue()

    @app.post("/api/style/cycle")
    def style_cycle(body: Dict[str, Any] = Body(...)):
        """A property cycle's text (`axes.prop_cycle`) as a table, read by matplotlib itself (plan
        29 item 5): {props, entries, problem, colours, plain}. `text` null: matplotlib's default
        cycle. `colours`: what C0, C1 … stand for (the cycle's colours; matplotlib's when it has
        none); `plain`: the text the table is written as (cycle-text).
        A text that can't be a cycle is an answer too: `problem` says why, with no entries."""
        from matplotlib.colors import to_hex

        from lbd.plot.rcparams import cycle_colours, cycle_table, cycle_text

        text = body.get("text")
        if text is not None and not isinstance(text, str):
            raise HTTPException(400, "send the cycle's text: {\"text\": \"cycler('color', ['#000000'])\"}")
        table = cycle_table(text)
        # colours given as numbers (matplotlib's own default cycle) as #rrggbb, for the swatches
        table["colours"] = [] if table["problem"] else [c if isinstance(c, str) else to_hex(c, keep_alpha=len(c) == 4)
                                                         for c in cycle_colours(text)]
        # the text the table is written as (a text written another way stays until edited)
        table["plain"] = None if table["problem"] else cycle_text(table["props"], table["entries"])["text"]
        return table

    @app.post("/api/style/cycle-text")
    def style_cycle_text(body: Dict[str, Any] = Body(...)):
        """A property cycle given as a table ({props, entries}, as /api/style/cycle answers) written
        as text in one plain form, checked by matplotlib and read back (plan 29 item 5): {text,
        problem, cell}. A value that can't be is an answer too: `problem` says why and `cell`
        ({entry, prop}) where; no text."""
        from lbd.plot.rcparams import cycle_text

        return cycle_text(body.get("props"), body.get("entries"))

    @app.get("/api/older-styles")
    def older_styles():
        """The preset files an older LBD made (style version 3 or before): not read and not
        converted (plan 28a, D3); the Styles page lists them to delete or make again."""
        return {"older": [{"name": n, "text": f"'{n}' was made by an older LBD and is not used: older styles are "
                                              "not converted. Delete it, or make it again in this LBD"}
                          for n in cfg.store.older_names()]}

    def _saved_style_name(p: Path) -> Optional[str]:
        """The preset name a data file was saved with (`/plot` `style_name`), or None."""
        import h5py

        with h5py.File(p, "r") as f:
            v = f["plot"].attrs.get("style_name") if "plot" in f else None
        return v.decode() if isinstance(v, bytes) else (str(v) if v is not None else None)

    def _style_users(name: str) -> List[Dict[str, Any]]:
        """The Library's files saved with preset `name` or one of its old names, newest first."""
        names = [name] + (cfg.store.renamed_from(name) if name in cfg.style_names() else [])
        found = []
        for n in names:
            found += [{**f, "style_name": n} for f in state.library.style_users(n)]
        found.sort(key=lambda f: f.get("mtime") or 0, reverse=True)
        return found

    def _compared(name: str) -> List[Dict[str, Any]]:
        """`_style_users` with how each file's saved style compares with this computer's preset
        (plan 30 §3c: by its settings, not only its name; a same-named preset can have other
        settings on another computer, or had them before it was changed here): `group` "same" (the
        same settings as this preset) or "other"; `differences` the settings that differ ({setting,
        file, computer}, as the Figure page lists them), None when its saved style can't be read
        here (`problem` says why); `version`, sent back with Update so a file changed since is
        skipped."""
        known = name in cfg.style_names()
        found = _style_users(name)
        for f in found:
            p = Path(f["path"])
            diff: Optional[List[Dict[str, Any]]] = None
            problem: Optional[str] = None
            with collect_warnings() as said:
                try:
                    f["version"] = file_version(p)
                    header = lbd.info(p)
                    if not known:
                        problem = f"there is no preset {name!r} on this computer"
                    elif saved_style(header) is None:
                        problem = "; ".join(said) or "it carries no complete style that this LBD reads"
                    else:
                        diff = saved_differences(header, cfg.store, preset=name)
                except (OSError, lbd.LBDError) as e:
                    problem = f"it can't be read: {e}"
            f.update(group="same" if diff == [] else "other", differences=diff, problem=problem)
        return found

    @app.get("/api/styles/{name}/files")
    def style_files(name: str):
        """The Library's files saved with this preset (plan 20a §11.11), or with one of its old
        names (Rename, plan 23 F-707), each with the `style_name` it was saved with, its `group`
        ("same": the same settings as this preset; "other": other settings, plan 30 §3c), `problem`
        (its saved style can't be read here, or None) and `version`: after the preset changes,
        they may be updated to it (POST)."""
        return {"files": [{k: v for k, v in f.items() if k != "differences"} for f in _compared(name)]}

    @app.get("/api/styles/{name}/files/differences")
    def style_files_differences(name: str):
        """The same files grouped by what updating them changes (plan 30 §3c): each group's
        `differences` (the settings that differ between the files' saved style and this preset,
        {setting, file, computer}; empty: the same settings; None: not known, `problem` says why)
        and its files' `paths`. The same settings first, then the larger groups."""
        groups: Dict[str, Dict[str, Any]] = {}
        for f in _compared(name):
            key = json.dumps([f["differences"], f["problem"]], sort_keys=True)
            g = groups.setdefault(key, {"group": f["group"], "differences": f["differences"],
                                        "problem": f["problem"], "paths": []})
            g["paths"].append(f["path"])
        return {"groups": sorted(groups.values(), key=lambda g: (g["group"] != "same", -len(g["paths"]), g["paths"][0]))}

    @app.post("/api/styles/{name}/files")
    def style_files_update(name: str, body: Dict[str, Any] = Body(...)):
        """Save this computer's preset `name` whole into the chosen files (their `style_base`, and
        `style_name`): their data, saved view and own style are not touched. Runs as a job (plan
        30 §3c: the status bar's Jobs, with progress and Stop; files done before Stop stay updated,
        the rest as they were): {job}, one item per file. A file being measured or that can't be
        written is left as it is, its item failed with why, and so is a file saved with another
        preset than this one or its old names (the page's list may be outdated: re-saved on the
        Figure page since, plan 23 decision 11) and one changed since its `versions` entry (the
        version the page was shown, by path; optional)."""
        from lbd.io import _apply_plot, _check_editable, _plot_changes

        if name not in cfg.style_names():
            raise HTTPException(404, f"no style named {name!r}")
        paths = [str(p) for p in body.get("paths") or []]
        if not paths:
            raise HTTPException(400, "no files chosen: tick the files to update")
        shown = body.get("versions") or {}
        users = {name, *cfg.store.renamed_from(name)}
        base = cfg.resolve(preset=name).model_dump(mode="json", exclude={"name"})   # the preset as it is now
        texts = _plot_changes(style_name=name, style_base=base)
        edits = cfg.settings()["library"]["data_file_edits"]

        def update(item: jobs.Item) -> str:
            raw = item.name
            try:
                p = state.check_allowed(raw)
            except HTTPException as e:
                raise ValueError(str(e.detail))
            if writing_status(str(p)) or p.name.lower().endswith(".writing"):
                raise ValueError("being measured: update it when it is finished")
            try:
                state.pages.check_unlocked(str(p))
                version = shown.get(raw) or file_version(p)     # the version checked is the one changed (plan 24)
                saved_as = _saved_style_name(p)
                if saved_as not in users:
                    raise ValueError(f"saved with {saved_as!r} since, not {name!r}: open it on the Figure page to "
                                     "change its style" if saved_as else
                                     f"saved with no preset, not {name!r}: open it on the Figure page to change its style")

                def change(f) -> None:
                    _check_editable(f, p)
                    _apply_plot(f, texts)
                files.edit_data_file(p, change, edits, expect=version, done=f"updated to the preset '{name}'")
            except (PageError, files.DataEditError, lbd.LBDError) as e:
                raise ValueError(str(e))
            return str(p)

        def work(job: jobs.Job) -> None:
            job.step(0.0, f"to '{name}'")
            job.each(update)

        job = state.jobs.start(f"Update files to '{name}'", "LBD", paths, work, path=paths[0])
        return {"job": job.id}

    @app.get("/api/style-defaults")
    def style_defaults():
        return {"defaults": Style().model_dump(), "schema": Style.model_json_schema()}

    @app.get("/api/style-preview")
    def style_preview_samples():
        """The built-in sample figures the Styles page's preview can draw (plan 21.4)."""
        return {"samples": samples.describe()}

    @app.post("/api/style-preview")
    def style_preview(body: StylePreviewBody):
        """A built-in sample figure drawn with a style as edited on the Styles page (plan 21.4):
        answered as /api/render answers. An unknown sample or an invalid style: 400 with why."""
        try:
            d = samples.sample(body.sample)
        except ValueError as e:
            raise HTTPException(400, str(e))
        with collect_warnings() as warns:
            style = style_from_dict(body.style or {})
            # a plugin's drawing parts (plan 30, 3c): drawn in its drawing worker, never here
            drawing = plugin_draw.for_figure(body.view) if body.view else []
            if drawing:
                r = plugin_draw.shared().run(drawing, plugin_draw.draw_sample, body.sample, body.view, style, CREATOR,
                                             limit=RENDER_LIMIT, what=f"the sample {body.sample}")
                (svg, spec), said = r.value, [log.Said(t, lbd.io.cause_of(c)) for c, t in r.warnings if plugin_draw.said(c)]
            else:
                svg, spec = rnd.render_dataset(d, body.view, style, fmt="svg", display=True, creator=CREATOR)
                said = []
        return {"svg": svg.decode("utf-8"), "spec": spec, "size_mm": list(style.size_mm),
                "warnings": _merged(warns, said)}

    @app.get("/api/styles/{name}")
    def get_style(name: str):
        plugin_draw.declare()                # a plugin's preset (plan 30, 3c)
        with collect_warnings() as warns:
            try:
                preset = cfg.preset(name)
            except KeyError:
                raise HTTPException(404, f"no style named {name!r}")
            resolved = cfg.resolve(preset=name).model_dump()
            # `preset` as stored; `known`, the part this LBD can edit; `kept`, what a newer LBD wrote
            # that this one can't use: shown read-only, kept by save and export (plan 23, F-700)
            kept = cfg.store.kept(name)
            known = _without(preset, kept)
        return {"name": name, "preset": preset, "known": known, "kept": kept, "resolved": resolved,
                "renamed_from": cfg.store.renamed_from(name),
                "version": cfg.store.version(name), "builtin": cfg.is_builtin(name),
                "customized": cfg.is_customized(name), "warnings": warns,
                **({"plugin": p} if (p := cfg.store.plugin_of(name)) else {})}

    def _without(data: Dict[str, Any], part: Dict[str, Any]) -> Dict[str, Any]:
        """`data` without the settings in `part` (and the sections that leaves empty)."""
        out: Dict[str, Any] = {}
        for k, v in data.items():
            if k not in part:
                out[k] = v
            elif isinstance(v, dict) and isinstance(part[k], dict):
                rest = _without(v, part[k])
                if rest:
                    out[k] = rest
        return out

    def _check_quantity_names(preset: Any) -> None:
        """A fixed scale keyed by an empty name never matches a value: refused on save (F-1708)."""
        q = preset.get("quantities") if isinstance(preset, dict) else None
        if isinstance(q, dict) and any(not str(k).strip() for k in q):
            raise HTTPException(400, "quantities: a fixed scale needs a value name (a value's name, "
                                     "'<value name>.<complex mode>' or its label)")

    @app.put("/api/styles/{name}")
    def put_style(name: str, body: PresetBody):
        from lbd.plot.presets import StyleConflict

        _check_quantity_names(body.preset)
        # both checked under the store's lock (plan 23, F-708): of two saves from one copy, one wins
        try:
            cfg.store.save(name, body.preset, if_version=body.if_version, new=body.new)
        except StyleConflict as e:
            raise HTTPException(409, str(e))
        state.pages.broadcast("styles_changed")
        return get_style(name)

    @app.post("/api/styles/{name}/rename")
    def rename_style(name: str, body: Dict[str, Any] = Body(...)):
        """Rename a preset (plan 23 decision 11): written under the new name, the default style moved
        to it if it was this one, then the old name removed. The preset remembers its old names, so
        Files using it… lists the files saved with them (F-703, F-707). Answers the styles list."""
        new = body.get("name")
        if not isinstance(new, str):
            raise HTTPException(400, "send the new name: {\"name\": \"…\"}")
        was_default = cfg.settings()["default_style"] == name

        def move_default() -> None:
            if was_default:
                cfg.set_default_style(new)

        try:
            cfg.store.rename(name, new.strip(), on_written=move_default)
        except KeyError:
            raise HTTPException(404, f"no style named {name!r}")
        state.pages.broadcast("styles_changed")
        return list_styles()

    @app.post("/api/styles/{name}/duplicate")
    def duplicate_style(name: str, body: Dict[str, Any] = Body(...)):
        """Duplicate a preset under a new name (F-1701): the copy holds what the preset holds, the
        settings kept from a newer LBD included. `preset`, if sent, is the Styles page's form (its
        unsaved changes too) in place of the stored settings this LBD knows; the kept part always
        comes from the stored preset. A new preset only: a name in use is 409. Answers the copy.

        Decision (F-1701, rule 3): Save view and Update files write the preset as this LBD draws
        it into a file's `style_base`; settings kept from a newer LBD stay in the preset only."""
        from lbd.plot.style import deep_merge

        new = body.get("name")
        if not isinstance(new, str) or not new.strip():
            raise HTTPException(400, "send the new name: {\"name\": \"…\"}")
        new = new.strip()
        if name not in cfg.style_names():
            raise HTTPException(404, f"no style named {name!r}")
        taken = next((n for n in cfg.style_names() if n.lower() == new.lower()), None)
        if taken is not None:
            raise HTTPException(409, f"a style named {taken!r} already exists; choose another name")
        form = body.get("preset")
        if form is not None and not isinstance(form, dict):
            raise HTTPException(400, "preset must be a JSON object { … }")
        _check_quantity_names(form)
        kept = cfg.store.kept(name)
        if form is None:
            data = cfg.preset(name)
        else:
            if "lbd_style" in form and is_older_style(form):
                raise OlderStyleError(older_style_text(form.get("lbd_style"), "the style sent"))
            # what the form sends is checked: 400 says why (its version is the copy's: this LBD's)
            from_dict({k: v for k, v in form.items() if k not in ("name", "lbd_style")})
            data = deep_merge(kept, form)
        with collect_warnings():      # the kept part, said when the preset is opened
            cfg.store.import_file(new, data)
        state.pages.broadcast("styles_changed")
        return get_style(new)

    @app.get("/api/styles/{name}/export")
    def export_style(name: str, format: str = Query("lbd")):
        """The complete style as a .lbd.json file, or matplotlib's .mplstyle. The .lbd.json file
        also carries what a newer LBD wrote into the preset that this one can't use (F-701)."""
        if name not in cfg.style_names():
            raise HTTPException(404, f"no style named {name!r}")
        with collect_warnings():      # told when the preset is opened; the export carries them
            s = cfg.resolve(preset=name)
        s.name = name
        fname = rnd.safe_filename(name)
        if format == "mpl":
            return Response(s.to_mplstyle(), media_type="text/plain; charset=utf-8",
                            headers={"Content-Disposition": f'attachment; filename="{fname}.mplstyle"'})
        if format != "lbd":
            raise HTTPException(400, "format must be 'lbd' or 'mpl'")
        from lbd.plot.style import deep_merge

        content = deep_merge(s.model_dump(), cfg.store.kept(name))
        return Response(json.dumps(content, indent=2, ensure_ascii=False),
                        media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="{fname}{STYLE_SUFFIX}"'})

    @app.post("/api/styles/import")
    def import_style(body: ImportBody):
        """A style file made a preset: a .lbd.json file (an older LBD's is refused, in words), or
        with format "mpl" a matplotlib .mplstyle file's text: its rcParams, each text value made
        matplotlib's JSON value; the lines that can't be used (refused, set by LBD, unknown,
        invalid) are left out and said in `warnings`, each naming its setting."""
        from lbd.plot.style import from_mplstyle

        content = body.content
        left_out: List[str] = []
        if body.format == "mpl":
            if not isinstance(content, str):
                raise HTTPException(400, "an .mplstyle file is text: send its content as a string")
            content, left_out = from_mplstyle(content, where="the .mplstyle file")
        elif isinstance(content, str):
            try:
                content = json.loads(content)
            except json.JSONDecodeError as e:
                raise HTTPException(400, f"not a valid style file (JSON): {e}")
        if not isinstance(content, dict):
            raise HTTPException(400, "a style file must contain a JSON object")
        refuse_older_style_file(content, "the imported style")
        # a style file from a newer LBD imports: what this one can't use is kept, and said (F-701)
        with collect_warnings() as warns:
            cfg.store.import_file(body.name, content, overwrite=body.overwrite)
        warns = left_out + warns
        state.pages.broadcast("styles_changed")
        out = get_style(body.name)
        return {**out, "warnings": warns + [w for w in out["warnings"] if w not in warns]}

    @app.get("/api/stylefile")
    def get_style_file(path: str = Query(...)):
        """A .lbd.json style file from one of the folders, fully resolved (for previewing it)."""
        p = state.check_allowed(path)
        content = read_style_file(p)
        with collect_warnings() as warns:
            s = style_file_style(p)                  # an older LBD's: 400 in words
        stem = p.name[: -len(STYLE_SUFFIX)] if p.name.endswith(STYLE_SUFFIX) else p.stem
        # `content`: the file as written, for Import as preset, so settings from a newer LBD are
        # kept (rule 4; the import keeps them, plan 23 F-701), not only what `resolved` holds
        return {"path": str(p), "name": s.name or stem, "description": s.description,
                "resolved": s.model_dump(), "content": content, "size": p.stat().st_size, "warnings": warns}

    # -- images (view only)

    @app.get("/api/image/info")
    def image_info(path: str = Query(...)):
        p = state.check_allowed(path)
        return images.info(p)

    @app.get("/api/image")
    def image_data(path: str = Query(...)):
        p = state.check_allowed(path)
        data, media = images.browser_bytes(p)
        headers = {"Cache-Control": "no-store"}
        if media == "image/svg+xml":
            headers["Content-Security-Policy"] = "script-src 'none'"  # an SVG may contain scripts
        return Response(data, media_type=media, headers=headers)

    @app.delete("/api/styles/{name}")
    def delete_style(name: str):
        try:
            cfg.delete_preset(name)
        except KeyError:
            raise HTTPException(404, f"no style named {name!r}")
        state.pages.broadcast("styles_changed")
        return list_styles()

    @app.api_route("/api/styles/{rest:path}", methods=["GET", "PUT", "POST", "DELETE"], include_in_schema=False)
    def style_not_routed(rest: str, request: Request):
        """A style URL no route above takes (after them all, F-1707): a name with "/" can't be a
        preset's name, so the answer is the name rule (400), not "Method Not Allowed"."""
        from lbd.plot.presets import check_name

        name = rest
        for action in ("/files", "/rename", "/duplicate", "/export"):
            if name.endswith(action):
                name = name[: -len(action)]
                break
        check_name(name)      # StyleError: 400 with the rule
        raise HTTPException(405, f"{request.method} is not how /api/styles/{rest} is used")

    @app.put("/api/settings")
    def put_settings(body: SettingsBody):
        if (body.default_style is None and body.open_files_in is None and body.open_data_in is None
                and body.theme is None and body.library is None and body.memory is None
                and body.measurements is None and body.explore is None and body.first_start_done is None
                and body.check_updates is None and body.display is None and body.plugin_theme is None):
            raise HTTPException(400, "nothing to change: send default_style, open_files_in, open_data_in, theme, "
                                     "library, memory, measurements, explore, display, first_start_done and/or check_updates")
        if body.display is not None:
            cfg.set_display(body.display)
        if body.check_updates is not None:
            cfg.set_check_updates(body.check_updates)     # from the next real start (cli._start_update_check)
        if body.first_start_done is not None:
            cfg.set_first_start_done(body.first_start_done)
        if body.measurements is not None:
            cfg.set_measurements(body.measurements)
        if body.explore is not None:
            cfg.set_explore(body.explore)
        if body.memory is not None:
            apply_memory(cfg.set_memory(body.memory))
        if body.default_style is not None:
            cfg.set_default_style(body.default_style)
            state.pages.broadcast("styles_changed")
        if body.open_files_in is not None:
            cfg.set_open_files_in(body.open_files_in)
        if body.open_data_in is not None:
            cfg.set_open_data_in(body.open_data_in)
        if body.theme is not None:
            cfg.set_theme(body.theme)
        if body.plugin_theme is not None:
            cfg.set_plugin_theme(body.plugin_theme or None)
        if body.library is not None:
            before = cfg.settings()["library"]["read_headers"]
            if cfg.set_library(body.library)["read_headers"] != before:
                state.wake_library()                      # read what is missing (or stop reading)
        if (body.open_files_in is not None or body.open_data_in is not None or body.theme is not None
                or body.library is not None or body.memory is not None or body.measurements is not None
                or body.explore is not None or body.first_start_done is not None or body.check_updates is not None
                or body.display is not None or body.plugin_theme is not None):
            state.pages.broadcast("settings_changed")      # every page shows the new setting
        return get_state()

    @app.get("/api/screen")
    def get_screen():
        """The primary screen's physical size as the system reports it, a first guess for calibrating
        "100% (print size)" (⚙ Settings → Display); null when the system can't say (logged)."""
        return screen.screen_size()

    @app.get("/api/settings/file")
    def settings_to_file():
        """LBD's settings and presets in one file, for another computer (settings_file.py)."""
        name = f"LBD settings {time.strftime('%Y-%m-%d')}{settings_file.SUFFIX}"
        return Response(json.dumps(settings_file.write(cfg, VERSION), indent=2, ensure_ascii=False), media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.post("/api/settings/file")
    def settings_from_file(body: SettingsFileBody):
        """Take such a file: with neither `settings` nor `presets`, only what would change."""
        try:
            given = settings_file.read(body.content)
            if not body.settings and not body.presets:
                return settings_file.compare(cfg, given)
            before = cfg.settings()["library"]["read_headers"]
            what = settings_file.take(cfg, given, body.settings, body.presets)
        except ConfigError as e:
            raise HTTPException(400, str(e)) from None
        if cfg.settings()["library"]["read_headers"] != before:
            state.wake_library()
        log.write("Info", f"settings taken from a file: {len(what['settings'])} settings, {len(what['presets'])} presets")
        state.pages.broadcast("styles_changed")
        state.pages.broadcast("settings_changed")
        return what

    @app.post("/api/settings/reset")
    def reset_settings(body: SectionBody):
        """Put one section of the Settings dialog back to its defaults."""
        before = cfg.settings()["library"]["read_headers"]
        try:
            cfg.reset_section(body.section)
        except ConfigError as e:
            raise HTTPException(400, str(e))
        if body.section == "memory":
            apply_memory(cfg.settings()["memory"])
        if cfg.settings()["library"]["read_headers"] != before:
            state.wake_library()
        state.pages.broadcast("settings_changed")
        return get_state()

    # -- SDK page

    @app.get("/api/sdk")
    def get_sdk():
        return sdk.sdk_info()

    @app.post("/api/sdk/reveal")
    def reveal_sdk(lang: str = Query(...)):
        try:
            return {"folder": sdk.reveal(lang)}
        except KeyError:
            raise HTTPException(404, f"unknown language {lang!r}")

    @app.post("/api/reveal")
    def reveal_file(body: PathBody = Body(...)):
        files.show_in_file_manager(state.check_allowed(body.path))
        return {"ok": True}

    # -- file actions of the folder panel (data, style and image files only)

    @app.post("/api/file/rename")
    def rename_file(body: RenameBody):
        p = state.check_allowed(body.path)
        refuse_writing(p, "rename")
        try:
            state.pages.check_unlocked(str(p))
        except PageError as e:
            raise HTTPException(409, str(e))
        try:
            new = files.rename(p, body.name)
        except files.NameTakenError as e:
            raise HTTPException(409, str(e))
        except files.FileActionError as e:
            raise HTTPException(400, str(e))
        except FileNotFoundError as e:
            raise HTTPException(404, str(e))
        _follow_rename(p, new)
        return {"path": str(new)}

    @app.post("/api/file/repair")
    def repair_file(body: PathBody):
        """Repair a finished file HDF5 still marks as open for writing (a program stopped while it
        changed the file; plan 24 decision 5, spec §7.1) with lbd.recover: a copy beside it, the
        mark cleared on the copy, the copy checked, then put in the file's place (forced to the
        disk). A refusal (a program has it open, it changed meanwhile, nothing to repair, not
        enough room) is 409 with lbd's words, and nothing is replaced."""
        p = state.check_allowed(body.path)
        refuse_writing(p, "repair")                  # (Recover is for those)
        if p.suffix.lower() != ".lbd":
            raise HTTPException(400, f"{p.name} is not a data file (.lbd)")
        if not p.is_file():
            raise HTTPException(404, f"not a file: {p}")
        try:
            new = lbd.recover(p)
        except lbd.LBDError as e:                     # lbd.LBDFileError too: its words, as they are
            raise HTTPException(409, str(e))
        except OSError as e:
            raise HTTPException(409, f"{p.name} couldn't be repaired ({e.strerror or e}); nothing was replaced.")
        if state._library is not None:
            try:
                state._library.refresh(str(p))           # the Library reads it again now
            except Exception:                          # noqa: BLE001 - its next check reads it
                logging.getLogger("lbd_viewer").info("the Library couldn't read %s again after its repair", p,
                                                     exc_info=True)
        return {"path": str(new)}

    def _follow_rename(p: Path, new: Path) -> None:
        """Everything LBD keeps about a file follows it to its new name: the double-click
        permission, the remembered Explore view and chosen preview, the automatic preview, the
        labels; and every page's tabs (the "renamed" event)."""
        if _key(p) in state.opened:  # a file opened by double-click stays readable
            state.opened.add(_key(new))
        _results_follow(p, new)
        versions.renamed(p, new)     # its content version too: open tabs keep their unsaved settings (F-2005)
        state.catalog.renamed(str(p), str(new))
        if state._previews is not None:
            state._previews.renamed(str(p), str(new))
        _labels_follow(lambda lib: library_labels.renamed(lib, str(p), str(new)))
        state.pages.broadcast("renamed", old=str(p), new=str(new))

    @app.post("/api/file/recover")
    def recover_file(body: PathBody):
        """Make a file whose measurement stopped before finishing (name.lbd.writing) an .lbd file
        with everything it holds (lbd.recover): name.lbd, or "name (2).lbd" if that is taken. When
        this computer can't know that it stopped (it is measured on another computer and synced
        here, or no sign of it came for a while), a copy is made instead, "name (recovered).lbd",
        and the file being written is left as it is: removing it would travel back through the
        sync to a measurement that may still run."""
        p = state.check_allowed(body.path)
        if not p.name.lower().endswith(".lbd.writing"):
            raise HTTPException(400, f"{p.name} is not a file being written (name.lbd.writing)")
        if not p.is_file():
            raise HTTPException(404, f"not a file: {p}")
        copy = state.live.status(str(p))["state"] in ("elsewhere", "silent")
        try:
            new = lbd.recover(p, keep=copy)
        except lbd.LBDError as e:
            raise HTTPException(409, str(e))
        except OSError as e:
            # a known, explainable failure (the disk, permissions, the file in use): not a bug (F-401)
            raise HTTPException(409, f"{p.name} couldn't be recovered ({e.strerror or e}); nothing was changed. "
                                     "Check that the folder can be written and the file isn't open elsewhere, "
                                     "then try again.")
        if copy:
            if _key(p) in state.opened:
                state.opened.add(_key(new))
            return {"path": str(new), "copy": True}
        state.live.forget(str(p))
        recovered[str(p)] = str(new)
        _follow_rename(p, new)
        return {"path": str(new), "copy": False}

    @app.post("/api/file/recover-rescue")
    def recover_rescue(body: PathBody):
        """Make a rescue file (name.lbd.rescue, left by a save that failed) an .lbd file again, when
        its data can make one (plan 28, item 23): name.lbd, or "name (rescued).lbd" beside an
        existing name.lbd (both kept). The new file is read back and checked; only then the rescue
        file goes to the Recycle Bin (where there is none, it stays). Nothing is ever deleted: a
        refusal (409) says why and changes nothing."""
        p = state.check_allowed(body.path)
        if not scan.is_rescue(p.name):
            raise HTTPException(400, f"{p.name} is not a rescue file (name.lbd.rescue)")
        if not p.is_file():
            raise HTTPException(404, f"not a file: {p}")
        try:
            d, problems = _rescued(lbd.recover(p))
        except (lbd.LBDError, OSError) as e:
            raise HTTPException(409, f"{p.name} can't be read back ({e}); nothing was changed.")
        if d is None:
            raise HTTPException(409, f"{p.name} can't be made an .lbd file as it is: {'; '.join(problems)}. Nothing was "
                                     f"changed. In Python, lbd.recover({str(p)!r}) reads it back, to fix and save.")
        target, beside = rescue_target(p)
        with collect_warnings() as warns:
            try:
                d.save(target)
                back = lbd.load(target)
            except (lbd.LBDError, OSError) as e:
                raise HTTPException(409, f"{target.name} couldn't be made from {p.name} ({e}); {p.name} is kept as it "
                                         "is. Check that the folder can be written, then try again.")
        if {k: v.shape for k, v in back.values.items()} != {k: np.shape(v.data) for k, v in d.values.items()}:
            raise HTTPException(409, f"{target.name} doesn't read back as {p.name} holds it; both are kept: compare them")
        try:
            files.send_to_trash(p)
            kept = None
        except OSError as e:                          # no Recycle Bin there, or in use: it stays
            kept = f"{p.name} stays where it is ({e}); once you have checked {target.name}, it can go."
        if state._library is not None:
            state.library.wake()
        return {"path": str(target), "beside": beside, "kept": kept, "warnings": warns}

    # file version -> whether nothing was measured into it yet (its header read once per version)
    nothing_seen: Dict[str, bool] = {}

    @app.get("/api/live")
    def live_status(path: str = Query(...), value: Optional[str] = Query(None)):
        """The state of a file being measured (measuring here or on another computer, no sign
        lately, stopped) and its progress as steady text (live.py); `nothing_measured`: no point
        was written into it yet (a growing axis without a point), so a stopped one has nothing to
        recover (plan 29, item 12a)."""
        p = state.check_allowed(path)
        if not scan.is_writing(p.name):
            raise HTTPException(400, f"{p.name} is not a file being measured (name.lbd.writing)")
        out = state.live.status(str(p), value)
        if out.get("state") != "gone":
            out["nothing_measured"] = _nothing_measured_yet(p)
        return out

    def _nothing_measured_yet(p: Path) -> bool:
        try:
            key = f"{p}|{file_version(p)}"
        except OSError:
            return False
        if key not in nothing_seen:
            try:
                with warnings.catch_warnings():        # (its reading notes are said where it is read)
                    warnings.simplefilter("ignore", lbd.LBDWarning)
                    d = lbd.info(p)
                nothing_seen[key] = any(a.group is None and np.asarray(a.data).size == 0 for a in d.axes.values())
            except Exception:                          # noqa: BLE001 - can't be read: not this mark
                nothing_seen[key] = False
            if len(nothing_seen) > 200:
                nothing_seen.pop(next(iter(nothing_seen)))
        return nothing_seen[key]

    @app.get("/api/file/network")
    def file_network(path: str = Query(...)):
        """Whether the file's folder is on a network drive (library_watch.on_network_drive): there
        may be no Recycle Bin there, so the page's question before Move to Recycle Bin says that
        the file may be deleted for good (plan 24 decision 11)."""
        from . import library_watch

        p = state.check_allowed(path)
        return {"network": library_watch.on_network_drive(str(p.parent))}

    @app.post("/api/file/trash")
    def trash_file(body: PathBody):
        p = state.check_allowed(body.path)
        refuse_writing(p, "recycle")
        try:
            state.pages.check_unlocked(str(p))
        except PageError as e:
            raise HTTPException(409, str(e))
        ident = None
        try:
            ident = lbd.info(p).id if p.suffix.lower() == ".lbd" else None
        except Exception:                             # unreadable: no id to look for
            pass
        # its chosen preview goes too (under its id only when no indexed copy keeps it)
        others = state._library.identity(str(p))[2] if state._library is not None and ident else 1
        try:
            files.trash(p)
        except files.FileActionError as e:
            raise HTTPException(400, str(e))
        except FileNotFoundError as e:
            raise HTTPException(404, str(e))
        except OSError as e:                          # no trash for it, or in use: the file stays (F-401)
            raise HTTPException(409, str(e))
        state.pages.broadcast("trashed", path=str(p))
        versions.forget(p)
        state.catalog.forget_preview([f"path:{p}"] + ([f"id:{ident}"] if ident and others == 0 else []))
        if state._previews is not None:
            state._previews.forget(str(p))
        _labels_follow(lambda lib: library_labels.trashed(lib, str(p), ident))
        return {"ok": True}

    # -- pages: the browser tabs showing the viewer (the rules are in pages.py)

    def page_call(action, *args):
        """Run a page rule; its refusals become HTTP errors carrying the rule's message."""
        try:
            return action(*args)
        except UnknownPage as e:
            raise HTTPException(404, str(e))
        except PageError as e:
            raise HTTPException(409, str(e))

    @app.post("/api/pages")
    def register_page():
        page = state.pages.register()
        return {"page": page.id, "number": page.number}

    @app.get("/api/pages")
    def list_pages():
        """The open pages and their files, for "Move to ▸ Page N"."""
        return {"pages": state.pages.page_list()}

    @app.post("/api/pages/{page_id}/focus")
    def page_focus(page_id: str):
        page_call(state.pages.focus, page_id)
        return {"ok": True}

    @app.post("/api/pages/{page_id}/bye")
    def page_bye(page_id: str):
        state.pages.bye(page_id)
        return {"ok": True}

    @app.get("/api/pages/{page_id}/next")
    async def page_next(request: Request, page_id: str, wait: float = Query(25.0, ge=0, le=30),
                        after: int = Query(0, ge=0)):
        """The long poll: the page's first unconfirmed command, or {} after `wait` seconds.
        `after`: the id of the last command the page handled (confirms it and those before).

        While it waits, the connection is watched: if it drops (the tab was closed or crashed,
        even without saying goodbye), the page is gone unless it polls again soon (pages.py)."""
        poll = await run_in_threadpool(page_call, state.pages.start_poll, page_id, after)
        waiting = asyncio.ensure_future(run_in_threadpool(page_call, state.pages.wait_for_command, page_id, poll, wait))
        while not waiting.done():
            await asyncio.wait({waiting}, timeout=0.5)
            if not waiting.done() and await _dropped(request):
                state.pages.connection_lost(page_id, poll)     # ends the wait at once
        command = await waiting
        if command is None:
            return {}
        return {"id": command.id, "kind": command.kind, "data": command.data}

    @app.post("/api/pages/poll")
    async def pages_poll(request: Request, body: PollBody):
        """The long poll of a browser's pages (pages.ts: one page polls for all the pages of its
        browser, which opens at most six connections to the viewer, F-1800): {"commands": {page
        id: its first unconfirmed command}, "gone": [pages the viewer doesn't know: they register
        again]}, as soon as a page has a command, or after `wait` seconds. A newer poll of the
        same pages ends this one at once (a page joined). If the connection drops, every page in
        it is offline and gone unless polled again soon (pages.py)."""
        polls, gone = await run_in_threadpool(state.pages.start_polls, body.pages)
        waiting = asyncio.ensure_future(run_in_threadpool(state.pages.wait_for_commands, polls, body.wait))
        while not waiting.done():
            await asyncio.wait({waiting}, timeout=0.5)
            if not waiting.done() and await _dropped(request):
                for page_id, poll in polls.items():
                    state.pages.connection_lost(page_id, poll)     # ends the wait at once
        commands, more = await waiting
        return {"commands": {p: {"id": c.id, "kind": c.kind, "data": c.data} for p, c in commands.items()},
                "gone": gone + more}

    @app.post("/api/pages/{page_id}/ack/{command_id}")
    def page_ack(page_id: str, command_id: int):
        return page_call(state.pages.ack, page_id, command_id)

    @app.post("/api/pages/{page_id}/acquire")
    def page_acquire(page_id: str, body: PagePathBody):
        """The page opens a file: {"path"} (its canonical spelling), plus {"owner": n} if Page n
        has it open already (then this page doesn't open it). Only Figure acquires files, so a
        file being measured is refused (409, refuse_figure)."""
        p = state.check_allowed(body.path)
        refuse_figure(p)
        path = str(p)
        other = page_call(state.pages.acquire, page_id, path)
        return {"path": path} if other is None else {"path": path, "owner": other.number}

    @app.post("/api/pages/{page_id}/release")
    def page_release(page_id: str, body: PagePathBody):
        page_call(state.pages.release, page_id, canonical(body.path))
        return {"ok": True}

    @app.post("/api/pages/show")
    def page_show(body: PagePathBody):
        """Ask the page that has the file open to show it (switch to it, come forward)."""
        owner = state.pages.show(canonical(body.path))
        if owner is None:
            raise HTTPException(404, "no page has this file open")
        return {"page": owner.number}

    @app.post("/api/transfers")
    def start_transfer(body: TransferBody):
        for p in body.paths:                 # moved tabs are Figure tabs: never a file being measured
            refuse_figure(Path(p))
        transfer = page_call(state.pages.start_transfer, body.page, [canonical(p) for p in body.paths],
                             {canonical(k): v for k, v in body.states.items()}, body.to)
        return {"id": transfer.id, "timeout": transfer.timeout}

    @app.post("/api/transfers/{transfer_id}/claim")
    def claim_transfer(transfer_id: str, body: PageBody):
        transfer = page_call(state.pages.claim, transfer_id, body.page)
        source = state.pages.pages.get(transfer.source)
        return {"paths": transfer.paths, "states": transfer.states, "from": source.number if source else None}

    @app.post("/api/transfers/{transfer_id}/complete")
    def complete_transfer(transfer_id: str, body: PageBody):
        return {"paths": page_call(state.pages.complete, transfer_id, body.page)}

    @app.post("/api/transfers/{transfer_id}/cancel")
    def cancel_transfer(transfer_id: str, body: Optional[CancelBody] = None):
        reason = body.reason if body else CancelBody().reason
        page_call(state.pages.cancel_transfer, transfer_id, reason)
        return {"ok": True}

    @app.post("/api/deliver")
    def deliver(body: DeliverBody):
        """lbd-view hands over double-clicked files and folders (see deliver_files)."""
        try:
            return deliver_files(state, body.files, body.dirs)
        except FileNotFoundError as e:
            raise HTTPException(404, f"not found: {e}")
        except PageError as e:
            raise HTTPException(409, str(e))

    # -- documentation (Help)

    @app.get("/docs", include_in_schema=False)
    def docs_root():
        return RedirectResponse("/docs/")

    app.mount("/docs", _DocsApp(), name="docs")

    # -- web UI

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon():
        """The viewer's icon. The page names it itself (index.html), but a browser may ask for this
        one anyway: answered, so it is never a refused request in the log or the Output panel."""
        return Response(FAVICON_SVG, media_type="image/svg+xml", headers={"Cache-Control": "max-age=86400"})

    if (STATIC_DIR / "index.html").is_file():
        app.mount("/", _UiFiles(directory=STATIC_DIR, html=True), name="static")
    else:
        @app.get("/", response_class=HTMLResponse)
        def no_ui():
            return ("<h1>LBD Viewer</h1><p>The web UI is not built. Run <code>npm run build</code> "
                    "in <code>viewer/web/</code>, or use the Vite dev server.</p>")

    return app
