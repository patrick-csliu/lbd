---
# Help search (plan 25, decision d): developer pages rank below the user pages for a user's words.
search:
  boost: 0.3
---
# Extending LBD

For working on LBD itself: the steps for the common extensions (a language, a style setting, a
plot kind, a change to the file format) and the places each one touches.

!!! tip "Adding to LBD without changing it: a plugin"
    A converter for another file format, an analysis or operation in Explore, a plot type, an
    exporter, a command, a Library column, a view in a side bar: each is written as a
    [plugin](plugins/index.md), a Python package LBD loads, with no change to LBD's code. Start
    with [Your first plugin](plugins/first-plugin.md). This page is for changes to LBD itself; the
    registries in [Places a figure can grow by](#places-a-figure-can-grow-by) are where LBD puts
    plugins' drawing parts.

## Add a language
Copy `languages/_template/` to `languages/<id>/`, implement the format, the unit tests, the two
cross-language scripts and an example, and fill in `language.toml`. Then:

```bash
uv run python scripts/languages.py        # discovered and valid?
uv run python scripts/check_versions.py   # same release version?
uv run python scripts/test_all.py         # unit tests + the (N+1) x (N+1) matrix
```

Nothing else in the repository needs to change:
- the test runners, the version check and the installer's SDK packaging read the manifest;
- the viewer's Language modules page gets a new tab.

Finally, write the language's docs pages. The full checklist, those pages and the manifest
reference are in [Adding a language](adding-a-language.md).

## Add a style setting
A setting matplotlib has is matplotlib's: every rcParam is already a style setting
(`lbd/plot/rcparams.py` classifies each one: allowed, refused with its reason, or set by LBD; a
test fails while a newer matplotlib has a key left unclassified), and every argument of a call LBD
makes is one in `kwargs` (`CALLS` in `lbd/plot/style.py`). So:

1. *A newer matplotlib's rcParam*: classify it in `rcparams.py` (`ALLOWED`, `REFUSED` with the
   reason). If matplotlib's `matplotlibrc` template gives it no help, add LBD's words to
   `rcparams_help.json` (a test checks every allowed rcParam has help).
2. *A new call LBD makes* whose arguments a style should give: a `CallRule` in `CALLS` (its
   argument names come from matplotlib's signature and artist; name the rcParam groups that
   hold some of them, and what LBD passes itself).
3. *LBD's own choice* (only what matplotlib has no setting for: plan 28a, rule 2): a field with a
   default, limits and a `description` in the right model under `LbdChoices`, used in
   `lbd/plot/render.py` (or the plot type's file).
4. The forms are made from the catalogue (`/api/style-catalogue`: every rcParam, the calls'
   arguments, LBD's schema), so they need no code; a setting most figures change can get a
   field in LBD's words in `COMMON` (`viewer/web/src/styleFields.ts`). The tables in
   [Style settings](../styles/settings.md) and [matplotlib's settings](../styles/rcparams.md)
   are generated too; a new model of LBD's own needs a `{{ style_table("NewChoices") }}` line
   there. Add a test in `languages/python/tests/test_style.py`, and run
   `scripts/write_builtin_style.py` (the copies in the other languages).

## Add a plot kind or plot-spec key
A plot type is one `Kind` in a registry (`lbd/plot/kinds.py`: what it can draw, its settings,
`prepare` and `draw`, and hooks such as `sees`, the view of the data it draws). Every list of
types is read from the registry when used, so a type registered later is listed, drawn by
`lbd.plot.plot` and offered on the Figure page like LBD's own.

1. Give it a file in `lbd/plot/` ending with `KIND = kinds.Kind(...)` and add the module to
   `load_types()`. It must also work on header-only datasets from `lbd.info`.
2. For Explore, a file in `lbd_viewer/kinds/` ending with `INTERACTION = ...` (an `Interaction`;
   a type registered later gives its class to `lbd_viewer.kinds.register`). Its controls and page
   row go in a `*Controls.tsx` (`viewer/web/src/plotKinds.ts`); without one, the page uses the row
   the server sends (`/api/kinds`) and no controls of its own.
3. A new plot-spec key also goes into `SPEC_KEYS` in `lbd/plot/api.py`, so `lbd.plot.plot()`
   accepts it, and into `PlotSpec` in `viewer/web/src/api.ts`.
4. Add tests in `languages/python/tests/test_kinds.py` and the viewer tests. Document it in
   [Plot settings](../styles/plot-settings.md) and in the docstring of `lbd.plot.plot` (the API
   reference is generated from it).

## Places a figure can grow by
Besides plot types, four registries hold entries a figure's view can name, with LBD's own entries
(or none). An entry registered later is listed by `GET /api/places`, drawn by the Figure page and
`lbd.plot.plot`, and saved in the view like LBD's own. A view that names an entry nothing
registers is drawn without it, with a note (`RenderWarning`).

| Place | Registry | In the view | LBD's own |
|---|---|---|---|
| value forms (the Complex values list) | `lbd.plot.value_forms.register(ValueForm(...))` | `complex` | the nine modes |
| drawing additions | `lbd.plot.additions.register(Addition(...))` | `drawings`: `[{"type", "options"}]` | none |
| axis formats (the axis settings' **Labels**) | `lbd.plot.ticks.register_format(AxisFormat(...))` | `lbd.<type>.axis_formats` | `number` |
| plot options declared by others | `lbd.plot.kinds.register_option(PlotOption(...))` | `lbd.<type>.plugins.<owner>` | none |

A drawing addition or plot option checks its own options (`check`, raising `ValueError` with
words for the user) and draws with a fixed signature: `draw(fig, ax, model, d, spec, style,
options)`. They are drawn in LBD's order (`build_figure`): plot options right after the type
draws, axis formats after the unit prefix, drawing additions after `lines`. A calculation on what
is shown gets the stored numbers and the view's `complex`, and `value_forms.apply` gives the same
numbers the plot shows.

```python
import numpy as np
import lbd.plot as lp
from lbd.plot import value_forms

value_forms.register(value_forms.ValueForm(
    "example_squared", "Magnitude squared", lambda z, axis: np.abs(z) ** 2, lambda text: f"|{text}|²"))
assert "example_squared" in lp.COMPLEX_MODES
value_forms.FORMS.pop("example_squared")
```

## Change the file format
1. Update [the format specification](../format.md) (`spec/LBD-v1.md`) first.
   - Additive changes (new optional attributes or groups) bump the minor version. Old
     readers keep working.
   - Breaking changes bump the major version, and need a new spec file.
2. Implement the change in *every* folder under `languages/`.
3. Update each module's format version. `[format_version]` in each `language.toml` says where
   it lives, and `check_versions.py` compares them with the spec.
4. Extend the fixture: the table in [the cross-language fixture](testing.md#cross-language-fixture)
   and every language's `crosslang/` writer and checker. Then run the matrix.
