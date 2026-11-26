---
# Help search (plan 25): a task example ranks below the guide page that explains the same words.
search:
  boost: 0.5
---
# Part of a large file

Read one row of a file too large for memory, in every language.

=== "Python"

    ```python title="large_file.py"
    --8<-- "examples/python/large_file.py:11:30"
    ```

    ```text title="It prints"
    --8<-- "docs/examples/output/large_file.txt"
    ```

    Functions used: [`lbd.open`][lbd.open], [`lbd.OnDisk`][lbd.OnDisk], [`lbd.Dataset.close`][lbd.Dataset.close]

=== "MATLAB"

    ```matlab title="large_file.m"
    --8<-- "examples/matlab/large_file.m:2:17"
    ```

    ```text title="It prints"
    --8<-- "docs/examples/output/large_file.matlab.txt"
    ```

    Functions used ([MATLAB reference](../../reference/matlab.md)): `lbd.open`, `lbd.OnDisk`, `close`

=== "Julia"

    ```julia title="large_file.jl"
    --8<-- "examples/julia/large_file.jl:2:20"
    ```

    ```text title="It prints"
    --8<-- "docs/examples/output/large_file.julia.txt"
    ```

    Functions used ([Julia reference](../../reference/julia.md)): `LBD.open`, `LBD.OnDisk`

## How it works

--8<-- "examples/python/large_file.md"

<small>Each tab runs as it is, in an empty folder, and writes its files there. This page is made
from `examples/*/large_file.*` by `scripts/make_gallery.py`.</small>
