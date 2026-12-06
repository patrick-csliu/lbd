---
search:
  boost: 0.3
---
# Metadata proposals

A file action (or an action on selected files) may propose changes to a file's metadata
(`/meta`). The plugin returns `lbd.plugins.MetaProposal`; LBD shows each key with its value now
and the proposed one, each with a tick box, and writes only the keys the user ticks.

(The manifest parts and code included on this page from LBD's test plugin or an example are shown
on the docs site, `uv run mkdocs serve`, not in this page's source.)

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
| `changes` | `{key: new value}`; a nested key joins its parts with `/` (`"run/temperature"`). A value is a number, a text, `True`/`False` or a list of numbers or of texts, as metadata holds (at most 64 KB) |
| `why` | a few words saying why, shown when asking |

A key whose value the file holds already isn't asked. A proposal sets values; it doesn't remove
an entry. A call may return one `MetaProposal`, or a list holding some beside its other answer.
Keys under `derived_from` are refused: that is LBD's own note of where a file came from
([Where a file came from](../derived-from.md)), which no plugin changes.

## What LBD does with it

- Asks per key: the dialog lists each key, its value now (or *(none)*) and the proposed one,
  all ticked; **Write ticked** writes only the ticked keys, **Cancel** writes nothing.
- Only if unchanged: the file must still be the version the call saw; a file changed
  meanwhile is refused (*changed since it was shown; nothing was written*). Every key is checked
  before anything is written, so a refusal leaves the file as it was. A refusal that may pass
  (the file open in another program, nothing ticked) keeps the proposal waiting: **Write ticked**
  can be pressed again.
- A file it can't read (damaged, open elsewhere, deleted since the call): that proposal is
  refused with the reason; the call's other answers are still shown.
- Writes only `/meta`: the ticked entries, as every edit of a finished file (Settings →
  Library → **Edit data files**). Metadata isn't measured data: no request to change measured
  data is needed and no `edited` entry is added. Files being measured (`.lbd.writing`) are never
  written.
- The log of the plugin records what changed: each key, old → new.

`examples/plugins/lbd-fit` in LBD's repository proposes metadata from the fit kept in the file:
the model, how many curves were fitted and how many failed (`files.py`, `propose_metadata`). A file without a kept fit gets a text saying so. The Library can search the
entries (`meta.fit.failed:>0`), and the plugin's status item counts the files by them
([Status items](../places.md#status-items)).

```toml
--8<-- "examples/plugins/lbd-fit/src/lbd_fit/lbd-plugin.toml:propose_metadata"
```

```python
--8<-- "examples/plugins/lbd-fit/src/lbd_fit/files.py:propose_metadata"
```
