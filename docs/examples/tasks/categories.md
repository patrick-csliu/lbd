---
# Help search (plan 25): a task example ranks below the guide page that explains the same words.
search:
  boost: 0.5
---
# Categories and named positions

Values with names instead of numbers on an axis, in every language.

=== "Python"

    ```python title="categories.py"
    --8<-- "examples/python/categories.py:11:28"
    ```

    ```text title="It prints"
    --8<-- "docs/examples/output/categories.txt"
    ```

    Functions used: [`lbd.Dataset.add_axis`][lbd.Dataset.add_axis], [`lbd.Dataset.add_value`][lbd.Dataset.add_value], [`lbd.Axis`][lbd.Axis], [`lbd.Value`][lbd.Value]

=== "MATLAB"

    ```matlab title="categories.m"
    --8<-- "examples/matlab/categories.m:2:17"
    ```

    ```text title="It prints"
    --8<-- "docs/examples/output/categories.matlab.txt"
    ```

    Functions used ([MATLAB reference](../../reference/matlab.md)): `addAxis (Elements)`, `addValue (Categories)`

=== "Julia"

    ```julia title="categories.jl"
    --8<-- "examples/julia/categories.jl:2:18"
    ```

    ```text title="It prints"
    --8<-- "docs/examples/output/categories.julia.txt"
    ```

    Functions used ([Julia reference](../../reference/julia.md)): `add_axis! (elements)`, `add_value! (categories)`

## How it works

--8<-- "examples/python/categories.md"

<small>Each tab runs as it is, in an empty folder, and writes its files there. This page is made
from `examples/*/categories.*` by `scripts/make_gallery.py`.</small>
