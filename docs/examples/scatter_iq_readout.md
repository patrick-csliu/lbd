# Scatter: single-shot readout in the I/Q plane

!!! info "Drawing from code is Python only"
    The code below draws with `lbd.plot`, LBD's Python module. From another language, save the data in an `.lbd` file (as the other tabs do) and open it in LBD Viewer, which draws the same figure.

Every single-shot measurement of a qubit is one point in the I/Q plane. Prepared in |0⟩ or in
|1⟩, the points form two clouds; colouring them by the prepared state shows how well they separate.

Figure
:   a scatter plot of I against Q, one colour per prepared state, named in the legend.

Code
:   plot a Dataset in memory; colour points by an axis (a legend for a short axis); override the style for one figure.

=== "Python"

    <!-- no-check -->
    ```python title="scatter_iq_readout.py"
    --8<-- "examples/python/scatter_iq_readout.py:13:42"
    ```

=== "MATLAB"

    The same data, with the figure's settings saved in the file: LBD Viewer, or `lp.plot("readout.lbd")` in Python, draws the figure below from it.

    ```matlab title="scatter_iq_readout.m"
    --8<-- "examples/matlab/scatter_iq_readout.m:2:21"
    ```

=== "Julia"

    The same data, with the figure's settings saved in the file: LBD Viewer, or `lp.plot("readout.lbd")` in Python, draws the figure below from it.

    ```julia title="scatter_iq_readout.jl"
    --8<-- "examples/julia/scatter_iq_readout.jl:2:24"
    ```

## Result

![Scatter: single-shot readout in the I/Q plane](img/scatter_iq_readout.png)

## How it works

--8<-- "examples/python/scatter_iq_readout.md"

Functions used: [`lbd.Dataset`][lbd.Dataset], [`lp.plot`][lbd.plot.plot], [`lp.save`][lbd.plot.save]

Functions used ([MATLAB reference](../reference/matlab.md)): `lbd.Dataset`, `Plot`, `Style`, `save`

Functions used ([Julia reference](../reference/julia.md)): `LBD.Dataset`, `d.plot`, `d.style`, `LBD.save`

<small>To run it, copy the code into a file and run it in an empty folder: it writes its figure
and files there. This page is made from `examples/*/scatter_iq_readout.*` by `scripts/make_gallery.py`.</small>
