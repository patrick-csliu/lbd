---
search:
  boost: 0.3
---
# Random numbers: the seed

A contribution that uses random numbers declares `random = true` (an operation or an analysis)
and takes them from `ctx.rng`, a `numpy.random.Generator`. LBD chooses its seed, or takes the one
asked for, and hands it back with the result, so the same data, parameters and seed give the same
numbers again.

(The manifest parts and code included on this page from LBD's test plugin or an example are shown
on the docs site, `uv run mkdocs serve`, not in this page's source.)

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

Where LBD records the seed, so the same numbers come back:

- An operation in Explore: its step in the panel's operations keeps a `seed`, chosen when the
  step is added (the row shows it). The view remembers the step with it, so the plot is drawn with
  the same numbers whenever it is drawn again; an analysis's **Save as .lbd** keeps the step, seed
  included, in `steps` ([Where a file came from](../derived-from.md)). A step without a seed (written
  by hand) isn't run: its row says so.
- An analysis: each run has one seed, shown beside the results' progress. A run row by row
  (`per_trace = true`) gives each row its own seed made from it, so the rows' random numbers are
  independent of each other: the seed of the trace at place `k` of the data analysed is
  `numpy.random.SeedSequence([seed, k])`'s first 64-bit number shifted right by 11 bits (a whole
  number below 2^53); a run over all traces at once uses the run's seed. **Save as .lbd** writes
  the run's seed as `derived_from.seed` and in the analysis's step, and each row's in the step's
  `rows` ([Where a file came from](../derived-from.md)).

Only operations and analyses declare `random = true`; the other kinds have no `random` key (an
unknown key is refused) and no `ctx.rng`.

Use only `ctx.rng` for random numbers: `numpy.random` or `random` without a seed give other
numbers each time, and LBD can't record them.

`examples/plugins/lbd-fit` in LBD's repository uses `ctx.rng` in an analysis: with **Refits for
the errors**, the errors of a fit's parameters are the spread of fits of the trace's points drawn
again at random, so the same seed gives the same errors (see [Analyses](analyses.md#in-an-example-plugin)).
