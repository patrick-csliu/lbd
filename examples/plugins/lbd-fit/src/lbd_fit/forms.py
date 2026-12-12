"""Parameters a form takes as text, "name = value, …": the numbers of a model curve on a figure. What
can't be read is a `PluginError` saying what and how to write it."""

import math
from typing import Dict, Sequence

from lbd.plugins import PluginError


def assignments(text: str, names: Sequence[str], what: str) -> Dict[str, str]:
    """`"a = 1, b = 2"` as {name: text}, each name one of the model's `names`, given once."""
    given: Dict[str, str] = {}
    for part in filter(None, (p.strip() for p in (text or "").split(","))):
        name, sep, value = (s.strip() for s in part.partition("="))
        if not sep or not name:
            raise PluginError(f"{what}: write name = value, separated by commas; {part!r} isn't")
        if name not in names:
            raise PluginError(f"{what}: this model has no parameter {name!r}; its parameters are {', '.join(names)}")
        if name in given:
            raise PluginError(f"{what}: {name} is given twice")
        given[name] = value
    return given


def number(text: str, name: str, what: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise PluginError(f"{what}: {name} = {text!r} isn't a number") from None
    if not math.isfinite(value):
        raise PluginError(f"{what}: {name} = {text!r} isn't a finite number")
    return value


def numbers(text: str, names: Sequence[str], what: str) -> Dict[str, float]:
    """`"a = 1, b = 2"` as {name: number}."""
    return {n: number(v, n, what) for n, v in assignments(text, names, what).items()}
