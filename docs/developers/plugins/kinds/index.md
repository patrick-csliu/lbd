---
search:
  boost: 0.3
---
# Kinds: every kind at a glance

A plugin adds to LBD through contributions: one `[[contributions.<kind>]]` table per item in
its [manifest](../manifest.md). Each kind has a place in the window, a function of a fixed shape
and a time limit. This table lists them all; each kind's page says what LBD does with it.

A function gets its data and parameters by name. It also gets a `Context` (`ctx`: the plugin's
settings, temporary and cache folders, progress, **Stop**, warnings) when it has an argument named
`ctx` (or `**kwargs`), except the drawing kinds (plot types, drawing additions, axis formats, plot
options), which get no context. Operations and analyses get no settings: anything that changes a
result is a parameter, so it is recorded with the result. For commands, file actions, actions,
panel tabs and automations, a file reaches the plugin only through a parameter its manifest
declares with `x-lbd-kind = "file"` or `"files"` (shown below as *file*, *files*); the parameter's
name is the argument's name. Converters, readers and exporters get theirs by the fixed names
shown below (`path`, `target`, `source`).

| Kind | Where it shows | The function | Time limit |
|---|---|---|---|
| [`converters`](converters.md) | **Convert to .lbd…** in the Library; `lbd convert` | `f(path, **parameters, [ctx])` returns or yields `lbd.Dataset`s or `Output`s | none (a job) |
| [`readers`](readers.md) | **Open in Explore** on another program's file, read-only | `f(path, [ctx])` returns one `lbd.Dataset` | 60 s |
| [`operations`](operations.md) | Explore → Processing → **+ Add operation** | `f(grid, **parameters, [ctx])` returns a `Grid` | 10 s (`seconds`, at most 60) |
| [`analyses`](analyses.md) | Explore → Processing → **Analysis** | `f(grid, **parameters, [ctx])` returns an `Analysis` | 30 s (`seconds`, at most 300) |
| [`value_forms`](value-forms.md) | Explore's **Complex values** list | `f(z, *, axis)` returns real numbers of `z`'s shape | 10 s |
| [`plot_types`](plot-types.md) | the **Plot type** menu of Figure; exports; `lp.plot` | `f(ax, data, **options)`, `data` a `PlotData` | the figure's 60 s |
| [`drawing_additions`](drawing-additions.md) | a figure's view (Figure → **Data** → **+ Add drawing…**, **View as JSON…** or a script), drawn after its data | `f(ax, data, **options)` | the figure's 60 s |
| [`axis_formats`](axis-formats.md) | the axis settings' **Labels** | `f(value)` returns the tick's text | the figure's 60 s |
| [`plot_options`](plot-options.md) | options on LBD's own plot types, in the view (Figure → **Data**, **View as JSON…** or a script) | `f(ax, data, **options)` | the figure's 60 s |
| [`exporters`](exporters.md) | Figure → **Export**; Explore's **Other formats** | `f(target, source` or `table` or `figure, **parameters, [ctx])` writes `target` | none (a job) |
| [`commands`](commands.md) | ☰ → **Tools** → the plugin | `f(**parameters, [ctx])` (with `on = "selected_files"`: *files* too) | none (a job) |
| [`file_actions`](file-and-batch-actions.md) | a file's right-click menu; the selected file's box in the Library | `f(file, **parameters, [ctx])` | none (a job) |
| [`actions`](file-and-batch-actions.md) | the Library's selection; ☰ → **Tools** | `f(files, **parameters, [ctx])` | none (a job) |
| [`automations`](automation.md) | Settings → Plugins → the plugin's card → **Background automation** | `f(file, **parameters, [ctx])`, once per new file in a folder | none (a job) |
| [`views`](../places.md#views-in-the-side-bars) | the left or right bar of work pages | `f([ctx])` returns a list of rows | 10 s |
| [`library_sections`](../places.md#a-section-in-the-library) | the Library's left column | `f([ctx])` returns a list of rows | 10 s |
| [`inspector_tabs`](../places.md#a-tab-in-the-file-panel) | a tab of Explore's or Figure's file panel | `f([file], [ctx])` returns `[name, value]` pairs | 10 s |
| [`status_items`](../places.md#status-items) | the status bar | `f([ctx])` returns a short text | 10 s |
| [`extractors`](library-columns.md) | the Library's columns, under **From plugins** | `f(files, [ctx])`, `files` the files' headers, returns one value per file | 10 s per 50 files |
| [`pages`](own-screen.md) | a page in the top bar, or a floating window | no function: an HTML file shown sandboxed, which calls the plugin's other parts | |
| [`themes`](themes.md) | Settings → General → **Colours** | no function: colours in the manifest | |
| [`style_presets`](style-presets.md) | the Styles page | no function: a `.lbd.json` style file in the package | |

What some of them may hand back, besides their own answer:

- [Results kept in the file](results-in-the-file.md) (`FileResults`) and
  [metadata proposals](metadata-proposals.md) (`MetaProposal`): from commands, file actions and
  actions on several files, written by LBD after the user confirms.
- [A summary file](file-and-batch-actions.md#a-summary-file) (`ctx.save_summary`): from commands,
  file actions, actions on several files and automations.
- [Long work in Jobs](jobs.md): progress, **Stop** and one result per file, for the kinds without a
  time limit.
- [A seed](seed.md) (`random = true`, `ctx.rng`): operations and analyses.
- [Internet use](internet.md) is declared in `[declares]`, not a kind.

A kind that runs code runs in the plugin's own process; the drawing kinds (plot types, drawing
additions, axis formats, plot options) in a drawing process that loads exactly the plugins a figure
uses ([How they run, and the rules](../rules.md)).
