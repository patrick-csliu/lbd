"""Run the test suites and print a summary table.

    uv run python scripts/test_all.py [--fast] [--changed [REF] | --only SUITE ...] [--jobs N]
                                      [--workers N] [--shard I/N] [--record-durations]
                                      [--suite-limit MIN]

The suites (names for --only in brackets):
  1. each language's unit tests ([test] in languages/<id>/language.toml) [python, matlab, julia …],
  2. the viewer's Python tests [viewer], the check-2 oracles over generated files, no browser
     (tests/oracles/) [oracles], the tests of scripts/ and packaging/ [tools], the web UI type
     check [web], and the plugins' tests [plugins] (lbd.plugins and the viewer's plugin host, with
     the test plugins in tests/plugins/, and `lbd plugin check` on the demo and every example),
  3. the documentation: strict site build [docs], every code example [examples], and the docs
     check (scripts/check_docs.py on a site of its own: what the code has is on a page, Help
     targets, UI names, language tabs, pictures) [docs-check],
  4. the cross-language round-trip matrix [crosslang], file safety in every language (kills at
     each step, races on one computer, full disk; tests/file_safety/) [safety] and the viewer's
     end-to-end tests in a real browser [e2e] (viewer/tests/e2e/, Playwright with Chromium), all
     three skipped with --fast,
  5. the seeded random browser runs per page [random] (viewer/tests/e2e/test_random_*_e2e.py,
     marked `slow`, a few minutes): with --perf, with --only random, or when their own files changed;
     never with --fast,
  6. the Explore benchmark [benchmark] (scripts/benchmark_explore.py), only when the drawing code
     changed since its last run on this computer, or always with --perf; never with --fast or on
     GitHub. It runs alone, after the others: it measures time.

The suites run side by side (--jobs, default 4; --jobs 1: one after the other), so the whole run
takes about as long as its longest suite. The viewer's tests depend on timing; a test of theirs
that fails while other suites load the computer runs again alone at the end, and the summary
names it ("passed alone").

Inside the viewer's suites the tests run in parallel too (pytest-xdist, whole test files per
process): --workers N for the browser tests (default: as many as the computer has cores and
memory for, one Chromium each; the viewer's other tests get 2). --workers 1 runs them one by one.
Tests marked `serial` (they need the computer to themselves) run after the others, one by one.
--shard I/N runs one part of the browser tests (shards.py: whole files, balanced by the times in
viewer/tests/e2e/durations.json), as each CI job does; --record-durations rewrites that file from
this run's times. --changed runs only the suites that the files changed
since REF (default: the last commit, plus files not committed yet) can affect; --only names them.
A suite whose required program (e.g. matlab, or Playwright's Chromium) is missing is reported as skipped.
No suite can hang the run: each of its commands is stopped after --suite-limit minutes (default 90),
with what it printed so far, and each browser test after LBD_E2E_TEST_LIMIT seconds (default 300,
viewer/tests/e2e/conftest.py), which prints where every thread was.
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Dict, List, Optional, Set

sys.path.insert(0, str(Path(__file__).resolve().parent))
from languages import REPO, discover  # noqa: E402


def _escape(text: str, title: bool = False) -> str:
    """Escape text for a GitHub Actions workflow command (`::error title=...::message`)."""
    text = text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    return text.replace(":", "%3A").replace(",", "%2C") if title else text


# The longest one command of a suite may take (--suite-limit): a hung test run (a browser test
# waiting for ever, F-109) stops with what it printed so far instead of holding the whole run.
SUITE_LIMIT = 90 * 60


def _kill_tree(pid: int) -> None:
    """End a process and every process it started (pytest-xdist workers, Chromium, a viewer)."""
    try:
        import psutil

        parent = psutil.Process(pid)
        for p in [*parent.children(recursive=True), parent]:
            try:
                p.kill()
            except psutil.Error:
                pass
        return
    except ImportError:
        pass
    except Exception:
        return                                         # already gone
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True)
    else:
        try:
            os.killpg(pid, 9)
        except OSError:
            pass


def run(cmd, cwd: Path, env=None, limit: Optional[float] = None):
    """Run a command and collect its output. After `limit` seconds (default SUITE_LIMIT) it is
    ended with everything it started, and its output so far is returned with a line saying so
    (returncode -9)."""
    exe = shutil.which(cmd[0])
    if exe:
        cmd = [exe, *cmd[1:]]
    limit = SUITE_LIMIT if limit is None else limit
    extra = {"start_new_session": True} if os.name != "nt" else {}
    p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         encoding="utf-8", errors="replace", env=env, **extra)
    try:
        out, err = p.communicate(timeout=limit)
        return subprocess.CompletedProcess(cmd, p.returncode, out, err)
    except subprocess.TimeoutExpired:
        _kill_tree(p.pid)
        out, err = p.communicate()
        note = (f"\n\ntest_all.py: stopped after {limit / 60:.0f} min (--suite-limit): it was still running "
                f"with no end in sight. Above is everything it printed until then.\n")
        return subprocess.CompletedProcess(cmd, -9, out or "", (err or "") + note)


E2E_JUNIT = Path(tempfile.gettempdir()) / "lbd-e2e-times.xml"


def workers_for(asked: str):
    """(processes for the browser tests, for the viewer's other tests). auto: one per core but one,
    and no more than the memory holds (about 2 GB each: Chromium, a viewer, its preview workers)."""
    try:
        import xdist  # noqa: F401
    except ImportError:
        return 1, 1
    cores = os.cpu_count() or 1
    if asked != "auto":
        n = max(1, int(asked))
        return n, min(n, 2)
    try:
        import psutil

        ram_gb = psutil.virtual_memory().total / 2**30
    except Exception:
        ram_gb = 8.0
    n = max(1, min(cores - 1 if cores > 2 else cores, int(ram_gb // 2)))
    return n, (2 if cores >= 4 else 1)


def parallel_pytest(where: List[str], workers: int, env=None, junit: Optional[Path] = None,
                    marks: Optional[str] = None):
    """pytest in `workers` processes (whole files each), then the tests marked serial one by one.
    `marks`: only the tests this marker expression selects (e.g. "not slow")."""
    base = [sys.executable, "-m", "pytest", "-q", *where] + ([f"--junitxml={junit}"] if junit else [])
    if workers <= 1:
        r = run([*base, *(["-m", marks] if marks else [])], REPO, env)
        return ("passed" if r.returncode in (0, 5) else "FAILED", r.stdout + r.stderr)
    both = f" and ({marks})" if marks else ""
    a = run([*base, "-n", str(workers), "--dist", "loadfile", "-m", f"not serial{both}"], REPO, env)
    b = run([*[x for x in base if not x.startswith("--junitxml")], "-m", f"serial{both}"], REPO, env)
    ok = a.returncode in (0, 5) and b.returncode in (0, 5)      # 5: nothing collected (no serial tests)
    out = a.stdout + a.stderr + ("" if b.returncode == 5 else "\n" + b.stdout + b.stderr)
    return ("passed" if ok else "FAILED", out)


def record_durations(junit: Path) -> Path:
    """Each browser-test file's total time, from a JUnit report, into durations.json."""
    import json
    import xml.etree.ElementTree as ET

    sys.path.insert(0, str(REPO / "viewer" / "tests" / "e2e"))
    import shards

    times: Dict[str, float] = {}
    for case in ET.parse(junit).iter("testcase"):
        name = case.get("classname", "").split(".")[-1] + ".py"
        times[name] = times.get(name, 0.0) + float(case.get("time") or 0)
    old = shards.durations()
    old.update({k: round(v, 1) for k, v in times.items()})
    shards.DURATIONS.write_text(json.dumps(dict(sorted(old.items())), indent=1) + "\n", encoding="utf-8")
    return shards.DURATIONS


def _e2e_missing() -> str:
    """Why the browser tests can't run here, or "" if they can."""
    if not (REPO / "viewer/src/lbd_viewer/static/index.html").is_file():
        return "web UI not built: npm run build in viewer/web"
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return "Playwright not installed: uv sync --all-packages"
    with sync_playwright() as p:
        if not Path(p.chromium.executable_path).is_file():
            return "no browser: uv run playwright install chromium"
    return ""


# What a change can affect: the first matching path prefix gives the suites (a language's own
# folder is handled in `affected`). A path that matches nothing runs everything.
AFFECTS = [
    ("planning/", set()), ("CLAUDE.md", set()), (".claude/", set()), (".gitignore", set()),
    # the seeded random browser runs: their own files run them (else only --perf does)
    ("viewer/tests/e2e/random_walk.py", {"random"}), ("viewer/tests/e2e/test_random_", {"random"}),
    ("viewer/tests/e2e/", {"e2e"}), ("viewer/tests/", {"viewer"}),
    # what the docs check reads: the CLI flags, settings and HTTP routes (scripts/check_docs.py)
    *((f"viewer/src/lbd_viewer/{f}.py", {"viewer", "e2e", "safety", "oracles", "docs-check"}) for f in ("server", "config", "cli")),
    ("viewer/src/", {"viewer", "e2e", "safety", "oracles"}),
    ("viewer/web/src/", {"web", "e2e", "docs-check"}), ("viewer/web/", {"web", "e2e"}),
    ("docs/", {"docs", "examples", "docs-check"}), ("mkdocs.yml", {"docs", "docs-check"}), ("spec/", {"docs"}),
    ("CHANGELOG.md", {"docs"}), ("README.md", {"docs"}),
    ("tests/crosslang/README.md", {"crosslang", "docs"}), ("tests/crosslang/", {"crosslang"}), ("scripts/languages.py", {"tools", "crosslang"}),
    ("scripts/check_doc_examples.py", {"tools", "examples"}),
    ("scripts/check_docs", {"tools", "docs-check"}), ("scripts/docs_tasks.json", {"docs-check"}),
    ("scripts/redirects/", {"tools", "docs", "docs-check"}), ("scripts/mkdocs_hooks.py", {"tools", "docs", "docs-check"}),
    ("scripts/", {"tools"}),
    ("packaging/", {"tools"}), ("tests/file_safety/", {"safety"}), ("tests/oracles/", {"oracles"}),
    # plugins: the test plugins and the example plugins (the rest of the plugin code: see `affected`)
    ("tests/plugins/", {"plugins"}), ("examples/plugins/", {"plugins", "tools"}),
    ("tests/", {"tools"}), ("examples/", {"tools", "viewer"}),
]

# The plugins suite's tests: lbd.plugins' own (languages/python/tests), the viewer's plugin host
# (viewer/tests) and the example plugins' own (examples/plugins/<plugin>/tests), found by name so a
# new test file joins without editing this list.
PLUGIN_TESTS = ("languages/python/tests/test_plugins_*.py", "viewer/tests/test_plugin_*.py",
                "examples/plugins/*/tests/test_*.py")


def plugin_projects() -> List[Path]:
    """The plugins `lbd plugin check` runs on in the plugins suite: the demo and every example."""
    return [REPO / "tests" / "plugins" / "lbd-demo"] + sorted(
        p for p in (REPO / "examples" / "plugins").glob("*") if (p / "pyproject.toml").is_file())


def plugin_checks(languages: bool = True):
    """`lbd plugin check` on each plugin of plugin_projects(), two side by side; with every
    language's reader only when `languages` (a full run: they start MATLAB, Julia …; --fast leaves
    them out)."""
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}             # its report as run() reads it
    more = [] if languages else ["--no-languages"]

    def check(folder: Path):
        return folder, run([sys.executable, "-m", "lbd.cli", "plugin", "check", str(folder), *more], REPO, env)

    with ThreadPoolExecutor(max_workers=2) as pool:
        done = list(pool.map(check, plugin_projects()))
    ok = all(r.returncode == 0 for _, r in done)
    out = "\n".join(f"lbd plugin check {folder.relative_to(REPO).as_posix()}:\n{r.stdout}{r.stderr}"
                    for folder, r in done)
    return ("passed" if ok else "FAILED", out)


def is_plugin_code(path: str) -> bool:
    """lbd.plugins and the viewer's plugin modules (plugin_*.py): their changes run the plugins suite."""
    return (path.startswith("languages/python/src/lbd/plugins/")
            or (path.startswith("viewer/src/lbd_viewer/") and path.rsplit("/", 1)[-1].startswith("plugin_")))


def changed_files(ref: str) -> List[str]:
    """Files changed since `ref`, committed or not, and files git doesn't know yet."""
    out = subprocess.run(["git", "diff", "--name-only", ref], cwd=REPO, capture_output=True, text=True, check=True)
    new = subprocess.run(["git", "ls-files", "--others", "--exclude-standard"], cwd=REPO,
                         capture_output=True, text=True, check=True)
    return sorted({p for p in (out.stdout + new.stdout).splitlines() if p.strip()})


def affected(paths: List[str], every: Set[str], languages: List[str]) -> Dict[str, Set[str]]:
    """Suite → the changed files that make it run."""
    why: Dict[str, Set[str]] = {}

    def add(suites, path):
        for s in suites:
            why.setdefault(s, set()).add(path)

    for p in paths:
        parts = p.split("/")
        if p.startswith("languages/python/src/lbd/plugins/"):
            # lbd.plugins: no file reader or writer, so not the cross-language or file-safety suites;
            # the viewer builds on it, and the docs show and run it
            add({"plugins", "python", "viewer", "e2e", "docs", "docs-check", "examples"}, p)
            continue
        if p.startswith("languages/python/tests/test_plugins_") or p == "languages/python/tests/plugins_helpers.py":
            add({"plugins", "python"}, p)
            continue
        if is_plugin_code(p) or p.startswith("viewer/tests/test_plugin_"):
            add({"plugins"}, p)
        if parts[0] == "languages" and len(parts) > 2 and parts[1] in languages:
            if parts[2] == "crosslang":
                add({"crosslang"}, p)
            else:
                # a language module: its tests, the files every language reads, its doc examples;
                # the viewer and the tools are built on the Python one
                add({parts[1], "crosslang", "examples", "safety"}, p)
                if parts[2] not in ("tests", "test"):
                    add({"docs-check"}, p)    # its manifest's [docs] pages, its public names, lbd.plot.style
                if parts[1] == "python":
                    add({"viewer", "e2e", "tools", "docs", "oracles"}, p)
            continue
        if p == "examples/make_examples.py":
            add(set(languages), p)            # every language's tests read the files it writes
        for prefix, suites in AFFECTS:
            if p == prefix or p.startswith(prefix):
                add(suites, p)
                break
        else:
            add(every, p)                     # not known: everything
    return {s: why[s] for s in why if s in every}


def make_example_files() -> None:
    """The language modules' tests read files written by Python from examples/data, which isn't
    kept in the repository: examples/make_examples.py writes it when it is missing."""
    sys.path.append(str(REPO / "examples"))
    from make_examples import ensure_examples

    ensure_examples(REPO / "examples" / "data")



def failed_test_ids(output: str) -> List[str]:
    """The ids of the tests pytest's summary names as failed (its `-rf` lines, `FAILED <id> - <why>`,
    or `FAILED <id>` alone), each whole: a parameter in `[...]` may hold spaces (`test_x[a b]`), so
    the id is what comes before pytest's separator " - ", not the first word; one in a parameter
    (`test_x[a - b]`) stays in it, as the id ends at its closing "]" (plan 35 §20, P-7)."""
    ids = []
    for ln in output.splitlines():
        if not ln.startswith("FAILED "):
            continue
        rest = ln[len("FAILED "):].rstrip()
        head = rest.split(" - ", 1)[0]
        if "[" in head and not head.endswith("]"):          # the separator was inside the parameter
            end = rest.find("] - ")
            head = rest[:end + 1] if end >= 0 else rest
        ids.append(head.strip())
    return ids


def main(argv=None) -> int:
    global SUITE_LIMIT
    # Child programs print any character (e.g. Julia's ✓); never crash on a narrow console encoding.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--fast", action="store_true", help="skip the cross-language matrix and the browser tests")
    ap.add_argument("--perf", action="store_true",
                    help="also run the seeded random browser runs, and the Explore benchmark changed drawing code or not")
    ap.add_argument("--changed", nargs="?", const="HEAD", metavar="REF",
                    help="only the suites the files changed since REF (default HEAD) can affect")
    ap.add_argument("--only", nargs="+", metavar="SUITE", help="only these suites (names: see the top of this file)")
    ap.add_argument("--jobs", type=int, default=4, help="suites run side by side (default 4; 1: one after the other)")
    ap.add_argument("--workers", default="auto",
                    help="processes for the browser tests (default auto: cores and memory allow; 1: one by one)")
    ap.add_argument("--shard", metavar="I/N", help="only part I of N of the browser tests (CI runs the parts side by side)")
    ap.add_argument("--record-durations", action="store_true",
                    help="write each browser-test file's time to viewer/tests/e2e/durations.json (for --shard)")
    ap.add_argument("--suite-limit", type=float, default=SUITE_LIMIT / 60, metavar="MIN",
                    help=f"stop a suite's command after MIN minutes and show its output so far (default {SUITE_LIMIT // 60})")
    args = ap.parse_args(argv)
    SUITE_LIMIT = max(1.0, args.suite_limit * 60)
    sys.path.insert(0, str(REPO / "viewer" / "tests" / "e2e"))
    import shards

    try:
        shard = shards.parse(args.shard)
    except ValueError as e:
        ap.error(str(e))
    e2e_workers, viewer_workers = workers_for(args.workers)

    suites = []   # (name, title, fn), in the order the summary shows them
    e2e_env = {**os.environ, "LBD_SHARD": f"{shard[0]}/{shard[1]}"} if shard else None

    langs = discover()
    language_ids = {lang.id for lang in langs}
    for lang in langs:
        test = lang.section("test")

        def lang_test(lang=lang, test=test):
            if not test.get("command"):
                return ("skipped", "no [test].command in language.toml")
            missing = lang.missing_tool("test")
            if missing:
                return ("skipped", f"{missing} not on PATH")
            # through run(): its time limit holds here too (a hung Julia test held a CI job 6 hours)
            r = run(lang.command(test["command"]), lang.dir, lang.env())
            return ("passed" if r.returncode == 0 else "FAILED", r.stdout + r.stderr)

        suites.append((lang.id, f"{lang.name} tests", lang_test))

    def pytest_suite(*where, workers=1, env=None, junit=None):
        def go():
            return parallel_pytest(list(where), workers, env, junit)
        return go

    def web_typecheck():
        if not shutil.which("npm"):
            return ("skipped", "npm not on PATH")
        if not (REPO / "viewer/web/node_modules").is_dir():
            return ("skipped", "run `npm ci` in viewer/web first")
        r = run(["npm", "run", "typecheck"], REPO / "viewer/web")
        if r.returncode != 0:
            return ("FAILED", r.stdout + r.stderr)
        # the page's own logic tests (plain Node: viewer/web/tests)
        t = run(["npm", "test"], REPO / "viewer/web")
        return ("passed" if t.returncode == 0 else "FAILED", r.stdout + r.stderr + t.stdout + t.stderr)

    def docs_build():
        import importlib.util

        if importlib.util.find_spec("mkdocs") is None:
            return ("skipped", "run `uv sync --all-packages --group docs` first")
        with tempfile.TemporaryDirectory() as site:
            # never with -q: mkdocs then doesn't count its warnings, and --strict passes a broken link
            r = run([sys.executable, "-m", "mkdocs", "build", "--strict", "-d", site], REPO)
        return ("passed" if r.returncode == 0 else "FAILED", r.stdout + r.stderr)

    def doc_examples():
        r = run([sys.executable, "scripts/check_doc_examples.py"], REPO)
        return ("passed" if r.returncode == 0 else "FAILED", r.stdout + r.stderr)

    def docs_check():
        import importlib.util

        if importlib.util.find_spec("mkdocs") is None:
            return ("skipped", "run `uv sync --all-packages --group docs` first")
        # a site of its own (not strict: the strict build is the docs suite), for its anchors and
        # the generated reference; the check itself takes seconds
        with tempfile.TemporaryDirectory() as site:
            b = run([sys.executable, "-m", "mkdocs", "build", "--no-strict", "-q", "-d", site], REPO)
            if b.returncode != 0:
                return ("FAILED", "mkdocs build failed, so the docs check couldn't run:\n" + b.stdout + b.stderr)
            r = run([sys.executable, "scripts/check_docs.py", "--site", site], REPO)
        return ("passed" if r.returncode == 0 else "FAILED", r.stdout + r.stderr)

    def plugins_suite():
        files = sorted({str(f.relative_to(REPO)) for pattern in PLUGIN_TESTS for f in REPO.glob(pattern)})
        if not files:
            return ("skipped", "no plugin tests found")
        status, out = parallel_pytest(files, 1)
        checked, said = plugin_checks(languages=not args.fast)
        return ("passed" if status == checked == "passed" else "FAILED", out + "\n" + said)

    def crosslang():
        r = run([sys.executable, "tests/crosslang/run_all.py"], REPO)
        return ("passed" if r.returncode == 0 else "FAILED", r.stdout + r.stderr)

    def viewer_e2e():
        missing = _e2e_missing()
        if missing:
            return ("skipped", missing)
        # short tracebacks: a failure's reason fits in the lines shown below the summary; the
        # seeded random runs (marked slow) are a suite of their own
        return parallel_pytest(["--tb=short", "viewer/tests/e2e"], e2e_workers, e2e_env,
                               E2E_JUNIT if args.record_durations else None, marks="not slow")

    def random_runs():
        missing = _e2e_missing()
        if missing:
            return ("skipped", missing)
        # one page per file: as many processes as the computer holds, at most one per page
        return parallel_pytest(["--tb=short", "viewer/tests/e2e"], min(e2e_workers, 5), marks="slow")

    suites += [
        ("viewer", "Viewer tests", pytest_suite("viewer/tests", "--ignore=viewer/tests/e2e", workers=viewer_workers)),
        ("oracles", "Check-2 oracles (fast)", pytest_suite("tests/oracles", workers=viewer_workers)),
        ("tools", "Script and packaging tests", pytest_suite("tests/scripts", "tests/packaging")),
        ("web", "Web UI type check and tests", web_typecheck),
        ("plugins", "Plugins (lbd.plugins, the plugin host, the test plugins)", plugins_suite),
        ("docs", "Docs build (strict)", docs_build),
        ("examples", "Doc examples", doc_examples),
        ("docs-check", "Docs check (check_docs.py)", docs_check),
    ]
    if not args.fast:
        suites += [("crosslang", "Cross-language matrix", crosslang),
                   ("safety", "File safety: kills, races, full disk (every language)",
                    pytest_suite("tests/file_safety")),
                   ("e2e", "Viewer in a browser (e2e)", viewer_e2e)]
        # minutes of browsers: before a release (--perf), when asked, or when their own files changed
        if args.perf or args.only or args.changed:
            suites.append(("random", "Seeded random browser runs", random_runs))

    names = {name for name, _, _ in suites}
    chosen: Optional[Set[str]] = None
    if args.only:
        unknown = sorted(set(args.only) - names - {"benchmark"})
        if unknown:
            ap.error(f"unknown suite(s) {unknown}; the suites: {sorted(names | {'benchmark'})}")
        chosen = set(args.only)
    elif args.changed:
        paths = changed_files(args.changed)
        why = affected(paths, names, [n for n, _, _ in suites if n not in
                                      ("viewer", "oracles", "tools", "web", "plugins", "docs", "examples", "docs-check", "crosslang",
                                       "safety", "e2e", "random")])
        chosen = set(why)
        print(f"{len(paths)} file(s) changed since {args.changed}; running: "
              + (", ".join(f"{n} ({sorted(why[n])[0]}{' …' if len(why[n]) > 1 else ''})" for n in sorted(why))
                 or "nothing"), flush=True)
    run_now = [(n, t, fn) for n, t, fn in suites if chosen is None or n in chosen]
    if any(n in language_ids for n, _, _ in run_now):
        make_example_files()                  # once, before the suites run side by side

    results: Dict[str, tuple] = {}   # title → (status, seconds, output)

    def timed(fn):
        t0 = time.time()
        r = fn()
        status, out = r if r is not None else ("skipped", "")
        return status, time.time() - t0, out

    # the longest suites first, so the whole run takes about as long as the longest one
    longest = ["e2e", "random", "viewer", "julia", "crosslang"]
    longest_first = sorted(run_now, key=lambda s: longest.index(s[0]) if s[0] in longest else 9)
    if args.jobs <= 1:
        for _, title, fn in run_now:
            print(f"... {title}", flush=True)
            results[title] = timed(fn)
    else:
        print(f"... {len(run_now)} suite(s), {min(args.jobs, len(run_now)) or 1} at a time", flush=True)
        with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
            futures = {pool.submit(timed, fn): title for _, title, fn in longest_first}
            for f in as_completed(futures):
                title = futures[f]
                results[title] = f.result()
                print(f"    {title}: {results[title][0]} ({results[title][1]:.0f}s)", flush=True)

    # timing-sensitive suites: their failed tests run again alone after the others, by name
    rerun = {"Viewer tests": ["viewer/tests", "--ignore=viewer/tests/e2e"],
             "Viewer in a browser (e2e)": ["--tb=short", "viewer/tests/e2e"],
             "Seeded random browser runs": ["--tb=short", "viewer/tests/e2e"]}
    notes: Dict[str, str] = {}
    if args.jobs > 1 or e2e_workers > 1 or viewer_workers > 1:
        for title, where in rerun.items():
            if title not in results or results[title][0] != "FAILED":
                continue
            failed_tests = failed_test_ids(results[title][2])
            if not failed_tests:
                continue
            print(f"... {title}: {len(failed_tests)} failed side by side; running them again alone", flush=True)
            t0 = time.time()
            # the failed tests by name, without the shard (worked out again from those files only, it
            # would deselect them). Not --lf: with no cached failures (a cache turned off, a worker
            # that crashed) it runs the whole suite again, half an hour for the browser tests.
            flags = [x for x in where if x.startswith("-") and not x.startswith("--ignore")]
            r = run([sys.executable, "-m", "pytest", "-q", *flags, *dict.fromkeys(failed_tests)], REPO)
            secs = results[title][1] + time.time() - t0
            if r.returncode == 0:
                results[title] = ("passed", secs, results[title][2])
                notes[title] = f"{', '.join(t.split('::')[-1] for t in failed_tests)} failed side by side, passed alone"
            else:
                results[title] = ("FAILED", secs, r.stdout + r.stderr)

    if args.record_durations and E2E_JUNIT.is_file():
        print(f"    wrote {record_durations(E2E_JUNIT)}", flush=True)

    def benchmark():
        import benchmark_explore

        if os.environ.get("GITHUB_ACTIONS") == "true":
            return ("skipped", "not on GitHub: its shared machines vary too much")
        why = "asked for (--perf)" if args.perf else benchmark_explore.why_run()
        if why is None:
            return ("not needed", "drawing code unchanged since the last run here; --perf runs it anyway")
        print(f"    ({why})", flush=True)
        r = run([sys.executable, "scripts/benchmark_explore.py"], REPO)
        print(r.stdout, flush=True)                 # its table, passed or not
        return ("passed" if r.returncode == 0 else "FAILED", r.stdout + r.stderr)

    wants_bench = chosen is None or "benchmark" in chosen or args.changed is not None
    if (args.perf or (not args.fast and wants_bench)):
        print("... Explore benchmark (alone)", flush=True)
        results["Explore benchmark"] = timed(benchmark)

    order = [t for _, t, _ in run_now] + (["Explore benchmark"] if "Explore benchmark" in results else [])
    print()
    if not order:
        print("nothing to run")
        return 0
    width = max(len(t) for t in order)
    for title in order:
        status, secs, out = results[title]
        note = f"  ({out})" if status in ("skipped", "not needed") and out else ""
        note = f"  ({notes[title]})" if title in notes else note
        print(f"  {title:{width}s}  {status:10s} {secs:6.1f}s{note}")
    failed = [(t, results[t][2]) for t in order if results[t][0] == "FAILED"]
    skipped = [t for t in order if results[t][0] == "skipped"]
    for suite, out in failed:
        lines = out.strip().splitlines()
        tail = "\n".join(lines[-40:])
        print(f"\n===== {suite} output (last 40 lines) =====")
        print(tail)
        if os.environ.get("LBD_TEST_OUTPUT"):
            # the whole output, in the folder the workflow keeps as a file to download (its log
            # shows only the end)
            kept = Path(os.environ["LBD_TEST_OUTPUT"]) / ("".join(c if c.isalnum() else "-" for c in suite).strip("-") + ".txt")
            kept.parent.mkdir(parents=True, exist_ok=True)
            kept.write_text(out, encoding="utf-8")
        if os.environ.get("GITHUB_ACTIONS") == "true":
            # A GitHub annotation: shown on the run's page and readable without signing in. It
            # starts with pytest's list of failed tests (the end of the output may be a long page
            # snapshot that hides which test failed).
            which = [ln for ln in lines if ln.startswith(("FAILED ", "ERROR "))][:20]
            summary = "\n".join(which + (["..."] if which else []) + lines[-25:])
            print(f"::error title={_escape(suite, title=True)} failed::{_escape(summary)}")
    if failed:
        print(f"\n{len(failed)} SUITE(S) FAILED")
    elif skipped:
        print(f"\nPASSED, but {len(skipped)} suite(s) skipped: {', '.join(skipped)}")
    elif chosen is not None:
        print(f"\nPASSED ({len(order)} of {len(suites) + 1} suites; the others weren't affected)")
    else:
        print("\nALL PASSED")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
