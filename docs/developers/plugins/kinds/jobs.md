---
search:
  boost: 0.3
---
# Jobs: a plugin's long work

A command, a file action, an action on several files, a converter, an exporter or an automation
that runs long is listed in the status bar's **Jobs**, with its progress and **Stop**. Nothing in the
manifest asks for it: LBD lists a call once it has run for a second, or as soon as it reports
progress. A quick call is never listed. An action on several files is listed from its start.

## What the function does

Its `ctx` (`lbd.plugins.Context`) says how far it is and how each file ended:

- `ctx.progress(done, total, text)`: the job's bar and words. After **Stop** it raises
  `lbd.plugins.Cancelled`; let it pass, and the job ends as stopped.
- `ctx.check_cancel()`: the same check without a report, for a loop that reports seldom.
- `ctx.row(path, status, text)`: how one file ended, `"done"`, `"skipped"` or `"failed"`, with a
  few words. After **Stop** it raises `Cancelled` too (it checks first), so code that catches
  around `row` should let `Cancelled` pass. The job has one item per file it was given (named by the file's name); an item the
  plugin names that LBD didn't give is added.

The demo's action on several files, one item per file, a file being measured skipped (included
from LBD's test plugin: shown on the docs site, `uv run mkdocs serve`, not in this page's source):

```python
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/long_work.py:check_files"
```

```toml
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/lbd-plugin.toml:check_files"
```

## What LBD does

- The job's owner is the plugin; its title is the contribution's.
- **Stop** sets the call's cancel flag; the plugin's next `ctx.progress()`, `ctx.check_cancel()`
  or `ctx.row()` raises `Cancelled`. A plugin that goes on is ended 5 s later. Items done stay done; the others
  are left as they were and shown as stopped.
- A call that reports no progress for 30 s says so in its job, beside **Stop**.
- A failure ends the job as failed, with the plugin's words, and **Show in Output** for the call's
  lines in the plugin's [log](../log-and-debugging.md).

## Time limit

None: the kinds listed in Jobs run until they end or are stopped.
