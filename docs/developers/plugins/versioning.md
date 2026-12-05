---
search:
  boost: 0.3
---
# Plugins: versions

A plugin has three version numbers to think about: its own, the plugin API it is written for, and
the LBD it needs.

## The plugin's own version

The `version` in its `pyproject.toml`, by Python's rules (PEP 440): `1.0.0`, `1.2.0rc1`. LBD shows
it with the plugin's name in every message about the plugin ("LBD Demo 0.1.0 (Lorentz fit)
failed: …"), and records it with every result the plugin made.

Within one major version a plugin keeps the names and meanings of its parameters, options and
results; renaming or removing one, or changing a unit or a meaning, needs a new major version. A
new default is a minor change: parameters are saved with every result, defaults included.

## `lbd_plugin_api`: the plugin API

One integer in the manifest, `lbd_plugin_api = 1`, for the manifest's schema and the Python names
of `lbd.plugins` together. A plugin written for another API is listed with the reason
(`lbd_plugin_api: the plugin is written for plugin API 2; this LBD knows API 1; it needs a newer
LBD`, or for an older API `… it needs an update for this LBD`) and never loaded. `lbd plugin check`
and LBD's test plugin keep this promise checked.

- **Additions keep the number:** an optional manifest key, a new contribution kind, a new
  `Context` method. A plugin that uses one names the LBD that has it in `requires_lbd`.
- **A break is a new number:** removing or renaming a key, a function, an argument or a class;
  changing a type or a meaning; a stricter check that refuses what the old API allowed.
- **LBD's promise:** an API keeps working for at least 12 months **and** at least one major LBD
  release after the next one appears.

## `requires_lbd`: the LBD it needs

A version range by Python's rules, a small part of them: `>=`, `<`, `==`, `~=` (and `>`, `<=`,
`!=`), several joined by `,`, each with a release number (`3.2`, `3.2.1`; a missing part counts as
0). Write the lowest LBD with everything the plugin uses, and no upper bound: the API number is the
upper gate.

| `requires_lbd` | Means |
|---|---|
| `">=3.2"` | LBD 3.2.0 or newer |
| `">=3.2, <4"` | 3.2.0 or newer, below 4.0.0 |
| `"~=3.2"` | 3.2.0 or newer, below 4 |
| `"~=3.2.1"` | 3.2.1 or newer, below 3.3 |

**A development build counts as the release it leads to:** LBD `3.2.0-dev` (between releases)
meets `>=3.2`, so a plugin written for the coming release loads on its development builds. The
commit a build names (`3.2.0-dev+abc1234`) is left out.

A plugin that needs another LBD is listed, not loaded: "lbd-fit 1.2.0 needs LBD >=3.3; this is
LBD 3.2.0. Use an LBD that fits, or a version of the plugin made for this LBD."

```python
from lbd.plugins.version import fits, requires_lbd_problem

print(fits(">=3.2", "3.2.0-dev"))        # True: a development build counts as 3.2.0
print(fits("~=3.2.1", "3.3.0"))           # False
print(requires_lbd_problem("lbd-fit 1.2.0", ">=3.3", "3.2.0"))
```

## `Requires-Python`

The Python a plugin needs, from its `pyproject.toml` (`requires-python`). In the installed app it
is the app's own Python; a plugin that needs another is listed with the reason.
