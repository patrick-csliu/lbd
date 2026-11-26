"""Vectors and matrices as data points

A vector or a matrix at each point of a measurement, in every language.

Section: tasks
Page: data-points
Tasks: Store a vector or a matrix at each point (data points)
Uses: lbd.Dataset.add_value, lbd.Value
"""

import numpy as np

import lbd

voltage = np.linspace(0, 1, 4)
d = lbd.Dataset(title="A direction and a 2 × 2 matrix per voltage")
d.add_axis("voltage", voltage, unit="V")
direction = np.stack([np.cos(voltage), np.sin(voltage), np.zeros(4)], axis=1)     # 4 × 3
d.add_value("direction", direction, axes="voltage", shape=(3,), elements=["x", "y", "z"])
matrix = np.array([[[1, v], [v, 1]] for v in voltage])                              # 4 × 2 × 2
d.add_value("matrix", matrix, axes="voltage", shape=(2, 2), elements=[["A", "B"], ["A", "B"]])
d.save("points.lbd")

d = lbd.load("points.lbd")
m = d.values["matrix"]
print("matrix: axes", m.axes, "data point", m.point_shape, "data", m.data.shape)
print("its rows and columns:", " ".join(m.elements[0]), "/", " ".join(m.elements[1]))
print("direction at", round(voltage[2], 3), "V:", d.values["direction"].data[2].round(3).tolist())
print("matrix at 1 V, row B:", m.data[3, 1].tolist())
