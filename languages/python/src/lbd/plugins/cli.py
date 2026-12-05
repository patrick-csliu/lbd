"""`lbd plugin …`: the tools for writing a plugin (plan 30g).

    lbd plugin new ID [--in FOLDER] [--name NAME]     a new plugin project from LBD's template
    lbd plugin check FOLDER|ID [--sample FILE]... [--timeout SECONDS] [--no-languages]
    lbd plugin dev [FOLDER] [VIEWER OPTIONS...]       LBD Viewer with the plugin loaded from FOLDER
    lbd plugin bundle [FOLDER] [--out FILE] [--include-deps [--platform TAG]...]

FOLDER is the plugin's project folder (default: the folder you are in); for `dev` it comes first,
then lbd-view's own options.

`new` writes a project that passes `check` and its own tests; `check` reports, one line per check,
whether LBD can use the plugin (`lbd.plugins.checking`); `dev` starts `lbd-view --plugin-dev FOLDER`;
`bundle` makes the `.lbdplugin` file LBD Viewer adds (`lbd.plugins.bundling`).

`lbd`'s command line reads this module to add the `plugin` command; each tool's code is loaded when
it is used.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import List, Optional

TEMPLATE = Path(__file__).with_name("template")


def add_parser(sub: "argparse._SubParsersAction") -> None:
    """The `plugin` command and its own commands, added to `lbd`'s parser."""
    p = sub.add_parser("plugin", help="tools for writing a plugin: new, check, dev, bundle",
                       description="Tools for writing an LBD plugin: make a project, check it as LBD will use it, "
                                   "try it in LBD Viewer, and bundle it into a file to pass around.")
    tools = p.add_subparsers(dest="tool", metavar="TOOL")

    n = tools.add_parser("new", help="a new plugin project from LBD's template",
                         description="Make a new plugin project: pyproject.toml, its manifest (lbd-plugin.toml), one "
                                     "analysis, its tests and a README. It passes `lbd plugin check` as it is.")
    n.add_argument("id", help="the plugin's id: 'lbd-' then lowercase words joined by '-' (e.g. lbd-fit); also "
                              "its package's name")
    n.add_argument("--in", dest="parent", type=Path, default=Path("."), metavar="FOLDER",
                   help="where the project's folder (named as the id) is made (default: here)")
    n.add_argument("--name", help="the name LBD shows, 1 to 40 characters without \\ or \" (default: made from the "
                                   "id, e.g. 'Fit')")

    c = tools.add_parser("check", help="check a plugin as LBD will use it",
                         description="Check a plugin as LBD will use it: its manifest, its imports, each of its "
                                     "contributions called on LBD's sample data in a process of its own, and a "
                                     "converter's files read in every programming language. One line per check; "
                                     "exit status 1 when a check failed.")
    c.add_argument("where", help="the plugin's project folder (with its pyproject.toml), or the id of a plugin "
                                 "installed in this Python")
    c.add_argument("--sample", action="append", default=[], metavar="FILE",
                   help="a file of the plugin's own format for its converters and readers (besides those in the "
                        "project's tests/ folder); give it again for more")
    c.add_argument("--timeout", type=float, metavar="SECONDS",
                   help="a cap of your own: end a call after this many seconds when LBD's own limit is longer or "
                        "there is none (long work); the report says when it ended a call")
    c.add_argument("--no-languages", action="store_true",
                   help="don't read a converter's files in the other programming languages")

    d = tools.add_parser("dev", help="LBD Viewer with the plugin loaded from its project folder",
                         usage="lbd plugin dev [FOLDER] [VIEWER OPTIONS...]",
                         description="Start LBD Viewer with the plugin loaded from its project folder (lbd-view "
                                     "--plugin-dev FOLDER) and print its address. A change to its code is used when "
                                     "the plugin's process starts again: turn the plugin off and on. FOLDER comes "
                                     "first; everything after it goes to lbd-view as it is (e.g. a data folder, "
                                     "--port 8799).")
    d.add_argument("folder", type=Path, nargs="?", default=Path("."),
                   help="the plugin's project folder (default: here)")
    d.add_argument("viewer_args", nargs=argparse.REMAINDER, metavar="VIEWER OPTIONS",
                   help="more options for lbd-view, after FOLDER (e.g. a data folder)")

    b = tools.add_parser("bundle", help="the plugin as one .lbdplugin file, to pass around",
                         description="Make the plugin's bundle (.lbdplugin): its wheel, built from the project, and "
                                     "with --include-deps the wheels of the packages it needs, so it adds without "
                                     "the internet. LBD Viewer adds it with Settings → Plugins → Add a plugin…")
    b.add_argument("folder", type=Path, nargs="?", default=Path("."),
                   help="the plugin's project folder (default: here)")
    b.add_argument("--out", type=Path, metavar="FILE",
                   help="the bundle's file (default: dist/<id>-<version>.lbdplugin in the project)")
    b.add_argument("--include-deps", action="store_true",
                   help="include the wheels of the packages it needs that LBD doesn't have (for the Python LBD "
                        "Viewer runs, on this system), for adding offline; downloads them")
    b.add_argument("--platform", action="append", default=[], metavar="TAG",
                   help="with --include-deps: also the wheels for this system (a wheel platform tag, e.g. "
                        "macosx_11_0_arm64, manylinux2014_x86_64, win_amd64); give it again for more")
    p.set_defaults(plugin_parser=p)


def run(args: argparse.Namespace) -> int:
    """Run `lbd plugin <tool>`; the exit status."""
    if args.tool == "new":
        return new(args.id, args.parent, args.name)
    if args.tool == "check":
        from .checking import main_check

        return main_check(args.where, args.sample, args.timeout, not args.no_languages)
    if args.tool == "dev":
        return dev(args.folder, args.viewer_args)
    if args.tool == "bundle":
        from .bundling import main_bundle

        return main_bundle(args.folder, args.out, args.include_deps, args.platform)
    args.plugin_parser.print_help()
    return 2


def _fail(text: str, status: int = 1) -> int:
    print(text, file=sys.stderr)
    return status


# ---- new


def _shown_name(plugin_id: str) -> str:
    """The name shown, from the id: "lbd-peak-fit" -> "Peak fit"."""
    words = plugin_id[len("lbd-"):].split("-")
    return " ".join(words).capitalize()


# The Pythons LBD Viewer runs on (viewer/pyproject.toml's requires-python; a test keeps them equal):
# a plugin runs in LBD Viewer's Python, so a new plugin's project says these.
VIEWER_PYTHON = ">=3.11"


def requires_python() -> str:
    """The Pythons LBD Viewer runs on: the installed `lbd-viewer`'s own `Requires-Python`, else
    VIEWER_PYTHON. A new plugin's `requires-python`."""
    import importlib.metadata as md

    try:
        return md.metadata("lbd-viewer")["Requires-Python"] or VIEWER_PYTHON
    except md.PackageNotFoundError:
        return VIEWER_PYTHON


def new(plugin_id: str, parent: Path, name: Optional[str] = None) -> int:
    """Write a new plugin project `<parent>/<id>` from LBD's template (`template/`: each `.tmpl` file
    with `$id`, `$package`, `$name`, `$requires_lbd` and `$requires_python` filled in; `PACKAGE` in
    a path is the package's name, `dot-` a leading dot)."""
    from string import Template

    from .manifest import _plugin_id
    from .version import release_of, lbd_version

    try:
        _plugin_id(plugin_id)
    except ValueError as e:
        return _fail(f"lbd plugin new: {e}", 2)
    name = name if name is not None else _shown_name(plugin_id)
    if not name.strip() or len(name) > 40:
        return _fail("lbd plugin new: --name: the name LBD shows is 1 to 40 characters", 2)
    if any(c in name for c in '\\"') or any(ord(c) < 32 for c in name):
        return _fail("lbd plugin new: --name: the name can't hold \\, \" or a line break (it is written into the "
                     "project's files as it is); choose another, or change it in the manifest afterwards", 2)
    target = Path(parent) / plugin_id
    if target.exists() and not target.is_dir():
        return _fail(f"lbd plugin new: {target} is a file; choose another folder with --in, or another id")
    if target.exists() and any(target.iterdir()):
        return _fail(f"lbd plugin new: {target} exists and isn't empty; choose another folder with --in, or another id")
    release = release_of(lbd_version()) or (3, 2, 0)
    values = {"id": plugin_id, "package": plugin_id.replace("-", "_"), "name": name,
              "requires_lbd": f">={release[0]}.{release[1]}", "requires_python": requires_python()}
    written = []
    for source in sorted(TEMPLATE.rglob("*.tmpl")):
        rel = source.relative_to(TEMPLATE).as_posix()[: -len(".tmpl")].replace("PACKAGE", values["package"])
        rel = "/".join("." + part[len("dot-"):] if part.startswith("dot-") else part for part in rel.split("/"))
        dest = target / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(Template(source.read_text(encoding="utf-8")).substitute(values), encoding="utf-8",
                        newline="\n")
        written.append(rel)
    print(f"Made the plugin project {target} ({len(written)} files):")
    for rel in written:
        print(f"  {rel}")
    steps = [(f"lbd plugin check {target}", "LBD's checks: the manifest, imports, each call"),
             (f"python -m pytest {target / 'tests'}", "its own tests"),
             (f"lbd plugin dev {target}", "try it in LBD Viewer"),
             (f"lbd plugin bundle {target}", "one file to pass around, added with Settings → Plugins → Add a plugin…")]
    width = max(len(command) for command, _ in steps)
    print("Next:")
    for command, why in steps:
        print(f"  {command.ljust(width)}   # {why}")
    return 0


# ---- dev


def viewer_command() -> Optional[List[str]]:
    """How to start LBD Viewer here: this Python's `lbd_viewer` (found without importing it), else
    `lbd-view` on the PATH, else the app LBD Viewer's installer put on this computer
    (`lbd.plugins.packages.app_program`); None when there is none."""
    import importlib.util

    from .packages import app_program

    if importlib.util.find_spec("lbd_viewer") is not None:
        return [sys.executable, "-m", "lbd_viewer"]
    exe = shutil.which("lbd-view")
    if exe:
        return [exe]
    app = app_program()
    return [str(app)] if app is not None else None


GET_THE_VIEWER = ("Install it with LBD's installer for your system (the one command or the setup program on LBD's "
                  "release page; see Install in LBD's docs), or as Python packages with uv: download "
                  "lbd_viewer-<version>-py3-none-any.whl and lbd-<version>-py3-none-any.whl from the release, then "
                  "`uv tool install --python 3.12 ./lbd_viewer-<version>-py3-none-any.whl --with "
                  "./lbd-<version>-py3-none-any.whl`.")
ADDRESS_WAIT = 60.0          # seconds `dev` waits for the viewer's address
ADDRESS_FILE_ENV = "LBD_ADDRESS_FILE"   # where lbd-view writes its address once it answers (its cli.py)


def _record() -> Path:
    """The running viewer's record (`server.json`: port, token, pid, settings folder), where
    lbd-view writes it."""
    env = os.environ.get("LBD_RUNTIME_DIR")
    if env:
        return Path(env) / "server.json"
    import platformdirs

    return Path(platformdirs.user_runtime_dir("lbd", appauthor=False)) / "server.json"


def settings_folder() -> Path:
    """LBD's settings folder, as LBD Viewer finds it: `$LBD_CONFIG_DIR`, else the user's own."""
    env = os.environ.get("LBD_CONFIG_DIR")
    if env:
        return Path(env)
    import platformdirs

    return Path(platformdirs.user_config_dir("lbd", appauthor=False, roaming=True))


def running_viewer() -> Optional[dict]:
    """The record of the LBD Viewer running on this runtime folder, if one answers there; else None."""
    import json
    import urllib.request

    try:
        info = json.loads(_record().read_text(encoding="utf-8"))
        request = urllib.request.Request(f"http://127.0.0.1:{int(info['port'])}/api/ping",
                                         headers={"X-LBD-Token": str(info["token"])})
        with urllib.request.urlopen(request, timeout=1.5) as answer:
            pong = json.loads(answer.read().decode() or "null")
    except Exception:                                  # noqa: BLE001 - no record, or nothing (of ours) answers
        return None
    return info if isinstance(info, dict) and isinstance(pong, dict) and pong.get("app") == "lbd-viewer" else None


def _same_folder(a: Optional[str], b: Path) -> bool:
    """Whether the folder `a` (a record's; None: not said, so maybe) is `b`."""
    if not a:
        return True
    try:
        return os.path.normcase(str(Path(a).resolve())) == os.path.normcase(str(b.resolve()))
    except OSError:
        return os.path.normcase(a) == os.path.normcase(str(b))


RUNNING_FOLDER = "running"   # one locked mark per LBD Viewer running on some settings, per computer
_LOCK_AT = 1 << 20           # the byte locked (Windows locks a range; past the mark's words, so they can be read)


def _computer() -> str:
    """This computer's name, as a folder name."""
    import platform
    import re

    return re.sub(r"[^A-Za-z0-9._-]", "_", platform.node()).strip(".") or "this-computer"


def marks_folder(settings: Path) -> Path:
    r"""Where this computer keeps the marks of the viewers running on the settings in `settings`
    (review 30h N9): a folder of this computer's own, so a roaming or synced settings folder never
    carries them to another computer, whose viewers would take and delete them. For LBD's own
    settings, LBD's local data folder (`%LOCALAPPDATA%\lbd\running\<computer>`, which never roams,
    as the Library's database); for settings moved on purpose (LBD_CONFIG_DIR), next to them as
    the database is, in a folder named after this computer (`running/<computer>`)."""
    import platformdirs

    if _same_folder(str(settings), Path(platformdirs.user_config_dir("lbd", appauthor=False, roaming=True))):
        base = Path(platformdirs.user_data_dir("lbd", appauthor=False, roaming=False))
    else:
        base = Path(settings)
    return base / RUNNING_FOLDER / _computer()


def _lock(f, block: bool = False) -> bool:
    """Lock the open file `f` (the system ends the lock when its process ends); False when another holds it."""
    try:
        if sys.platform == "win32":
            import msvcrt

            f.seek(_LOCK_AT)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


class SettingsMark:
    """LBD Viewer's mark while it runs: `<pid>.lock` in this computer's marks folder for its
    settings (`marks_folder`), which holds its process, port and token and is locked by it. It finds
    a viewer on the same settings that keeps its "running viewer" record in another runtime folder
    (LBD_RUNTIME_DIR), or keeps none (`--dev`): lbd-view hands its files to that viewer, and
    `--plugin-dev`, `--no-plugins` and `lbd plugin dev` refuse to start beside it. The lock ends
    with the process, so a viewer that crashed leaves no viewer behind: its file is removed by the
    next look (`viewers_on`)."""

    def __init__(self, folder: Path):
        self.path = marks_folder(folder) / f"{os.getpid()}.lock"
        self._f = None

    def hold(self, port: int, token: Optional[str] = None) -> None:
        """Make and lock the mark; OSError when it can't be made (the caller says so)."""
        import json

        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._f = open(self.path, "w+b")                  # noqa: SIM115 - held until release()
        info = {"pid": os.getpid(), "port": port, **({"token": token} if token else {})}
        self._f.write(json.dumps(info).encode())
        self._f.flush()
        if not _lock(self._f):
            raise OSError(f"{self.path} is locked by another process")

    def release(self) -> None:
        f, self._f = self._f, None
        if f is None:
            return
        f.close()                                        # closing the file ends the lock (both systems)
        try:
            self.path.unlink()
        except OSError:
            pass                                         # removed by the next look


def viewers_on(folder: Path) -> List[dict]:
    """The marks ({"pid", "port", "token"}) of the LBD Viewers running on this computer on the
    settings in `folder`; marks whose viewer has ended (nothing holds their lock) are removed."""
    import json

    found = []
    for mark in sorted(marks_folder(folder).glob("*.lock")):
        try:
            with open(mark, "r+b") as f:
                if _lock(f):                             # nobody holds it: that viewer has ended
                    f.close()
                    mark.unlink()
                    continue
                f.seek(0)
                info = json.loads(f.read(4096).decode() or "{}")
        except (OSError, ValueError):
            continue                                     # being made or removed just now
        found.append(info if isinstance(info, dict) else {})
    return found


def viewer_on_same_settings(program: str = "lbd plugin dev", what: str = "the development viewer") -> bool:
    """Say so when LBD Viewer already runs on these settings (and so on the same Library): two
    viewers on one Library could both write its files' labels and the Library's database, so the
    development viewer doesn't start beside it. Found by the "running viewer" record, or by the
    viewer's mark in the settings folder (SettingsMark). `program` begins the message, `what` names
    the viewer that isn't started (`lbd-view --no-plugins` is refused the same way). True when it
    was said."""
    folder = settings_folder()
    other = running_viewer()
    if other is None or not _same_folder(other.get("settings"), folder):
        other = next(iter(viewers_on(folder)), None)
    if other is None:
        return False
    print(f"{program}: LBD Viewer is already running on the same settings and Library ({folder}; process "
          f"{other.get('pid')}), so {what} isn't started: two viewers on one Library could both "
          f"write its files and its database. Stop that viewer first (`lbd-view --stop`), or give this one scratch "
          f"settings by setting LBD_CONFIG_DIR to a new folder.",
          file=sys.stderr, flush=True)
    return True


def address_of(process: "subprocess.Popen", address_file: Path, wait: float = ADDRESS_WAIT) -> Optional[str]:
    """The address (with its session code) of the viewer `process` started: from `address_file`,
    which it writes once it answers (LBD_ADDRESS_FILE); None when it ended first or didn't say
    within `wait` seconds."""
    import json

    end = time.monotonic() + wait
    while time.monotonic() < end and process.poll() is None:
        try:
            info = json.loads(Path(address_file).read_text(encoding="utf-8"))
            return f"http://127.0.0.1:{int(info['port'])}/?token={info['token']}"
        except (OSError, ValueError, KeyError, TypeError):
            pass
        time.sleep(0.2)
    return None


def dev(folder: Path, viewer_args: List[str]) -> int:
    """`lbd-view --plugin-dev FOLDER`, with LBD Viewer's own messages and exit status."""
    if not (folder / "pyproject.toml").is_file():
        return _fail(f"lbd plugin dev: {folder} isn't a plugin's project folder (no pyproject.toml there); make one "
                     f"with `lbd plugin new`. Give the project folder first, then lbd-view's own options (e.g. a data "
                     f"folder): lbd plugin dev FOLDER [VIEWER OPTIONS...]", 2)
    command = viewer_command()
    if command is None:
        return _fail("lbd plugin dev: LBD Viewer isn't installed here (not in this Python, not as `lbd-view` on the "
                     f"PATH, not where its installer puts it). {GET_THE_VIEWER} Then run `lbd plugin dev {folder}` "
                     f"again, or `lbd-view --plugin-dev {folder}` yourself.")
    command += ["--plugin-dev", str(folder.resolve()), *[a for a in viewer_args if a != "--"]]
    if viewer_on_same_settings():
        return 1
    print("Starting: " + " ".join(command), flush=True)
    import tempfile

    scratch = Path(tempfile.mkdtemp(prefix="lbd-plugin-dev-"))
    address_file = scratch / "address.json"
    try:
        try:
            process = subprocess.Popen(command, env={**os.environ, ADDRESS_FILE_ENV: str(address_file)})
        except OSError as e:
            return _fail(f"lbd plugin dev: LBD Viewer didn't start ({command[0]}: {e})")
        try:
            url = address_of(process, address_file)
            if url is not None:
                print(f"LBD Viewer, with the plugin from {folder.resolve()}: {url}", flush=True)
            return process.wait()
        except KeyboardInterrupt:
            return 130
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
