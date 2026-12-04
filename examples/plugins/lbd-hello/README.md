# lbd-hello: LBD's first example plugin

The smallest plugin that shows each part: a **command** (`hello`), a **setting** (`name`), a line
in the **plugin's log**, and a **declaration** (it declares internet use; it opens no connection).
The developer docs' "Your first plugin" builds it step by step.

- `pyproject.toml`: the package (`lbd-hello`), its version and the entry point that names the
  manifest.
- `src/lbd_hello/lbd-plugin.toml`: the manifest, read by LBD without running the plugin.
- `src/lbd_hello/commands.py`: the command's function, run in the plugin's own process.

Try it with a viewer that loads it from this folder (it is on for that run):

```bash
lbd-view --plugin-dev examples/plugins/lbd-hello
```

`hello` answers `Hello, world!`; after setting `name` to `Ada`, `Hello, Ada!`. Each call writes
`said hello to <name>` into the plugin's log.
