# Quick start

A tutorial: your first file from start to figure, in about 25 minutes: write a measurement from your own
program, explore it in LBD Viewer, find it in the Library, save a view, export a figure, and draw
the same figure from Python.

Before you start, [install](install.md) LBD Viewer and the [module for your language](language-modules.md),
and answer the [first start](first-start.md)'s questions.

## 1. Write a file (5 min)

An `.lbd` file holds a measurement as:

- axes: what you swept, here a voltage and a frequency;
- values: what you measured on those axes, here a signal at every voltage and frequency.

Pick your language. The tabs on every page switch together.

=== "Python"

    ```python
    import numpy as np
    import lbd

    f = np.linspace(6.99e9, 7.01e9, 401)
    v = np.linspace(0, 1.2, 13)
    f0 = 7e9 - 1.5e6 * v ** 2                          # the dip moves down as the voltage rises
    signal = 1 - 0.8 / (1 + 2j * (f[None, :] - f0[:, None]) / 0.6e6)

    d = lbd.Dataset(title="Voltage sweep")
    d.add_axis("voltage", v, unit="V", label="Voltage")
    d.add_axis("freq", f, unit="Hz", label="Frequency")
    d.add_value("signal", signal, axes=["voltage", "freq"])   # shape (13, 401) = (voltage, freq)
    d.meta["temperature_K"] = 4.2
    d.save("sweep.lbd")
    ```

=== "MATLAB"

    ```matlab
    f = linspace(6.99e9, 7.01e9, 401);
    v = linspace(0, 1.2, 13);
    f0 = 7e9 - 1.5e6 * v.' .^ 2;                       % the dip moves down as the voltage rises
    signal = 1 - 0.8 ./ (1 + 2i * (f - f0) / 0.6e6);

    d = lbd.Dataset("Voltage sweep");
    d.addAxis("voltage", v, Unit="V", Label="Voltage");
    d.addAxis("freq", f, Unit="Hz", Label="Frequency");
    d.addValue("signal", signal, ["voltage" "freq"]);  % size 13 x 401 = (voltage, freq)
    d.Meta.temperature_K = 4.2;
    d.save("sweep.lbd");
    ```

=== "Julia"

    ```julia
    using LBD

    f = collect(range(6.99e9, 7.01e9, 401))
    v = collect(range(0, 1.2, 13))
    f0 = 7e9 .- 1.5e6 .* v .^ 2                        # the dip moves down as the voltage rises
    signal = 1 .- 0.8 ./ (1 .+ 2im .* (f' .- f0) ./ 0.6e6)

    d = Dataset("Voltage sweep")
    add_axis!(d, "voltage", v; unit="V", label="Voltage")
    add_axis!(d, "freq", f; unit="Hz", label="Frequency")
    add_value!(d, "signal", signal, ["voltage", "freq"])  # size (13, 401) = (voltage, freq)
    d.meta["temperature_K"] = 4.2
    LBD.save("sweep.lbd", d)
    ```

The axes are listed in the order of your array's dimensions, so the same file reads back with
the same shape in every language. `meta` holds anything else worth keeping, here the
temperature. [Concepts](concepts.md) has the types, names and units.

## 2. Open the file in Explore (3 min)

Add the folder that holds `sweep.lbd` in the Library (**+ Add folder** under **Folders**), or
double-click the file. It opens in **Explore**, where you zoom in and read values:

![sweep.lbd in Explore](img/quickstart-explore.png)

1. The plot controls: what to plot and how.
2. The plot: `signal` has two swept axes, so it starts as a map over voltage and frequency. Click
   on it for a cursor that reads the stored values ([Explore](../viewer/explore.md)).
3. **Open in Figure**: makes a figure of this plot.

Press **Open in Figure**. A window asks what goes with it: the data always, your zoom only when
ticked, the looks never (the figure's style decides). Press **Open in Figure** again:

![sweep.lbd on the Figure page](img/quickstart-open.png)

1. The file, in the Files sidebar.
2. The plot controls of the Figure page.
3. The figure, in the shared style: |signal| over voltage and frequency. The dark line is the
   dip, moving left as the voltage rises. Units are scaled for you: the frequency axis reads
   *Frequency (GHz)*.

Under the figure, the View line says where the plot settings come from (*automatic*, *saved in
the file* or *from Explore*); **Look:** names the style the figure is drawn with.

## 3. Find it in the Library (2 min)

Click **Library** in the top bar. `sweep.lbd` is in the list, with its title *Voltage sweep*;
click it, and the right side shows a preview of its data, its metadata and its labels. Under
**Tags**, **+ Add**, type a tag such as `first-try` and press Enter: the left side now lists the
tag, and a click on it shows every file with it. The tag is written into the file too
([Library](../viewer/library.md), [Labels](../viewer/labels.md)).

## 4. Change the plot (3 min)

Back on the **Figure** page:

![Curves, one per voltage, in dB](img/quickstart-curves.png)

1. **Plot** → *Curves*.
2. **One curve per** → *Voltage*: one curve per voltage, coloured from low (dark) to high
   (yellow).
3. **Complex values** → *Magnitude (dB)*.

To look at one voltage only, choose **One curve per** → *(one curve)*. A slider then picks the
voltage, or you type it, such as `0.6`. Every control is explained in
[Figure](../viewer/plotting.md).

## 5. Save the view and export (2 min)

![Save this view and Export](img/quickstart-save.png){ width="560" }

1. **Save view** stores your plot settings and the style inside `sweep.lbd`. From now on it opens
   like this, for anyone, on any computer. The data is never changed.
2. Export **PDF** saves the figure at its real size: 85 mm × 64 mm, 10 pt text, fonts embedded,
   ready for a journal column. PNG, SVG and JPG work the same way.

More in [Saving views and exporting](../viewer/saving-and-exporting.md).

## 6. Make every figure match (2 min)

The size, fonts, frame, ticks and colours come from a preset. Make your own on the **Styles**
page (top bar) and click **Make default**: new figures, in the viewer and in Python, use it. A
file with a saved view keeps its saved look; the Styles page offers to update the files saved
with a preset when you change it (**Choose files…**). See [Styles](../viewer/styles-page.md) and
[How styles work](../styles/index.md).

## 7. The same figure from Python (5 min)

`lbd.plot` draws exactly what the viewer draws, with the same style:

```python
import lbd
import lbd.plot as lp

d = lbd.load("sweep.lbd")
fig = lp.plot(d)                      # the saved view (or the automatic one), as in the viewer
lp.save(fig, "sweep.pdf")
```

For a figure of your own, use the same style with matplotlib:

```python
import matplotlib.pyplot as plt
import lbd
import lbd.plot as lp

d = lbd.load("sweep.lbd")
with lp.use("default"):               # your preset's name, or a .lbd.json style file
    fig, ax = plt.subplots()
    f_ghz, f_unit = lp.prefix(d.axes["freq"].data, "Hz")
    ax.plot(f_ghz, abs(d["signal"].data[-1]))
    ax.set_xlabel(lp.axis_label("Frequency", f_unit))
    ax.set_ylabel(lp.axis_label("|signal|", ""))
    fig.savefig("my_figure.pdf")
```

From another language, open the file in LBD Viewer: it draws the same figure.

## Next

| I … | Go on with |
|---|---|
| write files from my programs | [Concepts](concepts.md), [Save and read a file](../programs/save-and-read.md), [Writing while measuring](writing-while-measuring.md) |
| look at data every day | [Library](../viewer/library.md), [Explore](../viewer/explore.md) |
| make figures for a paper | [Figure](../viewer/plotting.md), [How styles work](../styles/index.md) |
| set LBD up for a lab | [LBD for a lab](lab.md), [Several computers](several-computers.md) |
| want to know what's new | [What's new](../whats-new.md) |
| work on LBD itself | [Developers](../developers/index.md) |
