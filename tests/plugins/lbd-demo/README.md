# lbd-demo: LBD's test plugin

**For LBD's own tests only. Not for users; never installed, never shipped.**

It is not useful on purpose: it puts an item in **every place a plugin can use** (plan 30), so the
tests (and a developer looking at the viewer) can check that each place works and looks right.
Each item gives a fixed result (the command: "LBD Demo: command ran"; the status item: "Demo: 0
jobs"), so a test knows exactly what to expect, and which place called it.

| Kind (manifest table) | Its items | Where | Module |
|---|---|---|---|
| commands | `say_hello`, `fit_selected`, `summary`, `show_settings`, `count_slowly` (long work: a job) | ☰ → Tools | `commands.py` |
| file actions (`file_actions`) | `convert` (runs the converter), `fit_file`; `keep_results` (results in the file, `/plugins/lbd-demo/`), `propose_meta` (a metadata proposal) | a file's right-click menu, the selected file's actions | `commands.py`, `library_parts.py` |
| actions on several files (`actions`) | `count_files`; `check_files` (a job, one item per file); `summarize` (a summary file, `ctx.save_summary`) | the Library's selection, ☰ → Tools | `commands.py`, `long_work.py` |
| side bar views (`views`) | `runs` (left), `results` (right, on Figure) | the side bars | `views.py` |
| Library sections (`library_sections`) | `groups` | the Library's left column | `views.py` |
| file panel tabs (`inspector_tabs`) | `demo` | Explore's and Figure's file panel | `views.py` |
| status bar items (`status_items`) | `status` | the status bar | `views.py` |
| pages (`pages`) | `demo_page` (a work page with Files), `demo_window` (a floating window): its own screen, `ui/` | the top bar, ☰ → Tools | `ui/` |
| converters | `demo_table`: a made-up text table (`# demo-table 1`, then rows of time and signal, `*.demo.txt`) | Convert to .lbd…, `lbd convert` | `converter.py` |
| readers | `demo_table` (`*.demo.txt`, `*.demo`) | opening such a file in Explore | `reader.py` |
| operations | `add_offset` (values as shown), `turn` (complex values as stored: times i), `add_noise` (random numbers from its seed) | Explore → Processing → + Add operation | `explore_calls.py`, `long_work.py` |
| value forms (`value_forms`) | `magnitude_squared` | Explore's Complex values | `explore_calls.py` |
| analyses | `peak_fit` (curves, marks, a cropped range), `mean_point` (complex values as stored), `column_max` (across a map's traces), `noisy_mean` (random numbers from its seed), `slow_count` (progress and Stop) | Explore → Processing → Analysis | `analysis.py`, `explore_calls.py` |
| exporters | `demo_table` (the numbers shown), `value_list` (the whole file) | Figure → Export, Explore's Save as CSV | `exporter.py` |
| extractors | `counts`: two Library columns | the Library's columns | `library_parts.py` |
| automations | `note_new_file` (a summary of each new file in a folder it is turned on for) | Settings → Plugins | `long_work.py` |
| plot types (`plot_types`) | `polar` | the plot type menu | `drawing.py` |
| drawing additions (`drawing_additions`) | `mean_line` | curves | `drawing.py` |
| axis formats (`axis_formats`) | `degrees` | an axis's format | `drawing.py` |
| plot options (`plot_options`) | `baseline` | curves; the Styles page's Show every part | `drawing.py` |
| themes | `sunset` (colours only) | Settings → General → Colours | the manifest |
| style presets (`style_presets`) | `print` (listed as `lbd-demo.print`) | the Styles page | `styles/print.lbd.json` |

Besides: its settings (`decimals`, `start_from`, `notify`: Settings → Plugins → LBD Demo), its
declarations (`[declares]`: no internet, reads the files it is given, writes results into a file
through LBD), and every call's lines in its log (the Output panel).

- `src/lbd_demo/lbd-plugin.toml`: the manifest (what it adds and declares). LBD reads it without
  importing the plugin's code.
- `src/lbd_demo/*.py`: the functions behind each item; each returns fixed, made-up results.

How it is used:

- `lbd.plugins` finds it without importing it: as a development folder
  (`lbd.plugins.discover(dev_folders=["tests/plugins/lbd-demo"])`), and the tests also install a
  copy into a scratch folder to find it by its entry point and in LBD's plugin folder
  (`languages/python/tests/test_plugins_discovery.py`). Never `pip install` it into an environment
  you use, and never run `uv` inside this folder (uv would take it for the project and install it).
- To see it in a viewer: `lbd-view --plugin-dev tests/plugins/lbd-demo` (scratch settings, the
  mock data). The viewer's browser tests load it the same way (the `demo_viewer` fixture of
  `viewer/tests/e2e/conftest.py`).
- The failure paths (crash, hang, printing, writing into a data file) are in the second test plugin,
  `tests/plugins/lbd-crash`, so this one stays readable.

**When a new place for plugins is added to LBD, add one item for it here** (its manifest part and
its function), so every place is checked with this plugin.
