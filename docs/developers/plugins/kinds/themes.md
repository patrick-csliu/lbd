---
search:
  boost: 0.3
---
# Themes

Colours for LBD's pages. A theme sets colours only: values for LBD's own colour names, light ones
and, if you like, dark ones. It is chosen in Settings → General → **Colours**, on top of the
**Theme** setting (System, Light, Dark). No code of the plugin runs for it: LBD reads it from the
manifest.

## The manifest part

```toml
[[contributions.themes]]
name = "sunset"
title = "Demo sunset"
colors = { accent = "#c2571a", accent-soft = "#fbe9dc" }
dark_colors = { accent = "#f0a070" }
```

- `colors`: the light colours. `dark_colors` (optional): the dark ones.
- A colour is `#rgb`, `#rrggbb` or `#rrggbbaa`. Colours you leave out stay LBD's own.
- LBD's colour names: `bg`, `panel`, `panel-2`, `border`, `line-soft`, `line-title`, `text`,
  `muted`, `accent`, `accent-text`, `danger-text`, `warn`, `star`, `cursor-1`, `cursor-2`,
  `accent-soft`, `accent-selected`, `danger`, `danger-soft`, `warn-soft`, `warn-text`,
  `warn-line`, `figure-surround`, `json-key`, `json-string`, `json-number`, `json-literal`.
  Another name is left out and said once in LBD's log.

## What LBD does with it

- The choice is kept in settings.json as `display.plugin_theme`, `"<plugin id>/<theme name>"`.
- Light uses the theme's `colors`, Dark its `dark_colors` (none: LBD's own dark colours), and
  System picks between them as the operating system does.
- Figures keep their own colours: they are print figures.
- A chosen theme that can't be used (its plugin turned off or not added, plugins off, or the
  plugin no longer has that theme) means LBD's own colours, with a one-line note. The choice is
  kept, so with the plugin on again its colours come back. A wrong value in settings.json is the
  same note: settings.json is never refused for it.
- **Reset** in Settings → General goes back to LBD's own colours.

`examples/plugins/lbd-textdata` in LBD's repository has a theme, **Paper**, in its manifest.
