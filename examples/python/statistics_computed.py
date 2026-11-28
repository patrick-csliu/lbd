"""Statistics and other computed plots: mean ± standard deviation and a histogram

Figures draw the stored numbers. A statistic (a mean with error bars, a histogram) is computed from
them: Explore shows these while you look at the data; for a figure, compute them with numpy and
draw them with matplotlib, in LBD's style. Here: a value measured 200 times at each of 12 settings.

Section: gallery
Figure: two panels, (a) the mean with one standard deviation as error bars, (b) a histogram at one setting.
Code: lbd.load, numpy mean / std / histogram; lp.subplots and lp.use for the style; ax.errorbar, ax.stairs; lp.save.
Tasks: Statistics and computed plots (mean ± std, histogram); Combine panels with a shared axis
Uses: lbd.load, lbd.plot.subplots, lbd.plot.use, lbd.plot.axis_label, lbd.plot.save
"""

import numpy as np

import lbd
import lbd.plot as lp

# ---- mock data for the example: 200 repeated measurements at each of 12 settings ----
rng = np.random.default_rng(7)
setting = np.linspace(0, 1, 12)
signal = 0.2 + 0.6 * setting ** 2
d = lbd.Dataset("repeated")
d.add_axis("setting", setting, unit="V", label="Setting")
d.add_axis("repeat", np.arange(200), label="Repeat")
d.add_value("signal", signal[:, None] + rng.normal(0, 0.05, (12, 200)), axes=["setting", "repeat"], unit="V", label="Signal")
d.save("repeated.lbd")

# ---- read it back and compute what the figure shows ----
d = lbd.load("repeated.lbd")
x = d.axes["setting"].data
y = d.values["signal"].data                                     # shape (setting, repeat)
mean = np.nanmean(y, axis=1)                                    # over the repeats; missing points left out
std = np.nanstd(y, axis=1, ddof=1)                              # one standard deviation (N − 1)
k = 8                                                           # the setting whose histogram is shown
counts, edges = np.histogram(y[k], bins=25)

fig, (left, right) = lp.subplots(1, 2, figsize=(170 / 25.4, 64 / 25.4))   # two panels, 170 × 64 mm
with lp.use():
    left.errorbar(x, mean, yerr=std, marker="o", capsize=2)
    left.set_xlabel(lp.axis_label("Setting", "V"))
    left.set_ylabel(lp.axis_label("Signal", "V"))
    left.set_title("(a) mean ± std", loc="left")
    right.stairs(counts, edges, fill=True, alpha=0.3, color="C1")      # one colour: the fill, then its outline
    right.stairs(counts, edges, color="C1")
    right.set_xlabel(lp.axis_label("Signal", "V"))
    right.set_ylabel("Count")
    right.set_title(f"(b) at {x[k]:.2f} V", loc="left")
lp.save(fig, "statistics_computed.png")
