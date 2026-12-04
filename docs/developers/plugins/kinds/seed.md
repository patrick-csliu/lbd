---
search:
  boost: 0.3
---
# Random numbers: the seed

A contribution that uses random numbers declares `random = true` (an operation or an analysis)
and takes them from `ctx.rng`, a `numpy.random.Generator`. LBD chooses its seed, or takes the one
asked for, and hands it back with the result, so the same data, parameters and seed give the same
numbers again.

```toml
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/lbd-plugin.toml:add_noise"
```

```python
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/long_work.py:add_noise"
```

- `ctx.seed`: the seed (a whole number from 0 to 2^53 − 1). `ctx.rng` is
  `numpy.random.default_rng(ctx.seed)`, made on first use.
- Without `random = true`, `ctx.rng` raises an error saying so, and a seed asked for is refused.
- A page's call may ask for a seed with `"seed"` in its arguments (when no parameter is named
  `seed`); its answer has `seed` beside `value`.

Use only `ctx.rng` for random numbers: `numpy.random` or `random` without a seed give other
numbers each time, and LBD can't record them.
