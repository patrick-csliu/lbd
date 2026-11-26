"""Many files: a summary table

Read many files and gather one table of their settings and results, in every language.

Section: tasks
Page: summary-table
Tasks: Gather many files' settings into one table
Uses: lbd.info
"""

from pathlib import Path

import numpy as np

import lbd

# Four files to sum up, as a measurement script would leave them.
folder = Path("runs")
folder.mkdir(exist_ok=True)
for k, (sample, gain) in enumerate([("A", 10), ("A", 20), ("B", 10), ("B", 20)], start=1):
    d = lbd.Dataset(title=f"Run {k}")
    d.add_axis("freq", np.linspace(1e6, 2e6, 50 * k), unit="Hz")
    d.add_value("signal", np.ones(50 * k), axes="freq", unit="V")
    d.meta["sample"] = sample
    d.meta["gain_dB"] = gain
    d.save(folder / f"run_{k}.lbd")

print(f"{'file':<10} {'title':<6} {'sample':<6} {'gain_dB':>7} {'points':>6}")
for path in sorted(folder.glob("*.lbd")):
    h = lbd.info(path)                                # the header only: fast, even for many files
    points = h.values["signal"].shape[0]              # shapes are known without reading the data
    print(f"{path.name:<10} {h.title:<6} {h.meta['sample']:<6} {h.meta['gain_dB']:>7} {points:>6}")
