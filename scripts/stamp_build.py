"""Write viewer/src/lbd_viewer/_build.py with the git commit the build is made from, so a
development build says which commit it is (lbd-view --version, Settings → About: 2.1.0-dev+abc1234;
plan 19, 19.1). Run by the build scripts before they package; the file is not in git.

    uv run python scripts/stamp_build.py
"""

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "viewer" / "src" / "lbd_viewer" / "_build.py"


def main() -> int:
    try:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, capture_output=True,
                                text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError) as e:
        print(f"stamp_build: couldn't read the git commit ({e}); the build won't name it", file=sys.stderr)
        commit = ""
    OUT.write_text(f'"""Written by scripts/stamp_build.py: the commit this build was made from."""\n\n'
                   f'COMMIT = "{commit}"\n', encoding="utf-8")
    print(f"stamp_build: {commit or '(none)'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
