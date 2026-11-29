---
# Help search (plan 25): a task example ranks below the guide page that explains the same words.
search:
  boost: 0.5
---
# Many files: a summary table

Read many files and gather one table of their settings and results, in every language.

=== "Python"

    ```python title="summary_table.py"
    --8<-- "examples/python/summary_table.py:11:32"
    ```

    ```text title="It prints"
    --8<-- "docs/examples/output/summary_table.txt"
    ```

    Functions used: [`lbd.info`][lbd.info]

=== "MATLAB"

    ```matlab title="summary_table.m"
    --8<-- "examples/matlab/summary_table.m:2:21"
    ```

    ```text title="It prints"
    --8<-- "docs/examples/output/summary_table.matlab.txt"
    ```

    Functions used ([MATLAB reference](../../reference/matlab.md)): `lbd.info`

=== "Julia"

    ```julia title="summary_table.jl"
    --8<-- "examples/julia/summary_table.jl:2:20"
    ```

    ```text title="It prints"
    --8<-- "docs/examples/output/summary_table.julia.txt"
    ```

    Functions used ([Julia reference](../../reference/julia.md)): `LBD.info`

## How it works

--8<-- "examples/python/summary_table.md"

<small>Each tab runs as it is, in an empty folder, and writes its files there. This page is made
from `examples/*/summary_table.*` by `scripts/make_gallery.py`.</small>
