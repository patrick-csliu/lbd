---
# Help search (plan 25): a task example ranks below the guide page that explains the same words.
search:
  boost: 0.5
---
# A variable sweep

An axis whose points are chosen anew for each point of another, in every language.

=== "Python"

    ```python title="variable_sweep.py"
    --8<-- "examples/python/variable_sweep.py:11:31"
    ```

    ```text title="It prints"
    --8<-- "docs/examples/output/variable_sweep.txt"
    ```

    Functions used: [`lbd.Dataset.add_group`][lbd.Dataset.add_group], [`lbd.Dataset.add_axis`][lbd.Dataset.add_axis], [`lbd.Dataset.write`][lbd.Dataset.write], [`lbd.Dataset.rows`][lbd.Dataset.rows], [`lbd.Dataset.to_dense`][lbd.Dataset.to_dense]

=== "MATLAB"

    ```matlab title="variable_sweep.m"
    --8<-- "examples/matlab/variable_sweep.m:2:24"
    ```

    ```text title="It prints"
    --8<-- "docs/examples/output/variable_sweep.matlab.txt"
    ```

    Functions used ([MATLAB reference](../../reference/matlab.md)): `addGroup`, `addAxis`, `addValue`, `write`, `rows`, `toDense`

=== "Julia"

    ```julia title="variable_sweep.jl"
    --8<-- "examples/julia/variable_sweep.jl:2:22"
    ```

    ```text title="It prints"
    --8<-- "docs/examples/output/variable_sweep.julia.txt"
    ```

    Functions used ([Julia reference](../../reference/julia.md)): `add_group!`, `add_axis!`, `add_value!`, `write!`, `rows`, `to_dense`

## How it works

--8<-- "examples/python/variable_sweep.md"

<small>Each tab runs as it is, in an empty folder, and writes its files there. This page is made
from `examples/*/variable_sweep.*` by `scripts/make_gallery.py`.</small>
