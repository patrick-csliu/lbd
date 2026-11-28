"""Heat map: single-shot qubit readout with the two states marked

A 2-D histogram of many single-shot I/Q measurements. matplotlib calls mark the centre of each
state, a 2σ circle around it, and the threshold between them.

Section: gallery
Figure: a heat map of counts in the I/Q plane, with markers, labels, circles and a threshold line.
Code: calls: an Axes method with args and kwargs, a patch, text at a fixed place in the plot.
Tasks: Plot data in memory (without a file); Mark points, lines and regions (matplotlib calls); Fix a unit prefix (MHz, mV, …)
Uses: lbd.Dataset, lbd.plot.plot, lbd.plot.save
"""

import numpy as np

import lbd
import lbd.plot as lp

# ---- mock data for the example: 4000 shots, half in |0>, half in |1> (in mV) ----
u, x = np.zeros(8000), 1                            # pseudo-random numbers, made the same way in
for k in range(8000):                               # every language, so each tab makes the same data
    x = 48271 * x % 2147483647
    u[k] = x / 2147483647
r, a = np.sqrt(-2 * np.log(u[:4000])), 2 * np.pi * u[4000:]     # Box-Muller: normal noise
c0, c1, sigma = np.array([0.6, 0.2]), np.array([-0.1, 0.55]), 0.12
centre = np.where(np.arange(4000)[:, None] < 2000, c0, c1)
shots = centre + sigma * np.stack([r * np.cos(a), r * np.sin(a)], axis=1)   # (shot, I/Q)

bins = np.floor((shots + 0.5) / 0.02).astype(int)  # 80 × 80 bins of 0.02 mV from -0.5 mV
inside = np.all((bins >= 0) & (bins < 80), axis=1)
counts = np.zeros((80, 80))
np.add.at(counts, (bins[inside, 1], bins[inside, 0]), 1)       # rows: Q, columns: I
centres_mv = -0.5 + 0.02 * (np.arange(80) + 0.5)

d = lbd.Dataset(title="Single-shot readout")
d.add_axis("I", centres_mv * 1e-3, unit="V")        # stored in volts
d.add_axis("Q", centres_mv * 1e-3, unit="V")
d.add_value("counts", counts, axes=["Q", "I"], label="Counts")

# ---- calls: each is a matplotlib call on the plot, in the file's numbers (volts here) ----
mV = 1e-3                                           # the numbers above are in mV, the file holds V
s0, s1, radius = c0 * mV, c1 * mV, 2 * sigma * mV   # the two states' centres and a 2σ radius, in V
middle = (s0 + s1) / 2
slope = -(s1[0] - s0[0]) / (s1[1] - s0[1])          # the threshold is perpendicular to s0 -> s1
calls = [
    # ax.plot(x, y, ...): a cross at each centre
    {"method": "plot", "args": [[s0[0], s1[0]], [s0[1], s1[1]]],
     "kwargs": {"marker": "x", "ls": "", "color": "white"}},
    # ax.text(x, y, text, ...): the state labels
    {"method": "text", "args": [s0[0] + 0.05 * mV, s0[1] + 0.05 * mV, "$|0\\rangle$"], "kwargs": {"color": "white"}},
    {"method": "text", "args": [s1[0] + 0.05 * mV, s1[1] + 0.05 * mV, "$|1\\rangle$"], "kwargs": {"color": "white"}},
    # a patch is a shape from matplotlib.patches: Circle((x, y), radius, ...)
    {"patch": "Circle", "args": [list(s0), radius], "kwargs": {"fill": False, "ec": "white", "ls": "--"}},
    {"patch": "Circle", "args": [list(s1), radius], "kwargs": {"fill": False, "ec": "white", "ls": "--"}},
    # ax.axline((x, y), slope=...): the threshold, an endless line through the middle
    {"method": "axline", "args": [list(middle)], "kwargs": {"slope": slope, "color": "white", "lw": 0.8}},
    # "axes fraction": 0..1 across the plot, so the text stays in the corner whatever the data
    {"method": "annotate", "args": ["2000 shots per state"],
     "kwargs": {"xy": [0.03, 0.04], "xycoords": "axes fraction", "color": "white"}},
]

# Show both axes in mV, whatever the data's range (the calls stay in volts either way).
style = {"quantities": {"I": {"prefix": "m"}, "Q": {"prefix": "m"}}}
fig = lp.plot(d, "heatmap", "counts", style=style, calls=calls)
lp.save(fig, "heatmap_single_shot.png", style=style)
