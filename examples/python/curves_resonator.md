1. *Mock data, saved.* `S21` has one row per power and one column per frequency, kept in Hz:
   files store base units, and the plot picks a readable prefix. Saving and reading files is
   shown in [Save and read a measurement](tasks/save-and-read.md).
2. *Plot it.* [`lp.plot`][lbd.plot.plot] draws a file or a `Dataset` the way the viewer does:
   `"curve"` with `series="power"` gives one curve per power, and `complex="db"` shows
   20·log₁₀|S₂₁|. The legend names each curve.
3. *Override the style for this figure.* The `style` dict changes only what it names, on top of
   the default style. Here it fixes the frequency to MHz
   ([fixed unit prefixes](../styles/scales-and-units.md)), and with matplotlib's own setting
   `legend.loc` in `rcparams` it moves the legend to the empty corner. Every matplotlib setting
   goes in `rcparams` by its rcParams name, as in a `matplotlibrc` file. [`lp.save`][lbd.plot.save]
   writes the figure at its exact size.
4. *From another language* the same settings go into the file (its saved view and style), so
   LBD Viewer and `lp.plot("sweep.lbd")` draw this figure from the file alone.

### Change it

- Only one power: `series="none", index={"power": -1}` (the last one).
- The phase instead: `complex="phase_deg"`.
