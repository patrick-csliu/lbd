---
# Help search (plan 25): a task example ranks below the guide page that explains the same words.
search:
  boost: 0.5
---
# Save and read a measurement

Axes with units, a value and metadata: save them as an .lbd file and read it back, in every language.

=== "Python"

    ```python title="save_and_read.py"
    --8<-- "examples/python/save_and_read.py:11:35"
    ```

    ```text title="It prints"
    --8<-- "docs/examples/output/save_and_read.txt"
    ```

    Functions used: [`lbd.Dataset`][lbd.Dataset], [`lbd.Dataset.add_axis`][lbd.Dataset.add_axis], [`lbd.Dataset.add_value`][lbd.Dataset.add_value], [`lbd.Dataset.save`][lbd.Dataset.save], [`lbd.info`][lbd.info], [`lbd.load`][lbd.load]

=== "MATLAB"

    ```matlab title="save_and_read.m"
    --8<-- "examples/matlab/save_and_read.m:2:24"
    ```

    ```text title="It prints"
    --8<-- "docs/examples/output/save_and_read.matlab.txt"
    ```

    Functions used ([MATLAB reference](../../reference/matlab.md)): `lbd.Dataset`, `addAxis`, `addValue`, `save`, `lbd.info`, `lbd.load`

=== "Julia"

    ```julia title="save_and_read.jl"
    --8<-- "examples/julia/save_and_read.jl:2:24"
    ```

    ```text title="It prints"
    --8<-- "docs/examples/output/save_and_read.julia.txt"
    ```

    Functions used ([Julia reference](../../reference/julia.md)): `LBD.Dataset`, `add_axis!`, `add_value!`, `LBD.save`, `LBD.info`, `LBD.load`

## How it works

--8<-- "examples/python/save_and_read.md"

<small>Each tab runs as it is, in an empty folder, and writes its files there. This page is made
from `examples/*/save_and_read.*` by `scripts/make_gallery.py`.</small>
