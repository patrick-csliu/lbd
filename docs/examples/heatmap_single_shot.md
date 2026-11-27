# Heat map: single-shot qubit readout with the two states marked

!!! info "Drawing from code is Python only"
    The code below draws with `lbd.plot`, LBD's Python module. From another language, save the data in an `.lbd` file (as the other tabs do) and open it in LBD Viewer, which draws the same figure.

A 2-D histogram of many single-shot I/Q measurements. Annotations mark the centre of each state,
a 2σ circle around it, and the threshold between them.

Figure
:   a heat map of counts in the I/Q plane, with markers, labels, circles and a threshold line.

Code
:   annotations: an Axes method with args and kwargs, a patch, text at a fixed place in the plot.

=== "Python"

    <!-- no-check -->
    ```python title="heatmap_single_shot.py"
    --8<-- "examples/python/heatmap_single_shot.py:13:62"
    ```

=== "MATLAB"

    The same data, with the figure's settings saved in the file: LBD Viewer, or `lp.plot("single_shot.lbd")` in Python, draws the figure below from it.

    ```matlab title="heatmap_single_shot.m"
    --8<-- "examples/matlab/heatmap_single_shot.m:2:40"
    ```

=== "Julia"

    The same data, with the figure's settings saved in the file: LBD Viewer, or `lp.plot("single_shot.lbd")` in Python, draws the figure below from it.

    ```julia title="heatmap_single_shot.jl"
    --8<-- "examples/julia/heatmap_single_shot.jl:2:45"
    ```

## Result

![Heat map: single-shot qubit readout with the two states marked](img/heatmap_single_shot.png)

## How it works

--8<-- "examples/python/heatmap_single_shot.md"

Functions used: [`lbd.Dataset`][lbd.Dataset], [`lp.plot`][lbd.plot.plot], [`lp.save`][lbd.plot.save]

Functions used ([MATLAB reference](../reference/matlab.md)): `lbd.Dataset`, `Plot`, `Style`, `save`

Functions used ([Julia reference](../reference/julia.md)): `LBD.Dataset`, `d.plot`, `d.style`, `LBD.save`

<small>To run it, copy the code into a file and run it in an empty folder: it writes its figure
and files there. This page is made from `examples/*/heatmap_single_shot.*` by `scripts/make_gallery.py`.</small>
