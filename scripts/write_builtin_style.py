"""Write LBD's built-in default style into the language modules that keep a copy, or check them.

    uv run python scripts/write_builtin_style.py           # write the copies
    uv run python scripts/write_builtin_style.py --check   # exit 1 if a copy differs

A module that doesn't draw figures still saves the complete style with the data (`/plot`
`style_base`, spec §1.5): a style file's settings merged over LBD's built-in defaults. The
defaults are Python's `lbd.plot.style.Style()`: every setting, without `name`, with the style
version (`"lbd_style": 4`) first. Each such module names its copy in its `language.toml`
(`builtin_style`, a path in the module's folder); this script writes them all from the model
(COPIES). Beside each copy it writes `builtin-quantity.json`, one quantity's defaults
(`QuantityStyle()`), so each quantity of a style file is made complete as Python makes it.
The test suite runs `--check` (tests/scripts/test_builtin_style.py), so a change to the Style
model that isn't copied fails the tests: run this script and commit the copies with it.
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
from languages import discover  # noqa: E402

COPIES = [lang.dir / lang.data["builtin_style"] for lang in discover() if lang.data.get("builtin_style")]
QUANTITY_FILE = "builtin-quantity.json"     # beside each copy


def _text(data) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def builtin_style_text() -> str:
    """LBD's built-in default style as JSON text: the Style model's order, indent 2, a newline."""
    from lbd.plot.style import Style

    return _text(Style().model_dump(mode="json", exclude={"name"}))


def builtin_quantity_text() -> str:
    """One quantity's defaults (`QuantityStyle()`) as JSON text, as `builtin_style_text`."""
    from lbd.plot.style import QuantityStyle

    return _text(QuantityStyle().model_dump(mode="json"))


def wanted() -> Dict[Path, str]:
    """Every file this script writes, with its text."""
    style, quantity = builtin_style_text(), builtin_quantity_text()
    out: Dict[Path, str] = {}
    for p in COPIES:
        out[p] = style
        out[p.with_name(QUANTITY_FILE)] = quantity
    return out


def outdated() -> List[Path]:
    """The copies that are missing or differ from Python's Style model."""
    return [p for p, text in wanted().items() if not p.is_file() or p.read_text(encoding="utf-8") != text]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="only check the copies; exit 1 if one differs")
    args = ap.parse_args(argv)
    bad = outdated()
    if args.check:
        if bad:
            print("LBD's built-in style changed (lbd.plot.style.Style) but these copies weren't updated:",
                  file=sys.stderr)
            for p in bad:
                print(f"  {p.relative_to(REPO).as_posix()}", file=sys.stderr)
            print("Run: uv run python scripts/write_builtin_style.py (and commit the copies)", file=sys.stderr)
            return 1
        print("the built-in style copies are up to date")
        return 0
    texts = wanted()
    for p in bad:
        p.write_bytes(texts[p].encode("utf-8"))     # "\n" line ends on every OS
        print(f"wrote {p.relative_to(REPO).as_posix()}")
    if not bad:
        print("the built-in style copies are up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())
