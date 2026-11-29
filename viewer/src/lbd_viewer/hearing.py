"""LBD's warnings in this thread only: leave some out, or record them.

Python's `warnings.catch_warnings` changes the filters of every thread at once, so a block that
leaves out LBD's warnings while a preview is drawn also left out the warnings of a request served
at that moment in another thread (a file's summary said nothing about a mask of the wrong shape).
lbd gives each of its warnings first to the hearing set in the current context (`lbd.io._HEARING`,
a context variable), so these blocks change only what their own thread hears.
"""

from __future__ import annotations

import contextlib
from typing import Iterator, List

import lbd


@contextlib.contextmanager
def _heard(take) -> Iterator[None]:
    outer = lbd.io._HEARING.get()

    def hear(text: str, category: type) -> bool:
        return take(text, category) or (outer is not None and outer(text, category))

    token = lbd.io._HEARING.set(hear)
    try:
        yield
    finally:
        lbd.io._HEARING.reset(token)


@contextlib.contextmanager
def leave_out(category: type) -> Iterator[None]:
    """LBD's warnings of `category` raised in this thread inside the block are left out (they are
    said where the same thing is shown); others go on as usual."""
    with _heard(lambda text, cat: issubclass(cat, category)):
        yield


@contextlib.contextmanager
def record(category: type) -> Iterator[List[str]]:
    """LBD's warnings of `category` raised in this thread inside the block, in a list (each once,
    in order), instead of Python's warnings module."""
    said: List[str] = []

    def take(text: str, cat: type) -> bool:
        if not issubclass(cat, category):
            return False
        if text not in said:
            said.append(text)
        return True

    with _heard(take):
        yield said
