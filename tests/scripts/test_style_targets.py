"""Every setting a Common field of the Styles form writes has its row in LBD's Help (plan 32,
item 2): under each Common field the form names what it writes ("matplotlib: axes.prop_cycle",
"LBD's call: kwargs.scatter.s", "LBD: lbd.legend.show") and links each name to its row. The
anchors are made by `scripts/mkdocs_hooks.py` and by `targetOf` in `viewer/web/src/styleFields.ts`
by the same rule (written again here): rc-<key>, kw-<call>, lbd-<group>-<field>."""

import re
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
FIELDS = REPO / "viewer" / "web" / "src" / "styleFields.ts"


def common_paths() -> list:
    """The paths the COMMON fields write, read from styleFields.ts (rc("…"), rcField(…, "key", …),
    ["kwargs", …], ["lbd", …])."""
    text = FIELDS.read_text(encoding="utf-8")
    # the list and the field makers above it (Width and Height are made by a function)
    end = text.index("export const COMMON")
    common = text[:end + text[end:].index("\n];")]
    paths = [["rcparams", k] for k in re.findall(r'\brc\("([^"]+)"\)', common)]
    paths += [["rcparams", k] for k in re.findall(r'rcField\(\s*"[^"]+",\s*"[^"]+",\s*"([^"]+)"', common)]
    paths += [["kwargs", a, b] for a, b in re.findall(r'\["kwargs",\s*"([^"]+)",\s*"([^"]+)"\]', common)]
    paths += [["lbd", a, b] for a, b in re.findall(r'\["lbd",\s*"([^"]+)",\s*"([^"]+)"\]', common)]
    return paths


def anchor(path) -> str:
    where, a, *rest = path
    return f"rc-{a}" if where == "rcparams" else f"kw-{a}" if where == "kwargs" else f"lbd-{a}-{rest[0]}"


@pytest.fixture(scope="module")
def tables() -> str:
    sys.path.insert(0, str(REPO / "scripts"))
    import mkdocs_hooks as h
    from lbd.plot import style as st

    models = [f.annotation.__name__ for f in st.LbdChoices.model_fields.values()]
    return "\n".join([h.rcparams_table(), h.calls_table(), *(h.style_table(m) for m in models)])


def test_the_common_fields_are_found():
    found = {anchor(p) for p in common_paths()}
    # a few the form surely has: if these go, the reading of styleFields.ts is wrong
    assert {"rc-axes.prop_cycle", "rc-figure.figsize", "kw-scatter", "lbd-legend-show"} <= found, found


def test_every_setting_a_common_field_writes_has_its_row_in_the_help(tables):
    missing = sorted({anchor(p) for p in common_paths()} - set(re.findall(r'id="([^"]+)"', tables)))
    assert not missing, f"no row in LBD's Help for: {missing} (scripts/mkdocs_hooks.py makes the anchors)"
