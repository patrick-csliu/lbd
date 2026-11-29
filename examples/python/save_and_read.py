"""Save and read a measurement

Axes with units, a value and metadata: save them as an .lbd file and read it back, in every language.

Section: tasks
Page: save-and-read
Tasks: Save a measurement and read it back; Record measurement settings (metadata)
Uses: lbd.Dataset, lbd.Dataset.add_axis, lbd.Dataset.add_value, lbd.Dataset.save, lbd.info, lbd.load
"""

import numpy as np

import lbd

voltage = np.array([0.0, 0.5, 1.0])                   # V
freq = np.linspace(1e6, 2e6, 101)                     # Hz: store base units, not MHz
signal = np.exp(-((freq - 1.4e6 - 0.2e6 * voltage[:, None]) / 1e5) ** 2)   # (voltage, freq)

d = lbd.Dataset(title="Signal over frequency and voltage")
d.add_axis("voltage", voltage, unit="V", label="Voltage")
d.add_axis("freq", freq, unit="Hz", label="Frequency")
d.add_value("signal", signal, axes=["voltage", "freq"], unit="V", label="Signal")
d.meta["sample"] = "A"                                # settings: numbers, text, lists, groups
d.meta["amplifier"] = {"gain_dB": 20, "bandwidth_Hz": 1e6}
d.save("signal.lbd")

header = lbd.info("signal.lbd")                       # names, units, metadata: no data read
print(header.title)
print("axes:", list(header.axes), "values:", list(header.values))
print("gain:", header.meta["amplifier"]["gain_dB"], "dB")

d = lbd.load("signal.lbd")                            # everything, data included
s = d.values["signal"]
print("signal:", s.data.shape, "in", s.unit, "over", s.axes)
print("highest at", d.axes["freq"].data[s.data[2].argmax()], "Hz for 1 V")
