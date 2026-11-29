"""A variable sweep

An axis whose points are chosen anew for each point of another, in every language.

Section: tasks
Page: variable-sweep
Tasks: Sweep one axis with points chosen per point of another (axis group)
Uses: lbd.Dataset.add_group, lbd.Dataset.add_axis, lbd.Dataset.write, lbd.Dataset.rows, lbd.Dataset.to_dense
"""

import numpy as np

import lbd

d = lbd.Dataset(title="A frequency window that follows the voltage")
d.add_group("sweep")                                  # its axes follow, outer to inner
d.add_axis("voltage", group="sweep", unit="V")
d.add_axis("freq", group="sweep", unit="Hz")
d.add_value("signal", axes=["voltage", "freq"], unit="V")    # one entry per (voltage, freq) point

for k, v in enumerate([0.0, 0.5, 1.0]):
    centre = 1.4e6 + 0.2e6 * v                        # the frequencies are chosen per voltage:
    freq = centre + np.linspace(-1e5, 1e5, 3 + 2 * k)     # around the peak, more points each time
    d.write(voltage=v, freq=freq, signal=np.exp(-((freq - centre) / 1e5) ** 2))   # coordinates
d.save("window.lbd")

d = lbd.load("window.lbd")
print("stored:", d.values["signal"].data.size, "points")              # only what was measured
for v, row in d.rows("signal", by="voltage"):
    print(f"at {v} V:", len(row.axes["freq"].data), "frequencies from", row.axes["freq"].data[0], "Hz")
print("as a rectangle:", d.to_dense("signal").values["signal"].data.shape, "(gaps are NaN)")
