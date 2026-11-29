# A box around a region, saved with the file

!!! info "Drawing from code is Python only"
    The code below draws with `lbd.plot`, LBD's Python module. From another language, save the data in an `.lbd` file (as the other tabs do) and open it in LBD Viewer, which draws the same figure.

A power sweep of a resonator: above about −20 dBm the resonance moves. A box and a label mark
that region. The view, its style and the box are stored in the .lbd file, so the file opens the
same way in LBD Viewer and with lp.plot(path).

Figure
:   a heat map with a rectangle and a label.

Code
:   store the plot with the file (lbd.set_plot); redraw it from the file; export PDF, SVG and PNG.

=== "Python"

    <!-- no-check -->
    ```python title="box_power_sweep.py"
    --8<-- "examples/python/box_power_sweep.py:14:57"
    ```

=== "MATLAB"

    The same data, with the figure's settings saved in the file: LBD Viewer, or `lp.plot("power_sweep.lbd")` in Python, draws the figure below from it.

    ```matlab title="box_power_sweep.m"
    --8<-- "examples/matlab/box_power_sweep.m:2:21"
    ```

=== "Julia"

    The same data, with the figure's settings saved in the file: LBD Viewer, or `lp.plot("power_sweep.lbd")` in Python, draws the figure below from it.

    ```julia title="box_power_sweep.jl"
    --8<-- "examples/julia/box_power_sweep.jl:2:25"
    ```

## Result

![A box around a region, saved with the file](img/box_power_sweep.png)

<!-- no-check -->
```text title="Printed output"
--8<-- "docs/examples/output/box_power_sweep.txt"
```

## How it works

--8<-- "examples/python/box_power_sweep.md"

Functions used: [`lbd.Dataset`][lbd.Dataset], [`lbd.set_plot`][lbd.set_plot], [`lbd.load`][lbd.load], [`lp.plot`][lbd.plot.plot], [`lp.save`][lbd.plot.save]

Functions used ([MATLAB reference](../reference/matlab.md)): `lbd.Dataset`, `Plot`, `Style`, `save`

Functions used ([Julia reference](../reference/julia.md)): `LBD.Dataset`, `d.plot`, `d.style`, `LBD.save`

<small>To run it, copy the code into a file and run it in an empty folder: it writes its figure
and files there. This page is made from `examples/*/box_power_sweep.*` by `scripts/make_gallery.py`.</small>
