---
search:
  boost: 0.3
---
# Commands

A command is an item in ☰ → **Tools** → the plugin's name. The function gets its parameters
(asked in a form first, when it declares any) and `ctx`; what it returns is said in a message.

```toml
[[contributions.commands]]
name = "say_hello"
title = "Say hello"
function = "lbd_demo.commands:say_hello"
```

```python
def say_hello(ctx=None):
    return "LBD Demo: command ran"
```

- `on = "selected_files"`: the command works on the Library's selected files. A parameter with
  `x-lbd-kind = "files"` gets their paths, as for an [action on several files](file-and-batch-actions.md).
- `on = "folder"` is refused for now ("not supported yet"): a command works on nothing or on the
  selected files.
- What it returns: a text is shown as it is; any other JSON value as JSON. A warning
  (`ctx.warn(...)`) is shown as a warning. `lbd.plugins.OpenWindow(page, key, title)` opens one
  of the plugin's [windows](own-screen.md#windows) instead (a file action and an action can return it too).
- A summary file: `ctx.save_summary(rows, name)` (see [file and batch actions](file-and-batch-actions.md#a-summary-file)).
- A long command is listed in [Jobs](jobs.md).

## Time limit

None; **Stop** in Jobs ends a long one.
