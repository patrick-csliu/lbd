---
# Help search (plan 25, decision d): developer pages rank below the user pages for a user's words.
search:
  boost: 0.3
---
# Adding a language

Each folder here is one language module for reading and writing `.lbd` files:

| Folder | Module | Users install |
|---|---|---|
| `languages/python/` | `lbd` package | a wheel, `pip install` |
| `languages/matlab/` | `+lbd` package | `LBD.mltbx` |
| `languages/julia/` | `LBD` package | `Pkg.develop` |

Every language folder has the same shape and a manifest, `language.toml`. The repository's
tools read the manifests, so **adding a language means adding a folder**. Nothing else in the
repository needs to change. These tools read them:

- the unit-test runner (`scripts/test_all.py`)
- the cross-language round trip (`tests/crosslang/run_all.py`)
- the version check (`scripts/check_versions.py`)
- the installer's SDK packaging (`packaging/stage_sdk.py`)
- the viewer's **Language modules** page

## Folder layout

```
languages/<id>/
  language.toml      manifest (see below)
  README.md          short intro; copied into the installed viewer's sdk/<id>/
  example.<ext>      example shown on the Language modules page
  crosslang/         fixture writer and checker for the cross-language round trip
  ...                the module's own sources and tests, in whatever layout the language expects
```

Folders whose names start with `_` (like `languages/_template/`) are ignored.

## Steps

1. **Copy the template:** `cp -r languages/_template languages/<id>`. The `id` is lower case
   and must equal the folder name.
2. **Implement the format** following the [file format specification](../format.md). Mirror the existing
   API so the docs read the same in every language:
   - `Dataset`, `add_axis`, `add_value`, `save`, `load`, `info`, `version`;
   - errors for invalid names, shapes, unknown files, and newer major versions.

   Pay particular attention to:
   - **Dimension order** (spec §2). Column-major languages reverse the dimensions when writing
     and reading, so the logical shape matches Python.
   - **Complex numbers**: an HDF5 compound with members `r`, `i`.
   - **Booleans**: `uint8` plus the attribute `lbd_bool = 1`.
   - **Strings**: variable-length UTF-8.
   - **The saved view's names** (spec §1.5): a view the program sets with a name a view doesn't
     have is refused, naming it, with the closest name as a "did you mean" (Python's `difflib`
     ratio, at least 0.6); a view read from the file keeps such names and the reader says so.
     The names are in the module's copy of `view-names.json`, named by the manifest's
     `view_names` and written by `scripts/write_view_names.py`; use the same words as Python.
3. **Write unit tests** in the language's usual framework.
4. **Write the cross-language scripts** in `crosslang/`, following
   the [cross-language fixture](testing.md#cross-language-fixture):
   - `write`: create `<out>/fixture.lbd` with exactly the fixture content, and `<out>/live.lbd`
     with the language's Writer;
   - `check`: read **every** `<root>/*/fixture.lbd` and `<root>/*/live.lbd`, compare them with
     their definitions, print one line per file, and exit non-zero on any mismatch;
   - `read_live` (optional): read a measurement while Python writes it;
   - `write_heartbeat` (optional, for a language with a Writer): write `<out>/stopped.lbd`
     (3 of 4 rows, then stop without finishing) and `<out>/finished.lbd` (all rows), so the
     heartbeat file `name.lbd.live` is checked (spec §7);
   - `write_style` (optional): save the style file `{file}` whole with the data, into
     `<out>/styled.lbd` and, with the Writer, `<out>/styled-live.lbd` (spec §1.5). The module
     merges the file over LBD's built-in style: a module that doesn't draw keeps a copy of it,
     named by the manifest's `builtin_style` (below). `scripts/write_builtin_style.py` writes
     every such copy from Python's `Style()`, and beside it `builtin-quantity.json`, one
     quantity's defaults (`QuantityStyle()`), so each quantity of a style file is made complete
     as Python makes it; the tests run it with `--check`. The module stamps `"lbd_view": 2` and
     `"lbd_style": 4` on a view or style the user sets, and doesn't read an older one (spec §1.5).
   - `big_meta` (optional): refuse a 100 000-number metadata array on a dataset and on the
     Writer, printing each message after `refused: `, and load the older writer's file `{file}`,
     change its title and save it as `<out>/bigmeta.lbd`, keeping that array (spec §1.4).
   - `read` (optional): read any `.lbd` file `{file}` whole and print one line per value,
     `<name> <shape>`; a file it can't read ends with a non-zero exit code. `lbd plugin check`
     reads a plugin's converted files with it, so a converter's output is read in every language.

   The existing scripts in `python/crosslang/` are the reference.
5. **Write `example.<ext>`**, the same example as the other languages, and `README.md`.
6. **Fill in `language.toml`**, using the reference below.
7. **Check:**
   ```bash
   uv run python scripts/languages.py          # is it discovered, and is its manifest valid?
   uv run python scripts/check_versions.py     # same release version as the others?
   uv run python scripts/test_all.py           # its unit tests and the N x N cross-language matrix
   ```

   Add an extractor for its public names to `EXTRACTORS` in `scripts/check_docs.py`.
8. **Write its Reference**, `docs/reference/<id>.md`: one heading per public function, with
   its arguments, errors and warnings, as `reference/matlab.md` and `reference/julia.md` do.
   Name it in the manifest's `[docs] pages` and add it to the navigation in `mkdocs.yml`
   (*Your programs → Reference*). The docs check (`scripts/check_docs.py`) then checks every
   public name of the module against it.
9. **Add its tabs to the guide.** Every code block under *Your programs* (`docs/programs/`,
   Concepts, Writing while measuring, Large files) and on the Quick start has a tab per
   language, in the manifests' order: `=== "<name>"`, then the block indented by four spaces.
   A call the language lacks gets one line in its tab saying so and what to do instead. Each
   block is run by `scripts/check_doc_examples.py`, which needs a runner for the language
   (`scripts/doc_examples/`). *Which function do I need?* (`docs/programs/which-function.md`)
   and *Data types* get a column or tab for it.
10. **Language-neutral text stays as it is.** General text (the README's introduction, the home
    page, How LBD works, the viewer pages, the format specification) never names the
    languages: it says "from any programming language". Only the README's install table and
    *Requirements* name them. The viewer's Language modules page needs nothing: it is built
    from `language.toml`.

## `language.toml` reference

```toml
id = "python"              # required; equals the folder name
name = "Python"            # required; display name
order = 1                  # sort order (tabs, test runs); default 100
requirements = "..."       # shown on the Language modules page
example = "example.py"     # example file (must exist)
check = "python -c ..."    # command users run to check the install
notes = ["..."]            # extra remarks for users
builtin_style = "src/builtin-style.json"   # optional: where a module that doesn't draw keeps its copy
                           # of LBD's built-in style (scripts/write_builtin_style.py writes it)
view_names = "src/view-names.json"   # where the module keeps its copy of the names of a saved
                           # view (scripts/write_view_names.py writes it)
```

### `[[version]]` and `[format_version]`

```toml
[[version]]                # one entry per place the release version is written
file = "pyproject.toml"    # relative to the language folder
pattern = '^version\s*=\s*"([^"]+)"'   # regex, multiline; group 1 is the version

[format_version]           # which LBD format version the module implements
file = "src/lbd/io.py"
pattern = '^FORMAT_VERSION\s*=\s*"([^"]+)"'
```

`scripts/check_versions.py` requires:
- every `[[version]]` to equal the viewer's version;
- every `[format_version]` to equal the version in the spec.

### `[docs]`

```toml
[docs]
pages = ["reference/julia.md"]   # the language's own docs pages, relative to docs/; "x/" is a folder
```

Every page must exist (`scripts/languages.py` says which doesn't). The docs check looks for
each public name of the module on these pages.

### `[test]`, `[crosslang]`, `[sdk]`

```toml
[test]
requires = "julia"         # optional: program that must be on PATH, else the suite is skipped
command = ["julia", "--project=.", "-e", "using Pkg; Pkg.test()"]

[crosslang]
requires = "julia"
write = ["julia", "--project=.", "crosslang/write.jl", "{out}"]
check = ["julia", "--project=.", "crosslang/check.jl", "{root}"]
read_live = ["julia", "--project=.", "crosslang/read_live.jl", "{file}"]   # optional
write_heartbeat = ["julia", "--project=.", "crosslang/write_heartbeat.jl", "{out}"]   # optional
write_style = ["julia", "--project=.", "crosslang/write_style.jl", "{file}", "{out}"]   # optional
big_meta = ["julia", "--project=.", "crosslang/big_meta.jl", "{file}", "{out}"]   # optional
read = ["julia", "--project=.", "crosslang/read.jl", "{file}"]   # optional

[sdk]
requires = "matlab"        # needed by `build`
build = ["matlab", "-batch", "..."]    # writes the module's files into {dest}
fallback_copy = ["+lbd"]   # copied instead of building when `requires` is missing or --skip <id>
copy = ["src", "README.md"]            # always copied
```

Commands are argument lists and run with the language folder as the working directory. The
first element is looked up on `PATH`. These placeholders are replaced:

| Placeholder | Value | Also in env var |
|---|---|---|
| `{python}` | the Python running the tool | `LBD_PYTHON` |
| `{repo}` | repository root | `LBD_REPO` |
| `{lang_dir}` | this language folder | `LBD_LANG_DIR` |
| `{out}` | `[crosslang].write`: folder to write `fixture.lbd` into | `LBD_OUT` |
| `{root}` | `[crosslang]`: folder holding every language's fixture folder | `LBD_ROOT` |
| `{file}` | `[crosslang].read_live`: the file being measured; `write_style`: the style file; `big_meta`: the older writer's file; `read`: the file to read | `LBD_FILE` |
| `{dest}` | `[sdk].build`: this language's folder in the SDK | `LBD_DEST` |
| `{version}` | `[sdk].build`: release version | `LBD_VERSION` |

Prefer the environment variables when a path ends up inside the language's own string syntax
(as MATLAB code passed to `matlab -batch` does), because then nothing needs quoting.

`language.toml`, `LICENSE`, the `example` file and `README.md` are always copied into the SDK, so the
installed viewer can show instructions for every language.

### `[[install]]`: the Language modules page

```toml
[[install]]
where = "sdk"              # "sdk" = installed viewer, "source" = running from the repo, "any"
if_exists = "lbd-*.whl"    # optional glob; the entry is used only if a file in the folder matches
steps = [
    { label = "In a terminal:", code = 'pip install "{path}/{match}"' },
]
upgrade = 'pip install --upgrade "{path}/{match}"'
uninstall = "pip uninstall lbd"
```

The viewer shows the **first** entry that fits. Put specific entries (with `if_exists`)
before general ones. In `steps`, `upgrade` and `uninstall`, these placeholders are replaced;
any other braces are left as they are:

| Placeholder | Value |
|---|---|
| `{path}` | the language folder: `<install dir>/sdk/<id>` installed, `languages/<id>` from source |
| `{match}` | the file name matched by `if_exists` |
| `{version}` | the `lbd` version |
