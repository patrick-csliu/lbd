---
search:
  boost: 0.3
---
# Style presets

A named style for figures, shipped with the plugin. It is listed on the Styles page beside LBD's
own presets, with the plugin's name where LBD's say **built-in**, and can be used wherever a preset
can: the Figure page, exports, and `lp.plot(..., style=...)` in a script after
`lbd.plugins.use("<plugin id>")`. No code of the plugin runs for it: LBD reads the file.

(The manifest parts and code included on this page from LBD's test plugin or an example are shown
on the docs site, `uv run mkdocs serve`, not in this page's source.)

## The manifest part

```toml
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/lbd-plugin.toml:style_presets"
```

`file` is a `.lbd.json` style file in the plugin's package, relative to the manifest's folder. It
is a style as the Styles page exports it (`"lbd_style": 4`, only the settings that differ from
LBD's built-in style):

<!-- no-check -->
```json
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/styles/print.lbd.json"
```

## What LBD does with it

- Its name is `"<plugin id>.<name>"`, e.g. `lbd-demo.print`, so it never takes the name of one of
  your own presets.
- LBD shows its `title` (on the Styles page and in Figure's style choice), with its name as the
  tooltip; views and scripts use the name.
- It behaves as LBD's built-in presets do: it can't be renamed or deleted; changed on the Styles
  page, it is saved as a preset file of yours (**LBD Demo, changed**) and **Reset** goes back to the
  plugin's settings.
- A file saved with it carries the style whole (as with every preset), so it looks the same where
  the plugin isn't.
- With its plugin turned off or removed it is not listed; if you changed it, your changed copy is
  (a preset of yours, kept as it is), and it is the plugin's again, changed, when the plugin is on.
- A file that can't be used (not found, not JSON, a style of an older LBD, a setting this LBD
  can't take, outside the package) is not offered, and LBD's log says why.

`examples/plugins/lbd-textdata` in LBD's repository ships a preset, `lbd-textdata.table` (`styles/table.lbd.json`).
