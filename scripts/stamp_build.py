"""Write viewer/src/lbd_viewer/_build.py with the git commit the build is made from, so a
development build says which commit it is (lbd-view --version, Settings → About:
2.1.0-dev+abc1234, or 2.1.0-dev+abc1234.modified with uncommitted changes; plan 19, 19.1, plan 33
item 4). Run by the build scripts before they package; the file is not in git. The installers
take the same name from `check_versions.py --shown` (`check_versions.build_commit`).

    uv run python scripts/stamp_build.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_versions import REPO, build_commit  # noqa: E402

OUT = REPO / "viewer" / "src" / "lbd_viewer" / "_build.py"


def main() -> int:
    commit = build_commit()
    if not commit:
        print("stamp_build: couldn't read the git commit; the build won't name it", file=sys.stderr)
    OUT.write_text(f'"""Written by scripts/stamp_build.py: the commit this build was made from."""\n\n'
                   f'COMMIT = "{commit}"\n', encoding="utf-8")
    print(f"stamp_build: {commit or '(none)'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
