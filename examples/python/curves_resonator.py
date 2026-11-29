"""Curves: a resonator measured at several powers

One curve per drive power, with the frequency in MHz and the legend in the empty corner.

Section: gallery
Figure: |S21| in dB against frequency, one curve per power.
Code: plot a file as curves, one per point of an axis; change the style for one figure.
Tasks: Plot a file like the viewer; Fix a unit prefix (MHz, mV, …); Override the style for one figure
Uses: lbd.Dataset, lbd.plot.plot, lbd.plot.save
"""

import numpy as np

import lbd
import lbd.plot as lp

# ---- mock data for the example: S21(power, freq) of a resonator ----
power = np.arange(-60.0, 1.0, 20.0)                     # dBm
freq = np.linspace(6.984e9, 7.006e9, 441)               # Hz: store base units, prefixes come later
f0 = 7.0e9 - 2e6 * ((power[:, None] + 60) / 60) ** 2    # the resonance shifts at high power
s21 = 1 - 0.9 / (1 + 2j * (freq - f0) / 1e6)

d = lbd.Dataset(title="Resonator R7 power sweep")
d.add_axis("power", power, unit="dBm", label="Power")
d.add_axis("freq", freq, unit="Hz", label="Frequency")
d.add_value("S21", s21, axes=["power", "freq"], label="$S_{21}$")   # complex data is fine
d.save("sweep.lbd")

# ---- plot: one curve per power, |S21| in dB ----
# Style changes for this figure: frequency always in MHz, and the legend where the plot is empty.
style = {
    "quantities": {"freq": {"prefix": "M"}},        # LBD's own: the unit prefix of a quantity
    "rcparams": {"legend.loc": "lower left"},       # matplotlib's own setting, by its rcParams name
}
fig = lp.plot("sweep.lbd", "curve", "S21", complex="db", series="power", style=style)
lp.save(fig, "curves_resonator.png", style=style)
