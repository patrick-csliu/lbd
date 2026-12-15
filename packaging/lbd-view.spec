# PyInstaller spec for LBD Viewer (one-folder build; on macOS also the app bundle).
#   pyinstaller packaging/lbd-view.spec --distpath <out>/dist --workpath <out>/work
# Output: <out>/dist/LBDViewer/  (lbd-view[.exe] + _internal/); macOS also <out>/dist/LBD Viewer.app

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).parent
VIEWER_SRC = ROOT / "viewer" / "src"
LBD_SRC = ROOT / "languages" / "python" / "src"
STATIC = VIEWER_SRC / "lbd_viewer" / "static"
ICON = ROOT / "packaging" / "icons" / "lbd.ico"

if not (STATIC / "index.html").is_file():
    raise SystemExit(f"web UI not built: {STATIC} (run `npm run build` in viewer/web/)")


# ---- plugins (plan 30f): what the installed app needs to add and run them

def lbd_packages():
    """{package: version} of everything LBD Viewer needs here (its requirements, followed down).
    With the packages of every module PyInstaller collected (app_holds.py), these are the app's
    own: a plugin never replaces one (plugin_install.lbd_pins reads them as `_pins.txt`, since
    the app's own package metadata isn't all collected)."""
    import importlib.metadata as md
    from packaging.requirements import Requirement
    from packaging.utils import canonicalize_name

    out, todo = {}, [("lbd-viewer", ())]
    while todo:
        name, extras = todo.pop()
        try:
            dist = md.distribution(name)
        except md.PackageNotFoundError:
            continue
        key = str(canonicalize_name(dist.metadata["Name"]))
        seen = key in out
        out[key] = dist.version
        for text in dist.requires or ():
            req = Requirement(text)
            if req.marker is None or any(req.marker.evaluate({"extra": x}) for x in (list(extras) or [""])):
                if not seen or req.extras:
                    todo.append((req.name, tuple(req.extras)))
    return out



# uv installs the packages a plugin needs into the plugin's folder (plugin_install.find_uv: _internal/uv/)
from uv import find_uv_bin  # noqa: E402

UV = find_uv_bin()

# A plugin runs in a process of this program, so it can import only what the app holds: the whole
# standard library is collected (a plugin may use any of it), and all of numpy (LBD's own, which a
# plugin's packages such as scipy build on). Left out: what can't run here or isn't for programs.
STDLIB_LEFT_OUT = {"__phello__", "_testcapi", "_testinternalcapi", "_testbuffer", "_testimportmultiple",
                   "_testmultiphase", "_testsinglephase", "_testclinic", "_xxtestfuzz", "_ctypes_test",
                   "antigravity", "this", "idlelib", "turtle", "turtledemo", "test", "lib2to3", "ensurepip",
                   "venv", "pydoc_data"}
ONLY_ON = {"win32": {"msvcrt", "winreg", "winsound", "_winapi", "nt", "_msi", "msilib", "_overlapped"},
           "darwin": {"_scproxy"},
           "linux": {"ossaudiodev", "spwd", "nis"}}
NOT_ON_WINDOWS = {"posix", "_posixsubprocess", "_posixshmem", "grp", "pwd", "termios", "tty", "pty", "fcntl",
                  "resource", "syslog", "curses", "_curses", "_curses_panel", "readline", "crypt", "_crypt"}
STDLIB_LEFT_OUT |= {name for platform, names in ONLY_ON.items() if not sys.platform.startswith(platform) for name in names}
if sys.platform == "win32":
    STDLIB_LEFT_OUT |= NOT_ON_WINDOWS


def stdlib_modules():
    names = []
    for name in sorted(sys.stdlib_module_names):
        if name in STDLIB_LEFT_OUT:
            continue
        names += [m for m in collect_submodules(name, filter=lambda m: ".test" not in m and not m.startswith("test."))
                  if m.split(".")[0] not in STDLIB_LEFT_OUT] or [name]
    return names


PLUGIN_IMPORTS = stdlib_modules() + collect_submodules(
    "numpy", filter=lambda m: ".tests" not in m and "f2py" not in m and "distutils" not in m and "_pyinstaller" not in m)

# what the app holds, from what was collected (not from requirements): _pins.txt, _modules.txt,
# _extras.json and _in_part.json (the packages it holds in part) beside plugin_install.py (plan 30f;
# review 30e-install #3; review p35-install #4). Only a package collected whole is pinned (review
# 30f-2 #13): LBD's own requirements are collected whole (each top-level module of theirs, e.g.
# matplotlib's pylab, pyyaml's _yaml, which nothing imports at build time).
sys.path.insert(0, str(ROOT / "packaging"))
import app_holds  # noqa: E402

LBD_PACKAGES = lbd_packages()

a = Analysis(
    [str(ROOT / "packaging" / "entry.py")],
    pathex=[str(VIEWER_SRC), str(LBD_SRC)],
    # every file of the lbd package that isn't code is read at run time (the names of a saved view, the
    # help words of the Styles form, the template of a new plugin ...): all of them, not a list kept
    # by hand (view-names.json was forgotten: Explore couldn't open a file with an unknown setting)
    datas=[(str(STATIC), "lbd_viewer/static")] + app_holds.data_files(LBD_SRC / "lbd"),
    binaries=[(UV, "uv")],
    # matplotlib picks its output backends by name at savefig() time, so list them explicitly.
    # watchdog picks its observer per system (Windows, macOS FSEvents, Linux inotify) at import time.
    hiddenimports=collect_submodules("uvicorn") + collect_submodules("lbd_viewer") + collect_submodules("lbd") + collect_submodules("watchdog") + [
        "matplotlib.backends.backend_agg",
        "matplotlib.backends.backend_svg",
        "matplotlib.backends.backend_pdf",
    ] + PLUGIN_IMPORTS + app_holds.required_modules(LBD_PACKAGES),
    excludes=["IPython", "pytest", "PyQt5", "PyQt6", "PySide2", "PySide6", "notebook", "jupyter_client"],
    noarchive=False,
)
a.datas += app_holds.write(Path(workpath) / "plugin-lists", a.pure, a.binaries, LBD_PACKAGES)

pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="lbd-view",
    console=False,  # Windows: no console window; output goes to a log file (see entry.py)
    icon=str(ICON) if sys.platform == "win32" and ICON.is_file() else None,
)
coll = COLLECT(exe, a.binaries, a.datas, name="LBDViewer")

if sys.platform == "darwin":
    # macOS: an app bundle that opens .lbd files from Finder (lbd_viewer/macapp.py handles them).
    sys.path.insert(0, str(ROOT / "scripts"))
    from check_versions import release_version, shown_version, stamped_commit

    # macOS wants numbers only in the bundle version; the version as people see it (1.2.0-dev+abc1234
    # for a development build, plan 33 item 4) is in LBDVersion, which install-macos.sh reads.
    VERSION = release_version("number")
    # The oldest macOS the app runs on. scripts/build_macos.sh checks that no bundled library
    # needs a newer one.
    MACOS_MIN = "14.0"   # measured by the first release build (1.0.0): bundled libraries need 14
    LBD_TYPE = "io.github.patrick-csliu.lbd.data"
    app = BUNDLE(
        coll,
        name="LBD Viewer.app",
        icon=str(ROOT / "packaging" / "icons" / "lbd.icns"),
        bundle_identifier="io.github.patrick-csliu.lbd",
        version=VERSION,
        info_plist={
            "CFBundleName": "LBD Viewer",
            "CFBundleDisplayName": "LBD Viewer",
            "CFBundleShortVersionString": VERSION,
            "LBDVersion": shown_version(commit=stamped_commit()),
            "LSMinimumSystemVersion": MACOS_MIN,
            "NSHighResolutionCapable": True,
            # LBD Viewer opens .lbd files (double-click, "Open With")...
            "CFBundleDocumentTypes": [{
                "CFBundleTypeName": "LBD data file",
                "CFBundleTypeRole": "Viewer",
                "LSHandlerRank": "Owner",
                "LSItemContentTypes": [LBD_TYPE],
            }],
            # ...and tells macOS what a .lbd file is.
            "UTExportedTypeDeclarations": [{
                "UTTypeIdentifier": LBD_TYPE,
                "UTTypeDescription": "LBD data file",
                "UTTypeConformsTo": ["public.data"],
                "UTTypeIconFile": "lbd.icns",
                "UTTypeTagSpecification": {
                    "public.filename-extension": ["lbd"],
                    "public.mime-type": ["application/x-lbd"],
                },
            }],
        },
    )
