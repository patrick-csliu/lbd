"""Categories and named positions

Values with names instead of numbers on an axis, in every language.

Section: tasks
Page: categories
Tasks: Name an axis's positions, or what a value's numbers stand for (categories)
Uses: lbd.Dataset.add_axis, lbd.Dataset.add_value, lbd.Axis, lbd.Value
"""

import numpy as np

import lbd

d = lbd.Dataset(title="Outcome per state")
d.add_axis("state", elements=["A", "B"])              # named positions: 0 is A, 1 is B
d.add_axis("repeat", np.arange(5))
outcome = [[0, 0, 1, 0, 0],                           # state A, five repeats
           [1, 1, 0, 1, 1]]                           # state B
d.add_value("outcome", outcome, axes=["state", "repeat"], categories=["low", "high"])   # 0 low, 1 high
d.save("states.lbd")

d = lbd.load("states.lbd")
names = d.values["outcome"].categories
for k, state in enumerate(d.axes["state"].elements):
    row = d.values["outcome"].data[k]
    print(f"state {state}:", " ".join(names[int(x)] for x in row))
print("high in B:", int(np.sum(d.values["outcome"].data[1] == names.index("high"))), "of 5")
