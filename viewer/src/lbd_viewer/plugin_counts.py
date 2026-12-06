"""The counts in plugins' status items (plan 35 §18): LBD counts, the plugin never sees the files.

A plugin registers **counting rules**, each a title and a Library search, in two ways:

- fixed, in its manifest (`[[contributions.status_items.counts]]`, each with a `name` the item's
  `text` and `hide_when_zero` use): counted without running the plugin's code;
- from its status item's function, `lbd.plugins.Count(title, search)` items in the answer (beside
  its text rows, plain `(name, value)` pairs): for rules that depend on its settings. They are
  kept from the function's last answer (`from_answer`), so they change when it is asked again
  (shown, settings saved, plugins changed, its `refresh`).

LBD's Library index runs each search over the whole Library (`LibraryIndex.count`, the number the
Library lists for that search) and keeps the counts current: after a change of the index (its
`generation`), the counts are made again in a thread of their own, and when one changed the pages
are told (`status_counts_changed`, with a revision), as other changes are pushed. Counting gives
way to the user's own work: it waits while the Library is being indexed, starts `MIN_GAP`
seconds after the last counting at the earliest, and a rule with a /pattern/ isn't counted while
the pattern workers run a search (it is "not counted now"). `GET /api/plugins/status-counts` (`answer()`) serves the counts
last made; it counts only a rule never counted before, one at a time.

A count is never shown too low: when a rule's /pattern/ left files unchecked (its time limit, the
workers busy), its count is null with `unchecked` saying why, and it is counted again after
`RETRY` seconds. Before the Library has finished its first read of the folders (an index made
afresh holds none of their files yet), every count is null with `unchecked` = `FIRST_READ`, and
the counting waits for that read to end (review p35-install #3).

A search that isn't valid (`search.refused`: an unknown field, an unclosed quote, a bad
pattern) is refused: not counted, said once in the plugin's log and in its `problems` (the card
shows them), with the rule and the reason. At most `MAX_COUNTS` rules per plugin (manifest and
function together); the rest are refused the same way.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple

from lbd.plugins.manifest import MAX_COUNTS

from .search import refused as search_refused

log = logging.getLogger("lbd_viewer")

QUIET = 0.3          # seconds: changes of the index closer than this are counted once
MIN_GAP = 2.0        # seconds: between the end of one counting of the rules and the next
RETRY = 30.0         # seconds: a count not made now, or not whole, is made again after this
FIRST_READ = "the Library is still reading your folders"    # why no count is known before its first read


@dataclass(frozen=True)
class Rule:
    """One counting rule of a status item: `name` (a manifest rule's; None for the function's),
    its `title` and `search`, and where it came from ("manifest" or "function")."""
    title: str
    search: str
    name: Optional[str] = None
    source: str = "manifest"


def _read_once(lib: Any) -> bool:
    """The Library has finished reading the open folders at least once since LBD started (its
    `scans` count)."""
    status = getattr(lib, "status", None) or {}
    return status.get("scans", 1) != 0


def rules_of_answer(value: Any) -> List[Rule]:
    """The `Count` items of a status item's answer (a list), as rules. Anything else in it is
    the plugin's rows (the page draws them)."""
    from lbd.plugins.api import Count

    if not isinstance(value, (list, tuple)):
        return []
    return [Rule(v.title, v.search, None, "function") for v in value if isinstance(v, Count)]


class StatusCounts:
    """The counting rules of the plugins that are on, and their counts. `library()`: the index;
    `plugins()`: the plugins that are on (`lbd.plugins.Found`, with their manifests); `logs`:
    the plugins' logs (plugin_log.Logs); `broadcast(event, **data)`: tell the pages."""

    def __init__(self, library: Callable[[], Any], plugins: Callable[[], List[Any]], logs: Callable[[], Any],
                 broadcast: Callable[..., None]):
        self.library, self.plugins, self.logs, self.broadcast = library, plugins, logs, broadcast
        self._lock = threading.RLock()
        self._from_function: Dict[Tuple[str, str], List[Rule]] = {}   # (plugin id, item) -> rules
        # search -> (generation, count or None, why it isn't the whole count or None)
        self._counts: Dict[str, Tuple[int, Optional[int], Optional[str]]] = {}
        self._counting = threading.Lock()                              # one count at a time
        self._said: set = set()                                        # (plugin id, version, problem) logged
        self._last: Optional[Dict[str, Any]] = None                    # the last answer the pages were told
        self.revision = 0
        self._wake = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._stop = False
        self._stopped = threading.Event()                              # the thread's waits end at once

    # -- the rules

    def from_answer(self, found: Any, item: str, value: Any, call_id: Optional[int] = None) -> None:
        """Keep the `Count` rules of the answer of `found`'s status item `item` (its last answer
        replaces the rules before), and count them now."""
        rules = rules_of_answer(value)
        with self._lock:
            if self._from_function.get((found.id, item), []) == rules:
                return
            self._from_function[(found.id, item)] = rules
        self.changed()

    def _rules(self, found: Any) -> Tuple[Dict[str, List[Tuple[Rule, Optional[str]]]], List[str]]:
        """Every rule of `found`'s status items, each with why it is refused (None: counted), and
        the plugin's problems (which rule and why) for its card."""
        items: Dict[str, List[Tuple[Rule, Optional[str]]]] = {}
        problems: List[str] = []
        n = 0
        for item in found.manifest.contributions.status_items:
            rules = [Rule(c.title, c.search, c.name) for c in item.counts]
            with self._lock:
                rules += self._from_function.get((found.id, item.name), [])
            out = items.setdefault(item.name, [])
            for r in rules:
                n += 1
                why = search_refused(r.search)
                if why is None and n > MAX_COUNTS:
                    why = f"a plugin has at most {MAX_COUNTS} counting rules (LBD counts each in the whole Library)"
                out.append((r, why))
                if why is not None:
                    where = "its manifest" if r.source == "manifest" else "its function's answer"
                    problems.append(f"Status item {item.name!r}: the count “{r.title}” ({where}) isn't counted: "
                                    f"its search {r.search!r} is refused: {why}. Write it as in the Library's search box.")
        return items, problems

    # -- the counts

    def _count(self, q: str, fresh: bool) -> Tuple[Optional[int], Optional[str]]:
        """The count of `q` and why it isn't whole (None). `fresh` (the thread): made again when
        the index changed since, or when it wasn't whole; otherwise (a page asking) the count last
        made is served, and only a search never counted is counted now."""
        def kept_one() -> Optional[Tuple[int, Optional[int], Optional[str]]]:
            with self._lock:
                return self._counts.get(q)

        lib = self.library()
        if not _read_once(lib):                    # no count yet rather than one too low; made after the read
            self.changed()
            return None, FIRST_READ
        kept = kept_one()
        if kept is not None and (not fresh or (kept[0] == lib.generation and kept[2] is None)):
            return kept[1], kept[2]
        with self._counting:
            kept = kept_one()                      # counted meanwhile, for another page
            if kept is not None and not fresh:
                return kept[1], kept[2]
            generation = lib.generation
            try:
                n, unchecked = lib.count(q, if_free=fresh)
            except Exception as e:                 # the index is busy, being made again, closed: said, counted again later
                log.warning("A plugin's count %r couldn't be made now: %s", q, e)
                n, unchecked = None, str(e) or type(e).__name__
            if unchecked is not None:
                n = None                           # never a count too low
        with self._lock:
            self._counts[q] = (generation, n, unchecked)
        return n, unchecked

    def _entry(self, r: Rule, why: Optional[str], fresh: bool) -> Dict[str, Any]:
        n, unchecked = (None, None) if why else self._count(r.search, fresh)
        return {"name": r.name, "title": r.title, "search": r.search, "source": r.source,
                "count": n, "refused": why, "unchecked": unchecked}

    def answer(self, fresh: bool = False) -> Dict[str, Any]:
        """`GET /api/plugins/status-counts`: {"revision", "plugins": {id: {"items": {item: [{name,
        title, search, source, count (null: not counted), refused (why, or null), unchecked (why
        the count isn't known now, or null)}]}, "problems"}}}. `fresh`: the thread's counting
        (see `_count`)."""
        plugins: Dict[str, Any] = {}
        for found in self.plugins():
            if not found.manifest.contributions.status_items:
                continue
            items, problems = self._rules(found)
            self._say(found, problems)
            plugins[found.id] = {
                "items": {name: [self._entry(r, why, fresh) for r, why in rules] for name, rules in items.items()},
                "problems": problems}
        with self._lock:
            news = self._last is not None and plugins != self._last
            if news:
                self.revision += 1
            self._last = plugins
            revision = self.revision
        if news:                                   # every page reads them again
            self.broadcast("status_counts_changed", revision=revision)
        return {"revision": revision, "plugins": plugins}

    def _say(self, found: Any, problems: List[str]) -> None:
        """Each refused rule once in the plugin's log (and LBD's), per version of the plugin."""
        for p in problems:
            key = (found.id, found.version, p)
            with self._lock:
                if key in self._said:
                    continue
                self._said.add(key)
            try:
                self.logs().lbd_line(found.id, found.version, None, "Warning", p)
            except Exception as e:                 # the log can't be written: LBD's own log says both
                log.warning("%s %s: %s (its log couldn't be written: %s)", found.name, found.version, p, e)

    # -- kept current

    def changed(self) -> None:
        """The index or the rules changed: count again soon, in the thread (cheap to call)."""
        self._wake.set()

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="lbd-status-counts", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop = True
        self._stopped.set()
        self._wake.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None

    def _indexing(self) -> bool:
        lib = self.library()
        status = getattr(lib, "status", None) or {}
        return bool(status.get("indexing")) or not _read_once(lib)

    def _run(self) -> None:
        last = -MIN_GAP
        again: Optional[float] = None             # a count not whole: made again then
        while not self._stop:
            self._wake.wait(None if again is None else max(0.0, again - time.monotonic()))
            if self._stop:
                return
            self._wake.clear()
            self._wake.wait(QUIET)                 # a burst of changes (a scan) is counted once
            # the user's work first: not while the Library is indexed, at most every MIN_GAP
            while not self._stop and (self._indexing() or time.monotonic() < last + MIN_GAP):
                self._stopped.wait(min(1.0, max(0.05, last + MIN_GAP - time.monotonic())))
            self._wake.clear()
            if self._stop:
                return
            again = None
            try:
                answer = self.answer(fresh=True)   # tells the pages when a count changed
            except Exception:                      # never ends the thread: said, tried at the next change
                log.exception("The plugins' status counts couldn't be made")
                continue
            finally:
                last = time.monotonic()
            if any(c["unchecked"] for p in answer["plugins"].values() for rules in p["items"].values() for c in rules):
                again = time.monotonic() + RETRY
