# lbd-peaks: an example plugin

Finds peaks in your data **without fitting**: each peak's position, height and width at half its
height, worked out from the data with `scipy.signal.find_peaks`. It is an example of how a plugin
adds to LBD: it isn't part of LBD and isn't installed with it. LBD's developer docs (Plugins) say
what each part is; this plugin uses them together.

| Part (kind) | Where you find it | Code |
|---|---|---|
| An operation, **Smooth (Savitzky–Golay)** | Explore → Processing → **+ Add operation** | `explore.py: smooth` |
| An analysis, **Find peaks**: one row per trace, with progress and **Stop**; **Save as .lbd** writes the table as a new file | Explore → Processing → **Analysis** | `explore.py: find_peaks`, `finding.py` |
| Random numbers with a saved seed: the errors come from searching again with noise of the trace's own size | the analysis's seed, shown beside its progress and saved with its results | `finding.py: spread` (`ctx.rng`) |
| A value form, **\|value\|² (magnitude squared)** | Explore → **Complex values** | `explore.py: magnitude_squared` |
| A drawing addition, **Error bars (mean of the traces)** | a figure's view (`drawings`); the Styles page's **Show every part** | `drawing.py: error_bars` |
| Results kept in the file, **Keep peaks in this file…** | a file's right-click menu; LBD asks before writing `/plugins/lbd-peaks/` | `files.py: keep_peaks` |
| A metadata proposal, **Propose peak metadata…** | a file's right-click menu; you tick the keys LBD writes | `files.py: propose_metadata` |

It lists one package beyond LBD's own, `scipy` (`pyproject.toml`): when the plugin is added from a
wheel or a bundle, LBD installs scipy into the plugin's own folder.

## What the numbers are

- **Position**: the middle of the peak at half its height (between the two points where the width
  is measured).
- **Height**: the value at the peak's highest point.
- **Width**: the peak's width at half its height above the level around it (half its
  *prominence*), in the units of the horizontal axis.
- **Errors** (with **Searches with noise** above 1): the trace's noise is estimated from its
  neighbouring points, the search is repeated with random noise of that size, and the spread of
  what it finds is the error. The same seed gives the same errors.
- **Smallest prominence** says how far a peak must stand out of the level around it, as a part of
  the trace's largest minus smallest value; **Look for** finds dips instead of peaks.

## Try it

From LBD's repository, with a viewer that loads it from this folder (on for that run; scipy must
be installed in LBD's Python, as it is in LBD's development environment):

```bash
lbd-view --dev --plugin-dev examples/plugins/lbd-peaks
```

Open a file with peaks in Explore, choose **Processing → Analysis → Find peaks**, then **Run**.

## Tests

`tests/test_lbd_peaks.py`: a known peak (a bell at 3.2 s, 0.5 s wide at half height, on a level,
with noise) is found within half a sample step and its width within 2 %; the same seed gives the
same numbers; and each part works in a viewer. Run them with
`uv run pytest examples/plugins/lbd-peaks/tests`.
