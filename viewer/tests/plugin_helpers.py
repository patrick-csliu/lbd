"""Helpers of the plugin host's tests: small plugin projects made on the fly, beside LBD's test
plugins (tests/plugins/lbd-demo, lbd-crash)."""

import textwrap
from pathlib import Path

from lbd.plugins.discovery import in_development_folder

REPO = Path(__file__).resolve().parents[2]
TEST_PLUGINS = REPO / "tests" / "plugins"


def make_plugin(root: Path, plugin_id: str, code: str, contributions: str, name: str = "", network: bool = False,
                extra_modules: dict = None) -> Path:
    """A plugin project `root/<plugin_id>` (pyproject.toml, package, manifest), loadable as a
    development folder. `code`: its `calls.py`; `contributions`: the manifest's contributions."""
    package = plugin_id.replace("-", "_")
    folder = root / plugin_id
    src = folder / "src" / package
    src.mkdir(parents=True, exist_ok=True)
    (folder / "pyproject.toml").write_text(textwrap.dedent(f"""\
        [project]
        name = "{plugin_id}"
        version = "0.1.0"
        requires-python = ">=3.11"

        [project.entry-points."lbd.plugins"]
        {plugin_id} = "{package}:lbd-plugin.toml"
        """), encoding="utf-8")
    (src / "__init__.py").write_text("", encoding="utf-8")
    (src / "calls.py").write_text(textwrap.dedent(code), encoding="utf-8")
    for module, text in (extra_modules or {}).items():
        (src / f"{module}.py").write_text(textwrap.dedent(text), encoding="utf-8")
    net = '{ uses = true, why = "tests" }' if network else "{ uses = false }"
    (src / "lbd-plugin.toml").write_text(textwrap.dedent(f"""\
        lbd_plugin_api = 1
        id = "{plugin_id}"
        name = "{name or plugin_id}"
        requires_lbd = ">=3.1"

        [declares]
        network = {net}
        files = {{ reads = "given" }}
        extra = {{ writes = false }}
        """) + textwrap.dedent(contributions).replace("PACKAGE", package), encoding="utf-8")
    return folder


def commands(*names: str, module: str = "calls") -> str:
    """Manifest lines: one command per name, its function `calls:<name>`."""
    return "".join(f'\n[[contributions.commands]]\nname = "{n}"\ntitle = "{n.capitalize()}"\n'
                   f'function = "PACKAGE.{module}:{n}"\n' for n in names)


def found(folder: Path):
    """The plugin of a development folder, checked usable."""
    (f,) = in_development_folder(folder)
    assert f.usable, f.error
    return f


def exit_at_once(conn, parent_pid, setup):
    """In place of plugin_worker.serve: a plugin process that ends before it is ready (before any
    of the plugin's code could run)."""
    import os

    os._exit(5)
