"""A log per plugin, written by LBD (plan 30 §3b; 30c step 1d).

Each plugin has its own `plugin.log` in its own folder of LBD's local data
(`<local data>/plugins/<id>/plugin.log`, removed with the plugin), 1 MB plus one older file, in
the one line format of LBD's log (`log.py`) with the plugin, who wrote the line and the call::

    2026-12-04 14:03:11.204 ERROR [LBD 3.2.0-dev+abc1234] [lbd-demo 0.1.0] [plugin] [call 17] fewer than 5 points

- `[plugin]`: the plugin's own words: its lines through `lbd.plugins.log` and what it prints
  (standard output as Info, standard error as Warning), sent by its process (`plugin_worker.py`).
- `[LBD]`: LBD's lines about the plugin: added, refused (with the reason), turned on or off, each
  call (what was asked, how long it took, worked or failed, the traceback of a fault), a time
  limit, Stop. **LBD writes them, so a plugin can't forget to.** LBD's own lines never carry data
  values: a call's parameters are named, its arrays only by name, type and shape.
- `[call N]`: every line of one call carries its id (the failure message's **Show in Output**
  filters the plugin's view to it). Lines outside a call have none.

Levels are LBD's (Trace, Debug, Info, Warning, Error). Info and up are written; Debug and Trace
only for a plugin whose **Write Debug** is on (the settings group `plugins`, `config.py`) or for a plugin
loaded with `--plugin-dev`, whose lines are also printed to the terminal.

The Output panel shows each plugin's log as a view of its own, and All mixes them with LBD's log
by time (`log.read`, `server.py`'s `/api/output`).
"""

from __future__ import annotations

import logging
import re
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from lbd.io import A_PLUGIN

from . import VERSION_SHOWN
from . import log as lbd_log

NAME = "plugin.log"
PLUGIN, LBD = "plugin", "LBD"          # who wrote a line: the plugin itself, or LBD about it

_NUMBERS = dict(lbd_log.LEVEL_NUMBERS)
_LINE = re.compile(r"^(?P<time>\d{4}-\d\d-\d\d \d\d:\d\d:\d\d[.,]\d{3}) (?P<level>[A-Z]+) "
                   r"\[LBD (?P<version>[^\]]*)\] \[(?P<plugin>[^\]\s]+) (?P<plugin_version>[^\]]*)\] "
                   r"\[(?P<who>plugin|LBD)\](?: \[call (?P<call>\d+)\])? (?P<text>.*)$")


def path_of(folder: Path, plugin_id: str) -> Path:
    """The plugin's log: `<folder>/<id>/plugin.log` (`folder`: LBD's plugin folder)."""
    return Path(folder) / plugin_id / NAME


def format_line(when: float, level: str, plugin_id: str, version: str, who: str, call_id: Optional[int],
                text: str, detail: str = "") -> str:
    """One line (and its detail, indented on the lines below it) in the one format. Text is cut
    into lines where the reader cuts them (`log.lines_of`), so a plugin's words never start a line
    of their own: what follows a line break is the indented detail of its line (review 30h #4)."""
    stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(when)) + f".{int((when % 1) * 1000):03d}"
    call = f" [call {call_id}]" if call_id is not None else ""
    head, *rest = lbd_log.lines_of(f"{stamp} {level.upper()} [LBD {VERSION_SHOWN}] [{plugin_id} {version}] "
                                   f"[{who}]{call} {text}")
    more = rest + (lbd_log.lines_of(detail.rstrip("\n")) if detail else [])
    return "\n".join([head] + ["    " + r for r in more])


class _Formatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return format_line(record.created, record.lbd_level, record.lbd_plugin, record.lbd_version,
                           record.lbd_who, record.lbd_call, record.getMessage(), record.lbd_detail)


class PluginLogs:
    """The plugins' logs of one viewer.

    - `folder`: LBD's plugin folder (`<local data>/plugins`); each plugin's log is `path_of`.
    - `development(plugin_id)`: the plugin was loaded with `--plugin-dev`: its Debug and Trace lines
      are written, and each of its lines is also printed to the terminal (`terminal`, default
      standard error). Only those plugins: another plugin of the same run logs as usual.
    - `debug(plugin_id)`: whether the plugin's **Write Debug** is on (the settings group `plugins`).
    """

    def __init__(self, folder: Path, *, development: Callable[[str], bool] = lambda plugin_id: False,
                 debug: Callable[[str], bool] = lambda plugin_id: False, terminal: Any = None):
        self.folder = Path(folder)
        self.development, self.debug = development, debug
        self.terminal = terminal
        self._handlers: Dict[str, logging.Handler] = {}
        self._lock = threading.Lock()

    # -- writing

    def writes(self, plugin_id: str, level: str) -> bool:
        """Whether a line of `level` is written for this plugin now."""
        if _NUMBERS[level] >= logging.INFO:
            return True
        return bool(self.development(plugin_id) or self.debug(plugin_id))

    def write(self, plugin_id: str, version: str, level: str, text: str, *, who: str = LBD,
              call_id: Optional[int] = None, detail: str = "") -> None:
        """One line in the plugin's log (`level` one of LEVELS; `who` PLUGIN or LBD; `detail` a
        traceback, written indented below the line)."""
        if level not in _NUMBERS:
            level = "Info"
        if not self.writes(plugin_id, level):
            return
        record = logging.LogRecord("lbd_viewer.plugins", _NUMBERS[level], "", 0, "%s", (text,), None)
        record.lbd_level, record.lbd_plugin, record.lbd_version = level, plugin_id, version
        record.lbd_who, record.lbd_call, record.lbd_detail = who, call_id, detail
        self._handler(plugin_id).handle(record)
        if self.development(plugin_id):
            stream = self.terminal if self.terminal is not None else sys.stderr
            try:
                stream.write(_Formatter().format(record) + "\n")
                stream.flush()
            except (OSError, ValueError, AttributeError):
                pass                                    # no terminal (started without one): the file has it

    def plugin_line(self, plugin_id: str, version: str, call_id: Optional[int], level: str, text: str) -> None:
        """A line of the plugin itself (`plugin_host.PluginHost`'s `on_log`): its `lbd.plugins.log`
        lines and what it prints."""
        self.write(plugin_id, version, level, text, who=PLUGIN, call_id=call_id)

    def lbd_line(self, plugin_id: str, version: str, call_id: Optional[int], level: str, text: str,
                 detail: str = "") -> None:
        """LBD's line about the plugin (a call asked, how it ended; added, on, off, refused)."""
        self.write(plugin_id, version, level, text, who=LBD, call_id=call_id, detail=detail)

    def _handler(self, plugin_id: str) -> logging.Handler:
        with self._lock:
            h = self._handlers.get(plugin_id)
            if h is None:
                path = path_of(self.folder, plugin_id)
                path.parent.mkdir(parents=True, exist_ok=True)
                # 1 MB plus one older file, as LBD's log; it wakes the Output panel's long poll too
                h = lbd_log._Handler(path, maxBytes=lbd_log.MAX_BYTES, backupCount=lbd_log.BACKUPS,
                                     encoding="utf-8", delay=True)
                h.setFormatter(_Formatter())
                self._handlers[plugin_id] = h
            return h

    def close(self, plugin_id: Optional[str] = None) -> None:
        """Close the plugin's log file (all of them with None): before its folder is removed."""
        with self._lock:
            ids = [plugin_id] if plugin_id is not None else list(self._handlers)
            handlers = [self._handlers.pop(i) for i in ids if i in self._handlers]
        for h in handlers:
            h.close()

    def remove(self, plugin_id: str) -> None:
        """Remove the plugin's log (and its folder when nothing else is in it): the plugin was removed."""
        self.close(plugin_id)
        folder = path_of(self.folder, plugin_id).parent
        for p in (folder / NAME, folder / (NAME + ".1")):
            try:
                p.unlink()
            except FileNotFoundError:
                pass
        try:
            folder.rmdir()
        except OSError:
            pass                                        # the plugin's code is still there, or gone already

    # -- reading

    def files(self) -> Dict[str, Path]:
        """{plugin id: its log} of every plugin that has one."""
        if not self.folder.is_dir():
            return {}
        out = {}
        for d in sorted(p for p in self.folder.iterdir() if p.is_dir()):
            log = d / NAME
            if log.exists() or log.with_name(NAME + ".1").exists():
                out[d.name] = log
        return out


def parse(text: str) -> List[Dict[str, Any]]:
    """The lines of a plugin's log, as LBD's log's lines (`log.parse`) with `plugin`,
    `plugin_version`, `who` (PLUGIN or LBD) and `call` (its id, or None); their cause is *a plugin*.
    Indented lines are the detail of the line above; other lines are left out."""
    out: List[Dict[str, Any]] = []
    for raw in text.splitlines():
        if not raw.strip():
            continue
        m = _LINE.match(raw)
        if m is None:
            if out and raw.startswith("    "):
                body = raw[4:]
                out[-1]["detail"] = (out[-1]["detail"] + "\n" + body) if out[-1]["detail"] else body
            continue
        out.append({"time": m["time"].replace(",", "."), "level": lbd_log._LEVEL_OF.get(m["level"], "Info"),
                    "version": m["version"], "cause": A_PLUGIN, "text": m["text"], "detail": "",
                    "plugin": m["plugin"], "plugin_version": m["plugin_version"], "who": m["who"],
                    "call": int(m["call"]) if m["call"] else None})
    return out


def read(path: Path) -> List[Dict[str, Any]]:
    """A plugin's lines in the order they were written (the older file's first), without ids."""
    return [line for p in lbd_log._files(path) for line in parse(lbd_log._read_text(p))]


__all__ = ["LBD", "NAME", "PLUGIN", "PluginLogs", "format_line", "parse", "path_of", "read"]
