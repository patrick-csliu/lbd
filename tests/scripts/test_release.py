"""Release scripts: bump_version, release_notes, smoke_test_app and build_wheels."""

import shutil
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]

# Everything bump_version.py reads or writes, copied so the tests never touch the repository.
FILES = ["CHANGELOG.md", "uv.lock", "viewer/pyproject.toml", "viewer/src/lbd_viewer/__init__.py",
         "viewer/web/package.json", "viewer/web/package-lock.json", "spec/LBD-v1.md"]


# The copy's version, whatever the repository's is right now (a release or X.Y.Z-dev).
CURRENT = "1.1.0"
HIGHER = "1.2.0"


@pytest.fixture()
def repo(tmp_path, bump):
    """A copy of the files that carry the version, all set to CURRENT (the CHANGELOG's top section
    is unreleased)."""
    for rel in FILES:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO / rel, tmp_path / rel)
    shutil.copytree(REPO / "languages", tmp_path / "languages",
                    ignore=shutil.ignore_patterns("__pycache__", "tests", "test", "crosslang"))
    for where, path, pattern in bump.version_locations(tmp_path):
        bump.write(path, bump.set_version(bump.read(path), pattern, CURRENT, where))
    # A CHANGELOG of its own, so the tests don't depend on what the real one says right now.
    (tmp_path / "CHANGELOG.md").write_text(
        "# Changelog\n\n## Unreleased\n\n- a change\n\n## 0.9.0 (2026-01-01)\n\n- older\n", encoding="utf-8")
    return tmp_path


@pytest.fixture(scope="module")
def bump(load_module):
    return load_module("scripts/bump_version.py")


@pytest.fixture(scope="module")
def notes(load_module):
    return load_module("scripts/release_notes.py")


@pytest.fixture(scope="module")
def versions(load_module):
    return load_module("scripts/check_versions.py")


@pytest.fixture()
def current():
    return CURRENT


@pytest.fixture()
def higher():
    return HIGHER


# ---- check_versions.py --------------------------------------------------------------------------


@pytest.mark.parametrize("text, form, expected", [
    ("1.2.0", "python", (1, 2, 0, False)),
    ("1.2.0.dev0", "python", (1, 2, 0, True)),
    ("1.2.0-dev.0", "npm", (1, 2, 0, True)),
    ("1.2.0-dev", "text", (1, 2, 0, True)),
    ("1.2.0-dev", "python", None),        # each file must use its own spelling
    ("1.2.0.dev0", "text", None),
    ("1.2.0rc1", "python", None),
    ("1.2", "text", None),
])
def test_parse_version_forms(versions, text, form, expected):
    v = versions.parse_version(text, form)
    assert (tuple(v) if v else None) == expected


def test_version_spellings_and_order(versions):
    dev = versions.Version(1, 2, 0, True)
    assert [dev.spell(f) for f in ("python", "npm", "text", "number")] == ["1.2.0.dev0", "1.2.0-dev.0", "1.2.0-dev", "1.2.0"]
    assert str(dev) == "1.2.0-dev"
    assert versions.Version(1, 1, 0).order() < dev.order() < versions.Version(1, 2, 0).order()


def test_check_versions_names_a_file_with_the_wrong_spelling(versions, bump, repo):
    init = repo / "viewer" / "src" / "lbd_viewer" / "__init__.py"
    init.write_text(init.read_text(encoding="utf-8").replace(f'"{CURRENT}"', f'"{CURRENT}-dev"'), encoding="utf-8")
    with pytest.raises(versions.VersionError, match=r"lbd_viewer/__init__.py  \(not a version as python files write it\)"):
        bump.the_version(repo)


# ---- bump_version.py ----------------------------------------------------------------------------


def test_bump_sets_every_version_and_dates_the_changelog(bump, versions, repo, capsys, higher):
    real_lock = (REPO / "uv.lock").read_text(encoding="utf-8")
    assert bump.main([higher], repo=repo, today="2026-11-03") == 0
    release, _ = versions.collect(repo)
    assert set(release.values()) == {higher} and len(release) >= 12   # every place, lock files too
    changelog = (repo / "CHANGELOG.md").read_text(encoding="utf-8")
    assert f"## {higher} (2026-11-03)\n\n- a change" in changelog and "## Unreleased" not in changelog
    assert "git tag -a v" + higher in capsys.readouterr().out
    assert (REPO / "uv.lock").read_text(encoding="utf-8") == real_lock   # the repository is untouched


def test_bump_to_the_same_version_releases_it(bump, repo, current):
    assert bump.main([current], repo=repo, today="2026-11-03") == 0
    assert f"## {current} (2026-11-03)" in (repo / "CHANGELOG.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("version, message", [
    ("0.2", "X.Y.Z"),
    ("0.2.0rc1", "X.Y.Z"),
    ("v0.2.0", "X.Y.Z"),
    ("0.0.1", "lower than the current version"),
])
def test_bump_refuses_bad_versions_and_writes_nothing(bump, repo, capsys, version, message):
    before = {p: p.read_bytes() for p in repo.rglob("*") if p.is_file()}
    assert bump.main([version], repo=repo) == 1
    assert message in capsys.readouterr().err
    assert before == {p: p.read_bytes() for p in repo.rglob("*") if p.is_file()}


def test_bump_needs_changelog_notes(bump, repo, capsys, higher):
    changelog = repo / "CHANGELOG.md"
    head = changelog.read_text(encoding="utf-8").split("\n## ")[0]
    changelog.write_text(head + "\n## Unreleased\n\n## 0.0.1 (2020-01-01)\n\nold\n", encoding="utf-8")
    assert bump.main([higher], repo=repo) == 1
    assert "empty" in capsys.readouterr().err
    changelog.write_text(head + "\n## 0.0.1 (2020-01-01)\n\nold\n", encoding="utf-8")
    assert bump.main([higher], repo=repo) == 1
    assert "no \"## Unreleased\"" in capsys.readouterr().err


def test_bump_keeps_windows_line_endings(bump, repo, higher):
    path = repo / "viewer" / "pyproject.toml"
    path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    assert bump.main([higher], repo=repo) == 0
    data = path.read_bytes()
    assert data.count(b"\r\n") == data.count(b"\n")


def test_bump_dry_run_writes_nothing(bump, repo, capsys, higher):
    before = {p: p.read_bytes() for p in repo.rglob("*") if p.is_file()}
    assert bump.main([higher, "--dry-run"], repo=repo) == 0
    out = capsys.readouterr().out
    assert "uv.lock" in out and "CHANGELOG.md" in out and "Nothing written" in out
    assert before == {p: p.read_bytes() for p in repo.rglob("*") if p.is_file()}


def test_bump_refuses_when_files_disagree(bump, repo, capsys, current, higher):
    init = repo / "viewer" / "src" / "lbd_viewer" / "__init__.py"
    init.write_text(init.read_text(encoding="utf-8").replace(current, "9.9.9"), encoding="utf-8")
    assert bump.main([higher], repo=repo) == 1
    assert "don't agree" in capsys.readouterr().err


def test_bump_dev_writes_each_spelling_and_starts_the_changelog(bump, versions, repo, capsys, higher):
    assert bump.main([higher, "--dev"], repo=repo) == 0
    assert str(bump.the_version(repo)) == f"{higher}-dev"
    release, _ = versions.collect(repo)
    assert release["uv.lock (lbd)"] == f"{higher}.dev0"
    assert release["viewer/web/package.json"] == f"{higher}-dev.0"
    assert release["languages/julia/Project.toml"] == f"{higher}-dev"
    changelog = (repo / "CHANGELOG.md").read_text(encoding="utf-8")
    assert changelog.startswith("# Changelog\n\n## Unreleased\n\n- a change")   # kept: no version named before the release
    assert "can't be released" in capsys.readouterr().out


def test_the_coming_version_is_a_marker_until_the_release(bump, versions, repo, higher):
    """Plan 19 (19.1): between releases a text that must name the coming version says
    "{next version}"; the release writes the number in; a release version with a marker left is
    found by check_versions."""
    doc = repo / "docs" / "concepts.md"
    doc.parent.mkdir(parents=True)
    doc.write_text("Files written before LBD {next version} have no labels.\n", encoding="utf-8")
    exempt = repo / "docs" / "developers" / "releases.md"
    exempt.parent.mkdir(parents=True)
    exempt.write_text("Write {next version} where a text names the coming version.\n", encoding="utf-8")
    own = [m for m in versions.markers_left(repo) if not m.startswith("spec/")]   # (the copied spec may have its own)
    assert own == ["docs/concepts.md:1"]       # the guide that explains it is exempt
    assert bump.main([higher, "--dev"], repo=repo) == 0
    assert "{next version}" in doc.read_text(encoding="utf-8")         # a development version keeps it
    assert bump.main([higher], repo=repo, today="2026-11-20") == 0
    assert doc.read_text(encoding="utf-8") == f"Files written before LBD {higher} have no labels.\n"
    assert "{next version}" in exempt.read_text(encoding="utf-8")
    assert versions.markers_left(repo) == []


def test_bump_dev_then_release(bump, repo, capsys, higher):
    changelog = repo / "CHANGELOG.md"
    changelog.write_text("# Changelog\n\n## 0.9.0 (2026-01-01)\n\n- older\n", encoding="utf-8")
    assert bump.main([higher, "--dev"], repo=repo) == 0
    assert bump.main([higher, "--dev"], repo=repo) == 0        # again: the section is kept, not doubled
    text = changelog.read_text(encoding="utf-8")
    assert text.count("## Unreleased") == 1 and "(in development)" not in text
    changelog.write_text(text.replace("## Unreleased\n", "## Unreleased\n\n- a change\n"), encoding="utf-8")
    assert bump.main([higher], repo=repo, today="2026-11-03") == 0
    assert str(bump.the_version(repo)) == higher
    assert f"## {higher} (2026-11-03)\n\n- a change" in changelog.read_text(encoding="utf-8")
    # A released version can't go back to development.
    assert bump.main([higher, "--dev"], repo=repo) == 1
    assert "lower than the current version" in capsys.readouterr().err


def test_bump_refuses_a_dev_spelling_as_the_argument(bump, repo, capsys, higher):
    assert bump.main([f"{higher}-dev"], repo=repo) == 1
    assert "add --dev" in capsys.readouterr().err


# ---- release_notes.py ---------------------------------------------------------------------------

CHANGELOG = """# Changelog

## 0.3.0 (in development)

- next

## 0.2.0 (2026-11-03)

**Viewer**

- a thing ≥ 0.5 pt

## 0.1.0 (2026-10-01)

- first
"""


def test_release_notes_section(notes):
    assert notes.section(CHANGELOG, "0.2.0") == "**Viewer**\n\n- a thing ≥ 0.5 pt\n"
    assert notes.section(CHANGELOG, "0.1.0") == "- first\n"
    assert notes.section(CHANGELOG, "0.3.0", allow_unreleased=True) == "- next\n"


@pytest.mark.parametrize("version, message", [
    ("0.4.0", "no \"## 0.4.0"),
    ("0.3.0", "still in development"),
])
def test_release_notes_errors(notes, version, message):
    with pytest.raises(notes.NotesError, match=message):
        notes.section(CHANGELOG, version)


def test_release_notes_empty_section(notes):
    with pytest.raises(notes.NotesError, match="empty"):
        notes.section("## 0.2.0 (2026-11-03)\n\n## 0.1.0 (2026-10-01)\n- x\n", "0.2.0")


def test_release_notes_main_writes_utf8(notes, tmp_path, capfdbinary):
    (tmp_path / "CHANGELOG.md").write_text(CHANGELOG, encoding="utf-8")
    assert notes.main(["0.2.0"], repo=tmp_path) == 0
    assert "≥".encode("utf-8") in capfdbinary.readouterr().out
    assert notes.main(["0.9.9"], repo=tmp_path) == 1


def test_release_notes_of_a_dev_version(notes, tmp_path, capfdbinary):
    """A trial build of 0.3.0-dev shows the section in development; a release of it is refused."""
    (tmp_path / "CHANGELOG.md").write_text(CHANGELOG, encoding="utf-8")
    assert notes.main(["0.3.0-dev", "--allow-unreleased"], repo=tmp_path) == 0
    out = capfdbinary.readouterr()
    assert out.out == b"- next\n"
    assert notes.main(["0.3.0-dev"], repo=tmp_path) == 1
    assert b"development version; it can't be released" in capfdbinary.readouterr().err


def test_release_notes_too_long_for_github_use_whats_new(notes, tmp_path, capfdbinary):
    """A CHANGELOG section longer than a GitHub release holds: What's new's section, its links into
    the published docs, and a link to the whole CHANGELOG at the tag."""
    long = CHANGELOG.replace("- a thing ≥ 0.5 pt", "- a thing ≥ 0.5 pt\n" + "- more\n" * 30_000)
    (tmp_path / "CHANGELOG.md").write_text(long, encoding="utf-8")
    (tmp_path / "mkdocs.yml").write_text("site_url: https://example.org/lbd/\nrepo_url: https://github.com/o/lbd\n",
                                         encoding="utf-8")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "whats-new.md").write_text(
        "# What's new\n\n## 0.2.0 (2026-11-03)\n\n- see [settings](styles/rcparams.md#fonts), [start](index.md), "
        "[web](https://x.org/a.md)\n\n## 0.1.0 (2026-10-01)\n\n- first\n", encoding="utf-8")
    assert notes.main(["0.2.0"], repo=tmp_path) == 0
    out = capfdbinary.readouterr().out.decode("utf-8")
    assert "[settings](https://example.org/lbd/styles/rcparams/#fonts)" in out
    assert "[start](https://example.org/lbd/)" in out and "[web](https://x.org/a.md)" in out
    assert "[CHANGELOG.md](https://github.com/o/lbd/blob/v0.2.0/CHANGELOG.md)" in out
    assert "- more" not in out and len(out) < notes.GITHUB_LIMIT
    (tmp_path / "docs" / "whats-new.md").write_text("# What's new\n", encoding="utf-8")
    assert notes.main(["0.2.0"], repo=tmp_path) == 1            # no stand-in: said, not cut
    assert b"more than a GitHub release holds" in capfdbinary.readouterr().err


def test_release_notes_of_this_version_fit_on_github(notes):
    """The real notes of the version in this checkout fit in a GitHub release (3.0.0's didn't)."""
    import tomllib
    version = tomllib.loads((REPO / "languages/python/pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    version = version.split(".dev")[0].split("-dev")[0]
    changelog = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
    try:
        text = notes.section(changelog, version, allow_unreleased=True)
    except notes.NotesError:
        pytest.skip(f"no CHANGELOG section for {version} yet")
    assert len(notes.fitted(text, version, REPO, allow_unreleased=True)) <= notes.GITHUB_LIMIT


# ---- smoke_test_app.py --------------------------------------------------------------------------


def test_smoke_test_passes_on_the_source_viewer(load_module, example_files, capsys):
    smoke = load_module("scripts/smoke_test_app.py")
    assert smoke.run([sys.executable, "-m", "lbd_viewer"], example_files, release=False) == 0
    out = capsys.readouterr().out
    assert "ok    export PDF" in out and "SMOKE TEST PASSED" in out


def test_smoke_test_release_checks_catch_a_missing_sdk(load_module, example_files, capsys):
    """Run from source, the viewer has no bundled language modules: --release must fail on that."""
    smoke = load_module("scripts/smoke_test_app.py")
    assert smoke.run([sys.executable, "-m", "lbd_viewer"], example_files, release=True) == 1
    out = capsys.readouterr().out
    assert "FAIL  sdk" in out and "not bundled" in out and "SMOKE TEST FAILED" in out


def test_smoke_test_reports_a_viewer_that_does_not_start(load_module, example_files, capsys):
    smoke = load_module("scripts/smoke_test_app.py")
    assert smoke.run([sys.executable, "-c", "raise SystemExit(3)"], example_files, release=False) == 1
    assert "exited with code 3" in capsys.readouterr().out


def test_smoke_test_makes_the_example_files_when_missing(load_module, tmp_path, monkeypatch):
    """18.6: the example files aren't in the repository; without examples/data the smoke test
    writes them into its temporary folder (and uses examples/data when it has been made)."""
    smoke = load_module("scripts/smoke_test_app.py")
    monkeypatch.setattr(smoke, "DEFAULT_OUT", tmp_path / "not made")
    data = smoke.example_files(tmp_path / "scratch")
    assert data == tmp_path / "scratch" / "examples" and (data / "rabi.lbd").is_file()
    monkeypatch.setattr(smoke, "DEFAULT_OUT", data)
    assert smoke.example_files(tmp_path / "elsewhere") == data and not (tmp_path / "elsewhere").exists()


# ---- build_wheels.py ----------------------------------------------------------------------------


def test_build_wheels_always_removes_the_staged_folders(load_module, tmp_path, monkeypatch):
    bw = load_module("scripts/build_wheels.py")
    package = tmp_path / "lbd_viewer"
    monkeypatch.setattr(bw, "PACKAGE", package)
    monkeypatch.setattr(bw, "STAGED", [package / "docs", package / "sdk"])
    steps = []

    def run(cmd, cwd=None):
        steps.append(cmd[:2])
        (package / "docs").mkdir(parents=True, exist_ok=True)   # as if mkdocs had written it
        if "stage_sdk.py" in " ".join(cmd):
            raise SystemExit("stage_sdk failed")

    monkeypatch.setattr(bw, "run", run)
    with pytest.raises(SystemExit, match="stage_sdk failed"):
        bw.build(tmp_path / "out", [])
    assert not (package / "docs").exists() and not (package / "sdk").exists()
    assert ["npm", "ci"] in steps


def test_build_wheels_checks_the_viewer_wheel(load_module, tmp_path, monkeypatch, versions):
    import zipfile

    current = versions.release_version("python")     # wheel names: 1.2.0.dev0 for 1.2.0-dev
    bw = load_module("scripts/build_wheels.py")
    monkeypatch.setattr(bw, "STAGED", [])
    out = tmp_path / "out"

    def run(cmd, cwd=None):           # "build" wheels without the Help inside
        if cmd[:2] == ["uv", "build"]:
            name = "lbd" if cmd[3] == "lbd" else "lbd_viewer"
            with zipfile.ZipFile(out / f"{name}-{current}-py3-none-any.whl", "w") as z:
                z.writestr("lbd_viewer/static/index.html", "ui")

    monkeypatch.setattr(bw, "run", run)
    with pytest.raises(SystemExit, match="lacks.*docs/index.html"):
        bw.build(out, [])


# ---- macos_min_version.py -----------------------------------------------------------------------

OTOOL = """Load command 9
      cmd LC_BUILD_VERSION
  cmdsize 32
 platform 1
    minos 11.0
      sdk 14.2
Load command 10
      cmd LC_VERSION_MIN_MACOSX
  cmdsize 16
  version 10.13
      sdk 10.15
Load command 11
      cmd LC_BUILD_VERSION
 platform 1
    minos 13.3
"""


def test_macos_min_version_reads_both_load_commands(load_module):
    mm = load_module("scripts/macos_min_version.py")
    assert sorted(mm.parse_versions(OTOOL)) == [(10, 13), (11, 0), (13, 3)]
    assert mm.as_text(max(mm.parse_versions(OTOOL))) == "13.3"
    assert mm.parse_versions("not an object file") == []


# ---- the version as people see it (plan 33 item 4) ---------------------------------------------


def test_shown_version_names_a_development_builds_commit(versions):
    V = versions.Version
    assert versions.shown_version(V(1, 2, 0, False), "abc1234") == "1.2.0"           # a release: its number
    assert versions.shown_version(V(1, 2, 0, True), "abc1234") == "1.2.0-dev+abc1234"
    assert versions.shown_version(V(1, 2, 0, True), "abc1234.modified") == "1.2.0-dev+abc1234.modified"
    assert versions.shown_version(V(1, 2, 0, True), "") == "1.2.0-dev"                # outside git


def test_build_commit_marks_uncommitted_changes(versions, tmp_path, monkeypatch):
    import subprocess

    monkeypatch.delenv("LBD_BUILD_COMMIT", raising=False)

    def git(*args):
        return subprocess.run(["git", *args], cwd=tmp_path, capture_output=True, text=True, check=True).stdout.strip()

    git("init", "-q")
    (tmp_path / "a.txt").write_text("one\n", encoding="utf-8")
    git("add", "a.txt")
    git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "first")
    commit = git("rev-parse", "--short", "HEAD")
    assert versions.build_commit(tmp_path) == commit
    (tmp_path / "new.txt").write_text("not in git\n", encoding="utf-8")           # untracked: not a change
    assert versions.build_commit(tmp_path) == commit
    (tmp_path / "a.txt").write_text("two\n", encoding="utf-8")
    assert versions.build_commit(tmp_path) == commit + ".modified"
    monkeypatch.setenv("LBD_BUILD_COMMIT", "fed4321")                              # the Release workflow's
    assert versions.build_commit(tmp_path) == "fed4321"
    assert versions.build_commit(tmp_path / "missing") == "fed4321"
    monkeypatch.delenv("LBD_BUILD_COMMIT")
    assert versions.build_commit(tmp_path.parent / "not-a-repo-at-all") == ""


def test_stamped_commit_is_the_one_written_at_the_start(versions, tmp_path, monkeypatch):
    monkeypatch.setenv("LBD_BUILD_COMMIT", "fromgit")
    stamp = tmp_path / "viewer" / "src" / "lbd_viewer" / "_build.py"
    assert versions.stamped_commit(tmp_path) == "fromgit"                         # none written: git's
    stamp.parent.mkdir(parents=True)
    stamp.write_text('"""..."""\n\nCOMMIT = "abc1234"\n', encoding="utf-8")
    assert versions.stamped_commit(tmp_path) == "abc1234"


def test_a_release_dates_whats_new_and_names_its_tag_in_the_build_guide(bump, versions, repo, higher, current):
    whats_new = repo / "docs" / "whats-new.md"
    guide = repo / "docs" / "developers" / "build-yourself.md"
    guide.parent.mkdir(parents=True)
    whats_new.write_text("# What's new\n\n## {next version}\n\n- new\n\n## 0.9.0 (2026-01-01)\n\n- old\n", encoding="utf-8")
    guide.write_text(f"```bash\ngit clone --branch v{current} https://example.invalid/lbd.git\n```\n", encoding="utf-8")
    assert bump.main([higher, "--dev"], repo=repo) == 0
    assert "--branch v" + current in guide.read_text(encoding="utf-8")            # between releases: the last one
    assert bump.main([higher], repo=repo, today="2026-12-04") == 0
    assert f"## {higher} (2026-12-04)\n\n- new" in whats_new.read_text(encoding="utf-8")
    assert "## 0.9.0 (2026-01-01)" in whats_new.read_text(encoding="utf-8")
    assert versions.branch_named(repo) == higher
