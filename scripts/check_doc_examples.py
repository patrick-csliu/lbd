"""Run the code examples in the documentation.

    uv run python scripts/check_doc_examples.py [--lang python matlab julia toml] [-v]

Every fenced code block of a language in README.md, languages/*/README.md, the example plugins'
examples/plugins/*/README.md and docs/ (also the indented ones inside content tabs) is run in a fresh temporary folder after a small prelude that
defines the sample data the examples use (`f`, `p`, `s21`, `d`, `sweep.lbd`, presets
`thesis`/`paper`, ...). See scripts/doc_examples/.

A block that only includes a file (`--8<-- "examples/julia/save_and_read.jl:2:20"`, as the
Examples pages do) runs that file's lines, in an empty folder of its own (as a user would run it).
A named section (`--8<-- "path/commands.py:fit_file"`) runs the lines between the file's
`--8<-- [start:fit_file]` and `--8<-- [end:fit_file]` markers.

Blocks that are signatures rather than runnable code (`def f(x) -> T`, `name(args) -> T`) are
skipped automatically. To skip any other block, put `<!-- no-check -->` on the line before its
opening fence.

A block of an example plugin's README runs with that plugin's code importable (its `src` folder
on the path), as its README's reader has it after adding the plugin.

A `toml` block is read as TOML; one that is a plugin's manifest, or a part of one (its
`[[contributions.*]]`, `[settings.*]`), is checked with the manifest's models and checks
(lbd.plugins.manifest), as LBD reads a plugin: a part alone gets a made-up header, and the
problems that only say what the part leaves out (another contribution it names, adding nothing)
don't count.

A language whose program (matlab, julia) is not on PATH is reported as skipped.
Exit code 1 if any example fails.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RUNNERS = Path(__file__).resolve().parent / "doc_examples"
LANGS = ("python", "matlab", "julia", "toml")
NO_CHECK = "<!-- no-check -->"
_SUMMARY = re.compile(r"^(\d+)/(\d+) ok$", re.M)
_FENCE = re.compile(r"^(?P<indent>[ \t]*)```(?P<lang>\w+)[^\n]*\n(?P<body>.*?)^(?P=indent)```", re.S | re.M)


def doc_files():
    return [REPO / "README.md", *sorted(REPO.glob("languages/*/README.md")),
            *sorted(REPO.glob("examples/plugins/*/README.md")), *sorted((REPO / "docs").rglob("*.md"))]


def _code_path(f: Path) -> list:
    """Folders a block of `f` imports from besides the environment: an example plugin's `src`."""
    src = f.parent / "src"
    return [str(src)] if f.parent.parent == REPO / "examples" / "plugins" and src.is_dir() else []


def extract(lang: str):
    """[{where, code}] for every block of `lang`."""
    blocks = []
    for f in doc_files():
        text = f.read_text(encoding="utf-8")
        for m in _FENCE.finditer(text):
            if m.group("lang") != lang:
                continue
            before = text[: m.start()].rstrip("\n").rsplit("\n", 1)[-1]
            if before.strip() == NO_CHECK:
                continue
            indent = len(m.group("indent"))
            code = "\n".join(line[indent:] for line in m.group("body").split("\n"))
            line = text[: m.start()].count("\n") + 1
            where = f"{f.relative_to(REPO).as_posix()}:{line}"
            included = _SNIPPET.fullmatch(code.strip())
            if included:                       # an example file included into the page: run that file,
                code, where = include(included), included.group("path")   # in an empty folder of its own
            blocks.append({"where": where, "code": code, "own_folder": bool(included), "path": _code_path(f)})
    return blocks


_SNIPPET = re.compile(r'--8<-- "(?P<path>[^":]+)(?::(?P<start>\d+):(?P<end>\d+)|:(?P<section>\w+))?"')


def include(m: "re.Match[str]") -> str:
    """The lines a `--8<-- "path:start:end"` or `--8<-- "path:section"` line includes (the whole
    file without either; a section's marker lines left out, as the docs build does)."""
    lines = (REPO / m.group("path")).read_text(encoding="utf-8").splitlines()
    if m.group("start"):
        lines = lines[int(m.group("start")) - 1: int(m.group("end"))]
    elif m.group("section"):
        name = m.group("section")
        start = next(i for i, line in enumerate(lines) if f"--8<-- [start:{name}]" in line)
        end = next(i for i, line in enumerate(lines) if f"--8<-- [end:{name}]" in line)
        lines = lines[start + 1:end]
    return "\n".join(lines) + "\n"


# ---- toml: plugin manifests (and parts of one) checked as LBD reads them

MANIFEST_KEYS = {"lbd_plugin_api", "id", "name", "requires_lbd", "icon", "declares", "settings", "contributions"}
# what a part of a manifest shown alone is given, to be read as a whole one
EXAMPLE_HEADER = {"lbd_plugin_api": 1, "id": "lbd-doc-example", "name": "Doc example", "requires_lbd": ">=3.1",
                  "declares": {"network": {"uses": False}, "files": {"reads": "given"}, "extra": {"writes": False}}}
# problems a part has only because the rest of its manifest isn't shown
PART_ONLY = ("the plugin adds nothing", "isn't one of this plugin's converters", "isn't a work page",
             "isn't one of this plugin's settings")


def manifest_problems(code: str, where: str):
    """The problems of a toml block: [] when fine, None when it is TOML but not a plugin manifest."""
    if sys.version_info >= (3, 11):
        import tomllib
    else:  # pragma: no cover
        import tomli as tomllib
    from lbd.plugins import manifest as mf

    try:
        data = tomllib.loads(code)
    except ValueError as e:
        return [f"not valid TOML: {e}"]
    if not data or not set(data) <= MANIFEST_KEYS or not {"lbd_plugin_api", "contributions", "settings"} & set(data):
        return None
    whole = "lbd_plugin_api" in data
    try:
        mf.parse(data if whole else {**EXAMPLE_HEADER, "contributions": {}, **data}, where)
        return []
    except mf.ManifestError as e:
        return [p for p in e.problems if whole or not any(x in p for x in PART_ONLY)]


def check_toml(blocks, verbose: bool):
    """(status, output) for the toml blocks."""
    lines, good = [], 0
    for b in blocks:
        problems = manifest_problems(b["code"], b["where"])
        if problems:
            lines.append(f"FAIL {b['where']}: " + "; ".join(problems))
        else:
            good += 1
            if verbose:
                lines.append(f"ok  {b['where']}" + (" (TOML, not a manifest)" if problems is None else ""))
    lines.append(f"{good}/{len(blocks)} ok")
    out = "\n".join(lines)
    print("\n".join(line for line in lines if verbose or line.startswith("FAIL") or line.endswith(" ok")))
    return ("passed" if good == len(blocks) else "FAILED"), out


def run_lang(lang: str, blocks, verbose: bool):
    """(status, output) for one language."""
    if lang == "toml":
        return check_toml(blocks, verbose)
    work = Path(tempfile.mkdtemp(prefix=f"lbd-doc-{lang}-"))
    blocks_file = work / "blocks.json"
    blocks_file.write_text(json.dumps(blocks), encoding="utf-8")
    env = dict(os.environ, LBD_DOC_BLOCKS=str(blocks_file), LBD_CONFIG_DIR=str(work / "config"),
               LBD_LANG_DIR=str(REPO / "languages" / lang), PYTHONIOENCODING="utf-8")
    if lang == "python":
        cmd = [sys.executable, str(RUNNERS / "run_python.py")]
    elif lang == "matlab":
        exe = shutil.which("matlab")
        if not exe:
            return "skipped", "matlab not on PATH"
        runners = str(RUNNERS).replace("'", "''")
        cmd = [exe, "-batch", f"addpath('{runners}'); run_matlab(getenv('LBD_DOC_BLOCKS'), getenv('LBD_LANG_DIR'))"]
    else:
        exe = shutil.which("julia")
        if not exe:
            return "skipped", "julia not on PATH"
        cmd = [exe, f"--project={REPO / 'languages' / 'julia'}", "--startup-file=no",
               str(RUNNERS / "run_julia.jl"), str(blocks_file)]
    r = subprocess.run(cmd, cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = r.stdout + r.stderr
    shutil.rmtree(work, ignore_errors=True)
    if verbose:
        print(out)
    else:
        print("\n".join(line for line in out.splitlines() if line.startswith("FAIL") or " ok" in line[-6:]))
    summary = _SUMMARY.search(out)
    # A runner that crashes before its summary line must not count as passed.
    ok = (r.returncode == 0 and summary is not None and summary.group(1) == summary.group(2)
          and not any(line.startswith("FAIL") for line in out.splitlines()))
    if summary is None:
        out += "\n(the runner ended without its 'N/M ok' summary line)"
    return ("passed" if ok else "FAILED"), out


def main(argv=None) -> int:
    # Child programs print any character (e.g. Julia's ✓); never crash on a narrow console encoding.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--lang", nargs="+", choices=LANGS, default=list(LANGS))
    ap.add_argument("-v", "--verbose", action="store_true", help="show every block, not only failures")
    args = ap.parse_args(argv)
    failed = False
    for lang in args.lang:
        blocks = extract(lang)
        print(f"== {lang}: {len(blocks)} blocks", flush=True)
        status, out = run_lang(lang, blocks, args.verbose)
        print(f"   {status}" + (f" ({out})" if status == "skipped" else ""))
        failed |= status == "FAILED"
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
