"""LBD Viewer: a local web app that lists and plots .lbd files."""

__version__ = "3.2.0.dev0"
# As people see it: 1.2.0, or 1.2.0-dev while 1.2.0 is in development (__version__ is then
# 1.2.0.dev0, the Python spelling; see scripts/check_versions.py).
VERSION = __version__.replace(".dev0", "-dev")


def _commit():
    """The git commit this development build was made from (plan 19, 19.1): in a source checkout
    asked from git, always (a _build.py left there by an earlier packaging build names an older
    commit: plan 30h, finding 13); in a build, written into _build.py by the build scripts
    (scripts/stamp_build.py); else None. A release doesn't need it: its version names it."""
    checkout = _git_commit()
    if checkout is not None:
        return checkout
    try:
        from ._build import COMMIT                    # generated, not in git

        return COMMIT or None
    except ImportError:
        return None


def _git_commit():
    """The commit of the git checkout this package is in (".modified" with uncommitted changes),
    or None when it isn't in one (an installed copy, a packaged app) or git can't say."""
    import subprocess
    from pathlib import Path

    try:
        here = Path(__file__).parent
        r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=here, capture_output=True, text=True, timeout=3)
        if r.returncode != 0:
            return None                                   # not a git checkout (an installed copy)
        commit = r.stdout.strip()
        # with uncommitted changes to tracked files: ".modified", as scripts/check_versions.py's
        # build_commit names a build (plan 33 item 4)
        changed = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=here,
                                 capture_output=True, text=True, timeout=10).stdout.strip()
        return (commit + (".modified" if changed else "")) or None
    except (OSError, subprocess.SubprocessError):
        return None


# Only a development version says its commit: two builds between releases are never mixed up.
COMMIT = _commit() if ".dev" in __version__ else None
# The version as shown (About, --version, the log): 2.1.0-dev+abc1234, or 2.1.0. Versions are
# compared with VERSION, never with this.
VERSION_SHOWN = f"{VERSION}+{COMMIT}" if COMMIT else VERSION
