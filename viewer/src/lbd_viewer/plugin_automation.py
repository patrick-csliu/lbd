"""Background automation (plan 30e step 16, lane 3e; choice A22): a plugin's automation
(`[[contributions.automations]]`) run by itself on each new file in a folder, as a job in Jobs.

The rules, as the user decided them (2026-12-03):

- **Off until turned on per folder**: in Settings → Plugins, on the plugin's card, the user turns
  an automation on for one folder and chooses the folder its results go into. The rules live in
  LBD's settings on this computer (`plugins.automations` in settings.json), never in the data
  folder, so a synced folder never carries them to another computer.
- **Only new files**: the files already in the folder when it is turned on (or when the viewer
  starts) are left alone; a file that appears later is acted on once. Only the folder itself is
  watched, not its subfolders; only files with the automation's endings (`suffixes`).
- **Never while a file is being measured**: a `.lbd.writing` file is waited for (it is acted on
  once it is `<name>.lbd`), and a file is acted on only after its size and time stayed the same
  between two looks (a file still being copied or synced waits).
- **Reads and acts, never edits**: the plugin gets the file's path read-only (its process refuses
  writing any `.lbd` file, plugin_worker.py); what it makes is handed to LBD (`ctx.save_summary`)
  and written by LBD as a new file into the output folder chosen when it was turned on, never over
  another file. The output folder can't be the watched folder or inside it (its new files would be
  acted on again), nor any other automation's watched folder (or inside it), and a watched folder
  can't hold another automation's output: two automations would feed each other without end
  (review 30e #6). A `.lbd` file an automation made (its `/meta/derived_from`) is never acted on.
  The files it is given (and the watched folder) are read-only for the call, whatever they are
  (plugin_worker.py's file watcher, review #7); results or metadata changes it hands back are
  refused with a warning (review #8).
- **Inside your folders**: both folders are checked as every path the page gives (`allowed`: the
  server's check_allowed) when it is turned on; rules read back from settings.json are checked
  again before each use (a rule that no longer fits is skipped, said in its `last`).

One thread looks at the folders every POLL seconds and runs the calls one after another (a plugin
is one process; a second file waits for the first). A call that fails shows as a failed job with
the plugin's words; the next file is still acted on. Nothing here runs while no rule is on.
"""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import lbd.io

from . import plugin_jobs, scan
from .config import Config
from .library_watch import is_inside

POLL = 2.0            # seconds between looks at the watched folders


class AutomationRefused(ValueError):
    """An automation that can't be turned on as asked: the words say why and what to do."""

    cause = lbd.io.YOUR_ACTION


Key = Tuple[str, str, str]      # (plugin, automation's name, folder)


def _key(rule: Dict[str, Any]) -> Key:
    return rule["plugin"], rule["name"], os.path.normcase(os.path.abspath(rule["folder"]))


def file_parameter(contribution: Any) -> str:
    """The automation's parameter LBD fills with the new file's path (`x-lbd-kind = "file"`;
    the manifest's check makes sure it has one)."""
    for key, schema in (getattr(contribution, "parameters", None) or {}).items():
        if isinstance(schema, dict) and schema.get("x-lbd-kind") == "file":
            return key
    raise AutomationRefused(f"{contribution.title} has no parameter with x-lbd-kind = \"file\"")


class Automations:
    """The automations turned on, and the thread that runs them. `plugins`: plugin_state.Plugins;
    `jobs`: the one list of jobs. `poll`: seconds between looks (tests: `look()` by hand)."""

    def __init__(self, config: Config, plugins: Any, jobs: Any, poll: Optional[float] = POLL,
                 clock: Callable[[], float] = time.monotonic, allowed: Optional[Callable[[str], Path]] = None):
        self.config, self.plugins, self.jobs, self.poll, self.clock = config, plugins, jobs, poll, clock
        self.allowed = allowed               # the server's check_allowed: inside your folders (review #21)
        self._lock = threading.RLock()
        self._known: Dict[Key, Dict[str, Tuple[int, int]]] = {}     # the files seen (name → size, time)
        self._waiting: Dict[Key, Dict[str, Tuple[int, int]]] = {}   # new files not yet stable
        self._queue: List[Tuple[Dict[str, Any], str]] = []
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._wake = threading.Event()
        self.last: Dict[Key, Dict[str, Any]] = {}                    # per rule: the last file acted on, how it ended
        for rule in self.rules():
            self._remember(rule)

    # ---- the rules -----------------------------------------------------------------------------

    def rules(self) -> List[Dict[str, Any]]:
        """The automations turned on (settings.json, `plugins.automations`), as stored."""
        return self.config.plugin_automations()

    def listing(self) -> List[Dict[str, Any]]:
        """The rules, each with `last` (the last file acted on and how it ended, or None)."""
        with self._lock:
            return [{**r, "last": self.last.get(_key(r))} for r in self.rules()]

    def turn_on(self, plugin_id: str, name: str, folder: str, output: str,
                parameters: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Turn the plugin's automation `name` on for `folder`, its results into `output`. The
        files there now are left alone. Raises AutomationRefused (or the plugins' own refusal:
        a plugin that is off, an automation it hasn't, parameters that don't fit) saying why."""
        found = self.plugins.get_on(plugin_id)
        try:
            contribution = found.manifest.contribution("automations", name)
        except KeyError:
            raise AutomationRefused(f"{found.name} has no automation named {name!r}") from None
        watched, out = Path(folder).expanduser(), Path(output).expanduser()
        if self.allowed is not None:
            watched, out = self.allowed(str(watched)), self.allowed(str(out))
        if not watched.is_dir():
            raise AutomationRefused(f"the folder {folder} doesn't exist (or isn't reachable); choose another")
        if not out.is_dir():
            raise AutomationRefused(f"the output folder {output} doesn't exist (or isn't reachable); choose another")
        watched, out = watched.resolve(), out.resolve()
        if is_inside(str(out), str(watched)):
            raise AutomationRefused(f"the output folder {out} is the watched folder or inside it: its new files would "
                                    f"be acted on again. Choose an output folder outside {watched}.")
        new = {"plugin": found.id, "name": name, "folder": str(watched)}
        feeds = self._feeding(str(watched), str(out), [r for r in self.rules() if _key(r) != _key(new)])
        if feeds:
            raise AutomationRefused(feeds)
        key = file_parameter(contribution)
        checked = self.plugins.parameters(found, contribution, {**(parameters or {}), key: str(watched)})
        checked.pop(key, None)
        rule = {"plugin": found.id, "name": name, "folder": str(watched), "output": str(out),
                "parameters": checked}
        with self._lock:
            rules = [r for r in self.rules() if _key(r) != _key(rule)] + [rule]
            self.config.set_plugin_automations(rules)
            self._remember(rule)
        self.start()
        return rule

    @staticmethod
    def _feeding(watched: str, out: str, others: List[Dict[str, Any]]) -> Optional[str]:
        """Why an automation watching `watched` with results into `out` would feed one of `others`
        (or be fed by it): each one's new files a new file for the other, without end. None if not."""
        for r in others:
            r_watched, r_out = str(r.get("folder", "")), str(r.get("output", ""))
            if is_inside(out, r_watched) or is_inside(r_watched, out):
                return (f"the output folder {out} is (or holds, or is inside) the folder another automation watches "
                        f"({r_watched}): each one's new files would start the other without end. Choose another "
                        f"output folder.")
            if is_inside(r_out, watched) or is_inside(watched, r_out):
                return (f"the folder {watched} is (or holds, or is inside) another automation's output folder "
                        f"({r_out}): each one's new files would start the other without end. Choose another folder "
                        f"to watch.")
        return None

    def _rule_problem(self, rule: Dict[str, Any]) -> Optional[str]:
        """Why a rule read back from settings.json can't be used now (its folders outside your
        folders, its output inside its watched folder, or feeding another rule), or None."""
        watched, out = str(rule.get("folder", "")), str(rule.get("output", ""))
        if self.allowed is not None:
            try:
                self.allowed(watched)
                self.allowed(out)
            except Exception as e:                   # noqa: BLE001 - the server's refusal (403), in its words
                return f"its folders aren't inside your folders any more ({getattr(e, 'detail', e)}); turn it off"
        if is_inside(out, watched):
            return "its output folder is the watched folder or inside it; turn it off and on again with another"
        feeds = self._feeding(watched, out, [r for r in self.rules() if _key(r) != _key(rule)])
        return f"{feeds} Turn one of them off." if feeds else None

    def turn_off(self, plugin_id: str, name: str, folder: str) -> None:
        """Turn the automation off for the folder (a file being acted on now is finished)."""
        gone = _key({"plugin": plugin_id, "name": name, "folder": folder})
        with self._lock:
            self.config.set_plugin_automations([r for r in self.rules() if _key(r) != gone])
            self._known.pop(gone, None)
            self._waiting.pop(gone, None)
            self.last.pop(gone, None)
            self._queue = [(r, f) for r, f in self._queue if _key(r) != gone]

    # ---- looking at the folders --------------------------------------------------------------------

    def _files(self, rule: Dict[str, Any]) -> Optional[Dict[str, Tuple[int, int]]]:
        """The folder's files the automation acts on: its endings, never a file being measured,
        never a hidden one (a temporary file); name → (size, time). None while it can't be told:
        the plugin is off (or no longer has the automation), the folder isn't reachable."""
        suffixes = self._suffixes(rule)
        if suffixes is None:
            return None
        out: Dict[str, Tuple[int, int]] = {}
        try:
            entries = list(os.scandir(rule["folder"]))
        except OSError:
            return None                              # unreachable now: looked at again later
        for e in entries:
            lower = e.name.lower()
            if e.name.startswith(".") or scan.is_writing(e.name) or not any(lower.endswith(s) for s in suffixes) \
                    or ".tmp-" in lower or e.name.startswith("~"):             # LBD's temporary files (a conversion's, a summary's): review #22
                continue
            try:
                if e.is_file():
                    st = e.stat()
                    out[e.name] = (st.st_size, st.st_mtime_ns)
            except OSError:
                continue
        return out

    def _suffixes(self, rule: Dict[str, Any]) -> Optional[List[str]]:
        try:
            c = self.plugins.get_on(rule["plugin"]).manifest.contribution("automations", rule["name"])
            return [s.lower() for s in c.suffixes]
        except Exception:                            # noqa: BLE001 - the plugin is off or changed: nothing to act on
            return None

    def _remember(self, rule: Dict[str, Any]) -> None:
        """The files there now: left alone (only files that appear later are acted on). While
        that can't be told (the plugin off, the folder unreachable), it is told at a later look."""
        files = self._files(rule)
        if files is None:
            self._known.pop(_key(rule), None)
        else:
            self._known[_key(rule)] = files
        self._waiting[_key(rule)] = {}

    def look(self) -> None:
        """One look at every watched folder: a new file whose size and time stayed the same since
        the last look is queued (once)."""
        with self._lock:
            for rule in self.rules():
                k = _key(rule)
                if k not in self._known:
                    self._remember(rule)
                    continue
                known, waiting = self._known[k], self._waiting[k]
                now = self._files(rule)
                if now is None:                          # the plugin off, the folder away: its files then are
                    self._known.pop(k, None)             # taken as there (never a pile of "new" files)
                    continue
                for name, sig in now.items():
                    if name in known:
                        continue
                    if waiting.get(name) == sig:         # stable between two looks: acted on
                        known[name] = sig
                        del waiting[name]
                        self._queue.append((dict(rule), os.path.join(rule["folder"], name)))
                    else:
                        waiting[name] = sig
                for name in [n for n in waiting if n not in now]:
                    del waiting[name]                    # gone (or renamed) before it was stable

    def run_queued(self) -> None:
        """Act on the queued files, one after another (tests call it by hand)."""
        while True:
            with self._lock:
                if not self._queue:
                    return
                rule, path = self._queue.pop(0)
            self._act(rule, path)

    def _act(self, rule: Dict[str, Any], path: str) -> None:
        k = _key(rule)
        try:
            problem = self._rule_problem(rule)
            made_by = _made_by_automation(path)
            if problem is not None:
                ended = {"file": path, "state": "skipped", "text": f"not acted on: {problem}"}
            elif made_by is not None:                # automations never feed each other (review #6)
                ended = {"file": path, "state": "skipped", "text": f"not acted on: it was made by an automation "
                                                                   f"({made_by})"}
            else:
                found = self.plugins.get_on(rule["plugin"])
                contribution = found.manifest.contribution("automations", rule["name"])
                args = {**rule["parameters"], file_parameter(contribution): path}
                result = plugin_jobs.call(self.plugins, self.jobs, rule["plugin"], "automations", rule["name"], args,
                                          after=0.0, files=[path], title=f"{contribution.title}: {Path(path).name}",
                                          summary_folder=Path(rule["output"]), where=path,
                                          protect=[rule["folder"]])
                warned = list(getattr(result, "warnings", None) or [])
                ended = {"file": path, "state": "done", "text": "with warnings: " + "; ".join(warned) if warned else ""}
        except Exception as e:                       # noqa: BLE001 - said in its job and the plugin's log; the next file goes on
            ended = {"file": path, "state": "failed", "text": str(e)}
        if ended["state"] == "skipped":              # said in the plugin's log too
            try:
                found = self.plugins.get(rule["plugin"])
                self.plugins.logs.lbd_line(found.id, found.version, None, "Warning",
                                           f"{Path(path).name} in {rule['folder']}: {ended['text']}")
            except Exception:                        # noqa: BLE001 - its card says it (`last`)
                pass
        with self._lock:
            if k in self._known:
                self.last[k] = ended

    # ---- the thread ------------------------------------------------------------------------------

    def start(self) -> None:
        """Start looking (once there is a rule; nothing runs while none is on)."""
        with self._lock:
            if self.poll is None or self._thread is not None or not self.rules():
                return
            self._thread = threading.Thread(target=self._loop, name="lbd-plugin-automations", daemon=True)
            self._thread.start()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                if self.plugins.enabled:
                    self.look()
                    self.run_queued()
            except Exception as e:                   # noqa: BLE001 - said in LBD's log; the next look goes on
                from . import log

                log.write("Warning", f"background automation: {e}", cause=lbd.io.LBD_BUG)
            self._wake.wait(self.poll)
            self._wake.clear()

    def close(self) -> None:
        self._stop.set()
        self._wake.set()
        t = self._thread
        if t is not None:
            t.join(timeout=5)
        self._thread = None



def _made_by_automation(path: str) -> Optional[str]:
    """The automation that made an `.lbd` file (`/meta/derived_from`: "<plugin> automations/<name>"),
    or None (another file, no note, a note of something else)."""
    if not path.lower().endswith(".lbd"):
        return None
    from lbd.plugins import derived

    note = derived.note_of(Path(path)) or {}
    contribution = str(note.get("contribution", ""))
    return f"{note.get('plugin', '?')} {contribution}" if contribution.startswith("automations/") else None


__all__ = ["Automations", "AutomationRefused", "POLL"]
