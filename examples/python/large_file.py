"""Part of a large file

Read one row of a file too large for memory, in every language.

Section: tasks
Page: large-file
Tasks: Read part of a file larger than memory
Uses: lbd.open, lbd.OnDisk, lbd.Dataset.close
"""

import numpy as np

import lbd

# A file to read from: 200 voltages × 5000 frequencies (8 MB; yours may be many GB).
voltage = np.linspace(0, 1, 200)
freq = np.linspace(1e6, 2e6, 5000)
d = lbd.Dataset(title="Signal over frequency and voltage")
d.add_axis("voltage", voltage, unit="V")
d.add_axis("freq", freq, unit="Hz")
d.add_value("signal", np.cos(voltage[:, None] * freq / 1e5), axes=["voltage", "freq"], unit="V")
d.save("large.lbd")

d = lbd.open("large.lbd")                             # the structure now; the data stays in the file
s = d.values["signal"].data                           # an lbd.OnDisk: reads only what you index
print("shape:", s.shape, "- nothing read yet")
row = s[100]                                          # one voltage: 5000 numbers read
print("row at", round(d.axes["voltage"].data[100], 3), "V:", row.shape, "first", round(row[0], 3))
print("one point:", round(float(s[100, 2500]), 3))
d.close()                                             # what was read stays usable
