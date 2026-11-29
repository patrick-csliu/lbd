# Curves: a resonator measured at several powers

!!! info "Drawing from code is Python only"
    The code below draws with `lbd.plot`, LBD's Python module. From another language, save the data in an `.lbd` file (as the other tabs do) and open it in LBD Viewer, which draws the same figure.

One curve per drive power, with the frequency in MHz and the legend in the empty corner.

Figure
:   |S21| in dB against frequency, one curve per power.

Code
:   plot a file as curves, one per point of an axis; change the style for one figure.

=== "Python"

    <!-- no-check -->
    ```python title="curves_resonator.py"
    --8<-- "examples/python/curves_resonator.py:12:36"
    ```

=== "MATLAB"

    The same data, with the figure's settings saved in the file: LBD Viewer, or `lp.plot("sweep.lbd")` in Python, draws the figure below from it.

    ```matlab title="curves_resonator.m"
    --8<-- "examples/matlab/curves_resonator.m:2:17"
    ```

=== "Julia"

    The same data, with the figure's settings saved in the file: LBD Viewer, or `lp.plot("sweep.lbd")` in Python, draws the figure below from it.

    ```julia title="curves_resonator.jl"
    --8<-- "examples/julia/curves_resonator.jl:2:19"
    ```

## Result

![Curves: a resonator measured at several powers](img/curves_resonator.png)

## How it works

--8<-- "examples/python/curves_resonator.md"

Functions used: [`lbd.Dataset`][lbd.Dataset], [`lp.plot`][lbd.plot.plot], [`lp.save`][lbd.plot.save]

Functions used ([MATLAB reference](../reference/matlab.md)): `lbd.Dataset`, `Plot`, `Style`, `save`

Functions used ([Julia reference](../reference/julia.md)): `LBD.Dataset`, `d.plot`, `d.style`, `LBD.save`

<small>To run it, copy the code into a file and run it in an empty folder: it writes its figure
and files there. This page is made from `examples/*/curves_resonator.*` by `scripts/make_gallery.py`.</small>
