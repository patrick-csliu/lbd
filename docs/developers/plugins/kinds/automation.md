---
search:
  boost: 0.3
---
# Background automation

An automation is work done by itself on each new file in a folder. It is off until the user
turns it on for one folder on the plugin's own page in Settings (the **Plugins** group of the side list), choosing the folder its
results go into. It reads and acts, but never edits a measurement file.

(The manifest parts and code included on this page from LBD's test plugin or an example are shown
on the docs site, `uv run mkdocs serve`, not in this page's source.)

```toml
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/lbd-plugin.toml:note_new_file"
```

```python
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/long_work.py:note_new_file"
```

- `suffixes`: the files it acts on (default `[".lbd"]`).
- `parameters`: exactly one with `x-lbd-kind = "file"`, the new file's path; the others are set
  when it is turned on.
- What it makes is handed to LBD with `ctx.save_summary` ([summary files](file-and-batch-actions.md#a-summary-file));
  LBD writes them into the output folder. Summary files are what an automation makes for now: it
  doesn't convert files or save other `.lbd` files. Results to keep in the file it was given, or
  metadata changes for it (`FileResults`, `MetaProposal`), are refused with a warning: an
  automation never edits a file.

## What LBD does

- The rule (plugin, automation, folder, output folder, parameters) is kept in LBD's settings on
  this computer, never in the data folder, so a synced folder doesn't carry it elsewhere.
- Every 2 s LBD looks at the folder itself (not its subfolders). The files there when it was
  turned on, or when the viewer started, are left alone; a file that appears later is acted on
  once.
- A `.lbd.writing` file is waited for: it is acted on once its measurement finished. A file whose
  size or time still changes between two looks (being copied or synced) waits too.
- Each file is a [job](jobs.md), one after another. A failed one shows in Jobs with the plugin's
  words; the next file is still acted on. The plugin's page in Settings shows the last file and how it ended.
- The file is only read: the plugin's process refuses writing, renaming or deleting it, and
  anything in the watched folder, whatever kind of file it is (and any `.lbd` file anywhere).
- Both folders are inside your folders (the Library's). The output folder can't be the watched
  folder or inside it: its new files would be acted on again. Nor can two automations feed each
  other: an output folder can't be (or be inside, or hold) another automation's watched folder,
  and a watched folder can't be another's output folder. A `.lbd` file an automation made (its
  [`/meta/derived_from`](../derived-from.md)) is never acted on. A rule read back from LBD's
  settings is checked again before each use; one that no longer fits is skipped, and the
  plugin's page says why.
- LBD's own temporary files in the folder (with `.tmp-` in their name) are left alone.
- A call that worked with warnings (a refusal of the file watcher, `ctx.warn`) shows in Jobs as
  "done with warnings", and on the plugin's page.
- While the plugin is off nothing runs; turned on again, the files that came meanwhile are taken
  as there before.

## Time limit

None; **Stop** in Jobs ends a call.

`examples/plugins/lbd-textdata` in LBD's repository checks each new text table in a folder and keeps its size in a summary file
(`work.py`, `check_new_table`, and its manifest's `[[contributions.automations]]`).
