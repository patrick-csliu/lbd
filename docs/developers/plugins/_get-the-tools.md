- `lbd` with its plugin tools (`lbd.plugins`, `lbd.plugins.testing` and the `lbd plugin`
  command), in the Python you write and test the plugin with: the `lbd` package with its `plot`
  and `plugins` extras (`plot`, because a plugin's process loads `lbd.plot` first, as LBD Viewer's
  does). `lbd` isn't on PyPI: its wheel comes with LBD Viewer, in its `sdk` folder
  ([where that is](../../getting-started/language-modules.md)), and with each release on GitHub.
  `pip install "<sdk>/python/lbd-<version>-py3-none-any.whl[plot,plugins]"`; in a source
  checkout of LBD, `pip install "./languages/python[plot,plugins]"`. For the `lbd` command alone,
  in an environment of its own: `uv tool install --python 3.12
  "./lbd-<version>-py3-none-any.whl[plot,plugins]"` (a plugin's own tests still need `lbd` in
  the Python that runs them).
- LBD Viewer, for `lbd plugin dev`: LBD's installer, or the release's two wheels
  (`lbd_viewer-<version>-py3-none-any.whl` and `lbd-<version>-py3-none-any.whl`) installed with
  `uv tool install`
  ([Without the app: Python packages](../../getting-started/install.md#without-the-app-python-packages)).
  `lbd plugin dev` finds either, and says how to get one when it finds neither.
