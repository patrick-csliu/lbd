"""Write the names of a saved view into every language module's copy, or check them.

    uv run python scripts/write_view_names.py           # write the copies
    uv run python scripts/write_view_names.py --check   # exit 1 if a copy differs

Every module refuses a view a program sets with a name a view doesn't have, and says which name
was probably meant (spec §1.5; plan 29 item 7). So that every module says the same, each one
reads the same list from a file of its own (`view-names.json`, named by `view_names` in its
`language.toml`):

- `names`: the view's top-level names (spec §1.5): `lbd_view`, LBD's data choices,
  matplotlib's groups, then what the view records (`plugins`). Python's `lbd.io.PLOT_SPEC_KEYS`.
- `paths`: the names inside the groups that hold named settings, written as paths
  (`axes.title`, `mappable.clim`), from Python's `lbd.plot.view` (the Axes properties come from
  matplotlib). Only used for the "did you mean" of an unknown name.

The test suite runs `--check` (tests/scripts/test_view_names.py), so a name added to the view
that isn't copied fails the tests: run this script and commit the copies with it.
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
from languages import discover  # noqa: E402

COPIES = [lang.dir / lang.data["view_names"] for lang in discover() if lang.data.get("view_names")]

ABOUT = ("The names of a saved view (lbd_view 2, spec 1.5), written by scripts/write_view_names.py: "
         "'names' are a view's top-level names (a view a program sets with another name is refused); "
         "'paths' are the names inside its groups, as paths, used only to say which name was probably "
         "meant (the closest one, as Python's difflib measures it).")


def view_names() -> Dict[str, object]:
    """The data every copy holds: the top-level names, then the group members as paths."""
    from lbd.plot import view

    names = ["lbd_view", *view.DATA_KEYS, *view.GROUPS, *view.RECORDS]
    paths = ([f"axes.{p}" for p in view.axes_properties()]
             + [f"right_axes.{p}" for p in view.axes_properties(right=True)]
             + [f"mappable.{p}" for p in view.MAPPABLE_KEYS]
             + [f"kwargs.{p}" for p in view.VIEW_CALLS])
    return {"about": ABOUT, "names": names, "paths": paths}


def view_names_text() -> str:
    """`view_names()` as JSON text: indent 2, a newline at the end."""
    return json.dumps(view_names(), indent=2, ensure_ascii=False) + "\n"


def outdated() -> List[Path]:
    """The copies that are missing or differ from Python's view."""
    text = view_names_text()
    return [p for p in COPIES if not p.is_file() or p.read_text(encoding="utf-8") != text]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="only check the copies; exit 1 if one differs")
    args = ap.parse_args(argv)
    bad = outdated()
    if args.check:
        if bad:
            print("The names of a saved view changed (lbd.plot.view) but these copies weren't updated:",
                  file=sys.stderr)
            for p in bad:
                print(f"  {p.relative_to(REPO).as_posix()}", file=sys.stderr)
            print("Run: uv run python scripts/write_view_names.py (and commit the copies)", file=sys.stderr)
            return 1
        print("the view names copies are up to date")
        return 0
    text = view_names_text()
    for p in bad:
        p.write_bytes(text.encode("utf-8"))     # "\n" line ends on every OS
        print(f"wrote {p.relative_to(REPO).as_posix()}")
    if not bad:
        print("the view names copies are up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())
