# Statistics and other computed plots: mean ± standard deviation and a histogram

Figures draw the stored numbers. A statistic (a mean with error bars, a histogram) is computed from
them: Explore shows these while you look at the data; for a figure, compute them with numpy and
draw them with matplotlib, in LBD's style. Here: a value measured 200 times at each of 12 settings.

- **Figure:** two panels, (a) the mean with one standard deviation as error bars, (b) a histogram at one setting.
- **Code:** lbd.load, numpy mean / std / histogram; lp.subplots and lp.use for the style; ax.errorbar, ax.stairs; lp.save.

<!-- no-check -->
```python title="statistics_computed.py"
--8<-- "examples/python/statistics_computed.py:13:48"
```

## Result

![Statistics and other computed plots: mean ± standard deviation and a histogram](img/statistics_computed.png)

## How it works

--8<-- "examples/python/statistics_computed.md"

**Functions used:** [`lbd.load`][lbd.load], [`lp.subplots`][lbd.plot.subplots], [`lp.use`][lbd.plot.use], [`lp.axis_label`][lbd.plot.axis_label], [`lp.save`][lbd.plot.save]

<small>To run it, copy the code into a file and run it with Python in an empty folder: it writes
its figure and files there. This page is made from `examples/python/statistics_computed.py` by `scripts/make_gallery.py`.</small>
