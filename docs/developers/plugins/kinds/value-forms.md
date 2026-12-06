---
search:
  boost: 0.3
---
# Kinds: value forms

A value form is another way to show complex numbers, beside LBD's own (magnitude, dB, phase, Re,
Im …): it is listed in Explore's **Complex values**, after LBD's own, on the plot types it names.
Its numbers come from the plugin's own process. It is Explore's only: a figure is drawn the same
from any language, without plugins, so the Figure page doesn't list it.

## The manifest part

```toml
[[contributions.value_forms]]
name = "magnitude_squared"
title = "Demo |value|²"
function = "lbd_demo.explore_calls:magnitude_squared"
label = "|{label}|²"
unit = "{unit}²"
```

- `label`, `unit`: what the axis says, made from the value's own label and unit (`{label}`,
  `{unit}`; no other placeholder). `unit = ""`: no unit.
- `along = true`: a point's number depends on its whole trace (an unwrapped phase); LBD hands whole
  traces. Without it, any piece of the numbers may be handed.
- `offered_on`: the plot types it is offered on (default curves and maps, the ones Explore runs it on).

## The function

`function(z, *, axis) -> numbers`: `z` is an array of complex numbers, `axis` the one along the
traces' points (for `along = true`); it returns real numbers of the same shape:

```python
import numpy as np


def magnitude_squared(z: np.ndarray, *, axis: int = 0) -> np.ndarray:
    """|z|² of complex numbers (each number on its own: `axis` isn't needed)."""
    return np.abs(z) ** 2


print(magnitude_squared(np.array([[3 + 4j, 1j]]), axis=1))     # [[25.  1.]]
```

## What LBD does with it

- The panel's choice is `"<plugin id>:<name>"` (`complex` in the panel's plot settings), kept with
  the panel; its plugin and version are known from the list of value forms (`/api/places`).
- The call has 10 seconds. What it returns must be real numbers of the shape it was given;
  anything else is refused as the plugin's problem, said on the plot with **Show in Output**.
- A panel whose form's plugin is off or not installed shows the magnitude instead, and says so.
- An analysis that works on complex values as stored is told the form shown (`grid.form`); see
  [Analyses](analyses.md).

`examples/plugins/lbd-fit` in LBD's repository has this value form as a plugin would ship it,
titled **|value|² (magnitude squared)**: a fit needs real numbers, and this is one more form to fit
complex values in. (Included from the example: shown on the docs site, not in this page's source.)

```toml
--8<-- "examples/plugins/lbd-fit/src/lbd_fit/lbd-plugin.toml:magnitude_squared"
```

```python
--8<-- "examples/plugins/lbd-fit/src/lbd_fit/explore.py:magnitude_squared"
```
