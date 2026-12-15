---
search:
  boost: 0.3
---
# `lbd.plugins` reference

```python
from lbd.plugins import Grid, Quantity, Context, Analysis, Number, Curve, Mark, PluginError, log
```

Every name a plugin imports from `lbd.plugins`, generated from the code. These names, with the
manifest, are the plugin API `lbd_plugin_api = 1` ([Versions](versioning.md)): a plugin uses only
them, and the public names of `lbd` and `lbd.plot`, never `lbd_viewer` or a name starting with
`_`. What each kind's function gets and returns: [every kind at a glance](kinds/index.md). The
manifest's keys: [the manifest reference](manifest.md). The helpers for a plugin's tests,
`lbd.plugins.testing`: [Tools for plugin authors](tools.md).

Importing `lbd.plugins` loads no plugin and nothing heavy. Finding plugins and reading manifests
need the extra `plugins`: the `lbd` wheel installed with it ([Installing
`lbd.plugins`](index.md#installing-lbdplugins)).

## The data a plugin gets

::: lbd.plugins.Grid
    options:
      heading_level: 3

::: lbd.plugins.Quantity
    options:
      heading_level: 3

::: lbd.plugins.PlotData
    options:
      heading_level: 3

## What a plugin hands back

::: lbd.plugins.Analysis
    options:
      heading_level: 3

::: lbd.plugins.Number
    options:
      heading_level: 3

::: lbd.plugins.Curve
    options:
      heading_level: 3

::: lbd.plugins.Mark
    options:
      heading_level: 3

::: lbd.plugins.Output
    options:
      heading_level: 3

::: lbd.plugins.FileResults
    options:
      heading_level: 3

::: lbd.plugins.DataValue
    options:
      heading_level: 3

::: lbd.plugins.MetaProposal
    options:
      heading_level: 3

::: lbd.plugins.Count
    options:
      heading_level: 3

::: lbd.plugins.OpenWindow
    options:
      heading_level: 3

## A call's context

::: lbd.plugins.Context
    options:
      heading_level: 3

## Failures and warnings

::: lbd.plugins.PluginError
    options:
      heading_level: 3

::: lbd.plugins.PluginWarning
    options:
      heading_level: 3

::: lbd.plugins.PluginNote
    options:
      heading_level: 3

::: lbd.plugins.Cancelled
    options:
      heading_level: 3

## The plugin's log

`log` is the `PluginLog` a plugin writes its own lines with: `from lbd.plugins import log`, then
`log.info("fitted %d rows", n)`. [The log, and debugging](log-and-debugging.md) says where the
lines go.

::: lbd.plugins.PluginLog
    options:
      heading_level: 3

## For scripts and checks

These are for a script that draws a file whose saved view uses a plugin, and for checking a
plugin without running it. A plugin's own code doesn't need them.

::: lbd.plugins.using.use
    options:
      heading_level: 3

::: lbd.plugins.using.used
    options:
      heading_level: 3

::: lbd.plugins.using.PluginUnavailable
    options:
      heading_level: 3

::: lbd.plugins.discovery.discover
    options:
      heading_level: 3

::: lbd.plugins.discovery.Found
    options:
      heading_level: 3
      members: false

`lbd.plugins.read_manifest(path)` is this function:

::: lbd.plugins.manifest.read
    options:
      heading_level: 3

::: lbd.plugins.manifest.ManifestError
    options:
      heading_level: 3

`lbd.plugins.PLUGIN_API` is the plugin API this LBD knows: `1`.

## Versions and where a file came from

::: lbd.plugins.version.fits
    options:
      heading_level: 3

::: lbd.plugins.version.requires_lbd_problem
    options:
      heading_level: 3

::: lbd.plugins.derived.note
    options:
      heading_level: 3

::: lbd.plugins.derived.sources_of
    options:
      heading_level: 3

::: lbd.plugins.derived.note_of
    options:
      heading_level: 3

## For a plugin's tests: `lbd.plugins.testing`

How to use them: [Tools for plugin authors](tools.md#lbdpluginstesting).

::: lbd.plugins.testing.curve
    options:
      heading_level: 3

::: lbd.plugins.testing.traces
    options:
      heading_level: 3

::: lbd.plugins.testing.heatmap
    options:
      heading_level: 3

::: lbd.plugins.testing.complex_traces
    options:
      heading_level: 3

::: lbd.plugins.testing.sample_file
    options:
      heading_level: 3

::: lbd.plugins.testing.context
    options:
      heading_level: 3

::: lbd.plugins.testing.Plugin
    options:
      heading_level: 3

::: lbd.plugins.testing.Called
    options:
      heading_level: 3

::: lbd.plugins.testing.CallFailed
    options:
      heading_level: 3
