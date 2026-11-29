"""Write while measuring

Write one point at a time while measuring, then recover a stopped file, in every language.

Section: tasks
Page: write-while-measuring
Tasks: Write while measuring, and recover a stopped file
Uses: lbd.Writer, lbd.Writer.write, lbd.writing_status, lbd.recover, lbd.load
"""

import warnings

import numpy as np

import lbd

voltage = np.linspace(0, 1, 11)                       # V

def measure(v):                                       # your instrument here
    return 0.5 + 2 * v ** 2

with lbd.Writer("ramp.lbd", title="Signal over voltage") as w:     # ramp.lbd.writing until it ends
    w.add_axis("voltage", voltage, unit="V")
    w.add_value("signal", axes="voltage", unit="V")   # no data yet: filled point by point
    for i, v in enumerate(voltage):
        w.write(voltage=i, signal=measure(v))         # in the file within half a second
print("finished:", lbd.load("ramp.lbd").values["signal"].data[-1])

# The same measurement stopped halfway: an error inside the with-block keeps what was written.
with warnings.catch_warnings(record=True) as said:    # LBD warns where the data is; print it below
    warnings.simplefilter("always")
    try:
        with lbd.Writer("ramp2.lbd", title="Signal over voltage") as w:
            w.add_axis("voltage", voltage, unit="V")
            w.add_value("signal", axes="voltage", unit="V")
            for i, v in enumerate(voltage):
                if i == 6:
                    raise RuntimeError("the instrument stopped answering")
                w.write(voltage=i, signal=measure(v))
    except RuntimeError as e:
        print("stopped:", e)
print("warning:", said[0].message)
print("status:", lbd.writing_status("ramp2.lbd.writing"))

lbd.recover("ramp2.lbd.writing")                      # -> ramp2.lbd, with every point written
d = lbd.load("ramp2.lbd")
print("recovered:", np.count_nonzero(~np.isnan(d.values["signal"].data)), "of", len(voltage), "points")
