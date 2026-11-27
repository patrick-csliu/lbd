"""Write LBD's built-in default style into the language modules that keep a copy, or check them.

    uv run python scripts/write_builtin_style.py           # write the copies
    uv run python scripts/write_builtin_style.py --check   # exit 1 if a copy differs

A module that doesn't draw figures still saves the complete style with the data (`/plot`
`style_base`, spec §1.5): a style file's settings merged over LBD's built-in defaults. The
defaults are Python's `lbd.plot.style.Style()`: every setting, without `name`, with the style
version (`"lbd_style": 4`) first. Each such module names its copy in its `language.toml`
(`builtin_style`, a path in the module's folder); this script writes them all from the model
(COPIES). The test suite runs `--check` (tests/scripts/test_builtin_style.py), so a change to the
Style model that isn't copied fails the tests: run this script and commit the copies with it.
"""

import argparse
import json
import sys
from pathlib import Path
from typing import List

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
from languages import discover  # noqa: E402

COPIES = [lang.dir / lang.data["builtin_style"] for lang in discover() if lang.data.get("builtin_style")]


def builtin_style_text() -> str:
    """LBD's built-in default style as JSON text: the Style model's order, indent 2, a newline."""
    from lbd.plot.style import Style

    return json.dumps(Style().model_dump(mode="json", exclude={"name"}), indent=2, ensure_ascii=False) + "\n"


def outdated() -> List[Path]:
    """The copies that are missing or differ from Python's Style model."""
    text = builtin_style_text()
    return [p for p in COPIES if not p.is_file() or p.read_text(encoding="utf-8") != text]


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
    text = builtin_style_text()
    for p in bad:
        p.write_bytes(text.encode("utf-8"))     # "\n" line ends on every OS
        print(f"wrote {p.relative_to(REPO).as_posix()}")
    if not bad:
        print("the built-in style copies are up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())
