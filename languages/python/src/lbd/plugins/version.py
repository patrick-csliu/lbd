"""Which LBD a plugin needs: `requires_lbd` in its manifest, checked against this LBD's version.

`requires_lbd` uses Python's version rules (PEP 440), a small part of them: the comparisons `>=`,
`<`, `==`, `~=` (and `>`, `<=`, `!=`), several joined by `,` (all must hold), each with a release
number such as `3.2` or `3.2.1`. A missing part counts as 0 (`3.2` is `3.2.0`). `~=3.2` means
"3.2 or newer, but below 4"; `~=3.2.1` "3.2.1 or newer, below 3.3".

**A development build counts as the release it leads to:** `3.2.0-dev` (Python spells it
`3.2.0.dev0`) is treated as `3.2.0`, so a plugin written for the coming release loads on its
development builds. The commit a build names (`3.2.0-dev+abc1234`) is left out.

The viewer has the same reading of LBD's versions for its update check (`lbd_viewer.updates`);
`lbd` can't import the viewer, so the rule is written here again for plugins.
"""

from __future__ import annotations

import re
from typing import List, Optional, Tuple

Release = Tuple[int, int, int]

_LBD_VERSION = re.compile(r"v?(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:-dev|\.dev\d*)?(?:\+[\w.]+)?")
_SPEC_PART = re.compile(r"\s*(~=|==|!=|>=|<=|>|<)\s*(\d+(?:\.\d+){0,2})\s*")
OPERATORS = ("~=", "==", "!=", ">=", "<=", ">", "<")


def release_of(version: str) -> Optional[Release]:
    """(major, minor, patch) of an LBD version: "3.2.0", "3.2.0-dev", "3.2.0.dev0" and
    "3.2.0-dev+abc1234" all give (3, 2, 0); None for anything else."""
    m = _LBD_VERSION.fullmatch(version.strip()) if isinstance(version, str) else None
    if not m:
        return None
    return int(m[1]), int(m[2] or 0), int(m[3] or 0)


def lbd_version() -> str:
    """This LBD's version as people read it (`3.2.0-dev`, or `3.2.0`)."""
    from ..io import VERSION_TEXT

    return VERSION_TEXT


def parse_spec(spec: str) -> List[Tuple[str, Release, int]]:
    """[(operator, release, parts written)] of a `requires_lbd` text. Raises ValueError with the
    reason for anything else (e.g. a pre-release number, or a `*`)."""
    if not isinstance(spec, str) or not spec.strip():
        raise ValueError("should be a version range such as \">=3.2\"")
    out = []
    for part in spec.split(","):
        m = _SPEC_PART.fullmatch(part)
        if not m:
            raise ValueError(f"{part.strip()!r} in {spec!r} is not understood: write a comparison "
                             f"({', '.join(OPERATORS)}) and a release number such as 3.2 or 3.2.1, "
                             f"several joined by ',' (e.g. \">=3.2, <4\")")
        numbers = [int(x) for x in m[2].split(".")]
        if m[1] == "~=" and len(numbers) < 2:
            raise ValueError(f"{part.strip()!r}: '~=' needs at least two numbers (e.g. ~=3.2)")
        out.append((m[1], tuple(numbers + [0] * (3 - len(numbers))), len(numbers)))
    return out


def fits(spec: str, version: Optional[str] = None) -> bool:
    """True if LBD `version` (default: this LBD) meets `spec`. Raises ValueError for a bad spec or
    a version that isn't one."""
    have = release_of(version if version is not None else lbd_version())
    if have is None:
        raise ValueError(f"{version!r} is not an LBD version")
    for op, want, parts in parse_spec(spec):
        if op == "~=":
            # ~=3.2 -> >=3.2, ==3.*; ~=3.2.1 -> >=3.2.1, ==3.2.*
            prefix = parts - 1
            ok = have >= want and have[:prefix] == want[:prefix]
        else:
            ok = {"==": have == want, "!=": have != want, ">=": have >= want, "<=": have <= want,
                  ">": have > want, "<": have < want}[op]
        if not ok:
            return False
    return True


def requires_lbd_problem(plugin: str, requires_lbd: str, version: Optional[str] = None) -> Optional[str]:
    """None if this LBD (or `version`) is one the plugin needs, else why not, for the user:
    "lbd-fit 1.2.0 needs LBD >=3.3; this is LBD 3.2.0-dev. Use an LBD that fits, or a version of the plugin made for this LBD."."""
    version = version if version is not None else lbd_version()
    try:
        ok = fits(requires_lbd, version)
    except ValueError as e:
        return f"{plugin}: requires_lbd {e}"
    if ok:
        return None
    return (f"{plugin} needs LBD {requires_lbd}; this is LBD {version}. "
            f"Use an LBD that fits, or a version of the plugin made for this LBD.")


_PY_VERSION = re.compile(r"(\d+)\.(\d+)(?:\.(\d+))?")


def python_fits(requires_python: str, version: Tuple[int, int, int]) -> bool:
    """True if Python `version` meets a package's `Requires-Python` (the same comparisons).
    Raises ValueError for a text this module doesn't read."""
    for op, want, parts in parse_spec(requires_python):
        have = tuple(version[:3])
        if op == "~=":
            ok = have >= want and have[:parts - 1] == want[:parts - 1]
        elif op in ("==", "!="):
            same = have[:parts] == want[:parts]
            ok = same if op == "==" else not same
        else:
            ok = {">=": have >= want, "<=": have <= want, ">": have > want, "<": have < want}[op]
        if not ok:
            return False
    return True


# PEP 440's public version (its appendix's pattern): a plugin's own version, from its package.
_PEP440 = re.compile(
    r"v?(?:(?:(?P<epoch>[0-9]+)!)?(?P<release>[0-9]+(?:\.[0-9]+)*)"
    r"(?P<pre>[-_.]?(?:a|b|c|rc|alpha|beta|pre|preview)[-_.]?[0-9]*)?"
    r"(?P<post>(?:-[0-9]+)|(?:[-_.]?(?:post|rev|r)[-_.]?[0-9]*))?"
    r"(?P<dev>[-_.]?dev[-_.]?[0-9]*)?)(?:\+[a-z0-9]+(?:[-_.][a-z0-9]+)*)?",
    re.IGNORECASE)


def is_plugin_version(text: str) -> bool:
    """True if `text` is a version by Python's rules (PEP 440), as a plugin's version must be."""
    return isinstance(text, str) and _PEP440.fullmatch(text.strip()) is not None
