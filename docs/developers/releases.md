---
# Help search (plan 25, decision d): developer pages rank below the user pages for a user's words;
# this one lower still, as its install words ("install", "uninstall") came first (re-test).
search:
  boost: 0.1
---
# Releases

For working on LBD itself: how a release is made, how versions are numbered, and how to build the
packages on your own computer.

| Who | Does |
|---|---|
| you | write the CHANGELOG and What's new, set the version, run the tests, and push a tag |
| GitHub | builds every installer and package, checks them, and makes a draft release |
| you | look at the draft and click **Publish release** |

Building on your own computer is only for trying a change to the packaging (see
[Building locally](#building-locally)).

## How to release

GitHub builds every release; you choose the version and click **Publish release**. Nothing becomes
public before that click.

| Step | Who | What |
|---|---|---|
| 1. Write the notes | you | Every change has a line in `CHANGELOG.md` under the top heading, `## Unreleased` (or `## <version> (in development)`). |
| 2. Write What's new | you | At the top of [What's new](../whats-new.md), a section for this version: at most 15 lines of what a user notices (new things they can do, changed behaviour, fixes they would have met), in the user pages' words and linking them; newest first. The full list stays the Changelog. |
| 3. Screenshots | you | If the viewer's look changed: `uv run python scripts/make_screenshots.py` (on Windows, with Chromium for Playwright), or one shot by name (`make_screenshots.py library`); run a shot that fails now and then on its own. Look at the images and commit them. `tests/scripts/test_screenshots.py` checks that every shot is used and every image exists. |
| 4. Set the version | you | `uv run python scripts/bump_version.py 0.2.0` (also from `0.2.0-dev`): writes the version into every place `check_versions.py` reads (the viewer, each language's `[[version]]` files, `uv.lock`, `package-lock.json`) and heads the CHANGELOG section `## 0.2.0 (<date>)`. Refuses a lower or malformed version and a missing or empty section. `--dry-run` shows the changes only. |
| 5. Test | you | `uv run python scripts/test_all.py --perf` (`--perf`: also the Explore benchmark, see [Performance](testing.md#performance)), and try it by hand on mock data: `uv run python scripts/dev_viewer.py --build` (builds the web UI and the docs, so Help is up to date; see [Quick start for developers](index.md#quick-start-for-developers)). |
| 6. Tag and push | you | `git commit -am "Release 0.2.0"`, `git tag -a v0.2.0 -m "LBD 0.2.0"`, `git push origin main v0.2.0`. Push the one tag by name: `--follow-tags` also pushes every older annotated tag only on your computer, and each starts a Release run of its own (a stray `v1.2.0` did once). |
| 7. Build and check | GitHub | The **Release** workflow (`.github/workflows/release.yml`) starts from the tag: it checks that the tag matches the files and that the CHANGELOG has the section, runs all tests, builds `LBD.mltbx` with MATLAB, then the Windows installer, the macOS app for Apple Silicon and Intel (`scripts/build_macos.sh`), the Linux package and the Python wheels (`scripts/build_wheels.py`). Each is checked with `scripts/smoke_test_app.py --release`: the Windows installer is installed silently, checked, and uninstalled (settings must stay); the macOS app is checked, its disk image opened, and a `.lbd` file opened the way Finder does (`open -a`) before the app is quit; the Linux package is unpacked and checked; on Windows and Linux, `scripts/upgrade_test.py` installs the latest published release, the new build over it (settings, labels and Library must survive, the old program files go) and then an older-numbered build of the same installer, which must be refused; the wheels are installed on macOS with `uv tool install`, exactly as the install guide says, and checked. |
| 8. Draft | GitHub | A *draft* release "LBD 0.2.0" with `LBD-Viewer-0.2.0-windows-x64-setup.exe`, `LBD-Viewer-0.2.0-macos-arm64.dmg` and `…-macos-x86_64.dmg`, `lbd-viewer-0.2.0-linux-x86_64.tar.gz`, `LBD.mltbx`, the two wheels `lbd-0.2.0-py3-none-any.whl` and `lbd_viewer-0.2.0-py3-none-any.whl` (the viewer with its Help and language modules, for macOS and anyone with Python), the install scripts `install.ps1`, `install.sh` and `install-macos.sh` (`packaging/`, see [The install scripts](#the-install-scripts)), and `SHA256SUMS` with the checksum of every file (the install scripts check against it); its text is the CHANGELOG section. Only people with write access see drafts. |
| 9. Check | you | GitHub → **Releases** → the draft: download the installer, try it, edit the text if needed. |
| 10. Publish | you | **Publish release**. Now it's public and marked *Latest*. |
| 11. Documentation | GitHub | Publishing starts the **Docs** workflow (`.github/workflows/docs.yml`): it builds the documentation of the release's tag and puts it on [patrick-csliu.github.io/lbd](https://patrick-csliu.github.io/lbd/). |

### When something fails

Nothing is published. The run is red under **Actions**; the failing test suite and its output
show as annotations on the run's page. Fix it, commit, and either move the tag
(`git tag -f v0.2.0`, `git push -f origin v0.2.0`) or release the next version. A new run
replaces the earlier *draft* of the same version; a *published* release is never replaced.

### Trying it without releasing

**Actions** → **Release** → **Run workflow** builds the version in the files (no tag needed; the
CHANGELOG section may still be "in development") and makes a draft titled "LBD <version> (trial
build)". Look at it, then delete the draft.

## Versions

A release is `X.Y.Z`. Between releases the files say `X.Y.Z-dev`, the version in development, so
a build from the repository is never mistaken for the release before or after it:

```bash
uv run python scripts/bump_version.py 1.2.0 --dev    # right after releasing 1.1.0
```

This writes `1.2.0-dev` everywhere and starts the CHANGELOG section `## Unreleased`. The number
after a release is a placeholder (the next minor version): the release itself sets the real one,
e.g. `3.0.0` when files of a new major format are written, so nothing names the next version early.
Each ecosystem spells it its own way, and `check_versions.py` checks that every file uses its own:

| Files | 1.2.0 in development |
|---|---|
| Python (`pyproject.toml`, `*.py`, `uv.lock`) | `1.2.0.dev0` |
| npm (`package.json`, `package-lock.json`) | `1.2.0-dev.0` |
| everything else (Julia, MATLAB, ...) | `1.2.0-dev` |

All of them sort before `1.2.0`. A development build shows `1.2.0-dev` with the commit it was
built from, e.g. `1.2.0-dev+abc1234`, and `1.2.0-dev+abc1234.modified` when it was built with
uncommitted changes, so two builds between releases are never mixed up; a release shows only
`1.2.0`. That one form (`scripts/check_versions.py --shown`) is in every place a person sees the
version: `lbd-view --version`, Settings → About, each line of the error log, the installer's file
name, Windows' installed apps (Settings → Apps), the macOS disk image and its volume, the Linux
package and its `VERSION` file, a trial build's draft title. The build scripts write the commit into
`viewer/src/lbd_viewer/_build.py` (`scripts/stamp_build.py`, not in git); a source checkout asks
git; the Release workflow gives every job the commit its first job read (`LBD_BUILD_COMMIT`).
Versions are always compared without the part after `+`. Files written by a development build say
`python lbd 1.2.0-dev`. Where only numbers are allowed (the MATLAB toolbox, the Windows file
version, the macOS bundle version), a development build is labelled `1.2.0`; the macOS app also
carries the full form in its `LBDVersion`.

After a release, run `bump_version.py X.Y.Z --dev` at once (the next version): until then every
build from a later commit says the release's number with no commit, as if it were the release.

### Naming the coming version

Between releases nothing says what the next number will be. A text
that must name it ("files written before LBD … have no labels") says `{next version}` instead (in
the docs, the spec, the viewer or a language module); `bump_version.py` writes the number in when it
releases, and `check_versions.py` refuses a release version that still has one.

A development version is never released: a pushed tag of one fails the Release workflow at its
first step. Trial builds (*Run workflow*) of it are fine and are titled "LBD 1.2.0-dev (trial
build)". There are no release candidates.

`scripts/smoke_test_app.py --exe <app>/lbd-view[.exe] [--release]` also checks a build on your own
computer: it starts the viewer with empty settings and the example data, then checks the version,
the folder listing, a plot, PDF and PNG export, a plugin added from a bundle and run in its own
process, and with `--release` the Help pages and that every language module is complete.
`LBD_BUILT_APP=<app>/lbd-view[.exe] uv run pytest tests/packaging` runs the plugin check as a test.

## Building locally

The same build steps as on GitHub, for trying a change to the packaging. For someone who wants
to build a release for themselves instead of using its installer, the short version is
[Build LBD yourself](build-yourself.md).

1. Check the versions: `uv run python scripts/check_versions.py` prints the version, or
   fails and lists the places that differ: the viewer (`viewer/pyproject.toml`,
   `viewer/src/lbd_viewer/__init__.py`, `viewer/web/package.json`), the lock files (`uv.lock`,
   `viewer/web/package-lock.json`), and the files under `[[version]]` in each language's
   `language.toml`.
2. Run `uv run python scripts/test_all.py`.
3. Windows, on Windows with Inno Setup 6:
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1
   ```
   This produces `%LOCALAPPDATA%\lbd-build\LBD-Viewer-<version>-windows-x64-setup.exe`. Options:
   - `-OutDir <dir>`;
   - `-Skip <id>,<id>`: don't run those languages' SDK build step; ship their `fallback_copy`
     files instead, e.g. `-Skip matlab` ships the `+lbd` sources instead of `LBD.mltbx`;
   - `-Prebuilt matlab=<dir>`: use the files in `<dir>` (e.g. an `LBD.mltbx` built elsewhere)
     instead of running that language's build step;
   - `-SkipInstaller`: the app folder only.
4. Linux, on Linux or WSL2 with uv and Node.js:
   ```bash
   sh scripts/build_linux.sh [OUTDIR]
   ```
   `LBD_PREBUILT="matlab=<dir>"` does what `-Prebuilt` does on Windows.
   This produces `~/.cache/lbd-build/lbd-viewer-<version>-linux-<arch>.tar.gz`.
5. macOS, on a Mac with uv and Node.js:
   ```bash
   sh scripts/build_macos.sh [OUTDIR]
   ```
   This produces `~/Library/Caches/lbd-build/LBD-Viewer-<version>-macos-<arch>.dmg` for the
   Mac's own processor (arm64 or x86_64). The app bundle (`packaging/lbd-view.spec`) declares the
   `.lbd` file type; `lbd_viewer/macapp.py` receives the files Finder opens. After adding Help
   and the language modules to `Contents/Resources`, the script signs the app again "ad-hoc"
   (Apple Silicon refuses unsigned apps) and checks with `scripts/macos_min_version.py` that no
   bundled library needs a newer macOS than the app declares (`MACOS_MIN` in the spec).

PyInstaller can't cross-compile, so each platform is built on itself.

The scripts run the same steps:
1. check versions;
2. `uv sync --all-packages --group docs` into a build environment inside the output folder;
3. build the web UI;
4. make the icons;
5. run PyInstaller (`packaging/lbd-view.spec`, entry `packaging/entry.py`). For plugins the app
   also holds `uv` (`_internal/uv/`, which installs the packages a plugin needs into the plugin's
   folder), lists made from what PyInstaller collected (`packaging/app_holds.py`): the app's
   packages and versions (`lbd_viewer/_pins.txt`: a plugin never replaces one), its top-level
   modules (`_modules.txt`: a plugin's packages may not bring one) and its packages' extras
   (`_extras.json`), the packages it holds only in part with their modules it holds
   (`_in_part.json`: a plugin listing one is refused when it is read), Python's whole standard library and all of numpy (a plugin's process is this
   program started again, so it can import only what the app holds);
6. stage the SDK (`packaging/stage_sdk.py`);
7. build the documentation (`mkdocs build --strict`) into `<app>/docs`, the viewer's Help;
8. package.

`stage_sdk.py` fills `<app>/sdk/<id>/` for every discovered language, following the `[sdk]`
section of its manifest:
- it runs `build`, e.g. the Python wheel or `LBD.mltbx`;
- or, with `--prebuilt <id>=<dir>`, copies the files in `<dir>` instead;
- or, when the build tool is missing or the language is skipped, copies `fallback_copy`;
- it copies `copy`, e.g. the Julia package sources;
- it always copies `language.toml`, `LICENSE`, the example file and `README.md`.

The spec and a README go into `<app>/sdk/` itself.

The Windows installer (`packaging/windows/LBDViewer.iss`):
- installs per user with no admin rights;
- registers `.lbd` under `HKCU\Software\Classes`;
- keeps a fixed `AppId` so upgrades replace older versions; *never change it*;
- doesn't ask "folder exists, install anyway?" (`DirExistsWarning=no`): the folder is its own;
- removes the whole install folder on uninstall, so no empty folder is left behind;
- asks when an uninstall starts (step `usUninstall`, before anything is removed) whether to
  keep the presets and settings (`%APPDATA%\lbd`) and the logs (`%LOCALAPPDATA%\lbd`);
  **Yes** (keep) is the default, **No** moves them to the Recycle Bin (never a permanent
  delete), and a silent uninstall keeps them;
- shows a note after installing if Arial, the default style's font, is missing.

The Linux package's own `install.sh` checks for Arial too and offers to install it with the system's core
fonts package (`--no-fonts` skips this); `uninstall.sh` asks about the settings like Windows.

The Linux scripts are in `packaging/linux/`: `install.sh`, `uninstall.sh`, the `.desktop` entry
and the MIME type definition. The MIME type is defined by the `*.lbd` file pattern, so `.lbd`
files are recognized even though they are HDF5 inside.

### Hidden imports

matplotlib picks its output backends by name at save time, so
`packaging/lbd-view.spec` lists `backend_svg`/`backend_pdf`/`backend_agg` as hidden imports.
Without them, the frozen app can't render.

## The install scripts

The one-line installers `install.ps1` (Windows), `install.sh` (Linux) and `install-macos.sh`
(in `packaging/`, attached to each release) download the latest release's package and
`SHA256SUMS`, check the package's checksum, and install it: the Windows setup program silently,
the Linux package's own `install.sh`, the macOS app copied to `/Applications`. The download is
deleted afterwards, also when something fails. Three environment variables are for their tests
(`tests/packaging/test_packaging.py`), not for users:

| Variable | Does |
|---|---|
| `LBD_RELEASE_BASE` | replaces the release's address: a URL, or a local folder holding `SHA256SUMS` and the package |
| `LBD_INSTALL_CHECK_ONLY` | `1`: stops after the checksum check, installing nothing |
| `LBD_APPLICATIONS` | `install-macos.sh` only: the folder to install into instead of `/Applications` |
