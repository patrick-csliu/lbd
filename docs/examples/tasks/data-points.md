---
# Help search (plan 25): a task example ranks below the guide page that explains the same words.
search:
  boost: 0.5
---
# Vectors and matrices as data points

A vector or a matrix at each point of a measurement, in every language.

=== "Python"

    ```python title="data_points.py"
    --8<-- "examples/python/data_points.py:11:29"
    ```

    ```text title="It prints"
    --8<-- "docs/examples/output/data_points.txt"
    ```

    Functions used: [`lbd.Dataset.add_value`][lbd.Dataset.add_value], [`lbd.Value`][lbd.Value]

=== "MATLAB"

    ```matlab title="data_points.m"
    --8<-- "examples/matlab/data_points.m:2:19"
    ```

    ```text title="It prints"
    --8<-- "docs/examples/output/data_points.matlab.txt"
    ```

    Functions used ([MATLAB reference](../../reference/matlab.md)): `addValue (Shape`, `Elements)`

=== "Julia"

    ```julia title="data_points.jl"
    --8<-- "examples/julia/data_points.jl:2:21"
    ```

    ```text title="It prints"
    --8<-- "docs/examples/output/data_points.julia.txt"
    ```

    Functions used ([Julia reference](../../reference/julia.md)): `add_value! (shape`, `elements)`

## How it works

--8<-- "examples/python/data_points.md"

<small>Each tab runs as it is, in an empty folder, and writes its files there. This page is made
from `examples/*/data_points.*` by `scripts/make_gallery.py`.</small>
