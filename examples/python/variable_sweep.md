1. *An axis group* holds axes whose points depend on each other, outer to inner: here the
   frequencies are chosen anew for each voltage, and their number changes.
2. *Write by coordinates.* A group's axis takes the coordinate itself, not an index; one `write`
   puts a whole row of frequencies under its voltage.
3. *Only what was measured is stored*: 15 points, not a 3 × 7 rectangle.
4. *Read it back* row by row (`rows`), or as a full rectangle with `NaN` in the gaps
   (`to_dense`), for code that needs one.

When to use a group rather than a grid: [Concepts](../../getting-started/concepts.md#grid-or-group).
