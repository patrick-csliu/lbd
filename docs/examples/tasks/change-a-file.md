---
# Help search (plan 25): a task example ranks below the guide page that explains the same words.
search:
  boost: 0.5
---
# Change an existing file

Add metadata, labels and a saved view to a file without rewriting its data, in every language.

=== "Python"

    ```python title="change_a_file.py"
    --8<-- "examples/python/change_a_file.py:11:31"
    ```

    ```text title="It prints"
    --8<-- "docs/examples/output/change_a_file.txt"
    ```

    Functions used: [`lbd.open`][lbd.open], [`lbd.Dataset.save`][lbd.Dataset.save], [`lbd.set_labels`][lbd.set_labels], [`lbd.labels`][lbd.labels], [`lbd.info`][lbd.info]

=== "MATLAB"

    ```matlab title="change_a_file.m"
    --8<-- "examples/matlab/change_a_file.m:2:19"
    ```

    ```text title="It prints"
    --8<-- "docs/examples/output/change_a_file.matlab.txt"
    ```

    Functions used ([MATLAB reference](../../reference/matlab.md)): `lbd.open`, `save`, `lbd.setLabels`, `lbd.labels`, `lbd.info`

=== "Julia"

    ```julia title="change_a_file.jl"
    --8<-- "examples/julia/change_a_file.jl:2:21"
    ```

    ```text title="It prints"
    --8<-- "docs/examples/output/change_a_file.julia.txt"
    ```

    Functions used ([Julia reference](../../reference/julia.md)): `LBD.open`, `LBD.save`, `LBD.set_labels`, `LBD.labels`, `LBD.info`

## How it works

--8<-- "examples/python/change_a_file.md"

<small>Each tab runs as it is, in an empty folder, and writes its files there. This page is made
from `examples/*/change_a_file.*` by `scripts/make_gallery.py`.</small>
