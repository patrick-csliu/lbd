"""Change an existing file

Add metadata, labels and a saved view to a file without rewriting its data, in every language.

Section: tasks
Page: change-a-file
Tasks: Add metadata, labels or a saved view to an existing file
Uses: lbd.open, lbd.Dataset.save, lbd.set_labels, lbd.labels, lbd.info
"""

import numpy as np

import lbd

d = lbd.Dataset(title="Signal over frequency")        # a file measured earlier
d.add_axis("freq", np.linspace(1e6, 2e6, 101), unit="Hz")
d.add_value("signal", np.linspace(0, 1, 101), axes="freq", unit="V")
d.save("measured.lbd")

with lbd.open("measured.lbd", "r+") as d:             # "r+": change it in place
    d.meta["checked_by"] = "B"                        # metadata ...
    d.plot = {"kind": "curve", "values": ["signal"], "axes": {"title": "Checked"}}   # ... and a saved view
    d.save()                                          # writes those; the data is not rewritten

lbd.set_labels("measured.lbd", star=True, tags=["checked"])   # labels, as the Library shows them

header = lbd.info("measured.lbd")
print("meta: checked_by =", header.meta["checked_by"])
print("saved view:", header.plot["kind"], header.plot["values"])
labels = lbd.labels("measured.lbd")
print("labels: star", labels.star, "tags", labels.tags)
