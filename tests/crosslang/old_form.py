"""Files as LBD 1.2 – 2.1 wrote a data point with a shape (plan 19, 19.16): each dimension of a data
point an axis of its own in /axes (`<value>_dim<k>`, role "point", holding 0 … n−1, with the
positions' elements), listed last in the value's `axes`. Format 3.0 stores it on the value; every
reader still reads the old form, to the same model. `to_old_form` rewrites a 3.0 file that way."""

import json
from pathlib import Path

import h5py
import numpy as np


def to_old_form(path: Path, version: str = "2.1") -> None:
    with h5py.File(path, "a") as f:
        f.attrs["lbd_version"] = version
        for name, ds in f["values"].items():
            if "point_shape" not in ds.attrs:
                continue
            shape = [int(n) for n in np.atleast_1d(ds.attrs["point_shape"])]
            elements = (json.loads(ds.attrs["point_elements"]) if "point_elements" in ds.attrs
                        else [None] * len(shape))
            names = []
            for k, n in enumerate(shape):
                axis = f["axes"].create_dataset(f"{name}_dim{k + 1}", data=np.arange(n))
                axis.attrs["unit"] = ""
                axis.attrs["label"] = f"{ds.attrs['label']} (dim{k + 1})" if len(shape) > 1 else ds.attrs["label"]
                axis.attrs["role"] = "point"
                if elements[k] is not None:
                    axis.attrs.create("elements", np.array(elements[k], dtype=object),
                                      dtype=h5py.string_dtype("utf-8"))
                names.append(f"{name}_dim{k + 1}")
            swept = [a for a in str(ds.attrs["axes"]).split(",") if a]
            ds.attrs["axes"] = ",".join(swept + names)
            for key in ("point_shape", "point_elements", "point_labels"):
                if key in ds.attrs:
                    del ds.attrs[key]
