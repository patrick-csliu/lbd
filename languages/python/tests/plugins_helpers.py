"""Helpers for the tests of `lbd.plugins`: the test plugins' folders, and an installed copy of a
plugin made by hand in a scratch folder (what `pip install --target` would leave: the package and
its `.dist-info` with METADATA, entry_points.txt and RECORD), so the tests find a plugin by its
entry point without installing anything into the environment the tests run in."""

import shutil
import sys
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib

REPO = Path(__file__).resolve().parents[3]
DEMO = REPO / "tests" / "plugins" / "lbd-demo"
CRASH = REPO / "tests" / "plugins" / "lbd-crash"
DEMO_MANIFEST = DEMO / "src" / "lbd_demo" / "lbd-plugin.toml"


def install_copy(project: Path, target: Path, *, version: str = None, manifest_in_record: bool = True,
                 init_text: str = None) -> Path:
    """Copy the plugin project `project` into `target` as an installed package; returns `target`.

    - `version`: another version than the project's;
    - `manifest_in_record=False`: RECORD doesn't list the manifest (as an editable install's);
    - `init_text`: the package's `__init__.py` replaced (e.g. one that fails when imported).
    """
    project = Path(project)
    target = Path(target)
    target.mkdir(parents=True, exist_ok=True)
    meta = tomllib.loads((project / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    version = version or meta["version"]
    eps = meta["entry-points"]["lbd.plugins"]
    package = next(iter(eps.values())).split(":")[0]
    shutil.copytree(project / "src" / package, target / package, dirs_exist_ok=True)
    if init_text is not None:
        (target / package / "__init__.py").write_text(init_text, encoding="utf-8")
    dist_info = target / f"{meta['name'].replace('-', '_')}-{version}.dist-info"
    dist_info.mkdir(exist_ok=True)
    (dist_info / "METADATA").write_text(
        f"Metadata-Version: 2.1\nName: {meta['name']}\nVersion: {version}\nSummary: {meta.get('description', '')}\n"
        f"Requires-Python: {meta.get('requires-python', '>=3.9')}\n"
        + "".join(f"Project-URL: {label}, {url}\n" for label, url in (meta.get("urls") or {}).items()),
        encoding="utf-8")
    (dist_info / "entry_points.txt").write_text(
        "[lbd.plugins]\n" + "".join(f"{k} = {v}\n" for k, v in eps.items()), encoding="utf-8")
    files = sorted(p.relative_to(target).as_posix() for p in (target / package).rglob("*") if p.is_file())
    if not manifest_in_record:
        files = [f for f in files if not f.endswith(".toml")]
    files += [f"{dist_info.name}/METADATA", f"{dist_info.name}/entry_points.txt", f"{dist_info.name}/RECORD"]
    (dist_info / "RECORD").write_text("".join(f"{f},,\n" for f in files), encoding="utf-8")
    return target


def plugin_project(where: Path, manifest: str, *, name: str = "lbd-mini", version: str = "1.0.0",
                   modules: dict = None) -> Path:
    """A small plugin project written for a test: `where/pyproject.toml`, its package with the
    manifest text and `modules` ({file name: source})."""
    package = name.replace("-", "_")
    (where / "src" / package).mkdir(parents=True, exist_ok=True)
    (where / "pyproject.toml").write_text(
        f'[project]\nname = "{name}"\nversion = "{version}"\nrequires-python = ">=3.9"\n\n'
        f'[project.entry-points."lbd.plugins"]\n{name} = "{package}:lbd-plugin.toml"\n', encoding="utf-8")
    (where / "src" / package / "__init__.py").write_text("", encoding="utf-8")
    (where / "src" / package / "lbd-plugin.toml").write_text(manifest, encoding="utf-8")
    for file, source in (modules or {}).items():
        (where / "src" / package / file).write_text(source, encoding="utf-8")
    return where


MINI = """
lbd_plugin_api = 1
id = "{id}"
name = "Mini"
requires_lbd = "{requires}"

[declares]
network = {{ uses = false }}
files = {{ reads = "given" }}
extra = {{ writes = false }}

[[contributions.commands]]
name = "hello"
title = "Say hello"
function = "{package}.calls:hello"
"""


def mini_manifest(id: str = "lbd-mini", requires: str = ">=3.0") -> str:
    return MINI.format(id=id, requires=requires, package=id.replace("-", "_"))
