"""The `lbd` command: `lbd convert` (plan 30e, 3b) and `lbd plugin` (plan 30g).

    lbd convert FILE... [--with PLUGIN:CONVERTER] [--to FOLDER] [--set NAME=VALUE]... [--again]
                        [--plugin-dev FOLDER]...
    lbd plugin new|check|dev|bundle ...     tools for writing a plugin (lbd.plugins.cli)

Converts foreign files (another program's data) into new `.lbd` files with a plugin's converter,
as LBD Viewer's **Convert to .lbd…** does: the plugin reads, LBD writes (a temporary name, read
back, renamed; never over another file), with the note of where each file came from
(`/meta/derived_from`). A file converted before (an `.lbd` in the destination folder made from
it) is skipped unless `--again` is given. The plugins are those installed in this Python (and
`--plugin-dev` project folders); their code runs in this process.

Exit status: 0 when every file was converted (or skipped as converted before), 1 when a file
couldn't be converted, 2 for a wrong command.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional


def _value(text: str) -> Any:
    """A `--set` value: JSON when it reads as JSON (numbers, true/false, lists), else the text."""
    try:
        return json.loads(text)
    except ValueError:
        return text


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="lbd", description="LBD (Lab Data) files from the command line.")
    sub = ap.add_subparsers(dest="command", metavar="COMMAND")
    c = sub.add_parser("convert", help="convert foreign files into new .lbd files with a plugin's converter",
                       description="Convert foreign files into new .lbd files with a plugin's converter. LBD writes "
                                   "the files; a file is never overwritten, and a file converted before is skipped "
                                   "unless --again is given.")
    c.add_argument("files", nargs="+", type=Path, help="the files to convert")
    c.add_argument("--with", dest="converter", metavar="PLUGIN:CONVERTER",
                   help="the converter to use, e.g. lbd-demo:demo_table (needed when several take a file)")
    c.add_argument("--to", type=Path, metavar="FOLDER", help="where the new files go (default: next to each file)")
    c.add_argument("--set", action="append", default=[], metavar="NAME=VALUE",
                   help="a parameter of the converter (VALUE as JSON, or as text); give it again for more")
    c.add_argument("--again", action="store_true", help="convert files converted before again, as new files")
    c.add_argument("--plugin-dev", action="append", default=[], type=Path, metavar="FOLDER",
                   help="also use the plugin project in FOLDER (for writing a plugin)")
    from .plugins import cli as plugin_cli

    plugin_cli.add_parser(sub)
    return ap


def _parameters(pairs: List[str]) -> Dict[str, Any]:
    out = {}
    for pair in pairs:
        name, eq, text = pair.partition("=")
        if not eq or not name.strip():
            raise SystemExit(f"lbd convert: --set {pair!r}: write it as NAME=VALUE")
        out[name.strip()] = _value(text)
    return out


def _plugins(dev_folders: List[Path]) -> List[Any]:
    try:
        from .plugins.discovery import discover
    except ImportError as e:
        raise SystemExit(f"lbd convert needs lbd's plugin support ({e}); install lbd's wheel with its "
                         f"extras: pip install \"lbd-<version>-py3-none-any.whl[plot,plugins]\" (the wheel is in LBD Viewer's "
                         f"sdk folder and in each release; from LBD's source: pip install \"./languages/python[plot,plugins]\")")

    return [f for f in discover(dev_folders=dev_folders) if f.usable]


def _choose(matches: List[Any], wanted: Optional[str], name: str) -> Any:
    """The converter for a file: the one asked for, or the only one that takes it."""
    if wanted is not None:
        chosen = [m for m in matches if m.ref == wanted]
        if not chosen:
            took = ", ".join(m.ref for m in matches) or "none"
            raise LookupError(f"{name}: {wanted} doesn't take this file (converters that do: {took})")
        return chosen[0]
    if not matches:
        raise LookupError(f"{name}: no converter of an installed plugin takes this file (its ending, or its "
                          f"first bytes, don't fit any); install a plugin that converts it")
    if len(matches) > 1:
        raise LookupError(f"{name}: several converters take this file ({', '.join(m.ref for m in matches)}); "
                          f"choose one with --with")
    return matches[0]


def convert(args: argparse.Namespace) -> int:
    from .io import set_program_note
    from .plugins import converting as cv

    if os.environ.get("LBD_NO_PLUGINS") == "1":
        print("lbd convert: plugins are turned off here (LBD_NO_PLUGINS=1); unset LBD_NO_PLUGINS to convert",
              file=sys.stderr)
        return 1
    if args.to is not None and not args.to.is_dir():
        print(f"lbd convert: --to {args.to}: not a folder; give an existing folder", file=sys.stderr)
        return 2
    parameters = _parameters(args.set)
    set_program_note("lbd convert")
    plugins = _plugins(args.plugin_dev)
    failed = False
    notes = cv.FolderNotes()                 # each destination folder read once (review 30e #17)
    for path in args.files:
        if not path.is_file():
            print(f"{path}: not a file; nothing converted", file=sys.stderr)
            failed = True
            continue
        try:
            match = _choose(cv.matching(plugins, path, "converters"), args.converter, path.name)
            done = cv.convert_here(path, match, to=args.to, parameters=parameters, again=args.again, notes=notes)
        except (LookupError, cv.ConvertFailed, OSError) as e:
            print(str(e) if isinstance(e, LookupError) else f"{path.name}: {e}", file=sys.stderr)
            failed = True
            continue
        if done.skipped is not None:
            again = " (give --again to convert it again)" if "converted before" in done.skipped else ""
            print(f"{path.name}: skipped: {done.skipped}{again}")
            failed = failed or "converted before" not in done.skipped
            continue
        print(f"{path.name} -> {', '.join(p.name for p in done.paths)} ({match.ref} {match.plugin.version})")
        for note in done.notes:
            print(f"  note: {note}")
    return 1 if failed else 0


def _utf8_console() -> None:
    """Every `lbd` command writes UTF-8 (a plugin's name, arrows, file names in any language), and a
    character the console can't show is replaced, never an error (review 30g #2)."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (ValueError, OSError):               # a stream that can't change any more: as it is
                pass


def main(argv: Optional[List[str]] = None) -> int:
    _utf8_console()
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:2] == ["plugin", "dev"] and not set(argv[2:3]) & {"-h", "--help"}:
        # `lbd plugin dev [FOLDER] [VIEWER OPTIONS...]`: everything after FOLDER is lbd-view's, as it
        # is (argparse would read lbd-view's own options as lbd's: review 30g #25)
        from .plugins import cli as plugin_cli

        rest = argv[2:]
        folder = rest.pop(0) if rest and not rest[0].startswith("-") else "."
        return plugin_cli.dev(Path(folder), rest)
    ap = _parser()
    args = ap.parse_args(argv)
    if args.command == "convert":
        return convert(args)
    if args.command == "plugin":
        from .plugins import cli as plugin_cli

        return plugin_cli.run(args)
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
