# Examples

Short programs that do one task each, in every language, and a gallery of figures with the code
that draws them.

Each example runs as it is in an empty folder and saves its `.lbd` files there: open that folder
in LBD Viewer's Library to look at them. (The repository's `examples/make_examples.py` writes a few
more sample files.)

!!! info "Drawing from code is Python only"
    The gallery's figures are drawn with `lbd.plot`, LBD's Python module. From another language, save the data in an `.lbd` file and open it in LBD Viewer, which draws the same figure.

## Find an example by task

| I want to … | Example | Languages |
|---|---|---|
| Save a measurement and read it back | [Save and read a measurement](tasks/save-and-read.md) | Python, MATLAB, Julia |
| Record measurement settings (metadata) | [Save and read a measurement](tasks/save-and-read.md) | Python, MATLAB, Julia |
| Write while measuring, and recover a stopped file | [Write while measuring](tasks/write-while-measuring.md) | Python, MATLAB, Julia |
| Sweep one axis with points chosen per point of another (axis group) | [A variable sweep](tasks/variable-sweep.md) | Python, MATLAB, Julia |
| Read part of a file larger than memory | [Part of a large file](tasks/large-file.md) | Python, MATLAB, Julia |
| Add metadata, labels or a saved view to an existing file | [Change an existing file](tasks/change-a-file.md) | Python, MATLAB, Julia |
| Name an axis's positions, or what a value's numbers stand for (categories) | [Categories and named positions](tasks/categories.md) | Python, MATLAB, Julia |
| Store a vector or a matrix at each point (data points) | [Vectors and matrices as data points](tasks/data-points.md) | Python, MATLAB, Julia |
| Gather many files' settings into one table | [Many files: a summary table](tasks/summary-table.md) | Python, MATLAB, Julia |
| Plot a file like the viewer | [Curves](curves_resonator.md), [A box around a region, saved with the file](box_power_sweep.md) | Python, MATLAB, Julia |
| Plot data in memory (without a file) | [Heat map](heatmap_single_shot.md), [Scatter](scatter_iq_readout.md), [Two panels with a shared axis](subplots_wigner.md) | Python, MATLAB, Julia |
| Plot numpy arrays quickly | [Quick look](quick_look.md) | Python |
| Mark points, lines and regions (annotations) | [Heat map](heatmap_single_shot.md), [A box around a region, saved with the file](box_power_sweep.md) | Python, MATLAB, Julia |
| Store the plot with the file (saved view) | [A box around a region, saved with the file](box_power_sweep.md) | Python, MATLAB, Julia |
| Export PDF, SVG and PNG | [A box around a region, saved with the file](box_power_sweep.md) | Python, MATLAB, Julia |
| Fix a unit prefix (MHz, mV, …) | [Curves](curves_resonator.md), [Heat map](heatmap_single_shot.md), [Scatter](scatter_iq_readout.md), [A box around a region, saved with the file](box_power_sweep.md) | Python, MATLAB, Julia |
| Override the style for one figure | [Curves](curves_resonator.md), [Scatter](scatter_iq_readout.md), [Two panels with a shared axis](subplots_wigner.md) | Python, MATLAB, Julia |
| Your own matplotlib figure in the house style | [Two panels with a shared axis](subplots_wigner.md), [Log scale](logscale_noise.md) | Python |
| Combine panels with a shared axis | [Two panels with a shared axis](subplots_wigner.md), [Statistics and other computed plots](statistics_computed.md) | Python |
| Colour points by group with a legend | [Scatter](scatter_iq_readout.md) | Python, MATLAB, Julia |
| Log axes | [Log scale](logscale_noise.md) | Python |
| Make and share a style (preset, style file, .mplstyle) | [Styles](styles_and_presets.md), [Style gallery](style-gallery.md) | Python |
| Statistics and computed plots (mean ± std, histogram) | [Statistics and other computed plots](statistics_computed.md) | Python |

## Tasks

- [Save and read a measurement](tasks/save-and-read.md)
- [Write while measuring](tasks/write-while-measuring.md)
- [A variable sweep](tasks/variable-sweep.md)
- [Part of a large file](tasks/large-file.md)
- [Change an existing file](tasks/change-a-file.md)
- [Categories and named positions](tasks/categories.md)
- [Vectors and matrices as data points](tasks/data-points.md)
- [Many files: a summary table](tasks/summary-table.md)

## Gallery

<div class="grid cards" markdown>

-   [![Curves: a resonator measured at several powers](img/curves_resonator.png)](curves_resonator.md)

    [Curves: a resonator measured at several powers](curves_resonator.md)

    plot a file as curves, one per point of an axis; change the style for one figure.

-   [![Heat map: single-shot qubit readout with the two states marked](img/heatmap_single_shot.png)](heatmap_single_shot.md)

    [Heat map: single-shot qubit readout with the two states marked](heatmap_single_shot.md)

    annotations: an Axes method with args and kwargs, a patch, text at a fixed place in the plot.

-   [![Scatter: single-shot readout in the I/Q plane](img/scatter_iq_readout.png)](scatter_iq_readout.md)

    [Scatter: single-shot readout in the I/Q plane](scatter_iq_readout.md)

    plot a Dataset in memory; colour points by an axis (a legend for a short axis); override the style for one figure.

-   [![Two panels with a shared axis: a Wigner function and its projection](img/subplots_wigner.png)](subplots_wigner.md)

    [Two panels with a shared axis: a Wigner function and its projection](subplots_wigner.md)

    lp.subplots with a shared axis; lp.plot into one panel (ax=), your own matplotlib code in the other.

-   [![A box around a region, saved with the file](img/box_power_sweep.png)](box_power_sweep.md)

    [A box around a region, saved with the file](box_power_sweep.md)

    store the plot with the file (lbd.set_plot); redraw it from the file; export PDF, SVG and PNG.

-   [![Log scale: a noise spectrum in your own matplotlib code](img/logscale_noise.png)](logscale_noise.md)

    [Log scale: a noise spectrum in your own matplotlib code](logscale_noise.md)

    lp.use for the style, lp.axis_label for "Name (unit)", lp.prefix for a readable number, lp.save.

-   [![Statistics and other computed plots: mean ± standard deviation and a histogram](img/statistics_computed.png)](statistics_computed.md)

    [Statistics and other computed plots: mean ± standard deviation and a histogram](statistics_computed.md)

    lbd.load, numpy mean / std / histogram; lp.subplots and lp.use for the style; ax.errorbar, ax.stairs; lp.save.

-   [![Quick look: plot numpy arrays in one call](img/quick_look.png)](quick_look.md)

    [Quick look: plot numpy arrays in one call](quick_look.md)

    lp.quick with named curves (a dict), labels and units; base units get readable prefixes.

-   [![Styles: make a preset once, use it everywhere](img/styles_and_presets.png)](styles_and_presets.md)

    [Styles: make a preset once, use it everywhere](styles_and_presets.md)

    list and load styles, change settings, store a preset, a .lbd.json style file, an .mplstyle file.

</div>

## Style gallery

[One dataset in six looks](style-gallery.md), each with the style that draws it.

[![One dataset in six looks](img/styles_gallery_thesis.png){ width="360" }](style-gallery.md)
