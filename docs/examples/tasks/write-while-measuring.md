---
# Help search (plan 25): a task example ranks below the guide page that explains the same words.
search:
  boost: 0.5
---
# Write while measuring

Write one point at a time while measuring, then recover a stopped file, in every language.

=== "Python"

    ```python title="write_while_measuring.py"
    --8<-- "examples/python/write_while_measuring.py:11:47"
    ```

    ```text title="It prints"
    --8<-- "docs/examples/output/write_while_measuring.txt"
    ```

    Functions used: [`lbd.Writer`][lbd.Writer], [`lbd.Writer.write`][lbd.Writer.write], [`lbd.writing_status`][lbd.writing_status], [`lbd.recover`][lbd.recover], [`lbd.load`][lbd.load]

=== "MATLAB"

    ```matlab title="write_while_measuring.m"
    --8<-- "examples/matlab/write_while_measuring.m:2:33"
    ```

    ```text title="It prints"
    --8<-- "docs/examples/output/write_while_measuring.matlab.txt"
    ```

    Functions used ([MATLAB reference](../../reference/matlab.md)): `lbd.Writer`, `addAxis`, `addValue`, `write`, `close`, `abort`, `lbd.writingStatus`, `lbd.recover`, `lbd.load`

=== "Julia"

    ```julia title="write_while_measuring.jl"
    --8<-- "examples/julia/write_while_measuring.jl:2:33"
    ```

    ```text title="It prints"
    --8<-- "docs/examples/output/write_while_measuring.julia.txt"
    ```

    Functions used ([Julia reference](../../reference/julia.md)): `LBD.Writer`, `add_axis!`, `add_value!`, `write!`, `writing_status`, `recover`, `LBD.load`

## How it works

--8<-- "examples/python/write_while_measuring.md"

<small>Each tab runs as it is, in an empty folder, and writes its files there. This page is made
from `examples/*/write_while_measuring.*` by `scripts/make_gallery.py`.</small>
