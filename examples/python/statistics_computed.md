1. *Mock data.* A value measured 200 times (`repeat`) at each of 12 settings, saved and read back.
2. *Compute.* [`lbd.load`][lbd.load] gives the stored numbers; numpy does the statistics:
   `np.nanmean` and `np.nanstd` over the repeats (`axis=1`; `ddof=1` divides by N − 1, missing
   points left out), `np.histogram` for one setting's spread.
3. *Draw in the house style.* [`lp.subplots`][lbd.plot.subplots] makes the figure, here 170 × 64 mm
   (`figsize` in inches, as in matplotlib); inside `with lp.use():` matplotlib draws with the style's fonts, lines and colours.
   `ax.errorbar` draws the mean with one standard deviation, `ax.stairs` the histogram (filled,
   then its outline).
4. *Labels and saving.* [`lp.axis_label`][lbd.plot.axis_label] writes "Signal (V)" in the style's
   unit format; [`lp.save`][lbd.plot.save] saves at the exact size.

### Why not `lp.plot`?

Figures — `lp.plot`, the Figure page and its exports — draw the stored
numbers, so the same file gives the same figure everywhere. Histograms, a statistic over many
points and its error bars are computed: Explore shows them while you look at the data (Plot
**Histogram**, Bars with **All**), and `lp.plot` refuses them with a message that points here.

### Change it

- The standard error instead: `std / np.sqrt(np.sum(~np.isnan(y), axis=1))`.
- The median and the spread between the 16th and 84th percentiles:
  `np.nanmedian(y, axis=1)`, `np.nanpercentile(y, [16, 84], axis=1)` (as `yerr`, the distances
  from the median).
- Error bars stored with the data (a value holding the uncertainties): read it with
  `d.values["signal_error"].data` and pass it as `yerr`.
- A histogram of every point: `np.histogram(y.ravel(), bins=50)`.
