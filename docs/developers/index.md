---
# Help search (plan 25, decision d): developer pages rank below the user pages for a user's words.
search:
  boost: 0.3
---
# Architecture and setup

This page is for working on LBD itself: the format, the language modules, the viewer and the
installers. To use LBD, start at [About these docs](../getting-started/about-these-docs.md)
instead.

## Quick start for developers

From a fresh clone to a test viewer full of mock data, in three steps:

1. Set up and build (once, and `npm run build` again after changing the web UI). Details
   are in [Setting up](#setting-up).
   ```bash
   uv sync --all-packages
   cd viewer/web && npm ci && npm run build && cd ../..
   ```
2. Make mock data: a Library of about 300 files with every kind of label, files for
   Explore's panels, the examples. See [Mock data](mock-data.md).
   ```bash
   uv run python scripts/make_mock_data.py ~/lbd-mock
   ```
3. Open a test viewer on it, with settings of its own (your real settings and presets are
   never touched):
   ```bash
   uv run python scripts/dev_viewer.py ~/lbd-mock
   ```
   It serves http://127.0.0.1:8765/?token=dev until Ctrl+C.
   - Without a folder, `dev_viewer.py` makes new mock data in a scratch folder itself.
   - `--build` first builds the web UI and the docs (`mkdocs build --strict` into `site/`, which
     Help shows when the viewer runs from source); a failed build stops it. Without `--build`, a
     line says when Help is older than `docs/`.
   - The scratch folder (settings, mock data) is deleted when the viewer stops, and old ones left
     by stopped runs at the next start. Never one whose `dev_viewer.py` still runs, a
     `--keep-settings` folder or a folder you named.
   - `--live` adds a measurement being written.
   - For live UI editing, also run `cd viewer/web && npm run dev` (http://localhost:5173, which
     forwards to it). See [Working on the viewer](#working-on-the-viewer).

Then test with `uv run python scripts/test_all.py` ([Testing](testing.md)), and release as
[Releases](releases.md) says (you set the version and push a tag; GitHub builds and checks
everything, and you publish).

## Repository layout

```
pyproject.toml, uv.lock     uv workspace: one lock and one dev environment for all Python parts
spec/LBD-v1.md              the file format specification (the contract between all parts)
languages/                  one folder per language module, same shape, plus a language.toml manifest
  README.md                   short pointer to the "Adding a language" guide
  _template/                  starting point for a new language
  python/                     package `lbd`: src/lbd/io.py (files), tests/, crosslang/, example.py
    src/lbd/plot/               lbd.plot (extra [plot]): styles and the plotting engine, used by the viewer too
      style.py                    Style (version 4): rcparams, kwargs (CALLS), lbd, quantities; to_rcparams, font check, .lbd.json, the catalogue
      rcparams.py                 every rcParam classified (allowed, refused, set by LBD), bounds, prop_cycle reader, .mplstyle, help
      view.py, view_paths.json    the saved view (version 2): groups, checks, one home (CALL_HOMES), the leave-out paths
      ticks.py                    LBD's ticks and the unit prefix in tick labels (PrefixFormatter, LogLabels)
      presets.py                  preset store shared by viewer and Python (<config dir>/styles)
      render.py                   views -> matplotlib figures, in LBD's order: curve, heatmap (other types: a file each, kinds.py)
      units.py                    unit prefixes and axis labels
      api.py                      public functions: use, activate, subplots, apply, si, axis_label, save, plot, quick
  matlab/                     package `+lbd`: +lbd/ (private/ = HDF5 helpers), tests/, crosslang/, build_mltbx.m
  julia/                      package `LBD`: Project.toml, src/LBD.jl, test/, crosslang/
viewer/                     LBD Viewer
  pyproject.toml              package `lbd-viewer` (depends on `lbd`), command `lbd-view`
  src/lbd_viewer/
    cli.py                      `lbd-view`: start or reuse a server, open the browser
    server.py                   FastAPI app: HTTP API, security checks, static web UI, /docs/ (Help)
    config.py                   viewer settings (folders, default preset); styles via lbd.plot
    scan.py                     folder listing and search (.lbd, .lbd.json, images)
    images.py                   image metadata and display (view only)
    sdk.py                      Language modules page, built from the language.toml manifests
    static/                     built web UI (generated; not in git)
  tests/test_viewer.py        pytest
  web/                        React + TypeScript UI, built with Vite into src/lbd_viewer/static
    src/App.tsx                 shell: pages, tabs, heartbeat
    src/FolderPanel.tsx         folder tree, add/remove, search
    src/FileView.tsx            file details, plot controls, figure, export, save view
    src/StylesPage.tsx          preset editor (StyleForm.tsx: the form made from /api/style-catalogue)
    src/SdkPage.tsx             Language modules page (one tab per language)
    src/api.ts                  typed client for the HTTP API
    src/help.tsx                Help links into /docs/
tests/crosslang/            fixture definition + run_all.py (N x N matrix over the discovered languages)
examples/                   make_examples.py: sample .lbd files, written into examples/data (not in git)
  python/, matlab/, julia/  the docs' Examples, one file per language (scripts/make_gallery.py)
  styles/                   the Style gallery's style files (.lbd.json)
docs/examples/              generated Examples pages, figures (img/) and printed output (output/)
packaging/                  PyInstaller spec, frozen entry point, SDK staging, icons, installers
scripts/                    languages.py (manifest discovery), test_all.py, check_versions.py,
                            build_windows.ps1, build_linux.sh, check_doc_examples.py (+ doc_examples/),
                            mkdocs_hooks.py (version in the title, generated style tables),
                            make_gallery.py (the Examples section)
mkdocs.yml                  documentation site configuration (MkDocs + Material)
docs/                       documentation pages; reference/python/ is generated from docstrings
site/                       built documentation (generated; not in git)
CHANGELOG.md                release notes, also shown in the documentation
```

## Architecture

```
  program in any language ──writes──►  file.lbd  (HDF5, spec/LBD-v1.md)
                                          ▲
  browser tab (viewer/web) ──HTTP + token──►  lbd-view server (viewer/src/lbd_viewer)
        ▲                                  │  scan.py         lists folders
        │ SVG / downloads                  │  lbd             reads files; set_plot writes /plot
        └──────────────────────────────────┤  lbd.plot        resolves the style (presets) and
                                           │                  draws with matplotlib
  Python script ──── lbd.plot ─────────────┘  (the same style and drawing code)
```

| Part | How it works |
|---|---|
| The format spec | The only contract between the language modules. The cross-language tests check that every module agrees with it and with every other module. |
| Language manifests | `languages/<id>/language.toml` is how the rest of the repository knows about a language. `scripts/languages.py` discovers and validates them for the test runners, the version check and the SDK packaging. The viewer reads the same files, from `languages/` or from the installed `sdk/` folder, to build its Language modules page. |
| The viewer | A client of `lbd` and `lbd.plot` like any other program. It never draws in the browser: matplotlib renders every figure on the server, so the screen image and the exported PDF come from the same code with the same style. The browser only shows the resulting SVG. |
| Windows | `lbd-view` shows its pages one of three ways (`opening.py`, plan 40): LBD's own window (the system's web engine through pywebview: WebView2, WebKit, WebKitGTK), a Chrome or Edge `--app` window, or a browser tab; the setting is per computer, and a way this computer can't use steps down to the next with a note. Own windows need the program's main thread, so `window_host.py` runs their loop there and the server in a thread; one hidden window keeps the loop alive, so a second `lbd-view` (`POST /api/show`) opens or brings forward a window in the same program. Every window is a page like a browser tab (heartbeats, `pages.py`'s rules). Tests and `--dev` use browser tabs; `test_own_window_e2e.py` drives a real window (Playwright over WebView2's debugging port, `LBD_WINDOW_DEBUG_PORT`). |
| Drawing | Lives in `lbd.plot`, not in the viewer, so a Python script and the viewer draw with literally the same code and give pixel-identical results (tested). |
| Styles | `lbd.plot.style.Style` (style version 4): matplotlib's own settings by name (`rcparams`, checked by `lbd/plot/rcparams.py`), the arguments of LBD's calls (`kwargs`), LBD's own choices (`lbd`, pydantic models) and `quantities`. The forms are made from the catalogue (`/api/style-catalogue`: every rcParam with matplotlib's help, the calls' arguments, LBD's schema). `Style.to_rcparams()` gives the rcParams LBD draws with (matplotlib's own defaults, LBD's fixed settings, the style's over them); the renderer, `lbd.plot.use()` and the `.mplstyle` export all use it. A new rcParam or call argument needs no UI code. The view (`lbd.plot.view`, `"lbd_view": 2`) holds LBD's data choices and matplotlib's groups (`axes`, `right_axes`, `mappable`, `kwargs`, `lines`, `calls`, `lbd`), one home for each setting (`CALL_HOMES`); `view_paths.json` (shared with the Figure page's `figureState.ts`) holds the leave-out rule's paths. Numbers are the file's numbers; `ticks.py` writes the unit prefix in the tick labels (`PrefixFormatter`, `LogLabels`) and chooses LBD's ticks. |

## Setting up

Keep virtual environments, `node_modules` and build output out of a synced folder (Synology
Drive, OneDrive, Dropbox). They are large, change often, and sync clients lock files during
builds. Set `UV_PROJECT_ENVIRONMENT` to a path outside the repository:

```bash
export UV_PROJECT_ENVIRONMENT=~/.venvs/lbd-dev   # PowerShell: $env:UV_PROJECT_ENVIRONMENT = "$HOME\.venvs\lbd-dev"
uv sync --all-packages                           # Python 3.12 (.python-version): lbd, lbd-viewer, dev tools
cd viewer/web
npm ci
npm run build                                    # builds the UI into viewer/src/lbd_viewer/static
```

A fresh clone has no built UI; until you run `npm run build`, `lbd-view` shows a short notice
instead of the app. The same goes for **Help**: build the documentation once (below). Exclude `viewer/web/node_modules` from your sync client.

Each language's own tools need no extra setup. The Julia tests instantiate their environment
themselves, and the MATLAB tests add their folder to the path. Check that every language is
discovered with `uv run python scripts/languages.py`.

Tools: [uv](https://docs.astral.sh/uv/), Node.js 20+, and the language tools you work on:
Julia 1.9+, and MATLAB R2021b+ (R2023a+ to build the `.mltbx`). Building the Windows
installer also needs Inno Setup 6.

## Working on the documentation

The documentation is a [MkDocs](https://www.mkdocs.org/) site with the Material theme;
`mkdocs.yml` is at the repository root and the pages are in `docs/`.

```bash
uv sync --all-packages --group docs
uv run mkdocs serve              # live preview at http://127.0.0.1:8000
uv run mkdocs build --strict     # into site/; lbd-view --dev serves it at /docs/
```

How the pages are written:

| Rule | What it means |
|---|---|
| Bold only for names the UI shows | **Save view**, **Open in Figure**: exactly as the UI spells them (check in `viewer/web/src/*.tsx`), so a reader can tell a button from emphasis. Emphasis goes into *italics*; a lead-in becomes a heading, a table row or a definition list, never a bold first phrase. |
| One place per fact | Each fact is written once; other pages link it. `spec/LBD-v1.md`, `CHANGELOG.md` and the cross-language fixture are included into pages with snippets (`--8<--`), so edit the source file. |
| General examples | Examples on the guide and viewer pages use general words (a sweep, a voltage, a time), not one field's cases. |
| Language-neutral | Outside a language's own tab or page, write "from any programming language", not a list of today's languages: a new language needs no other page changed. |
| First line and next step | Each page's first line says what it is for; a page on a path ends with where to go next. |
| Old addresses keep working | A page or section that moves gets an entry in `scripts/redirects/*.yml` (format in its `README.md`); the viewer's **?** buttons open fixed addresses listed there. |

`scripts/check_docs.py` (the `docs-check` suite, see [The docs check](testing.md#the-docs-check))
checks the rules it can: coverage of the code both ways, the Help targets, the bold names.

How the pages are made:

- The Python API reference (`docs/reference/python/`) is generated from the docstrings by
  mkdocstrings. Write docstrings in NumPy style; `[lbd.load][]` links to a documented object.
- The style settings tables come from the code (`scripts/mkdocs_hooks.py`): a line
  `{{ style_table("LegendChoices") }}` in a page becomes the table of that model's fields, with
  type, default, limits and the field's `description`; `{{ rcparams_table() }}` every rcParam
  from the catalogue (help, matplotlib's default, LBD's built-in value, or why a style can't set
  it); `{{ calls_table() }}` the calls of `kwargs`; `{{ set_by_lbd_table() }}` what each plot
  type sets itself (`Kind.set_by_lbd`).
- The site must work offline: no CDN scripts or web fonts. The search shim the offline plugin
  needs is vendored in `docs/assets/vendor/`.
- `uv run python scripts/test_all.py` builds the site in strict mode and runs every code
  example; see [Testing](testing.md#documentation-examples).
- The public site, [patrick-csliu.github.io/lbd](https://patrick-csliu.github.io/lbd/), shows the
  latest release. The **Docs** workflow (`.github/workflows/docs.yml`) builds it from the
  release's tag (with `LBD_DOCS_PUBLISH=1`, which lets the header's GitHub link show the repository's
  numbers; in the Help inside the viewer it is a plain link, so only a click goes online) and publishes it to GitHub Pages whenever a release is published; changes on
  `main` reach it with the next release. **Actions** → **Docs** → **Run workflow** publishes it
  again (the latest release, or a tag you enter). One-time setup: **Settings** → **Pages** →
  **Source**: **GitHub Actions**.

## Working on the viewer

1. Start the backend in development mode: port 8765, session code `dev`, never stops by itself.
   It serves the last built UI at http://127.0.0.1:8765/?token=dev. The example files aren't kept
   in the repository: `make_examples.py` writes them into `examples/data` first (once).
   ```bash
   uv run python examples/make_examples.py
   uv run lbd-view --dev examples/data
   ```
2. For live UI editing, also run the Vite dev server. It forwards `/api` and `/docs` to the
   backend.
   ```bash
   cd viewer/web && npm run dev     # http://localhost:5173
   ```

Point the viewer at a scratch settings folder with `LBD_CONFIG_DIR=<dir>`, so your real presets
aren't touched, and `LBD_RUNTIME_DIR=<dir>` keeps its "running viewer" record (`server.json`)
apart from an installed viewer's. `python -m lbd_viewer` is the same as `lbd-view`.
