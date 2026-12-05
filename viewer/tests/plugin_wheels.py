"""Wheels and plugin bundles made by hand for the tests of adding plugins from a file (plan 30f):
the same files a build tool makes (a zip with the package, its `.dist-info` with METADATA,
entry_points.txt, WHEEL and RECORD with each file's checksum), made in a moment and offline.
Nothing here is installed into the environment the tests run in."""

import base64
import hashlib
import sys
import zipfile
from pathlib import Path
from typing import Dict, Iterable, Optional, Sequence

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib

REPO = Path(__file__).resolve().parents[2]
HELLO = REPO / "examples" / "plugins" / "lbd-hello"


def _digest(data: bytes) -> str:
    return "sha256=" + base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()


def write_wheel(out: Path, name: str, version: str, files: Dict[str, bytes], *, requires: Sequence[str] = (),
                entry_points: Optional[Dict[str, str]] = None, tag: str = "py3-none-any", summary: str = "",
                extra_entries: Optional[Dict[str, bytes]] = None, metadata_version: Optional[str] = None) -> Path:
    """A wheel `out/<name>-<version>-<tag>.whl` holding `files` ({path in the wheel: bytes}).
    `extra_entries`: written as they are, not listed in RECORD (to test what LBD refuses);
    `metadata_version`: another `Version:` in METADATA than the file name's (to test refusals)."""
    dist = name.replace("-", "_")
    info = f"{dist}-{version}.dist-info"
    meta = (f"Metadata-Version: 2.1\nName: {name}\nVersion: {metadata_version or version}\nSummary: {summary}\n"
            f"Requires-Python: >=3.9\n" + "".join(f"Requires-Dist: {r}\n" for r in requires))
    entries = dict(files)
    entries[f"{info}/METADATA"] = meta.encode()
    entries[f"{info}/WHEEL"] = f"Wheel-Version: 1.0\nGenerator: lbd-tests\nRoot-Is-Purelib: true\nTag: {tag}\n".encode()
    if entry_points:
        entries[f"{info}/entry_points.txt"] = ("[lbd.plugins]\n" + "".join(f"{k} = {v}\n" for k, v in entry_points.items())).encode()
    record = "".join(f"{p},{_digest(d)},{len(d)}\n" for p, d in entries.items()) + f"{info}/RECORD,,\n"
    entries[f"{info}/RECORD"] = record.encode()
    entries.update(extra_entries or {})
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{dist}-{version}-{tag}.whl"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p, d in entries.items():
            zf.writestr(p, d)
    return path


def plugin_wheel(project: Path, out: Path, *, version: Optional[str] = None, requires: Optional[Sequence[str]] = None,
                 tag: str = "py3-none-any", change: Optional[Dict[str, str]] = None) -> Path:
    """The wheel of a plugin project (`src/<package>`), as `pip wheel` would make it.
    `version`: another version than the project's; `requires`: its listed packages (default: the
    project's); `change`: {file in the package: new text} (e.g. a manifest that differs)."""
    meta = tomllib.loads((project / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    eps = meta["entry-points"]["lbd.plugins"]
    package = next(iter(eps.values())).split(":")[0]
    files = {}
    for p in sorted((project / "src" / package).rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            files[f"{package}/{p.relative_to(project / 'src' / package).as_posix()}"] = p.read_bytes()
    for rel, text in (change or {}).items():
        files[f"{package}/{rel}"] = text.encode()
    return write_wheel(out, meta["name"], version or meta["version"], files,
                       requires=meta.get("dependencies", []) if requires is None else requires,
                       entry_points=eps, tag=tag, summary=meta.get("description", ""))


def package_wheel(out: Path, name: str, version: str, *, requires: Sequence[str] = (), value: str = "1",
                  tag: str = "py3-none-any") -> Path:
    """A plain package (not a plugin) whose module `<name>` has `VALUE = <value>`."""
    module = name.replace("-", "_")
    return write_wheel(out, name, version, {f"{module}/__init__.py": f"VALUE = {value}\n".encode()},
                       requires=requires, tag=tag)


def bundle(path: Path, wheels: Iterable[Path], extra: Optional[Dict[str, bytes]] = None) -> Path:
    """A `.lbdplugin` bundle: the wheels side by side (and `extra` entries, to test refusals)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for w in wheels:
            zf.write(w, Path(w).name)
        for name, data in (extra or {}).items():
            zf.writestr(name, data)
    return path


def installed_wheel(name: str, out: Path) -> Path:
    """The wheel of a package installed in this Python (e.g. scipy for lbd-peaks' bundle), made
    again from its installed files, offline: its files as RECORD lists them (no `__pycache__`), its
    `.dist-info` with a new RECORD, and its own tags (WHEEL). Stored, not compressed: quick."""
    import importlib.metadata as md

    dist = md.distribution(name)
    tags = [line.split(":", 1)[1].strip() for line in (dist.read_text("WHEEL") or "").splitlines()
            if line.startswith("Tag:")]
    info = next(str(f).split("/")[0] for f in dist.files if str(f).split("/")[0].endswith(".dist-info"))
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{info[: -len('.dist-info')]}-{tags[0]}.whl"
    skip = {f"{info}/RECORD", f"{info}/INSTALLER", f"{info}/REQUESTED", f"{info}/direct_url.json"}
    record = []
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as zf:
        for f in dist.files:
            rel = str(f).replace("\\", "/")
            if rel in skip or "__pycache__" in rel or rel.startswith(".."):
                continue
            data = Path(dist.locate_file(f)).read_bytes()
            zf.writestr(rel, data)
            record.append(f"{rel},{_digest(data)},{len(data)}\n")
        zf.writestr(f"{info}/RECORD", "".join(record) + f"{info}/RECORD,,\n")
    return path


def shown_body(shown: dict, path) -> dict:
    """The body of `POST /api/plugins/add` the page sends after `shown` (the preview's answer):
    the path, the checksum it was shown and each plugin's packages as shown (`name==version`, a
    download with its checksum: api.ts `shownPackage`)."""
    return {"path": str(path), "sha256": shown["sha256"],
            "packages": {p["id"]: [shown_package(x) for x in p["packages"]] for p in shown["plugins"]}}


def shown_package(x: dict) -> str:
    return f"{x['name']}=={x['version']}" + (f" --hash=sha256:{x['sha256']}" if x.get("sha256") else "")


def add_shown(client, path, **change):
    """Add a plugin file as the page does: read it first (preview), then Add with what was shown
    (`change`: parts of the body sent otherwise). A file whose preview is refused: that answer."""
    r = client.post("/api/plugins/preview", json={"path": str(path)})
    if r.status_code != 200:
        return r
    return client.post("/api/plugins/add", json={**shown_body(r.json(), path), **change})
