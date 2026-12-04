---
search:
  boost: 0.3
---
# Metadata proposals

A file action (or an action on selected files) may propose changes to a file's **metadata**
(`/meta`). The plugin returns `lbd.plugins.MetaProposal`; LBD shows each key with its value now
and the proposed one, each with a tick box, and writes only the keys the user ticks.

Only what the user starts can propose: a command, a file action or an action. A display part (a
side bar view, a status item, a panel tab, an analysis, …) that hands one back fails, with the
plugin's name and version, and nothing is proposed or written.

## The manifest part

An ordinary file action; nothing else is declared:

```toml
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/lbd-plugin.toml:meta_proposal"
```

## The function

```python
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/library_parts.py:proposal"
```

`MetaProposal(file, changes, why)`:

| Field | Holds |
|---|---|
| `file` | the path of the file: one the call was given |
| `changes` | `{key: new value}`; a nested key joins its parts with `/` (`"fridge/T_mxc"`). A value is a number, a text, `True`/`False` or a list of numbers or of texts, as metadata holds (at most 64 KB) |
| `why` | a few words saying why, shown when asking |

A key whose value the file holds already isn't asked. A proposal sets values; it doesn't remove
an entry. A call may return one `MetaProposal`, or a list holding some beside its other answer.

## What LBD does with it

- **Asks per key:** the dialog lists each key, its value now (or *(none)*) and the proposed one,
  all ticked; **Write ticked** writes only the ticked keys, **Cancel** writes nothing.
- **Only if unchanged:** the file must still be the version the call saw; a file changed
  meanwhile is refused (*changed since it was shown; nothing was written*). Every key is checked
  before anything is written, so a refusal leaves the file as it was.
- **Writes only `/meta`:** the ticked entries, as every edit of a finished file (Settings →
  Library → **Edit data files**). Metadata isn't measured data: no request to change measured
  data is needed and no `edited` entry is added. Files being measured (`.lbd.writing`) are never
  written.
- **The log** of the plugin records what changed: each key, old → new.

`examples/plugins/lbd-peaks` in LBD's repository proposes the number of peaks and where the highest is (`files.py`, `propose_metadata`).
