"""Style gallery: one dataset in six looks

The same curves drawn with each style file in examples/styles/, and two heat maps from two
files drawn with one colour range.

Section: styles
Figure: the same curves in five styles; two heat maps with one fixed colour range.
Code: draw one file with several style files; two panels sharing a fixed colour range.
Tasks: Make and share a style (preset, style file, .mplstyle)
Uses: lbd.plot.plot, lbd.plot.subplots, lbd.plot.save
"""

from pathlib import Path

import numpy as np

import lbd
import lbd.plot as lp

STYLES = Path(__file__).resolve().parents[1] / "styles"      # examples/styles/*.lbd.json

# ---- one dataset: a signal over frequency, at three voltages ----
voltage = np.array([0.0, 0.5, 1.0])
freq = np.linspace(1e6, 2.4e6, 281)

def signal(scale, voltage):
    return scale * np.exp(-((freq - 1.4e6 - 0.2e6 * voltage[:, None]) / 1e5) ** 2)

def dataset(title, scale, voltage=voltage):
    d = lbd.Dataset(title=title)
    d.add_axis("voltage", voltage, unit="V", label="Voltage")
    d.add_axis("freq", freq, unit="Hz", label="Frequency")
    d.add_value("signal", signal(scale, voltage), axes=["voltage", "freq"], unit="V", label="Signal")
    return d

d = dataset("Signal over frequency and voltage", 1.0)
d.save("signal.lbd")

# ---- the same file in each look: the default preset, then each style file ----
for look in ["default", "thesis", "talk", "open-frame", "two-columns"]:
    style = "default" if look == "default" else STYLES / f"{look}.lbd.json"
    fig = lp.plot("signal.lbd", "curve", "signal", series="voltage", style=style)
    lp.save(fig, f"styles_gallery_{look}.png", style=style)

# ---- fixed scales: two files, one colour range, so equal colours mean equal values ----
dataset("Day 1", 1.0, np.linspace(0, 1, 41)).save("day1.lbd")
dataset("Day 2", 1.5, np.linspace(0, 1, 41)).save("day2.lbd")
style = STYLES / "fixed-scales.lbd.json"
fig, (left, right) = lp.subplots(1, 2, style=style, figsize=(170 / 25.4, 64 / 25.4), sharey=True)
lp.plot("day1.lbd", "heatmap", "signal", style=style, ax=left, axes={"title": "Day 1"})
lp.plot("day2.lbd", "heatmap", "signal", style=style, ax=right, axes={"title": "Day 2"})
lp.save(fig, "styles_gallery_fixed-scales.png", style=style)
