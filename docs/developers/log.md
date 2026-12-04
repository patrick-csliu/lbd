# LBD's log and the causes of messages

LBD Viewer keeps one log, `viewer.log`, next to its database (see [Settings → Where things are
stored](../viewer/settings.md#where-things-are-stored)). It holds LBD's own lines (started, settings read, folder opened) and
the lines about your files and actions. The Output panel reads it back
([Messages and the Output panel](../viewer/output.md)); `/api/output` serves it
([HTTP API](http-api-styles.md)). This page is for LBD's own developers: the line format, the
causes, and the rule *set the cause where you raise*.

## A line

```text
2026-12-04 14:02:11.204 WARNING [LBD 3.2.0-dev+abc1234] [your file] Explore · sweep.lbd: its id 'hello' is not a UUID; reading it without one (the file format's rule: §1.1)
```

Time, level, LBD's version as About shows it, the cause, where it was seen (page and file, when
known) and the message. A traceback follows on lines that start with four spaces. Levels are
VS Code's: Trace, Debug, Info, Warning, Error; LBD writes from Info up. The file rotates at 1 MB
and keeps one older file (`viewer.log.1`). LBD's own lines say `[LBD]` where a cause stands.

Never in a log: the contents of data files. File paths are written (they are needed to find a
failure); they stay on this computer, and LBD sends nothing anywhere.

`lbd_viewer/log.py` writes and reads it: `log.write(level, text, cause=…, where=…, exc=…)`
writes a line, `log.read(path, after=…, view=…)` reads lines back without a lock the writer needs.

## Causes

| Cause | For |
|---|---|
| `your action` | a setting or argument that doesn't fit, a request the viewer refuses |
| `your file` | the file breaks a rule of the file format; the message ends with the rule |
| `the computer` | a full disk, a file open in another program, a folder missing, little memory |
| `a bug in LBD` | anything not expected |
| `a plugin` | a plugin's failure (plugins come later) |

The views of the Output panel are filters by cause: **Your files and actions** (your action, your
file, the computer), **LBD** (LBD's own lines and a bug in LBD), and **All**.

## Set the cause where you raise

Only the place that raises a message knows whose problem it is, so each raise says it:

```python
import lbd
from lbd.io import YOUR_ACTION, YOUR_FILE, cause_of

refused = lbd.LBDError("sweep.lbd: its id 'hello' is not a UUID", cause=YOUR_FILE, rule="1.1")
print(refused)               # the message ends with the rule: (the file format's rule: §1.1)
assert cause_of(refused) == "your file"

bad_argument = lbd.LBDError("write: give at least one value", cause=YOUR_ACTION)
assert cause_of(bad_argument) == "your action"
assert cause_of(ValueError("not one of LBD's")) == "a bug in LBD"
```

- `lbd.LBDError` and `lbd.LBDFileError` take `cause=` at every raise; a *your file* message also
  takes `rule=`, the section of the file format it breaks (`spec/LBD-v1.md`), which ends the
  message. The words before it stay as they are.
- Other error classes have a cause of their own (`cause = …` in the class): `RenderError`,
  `StyleError` and most viewer errors are *your action*, `LBDVersionError` is *your file*,
  `FileHeld`, `FolderMissing` and `PoolBusy` are *the computer*. An error that doesn't say is
  *a bug in LBD*.
- Warnings go through `lbd.io._warn(text, category, cause=…, rule=…)`. The cause travels in the
  warning's category: each category has one subclass per cause (`lbd.io.with_causes`), so
  `w.category.cause` says it, also after a worker process sends the warning back.
  `RenderWarning`, `StyleWarning` and `UnitWarning` are *your action* unless the call says
  otherwise.
- The viewer answers a refused request with `cause` beside `detail` and writes the line;
  unexpected errors (`_unexpected` in `server.py`) are *a bug in LBD*, with their traceback.

`viewer/tests/test_causes.py` sweeps the code: an `LBDError` or `LBDFileError` without `cause=`, a
warning without a cause, a *your file* message without its rule, or an error class without a cause
fails it. It also reads every broken file of the mock data and checks that each says *your file*
and names its rule.
