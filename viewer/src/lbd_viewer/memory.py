"""How much memory the viewer may use for data, and the parts of large values it has read
(plan 6d).

The rule (decided with the user): no fixed share of RAM. The viewer uses what the operating
system reports as available now, minus an optional **reserve** left for the rest of the computer
(none unless set, plan 10: the system makes room itself, dropping its file cache and paging out
idle programs), and never more than an optional fixed **maximum**.

- `Memory.room()`: the bytes the viewer may still take now.
- `Memory.fits(n)`: data of at most `ALWAYS_WHOLE` bytes always fits (a busy computer can report
  almost nothing available, and a small file must still open); larger data when it fits the room.
- A value whose data fits is loaded whole, as before (no lag); a bigger one is read
  by part (`lbd.open(..., hold=False)`), and the parts read are kept in `PartCache`.
- `PartCache` keeps parts while there is room and drops the oldest when there isn't (checked
  before each read and by `trim()`, called every few seconds), giving the memory back.

Reading something whole that may not fit (plan 20, 20.7 and 20.9: an axis, or the whole of a
summarised value for operations, chosen rows, several values, an unwrapped phase) follows one
rule, `need(nbytes, what)`: it fits in the free memory → done; more than the free memory and no
maximum set → the page asks first (`AskFirst`; "Try anyway" sends the request again, run within
`permitted()`); more than the maximum set → refused, naming the setting; a `MemoryError` anyway
(`whole(...)`) → a message.

The source of "available" and the clock are injectable, so tests decide how much memory there is.
"""

from __future__ import annotations

import contextlib
import contextvars
import threading
import time
from collections import OrderedDict
from typing import Any, Callable, Dict, Iterator, Optional, Sequence, Tuple

import numpy as np

GB = 1 << 30
ALWAYS_WHOLE = 64 << 20       # data this small is always read whole, whatever the free memory
TRIM_EVERY = 5.0              # seconds between checks that the parts kept still leave the reserve


def _system() -> Tuple[int, int]:
    """(total, available) bytes of this computer's memory, as the operating system reports them."""
    import psutil

    vm = psutil.virtual_memory()
    return int(vm.total), int(vm.available)


class Memory:
    """The viewer's memory rule. `reserve`, `maximum`: bytes, or None for none / no maximum."""

    def __init__(self, reserve: Optional[int] = None, maximum: Optional[int] = None,
                 system: Callable[[], Tuple[int, int]] = _system, always_whole: int = ALWAYS_WHOLE):
        """`always_whole`: data up to this many bytes always fits (tests about little memory set 0,
        so their small files count as large)."""
        self.reserve_setting, self.maximum = reserve, maximum
        self.always_whole = always_whole
        self._system = system
        self.cache: Optional["PartCache"] = None

    def reserve(self) -> int:
        return 0 if self.reserve_setting is None else int(self.reserve_setting)

    def room(self) -> int:
        """The bytes the viewer may still take now (0 when none)."""
        _, available = self._system()
        room = available - self.reserve()
        if self.maximum is not None:
            used = self.cache.bytes if self.cache is not None else 0
            room = min(room, int(self.maximum) - used)
        return max(0, int(room))

    def fits(self, nbytes: int) -> bool:
        return nbytes <= self.always_whole or nbytes <= self.room()

    def available(self) -> int:
        """The bytes the operating system reports as available now."""
        return int(self._system()[1])

    def free(self) -> int:
        """The bytes free for LBD now: available, minus the reserve (the maximum not counted)."""
        return max(0, self.available() - self.reserve())

    def under_maximum(self) -> Optional[int]:
        """The bytes left under the maximum set (None: no maximum)."""
        if self.maximum is None:
            return None
        used = self.cache.bytes if self.cache is not None else 0
        return max(0, int(self.maximum) - used)


# -- the rule for reading something whole that may not fit (plan 20, 20.7 and 20.9) ------------

_permitted: "contextvars.ContextVar[bool]" = contextvars.ContextVar("lbd_try_anyway", default=False)


@contextlib.contextmanager
def permitted(on: bool = True) -> Iterator[None]:
    """Within this block, reads larger than the free memory go ahead without asking (the user
    chose "Try anyway" for this request); the maximum set still holds."""
    token = _permitted.set(on)
    try:
        yield
    finally:
        _permitted.reset(token)


def is_permitted() -> bool:
    """Whether this request may read more than the free memory (the user chose Try anyway)."""
    return _permitted.get()


def size_text(nbytes: float) -> str:
    """Bytes as a short size for messages: "12 GB", "1.5 GB", "300 MB"."""
    if nbytes >= GB:
        return f"{nbytes / GB:.0f} GB" if nbytes >= 10 * GB else f"{nbytes / GB:.1f} GB"
    return f"{max(nbytes, 0) / (1 << 20):.0f} MB"


def need(nbytes: int, what: str, mem: Optional[Memory] = None) -> None:
    """The rule for `what` (e.g. "reading the axis 't' whole") taking `nbytes` now: returns when
    it fits in the free memory (or the user chose Try anyway); raises `AskFirst` when it is more
    than the free memory and no maximum is set; raises ExploreError when it is more than the
    maximum set in Settings → Memory."""
    from .explore import AskFirst, ExploreError       # explore imports this module

    m = mem or shared().memory
    nbytes = int(nbytes)
    if nbytes <= m.always_whole:
        return
    if m.cache is not None:
        m.cache.make_room(nbytes)                     # kept parts are a cache: dropped first (F-213)
    left = m.under_maximum()
    if left is not None and nbytes > left:
        raise ExploreError(
            f"{what} needs about {size_text(nbytes)}, more than the maximum set for LBD in Settings → Memory "
            f"({size_text(m.maximum or 0)}, {size_text(left)} of it unused now); set a larger maximum there, or "
            "choose a smaller part")
    free = m.free()
    if nbytes <= free or _permitted.get():
        return
    raise AskFirst(f"{what[:1].upper()}{what[1:]} needs about {size_text(nbytes)}; {size_text(free)} is free. "
                   "Your computer may slow down, and a measurement running on it may be disturbed.", nbytes, free)


def axes_bytes(path: Any) -> int:
    """The bytes of every axis stored in the file (under /axes, a group's too), from their
    shapes: nothing is read (axes are always read whole, 20.7)."""
    from pathlib import Path

    import h5py
    from lbd import io

    total = 0

    def add(_name: str, obj: Any) -> None:
        nonlocal total
        if isinstance(obj, h5py.Dataset):
            total += int(obj.size) * obj.dtype.itemsize

    p = Path(path)
    try:
        with io._reading(p, p.name.lower().endswith(io.WRITING_SUFFIX)) as f:
            axes = f.get("axes")
            if isinstance(axes, h5py.Group):
                axes.visititems(add)
    except OSError:                  # unreadable now: the read that follows says what is wrong
        return 0
    return total


@contextlib.contextmanager
def whole(nbytes: int, what: str, mem: Optional[Memory] = None) -> Iterator[None]:
    """`need(nbytes, what)`, then the block that reads it; a MemoryError there anyway (the free
    memory went meanwhile, or the estimate was short) becomes a message saying what to do."""
    from .explore import ExploreError

    need(nbytes, what, mem)
    try:
        yield
    except MemoryError as e:
        free = (mem or shared().memory).available()
        raise ExploreError(f"{what} ran out of memory ({e}; {size_text(free)} is free now). Close other programs "
                           "and try again, or choose a smaller part") from None


class PartCache:
    """Parts of large values read from their files, most recent last; dropped oldest first when
    the memory rule says there is no room. Keys: (path, version, where, index text)."""

    def __init__(self, memory: Memory, clock: Callable[[], float] = time.monotonic):
        self.memory = memory
        memory.cache = self
        self._parts: "OrderedDict[Any, np.ndarray]" = OrderedDict()
        self.bytes = 0
        self.lock = threading.Lock()
        self.hits = self.misses = 0
        self._clock = clock

    def get(self, key: Any) -> Optional[np.ndarray]:
        with self.lock:
            arr = self._parts.get(key)
            if arr is None:
                self.misses += 1
                return None
            self._parts.move_to_end(key)
            self.hits += 1
            return arr

    def put(self, key: Any, arr: np.ndarray) -> None:
        with self.lock:
            if key in self._parts:
                return
            self._parts[key] = arr
            self.bytes += arr.nbytes
        self.trim()

    def trim(self) -> None:
        """Drop the oldest parts while the memory rule leaves no room (keeps the newest one)."""
        with self.lock:
            while len(self._parts) > 1 and self.memory.room() <= 0:
                _, old = self._parts.popitem(last=False)
                self.bytes -= old.nbytes

    def make_room(self, nbytes: int) -> None:
        """Drop the oldest parts kept until `nbytes` more fit under the maximum set (F-213): they
        are only a cache, so a new read is never refused for them. Nothing is dropped when there
        is no maximum or it already fits."""
        with self.lock:
            while self._parts and self.memory.maximum is not None and                     int(self.memory.maximum) - self.bytes < nbytes:
                _, old = self._parts.popitem(last=False)
                self.bytes -= old.nbytes

    def clear(self) -> None:
        with self.lock:
            self._parts.clear()
            self.bytes = 0


class Cached:
    """A large value's data seen through the part cache: `x[key]` is read from the file once,
    then from memory while it is kept. `shape` and `dtype` as the value's."""

    def __init__(self, data: Any, cache: PartCache, ident: Tuple[str, str],
                 check: Optional[Callable[[int], None]] = None):
        """`check(nbytes)`: called before a part not kept is read (a figure drawn in a worker asks
        the memory rule there, workers.draw_figure); it raises to refuse the read."""
        self._data, self._cache, self._ident, self._check = data, cache, ident, check
        self.shape, self.dtype = data.shape, data.dtype
        self._source = data._source                   # still "on disk" for lbd (Value._read)
        self._last: Optional[tuple] = None

    ndim = property(lambda self: len(self.shape))
    size = property(lambda self: int(np.prod(self.shape, dtype=np.int64)))
    nbytes = property(lambda self: self.size * self.dtype.itemsize)

    def __len__(self) -> int:
        return self.shape[0]

    def __array__(self, dtype: Any = None, copy: Any = None) -> np.ndarray:
        arr = self[...]
        return arr if dtype is None else arr.astype(dtype, copy=False)

    def __getitem__(self, key: Any) -> np.ndarray:
        if isinstance(key, tuple):
            self._last = key
        k = self._ident + (self._data._where, _key_text(key))
        arr = self._cache.get(k)
        if arr is None:
            if self._check is not None:
                self._check(_part_bytes(self, key))
            arr = self._data[key]
            self._cache.put(k, arr)
        return arr

    def read_ahead(self) -> None:
        """Read the neighbours of the last part read (one step either way along each dimension it
        fixed: the slider positions next to the one shown), in the background, if there is room."""
        key = self._last
        if key is None:
            return
        for i, k in enumerate(key):
            if isinstance(k, (int, np.integer)):
                for step in (1, -1):
                    if 0 <= k + step < self.shape[i]:
                        self.ahead(key[:i] + (int(k) + step,) + key[i + 1:])

    def ahead(self, key: Any) -> None:
        """Read `key` in the background, if there is room (the next slider position)."""
        k = self._ident + (self._data._where, _key_text(key))
        if self._cache.get(k) is not None or not self._cache.memory.fits(_part_bytes(self, key)):
            return

        def read() -> None:
            try:
                self._cache.put(k, self._data[key])
            except Exception:                          # a guess that didn't work out costs nothing
                pass

        threading.Thread(target=read, name="lbd read ahead", daemon=True).start()


def _key_text(key: Any) -> str:
    if not isinstance(key, tuple):
        key = (key,)
    return repr(tuple(k.tolist() if isinstance(k, np.ndarray) else k for k in key))


def _part_bytes(x: Any, key: Any) -> int:
    """About how many bytes `x[key]` takes (integers drop a dimension, slices keep it)."""
    if not isinstance(key, tuple):
        key = (key,)
    n = 1
    for i, size in enumerate(x.shape):
        k = key[i] if i < len(key) else slice(None)
        if isinstance(k, (int, np.integer)):
            continue
        if isinstance(k, slice):
            n *= len(range(*k.indices(size)))
        else:
            n *= len(np.atleast_1d(k))
    return n * x.dtype.itemsize


def values_bytes(header: Any, names: Sequence[str]) -> int:
    """The bytes of the values `names` of a file, whole, from its header (nothing is read)."""
    return sum(int(np.prod(header.values[n].shape, dtype=np.int64)) * np.dtype(header.values[n].dtype).itemsize
               for n in names)


def load_values(path: Any, names: Sequence[str], version: str, cache: Optional[PartCache] = None,
                whole: Optional[bool] = None, check: Optional[Callable[[int], None]] = None) -> Any:
    """The file with values `names` ready to draw: loaded whole when they fit in the memory
    available now (as `lbd.load(path, values=names)`), else opened (`lbd.open`, the file opened
    for each read, never held) with their data read by part through the part cache. `whole`:
    decided already (True / False) instead of asked here; `check`: see `Cached`."""
    import lbd

    cache = cache or shared()
    if whole is None:
        whole = cache.memory.fits(values_bytes(lbd.info(path), names))
    if whole:
        return lbd.load(path, values=list(names))
    d = lbd.open(path, hold=False)
    for name, v in d.values.items():
        if name in names:
            v.data = Cached(v.data, cache, (str(path), version), check)
        else:
            v.data = v.measured = None                 # as lbd.load(values=names)
    return d


_shared: Dict[str, Any] = {}


def shared() -> PartCache:
    """The viewer's one part cache (all Explore tabs share it: one server process)."""
    if "cache" not in _shared:
        _shared["cache"] = cache = PartCache(Memory())

        def trim_every_few_seconds() -> None:      # other programs may have taken memory meanwhile
            while True:
                time.sleep(TRIM_EVERY)
                try:
                    cache.trim()
                except Exception:                    # psutil failing once: try again next time
                    pass

        threading.Thread(target=trim_every_few_seconds, name="lbd part cache trim", daemon=True).start()
    return _shared["cache"]


def configure(reserve: Optional[int], maximum: Optional[int]) -> None:
    """Apply the settings (bytes, or None: no reserve / no maximum)."""
    c = shared()
    c.memory.reserve_setting, c.memory.maximum = reserve, maximum
    c.trim()
