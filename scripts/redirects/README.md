# Old addresses of the docs

One `.yml` file per part of the docs (plan 25: one per writer, so no two edit the same file).
`scripts/mkdocs_hooks.py` reads them all; the strict build fails when a target page or `#anchor`
doesn't exist. Addresses are the built `.html` paths, relative to the site root.

```yaml
pages:                       # a page that moved: its old address gets a small page that sends you on
  matlab.html: reference/matlab.html
anchors:                     # a section that moved off a page that still exists
  viewer/explore.html#save-as-csv: viewer/data-out.html#save-as-csv
```

The viewer's **?** buttons open these, so they must keep working: `index.html`,
`getting-started/install.html`, `getting-started/several-computers.html`, `styles/settings.html`,
`viewer/explore.html`, `viewer/library.html`, `viewer/plotting.html`, `viewer/search.html`,
`viewer/styles-page.html` (with their anchors in `viewer/web/src`).
