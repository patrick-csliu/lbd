"""Cross-language round trip: every language writes the fixture, every language reads all of them.

    uv run python tests/crosslang/run_all.py [--keep OUTDIR] [--only ID ...]

Languages are discovered from languages/*/language.toml ([crosslang] section); a language whose
required program is not on PATH is skipped with a notice. The fixture is defined in README.md
next to this script. Then a Python measurement is written slowly, and every language with a
`read_live` command reads it while it is written.
"""

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from languages import discover  # noqa: E402


from old_form import to_old_form  # noqa: E402 (next to this file)

def show(result) -> None:
    text = (result.stdout + result.stderr).strip()
    if text:
        print("\n".join("    " + line for line in text.splitlines()))


def main(argv=None) -> int:
    # Child programs print any character (e.g. Julia's ✓); never crash on a narrow console encoding.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", type=Path, help="write fixtures here and keep them")
    ap.add_argument("--only", nargs="+", metavar="ID", help="run only these languages")
    args = ap.parse_args(argv)

    known = discover()
    if args.only:
        unknown = set(args.only) - {lang.id for lang in known}
        if unknown:
            print(f"--only: unknown language id(s) {sorted(unknown)}; known: {[lang.id for lang in known]}",
                  file=sys.stderr)
            return 2
    langs = []
    for lang in known:
        if not lang.section("crosslang") or (args.only and lang.id not in args.only):
            continue
        missing = lang.missing_tool("crosslang")
        if missing:
            print(f"{lang.name}: skipped ({missing} not on PATH)")
            continue
        langs.append(lang)

    if not langs:
        print("no language could be tested (all skipped)", file=sys.stderr)
        return 1
    root = args.keep or Path(tempfile.mkdtemp(prefix="lbd-crosslang-"))
    root.mkdir(parents=True, exist_ok=True)
    print(f"fixtures in {root}")
    failed = []   # the steps that failed, named again at the end (a CI log shows only the last lines)

    def step(name, passed):
        if not passed:
            failed.append(name)

    for lang in langs:
        print(f"[write] {lang.name}")
        r = lang.run(lang.section("crosslang")["write"], out=root / lang.id, root=root)
        show(r)
        step(f"write {lang.name}", r.returncode == 0)
    step("old form files", old_form_files(langs, root))
    step("plot keep file", plot_keep_file(langs, root))
    step("plugins file", plugins_file(langs, root))
    step("derived file", derived_file(root))
    step("converted file", converted_file(langs, root))
    for lang in langs:
        print(f"[check] {lang.name}")
        r = lang.run(lang.section("crosslang")["check"], root=root)
        show(r)
        step(f"check {lang.name}", r.returncode == 0)
    step("live", read_while_measuring(langs, root))
    step("heartbeat", heartbeats(langs, root))
    step("style", styles(langs, root))
    step("large metadata", large_meta(langs, root))
    ok = not failed
    if not args.keep:
        shutil.rmtree(root, ignore_errors=True)
    n = len(langs)
    print(f"{'ALL OK' if ok else 'FAILURES'} ({n} languages, {n}x{n} reads)"
          + ("" if ok else ": " + ", ".join(failed) + " (each step's output is above)"))
    return 0 if ok else 1


def old_form_files(langs, root: Path) -> bool:
    """The files of one language rewritten as LBD 1.2 – 2.1 stored data points (role "point" axes),
    in `oldform/`: every language's check reads them as it reads the others (plan 19, 19.16)."""
    source = next((root / lang.id for lang in langs if (root / lang.id / "fixture.lbd").exists()), None)
    if source is None:
        return True
    print(f"[old form] {source.name}'s fixture.lbd and groups.lbd, as LBD 2.0 wrote data points")
    out = root / "oldform"
    out.mkdir(exist_ok=True)
    for name in ("fixture.lbd", "groups.lbd"):
        if (source / name).exists():
            shutil.copy2(source / name, out / name)
            to_old_form(out / name)
    return True


PLOT_KEEP = {   # a saved view as a newer LBD (zzz) or a program (plan 29 item 7: title, y_label,
    # annotations at the top, not in axes and calls) could write it (plan 20.17, 20a §11.2)
    "spec": {"lbd_view": 2, "kind": "heatmap", "values": ["M"], "steps": [{"op": "subtract_mean", "along": "x"}],
             "plugins": {"lbd-demo": "1.2.0"}, "zzz": {"a": [1], "b": None},
             "title": "T", "y_label": "Y", "annotations": [{"method": "axvline", "args": [1]}]},
    "style": {"lbd_style": 4, "quantities": {"S21.db": {"vmin": -20}},
              "rcparams": {"font.size": 9, "xtick.major.pad": 2}},
}

PLOT_OLDER = {  # a saved view and styles as an older LBD wrote them (spec §1.5: kept, not read)
    "spec": {"kind": "heatmap", "values": ["M"], "curves": [{"color": "red"}]},
    "style": {"lbd_style": 3, "figure": {"width_mm": 120}},
    "style_base": {"figure": {"width_mm": 85, "font": {"size_pt": 10}}},
}


def plot_keep_file(langs, root: Path) -> bool:
    """One language's fixture.lbd, twice, with a saved view an older reader could lose. In
    `plotkeep/`: settings it doesn't know (each reader says so in the same words), a key that isn't a name in every language (`S21.db`,
    `xtick.major.pad`), one-item lists, and an attribute it doesn't know. In `plotolder/`: a view
    and styles of an older LBD, which no language reads (spec §1.5). Every check reads both as
    fixtures, and its load-and-save-again step must keep /plot as written."""
    import h5py, json
    source = next((root / lang.id for lang in langs if (root / lang.id / "fixture.lbd").exists()), None)
    if source is None:
        return True
    print(f"[plot keep] {source.name}'s fixture.lbd with settings a newer LBD could save, and an older LBD's")
    for folder, attrs in (("plotkeep", PLOT_KEEP), ("plotolder", PLOT_OLDER)):
        out = root / folder
        out.mkdir(exist_ok=True)
        shutil.copy2(source / "fixture.lbd", out / "fixture.lbd")
        with h5py.File(out / "fixture.lbd", "r+") as f:
            g = f["plot"]
            for key, value in attrs.items():
                g.attrs[key] = json.dumps(value)
            g.attrs["zzz_attr"] = "kept"
    return True


DERIVED_SOURCE_ID = "01936d2a-7e10-7000-8000-00000000c0de"
DERIVED_SEED = 2 ** 53 - 1             # the largest seed: exact in every language


def derived_file(root: Path) -> bool:
    """A plugin's analysis saved from Explore (plan 30, 3a), in `derived/derived.lbd`, written by
    LBD Viewer's own code (plugin_explore.results_dataset) from fixed rows: every check reads it
    (README.md, "Derived result fixture definition")."""
    import numpy as np
    from lbd.plot.operations import Grid, Quantity
    from lbd_viewer import plugin_explore as pe

    print("[derived] an analysis's results as LBD Viewer saves them, in derived/derived.lbd")
    g = Grid(a=np.array([[1.0, 5.0, 2.0], [11.0, 15.0, 12.0]]), x=np.array([4e9, 5e9, 6e9]), t=np.array([-30.0, -20.0]),
             value=Quantity("S21", "dB"), xq=Quantity("Frequency", "Hz"), tq=Quantity("Power", "dBm"))
    rows = [pe.Row(index=0, at="Power = -30 dBm", t=-30.0, points=3,
                   numbers={"centre": [5e9, 1e8], "width": [2e8, 2e6]},
                   curves=[{"x": np.array([4e9, 5e9, 6e9]), "y": np.array([0.5, 5.0, 0.5]), "label": "peak"}],
                   marks=[{"x": 5e9, "y": None, "label": "centre"}]),
            pe.Row(index=1, at="Power = -20 dBm", t=-20.0, points=1,
                   error="1 point to work on; Demo peak fit needs at least 2")]
    source = {"kind": "curve", "path": "sweep.lbd", "file": "sweep.lbd", "id": DERIVED_SOURCE_ID, "title": "Sweep",
              "meta": {"sample": "chip – é"}, "spec": {}, "x_name": "f", "t_name": "power", "value": "S21",
              "colors": [], "grid": g, "shown": [0, 1], "units": {}, "input": "shown", "per_trace": True,
              "steps": [{"value": "S21", "form": None},
                        {"op": "lbd-demo:add_offset", "plugin": "lbd-demo", "version": "0.1.0", "on": True,
                         "along": "x", "params": {"offset": 2}}]}
    run = pe.Run(id=1, plugin="lbd-demo", plugin_name="LBD Demo", version="0.1.0", name="peak_fit",
                 title="Demo peak fit", params={"background": "constant"}, along="x",
                 columns=[{"name": "centre", "title": "Centre", "unit": "Hz"}, {"name": "width", "title": "Width", "unit": "Hz"}],
                 total=2, form=None, source=source, rows=rows, state="done", seed=DERIVED_SEED)
    out = root / "derived"
    out.mkdir(exist_ok=True)
    pe.save_results(run, out / "derived.lbd")
    return True


def plugins_file(langs, root: Path) -> bool:
    """One language's fixture.lbd, in `plugins/`, with a plugin's results (spec §1.10) as LBD
    Viewer writes them: every check reads them with its `plugin_data`, and its load-and-save-again
    step must keep them (README.md, "Plugins fixture definition")."""
    import h5py, json
    import numpy as np
    source = next((root / lang.id for lang in langs if (root / lang.id / "fixture.lbd").exists()), None)
    if source is None:
        return True
    print(f"[plugins] {source.name}'s fixture.lbd with a plugin's results in /plugins/lbd-demo")
    out = root / "plugins"
    out.mkdir(exist_ok=True)
    shutil.copy2(source / "fixture.lbd", out / "fixture.lbd")
    with h5py.File(out / "fixture.lbd", "r+") as f:
        g = f.create_group("plugins").create_group("lbd-demo")
        g.attrs["plugin"] = "lbd-demo"
        g.attrs["version"] = "1.2.0"
        g.attrs["written"] = "2026-12-04T09:30:00.125Z"
        g.attrs["from"] = json.dumps({"contribution": "find-peaks", "parameters": {"height": 0.5}})
        g.attrs["count"] = np.int64(2)
        g["positions"] = np.array([1.0, 3.0])
        g["table"] = 10.0 * np.arange(2)[:, None] + np.arange(3)[None, :]
        g["names"] = np.array(["first", "zweite – ü"], dtype=h5py.string_dtype())
        d = g.create_group("details")
        d.attrs["method"] = "local maxima"
        d["widths"] = np.array([0.1, 0.2])
    return True


DEMO_PLUGIN = Path(__file__).resolve().parents[1] / "plugins" / "lbd-demo"
CONVERTED_TABLE = "# demo-table 1\n# created 2026-01-02T03:04:05+00:00\n0 1.5\n1 2.5\n2 4.0\n"


def converted_file(langs, root: Path) -> bool:
    """LBD's test plugin's demo table converted to `converted/converted.lbd` as `lbd convert` and
    LBD Viewer's Convert to .lbd… write it (plan 30e): every check reads it with its note of where
    it came from (README.md, "Converted file definition")."""
    if not any(lang.id == "python" for lang in langs):
        return True
    from lbd.plugins import converting as cv
    from lbd.plugins.discovery import in_development_folder

    print("[converted] lbd-demo's demo table converted to .lbd")
    out = root / "converted"
    out.mkdir(exist_ok=True)
    src = out / "converted.demo.txt"
    src.write_text(CONVERTED_TABLE, encoding="utf-8", newline="\n")
    (match,) = cv.matching(in_development_folder(DEMO_PLUGIN), src, "converters")
    done = cv.convert_here(src, match)
    ok = [p.name for p in done.paths] == ["converted.lbd"]
    print(f"    {'ok' if ok else 'FAILED: wrote ' + repr([p.name for p in done.paths])}")
    return ok


LIVE_ROWS = 200        # written at about 20 rows per second


def read_while_measuring(langs, root: Path) -> bool:
    """A Python measurement read by every language while it is written (needs Python's Writer)."""
    readers = [lang for lang in langs if lang.section("crosslang").get("read_live")]
    if not readers or not any(lang.id == "python" for lang in langs):
        return True
    print(f"[live] {', '.join(lang.name for lang in readers)} reading a Python measurement while it is written")
    folder = root / "live-reading"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "measuring.lbd"
    procs = [subprocess.Popen(lang.command(lang.section("crosslang")["read_live"], file=target, root=root),
                              cwd=lang.dir, env=lang.env(file=target, root=root), stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
             for lang in readers]
    python = next(lang for lang in langs if lang.id == "python")
    writer = python.run(["{python}", "crosslang/write_live.py", str(target), str(LIVE_ROWS),
                         *(lang.id for lang in readers)])
    show(writer)
    ok = writer.returncode == 0
    for lang, proc in zip(readers, procs):
        try:
            out, _ = proc.communicate(timeout=180)
        except subprocess.TimeoutExpired:
            proc.kill()
            out, _ = proc.communicate()
            out += f"\n{lang.name}: still reading after 180 s"
        print("\n".join("    " + line for line in out.strip().splitlines()))
        ok &= proc.returncode == 0
    return ok


def heartbeats(langs, root: Path) -> bool:
    """Every language's Writer leaves a heartbeat that Python reads (README.md, "The heartbeat")."""
    import socket

    import lbd

    ok = True
    for lang in [lang for lang in langs if lang.section("crosslang").get("write_heartbeat")]:
        print(f"[heartbeat] {lang.name}")
        out = root / f"heartbeat-{lang.id}"
        r = lang.run(lang.section("crosslang")["write_heartbeat"], out=out, root=root)
        show(r)
        problems = [] if r.returncode == 0 else ["the script failed"]
        if not problems:
            try:
                beat = lbd.writing_progress(out / "stopped.lbd.writing")
            except lbd.LBDError as e:
                beat, problems = None, [str(e)]
            if beat is None and not problems:
                problems.append("no stopped.lbd.live")
            if beat is not None:
                v = (beat.get("values") or {}).get("S21") or {}
                want = {"points": 21, "total": 28, "per_write": 7,
                        "axes": [{"name": "power", "index": 2, "length": 4}]}
                got = {"points": v.get("points"), "total": v.get("total"), "per_write": v.get("per_write"),
                       "axes": [{k: a.get(k) for k in ("name", "index", "length")} for a in v.get("axes") or []]}
                if got != want:
                    problems.append(f"S21 progress {got}, expected {want}")
                if (beat.get("computer") or "").lower() != socket.gethostname().lower():
                    problems.append(f"computer {beat.get('computer')!r}, expected {socket.gethostname()!r}")
                if not str(beat.get("program", "")).lower().startswith(lang.id):
                    problems.append(f"program {beat.get('program')!r} doesn't name {lang.id}")
            if (out / "finished.lbd.live").exists():
                problems.append("finished.lbd.live is left after the finish")
            if not (out / "finished.lbd").exists():
                problems.append("finished.lbd is missing")
        print(f"    {'ok' if not problems else 'FAILED: ' + '; '.join(problems)}")
        ok &= not problems
    return ok


STYLE_FILE = {   # a partial style file (README.md, "The style saved with the data")
    "lbd_style": 4,
    "name": "Cross – ü",
    "description": "the cross-language style",
    "rcparams": {"figure.figsize": [4.724409448818897, 3.0], "font.size": 9, "font.family": ["DejaVu Sans"],
                 "axes.prop_cycle": "cycler('color', ['#123456'])", "axes.grid": True,
                 "xtick.direction": "out", "xtick.major.pad": 2},
    "kwargs": {"scatter": {"alpha": 0.5}, "legend": {"ncols": 2}},
    "lbd": {"legend": {"max_entries": 3}},
    "quantities": {"signal.db": {"vmin": -20, "vmax": 0}, "phase": {"scale": "log", "vmin": 0.1}},
}


def json_difference(a, b, at: str = "") -> str:
    """Where two parsed JSON values differ ("" if they don't); numbers compare by value (10 == 10.0)."""
    if isinstance(a, dict) and isinstance(b, dict):
        if set(a) != set(b):
            return f"{at or 'the style'}: keys {sorted(set(a) ^ set(b))} in only one"
        return next((d for k in a if (d := json_difference(a[k], b[k], f"{at}.{k}" if at else k))), "")
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return f"{at}: {len(a)} items, expected {len(b)}"
        return next((d for i, (x, y) in enumerate(zip(a, b)) if (d := json_difference(x, y, f"{at}[{i}]"))), "")
    if isinstance(a, bool) or isinstance(b, bool) or not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        return "" if type(a) is type(b) and a == b else f"{at}: {a!r}, expected {b!r}"
    return "" if a == b else f"{at}: {a!r}, expected {b!r}"


def styles(langs, root: Path) -> bool:
    """One style file saved whole with the data by every language (`write_style`): the files'
    `style_base` (as parsed JSON) and `style_name` equal what Python makes of the style file."""
    import json

    import h5py

    writers = [lang for lang in langs if lang.section("crosslang").get("write_style")]
    if not writers:
        return True
    from lbd.plot.api import complete_style

    folder = root / "style"
    folder.mkdir(parents=True, exist_ok=True)
    style = folder / "cross.lbd.json"
    style.write_text(json.dumps(STYLE_FILE, ensure_ascii=False, indent=2), encoding="utf-8")
    want_name, want_base = complete_style(style)
    ok = True
    for lang in writers:
        print(f"[style] {lang.name}")
        out = folder / lang.id
        r = lang.run(lang.section("crosslang")["write_style"], file=style, out=out, root=root)
        show(r)
        problems = [] if r.returncode == 0 else ["the script failed"]
        for name in ("styled.lbd", "styled-live.lbd") if not problems else ():
            if not (out / name).is_file():
                problems.append(f"{name} is missing")
                continue
            with h5py.File(out / name, "r") as f:
                attrs = f["plot"].attrs if "plot" in f else {}
                got_name, got_base = attrs.get("style_name"), attrs.get("style_base")
            got_name = got_name.decode() if isinstance(got_name, bytes) else got_name
            if got_name != want_name:
                problems.append(f"{name}: style_name {got_name!r}, expected {want_name!r}")
            if got_base is None:
                problems.append(f"{name}: no style_base")
                continue
            base = json.loads(got_base.decode() if isinstance(got_base, bytes) else got_base)
            diff = json_difference(base, want_base)
            if diff:
                problems.append(f"{name}: style_base differs from Python's at {diff}")
        print(f"    {'ok' if not problems else 'FAILED: ' + '; '.join(problems)}")
        ok &= not problems
    return ok


LARGE_META = "metadata 'big_array' is 800 KB; metadata holds at most 64 KB: store it as a value"


def large_meta(langs, root: Path) -> bool:
    """Metadata over 64 KB (spec §1.4, F-1000), with every language's `big_meta`: a 100 000-number
    metadata array is refused when set, on a dataset and on the Writer, with one message in every
    language; an older writer's file holding one (stored densely, as Julia once wrote it), loaded,
    changed and saved, keeps it whole."""
    import h5py
    import numpy as np

    scripts = [lang for lang in langs if lang.section("crosslang").get("big_meta")]
    source = next((root / lang.id for lang in langs if (root / lang.id / "fixture.lbd").exists()), None)
    if not scripts or source is None:
        return True
    folder = root / "bigmeta"
    folder.mkdir(parents=True, exist_ok=True)
    old = folder / "old.lbd"
    shutil.copy2(source / "fixture.lbd", old)
    big = np.arange(100000.0)
    with h5py.File(old, "r+") as f:
        f.move("meta", "meta.old")
        g = f.create_group("meta", track_order=True)       # an object header that holds large attributes
        for key, value in f["meta.old"].attrs.items():
            g.attrs[key] = value
        for key in f["meta.old"]:
            f.move(f"meta.old/{key}", f"meta/{key}")
        del f["meta.old"]
        g.attrs["big_array"] = big
    ok = True
    for lang in scripts:
        print(f"[large metadata] {lang.name}")
        out = folder / lang.id
        r = lang.run(lang.section("crosslang")["big_meta"], file=old, out=out, root=root)
        show(r)
        problems = [] if r.returncode == 0 else ["the script failed"]
        refused = [line.strip()[len("refused: "):] for line in (r.stdout or "").splitlines()
                   if line.strip().startswith("refused: ")]
        if refused != [LARGE_META, LARGE_META]:
            problems.append(f"refused with {refused!r}, expected the message {LARGE_META!r} twice "
                            "(a dataset, the Writer)")
        left = sorted(p.name for p in out.glob("refused.lbd*")) if out.is_dir() else []
        if left:
            problems.append(f"the refused Writer left {left}")
        saved = out / "bigmeta.lbd"
        if not saved.is_file():
            problems.append("bigmeta.lbd is missing")
        else:
            with h5py.File(saved, "r") as f:
                title = f.attrs.get("title")
                got = f["meta"].attrs.get("big_array")
                if (title.decode() if isinstance(title, bytes) else title) != f"edited by {lang.id}":
                    problems.append(f"bigmeta.lbd: title {title!r}")
                if got is None or not np.array_equal(got, big):
                    problems.append("bigmeta.lbd: meta/big_array was not kept whole")
                if "extra" in f and "not_saved" in f["extra"]:
                    problems.append("bigmeta.lbd: something was left out (/extra/not_saved)")
        print(f"    {'ok' if not problems else 'FAILED: ' + '; '.join(problems)}")
        ok &= not problems
    return ok


if __name__ == "__main__":
    sys.exit(main())
